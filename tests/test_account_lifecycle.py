"""Mail is captured in memory. Every address and dataset is synthetic."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import logging
import sqlite3
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from neurostudio.api import create_app
from neurostudio.auth.contracts import AuthError
from neurostudio.auth.mailer import Mailer
from neurostudio.core.templates import template

API = "/api/v1"
AUTH = API + "/auth/"
ORIGIN = "https://studio.example.org"
USER = {
    "username": "learner",
    "email": "learner@example.org",
    "password": "workspace-test",
}


class Inbox:
    def __init__(self):
        self.messages = []
        self.fail = False

    def send(self, email, purpose, link, minutes):
        if self.fail:
            raise OSError("Delivery failed at " + link + " for " + email)
        assert link.startswith(ORIGIN + "/#")
        key, secret = urlsplit(link).fragment.split("=")
        assert key == purpose
        self.messages.append((email, purpose, secret, minutes))

    def last(self, purpose):
        return next(m[2] for m in reversed(self.messages) if m[1] == purpose)


def browser(app):
    client = TestClient(app, base_url=ORIGIN)
    session = client.get(API + "/session").json()
    client.headers["X-NeuroStudio"] = session["token"]
    return client


def register(client, user=USER):
    result = client.post(AUTH + "register", json=user)
    assert result.status_code == 201, result.text[:80]
    return result.json()["user"]


def login(client, password=None, identifier=None):
    return client.post(
        AUTH + "login",
        json={
            "identifier": identifier or USER["email"],
            "password": password or USER["password"],
        },
    )


@pytest.fixture
def mail(tmp_path, monkeypatch):
    inbox = Inbox()
    monkeypatch.setattr(Mailer, "configured", lambda: inbox)
    app = create_app(tmp_path, accounts=True, trusted_origin=ORIGIN, start_worker=False)
    now = [10000.0]
    app.state.email_actions.clock = lambda: now[0]
    with browser(app) as client:
        yield client, inbox, now


def verified(client, inbox):
    user = register(client)
    result = client.post(
        AUTH + "verify-email",
        json={"token": inbox.last("verify"), "password": USER["password"]},
    )
    assert result.json() == {"completed": True}, result.text
    data = login(client).json()
    assert data["user"]["email_verified"]
    return user["id"]


def test_pending_gate_works_with_resend_expiry_and_restart(mail, tmp_path):
    client, inbox, now = mail
    assert client.get(API + "/session").json()["email_enabled"]
    user = register(client)
    assert user["email_verified"] is False and len(inbox.messages) == 1
    old = inbox.last("verify")
    assert client.get(API + "/projects").json()["code"] == "EMAIL_VERIFICATION_REQUIRED"
    assert (
        client.post(
            API + "/datasets/import", files={"file": ("sample.csv", b"x,y")}
        ).status_code
        == 403
    )
    assert client.get(AUTH + "me").json()["user"]["email_verified"] is False
    with sqlite3.connect(tmp_path / "studio.db") as db:
        assert (
            db.execute("SELECT digest FROM email_actions").fetchone()[0]
            == hashlib.sha256(old.encode()).hexdigest()
        )
        assert old not in "\n".join(db.iterdump())
    assert client.post(AUTH + "resend-verification").status_code == 429
    now[0] += 61
    assert client.post(AUTH + "resend-verification").status_code == 202
    fresh = inbox.last("verify")
    assert fresh != old

    def verify(token, password=USER["password"]):
        return client.post(
            AUTH + "verify-email", json={"token": token, "password": password}
        )

    assert verify(old).json()["code"] == "LINK_INVALID"
    assert verify(fresh, "incorrect123").json()["code"] == "INCORRECT_PASSWORD"
    now[0] += 3600
    assert verify(fresh).json()["code"] == "LINK_INVALID"
    assert client.post(AUTH + "resend-verification").status_code == 202
    assert verify(inbox.last("verify")).status_code == 200
    assert verify(inbox.last("verify")).json()["code"] == "LINK_INVALID"
    assert client.get(AUTH + "me").status_code == 401
    restarted = create_app(
        tmp_path, accounts=True, trusted_origin=ORIGIN, start_worker=False
    )
    with browser(restarted) as second:
        assert login(second).json()["user"]["email_verified"]
        assert second.get(API + "/projects").json() == []


def test_password_recovery_is_generic_and_revokes_all_sessions(mail):
    client, inbox, now = mail
    verified(client, inbox)
    peer = browser(client.app)
    assert login(peer).status_code == 200
    recover = AUTH + "forgot-password"
    unknown = peer.post(recover, json={"email": "unknown@example.org"})
    existing = client.post(recover, json={"email": USER["email"].upper()})
    assert unknown.status_code == existing.status_code == 202
    assert unknown.content == existing.content
    client.post(recover, json={"email": USER["email"]})
    assert len(inbox.messages) == 2
    token = inbox.last("reset")
    assert client.post(AUTH + "confirm-email", json={"token": token}).status_code == 422
    now[0] += 900
    updated = {"token": token, "password": "new-test-password"}
    assert (
        client.post(AUTH + "reset-password", json=updated).json()["code"]
        == "LINK_INVALID"
    )
    client.post(recover, json={"email": USER["email"]})
    updated["token"] = inbox.last("reset")
    assert client.post(AUTH + "reset-password", json=updated).status_code == 200
    assert peer.post(AUTH + "reset-password", json=updated).status_code == 422
    assert (
        client.get(AUTH + "me").status_code == peer.get(AUTH + "me").status_code == 401
    )
    assert login(peer).status_code == 401
    assert login(peer, updated["password"]).status_code == 200


def test_delivery_failure_preserves_older_link_and_no_secrets_in_logs(mail, caplog):
    client, inbox, now = mail
    register(client)
    now[0] += 61
    inbox.fail = True
    with caplog.at_level(logging.WARNING):
        assert client.post(AUTH + "resend-verification").status_code == 503
    assert USER["email"] not in caplog.text and "#verify=" not in caplog.text
    assert (
        client.post(
            AUTH + "verify-email",
            json={"token": inbox.last("verify"), "password": USER["password"]},
        ).status_code
        == 200
    )


def test_simultaneous_completion_is_atomic(mail):
    client, inbox, _ = mail
    register(client)
    actions = client.app.state.email_actions

    def apply(_):
        try:
            return bool(
                actions.finish(
                    client.app.state.auth_service,
                    "verify",
                    inbox.last("verify"),
                    USER["password"],
                )
            )
        except AuthError as error:
            assert error.code == "LINK_INVALID"
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(apply, range(2))) == [False, True]


def test_email_change_keeps_old_address_until_confirmed_and_invalidates_reset(mail):
    client, inbox, _ = mail
    verified(client, inbox)
    new = "updated@example.org"
    client.post(AUTH + "forgot-password", json={"email": USER["email"]})
    payload = {"email": new, "password": "incorrect123"}
    assert client.post(AUTH + "change-email", json=payload).status_code == 422
    payload["password"] = USER["password"]
    assert client.post(AUTH + "change-email", json=payload).status_code == 202
    assert client.get(AUTH + "me").json()["user"]["email"] == USER["email"]
    assert inbox.messages[-1][0] == new
    assert (
        client.post(
            AUTH + "confirm-email", json={"token": inbox.last("change")}
        ).status_code
        == 200
    )
    assert login(client).status_code == 401
    assert login(client, identifier=new).json()["user"]["email_verified"]
    assert (
        client.post(
            AUTH + "reset-password",
            json={"token": inbox.last("reset"), "password": "different123"},
        ).status_code
        == 422
    )
    assert client.patch(AUTH + "me", json={"display_name": "New"}).json()["user"][
        "email_verified"
    ]


def test_legacy_address_cannot_reset_until_password_confirmed(tmp_path, monkeypatch):
    app = create_app(tmp_path, accounts=True, trusted_origin=ORIGIN, start_worker=False)
    with browser(app) as legacy:
        assert "email_verified" not in register(legacy)
        assert (
            legacy.post(
                API + "/projects", json=template("iris").model_dump()
            ).status_code
            == 200
        )
        assert legacy.post(AUTH + "forgot-password", json={}).status_code in (404, 405)
    inbox = Inbox()
    monkeypatch.setattr(Mailer, "configured", lambda: inbox)
    upgraded = create_app(
        tmp_path, accounts=True, trusted_origin=ORIGIN, start_worker=False
    )
    with browser(upgraded) as client:
        assert login(client).json()["user"]["email_verified"] is False
        assert (
            client.post(
                AUTH + "forgot-password", json={"email": USER["email"]}
            ).status_code
            == 202
        )
        assert not inbox.messages
        assert client.post(AUTH + "resend-verification").status_code == 202
        assert (
            client.post(
                AUTH + "verify-email",
                json={"token": inbox.last("verify"), "password": USER["password"]},
            ).status_code
            == 200
        )
        assert login(client).status_code == 200
        assert len(client.get(API + "/projects").json()) == 1


def test_sign_out_all_and_confirmed_closure_preserve_other_workspace(mail):
    client, inbox, _ = mail
    owner = verified(client, inbox)
    peer = browser(client.app)
    assert login(peer).status_code == 200
    assert (
        client.post(
            AUTH + "sign-out-all", json={"password": USER["password"]}
        ).status_code
        == 200
    )
    assert peer.get(AUTH + "me").status_code == 401
    login(client)
    second = register(peer, dict(USER, username="another", email="another@example.org"))
    store = client.app.state.store
    other = store.for_owner(second["id"])
    ws = store.for_owner(owner)
    body = template("iris").model_dump()
    safe = other.create(body)
    local = store.create(body)
    ws.create(body)
    ws.archive_project(ws.create(body)["id"], 1)
    ws.save_progress("data", {"completed": False})
    key = uuid4().hex
    folder = ws.root / "datasets" / key
    folder.mkdir(parents=True)
    (folder / "source.csv").write_bytes(b"abc")
    ws.save_dataset(key, {"id": key, "name": "example"})
    close = AUTH + "close-account"
    command = {"username": USER["username"], "password": USER["password"]}
    assert (
        client.post(close, json=dict(command, password="incorrect")).status_code == 422
    )
    assert client.post(close, json=dict(command, username="another")).status_code == 422
    job = ws.enqueue("profile", {})
    assert client.post(close, json=command).status_code == 409
    assert folder.exists()
    ws.cancel_queued(job["id"])
    assert client.post(close, json=command).json() == {
        "closed": True,
        "pending_files": 0,
    }
    assert login(client).status_code == 401
    assert not folder.exists()
    assert store.project(local["id"]) == local
    assert other.project(safe["id"]) == safe
    with store.connect() as db:
        for table in ("projects", "archived_projects", "progress", "jobs", "datasets"):
            assert not db.execute(
                f"SELECT 1 FROM {table} WHERE owner_id=?", (owner,)
            ).fetchone()
        assert db.execute("SELECT count(*) FROM versions").fetchone()[0] == 2
        for table in ("account_emails", "email_actions"):
            assert not db.execute(
                f"SELECT 1 FROM {table} WHERE user_id=?", (owner,)
            ).fetchone()


def test_mail_requires_tls_and_trusted_origin(tmp_path, monkeypatch):
    monkeypatch.setenv("NEUROSTUDIO_SMTP_HOST", "localhost")
    monkeypatch.setenv("NEUROSTUDIO_SMTP_FROM", "studio@example.org")
    monkeypatch.setenv("NEUROSTUDIO_SMTP_SECURITY", "plain")
    with pytest.raises(ValueError, match="starttls"):
        Mailer.configured()
    monkeypatch.setenv("NEUROSTUDIO_SMTP_SECURITY", "starttls")
    with pytest.raises(ValueError, match="trusted-origin"):
        create_app(tmp_path, accounts=True, start_worker=False)
    monkeypatch.setenv("NEUROSTUDIO_SMTP_USER", "example")
    with pytest.raises(ValueError, match="username"):
        Mailer.configured()
