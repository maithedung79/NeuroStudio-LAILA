"""Bind the API to a user's workspace, or explicitly to the local workspace."""

from typing import Annotated, Protocol

from fastapi import Depends, Request

from ..storage import Workspace
from .contracts import AuthError
from .dependencies import get_current_user
from .ownership_repo import check_owner


def current_workspace(request: Request) -> Workspace:
    state = request.app.state
    if not state.accounts:
        return state.store.for_owner(None)
    user = get_current_user(request)
    actions = getattr(state, "email_actions", None)
    if actions and not actions.verified(user):
        raise AuthError(
            "EMAIL_VERIFICATION_REQUIRED", "Xác minh email trước khi mở dự án.", 403
        )
    return state.store.for_owner(user.id)


CurrentWorkspace = Annotated[Workspace, Depends(current_workspace)]


class OwnershipLookup(Protocol):
    """The guard needs an existence check to distinguish NULL from missing."""

    def get_owner_id(self, resource_type: str, resource_id: str) -> str | None: ...

    def exists(self, resource_type: str, resource_id: str) -> bool: ...


def ownership_repository(request: Request) -> OwnershipLookup:
    return request.app.state.ownership


def require_resource_owner(resource_type: str):
    """FastAPI guard for resources referenced by a path parameter named id."""

    def guard(
        id: str,
        store: CurrentWorkspace,
        repo: OwnershipLookup = Depends(ownership_repository),
    ):
        actual = repo.get_owner_id(resource_type, id)
        if actual is None and not repo.exists(resource_type, id):
            raise KeyError(id)
        check_owner(actual, store.owner_id)

    return guard


def local_only(store: CurrentWorkspace):
    if store.owner_id is not None:
        raise AuthError("LOCAL_ONLY", "Thao tác này chỉ dành cho chế độ cục bộ.", 403)


def check_training_options(store: Workspace, settings: dict):
    if store.owner_id is None:
        return
    if any(
        settings.get(key)
        for key in ("metric_code", "loss_code", "pretrained_path", "hf_model")
    ):
        raise AuthError(
            "LOCAL_ONLY",
            "Mã Python tùy chỉnh và đường dẫn mô hình chỉ dùng trong chế độ cục bộ.",
            403,
        )
