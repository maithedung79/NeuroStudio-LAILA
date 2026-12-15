"""HTTP contract tests using only injected in-memory collaborators."""

from dataclasses import asdict

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from neurostudio.auth.contracts import AuthenticatedUser, AuthError, DuplicateUserError, UserRecord
from neurostudio.auth.routes import create_auth_router


class Users:
    def __init__(self):
        self.users = {}

    def get_by_id(self, user_id):
        return self.users.get(user_id)

    def get_by_identifier(self, identifier):
        return next(
            (
                user
                for user in self.users.values()
                if identifier.lower() in {user.username.lower(), user.email}
            ),
            None,
        )

    def create_user(self, **fields):
        if self.get_by_identifier(fields["username"]) or self.get_by_identifier(fields["email"]):
            raise DuplicateUserError()
        user = UserRecord(id=str(len(self.users)), created_at=1.0, **fields)
        self.users[user.id] = user
        return user


class Sessions:
    def __init__(self):
        self.tokens = {}
        self.revoked = set()

    def hash_password(self, password):
        return f"fake-hash-{password}"

    def verify_password(self, password, password_hash):
        return self.hash_password(password) == password_hash

    def issue_token(self, user):
        token = f"test-{len(self.tokens)}"
        self.tokens[token] = AuthenticatedUser(
            user.id, user.username, user.email, user.display_name, 111.0
        )
        return token, 111.0

    def verify_token(self, token):
        if token in self.revoked:
            raise AuthError("TOKEN_EXPIRED", "Expired")
        if token not in self.tokens:
            raise AuthError("TOKEN_INVALID", "Invalid")
        return self.tokens[token]

    def revoke_token(self, token):
        self.revoked.add(token)


AUTH = "/api/v1/auth"
DATA = {"username": " Test.user ", "email": " TRAIN@example.org ", "password": "  Testing  "}
CSRF = {"X-NeuroStudio": "local"}


@pytest.fixture
def client():
    app = FastAPI()
    app.state.users = Users()
    app.include_router(create_auth_router(app.state.users, Sessions()))
    with TestClient(app) as browser:
        browser.cookies.set("neuro_session", "local")
        yield browser


def test_lifecycle(client):
    created = client.post(AUTH + "/register", json=DATA, headers=CSRF)
    assert created.status_code == 201
    account = asdict(client.app.state.users.get_by_id("0"))
    assert account.pop("password_hash") != DATA["password"]
    assert account["email"] == "train@example.org"
    assert account["username"] == account["display_name"] == "Test.user"
    assert created.json() == {
        "user": account,
        "token_type": "bearer",
        "access_token": "test-0",
        "expires_at": 111.0,
    }
    cookie = created.headers["set-cookie"].lower()
    assert all(attr in cookie for attr in ("neuro_auth=", "httponly", "samesite=strict", "path=/"))
    assert created.headers["cache-control"] == "no-store"
    assert client.get(AUTH + "/me").json() == {"user": account, "expires_at": 111.0}
    assert client.post(AUTH + "/logout", headers=CSRF).json() == {"logged_out": True}
    assert "neuro_auth" not in client.cookies and client.cookies["neuro_session"] == "local"
    assert client.get(AUTH + "/me").json()["code"] == "AUTH_REQUIRED"
    for identifier in (" TEST.user ", "TRAIN@EXAMPLE.ORG"):
        response = client.post(
            AUTH + "/login", headers=CSRF, json={"identifier": identifier, "password": DATA["password"]}
        )
        assert response.status_code == 200
        assert response.json()["user"] == account
        assert "password" not in response.text
    client.app.state.users.users.clear()
    assert client.get(AUTH + "/me").status_code == 401


def test_bearer_is_independent_of_cookie(client):
    response = client.post(AUTH + "/register", json=DATA, headers=CSRF)
    bearer = {"Authorization": "Bearer " + response.json()["access_token"]}
    current = client.post(
        AUTH + "/login", headers=CSRF, json={"identifier": "test.user", "password": DATA["password"]}
    )
    assert current.status_code == 200
    for value in ("Basic bad", "Bearer ", "Bearer unknown", "Bearer a b"):
        result = client.get(AUTH + "/me", headers={"Authorization": value})
        assert result.status_code == 401 and result.json()["code"] == "TOKEN_INVALID"
    assert client.get(AUTH + "/me", headers=bearer).status_code == 200
    assert client.post(AUTH + "/logout", headers=bearer).status_code == 200
    assert client.get(AUTH + "/me", headers=bearer).json()["code"] == "TOKEN_EXPIRED"
    assert client.get(AUTH + "/me").status_code == 200


@pytest.mark.parametrize("headers", [{}, {"X-NeuroStudio": "wrong"}])
def test_cookie_writes_require_csrf(client, headers):
    assert client.post(AUTH + "/register", json=DATA, headers=headers).status_code == 403
    assert client.post(AUTH + "/register", json=DATA, headers=CSRF).status_code == 201
    login = {"identifier": "Test.user", "password": DATA["password"]}
    assert client.post(AUTH + "/login", json=login, headers=headers).status_code == 403
    assert client.post(AUTH + "/logout", headers=headers).json()["code"] == "CSRF_REJECTED"
    assert client.get(AUTH + "/me").status_code == 200


@pytest.mark.parametrize(
    "field,invalid",
    [
        ("username", "ab"),
        ("username", "z" * 33),
        ("username", "bad name"),
        ("email", "x@@y.org"),
        ("email", "x@a"),
        ("email", ".a@a.org"),
        ("email", "x@a-.org"),
        ("email", "a" * 250 + "@a.org"),
        ("password", "short"),
        ("password", " " * 8),
        ("password", "x" * 129),
        ("display_name", "n" * 81),
        ("password", None),
    ],
)
def test_registration_validation(client, field, invalid):
    response = client.post(AUTH + "/register", json={**DATA, field: invalid}, headers=CSRF)
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR" and response.json()["field"] == field
    assert DATA["password"] not in response.text
    assert not client.app.state.users.users


def test_login_and_conflict_errors(client):
    user = client.post(AUTH + "/register", json={**DATA, "display_name": "  Lâm  "}, headers=CSRF)
    assert user.json()["user"]["display_name"] == "Lâm"
    for replacement in ({"username": "Other"}, {"email": "other@example.org"}):
        conflict = client.post(AUTH + "/register", json={**DATA, **replacement}, headers=CSRF)
        assert conflict.status_code == 409 and conflict.json()["code"] == "USER_ALREADY_EXISTS"
    for data in ({}, {"identifier": "  ", "password": "test"}, {"identifier": "abc", "password": ""}):
        invalid = client.post(AUTH + "/login", json=data, headers=CSRF)
        assert invalid.status_code == 422 and invalid.json()["code"] == "VALIDATION_ERROR"
    wrong = [
        client.post(AUTH + "/login", headers=CSRF, json={"identifier": name, "password": "wrong"})
        for name in ["unknown", "Test.user"]
    ]
    assert all(r.status_code == 401 for r in wrong)
    assert wrong[0].json() == wrong[1].json()
    assert wrong[0].json()["code"] == "INVALID_CREDENTIALS"


def test_old_tab_cannot_read_or_end_the_new_session(client):
    signed = client.post(AUTH + "/register", json=DATA, headers=CSRF)
    wrong = {**CSRF, "X-Neuro-Account": "another-account"}
    for response in (client.get(AUTH + "/me", headers=wrong), client.post(AUTH + "/logout", headers=wrong)):
        assert response.status_code == 401
        assert response.json()["code"] == "ACCOUNT_CHANGED"
        assert set(response.json()) == {"code", "detail"}
        assert response.headers["cache-control"] == "no-store"
    assert client.get(AUTH + "/me").json()["user"] == signed.json()["user"]


def test_factory_import_is_independent_of_sqlite_and_service():
    """Exercise the factory before pytest collection imports the real app."""
    from pathlib import Path
    import subprocess
    import sys

    source = Path(__file__).resolve().parents[1] / "src"
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            """
import sys
sys.path.insert(0, sys.argv[1])
sys.modules["neurostudio.auth.repository"] = None
sys.modules["neurostudio.auth.service"] = None
from neurostudio.auth.routes import create_auth_router
assert callable(create_auth_router)
""",
            str(source),
        ],
        check=True,
    )
