"""Legacy content is preserved and an interrupted schema upgrade is reversible."""

import sqlite3
from contextlib import closing

import pytest

from neurostudio.auth.ownership_migration import migrate_ownership
from neurostudio.storage import Store


def legacy_database(db):
    db.executescript("""
        CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
        INSERT INTO meta VALUES('schema','1');
        CREATE TABLE projects(id TEXT PRIMARY KEY,revision INTEGER,body TEXT,updated REAL);
        INSERT INTO projects VALUES('legacy',1,'{"name":"Old"}',1);
        CREATE TABLE archived_projects(id TEXT PRIMARY KEY,body TEXT,deleted REAL);
        INSERT INTO archived_projects VALUES('deleted','{}',3);
        CREATE TABLE jobs(id TEXT PRIMARY KEY,kind TEXT,state TEXT,spec TEXT,project_id TEXT,
                          parent_id TEXT,created REAL,updated REAL,idempotency TEXT UNIQUE,error TEXT);
        INSERT INTO jobs VALUES('run','profile','COMPLETED','{}','legacy',NULL,2,3,NULL,NULL);
        CREATE TABLE progress(id TEXT PRIMARY KEY,body TEXT);
        INSERT INTO progress VALUES('intro','{"completed":true}');
        CREATE TABLE datasets(id TEXT PRIMARY KEY,body TEXT);
        INSERT INTO datasets VALUES('source','{"kind":"csv"}');
    """)


def test_legacy_ownership_upgrade_preserves_content(tmp_path):
    path = tmp_path / "studio.db"
    tables = ("projects", "jobs", "archived_projects", "datasets", "progress")
    with closing(sqlite3.connect(path)) as db:
        legacy_database(db)
        before = {
            table: db.execute(f"SELECT * FROM {table}").fetchall() for table in tables
        }
        for _ in range(2):
            migrate_ownership(path)
            for table in tables:
                rows = db.execute(f"SELECT * FROM {table}").fetchall()
                assert rows == [row + (None,) for row in before[table]]
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
            assert db.execute(
                "SELECT value FROM meta WHERE key='schema'"
            ).fetchone() == ("2",)
    store = Store(tmp_path)
    assert store.project("legacy")["project"]["name"] == "Old"
    assert store.progress()["intro"]["completed"]
    assert store.for_owner("someone").progress() == {}
    store.save_progress("intro", {"completed": False})
    assert store.progress() == {"intro": {"completed": False}}


def test_migration_rolls_back_all_ownership_changes(tmp_path):
    path = tmp_path / "studio.db"
    with closing(sqlite3.connect(path)) as db:
        legacy_database(db)
        db.execute(
            "CREATE TRIGGER fail BEFORE UPDATE ON meta BEGIN SELECT RAISE(ABORT, 'interrupted'); END"
        )
        with pytest.raises(sqlite3.IntegrityError, match="interrupted"):
            migrate_ownership(path)
        assert db.execute("SELECT value FROM meta").fetchone() == ("1",)
        for table in ("projects", "jobs", "archived_projects", "datasets", "progress"):
            assert "owner_id" not in {
                row[1] for row in db.execute(f"PRAGMA table_info({table})")
            }
        assert db.execute("SELECT COUNT(*) FROM progress").fetchone()[0] == 1
        assert db.execute("PRAGMA table_info(users)").fetchall() == []
        db.execute("DROP TRIGGER fail")
    migrate_ownership(path)


def test_new_database_is_repeatable(tmp_path):
    Store(tmp_path)
    store = Store(tmp_path)
    assert store.projects() == store.jobs() == []
    with store.connect() as db:
        assert (
            db.execute("PRAGMA foreign_key_list(projects)").fetchone()["table"]
            == "users"
        )
        assert "idx_jobs_owner" in {
            row["name"] for row in db.execute("PRAGMA index_list(jobs)")
        }


def test_repeat_upgrade_preserves_mixed_owners_and_foreign_keys(tmp_path):
    from neurostudio.auth.repository import SQLiteUserRepository

    path = tmp_path / "studio.db"
    with closing(sqlite3.connect(path)) as db:
        legacy_database(db)
    store = Store(tmp_path)
    owner = SQLiteUserRepository(path).create_user(
        username="alice",
        email="alice@example.org",
        display_name="Alice",
        password_hash="fake",
    )
    workspace = store.for_owner(owner.id)
    project = workspace.create({"name": "new"})
    workspace.enqueue("profile", {}, project["id"])

    def snapshot():
        with store.connect() as db:
            return {
                table: [
                    tuple(row)
                    for row in db.execute(f"SELECT * FROM {table} ORDER BY id")
                ]
                for table in ("jobs", "projects")
            }

    before = snapshot()
    for _ in range(2):
        migrate_ownership(path)
        assert snapshot() == before
    with store.connect() as db:
        for table in ("projects", "jobs"):
            keys = {
                (r["from"], r["table"], r["to"])
                for r in db.execute(f"PRAGMA foreign_key_list({table})")
            }
            assert ("owner_id", "users", "id") in keys
            assert (
                db.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE owner_id IS NULL"
                ).fetchone()[0]
                == 1
            )
            assert (
                db.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE owner_id=?", (owner.id,)
                ).fetchone()[0]
                == 1
            )


def test_failed_upgrade_restores_existing_account_schema(tmp_path):
    path = tmp_path / "studio.db"
    with closing(sqlite3.connect(path)) as db:
        legacy_database(db)
        db.executescript("""
            CREATE TABLE users(id TEXT PRIMARY KEY, username TEXT, email TEXT,
                               display_name TEXT, password_hash TEXT, created_at REAL);
            INSERT INTO users VALUES('A','alice','a@example.org','Alice','fake',1);
            CREATE TRIGGER fail BEFORE UPDATE ON meta
            BEGIN SELECT RAISE(ABORT, 'interrupted'); END;
        """)
        before = list(db.iterdump())
        with pytest.raises(sqlite3.IntegrityError, match="interrupted"):
            migrate_ownership(path)
        assert list(db.iterdump()) == before
        db.execute("DROP TRIGGER fail")
        migrate_ownership(path)
        assert db.execute("SELECT id,session_version FROM users").fetchall() == [
            ("A", 0)
        ]
        assert db.execute("SELECT owner_id FROM projects").fetchall() == [(None,)]
