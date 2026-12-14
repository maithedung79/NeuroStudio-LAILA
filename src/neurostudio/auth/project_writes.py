"""Create projects and clones in the caller's transaction, including revision 1."""

import json
import sqlite3
import time
import uuid

from ..util import canonical
from .ownership_repo import check_owner


def project_row(
    db: sqlite3.Connection, project_id: str, owner_id: str | None
) -> sqlite3.Row:
    row = db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    if row is None:
        raise KeyError(project_id)
    check_owner(row["owner_id"], owner_id)
    return row


def create_project(db: sqlite3.Connection, body: dict, owner_id: str | None) -> str:
    project_id, now = uuid.uuid4().hex, time.time()
    payload = canonical(
        {key: value for key, value in body.items() if key != "owner_id"}
    )
    db.execute(
        "INSERT INTO projects(id,revision,body,updated,owner_id) VALUES(?,1,?,?,?)",
        (project_id, payload, now, owner_id),
    )
    db.execute(
        "INSERT INTO versions(project_id,revision,body,created) VALUES(?,1,?,?)",
        (project_id, payload, now),
    )
    return project_id


def clone_project(
    db: sqlite3.Connection,
    source: str,
    owner_id: str | None,
    *,
    name: str | None = None,
) -> str:
    original = project_row(db, source, owner_id)
    body = json.loads(original["body"])
    suffix = " (bản sao)"
    body["name"] = name or body["name"][: 120 - len(suffix)].rstrip() + suffix
    return create_project(db, body, owner_id)
