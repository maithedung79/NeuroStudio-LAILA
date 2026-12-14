"""Account routes installed in the real app with SQLite and signed cookies."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from neurostudio.api import create_app

HOST = "http://127.0.0.1"
API = "/api/v1"
PASSWORD = "test-only-Đăng-nhập"


def bootstrap(client):
    response = client.get(API + "/session")
    assert response.status_code == 200
    assert response.json()["accounts"] is True
    assert response.json()["has_account_cookie"] == ("neuro_auth" in client.cookies)
    client.headers["X-NeuroStudio"] = response.json()["token"]


def register(client, username):
    bootstrap(client)
    data = {
        "username": username,
        "password": PASSWORD,
        "email": f"{username}@example.org",
    }
    response = client.post(API + "/auth/register", json=data)
    assert response.status_code == 201
    assert "password" not in response.text
    assert client.cookies["neuro_auth"] != client.cookies["neuro_session"]
    return response.json()["user"]


def test_two_sessions_csrf_and_revocation_across_restart(tmp_path: Path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with TestClient(app, base_url=HOST) as a, TestClient(app, base_url=HOST) as b:
        bootstrap(a)
        assert a.get(API + "/projects").json()["code"] == "AUTH_REQUIRED"
        alice = register(a, "alice")
        bob = register(b, "bob")
        assert a.get(API + "/auth/me").json()["user"] == alice
        assert b.get(API + "/auth/me").json()["user"] == bob
        denied = a.post(API + "/auth/logout", headers={"X-NeuroStudio": ""})
        assert denied.status_code == 403 and denied.json()["code"] == "CSRF_REJECTED"
        assert a.get(API + "/auth/me").status_code == 200
        assert a.post(API + "/auth/logout").json() == {"logged_out": True}
        assert "neuro_session" in a.cookies and "neuro_auth" not in a.cookies
        assert a.get(API + "/auth/me").status_code == 401
        assert b.get(API + "/auth/me").status_code == 200
        credentials = {"identifier": "ALICE@example.org", "password": PASSWORD}
        signed = a.post(API + "/auth/login", json=credentials)
        assert signed.status_code == 200 and signed.json()["user"] == alice
        assert (
            a.get(API + "/projects", headers={"X-Neuro-Account": bob["id"]}).status_code
            == 401
        )
        assert a.post(API + "/auth/logout").status_code == 200
        reopened = create_app(tmp_path, accounts=True, start_worker=False)
        with TestClient(reopened, base_url=HOST, cookies=b.cookies) as restored:
            bootstrap(restored)
            assert restored.get(API + "/auth/me").json()["user"] == bob
        with TestClient(reopened, base_url=HOST) as revoked:
            bearer = {"Authorization": "Bearer " + signed.json()["access_token"]}
            assert (
                revoked.get(API + "/auth/me", headers=bearer).json()["code"]
                == "TOKEN_EXPIRED"
            )


def test_update_profile_and_invalidate_all_old_password_sessions(tmp_path: Path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with TestClient(app, base_url=HOST) as a, TestClient(app, base_url=HOST) as other:
        register(a, "learner")
        duplicate = a.post(
            API + "/auth/register",
            json={
                "username": "LEARNER",
                "password": PASSWORD,
                "email": "another@example.org",
            },
        )
        assert duplicate.status_code == 409 and duplicate.json()["field"] == "username"
        bootstrap(other)
        credentials = {"identifier": "learner", "password": PASSWORD}
        assert other.post(API + "/auth/login", json=credentials).status_code == 200
        profile = a.patch(API + "/auth/me", json={"display_name": "  Mai Anh  "})
        assert profile.json()["user"]["display_name"] == "Mai Anh"
        assert other.get(API + "/auth/me").json()["user"]["display_name"] == "Mai Anh"
        assert a.patch(API + "/auth/me", json={"display_name": " "}).status_code == 422
        for current, new in [
            ("incorrect", "test-only-pass2"),
            (PASSWORD, "small"),
            (PASSWORD, PASSWORD),
        ]:
            invalid = a.post(
                API + "/auth/password",
                json={"current_password": current, "new_password": new},
            )
            assert invalid.status_code == 422 and PASSWORD not in invalid.text
        password = {"current_password": PASSWORD, "new_password": "test-only-pass2"}
        assert a.post(API + "/auth/password", json=password).json() == {
            "logged_out": True
        }
        assert a.get(API + "/auth/me").status_code == 401
        assert other.get(API + "/projects").status_code == 401
        assert a.post(API + "/auth/login", json=credentials).status_code == 401
        credentials["password"] = password["new_password"]
        assert a.post(API + "/auth/login", json=credentials).status_code == 200
        assert a.get(API + "/auth/me").json()["user"]["display_name"] == "Mai Anh"


def test_trusted_origin_is_exact_and_uses_secure_cookies(tmp_path: Path):
    origin = "https://studio.example.org"
    app = create_app(
        tmp_path, accounts=True, trusted_origin=origin + "/", start_worker=False
    )
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        register(client, "learner")
        assert all(cookie.secure for cookie in client.cookies.jar)
        assert client.get(API + "/projects").headers["Cache-Control"] == "no-store"
        assert (
            client.get(
                API + "/session", headers={"Origin": origin + ":9000"}
            ).status_code
            == 403
        )
        assert (
            client.get(
                API + "/session", headers={"Host": "other.example.org"}
            ).status_code
            == 403
        )
    with pytest.raises(ValueError):
        create_app(tmp_path, trusted_origin=origin)
    for invalid in (
        "*",
        "https://*.example.org",
        "http://studio.example.org",
        origin + "/app",
    ):
        with pytest.raises(ValueError):
            create_app(tmp_path, accounts=True, trusted_origin=invalid)


def test_two_fresh_logins_keep_independent_cookies_and_csrf(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with TestClient(app, base_url=HOST) as a, TestClient(app, base_url=HOST) as b:
        users = [register(a, "alice"), register(b, "bob")]
        for client, user in zip((a, b), users, strict=True):
            local_cookie = client.cookies["neuro_session"]
            assert client.post(API + "/auth/logout").status_code == 200
            data = {"identifier": user["username"], "password": PASSWORD}
            refused = client.post(
                API + "/auth/login", json=data, headers={"X-NeuroStudio": "bad"}
            )
            assert refused.status_code == 403
            assert refused.json()["code"] == "CSRF_REJECTED"
            assert "neuro_auth" not in client.cookies
            signed = client.post(API + "/auth/login", json=data)
            assert signed.status_code == 200
            assert set(signed.json()) == {
                "user",
                "access_token",
                "expires_at",
                "token_type",
            }
            assert signed.json()["user"] == user
            assert "password_hash" not in signed.text
            assert client.cookies["neuro_session"] == local_cookie
            assert client.cookies["neuro_auth"] == signed.json()["access_token"]
            assert client.get(API + "/auth/me").json() == {
                "user": user,
                "expires_at": signed.json()["expires_at"],
            }
        assert a.cookies["neuro_auth"] != b.cookies["neuro_auth"]
        stale = a.get(API + "/auth/me", headers={"X-Neuro-Account": users[1]["id"]})
        assert stale.status_code == 401 and stale.json()["code"] == "ACCOUNT_CHANGED"
        assert a.post(API + "/auth/logout").json() == {"logged_out": True}
        assert a.get(API + "/auth/me").status_code == 401
        assert b.get(API + "/auth/me").json()["user"] == users[1]
        assert b.post(API + "/auth/logout").status_code == 200
        assert b.get(API + "/auth/me").status_code == 401
