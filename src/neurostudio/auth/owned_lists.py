"""Apply visibility before offset/limit to an ordered collection of identifiers."""

from .contracts import AuthenticatedUser, OwnershipRepository


def owned_page(
    repo: OwnershipRepository,
    kind: str,
    owner_id: str,
    ordered_ids: list[str],
    offset: int,
    limit: int,
) -> tuple[list[str], int]:
    if kind not in {"project", "run"}:
        raise ValueError("RESOURCE_TYPE_UNKNOWN")
    if not owner_id:
        raise ValueError("OWNER_REQUIRED")
    if offset < 0 or limit < 1:
        raise ValueError("INVALID_PAGE")
    allowed = set(repo.list_owned_ids(kind, owner_id))
    visible = [resource_id for resource_id in ordered_ids if resource_id in allowed]
    return visible[offset : offset + limit], len(visible)


def session_page(
    repo: OwnershipRepository,
    user: AuthenticatedUser,
    kind: str,
    ordered_ids: list[str],
    *,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[str], int]:
    """Read-route adapter. Only a verified session supplies the owner."""
    return owned_page(repo, kind, user.id, ordered_ids, offset, limit)
