"""Account-owned storage. No directories or owner ids are accepted from the client."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat

from .transport import valid_id

MIB = 1024**2
ACTIVE = "state NOT IN ('COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED')"
UPLOAD = re.compile(r"[0-9a-f]{32}\.(?:jpg|jpeg|png|wav)")


class StorageFull(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__("STORAGE_LIMIT: " + reason)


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


def discard_unpublished(workspace, job, error):
    """An over-budget computation has never published any result. Retain the failure record."""
    from .personal_data import drain_removals, schedule
    import time

    key = job["id"]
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
            (time.time(), str(error), key, owner),
        )
    drain_removals(workspace)
