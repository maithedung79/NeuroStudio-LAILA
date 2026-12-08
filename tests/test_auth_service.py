"""Unit test cho AuthService: mật khẩu scrypt, token HMAC-SHA256, TTL, revoke và log."""

from __future__ import annotations

import importlib
import logging

import pytest

from neurostudio.auth.service import (
    DEFAULT_TTL_SECONDS,
    AuthError,
    AuthenticatedUser,
    AuthService,
    UserRecord,
    _b64url_decode_strict,
)
from neurostudio.auth.session_store import InMemoryRevokedTokenStore


class FakeClock:
    def __init__(self, initial: float = 1_700_000_000.0) -> None:
        self.now = float(initial)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += float(seconds)


def _sample_user(display_name: str | None = "Kien Pham") -> UserRecord:
    return UserRecord(
        id="usr-123",
        username="kienpien",
        email="kien@example.com",
        display_name=display_name,
        is_active=True,
    )


def test_default_ttl_is_86400_seconds() -> None:
    assert DEFAULT_TTL_SECONDS == 86400.0
    clock = FakeClock(1_000.0)
    service = AuthService("super-secret-key-123456", clock=clock)
    _, expires_at = service.issue_token(_sample_user())
    assert expires_at == pytest.approx(1_000.0 + 86400.0)


@pytest.mark.parametrize("bad_ttl", [True, False, 0, -1, -0.5, float("inf"), float("-inf"), float("nan")])
def test_invalid_ttl_rejected(bad_ttl: object) -> None:
    with pytest.raises(ValueError):
        AuthService("super-secret-key-123456", ttl_seconds=bad_ttl)  # type: ignore[arg-type]


def test_password_hash_and_verify_with_unique_salts() -> None:
    service = AuthService("super-secret-key-123456")
    raw_pw = "MySecret@Pass123"

    h1 = service.hash_password(raw_pw)
    h2 = service.hash_password(raw_pw)

    assert h1 != h2
    assert service.verify_password(raw_pw, h1) is True
    assert service.verify_password(raw_pw, h2) is True
    assert service.verify_password("WrongPassword", h1) is False


@pytest.mark.parametrize("bad_b64", ["abc=", "abc====", "ab!cd", "ab cd", "", "A"])
def test_b64url_decode_strict_rejects_padding_and_garbage(bad_b64: str) -> None:
    with pytest.raises(ValueError):
        _b64url_decode_strict(bad_b64)


def test_verify_password_rejects_corrupted_hash_segments() -> None:
    service = AuthService("super-secret-key-123456")
    valid_hash = service.hash_password("MySecret@Pass123")
    parts = valid_hash.split("$")

    tampered_salt_eq = "$".join([*parts[:4], f"{parts[4]}==", parts[5]])
    tampered_dk_garbage = "$".join([*parts[:4], parts[4], f"{parts[5]}!@#"])

    assert service.verify_password("MySecret@Pass123", tampered_salt_eq) is False
    assert service.verify_password("MySecret@Pass123", tampered_dk_garbage) is False


def test_issue_and_verify_token_preserves_empty_display_name() -> None:
    clock = FakeClock(2_000.0)
    service = AuthService("super-secret-key-123456", ttl_seconds=3600, clock=clock)

    token, _ = service.issue_token(_sample_user(display_name=""))
    auth_user = service.verify_token(token)

    assert isinstance(auth_user, AuthenticatedUser)
    assert auth_user.id == "usr-123"
    assert auth_user.username == "kienpien"
    assert auth_user.email == "kien@example.com"
    assert auth_user.display_name == ""


@pytest.mark.parametrize(
    ("bad_id", "bad_username", "bad_email"),
    [
        ("", "kienpien", "kien@example.com"),
        ("   ", "kienpien", "kien@example.com"),
        ("usr-123", "", "kien@example.com"),
        ("usr-123", "kienpien", ""),
        ("usr-123", "kienpien", "   "),
    ],
)
def test_issue_token_rejects_missing_or_blank_required_fields(
    bad_id: str, bad_username: str, bad_email: str
) -> None:
    service = AuthService("super-secret-key-123456")
    invalid_user = UserRecord(
        id=bad_id,
        username=bad_username,
        email=bad_email,
        display_name="Test",
    )
    with pytest.raises(ValueError):
        service.issue_token(invalid_user)


def test_token_tamper_and_padding_rejected() -> None:
    service = AuthService("super-secret-key-123456")
    token, _ = service.issue_token(_sample_user())

    for mutated in [
        "invalid-token-format",
        f"{token}==",
        f"{token}====",
        f"{token}!!!",
        f"{token[:-1]}{'a' if token[-1] != 'a' else 'b'}",
    ]:
        with pytest.raises(AuthError) as exc_info:
            service.verify_token(mutated)
        assert exc_info.value.code == "TOKEN_INVALID"


def test_token_expiry_with_injected_clock() -> None:
    clock = FakeClock(10_000.0)
    service = AuthService("super-secret-key-123456", ttl_seconds=60, clock=clock)

    token, _ = service.issue_token(_sample_user())
    assert service.verify_token(token).username == "kienpien"

    clock.advance(60.0)
    with pytest.raises(AuthError) as exc_info:
        service.verify_token(token)
    assert exc_info.value.code == "TOKEN_EXPIRED"


def test_revoke_token_blocks_subsequent_verification() -> None:
    clock = FakeClock(10_000.0)
    store = InMemoryRevokedTokenStore(clock=clock)
    service = AuthService("super-secret-key-123456", session_store=store, clock=clock)

    token, _ = service.issue_token(_sample_user())
    assert service.verify_token(token).id == "usr-123"

    service.revoke_token(token)
    with pytest.raises(AuthError) as exc_info:
        service.verify_token(token)
    assert exc_info.value.code == "TOKEN_REVOKED"


def test_no_secret_or_password_leaked_in_logs(caplog: pytest.LogCaptureFixture) -> None:
    secret_val = "top-secret-signing-key-987654321"
    password_val = "plain-text-password-xyz-789"
    store = InMemoryRevokedTokenStore()
    service = AuthService(secret_val, session_store=store)

    with caplog.at_level(logging.DEBUG):
        pw_hash = service.hash_password(password_val)
        service.verify_password(password_val, pw_hash)
        service.verify_password("wrong", pw_hash)
        token, _ = service.issue_token(_sample_user())
        service.verify_token(token)
        service.revoke_token(token)

    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert secret_val not in combined_logs
    assert password_val not in combined_logs


def test_contracts_auth_service_protocol_compatibility() -> None:
    try:
        contracts_mod = importlib.import_module("neurostudio.auth.contracts")
    except ModuleNotFoundError:
        pytest.skip("Chưa có module neurostudio.auth.contracts trong môi trường test.")

    proto_cls = getattr(contracts_mod, "AuthService", None)
    if proto_cls is not None:
        service = AuthService("super-secret-key-123456")
        assert isinstance(service, proto_cls)