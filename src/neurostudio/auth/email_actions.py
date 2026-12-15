"""Account lifecycle secrets are short-lived, purpose-bound and stored only as digests."""

from __future__ import annotations

from hashlib import sha256
import logging
import secrets
import sqlite3
from time import time

from .contracts import AuthError


EXPIRY = {"verify": 60, "reset": 15, "change": 15}
RESEND_INTERVAL = 60


def digest(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def invalid_link():
    return AuthError(
        "LINK_INVALID",
        "Liên kết không hợp lệ hoặc đã hết hạn. Hãy yêu cầu liên kết mới.",
        422,
    )


class EmailActions:
    def __init__(self, store, origin, transport, *, clock=time):
        self.store, self.origin, self.transport, self.clock = (
            store,
            origin,
            transport,
            clock,
        )
        with store.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS account_emails (
                    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    email TEXT NOT NULL,
                    verified_at REAL
                );
                CREATE TABLE IF NOT EXISTS email_actions (
                    digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    purpose TEXT NOT NULL, recipient TEXT NOT NULL, version INTEGER NOT NULL,
                    created REAL NOT NULL, expires REAL NOT NULL, delivered INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_email_actions_user ON email_actions(user_id,purpose);
                CREATE INDEX IF NOT EXISTS idx_email_actions_expiry ON email_actions(expires);
                CREATE TRIGGER IF NOT EXISTS expire_email_actions AFTER UPDATE OF session_version ON users
                    WHEN NEW.session_version != OLD.session_version
                    BEGIN DELETE FROM email_actions WHERE user_id=NEW.id; END;
            """)
            db.execute("DELETE FROM email_actions WHERE expires<=?", (self.clock(),))

    def verified(self, user):
        with self.store.connect() as db:
            return (
                db.execute(
                    "SELECT 1 FROM account_emails WHERE user_id=? AND email=? AND verified_at IS NOT NULL",
                    (user.id, user.email),
                ).fetchone()
                is not None
            )

    def enroll(self, user):
        # Only a newly registered, gated account may reset before verification.
        # Pre-existing accounts may contain data under an unconfirmed address.
        with self.store.connect(write=True) as db:
            db.execute(
                "INSERT OR IGNORE INTO account_emails(user_id,email) VALUES(?,?)",
                (user.id, user.email),
            )

    def forgot(self, users, email):
        user = users.get_by_email(email)
        if user:
            self.issue(user, "reset")

    def issue(self, user, purpose, recipient=None):
        now, minutes = self.clock(), EXPIRY[purpose]
        to = recipient or user.email
        token = secrets.token_urlsafe(32)
        key = digest(token)
        with self.store.connect(write=True) as db:
            db.execute("DELETE FROM email_actions WHERE expires<=?", (now,))
            if not db.execute(
                "SELECT 1 FROM users WHERE id=? AND email=? AND session_version=?",
                (user.id, user.email, user.session_version),
            ).fetchone():
                return False
            registered = db.execute(
                "SELECT verified_at FROM account_emails WHERE user_id=? AND email=?",
                (user.id, user.email),
            ).fetchone()
            if purpose == "reset" and not registered:
                return False
            if purpose == "verify" and registered and registered[0] is not None:
                return False
            if db.execute(
                "SELECT 1 FROM email_actions WHERE user_id=? AND purpose=? AND created>?",
                (user.id, purpose, now - RESEND_INTERVAL),
            ).fetchone():
                return False
            db.execute(
                "INSERT INTO email_actions(digest,user_id,purpose,recipient,version,created,expires) "
                "VALUES(?,?,?,?,?,?,?)",
                (
                    key,
                    user.id,
                    purpose,
                    to,
                    user.session_version,
                    now,
                    now + minutes * 60,
                ),
            )
        # Do not hold the database writer lock during network I/O. A failed
        # resend must not invalidate the previously delivered link.
        try:
            self.transport.send(
                to, purpose, f"{self.origin}/#{purpose}={token}", minutes
            )
        except Exception:
            logging.getLogger(__name__).warning(
                "Account email delivery failed (%s)", purpose
            )
            with self.store.connect(write=True) as db:
                db.execute("DELETE FROM email_actions WHERE digest=?", (key,))
            return None
        with self.store.connect(write=True) as db:
            if (
                db.execute(
                    "UPDATE email_actions SET delivered=1 WHERE digest=?", (key,)
                ).rowcount
                != 1
            ):
                return False
            db.execute(
                "DELETE FROM email_actions WHERE user_id=? AND purpose=? AND digest<>? AND created<=?",
                (user.id, purpose, key, now),
            )
        return True

    def _lookup(self, db, purpose, token):
        row = db.execute(
            "SELECT a.user_id,a.recipient,a.version,u.password_hash,u.email FROM email_actions a "
            "JOIN users u ON a.user_id=u.id WHERE a.digest=? AND a.purpose=? AND a.expires>? "
            "AND a.version=u.session_version AND a.delivered=1",
            (digest(token), purpose, self.clock()),
        ).fetchone()
        if not row or (purpose != "change" and row["recipient"] != row["email"]):
            raise invalid_link()
        return row

    def finish(self, service, purpose, token, password=None):
        with self.store.connect() as db:
            user = self._lookup(db, purpose, token)
        # Password hashing must not serialize unrelated SQLite writers.
        password_hash = user["password_hash"]
        if purpose == "verify" and not service.verify_password(password, password_hash):
            raise AuthError("INCORRECT_PASSWORD", "Mật khẩu hiện tại không đúng.", 422)
        if purpose == "reset":
            if service.verify_password(password, password_hash):
                raise AuthError(
                    "PASSWORD_UNCHANGED", "Chọn mật khẩu mới khác mật khẩu cũ.", 422
                )
            password_hash = service.hash_password(password)
        with self.store.connect(write=True) as db:
            row = self._lookup(db, purpose, token)
            # The trigger revokes all pending links. The updated session version
            # invalidates cookies and bearer tokens, including unverified sessions.
            try:
                db.execute(
                    "UPDATE users SET email=?,password_hash=?,session_version=session_version+1 WHERE id=?",
                    (row["recipient"], password_hash, row["user_id"]),
                )
            except sqlite3.IntegrityError:
                raise AuthError(
                    "EMAIL_UNAVAILABLE", "Địa chỉ email không khả dụng.", 409
                ) from None
            db.execute(
                "INSERT INTO account_emails(user_id,email,verified_at) VALUES(?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET email=excluded.email,verified_at=excluded.verified_at",
                (row["user_id"], row["recipient"], self.clock()),
            )
        return row["user_id"]
