"""Read-only operational health and backup verification for administrators.

Never exposes personal data, project/dataset names, or HTTP endpoints, and never
modifies SQLite databases or workspace files.
"""

from __future__ import annotations

from contextlib import closing, nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import time
import zipfile

from . import broker_client
from .backup import FORMAT as BACKUP_FORMAT, backup_lock, validate_snapshot_manifest
from .util import file_hash

_SHA256_RE = re.compile(r"([a-f0-9]{64})")


@dataclass(frozen=True)
class OpsThresholds:
    window_hours: float = 24.0
    max_queue_depth: int = 20
    max_wait_p95_seconds: float = 300.0
    max_failure_rate: float = 0.25
    min_failure_samples: int = 5
    max_pending_removals: int = 10
    min_free_mib: float = 1024.0
    min_free_inodes_percent: float = 10.0
    max_backup_age_hours: float = 26.0
    max_backup_clock_skew_seconds: float = 300.0

    @classmethod
    def from_env(cls, **overrides) -> OpsThresholds:
        specs = (
            ("window_hours", "NEUROSTUDIO_OPS_WINDOW_HOURS", float, 24.0),
            ("max_queue_depth", "NEUROSTUDIO_OPS_MAX_QUEUE_DEPTH", int, 20),
            ("max_wait_p95_seconds", "NEUROSTUDIO_OPS_MAX_WAIT_P95_SECONDS", float, 300.0),
            ("max_failure_rate", "NEUROSTUDIO_OPS_MAX_FAILURE_RATE", float, 0.25),
            ("min_failure_samples", "NEUROSTUDIO_OPS_MIN_FAILURE_SAMPLES", int, 5),
            ("max_pending_removals", "NEUROSTUDIO_OPS_MAX_PENDING_REMOVALS", int, 10),
            ("min_free_mib", "NEUROSTUDIO_OPS_MIN_FREE_MIB", float, 1024.0),
            ("min_free_inodes_percent", "NEUROSTUDIO_OPS_MIN_FREE_INODES_PERCENT", float, 10.0),
            ("max_backup_age_hours", "NEUROSTUDIO_OPS_MAX_BACKUP_AGE_HOURS", float, 26.0),
            ("max_backup_clock_skew_seconds", "NEUROSTUDIO_OPS_MAX_BACKUP_CLOCK_SKEW_SECONDS", float, 300.0),
        )
        resolved = {}
        for field, env_key, cast, default in specs:
            raw = overrides.get(field)
            if raw is None:
                raw = os.environ.get(env_key)
            val = cast(raw) if raw is not None else default
            if (isinstance(val, float) and not math.isfinite(val)) or val < 0:
                raise ValueError(f"OPS_THRESHOLD_INVALID: {field}")
            resolved[field] = val
        return cls(**resolved)


def _percentile_95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return round(ordered[idx], 3)


def _read_inodes(path: Path) -> dict:
    if not hasattr(os, "statvfs"):
        return {
            "free_inodes": None,
            "total_inodes": None,
            "free_inodes_percent": None,
        }
    st = os.statvfs(path)
    total = int(getattr(st, "f_files", 0) or 0)
    free = int(getattr(st, "f_favail", 0) or 0)
    pct = round(100.0 * free / total, 2) if total > 0 else None
    return {
        "free_inodes": free if total > 0 else None,
        "total_inodes": total if total > 0 else None,
        "free_inodes_percent": pct,
    }


def _verify_backup_archive(archive: Path) -> tuple[bool, int, str | None]:
    """Stream every ZIP entry against BACKUP_MANIFEST.json without extracting to disk."""
    try:
        with zipfile.ZipFile(archive) as zf:
            names = set(zf.namelist())
            if "BACKUP_MANIFEST.json" not in names:
                return False, 0, "BACKUP_MANIFEST_MISSING"
            manifest = json.loads(zf.read("BACKUP_MANIFEST.json"))
            if (
                not isinstance(manifest, dict)
                or manifest.get("format") != BACKUP_FORMAT
                or not isinstance(manifest.get("files"), dict)
                or "studio.db" not in manifest["files"]
            ):
                return False, 0, "BACKUP_MANIFEST_INVALID"
            try:
                files = validate_snapshot_manifest(manifest)
            except ValueError as exc:
                return False, 0, str(exc).split(":", 1)[0]
            if names - {"BACKUP_MANIFEST.json"} != set(files):
                return False, len(files), "BACKUP_MANIFEST_MISMATCH"
            checked = 0
            for name, expected_sha in files.items():
                digest = hashlib.sha256()
                with zf.open(name) as stream:
                    while block := stream.read(1024**2):
                        digest.update(block)
                if digest.hexdigest() != expected_sha:
                    return False, checked + 1, "BACKUP_ENTRY_CHECKSUM_MISMATCH"
                checked += 1
            return True, checked, None
    except (zipfile.BadZipFile, json.JSONDecodeError, KeyError, OSError, UnicodeError):
        return False, 0, "BACKUP_ARCHIVE_UNREADABLE"


def _parse_manifest_timestamp(raw: object) -> tuple[float, str] | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        utc = parsed.astimezone(timezone.utc)
        return utc.timestamp(), utc.isoformat().replace("+00:00", "Z")
    except (ValueError, OverflowError, OSError):
        return None


def _read_backup_timestamp(archive: Path, now: float, skew: float) -> tuple[float | None, str | None, str]:
    """Only manifest dates qualify for retention. Legacy mtime is diagnostic only."""
    try:
        with zipfile.ZipFile(archive) as zf:
            manifest = json.loads(zf.read("BACKUP_MANIFEST.json"))
        if not isinstance(manifest, dict):
            return None, None, "BACKUP_MANIFEST_INVALID"
        if "created_at" not in manifest:
            stamp, iso, source = archive.stat().st_mtime, None, "file_mtime_estimated"
        else:
            parsed = _parse_manifest_timestamp(manifest["created_at"])
            if parsed is None:
                return None, None, "BACKUP_TIMESTAMP_INVALID"
            stamp, iso = parsed
            source = "manifest_utc"
        if stamp > now + skew:
            return None, None, "BACKUP_TIMESTAMP_FUTURE"
        return stamp, iso, source
    except (zipfile.BadZipFile, ValueError, KeyError, OSError, RuntimeError):
        return None, None, "BACKUP_ARCHIVE_UNREADABLE"


def _has_sqlite_header(db_path: Path) -> bool:
    try:
        with db_path.open("rb") as fh:
            return fh.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def _is_shm_permission_error(exc: sqlite3.Error, root: Path, db_path: Path) -> bool:
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    msg = str(exc).lower()
    if not any(token in msg for token in ("readonly", "unable to open database file", "permission")):
        return False
    if not _has_sqlite_header(db_path):
        return False
    return not os.access(root, os.W_OK) or "readonly" in msg


def _query_database_metrics(
    db_path: Path,
    *,
    immutable: bool,
    now_ts: float,
    thresholds: OpsThresholds,
) -> tuple[dict, dict, int]:
    uri = db_path.as_uri() + ("?mode=ro&immutable=1" if immutable else "?mode=ro")
    db_report = {
        "exists": True,
        "schema": None,
        "quick_check": None,
        "read_mode": "immutable_closed" if immutable else "ro_wal",
    }
    queue_report = {
        "queued": 0,
        "active": 0,
        "depth": 0,
        "wait_p95_seconds": 0.0,
        "wait_sample_count": 0,
        "recent_total": 0,
        "recent_failed": 0,
        "recent_timeout": 0,
        "failure_rate": 0.0,
        "timeout_rate": 0.0,
    }
    pending_count = 0
    with closing(sqlite3.connect(uri, uri=True, timeout=0.5)) as db:
        db.execute("PRAGMA query_only=ON")
        qc = db.execute("PRAGMA quick_check").fetchone()
        db_report["quick_check"] = qc[0] if qc else None
        schema_row = db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        db_report["schema"] = schema_row[0] if schema_row else None

        cutoff = now_ts - thresholds.window_hours * 3600.0
        active_sql = "('COMPLETED','FAILED','CANCELLED','INTERRUPTED')"
        queued = int(db.execute("SELECT count(*) FROM jobs WHERE state='QUEUED'").fetchone()[0])
        active = int(
            db.execute(f"SELECT count(*) FROM jobs WHERE state NOT IN {active_sql}").fetchone()[0]
        )
        recent_total = int(
            db.execute("SELECT count(*) FROM jobs WHERE created>=?", (cutoff,)).fetchone()[0]
        )
        recent_failed = int(
            db.execute(
                "SELECT count(*) FROM jobs WHERE created>=? AND state='FAILED'",
                (cutoff,),
            ).fetchone()[0]
        )
        recent_timeout = int(
            db.execute(
                "SELECT count(*) FROM jobs WHERE created>=? AND state='FAILED' "
                "AND (error LIKE 'TIMEOUT%' OR error LIKE 'WORKER_TIMEOUT%')",
                (cutoff,),
            ).fetchone()[0]
        )
        waits: list[float] = []
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='job_compute'"
        ).fetchone():
            for row in db.execute(
                "SELECT jc.queued_at, jc.started_at, j.state FROM job_compute jc "
                "JOIN jobs j ON j.id = jc.job_id "
                "WHERE jc.queued_at>=? OR j.state='QUEUED'",
                (cutoff,),
            ):
                queued_at, started_at, st = float(row[0]), row[1], row[2]
                if started_at is not None:
                    waits.append(max(0.0, float(started_at) - queued_at))
                elif st == "QUEUED":
                    waits.append(max(0.0, now_ts - queued_at))

        failure_rate = round(recent_failed / recent_total, 4) if recent_total else 0.0
        timeout_rate = round(recent_timeout / recent_total, 4) if recent_total else 0.0
        wait_p95 = _percentile_95(waits)
        queue_report.update(
            queued=queued,
            active=active,
            depth=queued,
            wait_p95_seconds=wait_p95,
            wait_sample_count=len(waits),
            recent_total=recent_total,
            recent_failed=recent_failed,
            recent_timeout=recent_timeout,
            failure_rate=failure_rate,
            timeout_rate=timeout_rate,
        )

        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pending_removals'"
        ).fetchone():
            pending_count = int(
                db.execute("SELECT count(*) FROM pending_removals").fetchone()[0]
            )
    return db_report, queue_report, pending_count


def _read_wal_metrics(
    db_path: Path, *, now_ts: float, thresholds: OpsThresholds
) -> tuple[dict, dict, int]:
    wal = db_path.with_name(db_path.name + "-wal")
    shm = db_path.with_name(db_path.name + "-shm")
    if shm.is_file() and wal.is_file():
        return _query_database_metrics(db_path, immutable=False, now_ts=now_ts, thresholds=thresholds)

    # Even mode=ro can create SHM. Read a detached DB + WAL pair in a private
    # directory so SQLite can rebuild its index without touching the source.
    def signature():
        return tuple(
            (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
            for s in (db_path.stat(), wal.stat())
        )

    before = signature()
    with TemporaryDirectory(prefix="laila-ops-") as folder:
        copy = Path(folder) / db_path.name
        shutil.copyfile(db_path, copy)
        shutil.copyfile(wal, copy.with_name(wal.name))
        if shm.exists() or signature() != before:
            raise OSError("Database changed during snapshot")
        report, queue, pending = _query_database_metrics(
            copy, immutable=False, now_ts=now_ts, thresholds=thresholds
        )
        report["read_mode"] = "ro_wal_snapshot"
        return report, queue, pending


def _sidecar_sha256_matches(archive: Path, actual_sha256: str) -> bool | None:
    found = False
    for candidate in _sidecar_paths(archive):
        if candidate.is_symlink() or (candidate.exists() and not candidate.is_file()):
            return False
        if candidate.is_file():
            found = True
            text = candidate.read_text(encoding="utf-8", errors="replace").lower()
            match = _SHA256_RE.search(text)
            if not match or match.group(1) != actual_sha256:
                return False
    return True if found else None


def inspect_workspace(
    data_dir: Path,
    *,
    backup_dir: Path | None = None,
    worker_socket: Path | None = None,
    thresholds: OpsThresholds | None = None,
    now: float | None = None,
) -> dict:
    thresholds = thresholds or OpsThresholds.from_env()
    now_ts = time.time() if now is None else float(now)
    root = Path(data_dir).resolve()
    db_path = root / "studio.db"
    alerts: list[dict] = []

    def add_alert(code: str, message: str, value, threshold):
        alerts.append(
            {
                "code": code,
                "message": message,
                "value": value,
                "threshold": threshold,
            }
        )

    db_report = {"exists": db_path.is_file(), "schema": None, "quick_check": None}
    queue_report = {
        "queued": 0,
        "active": 0,
        "depth": 0,
        "wait_p95_seconds": 0.0,
        "wait_sample_count": 0,
        "recent_total": 0,
        "recent_failed": 0,
        "recent_timeout": 0,
        "failure_rate": 0.0,
        "timeout_rate": 0.0,
    }
    pending_count = 0

    if not db_path.is_file():
        add_alert("DATABASE_MISSING", "studio.db not found in data directory", False, True)
    else:
        wal_path = Path(str(db_path) + "-wal")
        use_immutable = not wal_path.exists()
        try:
            if use_immutable:
                db_report, queue_report, pending_count = _query_database_metrics(
                    db_path, immutable=True, now_ts=now_ts, thresholds=thresholds
                )
            # A writer may have started during the immutable read.
            if not use_immutable or wal_path.exists():
                use_immutable = False
                db_report, queue_report, pending_count = _read_wal_metrics(
                    db_path, now_ts=now_ts, thresholds=thresholds
                )
            if db_report["quick_check"] != "ok" or db_report["schema"] not in ("1", "2"):
                add_alert(
                    "DATABASE_UNHEALTHY",
                    "studio.db quick_check or schema check failed",
                    db_report,
                    {"quick_check": "ok", "schema": "2"},
                )
        except OSError:
            db_report["read_mode"] = "snapshot_unavailable"
            add_alert(
                "DATABASE_SNAPSHOT_UNAVAILABLE",
                "Cannot obtain a stable DB and WAL copy. Check temporary space and retry.",
                db_report,
                {"stable_snapshot": True},
            )
        except sqlite3.Error as exc:
            if not use_immutable and _is_shm_permission_error(exc, root, db_path):
                db_report["read_mode"] = "ro_wal_permission_denied"
                add_alert(
                    "DATABASE_SHM_PERMISSION",
                    "Active WAL database cannot initialize SHM in a read-only directory; "
                    "database file header is valid and not flagged corrupt",
                    db_report,
                    {"writable_shm_dir_or_closed_wal": True},
                )
            else:
                add_alert(
                    "DATABASE_UNHEALTHY",
                    "Failed read-only SQLite inspection",
                    db_report,
                    {"quick_check": "ok"},
                )

    if queue_report["depth"] > thresholds.max_queue_depth:
        add_alert(
            "QUEUE_DEPTH_HIGH",
            "Queued job count exceeds threshold",
            queue_report["depth"],
            thresholds.max_queue_depth,
        )
    if queue_report["wait_p95_seconds"] > thresholds.max_wait_p95_seconds:
        add_alert(
            "QUEUE_WAIT_P95_HIGH",
            "p95 queue wait duration exceeds threshold",
            queue_report["wait_p95_seconds"],
            thresholds.max_wait_p95_seconds,
        )
    if (
        queue_report["recent_total"] >= thresholds.min_failure_samples
        and queue_report["failure_rate"] > thresholds.max_failure_rate
    ):
        add_alert(
            "JOB_FAILURE_RATE_HIGH",
            "Recent job failure rate exceeds threshold",
            queue_report["failure_rate"],
            thresholds.max_failure_rate,
        )
    if pending_count > thresholds.max_pending_removals:
        add_alert(
            "PENDING_REMOVALS_HIGH",
            "Pending file deletion backlog exceeds threshold",
            pending_count,
            thresholds.max_pending_removals,
        )

    du = shutil.disk_usage(root)
    free_mib = round(du.free / 1024**2, 2)
    disk_report = {
        "free_bytes": du.free,
        "total_bytes": du.total,
        "free_mib": free_mib,
        "free_percent": round(100.0 * du.free / max(1, du.total), 2),
        **_read_inodes(root),
    }
    if free_mib < thresholds.min_free_mib:
        add_alert(
            "DISK_SPACE_LOW",
            "Free disk space below minimum MiB threshold",
            free_mib,
            thresholds.min_free_mib,
        )
    if (
        disk_report["free_inodes_percent"] is not None
        and disk_report["free_inodes_percent"] < thresholds.min_free_inodes_percent
    ):
        add_alert(
            "DISK_INODES_LOW",
            "Free disk inode percentage below threshold",
            disk_report["free_inodes_percent"],
            thresholds.min_free_inodes_percent,
        )

    broker_report = None
    if worker_socket is not None:
        ok_broker = broker_client.available(worker_socket)
        broker_report = {"available": ok_broker}
        if not ok_broker:
            add_alert(
                "BROKER_UNAVAILABLE",
                "Worker broker socket did not reply ready",
                False,
                True,
            )

    backup_report = None
    if backup_dir is not None:
        bdir = Path(backup_dir)
        candidates = []
        present = False
        for p in sorted(bdir.glob("*.zip")) if bdir.is_dir() else ():
            if p.is_symlink() or not p.is_file():
                continue
            present = True
            stamp, iso, source = _read_backup_timestamp(p, now_ts, thresholds.max_backup_clock_skew_seconds)
            if stamp is None:
                add_alert(source, "Backup has no usable timestamp", p.name, "valid UTC timestamp")
                continue
            candidates.append((p, stamp, iso, source))
        candidates.sort(
            key=lambda item: (item[3] == "manifest_utc", item[1], item[0].name),
            reverse=True,
        )
        if not present:
            backup_report = {"present": False}
            add_alert(
                "BACKUP_MISSING",
                "No backup ZIP with usable date found in backup directory",
                False,
                True,
            )
        elif not candidates:
            backup_report = {"present": True, "latest_file": None, "age_hours": None}
        else:
            latest, captured_ts, created_at_iso, timestamp_source = candidates[0]
            stat_res = latest.stat()
            age_hours = round(max(0.0, now_ts - captured_ts) / 3600.0, 2)
            archive_sha = file_hash(latest)
            sidecar_ok = _sidecar_sha256_matches(latest, archive_sha)
            checksum_ok, files_checked, integrity_err = _verify_backup_archive(latest)
            estimated = timestamp_source != "manifest_utc"
            backup_report = {
                "present": True,
                "latest_file": latest.name,
                "created_at": created_at_iso,
                "timestamp_source": timestamp_source,
                "timestamp_estimated": estimated,
                "age_hours": age_hours,
                "bytes": stat_res.st_size,
                "archive_sha256": archive_sha,
                "sidecar_sha256_ok": sidecar_ok,
                "checksum_ok": checksum_ok,
                "files_checked": files_checked,
                "integrity_error": integrity_err,
            }
            if estimated:
                backup_report["timestamp_note"] = (
                    "Legacy backup manifest lacks created_at; age is estimated from file mtime."
                )
            if sidecar_ok is False:
                add_alert(
                    "BACKUP_SIDECAR_MISMATCH",
                    "Latest backup ZIP SHA-256 differs from sidecar checksum",
                    archive_sha,
                    "matching .sha256",
                )
            if not checksum_ok:
                add_alert(
                    "BACKUP_CHECKSUM_MISMATCH",
                    "Latest backup archive failed manifest SHA-256 verification",
                    integrity_err,
                    True,
                )
            if now_ts - captured_ts > thresholds.max_backup_age_hours * 3600:
                add_alert(
                    "BACKUP_STALE",
                    "Latest backup age in hours exceeds maximum threshold",
                    age_hours,
                    thresholds.max_backup_age_hours,
                )

    return {
        "schema": "neurostudio-ops-check-v1",
        "checked_at": round(now_ts, 3),
        "ok": len(alerts) == 0,
        "alerts": alerts,
        "database": db_report,
        "queue": queue_report,
        "pending_removals": pending_count,
        "disk": disk_report,
        "broker": broker_report,
        "backup": backup_report,
    }


def _sidecar_paths(archive: Path) -> tuple[Path, ...]:
    return (Path(str(archive) + ".sha256"), archive.with_suffix(".sha256"))


def _identity(path):
    try:
        st = path.lstat()
    except FileNotFoundError:
        return None
    return st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def _backup_identity(path):
    return tuple(_identity(p) for p in (path, *_sidecar_paths(path)))


def prune_backups(
    backup_dir: Path,
    *,
    keep_days: int = 14,
    min_keep: int = 3,
    dry_run: bool = False,
    now: float | None = None,
) -> dict:
    """Safely prune expired verified backup ZIPs while always keeping newest valid archives."""
    if isinstance(keep_days, bool) or not isinstance(keep_days, int) or keep_days < 1:
        raise ValueError("PRUNE_INVALID_KEEP_DAYS: keep-days must be >= 1.")
    if isinstance(min_keep, bool) or not isinstance(min_keep, int) or min_keep < 1:
        raise ValueError("PRUNE_INVALID_MIN_KEEP: min-keep must be >= 1.")
    bdir = Path(backup_dir)
    if bdir.is_symlink() or bdir.is_junction() or not bdir.exists() or not bdir.is_dir():
        raise ValueError(f"BACKUP_DIR_INVALID: Invalid backup directory: {backup_dir}")
    resolved_dir = bdir.resolve(strict=True)
    with nullcontext() if dry_run else backup_lock(resolved_dir):
        return _prune(resolved_dir, keep_days, min_keep, dry_run, now)


def _prune(bdir, keep_days, min_keep, dry_run, now):
    resolved_dir = bdir
    identities = {}
    now_ts = time.time() if now is None else float(now)
    skew = OpsThresholds.from_env().max_backup_clock_skew_seconds
    cutoff_ts = now_ts - keep_days * 86400.0

    valid_archives: list[tuple[Path, float, str | None, str, str, int]] = []
    skipped: list[dict] = []

    for entry in sorted(bdir.iterdir(), key=lambda p: p.name):
        if entry.suffix.lower() != ".zip":
            continue
        if entry.is_symlink() or not entry.is_file():
            skipped.append({"file": entry.name, "reason": "SYMLINK_OR_NON_FILE"})
            continue
        try:
            if entry.resolve(strict=True).parent != resolved_dir:
                skipped.append({"file": entry.name, "reason": "PATH_ESCAPE"})
                continue
        except OSError:
            skipped.append({"file": entry.name, "reason": "UNRESOLVABLE_PATH"})
            continue

        identity = _backup_identity(entry)
        archive_sha = file_hash(entry)
        sidecar_ok = _sidecar_sha256_matches(entry, archive_sha)
        if sidecar_ok is False:
            skipped.append({"file": entry.name, "reason": "BACKUP_SIDECAR_MISMATCH"})
            continue
        checksum_ok, files_checked, integrity_err = _verify_backup_archive(entry)
        if not checksum_ok:
            skipped.append(
                {
                    "file": entry.name,
                    "reason": integrity_err or "BACKUP_CHECKSUM_MISMATCH",
                    "files_checked": files_checked,
                }
            )
            continue
        captured_ts, created_at_iso, timestamp_source = _read_backup_timestamp(entry, now_ts, skew)
        if captured_ts is None or timestamp_source != "manifest_utc":
            reason = timestamp_source if captured_ts is None else "BACKUP_TIMESTAMP_MISSING"
            skipped.append({"file": entry.name, "reason": reason})
            continue
        if _backup_identity(entry) != identity:
            raise ValueError(f"BACKUP_CHANGED: {entry.name}")
        identities[entry] = identity
        size_bytes = entry.stat().st_size
        valid_archives.append(
            (entry, captured_ts, created_at_iso, timestamp_source, archive_sha, size_bytes)
        )

    valid_archives.sort(
        key=lambda item: (item[1], 1 if item[3] == "manifest_utc" else 0, item[0].name),
        reverse=True,
    )

    protect_count = max(1, min_keep)
    kept: list[dict] = []
    pruned: list[dict] = []
    retained = [
        entry for idx, (entry, captured_ts, *_) in enumerate(valid_archives)
        if idx < protect_count or captured_ts >= cutoff_ts
    ]
    retained_sidecars = {side for entry in retained for side in _sidecar_paths(entry)}
    remove_sidecars = {}

    for idx, (entry, captured_ts, created_at_iso, timestamp_source, sha256, size_bytes) in enumerate(
        valid_archives
    ):
        age_days = round(max(0.0, now_ts - captured_ts) / 86400.0, 2)
        record = {
            "file": entry.name,
            "created_at": created_at_iso,
            "timestamp_source": timestamp_source,
            "age_days": age_days,
            "bytes": size_bytes,
            "sha256": sha256,
        }
        if idx == 0:
            kept.append({**record, "reason": "newest_valid"})
        elif idx < protect_count:
            kept.append({**record, "reason": "min_keep"})
        elif captured_ts >= cutoff_ts:
            kept.append({**record, "reason": "within_keep_days"})
        else:
            sides = _sidecar_paths(entry)
            candidates = [
                (p, key) for p, key in zip(sides, identities[entry][1:])
                if key and p not in retained_sidecars and p not in remove_sidecars
            ]
            if not dry_run:
                for protected in retained:
                    if _backup_identity(protected) != identities[protected]:
                        raise ValueError(f"BACKUP_CHANGED: {protected.name}")
                if _backup_identity(entry) != identities[entry]:
                    raise ValueError(f"BACKUP_CHANGED: {entry.name}")
                # Do not touch checksums until removal of the ZIP succeeds.
                entry.unlink()
            remove_sidecars.update(candidates)
            pruned.append({**record, "sidecars": [p.name for p, _ in candidates]})

    if not dry_run:
        # All ZIP identities were checked before removal. Defer shared sidecars
        # until every dependent ZIP has gone, and delete each sidecar only once.
        for sidecar, key in remove_sidecars.items():
            if _identity(sidecar) != key:
                raise ValueError(f"BACKUP_CHANGED: {sidecar.name}")
            try:
                sidecar.unlink()
            except OSError as exc:
                raise OSError(f"BACKUP_CHECKSUM_LEFT: {sidecar.name}") from exc

    return {
        "schema": "neurostudio-backup-prune-v1",
        "ok": True,
        "dry_run": bool(dry_run),
        "keep_days": keep_days,
        "min_keep": min_keep,
        "valid_count": len(valid_archives),
        "kept_count": len(kept),
        "pruned_count": len(pruned),
        "skipped_count": len(skipped),
        "kept": kept,
        "pruned": pruned,
        "skipped": skipped,
    }
