"""Atomic, repeatable upgrade from the single-user SQLite workspace."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from .repository import ensure_users_schema, validate_db_path


def migrate_ownership(db_path: str | Path) -> None:
    """Keep existing rows local (NULL). Never infer ownership from account order."""
    db_path = validate_db_path(db_path)
    with closing(sqlite3.connect(db_path, timeout=15)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        if not version or version[0] not in ("1", "2"):
            raise RuntimeError("DATABASE_VERSION_UNSUPPORTED")

        ensure_users_schema(db)
        for table, order in (
            ("projects", "updated DESC"),
            ("archived_projects", "deleted DESC"),
            ("jobs", "created DESC"),
            ("datasets", "id"),
        ):
            columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
            if "owner_id" not in columns:
                db.execute(
                    f"ALTER TABLE {table} ADD COLUMN owner_id TEXT REFERENCES users(id)"
                )
            db.execute(
                f"CREATE INDEX IF NOT EXISTS idx_{table}_owner ON {table}(owner_id, {order})"
            )

        # Lesson ids are shared. A single-column primary key would overwrite another
        # learner's answer. SQLite considers NULLs distinct in a composite index.
        if "owner_id" not in {
            row[1] for row in db.execute("PRAGMA table_info(progress)")
        }:
            db.execute("ALTER TABLE progress RENAME TO progress_v1")
            db.execute(
                "CREATE TABLE progress(id TEXT NOT NULL, body TEXT, "
                "owner_id TEXT REFERENCES users(id), PRIMARY KEY(owner_id,id))"
            )
            db.execute("INSERT INTO progress(id,body) SELECT id,body FROM progress_v1")
            db.execute("DROP TABLE progress_v1")
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_progress_local "
            "ON progress(id) WHERE owner_id IS NULL"
        )
        db.execute("UPDATE meta SET value='2' WHERE key='schema' AND value='1'")
