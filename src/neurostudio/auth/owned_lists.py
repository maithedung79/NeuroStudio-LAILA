"""Apply visibility before offset/limit to an ordered collection of identifiers."""

from .contracts import OwnershipRepository


def owned_page(
    repo: OwnershipRepository,
    kind: str,
    owner_id: str,
    ordered_ids: list[str],
    offset: int,
    limit: int,
) -> tuple[list[str], int]:
    allowed = set(repo.list_owned_ids(kind, owner_id))
    visible = [resource_id for resource_id in ordered_ids if resource_id in allowed]
    return visible[offset : offset + limit], len(visible)
