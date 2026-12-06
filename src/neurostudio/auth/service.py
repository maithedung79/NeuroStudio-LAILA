"""Dịch vụ xác thực thuần Python (scrypt + HMAC-SHA256) theo docs/API.md.

Hướng dẫn khởi tạo nhanh:
    1. Chạy thực tế (lưu thu hồi phiên bền vững bằng SQLite):
        >>> from neurostudio.auth.service import AuthService
        >>> from neurostudio.auth.session_store import SQLiteRevokedTokenStore
        >>> store = SQLiteRevokedTokenStore("data/sessions.db")
        >>> auth = AuthService(secret="your-strong-secret", session_store=store)

    2. Đọc cấu hình từ biến môi trường:
        - NEUROSTUDIO_AUTH_SECRET: khóa bí mật ký HMAC-SHA256 (bắt buộc nếu không
          truyền tham số secret).
        - NEUROSTUDIO_AUTH_TTL_SECONDS: thời hạn phiên tính bằng giây (mặc định 86400).
        >>> auth = AuthService(session_store=store)

    3. Kiểm thử độc lập (không cần DB thật, kiểm soát thời gian):
        >>> from neurostudio.auth.session_store import InMemoryRevokedTokenStore
        >>> now = 1_764_200_000.0
        >>> auth = AuthService(
        ...     secret="test-secret",
        ...     ttl_seconds=3600,
        ...     session_store=InMemoryRevokedTokenStore(),
        ...     clock=lambda: now,
        ... )
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from neurostudio.auth.session_store import (
    InMemoryRevokedTokenStore,
    RevokedTokenStore,
)

try:
    from neurostudio.auth.contracts import (
        AuthenticatedUser,
        AuthError,
        UserRecord,
    )
except ImportError:
    # Fallback khớp 100% docs/API.md để chạy độc lập trước khi PR #6 merge vào main.
    @dataclass(frozen=True)
    class UserRecord:  # type: ignore[no-redef]
        id: str
        username: str
        email: str
        display_name: str
        password_hash: str
        created_at: float

    @dataclass(frozen=True)
    class AuthenticatedUser:  # type: ignore[no-redef]
        id: str
        username: str
        email: str
        display_name: str
        expires_at: float

    class AuthError(Exception):  # type: ignore[no-redef]
        """Lỗi xác thực có kèm mã lỗi chuẩn theo docs/API.md."""

        def __init__(self, code: str, detail: str, status_code: int = 401) -> None:
            super().__init__(detail)
            self.code = code
            self.detail = detail
            self.status_code = status_code


DEFAULT_TTL_SECONDS = 86400
SECRET_ENV_VAR = "NEUROSTUDIO_AUTH_SECRET"
TTL_ENV_VAR = "NEUROSTUDIO_AUTH_TTL_SECONDS"

_SCRYPT_PREFIX = "scrypt"
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SCRYPT_SALT_BYTES = 16
_SCRYPT_MAXMEM = 64 * 1024 * 1024

_TOKEN_HEADER = {"alg": "HS256", "typ": "JWT"}


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def _is_valid_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class AuthService:
    """Triển khai AuthService thuần Python dùng scrypt và HMAC-SHA256."""

    def __init__(
        self,
        secret: str | bytes | None = None,
        *,
        ttl_seconds: int | float | None = None,
        session_store: RevokedTokenStore | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        raw_secret = secret if secret is not None else os.environ.get(SECRET_ENV_VAR)
        if raw_secret is None:
            msg = f"Thiếu secret ký token (truyền secret hoặc đặt {SECRET_ENV_VAR})."
            raise ValueError(msg)

        secret_bytes = (
            raw_secret.encode("utf-8")
            if isinstance(raw_secret, str)
            else bytes(raw_secret)
        )
        if not secret_bytes:
            msg = "Secret ký token không được để trống."
            raise ValueError(msg)

        resolved_ttl = self._resolve_ttl(ttl_seconds)
        if resolved_ttl <= 0:
            msg = "ttl_seconds phải lớn hơn 0."
            raise ValueError(msg)

        self._secret = secret_bytes
        self._ttl_seconds = float(resolved_ttl)
        self._session_store: RevokedTokenStore = (
            session_store if session_store is not None else InMemoryRevokedTokenStore()
        )
        self._clock = clock

    @staticmethod
    def _resolve_ttl(ttl_seconds: int | float | None) -> float:
        if ttl_seconds is not None:
            return float(ttl_seconds)
        env_ttl = os.environ.get(TTL_ENV_VAR)
        if env_ttl is None:
            return float(DEFAULT_TTL_SECONDS)
        try:
            return float(env_ttl)
        except ValueError as exc:
            msg = f"Biến môi trường {TTL_ENV_VAR} không phải số hợp lệ."
            raise ValueError(msg) from exc

    @property
    def ttl_seconds(self) -> float:
        return self._ttl_seconds

    def __repr__(self) -> str:
        store_name = type(self._session_store).__name__
        return (
            f"AuthService(ttl_seconds={self._ttl_seconds}, "
            f"session_store={store_name})"
        )

    def hash_password(self, plain_password: str) -> str:
        """Băm mật khẩu bằng hashlib.scrypt với salt ngẫu nhiên."""
        if not isinstance(plain_password, str) or not plain_password.strip():
            msg = "Mật khẩu phải là chuỗi không rỗng."
            raise ValueError(msg)

        salt = secrets.token_bytes(_SCRYPT_SALT_BYTES)
        derived = hashlib.scrypt(
            plain_password.encode("utf-8"),
            salt=salt,
            n=_SCRYPT_N,
            r=_SCRYPT_R,
            p=_SCRYPT_P,
            maxmem=_SCRYPT_MAXMEM,
            dklen=_SCRYPT_DKLEN,
        )
        salt_b64 = _b64url_encode(salt)
        dk_b64 = _b64url_encode(derived)
        return f"{_SCRYPT_PREFIX}${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${dk_b64}"

    def verify_password(self, plain_password: str, password_hash: str) -> bool:
        """Kiểm tra mật khẩu khớp với chuỗi hash scrypt theo thời gian hằng."""
        if not isinstance(plain_password, str) or not isinstance(password_hash, str):
            return False

        parts = password_hash.split("$")
        if len(parts) != 6 or parts[0] != _SCRYPT_PREFIX:
            return False

        try:
            n = int(parts[1])
            r = int(parts[2])
            p = int(parts[3])
            if n <= 1 or (n & (n - 1)) != 0 or r <= 0 or p <= 0:
                return False
            salt = _b64url_decode(parts[4])
            expected_dk = _b64url_decode(parts[5])
            if not salt or not expected_dk:
                return False
            candidate_dk = hashlib.scrypt(
                plain_password.encode("utf-8"),
                salt=salt,
                n=n,
                r=r,
                p=p,
                maxmem=_SCRYPT_MAXMEM,
                dklen=len(expected_dk),
            )
        except (ValueError, OverflowError):
            return False

        return hmac.compare_digest(candidate_dk, expected_dk)

    def issue_token(self, user: UserRecord) -> tuple[str, float]:
        """Cấp token ký HMAC-SHA256 kèm exp và jti từ UserRecord."""
        now = float(self._clock())
        expires_at = now + self._ttl_seconds
        payload = {
            "sub": user.id,
            "username": user.username,
            "email": user.email,
            "display_name": user.display_name,
            "iat": now,
            "exp": expires_at,
            "jti": secrets.token_urlsafe(16),
        }

        header_b64 = _b64url_encode(
            json.dumps(_TOKEN_HEADER, separators=(",", ":"), sort_keys=True).encode(
                "utf-8"
            )
        )
        payload_b64 = _b64url_encode(
            json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        signature = hmac.new(self._secret, signing_input, hashlib.sha256).digest()
        sig_b64 = _b64url_encode(signature)
        return f"{header_b64}.{payload_b64}.{sig_b64}", expires_at

    def verify_token(self, token: str) -> AuthenticatedUser:
        """Xác thực chữ ký, hạn dùng và trạng thái thu hồi, trả AuthenticatedUser."""
        payload = self._decode_and_verify_signature(token)

        expires_at = float(payload["exp"])
        jti = payload["jti"]
        now = float(self._clock())

        if now >= expires_at:
            raise AuthError(
                code="TOKEN_EXPIRED",
                detail="Phiên đăng nhập đã hết hạn.",
                status_code=401,
            )

        if self._session_store.is_revoked(jti):
            raise AuthError(
                code="TOKEN_EXPIRED",
                detail="Phiên đăng nhập đã đăng xuất hoặc bị thu hồi.",
                status_code=401,
            )

        return AuthenticatedUser(
            id=payload["sub"],
            username=payload["username"],
            email=payload["email"],
            display_name=payload["display_name"],
            expires_at=expires_at,
        )

    def revoke_token(self, token: str) -> None:
        """Thu hồi token bằng cách lưu jti và thời điểm hết hạn vào session store."""
        payload = self._decode_and_verify_signature(token)
        self._session_store.revoke(payload["jti"], float(payload["exp"]))

    def _decode_and_verify_signature(self, token: str) -> dict[str, Any]:
        if not isinstance(token, str) or not token:
            raise AuthError(
                code="TOKEN_INVALID",
                detail="Token sai chữ ký hoặc không hợp lệ.",
                status_code=401,
            )

        parts = token.split(".")
        if len(parts) != 3 or any(not part for part in parts):
            raise AuthError(
                code="TOKEN_INVALID",
                detail="Token sai chữ ký hoặc không hợp lệ.",
                status_code=401,
            )

        header_b64, payload_b64, sig_b64 = parts

        try:
            signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
            provided_sig = _b64url_decode(sig_b64)
        except (UnicodeEncodeError, ValueError) as exc:
            raise AuthError(
                code="TOKEN_INVALID",
                detail="Token sai chữ ký hoặc không hợp lệ.",
                status_code=401,
            ) from exc

        expected_sig = hmac.new(self._secret, signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            raise AuthError(
                code="TOKEN_INVALID",
                detail="Token sai chữ ký hoặc không hợp lệ.",
                status_code=401,
            )

        try:
            header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
            payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        except (UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
            raise AuthError(
                code="TOKEN_INVALID",
                detail="Token sai chữ ký hoặc không hợp lệ.",
                status_code=401,
            ) from exc

        if not isinstance(header, dict) or header.get("alg") != "HS256":
            raise AuthError(
                code="TOKEN_INVALID",
                detail="Token sai chữ ký hoặc không hợp lệ.",
                status_code=401,
            )

        if not isinstance(payload, dict) or not self._has_valid_claims(payload):
            raise AuthError(
                code="TOKEN_INVALID",
                detail="Token sai chữ ký hoặc không hợp lệ.",
                status_code=401,
            )

        return payload

    @staticmethod
    def _has_valid_claims(payload: dict[str, Any]) -> bool:
        required_non_empty_str = ("sub", "username", "email", "display_name", "jti")
        for key in required_non_empty_str:
            value = payload.get(key)
            if not isinstance(value, str) or not value:
                return False

        return _is_valid_number(payload.get("exp"))