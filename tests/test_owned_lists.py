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
