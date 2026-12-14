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
