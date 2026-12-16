"""Read-only operational health check CLI, backup verification, and threshold tests (#101)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import zipfile

from neurostudio import ops_check
from neurostudio.api import create_app
from neurostudio.core.templates import template
from neurostudio.maintenance import snapshot
from neurostudio.util import file_hash
from test_account_workspace import API, account


def _setup_healthy_workspace(tmp_path: Path):
    ws = tmp_path / "ws"
    backups = tmp_path / "backups"
    backups.mkdir()

    app = create_app(ws, accounts=True, start_worker=False)
    store = app.state.store
    with account(app, "ops_alice") as a:
        owner_id = a.headers["X-Neuro-Account"]
        a.post(
            API + "/projects",
            json=dict(template("iris").model_dump(), name="SensitiveProjectTitleOps"),
        )
    owner_ws = store.for_owner(owner_id)
    now = time.time()
    j = owner_ws.enqueue("profile", {})
    assert store.claim(j["id"])
    owner_ws.state(j["id"], "COMPLETED", compute_seconds=1.5)

    archive = backups / "latest.zip"
    info = snapshot(ws, archive)
    Path(str(archive) + ".sha256").write_text(f"{info['sha256']}  latest.zip\n", encoding="utf-8")
    return ws, backups, archive, owner_ws, now


def test_ops_check_healthy_and_strictly_read_only_without_pii(tmp_path):
    ws, backups, archive, _, _ = _setup_healthy_workspace(tmp_path)
    db_file = ws / "studio.db"
    before_hash = file_hash(db_file)
    before_mtime = db_file.stat().st_mtime_ns
    dir_entries_before = sorted(p.name for p in ws.iterdir())

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "neurostudio.maintenance",
            "check",
            "--data-dir",
            str(ws),
            "--backup-dir",
            str(backups),
            "--min-free-mib",
            "1",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    report = json.loads(proc.stdout)
    assert report["schema"] == "neurostudio-ops-check-v1"
    assert report["ok"] is True
    assert report["alerts"] == []
    assert report["database"]["quick_check"] == "ok"
    assert report["database"]["schema"] == "2"
    assert report["backup"]["present"] is True
    assert report["backup"]["latest_file"] == archive.name
    assert report["backup"]["checksum_ok"] is True
    assert report["backup"]["sidecar_sha256_ok"] is True

    # Strictly read-only: SQLite file bytes and timestamps are untouched, zero WAL/shm added.
    assert file_hash(db_file) == before_hash
    assert db_file.stat().st_mtime_ns == before_mtime
    assert sorted(p.name for p in ws.iterdir()) == dir_entries_before

    # Zero PII or user project metadata in CLI output.
    for forbidden in ("ops_alice", "ops_alice@example.org", "SensitiveProjectTitleOps"):
        assert forbidden not in proc.stdout


def test_ops_check_backup_alerts_and_cli_exit_code_2(tmp_path):
    ws, backups, archive, _, now = _setup_healthy_workspace(tmp_path)

    # 1. Stale backup alert & CLI exit code 2 (env threshold fallback tested too).
    stale_time = now - 30 * 3600.0
    os.utime(archive, (stale_time, stale_time))
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "neurostudio.maintenance",
            "check",
            "--data-dir",
            str(ws),
            "--backup-dir",
            str(backups),
            "--min-free-mib",
            "1",
        ],
        env={**os.environ, "NEUROSTUDIO_OPS_MAX_BACKUP_AGE_HOURS": "24"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 2
    assert {a["code"] for a in json.loads(proc.stdout)["alerts"]} == {"BACKUP_STALE"}

    # Reset mtime to fresh and tamper sidecar sha256 -> BACKUP_SIDECAR_MISMATCH.
    os.utime(archive, (now, now))
    sidecar = Path(str(archive) + ".sha256")
    sidecar.write_text("0" * 64 + "  latest.zip\n", encoding="utf-8")
    r_sidecar = ops_check.inspect_workspace(
        ws, backup_dir=backups, thresholds=ops_check.OpsThresholds(min_free_mib=1.0)
    )
    assert not r_sidecar["ok"] and {a["code"] for a in r_sidecar["alerts"]} == {"BACKUP_SIDECAR_MISMATCH"}
    sidecar.unlink()

    # Corrupt a ZIP entry -> BACKUP_CHECKSUM_MISMATCH without modifying studio.db.
    corrupt_zip = backups / "corrupt.zip"
    with zipfile.ZipFile(archive) as src_z, zipfile.ZipFile(corrupt_zip, "w") as dst_z:
        for name in src_z.namelist():
            data = src_z.read(name)
            if name == "studio.db":
                data = b"tampered" + data[8:]
            dst_z.writestr(name, data)
    os.utime(corrupt_zip, (now + 10, now + 10))
    r_corrupt = ops_check.inspect_workspace(
        ws, backup_dir=backups, thresholds=ops_check.OpsThresholds(min_free_mib=1.0), now=now + 11
    )
    assert not r_corrupt["ok"] and "BACKUP_CHECKSUM_MISMATCH" in {a["code"] for a in r_corrupt["alerts"]}

    # Empty backup directory -> BACKUP_MISSING.
    empty_dir = tmp_path / "empty_backups"
    empty_dir.mkdir()
    r_missing = ops_check.inspect_workspace(
        ws, backup_dir=empty_dir, thresholds=ops_check.OpsThresholds(min_free_mib=1.0)
    )
    assert not r_missing["ok"] and {a["code"] for a in r_missing["alerts"]} == {"BACKUP_MISSING"}


def test_ops_check_queue_pending_disk_inodes_and_broker_thresholds(tmp_path, monkeypatch):
    ws, backups, archive, owner_ws, _ = _setup_healthy_workspace(tmp_path)
    store_db = ws / "studio.db"
    before_hash = file_hash(store_db)
    store = create_app(ws, accounts=True, start_worker=False).state.store
    owner_ws = store.for_owner(owner_ws.owner_id)

    # Create deep queue + high p95 wait + high failure/timeout rate + pending_removals backlog.
    base_now = time.time()
    for _ in range(3):
        j = owner_ws.enqueue("profile", {})
        assert store.claim(j["id"])
        owner_ws.state(j["id"], "FAILED", "TIMEOUT: exceeded", compute_seconds=2.0)

    # Two waiting jobs queued long ago.
    for _ in range(2):
        owner_ws.enqueue("explain", {})

    with store.connect(write=True) as db:
        db.execute("UPDATE job_compute SET queued_at=? WHERE terminal_state IS NULL", (base_now - 900.0,))
        db.executemany(
            "INSERT INTO pending_removals(path, owner_id) VALUES(?, ?)",
            [(f"runs/{i:032x}", owner_ws.owner_id) for i in range(4)],
        )

    monkeypatch.setattr(
        ops_check.shutil,
        "disk_usage",
        lambda _: SimpleNamespace(free=100 * 1024**2, total=1000 * 1024**2, used=900 * 1024**2),
    )
    monkeypatch.setattr(
        ops_check,
        "_read_inodes",
        lambda _: {"free_inodes": 5, "total_inodes": 1000, "free_inodes_percent": 0.5},
    )
    monkeypatch.setattr(ops_check.broker_client, "available", lambda _: False)

    thresholds = ops_check.OpsThresholds(
        max_queue_depth=1,
        max_wait_p95_seconds=60.0,
        max_failure_rate=0.2,
        min_failure_samples=3,
        max_pending_removals=2,
        min_free_mib=500.0,
        min_free_inodes_percent=5.0,
        max_backup_age_hours=24.0,
    )
    report = ops_check.inspect_workspace(
        ws,
        backup_dir=backups,
        worker_socket=tmp_path / "missing.sock",
        thresholds=thresholds,
        now=base_now,
    )
    codes = {a["code"] for a in report["alerts"]}
    assert report["ok"] is False
    assert {
        "QUEUE_DEPTH_HIGH",
        "QUEUE_WAIT_P95_HIGH",
        "JOB_FAILURE_RATE_HIGH",
        "PENDING_REMOVALS_HIGH",
        "DISK_SPACE_LOW",
        "DISK_INODES_LOW",
        "BROKER_UNAVAILABLE",
    } <= codes
    assert report["queue"]["recent_timeout"] == 3
    assert report["pending_removals"] == 4
    # Read-only check never wrote to studio.db after our test setup finished.
    before_check_hash = file_hash(store_db)
    ops_check.inspect_workspace(ws, thresholds=thresholds, now=base_now)
    assert file_hash(store_db) == before_check_hash
    assert before_hash != before_check_hash  # test setup mutated db prior to check
