"""Local operator backup, rollback and privacy across an offline restore."""

import json
import os
from pathlib import Path
import sqlite3
import zipfile

from fastapi.testclient import TestClient
import pytest

from neurostudio.api import create_app
from neurostudio.backup import backup_workspace, restore_workspace
from neurostudio.core.templates import template
from neurostudio.maintenance import snapshot
from neurostudio.storage import Store
from neurostudio.util import file_hash
from neurostudio.workspace_lock import WorkspaceBusy, workspace_lock

API = "/api/v1"


def test_only_stopped_existing_workspaces_and_new_archives(tmp_path):
    root, archive = tmp_path / "live", tmp_path / "snapshot.zip"
    with pytest.raises(ValueError, match="WORKSPACE_NOT_FOUND"):
        snapshot(root, archive)
    assert not root.exists()
    Store(root)
    with workspace_lock(root), pytest.raises(WorkspaceBusy):
        snapshot(root, archive)
    assert not archive.exists()
    with pytest.raises(ValueError, match="OUTSIDE_WORKSPACE"):
        snapshot(root, root / "snapshot.zip")
    archive.write_bytes(b"already here")
    with pytest.raises(ValueError, match="DESTINATION_EXISTS"):
        snapshot(root, archive)
    assert archive.read_bytes() == b"already here"
    assert not (root / "snapshot.zip").exists()


def test_unreadable_subdirectory_aborts_snapshot(tmp_path, monkeypatch):
    root, archive = tmp_path / "live", tmp_path / "snapshot.zip"
    Store(root)
    folder = root / "datasets" / "trial"
    folder.mkdir(parents=True)
    sample = folder / "sample.csv"
    sample.write_bytes(b"a,b")
    scan = os.scandir

    def denied(path):
        if not isinstance(path, int) and Path(path) == folder:
            raise PermissionError("unreadable dataset")
        return scan(path)

    with monkeypatch.context() as patch:
        patch.setattr(os, "scandir", denied)
        with pytest.raises(PermissionError, match="unreadable dataset"):
            snapshot(root, archive)
    assert list(tmp_path.iterdir()) == [root]
    snapshot(root, archive)
    with zipfile.ZipFile(archive) as saved:
        assert saved.read("datasets/trial/sample.csv") == sample.read_bytes()


def test_cancelled_snapshot_has_no_partial_output(tmp_path):
    root, archive = tmp_path / "live", tmp_path / "snapshot.zip"
    Store(root)

    def cancel():
        raise InterruptedError()

    with pytest.raises(InterruptedError):
        backup_workspace(root, archive, control=cancel)
    assert list(tmp_path.iterdir()) == [root]


def test_backup_restores_scoped_files_and_revokes_pending_access(tmp_path, monkeypatch):
    root, archive, restored = (
        tmp_path / "source",
        tmp_path / "snapshot.zip",
        tmp_path / "target",
    )
    monkeypatch.setenv("NEUROSTUDIO_AUTH_SECRET", "test-only-" + "a" * 34)
    app = create_app(root, accounts=True, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.headers["X-NeuroStudio"] = client.get(API + "/session").json()["token"]
        person = {
            "username": "learner",
            "email": "learner@example.org",
            "password": "workspace-test",
        }
        response = client.post(API + "/auth/register", json=person)
        alias = response.json()["user"]["id"]
        cookie = client.cookies.get("neuro_auth")
        assert client.get(API + "/auth/me").status_code == 200
    store = app.state.store
    space = store.for_owner(alias)
    project = space.create(template("iris").model_dump())
    sample = root / "uploads" / ("c" * 32 + ".png")
    sample.parent.mkdir(exist_ok=True)
    sample.write_bytes(b"test upload")
    job = space.enqueue(
        "task_predict", {"sample": str(sample), "uploaded_sample": True}
    )
    (root / ".auth-key").write_bytes(b"never archive keys")
    (root / "engine.json").write_text("{}")
    with space.connect(write=True) as db:
        db.execute("CREATE TABLE email_actions(user_id TEXT, digest TEXT)")
        db.execute("INSERT INTO email_actions VALUES(?, 'pending')", (alias,))
    info = snapshot(root, archive)
    assert info["sha256"] == file_hash(archive)
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist()) == {
            "studio.db",
            "BACKUP_MANIFEST.json",
            f"uploads/{sample.name}",
        }
    restore_workspace(archive, restored, info["sha256"])
    if os.name != "nt":
        assert archive.stat().st_mode & 0o077 == 0
        assert restored.stat().st_mode & 0o077 == 0
    copy = Store(restored)
    assert copy.projects() == []
    owner = copy.for_owner(alias)
    assert owner.project(project["id"]) == project
    pending = owner.job(job["id"])
    assert pending["state"] == "INTERRUPTED"
    assert Path(pending["spec"]["sample"]) == restored / "uploads" / sample.name
    assert Path(pending["spec"]["sample"]).read_bytes() == b"test upload"
    with owner.connect() as db:
        assert not db.execute("SELECT 1 FROM email_actions").fetchall()
    with space.connect() as db:
        assert db.execute("SELECT count(*) FROM email_actions").fetchone()[0] == 1
    with TestClient(
        create_app(restored, accounts=True, start_worker=False),
        base_url="http://localhost",
    ) as client:
        client.headers["X-NeuroStudio"] = client.get(API + "/session").json()["token"]
        client.cookies.set("neuro_auth", cookie, domain="localhost.local", path="/")
        assert client.get(API + "/auth/me").status_code == 401
        assert (
            client.post(
                API + "/auth/login",
                json={"identifier": person["username"], "password": person["password"]},
            ).status_code
            == 200
        )
        assert client.get(API + "/projects").json()[0]["id"] == project["id"]


def test_bad_internal_checksum_removes_only_new_directory(tmp_path):
    root = tmp_path / "existing"
    Store(root)
    archive = tmp_path / "incomplete.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("studio.db", b"partial")
        z.writestr(
            "BACKUP_MANIFEST.json",
            json.dumps(
                {
                    "format": "neurostudio-workspace-v1",
                    "source_root": str(root),
                    "files": {"studio.db": "0" * 64},
                }
            ),
        )
    destination = tmp_path / "new"
    with pytest.raises(ValueError, match="FILE_CHECKSUM_MISMATCH"):
        restore_workspace(archive, destination, file_hash(archive))
    assert not destination.exists()
    assert (root / "studio.db").is_file()


def test_rejects_unknown_database_schema(tmp_path):
    root = tmp_path / "test"
    store = Store(root)
    with store.connect(write=True) as db:
        db.execute("UPDATE meta SET value='99' WHERE key='schema'")
    with pytest.raises(ValueError, match="DATABASE_VERSION_UNSUPPORTED"):
        snapshot(root, tmp_path / "archive.zip")
    assert not (tmp_path / "archive.zip").exists()
    with sqlite3.connect(root / "studio.db") as db:
        assert (
            db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0]
            == "99"
        )


def test_restore_does_not_remove_new_directory_taken_by_a_launcher(
    tmp_path, monkeypatch
):
    root = tmp_path / "source"
    archive, other = tmp_path / "snapshot.zip", tmp_path / "new"
    Store(root)
    digest = snapshot(root, archive)["sha256"]

    def concurrent_launcher(path):
        (path / "in-use").write_text("started")
        raise WorkspaceBusy()

    monkeypatch.setattr("neurostudio.backup.workspace_lock", concurrent_launcher)
    with pytest.raises(WorkspaceBusy):
        restore_workspace(archive, other, digest)
    assert (other / "in-use").read_text() == "started"
