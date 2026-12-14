import sqlite3

import pytest

from neurostudio.auth.contracts import AuthError
from neurostudio.auth.repository import SQLiteUserRepository
from neurostudio.core.templates import template
from neurostudio.storage import Store


def test_create_and_clone_are_atomic_and_ignore_input_owner(tmp_path):
    store = Store(tmp_path)
    user = SQLiteUserRepository(tmp_path / "studio.db").create_user(
        username="user",
        email="user@example.org",
        display_name="User",
        password_hash="test-only",
    )
    view = store.for_owner(user.id)
    original = view.create(
        dict(template("iris").model_dump(), owner_id="other", name="x" * 120)
    )
    assert "owner_id" not in original["project"]
    copy = view.clone(original["id"])
    assert len(copy["project"]["name"]) == 120
    assert view.project(original["id"]) == original
    with pytest.raises(AuthError):
        store.for_owner("other").clone(original["id"])
    with pytest.raises(KeyError):
        view.clone("absent")
    with pytest.raises(sqlite3.IntegrityError):
        store.for_owner("missing").create(original["project"])
    with store.connect() as db:
        db.execute(
            "CREATE TRIGGER abort_version BEFORE INSERT ON versions "
            "BEGIN SELECT RAISE(ABORT,'cannot save'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        view.clone(original["id"])
    assert view.projects() == [copy, original]
    assert store.projects() == []
    with store.connect() as db:
        assert db.execute("SELECT count(*) FROM versions").fetchone()[0] == 2


def test_fake_writer_checks_owner_before_decoding_or_writing():
    import json
    from neurostudio.auth.project_writes import write_clone, write_project

    class MemoryWriter:
        def __init__(self):
            self.rows = {"foreign": ("B", "unreadable"), "legacy": (None, "{}")}

        def load(self, identifier):
            return self.rows[identifier]

        def insert(self, payload, owner_id):
            identifier = str(len(self.rows))
            self.rows[identifier] = (owner_id, payload)
            return identifier

    writer = MemoryWriter()
    incoming = {"name": "Source", "owner_id": "B", "training": {"epochs": 3}}
    source = write_project(writer, incoming, "A")
    before = writer.load(source)
    copy = write_clone(writer, source, "A", name="Copy")
    owner, payload = writer.load(copy)
    assert owner == "A" and json.loads(payload) == {
        "name": "Copy",
        "training": {"epochs": 3},
    }
    assert writer.load(source) == before
    assert incoming["owner_id"] == "B"
    for key in ("foreign", "legacy"):
        with pytest.raises(AuthError):
            write_clone(writer, key, "A")
    with pytest.raises(KeyError):
        write_clone(writer, "missing", "A")
    assert len(writer.rows) == 4


def test_caught_failure_rolls_back_only_the_incomplete_clone(tmp_path):
    from neurostudio.auth.project_writes import clone_project, create_project

    store = Store(tmp_path)
    with store.connect(write=True) as db:
        source = create_project(db, {"name": "original"}, None)
        db.execute(
            "CREATE TEMP TRIGGER fail_history BEFORE INSERT ON versions "
            "BEGIN SELECT RAISE(ABORT, 'history failed'); END"
        )
        with pytest.raises(sqlite3.IntegrityError, match="history failed"):
            clone_project(db, source, None)
        assert db.in_transaction
        db.execute("DROP TRIGGER fail_history")
        second = create_project(db, {"name": "other"}, None)
    with store.connect() as db:
        assert {row[0] for row in db.execute("SELECT id FROM projects")} == {
            source,
            second,
        }
        assert {row[0] for row in db.execute("SELECT project_id FROM versions")} == {
            source,
            second,
        }
