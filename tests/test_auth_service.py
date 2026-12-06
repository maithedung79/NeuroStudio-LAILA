from __future__ import annotations

import base64
import json
import logging
from pathlib import Path

import pytest

from neurostudio.auth.service import (
    DEFAULT_TTL_SECONDS,
    SECRET_ENV_VAR,
    TTL_ENV_VAR,
    AuthenticatedUser,
    AuthError,
    AuthService,
    UserRecord,
)
from neurostudio.auth.session_store import (
    InMemoryRevokedTokenStore,
    SQLiteRevokedTokenStore,
)


def _sample_user() -> UserRecord:
    return UserRecord(
        id="usr_01JTEST0001",
        username="nguyen_van_a",
        email="a@example.com",
        display_name="Nguyễn Văn A",
        password_hash="scrypt$unused",
        created_at=1_764_200_000.0,
    )


class FakeClock:
    def __init__(self, current: float) -> None:
        self.current = current

    def __call__(self) -> float:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += seconds


def test_password_hash_verify_and_unique_salt() -> None:
    service = AuthService(secret="super-secret-key")
    password = "StrongPassword123!"

    hash_1 = service.hash_password(password)
    hash_2 = service.hash_password(password)

    assert hash_1 != hash_2
    assert password not in hash_1
    assert service.verify_password(password, hash_1) is True
    assert service.verify_password(password, hash_2) is True
    assert service.verify_password("WrongPassword123!", hash_1) is False


@pytest.mark.parametrize(
    "bad_hash",
    [
        "",
        "plain_text_password",
        "scrypt$16384$8$1$only_five_parts",
        "bcrypt$16384$8$1$abc$def",
        "scrypt$notanint$8$1$abc$def",
        "scrypt$15$8$1$abc$def",
        "scrypt$16384$8$1$***invalid***$def",
    ],
)
def test_verify_password_handles_malformed_hashes(bad_hash: str) -> None:
    service = AuthService(secret="super-secret-key")
    assert service.verify_password("StrongPassword123!", bad_hash) is False


def test_hash_password_rejects_empty_or_whitespace() -> None:
    service = AuthService(secret="super-secret-key")
    with pytest.raises(ValueError):
        service.hash_password("")
    with pytest.raises(ValueError):
        service.hash_password("   ")


def test_issue_and_verify_token_default_ttl() -> None:
    clock = FakeClock(1_764_200_000.0)
    service = AuthService(
        secret="super-secret-key",
        session_store=InMemoryRevokedTokenStore(),
        clock=clock,
    )
    user = _sample_user()

    assert service.ttl_seconds == DEFAULT_TTL_SECONDS == 86400

    token, expires_at = service.issue_token(user)
    assert expires_at == 1_764_200_000.0 + 86400.0

    authenticated = service.verify_token(token)
    assert authenticated == AuthenticatedUser(
        id=user.id,
        username=user.username,
        email=user.email,
        display_name=user.display_name,
        expires_at=expires_at,
    )

    # Token không chứa password_hash
    payload_segment = token.split(".")[1]
    padding = "=" * (-len(payload_segment) % 4)
    decoded_payload = json.loads(base64.urlsafe_b64decode(payload_segment + padding))
    assert "password_hash" not in decoded_payload


def test_token_expiration_with_injected_clock() -> None:
    clock = FakeClock(1_764_200_000.0)
    service = AuthService(secret="super-secret-key", ttl_seconds=600, clock=clock)
    token, _ = service.issue_token(_sample_user())

    clock.advance(599.0)
    assert service.verify_token(token).id == "usr_01JTEST0001"

    clock.advance(1.0)
    with pytest.raises(AuthError) as exc_info:
        service.verify_token(token)

    assert exc_info.value.code == "TOKEN_EXPIRED"
    assert exc_info.value.status_code == 401


def test_verify_token_rejects_tampered_payload_or_signature() -> None:
    clock = FakeClock(1_764_200_000.0)
    service = AuthService(secret="secret-a", clock=clock)
    other_service = AuthService(secret="secret-b", clock=clock)
    token, _ = service.issue_token(_sample_user())

    # Sai secret
    with pytest.raises(AuthError) as wrong_secret_exc:
        other_service.verify_token(token)
    assert wrong_secret_exc.value.code == "TOKEN_INVALID"
    assert wrong_secret_exc.value.status_code == 401

    # Sửa chữ ký
    header_b64, payload_b64, sig_b64 = token.split(".")
    tampered_sig = ("A" if sig_b64[0] != "A" else "B") + sig_b64[1:]
    with pytest.raises(AuthError) as bad_sig_exc:
        service.verify_token(f"{header_b64}.{payload_b64}.{tampered_sig}")
    assert bad_sig_exc.value.code == "TOKEN_INVALID"

    # Sửa payload giữ nguyên chữ ký
    fake_payload = base64.urlsafe_b64encode(
        json.dumps(
            {
                "sub": "usr_admin",
                "username": "admin",
                "email": "admin@example.com",
                "display_name": "Admin",
                "exp": 9_999_999_999.0,
                "jti": "fake-jti",
            }
        ).encode("utf-8")
    ).rstrip(b"=").decode("ascii")
    with pytest.raises(AuthError) as bad_payload_exc:
        service.verify_token(f"{header_b64}.{fake_payload}.{sig_b64}")
    assert bad_payload_exc.value.code == "TOKEN_INVALID"


@pytest.mark.parametrize(
    "bad_token",
    [
        "",
        "not-a-token",
        "only.two",
        "a.b.c.d",
        "...",
        "!!!.@@@.###",
    ],
)
def test_verify_token_rejects_malformed_format(bad_token: str) -> None:
    service = AuthService(secret="super-secret-key")
    with pytest.raises(AuthError) as exc_info:
        service.verify_token(bad_token)

    assert exc_info.value.code == "TOKEN_INVALID"
    assert exc_info.value.status_code == 401


def test_revoke_token_blocks_only_revoked_jti() -> None:
    clock = FakeClock(1_764_200_000.0)
    service = AuthService(
        secret="super-secret-key",
        session_store=InMemoryRevokedTokenStore(),
        clock=clock,
    )
    user = _sample_user()
    token_1, _ = service.issue_token(user)
    token_2, _ = service.issue_token(user)

    assert token_1 != token_2

    service.revoke_token(token_1)

    with pytest.raises(AuthError) as exc_info:
        service.verify_token(token_1)
    assert exc_info.value.code == "TOKEN_EXPIRED"
    assert exc_info.value.status_code == 401

    # Token thứ 2 cùng user vẫn hợp lệ vì có jti riêng
    assert service.verify_token(token_2).id == user.id


def test_revocation_persists_after_reopening_sqlite_store(tmp_path: Path) -> None:
    db_file = tmp_path / "sessions.db"
    clock = FakeClock(1_764_200_000.0)

    store_1 = SQLiteRevokedTokenStore(db_file, clock=clock)
    service_1 = AuthService(
        secret="persist-secret",
        ttl_seconds=3600,
        session_store=store_1,
        clock=clock,
    )
    token, _ = service_1.issue_token(_sample_user())
    assert service_1.verify_token(token).id == "usr_01JTEST0001"

    service_1.revoke_token(token)

    # Khởi tạo lại store và service mới trên cùng file SQLite
    store_2 = SQLiteRevokedTokenStore(db_file, clock=clock)
    service_2 = AuthService(
        secret="persist-secret",
        ttl_seconds=3600,
        session_store=store_2,
        clock=clock,
    )
    with pytest.raises(AuthError) as exc_info:
        service_2.verify_token(token)

    assert exc_info.value.code == "TOKEN_EXPIRED"
    assert exc_info.value.status_code == 401


def test_configuration_via_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(SECRET_ENV_VAR, "env-secret-value")
    monkeypatch.setenv(TTL_ENV_VAR, "1800")

    service = AuthService()
    assert service.ttl_seconds == 1800.0


def test_invalid_configuration_raises_value_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(SECRET_ENV_VAR, raising=False)
    with pytest.raises(ValueError):
        AuthService()

    with pytest.raises(ValueError):
        AuthService(secret="")

    with pytest.raises(ValueError):
        AuthService(secret="valid", ttl_seconds=0)


def test_secret_and_password_never_exposed_in_repr_or_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = "ultra-sensitive-hmac-secret-999"
    password = "MyTopSecretPassword!2026"

    with caplog.at_level(logging.DEBUG):
        service = AuthService(secret=secret)
        hashed = service.hash_password(password)
        assert service.verify_password(password, hashed) is True
        token, _ = service.issue_token(_sample_user())
        service.verify_token(token)
        service.revoke_token(token)

    assert secret not in repr(service)
    assert secret not in caplog.text
    assert password not in caplog.text