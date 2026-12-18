"""Local 3 tests (#56, #57): offline bundle safety, backup/restore, upgrade/rollback, and workspace isolation."""

from __future__ import annotations

from contextlib import closing
import errno
import json
import os
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
import zipfile

from fastapi.testclient import TestClient
import pytest

from neurostudio import offline
from neurostudio.api import create_app
from neurostudio.backup import restore_workspace
from neurostudio.compiler import compile_project
from neurostudio.core.schema import Project
from neurostudio.core.templates import template
from neurostudio.engine.data import profile
from neurostudio.engine.portable import evaluate_holdout, train
from neurostudio.maintenance import snapshot
from neurostudio.storage import Store
from neurostudio.util import atomic_json, file_hash
from neurostudio.workspace_lock import WorkspaceBusy, workspace_lock

API = "/api/v1"


def _write_fake_uv(path: Path) -> Path:
    """Create a tiny cross-platform executable stand-in for uv checks."""
    if os.name == "nt":
        target = path / "uv.exe"
        target.write_bytes(b"fake-uv")
    else:
        target = path / "uv"
        target.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        target.chmod(0o755)
    return target


def test_offline_bundle_validation_and_bootstrap_checks(
    tmp_path: Path, monkeypatch
) -> None:
    # 1. Invalid profile / platform / uv / write permission errors
    with pytest.raises(ValueError, match="OFFLINE_PROFILE"):
        offline.build_offline(tmp_path / "out", profile="cuda")

    monkeypatch.setattr(offline.platform, "machine", lambda: "arm64")
    with pytest.raises(ValueError, match="OFFLINE_PLATFORM"):
        offline.build_offline(tmp_path / "out", profile="tabular")
    monkeypatch.undo()

    monkeypatch.setenv("NEUROSTUDIO_UV", str(tmp_path / "missing-uv"))
    monkeypatch.setattr(offline.shutil, "which", lambda _name: None)
    with pytest.raises(ValueError, match="OFFLINE_UV"):
        offline.build_offline(tmp_path / "out", profile="tabular")
    monkeypatch.undo()

    # 2. Simulated build cancellation / failure removes unpacked dir & .zip.pending cleanly
    fake_uv = _write_fake_uv(tmp_path)
    monkeypatch.setenv("NEUROSTUDIO_UV", str(fake_uv))
    dest = tmp_path / "Đường dẫn có dấu" / "bundle"
    dest.mkdir(parents=True)

    def fail_run(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(offline.subprocess, "run", fail_run)
    with pytest.raises(subprocess.CalledProcessError):
        offline.build_offline(dest, profile="tabular")
    assert dest.is_dir() and not list(dest.iterdir())
    assert not dest.with_suffix(".zip.pending").exists()
    assert not dest.with_suffix(".zip").exists()

    # 3. Successful simulated bundle generates CRLF .cmd, LF .sh, arch/checksum/disk/perm guards
    monkeypatch.setattr(
        offline.subprocess,
        "check_output",
        lambda *a, **kw: "usage: uv python install [--no-bin]",
    )

    def ok_run(cmd, *args, **kwargs):
        if "python" in cmd and "install" in cmd:
            install_dir = Path(cmd[cmd.index("--install-dir") + 1])
            install_dir.mkdir(parents=True, exist_ok=True)
            (
                install_dir / ("python.exe" if os.name == "nt" else "python3.12")
            ).write_bytes(b"py")

    monkeypatch.setattr(offline.subprocess, "run", ok_run)
    result = offline.build_offline(dest, profile="tabular")
    monkeypatch.undo()
    archive = Path(result["path"])
    assert archive.is_file()
    assert result["sha256"] == file_hash(archive)
    assert result["architecture"] == offline.platform.machine()
    assert dest.is_dir() and not list(dest.iterdir())
    assert not archive.with_suffix(".zip.pending").exists()

    unpack = tmp_path / "unpacked"
    with zipfile.ZipFile(archive) as z:
        for launcher in ("Start Local.cmd", "Start Local.sh"):
            assert b"--local" in z.read(launcher)
        assert z.read("Start Local.cmd").endswith(b"\r\n")
        assert b"\r\n" not in z.read("Start Local.sh")
        assert b"-LiteralPath" in z.read("Start Offline.ps1")
        z.extractall(unpack)

    # The documented ZIP maintenance entry point supplies its own app path,
    # even when invoked from outside the checkout with no package installed.
    interpreter = (
        unpack / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    interpreter.parent.mkdir(parents=True)
    interpreter.write_bytes(b"runtime fixture")
    (unpack / ".venv/offline-ready").write_text(
        file_hash(unpack / "OFFLINE_MANIFEST.json"), encoding="utf-8"
    )
    calls = []
    outside = tmp_path / "outside checkout"
    outside.mkdir()
    with monkeypatch.context() as scoped:
        scoped.chdir(outside)
        scoped.delenv("PYTHONPATH", raising=False)
        scoped.setattr(
            sys,
            "argv",
            [
                str(unpack / "offline_bootstrap.py"),
                "--maintenance",
                "upgrade",
                "plan",
                "--help",
            ],
        )
        scoped.setattr(
            subprocess,
            "call",
            lambda command, **kw: calls.append((command, kw["env"])) or 0,
        )
        with pytest.raises(SystemExit) as result_exit:
            runpy.run_path(str(unpack / "offline_bootstrap.py"), run_name="__main__")
        assert result_exit.value.code == 0
    assert calls[0][0] == [
        str(interpreter),
        "-B",
        "-m",
        "neurostudio.maintenance",
        "upgrade",
        "plan",
        "--help",
    ]
    assert calls[0][1]["PYTHONPATH"] == str(unpack / "app")

    # Exercise the generated offline_bootstrap.py script on failure cases
    # OS mismatch
    utf8_env = {**os.environ, "PYTHONUTF8": "1"}
    manifest_path = unpack / "OFFLINE_MANIFEST.json"
    orig_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    bad_os = {**orig_manifest, "platform": "other-os"}
    manifest_path.write_text(json.dumps(bad_os), encoding="utf-8")
    res_os = subprocess.run(
        [sys.executable, str(unpack / "offline_bootstrap.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
    )
    assert res_os.returncode != 0
    assert "OFFLINE_PLATFORM" in res_os.stderr

    # Architecture mismatch
    bad_arch = {**orig_manifest, "architecture": "aarch64"}
    manifest_path.write_text(json.dumps(bad_arch), encoding="utf-8")
    res_arch = subprocess.run(
        [sys.executable, str(unpack / "offline_bootstrap.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
    )
    assert res_arch.returncode != 0
    assert "OFFLINE_PLATFORM" in res_arch.stderr

    # Checksum mismatch
    manifest_path.write_text(json.dumps(orig_manifest), encoding="utf-8")
    (unpack / "README.txt").write_text("tampered", encoding="utf-8")
    res_hash = subprocess.run(
        [sys.executable, str(unpack / "offline_bootstrap.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
    )
    assert res_hash.returncode != 0
    assert "OFFLINE_CHECKSUM" in res_hash.stderr and "README.txt" in res_hash.stderr

    # Missing file
    (unpack / "README.txt").unlink()
    res_miss = subprocess.run(
        [sys.executable, str(unpack / "offline_bootstrap.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
    )
    assert res_miss.returncode != 0
    assert "OFFLINE_MISSING_FILE" in res_miss.stderr and "README.txt" in res_miss.stderr


def _build_rich_local_workspace(root: Path):
    """Create a realistic local workspace with multi-revision CSV project, 2 train runs, and progress."""
    store = Store(root)
    csv_dir = root / "datasets" / "csv1"
    csv_dir.mkdir(parents=True, exist_ok=True)
    csv_path = csv_dir / "khảo_sát.csv"
    rows = ["chiều_cao,nhãn_lớp,cân_nặng\n"]
    for i in range(60):
        label = "lớp_a" if i % 2 == 0 else "lớp_b"
        rows.append(f"{150 + i},{label},{45 + (i % 10)}\n")
    csv_path.write_text("".join(rows), encoding="utf-8-sig")

    desc = {
        "id": "csv1",
        "kind": "csv",
        "name": "khảo_sát.csv",
        "path": str(csv_path),
        "hash": file_hash(csv_path),
    }
    store.save_dataset("csv1", desc)
    prof = profile(desc, target="nhãn_lớp")
    assert prof["classes"] == 2

    cfg1 = template("iris").model_dump()
    cfg1["name"] = "Dự án có dấu"
    cfg1["classes"] = 2
    cfg1["data"]["dataset_id"] = "csv1"
    cfg1["data"]["target"] = "nhãn_lớp"
    proj = store.create(cfg1)

    runs = []
    job1 = store.enqueue(
        "train", {"project": cfg1, "dataset": desc, "project_revision": 1}, proj["id"]
    )
    run1_dir = root / "runs" / job1["id"]
    spec1 = compile_project(Project.model_validate(cfg1), run1_dir / "compiled-project")
    ev1 = train(spec1, desc, run1_dir)
    atomic_json(run1_dir / "task.json", {"project_id": proj["id"], "dataset": desc})
    atomic_json(run1_dir / "result.json", {"evaluation": ev1, "dataset": desc})
    store.state(job1["id"], "COMPLETED")
    runs.append((job1["id"], ev1, spec1))

    # Revision 2 with different C
    cfg2 = json.loads(json.dumps(proj["project"]))
    cfg2["graphs"][1]["nodes"][0]["params"]["C"] = 0.25
    proj = store.update(proj["id"], proj["revision"], cfg2)
    assert proj["revision"] == 2

    job2 = store.enqueue(
        "train", {"project": cfg2, "dataset": desc, "project_revision": 2}, proj["id"]
    )
    run2_dir = root / "runs" / job2["id"]
    spec2 = compile_project(Project.model_validate(cfg2), run2_dir / "compiled-project")
    ev2 = train(spec2, desc, run2_dir)
    atomic_json(run2_dir / "task.json", {"project_id": proj["id"], "dataset": desc})
    atomic_json(run2_dir / "result.json", {"evaluation": ev2, "dataset": desc})
    store.state(job2["id"], "COMPLETED")
    runs.append((job2["id"], ev2, spec2))

    store.save_progress("data", {"completed": True, "quiz_answer": 0})
    store.save_progress("regression", {"completed": True, "quiz_answer": 0})
    atomic_json(
        root / "settings.json",
        {"last_project_id": proj["id"], "project_labs": {proj["id"]: 3}},
    )
    return store, proj, desc, runs


def test_local_full_backup_restore_verify_and_retrain(tmp_path: Path) -> None:
    src = tmp_path / "Kho có dấu và khoảng trắng"
    store, proj, _desc, runs = _build_rich_local_workspace(src)
    archive = tmp_path / "Sao lưu đầy đủ.zip"

    info = snapshot(src, archive)
    assert info["sha256"] == file_hash(archive)
    assert info["bytes"] == archive.stat().st_size

    # Restore into a brand-new folder; source stays untouched
    dest = tmp_path / "Kho khôi phục mới"
    restored = restore_workspace(archive, dest, info["sha256"])
    assert Path(restored["directory"]) == dest.resolve()
    assert "--data-dir" in restored["message"]
    assert "đăng nhập lại" not in restored["message"] or "(" in restored["message"]

    copy = Store(dest)
    assert copy.project(proj["id"]) == proj
    assert len(copy.versions(proj["id"])) == 2
    assert copy.progress() == {
        "data": {"completed": True, "quiz_answer": 0},
        "regression": {"completed": True, "quiz_answer": 0},
    }
    restored_desc = copy.dataset("csv1")
    assert (
        Path(restored_desc["path"])
        == (dest / "datasets" / "csv1" / "khảo_sát.csv").resolve()
    )

    # Check both historical runs and holdout evaluation + retrain from restored CSV
    for run_id, _ev, run_spec in runs:
        run_dir = dest / "runs" / run_id
        assert (run_dir / "evaluation.json").is_file()
        assert (run_dir / "pipeline.joblib").is_file()
        assert (
            json.loads((run_dir / "result.json").read_text(encoding="utf-8"))[
                "dataset"
            ]["path"]
            == restored_desc["path"]
        )
        holdout = evaluate_holdout(run_spec, restored_desc, run_dir, save=False)
        assert holdout["split"] == "test"

    retrain_dir = dest / "runs" / "retrained"
    retrain_spec = compile_project(
        Project.model_validate(proj["project"]), retrain_dir / "compiled-project"
    )
    retrained = train(retrain_spec, restored_desc, retrain_dir)
    assert retrained["split"] == "validation"


def test_restore_failure_modes_corrupt_interrupt_enospc_readonly(
    tmp_path: Path, monkeypatch
) -> None:
    src = tmp_path / "src"
    Store(src)
    archive = tmp_path / "backup.zip"
    info = snapshot(src, archive)

    # 1. Corrupt ZIP
    corrupt = tmp_path / "corrupt.zip"
    corrupt.write_bytes(b"not a zip archive at all")
    dest_corrupt = tmp_path / "dest-corrupt"
    with pytest.raises(zipfile.BadZipFile):
        restore_workspace(corrupt, dest_corrupt, file_hash(corrupt))
    assert not dest_corrupt.exists()

    # 2. Interrupted restore (control raises partway) leaves no destination or staging remnants
    dest_interrupt = tmp_path / "dest-interrupt"
    with pytest.raises(InterruptedError):
        restore_workspace(
            archive,
            dest_interrupt,
            info["sha256"],
            control=lambda: (_ for _ in ()).throw(InterruptedError("killed")),
        )
    assert not dest_interrupt.exists()
    assert not list(tmp_path.glob(".restore-staging-*"))

    # 3. Simulated ENOSPC during copy leaves no destination or staging remnants
    dest_enospc = tmp_path / "dest-enospc"

    def fail_enospc(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr("neurostudio.backup.copy_checked", fail_enospc)
    with pytest.raises(OSError) as exc:
        restore_workspace(archive, dest_enospc, info["sha256"])
    assert exc.value.errno == errno.ENOSPC
    assert not dest_enospc.exists()
    assert not list(tmp_path.glob(".restore-staging-*"))
    monkeypatch.undo()

    # 4. Read-only / unwritable parent permission error propagates cleanly without touching source
    dest_ro = tmp_path / "ro-parent" / "dest"
    with monkeypatch.context() as patch:
        patch.setattr(
            "neurostudio.backup.tempfile.mkdtemp",
            lambda *a, **kw: (_ for _ in ()).throw(
                PermissionError("Permission denied")
            ),
        )
        with pytest.raises(PermissionError):
            restore_workspace(archive, dest_ro, info["sha256"])
    assert not dest_ro.exists()
    assert (src / "studio.db").is_file()


def test_legacy_upgrade_rollback_and_two_local_workspaces_isolated(
    tmp_path: Path,
) -> None:
    legacy_dir = tmp_path / "legacy-v1"
    legacy_dir.mkdir(parents=True)
    with closing(sqlite3.connect(legacy_dir / "studio.db")) as db:
        db.executescript("""
            CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
            INSERT INTO meta VALUES('schema','1');
            CREATE TABLE projects(id TEXT PRIMARY KEY,revision INTEGER,body TEXT,updated REAL);
            INSERT INTO projects VALUES('p1',1,'{"name":"Old Local","backend":"sklearn","task":"classification","classes":3,"data":{"dataset_id":"iris","target":"target","features":[],"train":0.7,"validation":0.15,"test":0.15,"stratify":true,"image_size":32,"normalize":true,"augment_flip":false,"augment_crop":false},"training":{"epochs":1,"batch_size":16,"learning_rate":0.001,"optimizer":"Adam","weight_decay":0.0,"momentum":0.9,"scheduler":"none","step_size":10,"gamma":0.1,"patience":3,"grad_clip":1.0,"seed":42,"deterministic":true,"device":"auto","precision":"fp32","cpu_threads":2,"loader_workers":0,"timeout_seconds":300,"loss":"auto","metrics":["accuracy"],"primary_metric":"accuracy","primary_mode":"auto"},"graphs":[{"kind":"data","nodes":[{"id":"d1","type":"IrisData","position":{"x":0,"y":0},"params":{}},{"id":"d2","type":"Split","position":{"x":200,"y":0},"params":{}}],"edges":[{"id":"e1","source":"d1","target":"d2","order":0}]},{"kind":"model","nodes":[{"id":"m1","type":"LogisticRegression","position":{"x":0,"y":0},"params":{}}],"edges":[]},{"kind":"experiment","nodes":[{"id":"x1","type":"Trainer","position":{"x":0,"y":0},"params":{}},{"id":"x2","type":"ValidationMetric","position":{"x":200,"y":0},"params":{}},{"id":"x3","type":"Export","position":{"x":400,"y":0},"params":{}}],"edges":[{"id":"xe1","source":"x1","target":"x2","order":0},{"id":"xe2","source":"x2","target":"x3","order":1}]}]}',1);
            CREATE TABLE archived_projects(id TEXT PRIMARY KEY,body TEXT,deleted REAL);
            CREATE TABLE jobs(id TEXT PRIMARY KEY,kind TEXT,state TEXT,spec TEXT,project_id TEXT,
                              parent_id TEXT,created REAL,updated REAL,idempotency TEXT UNIQUE,error TEXT);
            CREATE TABLE progress(id TEXT PRIMARY KEY,body TEXT);
            INSERT INTO progress VALUES('data','{"completed":true}');
            CREATE TABLE datasets(id TEXT PRIMARY KEY,body TEXT);
        """)

    # Backup before upgrade for rollback drill
    pre_upgrade_zip = tmp_path / "pre-upgrade-v1.zip"
    pre_info = snapshot(legacy_dir, pre_upgrade_zip)

    # Upgrade in place via Store / app
    upgraded_app = create_app(legacy_dir, accounts=False, start_worker=False)
    with TestClient(upgraded_app, base_url="http://localhost") as client:
        client.headers["X-NeuroStudio"] = client.get(API + "/session").json()["token"]
        resp = client.get(API + "/projects")
        assert resp.status_code == 200
        assert [p["id"] for p in resp.json()] == ["p1"]
        assert client.get(API + "/learning").json() == {"data": {"completed": True}}

    with closing(sqlite3.connect(legacy_dir / "studio.db")) as db:
        assert db.execute("SELECT value FROM meta WHERE key='schema'").fetchone() == (
            "2",
        )
        assert db.execute("SELECT owner_id FROM projects WHERE id='p1'").fetchone() == (
            None,
        )

    # Rollback drill: restore pre-upgrade snapshot into a clean directory -> retains schema 1 for old version
    rollback_dir = tmp_path / "rollback-v1"
    restore_workspace(pre_upgrade_zip, rollback_dir, pre_info["sha256"])
    with closing(sqlite3.connect(rollback_dir / "studio.db")) as db:
        assert db.execute("SELECT value FROM meta WHERE key='schema'").fetchone() == (
            "1",
        )
        assert db.execute("SELECT id FROM projects").fetchall() == [("p1",)]

    # Second independent local workspace stays completely isolated
    other_dir = tmp_path / "workspace-other"
    other_app = create_app(other_dir, accounts=False, start_worker=False)
    with TestClient(other_app, base_url="http://localhost") as client:
        client.headers["X-NeuroStudio"] = client.get(API + "/session").json()["token"]
        assert client.get(API + "/projects").json() == []
        assert client.get(API + "/learning").json() == {}


def test_maintenance_cli_clear_error_guidance(tmp_path: Path, monkeypatch) -> None:
    from neurostudio import maintenance

    # Missing studio.db gives clear WORKSPACE_NOT_FOUND guidance
    empty = tmp_path / "empty-folder"
    empty.mkdir()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "neurostudio-maintenance",
            "backup",
            "--data-dir",
            str(empty),
            "--output",
            str(tmp_path / "out.zip"),
        ],
    )
    with pytest.raises(SystemExit):
        maintenance.main()

    # Active lock gives WORKSPACE_BUSY guidance
    Store(empty)
    with workspace_lock(empty), pytest.raises(WorkspaceBusy, match="WORKSPACE_BUSY"):
        snapshot(empty, tmp_path / "out.zip")


@pytest.mark.parametrize("fallback", [False, True])
def test_backup_race_preserves_winner(tmp_path, monkeypatch, fallback):
    root = tmp_path / "source"
    Store(root)
    winner = tmp_path / "winner.zip"
    digest = snapshot(root, winner)["sha256"]
    target = tmp_path / "shared.zip"
    link = os.link

    def race(pending, destination):
        destination.write_bytes(winner.read_bytes())
        if fallback:
            raise OSError(errno.EOPNOTSUPP, "No hard links")
        link(pending, destination)

    monkeypatch.setattr(os, "link", race)
    with pytest.raises(ValueError, match="BACKUP_DESTINATION_EXISTS"):
        snapshot(root, target)
    assert file_hash(target) == digest
    restore_workspace(target, tmp_path / "restored", digest)
    Store(tmp_path / "restored")


def test_interrupted_backup_copy_removes_only_own_zip(tmp_path, monkeypatch):
    root = tmp_path / "source"
    Store(root)
    target = tmp_path / "partial.zip"

    def unsupported(*args):
        raise OSError(errno.EOPNOTSUPP, "No hard links")

    def partial(src, out, **kwargs):
        out.write(src.read(10))
        raise OSError(errno.ENOSPC, "No space")

    monkeypatch.setattr(os, "link", unsupported)
    with monkeypatch.context() as patch:
        patch.setattr("neurostudio.backup.shutil.copyfileobj", partial)
        with pytest.raises(OSError) as error:
            snapshot(root, target)
        assert error.value.errno == errno.ENOSPC
    assert not target.exists()
    Store(root)
    retry = tmp_path / "retry.zip"
    assert snapshot(root, retry)["sha256"] == file_hash(retry)


def test_local_source_launchers_and_guide():
    root = Path(__file__).resolve().parents[1]
    guide = (root / "docs/LOCAL.md").read_text(encoding="utf-8")
    for name in ("Start LAILA Local.cmd", "start-local.sh"):
        assert name in guide
        assert "--local" in (root / name).read_text(encoding="utf-8")
    assert "bootstrap-uv.ps1 --local" in guide
    assert "neurostudio-diagnostics.json" in guide


def test_offline_never_removes_caller_files(tmp_path, monkeypatch):
    dest = tmp_path / "bộ cài"
    dest.mkdir()
    marker = dest / "studio.db"
    marker.write_bytes(b"private")
    for bad in (dest, marker):
        with pytest.raises(ValueError, match="OFFLINE_DESTINATION"):
            offline.build_offline(bad)
    assert marker.read_bytes() == b"private"
    alias = tmp_path / "alias"
    if os.name != "nt":
        alias.symlink_to(dest, target_is_directory=True)
        with pytest.raises(ValueError, match="OFFLINE_DESTINATION"):
            offline.build_offline(alias)
        assert alias.is_symlink()
    pending = tmp_path / "bundle.zip.pending"
    pending.write_bytes(b"previous attempt")
    target = tmp_path / "bundle.zip"
    monkeypatch.setenv("NEUROSTUDIO_UV", str(_write_fake_uv(tmp_path)))
    monkeypatch.setattr(offline.subprocess, "check_output", lambda *a, **kw: "")
    monkeypatch.setattr(offline.subprocess, "run", lambda *a, **kw: None)

    def cancel():
        if list(tmp_path.glob(".laila-offline-*/bundle.zip")):
            raise InterruptedError("cancelled")

    with pytest.raises(InterruptedError):
        offline.build_offline(tmp_path / "bundle", control=cancel)
    assert not target.exists()
    assert not list(tmp_path.glob(".laila-offline-*"))

    def race():
        if list(tmp_path.glob(".laila-offline-*/bundle.zip")) and not target.exists():
            with zipfile.ZipFile(target, "x") as winner:
                winner.writestr("marker", b"first")

    for _ in range(2):
        with pytest.raises(FileExistsError, match="OFFLINE_EXISTS"):
            offline.build_offline(tmp_path / "bundle", control=race)
        with zipfile.ZipFile(target) as winner:
            assert winner.read("marker") == b"first"
    assert pending.read_bytes() == b"previous attempt"
    assert not list(tmp_path.glob(".laila-offline-*"))


@pytest.mark.skipif(os.name == "nt", reason="Windows has exclusive rename")
@pytest.mark.parametrize("error", [errno.ENOSPC, errno.EOPNOTSUPP, errno.EACCES])
def test_offline_publication_failure_is_closed(tmp_path, monkeypatch, error):
    monkeypatch.setenv("NEUROSTUDIO_UV", str(_write_fake_uv(tmp_path)))
    monkeypatch.setattr(offline.subprocess, "check_output", lambda *a, **kw: "")
    monkeypatch.setattr(offline.subprocess, "run", lambda *a, **kw: None)

    def refuse(*args):
        raise OSError(error, "publication failed")

    monkeypatch.setattr(os, "link", refuse)
    with pytest.raises(OSError, match="publication failed"):
        offline.build_offline(tmp_path / "bundle")
    assert not (tmp_path / "bundle.zip").exists()
    assert not list(tmp_path.glob(".laila-offline-*"))
