"""Configure the two independent cookies and the durable account service."""

from __future__ import annotations

import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit

from fastapi import FastAPI

from .throttle import AuthThrottle
from .account import create_account_router
from .email_actions import EmailActions
from .lifecycle import create_lifecycle_router
from .mailer import Mailer
from .ownership_repo import SQLiteOwnershipRepository
from .repository import SQLiteUserRepository
from .routes import create_auth_router
from .service import AuthService
from .session_store import SQLiteRevokedTokenStore


def parse_origin(value: str | None):
    if not value:
        return None
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.password is not None
        or url.path not in ("", "/")
        or url.query
        or url.fragment
        or any(c in value for c in "*\\?#")
        or any(c.isspace() for c in value)
        or url.port == 0
    ):
        raise ValueError(
            "Cần một nguồn HTTPS chính xác, không có đường dẫn hay ký tự đại diện."
        )
    return url._replace(path="", netloc=url.netloc.lower())


def signing_key(root: Path) -> bytes | str:
    if "NEUROSTUDIO_AUTH_SECRET" in os.environ:
        return os.environ["NEUROSTUDIO_AUTH_SECRET"]
    path = root / ".auth-key"
    # The launcher holds the workspace lock. Never overwrite a key, even on restart.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_bytes()
    key = secrets.token_bytes(32)
    with os.fdopen(fd, "wb") as file:
        file.write(key)
    return key


def configure_accounts(
    app: FastAPI,
    accounts: bool,
    trusted_origin: str | None,
    *,
    mailer: Mailer | None = None,
) -> None:
    state = app.state
    state.accounts = accounts
    state.email_actions = None
    state.trusted_origin = parse_origin(trusted_origin)
    state.secure_cookies = bool(state.trusted_origin)
    root = state.store.root
    db = root / "studio.db"
    state.ownership = SQLiteOwnershipRepository(db)
    if not accounts:
        if trusted_origin:
            raise ValueError("Chế độ cục bộ chỉ chạy trên loopback.")
        return
    users = SQLiteUserRepository(db)
    sessions = SQLiteRevokedTokenStore(db)
    sessions.purge_expired()
    service = AuthService(
        secret=signing_key(root), session_store=sessions, lookup_user=users.get_by_id
    )
    transport = mailer or Mailer.configured()
    if transport:
        if not state.trusted_origin:
            raise ValueError("SMTP requires an explicit HTTPS --trusted-origin.")
        state.email_actions = EmailActions(
            state.store, state.trusted_origin.geturl(), transport
        )
    state.auth_service = service
    state.auth_throttle = AuthThrottle()
    app.include_router(create_auth_router(users, service))
    app.include_router(create_account_router(users, service))
    app.include_router(
        create_lifecycle_router(users, service, state.store, state.email_actions)
    )
