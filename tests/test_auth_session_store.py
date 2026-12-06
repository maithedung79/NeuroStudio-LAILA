from __future__ import annotations

import sqlite3
from pathlib import Path

from neurostudio.auth.session_store import (
    InMemoryRevokedTokenStore,
    SQLiteRevokedTokenStore,
)


def test_in_memory_store_revoke_and_lookup() -> None:
    store = InMemoryRevokedTokenStore()

    assert store.is_revoked("jti-1") is False
    store.revoke("jti-1", expires_at=1000.0)
    assert store.is_revoked("jti-1") is True

    # Thu hồi lặp lại không lỗi
    store.revoke("jti-1", expires_at=1000.0)
    assert store.is_revoked("jti-1") is True


def test_in_memory_store_purge_expired() -> None:
    store = InMemoryRevokedTokenStore()
    store.revoke("expired-1", expires_at=100.0)
    store.revoke("expired-2", expires_at=200.0)
    store.revoke("active-1", expires_at=300.0)

    removed = store.purge_expired(now=200.0)

    assert removed == 2
    assert store.is_revoked("expired-1") is False
    assert store.is_revoked("expired-2") is False
    assert store.is_revoked("active-1") is True


def test_sqlite_store_persists_across_reopen(tmp_path: Path) -> None:
    db_file = tmp_path / "sessions.db"

    store_v1 = SQLiteRevokedTokenStore(db_file, clock=lambda: 1_764_200_000.0)
    assert store_v1.is_revoked("jti-persist") is False
    store_v1.revoke("jti-persist", expires_at=1_764_286_400.0)
    assert store_v1.is_revoked("jti-persist") is True

    # Mở lại một thể hiện store hoàn toàn mới trên cùng file SQLite
    store_v2 = SQLiteRevokedTokenStore(db_file)
    assert store_v2.is_revoked("jti-persist") is True
    assert store_v2.is_revoked("jti-unknown") is False


def test_sqlite_store_revoke_is_idempotent(tmp_path: Path) -> None:
    db_file = tmp_path / "sessions.db"
    store = SQLiteRevokedTokenStore(db_file)

    store.revoke("jti-dup", expires_at=5000.0)
    store.revoke("jti-dup", expires_at=5000.0)

    assert store.is_revoked("jti-dup") is True


def test_sqlite_store_purge_expired_persists(tmp_path: Path) -> None:
    db_file = tmp_path / "sessions.db"
    store = SQLiteRevokedTokenStore(db_file)
    store.revoke("old-jti", expires_at=100.0)
    store.revoke("new-jti", expires_at=500.0)

    removed = store.purge_expired(now=200.0)
    assert removed == 1

    reopened = SQLiteRevokedTokenStore(db_file)
    assert reopened.is_revoked("old-jti") is False
    assert reopened.is_revoked("new-jti") is True


def test_sqlite_store_only_creates_revoked_tokens_table(tmp_path: Path) -> None:
    db_file = tmp_path / "sessions.db"
    SQLiteRevokedTokenStore(db_file)

    conn = sqlite3.connect(db_file)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
    finally:
        conn.close()

    assert tables == {"revoked_tokens"}