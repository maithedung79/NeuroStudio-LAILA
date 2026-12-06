"""Lưu trữ danh sách token đã thu hồi (revoked_tokens) tách biệt khỏi bảng users."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Protocol

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS revoked_tokens (
    jti TEXT PRIMARY KEY,
    expires_at REAL NOT NULL,
    revoked_at REAL NOT NULL
);
"""

_CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_revoked_tokens_expires_at
ON revoked_tokens (expires_at);
"""


class RevokedTokenStore(Protocol):
    """Giao diện lưu trữ các jti đã bị thu hồi."""

    def revoke(self, jti: str, expires_at: float) -> None: ...

    def is_revoked(self, jti: str) -> bool: ...

    def purge_expired(self, now: float) -> int: ...


class InMemoryRevokedTokenStore:
    """Store giả lập trong RAM dùng cho unit test không cần SQLite."""

    def __init__(self) -> None:
        self._revoked: dict[str, float] = {}

    def revoke(self, jti: str, expires_at: float) -> None:
        existing = self._revoked.get(jti)
        if existing is None or expires_at > existing:
            self._revoked[jti] = float(expires_at)

    def is_revoked(self, jti: str) -> bool:
        return jti in self._revoked

    def purge_expired(self, now: float) -> int:
        expired_jtis = [
            jti for jti, exp in self._revoked.items() if exp <= now
        ]
        for jti in expired_jtis:
            del self._revoked[jti]
        return len(expired_jtis)


class SQLiteRevokedTokenStore:
    """Store SQLite độc lập chỉ sở hữu bảng revoked_tokens và migration của nó."""

    def __init__(
        self,
        db_path: str | Path,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._db_path = Path(db_path)
        self._clock = clock
        self._migrate()

    @property
    def db_path(self) -> Path:
        return self._db_path

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self._db_path)

    def _migrate(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(_CREATE_TABLE_SQL)
            conn.execute(_CREATE_INDEX_SQL)

    def revoke(self, jti: str, expires_at: float) -> None:
        revoked_at = float(self._clock())
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO revoked_tokens (jti, expires_at, revoked_at)
                VALUES (?, ?, ?)
                """,
                (jti, float(expires_at), revoked_at),
            )

    def is_revoked(self, jti: str) -> bool:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE jti = ? LIMIT 1",
                (jti,),
            ).fetchone()
        return row is not None

    def purge_expired(self, now: float) -> int:
        with closing(self._connect()) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM revoked_tokens WHERE expires_at <= ?",
                (float(now),),
            )
            return cursor.rowcount