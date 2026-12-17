"""Experiment annotations. Keep training jobs and artifacts immutable."""

import json

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .auth.ownership_repo import check_owner
from .auth.permissions import CurrentWorkspace
from .auth.project_writes import project_row
from .storage import Conflict

router = APIRouter(prefix="/api/v1/experiments")
legacy_local_router = APIRouter(prefix="/api/v1/local/experiments")


class Annotation(BaseModel):
    title: str = Field(max_length=80)
    note: str = Field(max_length=4000)
    revision: int = Field(ge=0)


class Selection(BaseModel):
    previous: str | None
    chosen: str | None


def selected(db, project):
    row = db.execute(
        "SELECT run_id FROM experiment_choices WHERE project_id=?", (project,)
    ).fetchone()
    return row[0] if row else None


def _run(db, run_id, owner_id):
    """Keep the ownership check and the edit in one transaction with respect to cleanup."""
    row = db.execute(
        "SELECT owner_id, project_id, kind, state FROM jobs WHERE id=?", (run_id,)
    ).fetchone()
    if row is None:
        raise KeyError(run_id)
    check_owner(row["owner_id"], owner_id)
    return row


@router.get("/{project}")
@legacy_local_router.get("/{project}")
def experiments(project: str, store: CurrentWorkspace):
    with store.connect(snapshot=True) as db:
        project_row(db, project, store.owner_id)
        rows = db.execute(
            "SELECT j.id,j.spec,j.state,n.title,n.note,n.revision FROM jobs j "
            "LEFT JOIN experiment_notes n ON n.run_id=j.id "
            "WHERE j.project_id=? AND j.owner_id IS ? AND j.kind='train' "
            "ORDER BY j.created DESC",
            (project, store.owner_id),
        )
        history = []
        for row in rows:
            spec = json.loads(row["spec"])
            config = spec.get("project") or {}
            model = next(
                (g for g in config.get("graphs", []) if g["kind"] == "model"), {}
            )
            nodes = model.get("nodes") or [{}]
            dataset = spec.get("dataset") or {}
            history.append(
                dict(
                    id=row["id"],
                    state=row["state"],
                    metrics=(["r2", "mae", "rmse"] if config.get("task") == "regression"
                             else ["accuracy", "macro_f1"]) + (["loss"] if config.get("backend") == "torch" else []),
                    title=row["title"] or "",
                    note=row["note"] or "",
                    revision=row["revision"] or 0,
                    model=nodes[0].get("type")
                    if config.get("backend") == "sklearn"
                    else "PyTorch",
                    dataset=dataset.get("name") or dataset.get("id"),
                    dataset_id=dataset.get("id"),
                    project_revision=spec.get("project_revision"),
                )
            )
        return {"runs": history, "chosen": selected(db, project)}


@router.put("/{project}/notes/{run}")
@legacy_local_router.put("/{project}/notes/{run}")
def annotate(project: str, run: str, body: Annotation, store: CurrentWorkspace):
    with store.connect(charge=True) as db:
        project_row(db, project, store.owner_id)
        job = _run(db, run, store.owner_id)
        if job["kind"] != "train" or job["project_id"] != project:
            raise KeyError(run)
        current = db.execute(
            "SELECT revision FROM experiment_notes WHERE run_id=?", (run,)
        ).fetchone()
        if (current[0] if current else 0) != body.revision:
            raise Conflict("Ghi chú đã thay đổi ở tab khác. Hãy tải lại trước khi lưu.")
        db.execute(
            "INSERT OR REPLACE INTO experiment_notes(run_id,title,note,revision) VALUES(?,?,?,?)",
            (run, body.title.strip(), body.note, body.revision + 1),
        )
    return {"revision": body.revision + 1}


@router.put("/{project}/selection")
@legacy_local_router.put("/{project}/selection")
def choose(project: str, body: Selection, store: CurrentWorkspace):
    with store.connect(charge=body.chosen is not None, write=True) as db:
        project_row(db, project, store.owner_id)
        job = _run(db, body.chosen, store.owner_id) if body.chosen is not None else None
        if selected(db, project) != body.previous:
            raise Conflict("Lựa chọn đã thay đổi ở tab khác. Hãy tải lại.")
        if job is None:
            db.execute("DELETE FROM experiment_choices WHERE project_id=?", (project,))
        else:
            if job["project_id"] != project or job["kind"] != "train" or job["state"] != "COMPLETED":
                raise ValueError("Chỉ chọn lượt hoàn tất thuộc dự án này.")
            db.execute(
                "INSERT OR REPLACE INTO experiment_choices(project_id,run_id) VALUES(?,?)",
                (project, body.chosen),
            )
    return {"chosen": body.chosen}
