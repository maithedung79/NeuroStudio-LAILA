"""Project library, version history and optimistic edits."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator

from .auth.permissions import (
    CurrentWorkspace,
    check_training_options,
    require_resource_owner,
)
from .core.schema import Project
from .storage import Workspace

router = APIRouter(prefix="/api/v1")
owned_project = Depends(require_resource_owner("project"))


class InputProject(Project):
    @model_validator(mode="before")
    @classmethod
    def drop_client_owner(cls, value):
        if isinstance(value, dict) and "owner_id" in value:
            return {k: v for k, v in value.items() if k != "owner_id"}
        return value


class Revision(BaseModel):
    revision: int = Field(strict=True, ge=1)


class Edit(Revision):
    project: InputProject


class Clone(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)


def project_body(store: Workspace, project: Project):
    check_training_options(store, project.training.model_dump())
    if store.owner_id and project.data.dataset_id not in {
        "iris",
        "diabetes",
        "cifar10",
        "unavailable",
    }:
        store.dataset(project.data.dataset_id)
    return project.model_dump()


@router.get("/projects")
def projects(store: CurrentWorkspace):
    return store.projects()


@router.post("/projects")
def create(store: CurrentWorkspace, project: InputProject, import_job: str | None = None):
    return store.create(project_body(store, project), import_job=import_job)


@router.get("/project-trash")
def trash(store: CurrentWorkspace):
    return store.archived_projects()


@router.post("/project-trash/{id}/restore")
def restore_project(id: str, store: CurrentWorkspace):
    return store.restore_project(id)


@router.delete("/projects/{id}")
def delete_project(id: str, store: CurrentWorkspace, body: Revision):
    return store.archive_project(id, body.revision)


@router.get("/projects/{id}")
def get_project(id: str, store: CurrentWorkspace):
    return store.project(id)


@router.put("/projects/{id}", dependencies=[owned_project])
def save_project(id: str, store: CurrentWorkspace, body: Edit):
    return store.update(id, body.revision, project_body(store, body.project))


@router.post("/projects/{id}/clone")
def clone(id: str, store: CurrentWorkspace, body: Clone | None = None):
    return store.clone(id, name=body.name if body else None)


@router.get("/projects/{id}/backup")
def backup(id: str, store: CurrentWorkspace):
    return store.project(id)["project"]


@router.get("/projects/{id}/versions")
def versions(id: str, store: CurrentWorkspace):
    return store.versions(id)


@router.get("/projects/{id}/versions/{revision}")
def version(id: str, revision: int, store: CurrentWorkspace):
    return store.version(id, revision)


@router.post("/projects/{id}/versions/{revision}/restore")
def restore_version(id: str, revision: int, store: CurrentWorkspace, body: Revision):
    # Versions are immutable. update checks the live revision inside BEGIN IMMEDIATE.
    source = store.version(id, revision)
    project = Project.model_validate(source["project"])
    return store.update(id, body.revision, project_body(store, project))
