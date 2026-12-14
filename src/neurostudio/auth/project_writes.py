"""Create projects and clones in the caller's transaction, including revision 1."""

import json
import sqlite3
import time
from typing import Protocol
import uuid

from ..util import canonical
from .ownership_repo import check_owner


class ProjectWriter(Protocol):
    """Storage boundary for an existing transaction, independent of FastAPI."""

    def load(self, identifier: str) -> tuple[str | None, str]: ...

    def insert(self, payload: str, owner_id: str | None) -> str: ...


def _row(db: sqlite3.Connection, project_id: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    if row is None:
        raise KeyError(project_id)
    return row


def project_row(
    db: sqlite3.Connection, project_id: str, owner_id: str | None
) -> sqlite3.Row:
    row = _row(db, project_id)
    check_owner(row["owner_id"], owner_id)
    return row


class SQLiteProjectWriter:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def load(self, identifier: str) -> tuple[str | None, str]:
        row = _row(self.db, identifier)
        return row["owner_id"], row["body"]

    def insert(self, payload: str, owner_id: str | None) -> str:
        project_id, now = uuid.uuid4().hex, time.time()
        # A caller can handle a failed clone and still commit other changes.
        # Never commit the surrounding transaction here.
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")
        self.db.execute("SAVEPOINT project_write")
        try:
            self.db.execute(
                "INSERT INTO projects(id,revision,body,updated,owner_id) VALUES(?,1,?,?,?)",
                (project_id, payload, now, owner_id),
            )
            self.db.execute(
                "INSERT INTO versions(project_id,revision,body,created) VALUES(?,1,?,?)",
                (project_id, payload, now),
            )
        except Exception:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK TO project_write")
            raise
        finally:
            if self.db.in_transaction:
                self.db.execute("RELEASE project_write")
        return project_id


def write_project(writer: ProjectWriter, body: dict, owner_id: str | None) -> str:
    payload = canonical(
        {key: value for key, value in body.items() if key != "owner_id"}
    )
    return writer.insert(payload, owner_id)


def write_clone(
    writer: ProjectWriter, source: str, owner_id: str | None, *, name: str | None = None
) -> str:
    original_owner, payload = writer.load(source)
    check_owner(original_owner, owner_id)
    body = json.loads(payload)
    suffix = " (bản sao)"
    body["name"] = name or body["name"][: 120 - len(suffix)].rstrip() + suffix
    return write_project(writer, body, owner_id)


def create_project(db: sqlite3.Connection, body: dict, owner_id: str | None) -> str:
    return write_project(SQLiteProjectWriter(db), body, owner_id)


def clone_project(
    db: sqlite3.Connection,
    source: str,
    owner_id: str | None,
    *,
    name: str | None = None,
) -> str:
    return write_clone(SQLiteProjectWriter(db), source, owner_id, name=name)
