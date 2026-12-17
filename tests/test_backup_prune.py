"""Backup retention pruning and Linux staging systemd/checklist tests (#110)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from neurostudio.api import create_app
from neurostudio.maintenance import snapshot
from neurostudio.ops_check import prune_backups

ROOT = Path(__file__).resolve().parents[1]


def _make_dated_backup(
    source_ws: Path,
    dest_zip: Path,
    *,
    created_dt: datetime | str | None,
    with_sidecar: bool = True,
) -> Path:
    info = snapshot(source_ws, dest_zip)
    # Rewrite BACKUP_MANIFEST.json with controlled UTC created_at for deterministic retention tests.
    temp_zip = dest_zip.with_suffix(".zip.tmp")
    with zipfile.ZipFile(dest_zip) as src, zipfile.ZipFile(temp_zip, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in src.namelist():
            data = src.read(name)
            if name == "BACKUP_MANIFEST.json":
                manifest = json.loads(data)
                if created_dt is None:
                    manifest.pop("created_at", None)
                elif isinstance(created_dt, str):
                    manifest["created_at"] = created_dt
                else:
                    manifest["created_at"] = created_dt.isoformat()
                data = json.dumps(manifest).encode("utf-8")
            dst.writestr(name, data)
    os.replace(temp_zip, dest_zip)
    from neurostudio.util import file_hash

    digest = file_hash(dest_zip)
    assert len(digest) == len(info["sha256"]) == 64
    if with_sidecar:
        Path(str(dest_zip) + ".sha256").write_text(f"{digest}  {dest_zip.name}\n", encoding="utf-8")
    return dest_zip


def test_prune_never_deletes_newest_valid_even_if_very_old(tmp_path):
    ws = tmp_path / "ws"
    backups = tmp_path / "backups"
    backups.mkdir()
    create_app(ws, accounts=False, start_worker=False)
    now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

    # Single valid archive 400 days old must NEVER be pruned even with keep_days=14, min_keep=1.
    only_zip = _make_dated_backup(ws, backups / "only-old.zip", created_dt=now - timedelta(days=400))
    res = prune_backups(backups, keep_days=14, min_keep=1, dry_run=False, now=now.timestamp())
    assert res["ok"] is True
    assert res["pruned_count"] == 0
    assert res["kept"][0]["file"] == "only-old.zip"
    assert res["kept"][0]["reason"] == "newest_valid"
    assert only_zip.is_file()


def test_prune_respects_min_keep_ignores_corrupt_and_cleans_sidecar(tmp_path):
    ws = tmp_path / "ws"
    backups = tmp_path / "backups"
    backups.mkdir()
    create_app(ws, accounts=False, start_worker=False)
    now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

    z_new = _make_dated_backup(ws, backups / "b-05d.zip", created_dt=now - timedelta(days=5))
    z_mid = _make_dated_backup(ws, backups / "b-20d.zip", created_dt=now - timedelta(days=20))
    z_old1 = _make_dated_backup(ws, backups / "b-30d.zip", created_dt=now - timedelta(days=30))
    z_old2 = _make_dated_backup(ws, backups / "b-45d.zip", created_dt=now - timedelta(days=45))

    # Corrupt ZIP must NOT count toward min_keep=2 (which would otherwise protect fewer valid archives).
    corrupt = backups / "corrupt-01d.zip"
    corrupt.write_bytes(b"not-a-valid-zip")

    dry = prune_backups(backups, keep_days=14, min_keep=2, dry_run=True, now=now.timestamp())
    assert dry["dry_run"] is True
    assert dry["valid_count"] == 4
    assert [x["file"] for x in dry["kept"]] == ["b-05d.zip", "b-20d.zip"]
    assert [x["file"] for x in dry["pruned"]] == ["b-30d.zip", "b-45d.zip"]
    assert dry["skipped"] == [{"file": "corrupt-01d.zip", "files_checked": 0, "reason": "BACKUP_ARCHIVE_UNREADABLE"}]
    assert z_old1.is_file() and z_old2.is_file() and corrupt.is_file()

    real = prune_backups(backups, keep_days=14, min_keep=2, dry_run=False, now=now.timestamp())
    assert real["pruned_count"] == 2
    assert z_new.is_file() and z_mid.is_file()
    assert not z_old1.exists() and not Path(str(z_old1) + ".sha256").exists()
    assert not z_old2.exists() and not Path(str(z_old2) + ".sha256").exists()
    assert corrupt.is_file()


def test_prune_rejects_bad_arguments_and_cli_works(tmp_path):
    ws = tmp_path / "ws"
    backups = tmp_path / "backups"
    backups.mkdir()
    create_app(ws, accounts=False, start_worker=False)
    now = datetime.now(timezone.utc)
    _make_dated_backup(ws, backups / "fresh.zip", created_dt=now)

    with pytest.raises(ValueError, match="PRUNE_INVALID_KEEP_DAYS"):
        prune_backups(backups, keep_days=0, min_keep=1)
    with pytest.raises(ValueError, match="PRUNE_INVALID_MIN_KEEP"):
        prune_backups(backups, keep_days=14, min_keep=0)
    with pytest.raises(ValueError, match="BACKUP_DIR_INVALID"):
        prune_backups(tmp_path / "missing-dir", keep_days=14, min_keep=1)

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "neurostudio.maintenance",
            "prune-backups",
            "--backup-dir",
            str(backups),
            "--keep-days",
            "14",
            "--min-keep",
            "3",
            "--dry-run",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = json.loads(proc.stdout)
    assert out["ok"] is True and out["dry_run"] is True and out["valid_count"] == 1


def test_deploy_systemd_units_and_staging_script_present_and_hardened():
    ops_svc = (ROOT / "docs" / "deploy" / "neurostudio-ops-check.service").read_text(encoding="utf-8")
    ops_timer = (ROOT / "docs" / "deploy" / "neurostudio-ops-check.timer").read_text(encoding="utf-8")
    bak_svc = (ROOT / "docs" / "deploy" / "neurostudio-backup.service").read_text(encoding="utf-8")
    bak_timer = (ROOT / "docs" / "deploy" / "neurostudio-backup.timer").read_text(encoding="utf-8")
    rehearsal = (ROOT / "scripts" / "staging_rehearsal.sh").read_text(encoding="utf-8")

    assert "NoNewPrivileges=yes" in ops_svc and "ProtectSystem=strict" in ops_svc
    assert "ReadOnlyPaths=/var/lib/neurostudio /var/backups/neurostudio" in ops_svc
    assert "neurostudio-maintenance check" in ops_svc
    assert "OnUnitActiveSec=15min" in ops_timer

    assert "NoNewPrivileges=yes" in bak_svc and "UMask=0077" in bak_svc
    assert "neurostudio-maintenance prune-backups" in bak_svc
    assert "OnCalendar=" in bak_timer

    assert "staging" in rehearsal.lower()
    assert "load_rehearsal.py" in rehearsal


@pytest.mark.parametrize("minimum", [1, 2])
def test_untrusted_dates_never_displace_verified_backups(tmp_path, minimum):
    from neurostudio.ops_check import inspect_workspace

    ws = tmp_path / "ws"
    backups = tmp_path / "backups"
    backups.mkdir()
    create_app(ws, accounts=False, start_worker=False)
    now = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)

    def prune(dry):
        return prune_backups(backups, keep_days=14, min_keep=minimum,
                             dry_run=dry, now=now.timestamp())

    for name, date in [
        ("future", now + timedelta(days=365)),
        ("edge", now + timedelta(seconds=301)),
        ("invalid", "wrong"),
        ("legacy", None),
    ]:
        z = _make_dated_backup(ws, backups / f"{name}.zip", created_dt=date)
        os.utime(z, (now.timestamp(), now.timestamp()))
    original = {p: p.read_bytes() for p in backups.iterdir()}
    for dry in (True, False):
        report = prune(dry)
        assert report["valid_count"] == report["pruned_count"] == 0
        assert len(report["skipped"]) == 4
    for days in (20, 30):
        _make_dated_backup(ws, backups / f"{days}.zip", created_dt=now - timedelta(days=days))
    ops = inspect_workspace(ws, backup_dir=backups, now=now.timestamp())
    assert ops["backup"]["latest_file"] == "20.zip"
    assert ops["backup"]["age_hours"] == 480
    for dry in (True, False):
        report = prune(dry)
        assert report["valid_count"] == 2
        assert report["kept"][0]["file"] == "20.zip"
        assert report["pruned_count"] == 2 - minimum
        assert (backups / "30.zip").exists() == (dry or minimum == 2)
        assert all(p.read_bytes() == data for p, data in original.items())
    _make_dated_backup(ws, backups / "limit.zip", created_dt=now + timedelta(seconds=300))
    assert prune(True)["kept"][0]["file"] == "limit.zip"
    assert inspect_workspace(ws, backup_dir=backups, now=now.timestamp())["backup"]["latest_file"] == "limit.zip"


def test_scheduled_backup_does_not_clobber_existing_checksums(tmp_path):
    from neurostudio.util import file_hash

    ws = tmp_path / "ws"
    create_app(ws, accounts=False, start_worker=False)
    archive = tmp_path / "scheduled.zip"
    sidecar = tmp_path / "scheduled.zip.sha256"
    cmd = [sys.executable, "-m", "neurostudio.maintenance", "backup", "--data-dir",
           str(ws), "--output", str(archive), "--write-sha256"]
    subprocess.run(cmd, check=True)
    digest = file_hash(archive)
    assert sidecar.read_text().split() == [digest, archive.name]
    sidecar.write_text("existing")
    assert subprocess.run(cmd).returncode != 0
    assert file_hash(archive) == digest
    assert sidecar.read_text() == "existing"
    archive.unlink()
    assert subprocess.run(cmd).returncode != 0
    assert sidecar.read_text() == "existing"
