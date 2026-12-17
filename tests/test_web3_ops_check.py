"""Read-only operational health check CLI, backup verification, and threshold tests (#101)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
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

    # 1. Stale backup alert & CLI exit code 2 (legacy ZIP without created_at uses mtime estimate).
    legacy_dir = tmp_path / "legacy_backups"
    legacy_dir.mkdir()
    legacy_zip = legacy_dir / "legacy.zip"
    with zipfile.ZipFile(archive) as src_z, zipfile.ZipFile(legacy_zip, "w") as dst_z:
        for name in src_z.namelist():
            data = src_z.read(name)
            if name == "BACKUP_MANIFEST.json":
                manifest = json.loads(data)
                manifest.pop("created_at", None)
                data = json.dumps(manifest).encode("utf-8")
            dst_z.writestr(name, data)
    stale_time = now - 30 * 3600.0
    os.utime(legacy_zip, (stale_time, stale_time))
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "neurostudio.maintenance",
            "check",
            "--data-dir",
            str(ws),
            "--backup-dir",
            str(legacy_dir),
            "--min-free-mib",
            "1",
        ],
        env={**os.environ, "NEUROSTUDIO_OPS_MAX_BACKUP_AGE_HOURS": "24"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 2
    legacy_report = json.loads(proc.stdout)
    assert {a["code"] for a in legacy_report["alerts"]} == {"BACKUP_STALE"}
    assert legacy_report["backup"]["timestamp_source"] == "file_mtime_estimated"
    assert legacy_report["backup"]["timestamp_estimated"] is True
    assert "mtime" in legacy_report["backup"]["timestamp_note"]

    # Tamper sidecar sha256 on fresh manifest-timestamped archive -> BACKUP_SIDECAR_MISMATCH.
    sidecar = Path(str(archive) + ".sha256")
    sidecar.write_text("0" * 64 + "  latest.zip\n", encoding="utf-8")
    r_sidecar = ops_check.inspect_workspace(
        ws, backup_dir=backups, thresholds=ops_check.OpsThresholds(min_free_mib=1.0)
    )
    assert not r_sidecar["ok"] and {a["code"] for a in r_sidecar["alerts"]} == {"BACKUP_SIDECAR_MISMATCH"}
    sidecar.unlink()

    # Corrupt a ZIP entry -> BACKUP_CHECKSUM_MISMATCH without modifying studio.db.
    corrupt_dir = tmp_path / "corrupt_backups"
    corrupt_dir.mkdir()
    corrupt_zip = corrupt_dir / "corrupt.zip"
    with zipfile.ZipFile(archive) as src_z, zipfile.ZipFile(corrupt_zip, "w") as dst_z:
        for name in src_z.namelist():
            data = src_z.read(name)
            if name == "studio.db":
                data = b"tampered" + data[8:]
            dst_z.writestr(name, data)
    r_corrupt = ops_check.inspect_workspace(
        ws, backup_dir=corrupt_dir, thresholds=ops_check.OpsThresholds(min_free_mib=1.0), now=now + 11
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


def test_ops_check_copied_stale_zip_with_fresh_mtime_still_alerts_backup_stale(tmp_path):
    """Regression for #101 review: copying an old ZIP with a fresh mtime must not mask BACKUP_STALE."""
    ws, backups, archive, _, now = _setup_healthy_workspace(tmp_path)
    future_now = now + 30 * 3600.0

    # Original archive at T + 30h triggers BACKUP_STALE using manifest UTC created_at.
    r_orig = ops_check.inspect_workspace(
        ws,
        backup_dir=backups,
        thresholds=ops_check.OpsThresholds(min_free_mib=1.0, max_backup_age_hours=26.0),
        now=future_now,
    )
    assert r_orig["ok"] is False
    assert {a["code"] for a in r_orig["alerts"]} == {"BACKUP_STALE"}
    assert r_orig["backup"]["timestamp_source"] == "manifest_utc"
    assert r_orig["backup"]["timestamp_estimated"] is False
    assert r_orig["backup"]["created_at"] is not None
    assert r_orig["backup"]["age_hours"] >= 29.9

    # Copy exact ZIP to a new filename with brand-new mtime == future_now (same SHA-256).
    copied = backups / "zzzz_synced_copy.zip"
    shutil.copyfile(archive, copied)
    os.utime(copied, (future_now, future_now))
    Path(str(copied) + ".sha256").write_text(f"{file_hash(copied)}  {copied.name}\n", encoding="utf-8")

    r_copied = ops_check.inspect_workspace(
        ws,
        backup_dir=backups,
        thresholds=ops_check.OpsThresholds(min_free_mib=1.0, max_backup_age_hours=26.0),
        now=future_now,
    )
    assert r_copied["ok"] is False
    assert {a["code"] for a in r_copied["alerts"]} == {"BACKUP_STALE"}
    assert r_copied["backup"]["timestamp_source"] == "manifest_utc"
    assert r_copied["backup"]["age_hours"] >= 29.9


def test_backup_time_outliers_do_not_hide_the_latest_usable_backup(tmp_path):
    ws, backups, archive, _, now = _setup_healthy_workspace(tmp_path)
    checked_at = now + 30 * 3600

    def check():
        return ops_check.inspect_workspace(
            ws, backup_dir=backups, now=checked_at, thresholds=ops_check.OpsThresholds(min_free_mib=1)
        )

    def write_time(value):
        with zipfile.ZipFile(archive) as src, zipfile.ZipFile(backups / "clock.zip", "w") as dst:
            for name in src.namelist():
                data = src.read(name)
                if name == "BACKUP_MANIFEST.json":
                    data = json.dumps({**json.loads(data), "created_at": value}).encode()
                dst.writestr(name, data)

    write_time(datetime.fromtimestamp(checked_at + 7200, timezone.utc).isoformat())
    report = check()
    assert not report["ok"]
    assert {a["code"] for a in report["alerts"]} == {"BACKUP_TIMESTAMP_FUTURE", "BACKUP_STALE"}
    assert report["backup"]["latest_file"] == archive.name
    assert report["backup"]["age_hours"] >= 29.9

    # Small clock differences are tolerated, with an explicit zero-skew option.
    write_time(datetime.fromtimestamp(checked_at + 5, timezone.utc).isoformat())
    assert check()["ok"]
    strict = ops_check.inspect_workspace(
        ws, backup_dir=backups, now=checked_at,
        thresholds=ops_check.OpsThresholds(min_free_mib=1, max_backup_clock_skew_seconds=0),
    )
    assert {a["code"] for a in strict["alerts"]} == {"BACKUP_TIMESTAMP_FUTURE", "BACKUP_STALE"}

    # An invalid explicit timestamp must not silently fall back to mtime.
    write_time("0001-01-01T03:00:00+07:00")
    assert {a["code"] for a in check()["alerts"]} == {"BACKUP_TIMESTAMP_INVALID", "BACKUP_STALE"}
    archive.unlink()
    only_invalid = check()
    assert only_invalid["backup"]["present"]
    assert only_invalid["backup"]["age_hours"] is None
    assert {a["code"] for a in only_invalid["alerts"]} == {"BACKUP_TIMESTAMP_INVALID"}


def test_ops_check_closed_store_creates_no_wal_shm_and_succeeds_in_readonly_dir(tmp_path):
    """Regression for #101 review: checking a freshly closed Store(tmp) must never create -wal/-shm."""
    from neurostudio.storage import Store

    closed_ws = tmp_path / "closed_ws"
    Store(closed_ws)
    # Verify preconditions: only studio.db exists, no -wal or -shm files yet.
    assert sorted(p.name for p in closed_ws.iterdir()) == ["studio.db"]
    db_file = closed_ws / "studio.db"
    before_hash = file_hash(db_file)

    # 1. Writable directory: fresh process check leaves directory strictly unchanged (zero -wal/-shm).
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "neurostudio.maintenance",
            "check",
            "--data-dir",
            str(closed_ws),
            "--min-free-mib",
            "1",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    report = json.loads(proc.stdout)
    assert report["ok"] is True
    assert report["database"]["read_mode"] == "immutable_closed"
    assert report["database"]["quick_check"] == "ok"
    assert sorted(p.name for p in closed_ws.iterdir()) == ["studio.db"]
    assert file_hash(db_file) == before_hash

    # 2. Read-only directory permissions: still passes with zero sidecar creation.
    orig_mode = closed_ws.stat().st_mode
    try:
        os.chmod(closed_ws, 0o555)
        proc_ro = subprocess.run(
            [
                sys.executable,
                "-m",
                "neurostudio.maintenance",
                "check",
                "--data-dir",
                str(closed_ws),
                "--min-free-mib",
                "1",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc_ro.returncode == 0, proc_ro.stderr + proc_ro.stdout
        report_ro = json.loads(proc_ro.stdout)
        assert report_ro["ok"] is True
        assert report_ro["database"]["read_mode"] == "immutable_closed"
        assert sorted(p.name for p in closed_ws.iterdir()) == ["studio.db"]
    finally:
        os.chmod(closed_ws, orig_mode)


def test_ops_check_static_wal_without_shm_never_writes_to_source(tmp_path, monkeypatch):
    from neurostudio.storage import Store

    live = tmp_path / "live"
    snapshot_dir = tmp_path / "snapshot"
    snapshot_dir.mkdir()
    Store(live)
    db = sqlite3.connect(live / "studio.db")
    try:
        db.execute("PRAGMA wal_autocheckpoint=0")
        db.execute(
            "INSERT INTO jobs (id,kind,state,spec,created,updated) "
            "VALUES ('wal_only','explain','QUEUED','{}',?,?)",
            (time.time(), time.time()),
        )
        db.commit()
        for name in ("studio.db", "studio.db-wal"):
            shutil.copyfile(live / name, snapshot_dir / name)
    finally:
        db.close()

    def contents():
        return {p.name: (file_hash(p), p.stat().st_mtime_ns) for p in snapshot_dir.iterdir()}

    expected = contents()
    try:
        for mode in (0o755, 0o555):
            snapshot_dir.chmod(mode)
            result = subprocess.run(
                [sys.executable, "-m", "neurostudio.maintenance", "check",
                 "--data-dir", str(snapshot_dir), "--min-free-mib", "1"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            assert result.returncode == 0, result.stderr + result.stdout
            report = json.loads(result.stdout)
            assert report["queue"]["queued"] == 1
            assert contents() == expected
            assert report["database"]["read_mode"] == "ro_wal_snapshot"
    finally:
        snapshot_dir.chmod(0o755)

    # A writer starting mid-copy must not produce a reassuring but stale report.
    copyfile = shutil.copyfile

    def writer_started(src, dst):
        saved = copyfile(src, dst)
        if src.name == "studio.db-wal":
            (snapshot_dir / "studio.db-shm").touch()
        return saved

    monkeypatch.setattr(ops_check.shutil, "copyfile", writer_started)
    report = ops_check.inspect_workspace(snapshot_dir, thresholds=ops_check.OpsThresholds(min_free_mib=1))
    assert not report["ok"]
    assert {a["code"] for a in report["alerts"]} == {"DATABASE_SNAPSHOT_UNAVAILABLE"}


def test_ops_check_reads_live_wal_and_distinguishes_shm_permission_from_corruption(tmp_path, monkeypatch):
    """Regression for #101 review: active WAL data must be read, and SHM permission != DB corruption."""
    from neurostudio.storage import Store

    live_ws = tmp_path / "live_ws"
    Store(live_ws)
    db_file = live_ws / "studio.db"

    # Hold an open WAL writer with autocheckpoint disabled so a new QUEUED job lives only in -wal.
    conn = sqlite3.connect(db_file)
    try:
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute(
            "INSERT INTO jobs(id, kind, state, spec, project_id, parent_id, created, updated, idempotency, error, owner_id) "
            "VALUES('waljob1', 'explain', 'QUEUED', '{}', NULL, NULL, ?, ?, NULL, NULL, NULL)",
            (time.time(), time.time()),
        )
        conn.commit()
        wal_file = Path(str(db_file) + "-wal")
        assert wal_file.is_file() and wal_file.stat().st_size > 0

        report = ops_check.inspect_workspace(
            live_ws, thresholds=ops_check.OpsThresholds(min_free_mib=1.0)
        )
        assert report["ok"] is True
        assert report["database"]["read_mode"] == "ro_wal"
        assert report["queue"]["queued"] == 1

        # Simulate read-only directory rejecting SHM creation on an active WAL DB.
        def _deny_shm(*args, **kwargs):
            raise sqlite3.OperationalError("attempt to write a readonly database")

        monkeypatch.setattr(ops_check, "_query_database_metrics", _deny_shm)
        r_perm = ops_check.inspect_workspace(
            live_ws, thresholds=ops_check.OpsThresholds(min_free_mib=1.0)
        )
        assert r_perm["ok"] is False
        assert {a["code"] for a in r_perm["alerts"]} == {"DATABASE_SHM_PERMISSION"}
        assert r_perm["database"]["read_mode"] == "ro_wal_permission_denied"
    finally:
        conn.close()

    # Real corruption (invalid SQLite bytes) still reports DATABASE_UNHEALTHY.
    monkeypatch.undo()
    corrupt_ws = tmp_path / "corrupt_ws"
    corrupt_ws.mkdir()
    (corrupt_ws / "studio.db").write_bytes(b"NOT A REAL SQLITE DATABASE HEADER" * 10)
    r_bad = ops_check.inspect_workspace(
        corrupt_ws, thresholds=ops_check.OpsThresholds(min_free_mib=1.0)
    )
    assert r_bad["ok"] is False
    assert {a["code"] for a in r_bad["alerts"]} == {"DATABASE_UNHEALTHY"}
