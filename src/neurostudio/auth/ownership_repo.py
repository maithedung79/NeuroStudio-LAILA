"""Resource identity is the pair (kind, id). All SQL identifiers are constants."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from .contracts import AuthError


TABLES = {
    "project": "projects",
    "run": "jobs",
    "archive": "archived_projects",
    "dataset": "datasets",
}


def check_owner(owner_id: str | None, expected: str | None) -> None:
    if owner_id != expected:
        raise AuthError(
            "FORBIDDEN_RESOURCE", "Bạn không có quyền truy cập dữ liệu này.", 403
        )


class SQLiteOwnershipRepository:
    def __init__(self, path: Path):
        self.path = path

    def _table(self, kind: str) -> str:
        if kind not in TABLES:
            raise ValueError("RESOURCE_TYPE_UNKNOWN")
        return TABLES[kind]

    def exists(self, resource_type: str, resource_id: str) -> bool:
        table = self._table(resource_type)
        with closing(sqlite3.connect(self.path)) as db:
            return (
                db.execute(
                    f"SELECT 1 FROM {table} WHERE id=?", (resource_id,)
                ).fetchone()
                is not None
            )

    def get_owner_id(self, resource_type: str, resource_id: str) -> str | None:
        table = self._table(resource_type)
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                f"SELECT owner_id FROM {table} WHERE id=?", (resource_id,)
            ).fetchone()
            return row[0] if row else None

    def list_owned_ids(self, resource_type: str, owner_id: str) -> list[str]:
        table = self._table(resource_type)
        with closing(sqlite3.connect(self.path)) as db:
            return [
                r[0]
                for r in db.execute(
                    f"SELECT id FROM {table} WHERE owner_id=?", (owner_id,)
                )
            ]

    def assign_owner(self, resource_type: str, resource_id: str, owner_id: str) -> None:
        """Explicit administrative migration only. HTTP writes insert the owner atomically."""
        table = self._table(resource_type)
        if not owner_id:
            raise ValueError("OWNER_REQUIRED")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                f"SELECT owner_id FROM {table} WHERE id=?", (resource_id,)
            ).fetchone()
            if not row:
                raise KeyError(resource_id)
            if row[0] is not None:
                check_owner(row[0], owner_id)
                return
            db.execute(
                f"UPDATE {table} SET owner_id=? WHERE id=?", (owner_id, resource_id)
            )
