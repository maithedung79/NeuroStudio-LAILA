"""Visibility is computed separately for each kind, before pagination."""

from neurostudio.auth.owned_lists import owned_page


class Lists:
    def list_owned_ids(self, resource_type, owner_id):
        return {
            ("project", "A"): ["1", "4", "2"],
            ("project", "B"): ["3"],
            ("run", "B"): ["1", "4"],
            ("run", "A"): ["3"],
        }.get((resource_type, owner_id), [])


def test_owned_page_filters_then_counts_in_original_order():
    repo = Lists()
    order = ["legacy", "2", "3", "4", "1"]
    assert owned_page(repo, "project", "A", order, 0, 2) == (["2", "4"], 3)
    assert owned_page(repo, "project", "A", order, 2, 2) == (["1"], 3)
    assert owned_page(repo, "project", "B", order, 0, 2) == (["3"], 1)
    assert owned_page(repo, "run", "A", order, 0, 2) == (["3"], 1)
    assert owned_page(repo, "run", "B", order, 0, 2) == (["4", "1"], 2)
    assert owned_page(repo, "run", "empty", order, 0, 2) == ([], 0)


def test_session_page_uses_real_owner_and_keeps_same_id_separate(tmp_path):
    from neurostudio.auth.contracts import AuthenticatedUser
    from neurostudio.auth.owned_lists import session_page
    from neurostudio.auth.ownership_repo import SQLiteOwnershipRepository
    from neurostudio.auth.repository import SQLiteUserRepository
    from neurostudio.storage import Store

    store = Store(tmp_path)
    path = tmp_path / "studio.db"
    users = SQLiteUserRepository(path)

    def user(name):
        record = users.create_user(
            username=name,
            email=name + "@example.org",
            display_name=name,
            password_hash="fake",
        )
        return AuthenticatedUser(record.id, name, record.email, name, 9999999999)

    a, b = user("alice"), user("bob")
    project = store.for_owner(a.id).create({"name": "one"})
    run = store.for_owner(b.id).enqueue("profile", {})
    with store.connect(write=True) as db:
        db.execute("UPDATE jobs SET id=? WHERE id=?", (project["id"], run["id"]))
    legacy = store.create({"name": "legacy"})
    repo = SQLiteOwnershipRepository(path)
    order = [legacy["id"], "absent", project["id"]]
    assert session_page(repo, a, "project", order, limit=1) == ([project["id"]], 1)
    assert session_page(repo, b, "project", order) == ([], 0)
    assert session_page(repo, a, "run", order) == ([], 0)
    assert session_page(repo, b, "run", order) == ([project["id"]], 1)
    assert session_page(repo, b, "run", order, offset=1) == ([], 1)


def test_invalid_page_or_owner_is_rejected_before_lookup():
    import pytest

    for args in (
        ("run", "", 0, 1),
        ("project", "A", -1, 2),
        ("run", "A", 0, 0),
        ("other", "A", 0, 1),
    ):
        kind, owner, offset, limit = args
        with pytest.raises(ValueError):
            owned_page(Lists(), kind, owner, ["1"], offset, limit)
