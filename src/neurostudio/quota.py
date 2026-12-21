"""Account-owned storage. No directories or owner ids are accepted from the client."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import stat
import time

from .transport import valid_id

MIB = 1024**2
ACTIVE = "state NOT IN ('COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED')"
TERMINAL_STATES = {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}
UPLOAD = re.compile(r"[0-9a-f]{32}\.(?:jpg|jpeg|png|wav)")


class StorageFull(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__("STORAGE_LIMIT: " + reason)


class CpuQuotaExceeded(Exception):
    resource = "CPU"
    def __init__(
        self, reset_at: float | None, used_seconds: float, limit_seconds: float
    ):
        self.reset_at = reset_at
        self.used_seconds = used_seconds
        self.limit_seconds = limit_seconds
        super().__init__(
            f"{self.resource}_QUOTA_EXCEEDED: Tài khoản đã dùng hết hạn mức thời gian {self.resource} trong chu kỳ. "
            "Hãy chờ đến khi hồi hạn mức; bạn vẫn có thể xem, lưu, dọn dữ liệu và tải kết quả cũ."
        )


class GpuQuotaExceeded(CpuQuotaExceeded):
    resource = "GPU"


@dataclass(frozen=True)
class ComputeLimits:
    limit_seconds: float
    window_seconds: int

    @classmethod
    def configured(cls, resource="cpu"):
        if resource not in {"cpu", "gpu"}:
            raise ValueError("Unknown compute resource")
        prefix = resource.upper()
        limit = float(os.environ.get(f"NEUROSTUDIO_{prefix}_SECONDS_DAILY", "1800" if resource == "gpu" else "3600"))
        window = int(os.environ.get(f"NEUROSTUDIO_{prefix}_WINDOW_SECONDS", "86400"))
        if not math.isfinite(limit) or limit <= 0 or window < 1:
            raise ValueError("Compute limits must be positive numbers")
        return cls(limit, window)


@dataclass(frozen=True)
class Limits:
    bytes: int
    files: int

    @classmethod
    def configured(cls):
        limits = cls(
            int(os.environ.get("NEUROSTUDIO_STORAGE_BYTES", 5 * 1024**3)),
            int(os.environ.get("NEUROSTUDIO_STORAGE_FILES", 20_000)),
        )
        if min(limits.bytes, limits.files) < 1:
            raise ValueError("Storage limits must be positive integers")
        return limits


def upload_name(root: Path, sample):
    if not isinstance(sample, str):
        return None
    path = Path(sample)
    if path.parent == root / "uploads" and UPLOAD.fullmatch(path.name):
        return path.name
    return None


def dataset_location(owner: str, key: str) -> str | None:
    if valid_id(key):
        return "datasets/" + key
    if (
        isinstance(key, str)
        and key in {"cifar10", "cifar10:" + owner}
        and re.fullmatch("usr_[a-f0-9]{32}", owner)
    ):
        return "datasets/" + owner + "/cifar10"
    return None


def dataset_created(kind: str, spec: dict):
    if kind == "import":
        return spec.get("split_import", {}).get("dataset_id") or spec.get(
            "dataset", {}
        ).get("id")
    if kind == "clean":
        return spec.get("output_dataset", {}).get("id")
    if kind == "task_import":
        return spec.get("dataset_id")
    if kind == "download":
        return "cifar10"
    return None


def job_locations(root: Path, owner: str, row):
    """Derive generated paths from database IDs, including imports still in the queue."""
    key = row["id"]
    if valid_id(key):
        yield "runs/" + key
        yield "exports/" + key
        yield "exports/" + key + ".zip"
    if row["kind"] in {"import", "clean", "task_import", "download", "task_predict"}:
        spec = json.loads(row["spec"])
        if location := dataset_location(owner, dataset_created(row["kind"], spec)):
            yield location
        if spec.get("uploaded_sample") and (
            sample := upload_name(root, spec.get("sample"))
        ):
            yield "uploads/" + sample


def locations(db, root: Path, owner: str):
    paths = set()
    for row in db.execute("SELECT id, kind, spec FROM jobs WHERE owner_id=?", (owner,)):
        paths.update(job_locations(root, owner, row))
    for row in db.execute("SELECT id FROM datasets WHERE owner_id=?", (owner,)):
        if path := dataset_location(owner, row[0]):
            paths.add(path)
    return paths


def managed_path(root: Path, name: str) -> Path:
    if not re.fullmatch(
        r"(?:(?:runs|datasets)/[a-f0-9]{32}|datasets/usr_[a-f0-9]{32}/cifar10"
        r"|exports/[a-f0-9]{32}(?:\.zip)?|uploads/[a-f0-9]{32}\.(?:png|jpg|jpeg|wav))",
        name,
    ):
        raise ValueError("INVALID_STORAGE_PATH")
    path = root / name
    for parent in path.relative_to(root).parents:
        if (root / parent).is_symlink():
            raise ValueError("INVALID_STORAGE_DIRECTORY")
    return path


def tree_size(path: Path):
    """Count logical bytes and files. Do not follow links or open special files."""
    size = count = 0
    try:
        info = path.lstat()
        if stat.S_ISREG(info.st_mode):
            return info.st_size, 1
        if stat.S_ISDIR(info.st_mode):
            with os.scandir(path) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            amount, number = tree_size(Path(entry.path))
                            size += amount
                            count += number
                        elif entry.is_file(follow_symlinks=False):
                            size += entry.stat(follow_symlinks=False).st_size
                            count += 1
                    except FileNotFoundError:
                        continue
    except FileNotFoundError:
        pass
    return size, count


def metadata_size(db, owner):
    total = 0
    for table, column in [
        ("projects", "body"),
        ("archived_projects", "body"),
        ("datasets", "body"),
        ("jobs", "spec"),
        ("progress", "body"),
    ]:
        total += db.execute(
            f"SELECT coalesce(sum(length(CAST({column} AS BLOB))),0) FROM {table} WHERE owner_id=?",
            (owner,),
        ).fetchone()[0]
    total += db.execute(
        "SELECT coalesce(sum(length(CAST(body AS BLOB))),0) FROM versions WHERE project_id IN "
        "(SELECT id FROM projects WHERE owner_id=? UNION SELECT id FROM archived_projects WHERE owner_id=?)",
        (owner, owner),
    ).fetchone()[0]
    total += db.execute(
        "SELECT coalesce(sum(length(CAST(title AS BLOB)) + length(CAST(note AS BLOB))),0) "
        "FROM experiment_notes WHERE run_id IN (SELECT id FROM jobs WHERE owner_id=?)",
        (owner,),
    ).fetchone()[0]
    total += db.execute(
        "SELECT coalesce(sum(length(CAST(project_id AS BLOB)) + length(CAST(run_id AS BLOB))),0) "
        "FROM experiment_choices WHERE project_id IN "
        "(SELECT id FROM projects WHERE owner_id=? UNION SELECT id FROM archived_projects WHERE owner_id=?)",
        (owner, owner),
    ).fetchone()[0]
    return total


def usage(db, workspace, *, finishing=None):
    root, owner = workspace.root, workspace.owner_id
    if not owner:
        raise ValueError("Account required")
    limits = Limits.configured()
    categories = {
        "config": metadata_size(db, owner),
        "runs": 0,
        "exports": 0,
        "datasets": 0,
        "uploads": 0,
    }
    files = reserved_bytes = reserved_files = 0
    active = {
        row["id"]: row
        for row in db.execute(
            f"SELECT id,kind,length(CAST(spec AS BLOB)) AS size FROM jobs WHERE owner_id=? AND {ACTIVE}",
            (owner,),
        )
        if row["id"] != finishing
    }
    for name in locations(db, root, owner):
        size, count = tree_size(managed_path(root, name))
        category, _, key = name.partition("/")
        categories[category] += size
        files += count
        if category == "runs" and key in active:
            # Keep space for initial files between admission and the worker's
            # first write. Existing files are never charged twice.
            row = active[key]
            train = row["kind"] == "train"
            floor = (384 * 1024 if train else 8192) + (3 if train else 1) * row["size"]
            reserved_bytes += max(0, floor - size)
            reserved_files += max(0, (24 if train else 6) - count)
    return dict(
        bytes=sum(categories.values()),
        files=files,
        limit_bytes=limits.bytes,
        limit_files=limits.files,
        categories=categories,
        reserved_bytes=reserved_bytes,
        reserved_files=reserved_files,
    )


def require_space(report, *, extra_bytes=0, extra_files=0):
    for field, extra in (("bytes", extra_bytes), ("files", extra_files)):
        if (
            report[field] + report["reserved_" + field] + extra
            > report["limit_" + field]
        ):
            raise StorageFull(field)


def check(db, workspace, **extra):
    if workspace.owner_id:
        require_space(usage(db, workspace), **extra)


def allowance(workspace, job_id):
    """Bound temporary output before any result is copied from the broker."""
    with workspace.connect(snapshot=True) as db:
        report = usage(db, workspace, finishing=job_id)
    require_space(report)
    return tuple(
        report["limit_" + k] - report[k] - report["reserved_" + k]
        for k in ("bytes", "files")
    )


def _has_compute_table(db) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='job_compute'"
        ).fetchone()
        is not None
    )


def _has_compute_heartbeat_column(db) -> bool:
    return any(
        row[1] == "last_heartbeat_at"
        for row in db.execute("PRAGMA table_info(job_compute)").fetchall()
    )


def record_compute_heartbeat(db, *, job_id: str, now: float) -> None:
    if not _has_compute_table(db) or not _has_compute_heartbeat_column(db):
        return
    db.execute(
        "UPDATE job_compute SET last_heartbeat_at=? "
        "WHERE job_id=? AND finished_at IS NULL AND started_at IS NOT NULL "
        "AND (last_heartbeat_at IS NULL OR last_heartbeat_at < ?)",
        (now, job_id, now),
    )


def record_compute_state(
    db,
    *,
    job_id: str,
    owner_id: str | None,
    state: str,
    now: float,
    kind: str = "",
    compute_seconds: float | None = None,
    finished_at: float | None = None,
    last_activity: float | None = None,
):
    if not _has_compute_table(db):
        return
    has_heartbeat = _has_compute_heartbeat_column(db)
    cols = (
        "started_at, finished_at, compute_seconds, last_heartbeat_at"
        if has_heartbeat
        else "started_at, finished_at, compute_seconds"
    )
    row = db.execute(
        f"SELECT {cols} FROM job_compute WHERE job_id=?",
        (job_id,),
    ).fetchone()
    if row is None:
        job_row = db.execute(
            "SELECT owner_id, kind, created FROM jobs WHERE id=?", (job_id,)
        ).fetchone()
        if not job_row:
            return
        db.execute(
            "INSERT OR IGNORE INTO job_compute(job_id,owner_id,kind,queued_at,compute_seconds) "
            "VALUES(?,?,?,?,0.0)",
            (job_id, job_row["owner_id"], kind or job_row["kind"], job_row["created"]),
        )
        row = db.execute(
            f"SELECT {cols} FROM job_compute WHERE job_id=?",
            (job_id,),
        ).fetchone()
    if state in {"PREPARING", "RUNNING", "EVALUATING"}:
        if has_heartbeat:
            if state == "PREPARING":
                db.execute(
                    "UPDATE job_compute SET started_at=coalesce(started_at,?), "
                    "finished_at=NULL, terminal_state=NULL WHERE job_id=?",
                    (now, job_id),
                )
            else:
                db.execute(
                    "UPDATE job_compute SET started_at=coalesce(started_at,?), "
                    "last_heartbeat_at=coalesce(last_heartbeat_at,?), "
                    "finished_at=NULL, terminal_state=NULL WHERE job_id=?",
                    (now, now, job_id),
                )
        else:
            db.execute(
                "UPDATE job_compute SET started_at=coalesce(started_at,?), finished_at=NULL, terminal_state=NULL "
                "WHERE job_id=?",
                (now, job_id),
            )
        return
    if state == "QUEUED":
        delta = (
            max(0.0, float(compute_seconds))
            if compute_seconds is not None
            else (
                max(0.0, now - row["started_at"])
                if row["started_at"] is not None
                else 0.0
            )
        )
        if has_heartbeat:
            db.execute(
                "UPDATE job_compute SET started_at=NULL, last_heartbeat_at=NULL, "
                "finished_at=NULL, terminal_state=NULL, "
                "compute_seconds=coalesce(compute_seconds,0.0)+? WHERE job_id=?",
                (delta, job_id),
            )
        else:
            db.execute(
                "UPDATE job_compute SET started_at=NULL, finished_at=NULL, terminal_state=NULL, "
                "compute_seconds=coalesce(compute_seconds,0.0)+? WHERE job_id=?",
                (delta, job_id),
            )
        return
    if state in TERMINAL_STATES and row["finished_at"] is None:
        if compute_seconds is not None:
            delta = max(0.0, float(compute_seconds))
            effective_finished_at = now if finished_at is None else float(finished_at)
        elif state == "INTERRUPTED":
            # Recovery after an outage must never charge server downtime to user CPU quota.
            started = row["started_at"]
            heartbeat = row["last_heartbeat_at"] if has_heartbeat else None
            if started is None:
                delta = 0.0
                effective_finished_at = (
                    now if finished_at is None else float(finished_at)
                )
            else:
                started_ts = float(started)
                if heartbeat is not None:
                    anchor = max(started_ts, float(heartbeat))
                elif last_activity is not None:
                    anchor = max(started_ts, float(last_activity))
                else:
                    anchor = started_ts
                delta = max(0.0, anchor - started_ts)
                effective_finished_at = (
                    anchor if finished_at is None else float(finished_at)
                )
        else:
            delta = (
                max(0.0, now - row["started_at"])
                if row["started_at"] is not None
                else 0.0
            )
            effective_finished_at = now if finished_at is None else float(finished_at)
        db.execute(
            "UPDATE job_compute SET finished_at=?, terminal_state=?, "
            "compute_seconds=coalesce(compute_seconds,0.0)+? WHERE job_id=?",
            (effective_finished_at, state, delta, job_id),
        )


def compute_usage(db, workspace, *, now: float | None = None, resource="cpu") -> dict | None:
    owner = workspace.owner_id
    if not owner:
        return None
    limits = ComputeLimits.configured(resource)
    now_ts = time.time() if now is None else float(now)
    has_resource = any(row[1] == "resource" for row in db.execute("PRAGMA table_info(job_compute)"))
    if not _has_compute_table(db) or resource == "gpu" and not has_resource:
        return {
            "used_seconds": 0.0,
            "limit_seconds": limits.limit_seconds,
            "window_seconds": limits.window_seconds,
            "remaining_seconds": limits.limit_seconds,
            "reset_at": None,
        }
    cutoff = now_ts - limits.window_seconds
    completed_filter = " AND resource='gpu'" if resource == "gpu" else ""
    active_filter = " AND jc.resource='gpu'" if resource == "gpu" else ""
    completed = db.execute(
        "SELECT finished_at, compute_seconds FROM job_compute "
        "WHERE owner_id=? AND finished_at IS NOT NULL AND finished_at>? AND compute_seconds>0 "
        f"{completed_filter} ORDER BY finished_at ASC",
        (owner, cutoff),
    ).fetchall()
    active = db.execute(
        "SELECT jc.started_at, coalesce(jc.compute_seconds, 0.0) AS prior "
        "FROM job_compute jc JOIN jobs j ON j.id=jc.job_id "
        f"WHERE jc.owner_id=? AND j.{ACTIVE}{active_filter}",
        (owner,),
    ).fetchall()
    active_used = 0.0
    earliest_started = None
    for row in active:
        active_used += float(row["prior"] or 0.0)
        if row["started_at"] is not None:
            started = float(row["started_at"])
            active_used += max(0.0, now_ts - started)
            if earliest_started is None or started < earliest_started:
                earliest_started = started
    used = sum(float(r["compute_seconds"]) for r in completed) + active_used
    reset_at = None
    if used >= limits.limit_seconds:
        remaining = used
        for row in completed:
            remaining -= float(row["compute_seconds"])
            if remaining < limits.limit_seconds:
                reset_at = float(row["finished_at"]) + limits.window_seconds
                break
        if reset_at is None:
            anchor = earliest_started if earliest_started is not None else now_ts
            reset_at = anchor + limits.window_seconds
    return {
        "used_seconds": round(used, 3),
        "limit_seconds": limits.limit_seconds,
        "window_seconds": limits.window_seconds,
        "remaining_seconds": round(max(0.0, limits.limit_seconds - used), 3),
        "reset_at": round(reset_at, 3) if reset_at is not None else None,
    }


def check_compute(db, workspace, *, now: float | None = None, resource="cpu"):
    if workspace.owner_id is None:
        return
    report = compute_usage(db, workspace, now=now, resource=resource)
    if report and report["used_seconds"] >= report["limit_seconds"]:
        error = GpuQuotaExceeded if resource == "gpu" else CpuQuotaExceeded
        raise error(
            report["reset_at"], report["used_seconds"], report["limit_seconds"]
        )


def discard_unpublished(workspace, job, error, *, compute_seconds: float | None = None):
    """An over-budget computation has never published any result. Retain the failure record."""
    from .personal_data import drain_removals, schedule

    key = job["id"]
    now = time.time()
    with workspace.connect(write=True) as db:
        owner = workspace.owner_id
        paths = {"runs/" + key}
        created = dataset_created(job["kind"], job["spec"])
        if (
            valid_id(created)
            and not db.execute(
                "SELECT 1 FROM datasets WHERE id=?", (created,)
            ).fetchone()
        ):
            paths.add("datasets/" + created)
        schedule(db, workspace, paths)
        db.execute(
            "UPDATE jobs SET state='FAILED',updated=?,error=? WHERE id=? AND owner_id=?",
            (now, str(error), key, owner),
        )
        record_compute_state(
            db,
            job_id=key,
            owner_id=owner,
            state="FAILED",
            now=now,
            kind=job["kind"],
            compute_seconds=compute_seconds,
        )
    drain_removals(workspace)
