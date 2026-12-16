"""Explicit account cleanup. The browser never selects an owner or filesystem path."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import shutil
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from . import quota
from .auth.permissions import CurrentWorkspace
from .storage import Conflict
from .util import fingerprint


router = APIRouter(prefix="/api/v1/account")


class Cleanup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["trash", "runs", "unused"]
    confirmation: str = Field(pattern="^[a-f0-9]{64}$")


def idle(db, workspace):
    if workspace._active_count(db):
        raise Conflict(
            "ACCOUNT_BUSY: Chờ hoặc hủy các tác vụ đang chạy trước khi dọn dữ liệu."
        )


def _ids(db, table, owner):
    return {
        row[0]
        for row in db.execute(f"SELECT id FROM {table} WHERE owner_id=?", (owner,))
    }


def _unused(db, workspace):
    """Keep datasets referenced by any revision, trashed project, job or derived dataset."""
    owner = workspace.owner_id
    candidates = _ids(db, "datasets", owner)
    if not candidates:
        return candidates
    referenced = set()
    for row in db.execute(
        "SELECT body FROM projects WHERE owner_id=? "
        "UNION ALL SELECT json_extract(body,'$.body') FROM archived_projects WHERE owner_id=? "
        "UNION ALL SELECT body FROM versions WHERE project_id IN "
        "(SELECT id FROM projects WHERE owner_id=? UNION SELECT id FROM archived_projects WHERE owner_id=?)",
        (owner,) * 4,
    ):
        referenced.add(json.loads(row[0]).get("data", {}).get("dataset_id"))
    for row in db.execute("SELECT kind, spec FROM jobs WHERE owner_id=?", (owner,)):
        spec = json.loads(row["spec"])
        referenced.add(quota.dataset_created(row["kind"], spec))
        for field in ("dataset", "source_images", "adapt_source"):
            referenced.add(spec.get(field, {}).get("id"))
    for row in db.execute("SELECT body FROM datasets WHERE owner_id=?", (owner,)):
        data = json.loads(row[0])
        referenced.add(data.get("parent_id"))
        source = data.get("source")
        if isinstance(source, dict):
            referenced.add(source.get("dataset_id"))
        # Legacy task bundles may share their source image directory.
        path = Path(data.get("path") or "")
        base = workspace.root / "datasets"
        if path.is_relative_to(base) and path != base:
            key = path.relative_to(base).parts[0]
            if key != data.get("id"):
                referenced.add(key)
    if "cifar10" in referenced:
        referenced.add("cifar10:" + owner)
    return {
        key for key in candidates - referenced if quota.dataset_location(owner, key)
    }


def choices(db, workspace):
    owner = workspace.owner_id
    return {
        "trash": _ids(db, "archived_projects", owner),
        "runs": _ids(db, "jobs", owner),
        "unused": _unused(db, workspace),
    }


def _confirmation(db, workspace, target, ids):
    owner = workspace.owner_id
    snapshot = [owner, target, sorted(ids)]
    if ids and target in ("trash", "runs"):
        # Notebook edits do not change job IDs. Bind the confirmation to the
        # affected revisions and best-run choices without reading note contents.
        archived = " AND j.project_id IN (SELECT id FROM archived_projects WHERE owner_id=?)"
        rows = db.execute(
            "SELECT j.id, n.revision, c.project_id FROM jobs j "
            "LEFT JOIN experiment_notes n ON n.run_id=j.id "
            "LEFT JOIN experiment_choices c ON c.project_id=j.project_id AND c.run_id=j.id "
            "WHERE j.owner_id=? AND (n.run_id IS NOT NULL OR c.project_id IS NOT NULL)"
            + (archived if target == "trash" else "")
            + " ORDER BY j.id",
            (owner, owner) if target == "trash" else (owner,),
        )
        snapshot.extend(tuple(row) for row in rows)
    return fingerprint(snapshot)


def storage_status(workspace):
    with workspace.connect(snapshot=True) as db:
        report = quota.usage(db, workspace)
        report.update(
            busy=bool(workspace._active_count(db)),
            compute=quota.compute_usage(db, workspace),
            actions={
                target: {
                    "count": len(ids),
                    "confirmation": _confirmation(db, workspace, target, ids),
                }
                for target, ids in choices(db, workspace).items()
            },
            pending=db.execute(
                "SELECT count(*) FROM pending_removals WHERE owner_id=?",
                (workspace.owner_id,),
            ).fetchone()[0],
        )
        return report


def schedule(db, workspace, paths):
    db.executemany(
        "INSERT OR IGNORE INTO pending_removals(path,owner_id) VALUES(?,?)",
        [
            (name, workspace.owner_id)
            for name in paths
            if quota.managed_path(workspace.root, name)
        ],
    )


def drain_removals(workspace):
    """Retry committed deletions after a restart. Never follow a link."""
    with workspace.connect() as db:
        if workspace.owner_id:
            pending = db.execute(
                "SELECT path,owner_id FROM pending_removals WHERE owner_id=?",
                (workspace.owner_id,),
            ).fetchall()
        else:
            pending = db.execute(
                "SELECT path,owner_id FROM pending_removals"
            ).fetchall()
    if not pending:
        return 0
    with workspace.connect(write=True) as db:
        remaining = 0
        for name, owner in pending:
            if not db.execute(
                "SELECT 1 FROM pending_removals WHERE path=? AND owner_id=?",
                (name, owner),
            ).fetchone():
                continue
            try:
                path = quota.managed_path(workspace.root, name)
                # UUIDs are unique. The only reusable location is the CIFAR cache.
                if name.endswith("/cifar10") and name in quota.locations(
                    db, workspace.root, owner
                ):
                    pass
                elif path.is_symlink() or not path.is_dir():
                    path.unlink(missing_ok=True)
                else:
                    shutil.rmtree(path)
            except (OSError, ValueError):
                remaining += 1
                logging.getLogger(__name__).warning("Deferred account file cleanup")
                continue
            db.execute("DELETE FROM pending_removals WHERE path=?", (name,))
    return remaining


def erase_personal_data(db, workspace):
    """For confirmed account closure only. The caller also deletes the user in this transaction."""
    idle(db, workspace)
    owner = workspace.owner_id
    if not owner:
        raise ValueError("Account required")
    schedule(db, workspace, quota.locations(db, workspace.root, owner))
    db.execute(
        "DELETE FROM experiment_notes WHERE run_id IN (SELECT id FROM jobs WHERE owner_id=?)",
        (owner,),
    )
    db.execute(
        "DELETE FROM experiment_choices WHERE project_id IN "
        "(SELECT id FROM projects WHERE owner_id=? UNION SELECT id FROM archived_projects WHERE owner_id=?)",
        (owner, owner),
    )
    db.execute(
        "DELETE FROM versions WHERE project_id IN (SELECT id FROM projects WHERE owner_id=? "
        "UNION SELECT id FROM archived_projects WHERE owner_id=?)",
        (owner, owner),
    )
    for table in (
        "job_compute",
        "jobs",
        "datasets",
        "projects",
        "archived_projects",
        "progress",
    ):
        db.execute(f"DELETE FROM {table} WHERE owner_id=?", (owner,))


@router.get("/storage")
def storage(store: CurrentWorkspace):
    return storage_status(store)


@router.post("/cleanup")
def cleanup(store: CurrentWorkspace, body: Cleanup):
    owner, target = store.owner_id, body.target
    with store.connect(write=True) as db:
        idle(db, store)
        selected = choices(db, store)[target]
        if body.confirmation != _confirmation(db, store, target, selected):
            raise Conflict(
                "ACCOUNT_CHANGED: Dữ liệu đã thay đổi. Cập nhật lại trước khi xác nhận."
            )
        before = quota.locations(db, store.root, owner)
        if target == "trash":
            db.execute(
                "DELETE FROM experiment_notes WHERE run_id IN "
                "(SELECT id FROM jobs WHERE project_id IN "
                "(SELECT id FROM archived_projects WHERE owner_id=?) AND owner_id=?)",
                (owner, owner),
            )
            db.execute(
                "DELETE FROM experiment_choices WHERE project_id IN "
                "(SELECT id FROM archived_projects WHERE owner_id=?)",
                (owner,),
            )
            for table in ("versions", "jobs"):
                db.execute(
                    f"DELETE FROM {table} WHERE project_id IN "
                    "(SELECT id FROM archived_projects WHERE owner_id=?)"
                    + (" AND owner_id=?" if table == "jobs" else ""),
                    (owner, owner) if table == "jobs" else (owner,),
                )
            db.execute("DELETE FROM archived_projects WHERE owner_id=?", (owner,))
        elif target == "runs":
            db.execute(
                "DELETE FROM experiment_notes WHERE run_id IN "
                "(SELECT id FROM jobs WHERE owner_id=?)",
                (owner,),
            )
            db.execute(
                "DELETE FROM experiment_choices WHERE project_id IN "
                "(SELECT id FROM projects WHERE owner_id=? UNION SELECT id FROM archived_projects WHERE owner_id=?)",
                (owner, owner),
            )
            db.execute("DELETE FROM jobs WHERE owner_id=?", (owner,))
        else:
            db.executemany(
                "DELETE FROM datasets WHERE id=? AND owner_id=?",
                [(key, owner) for key in selected],
            )
        schedule(db, store, before - quota.locations(db, store.root, owner))
    drain_removals(store)
    return storage_status(store)
