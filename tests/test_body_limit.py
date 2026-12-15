import asyncio

from fastapi.testclient import TestClient
import pytest

from neurostudio import body_limit
from neurostudio.api import create_app


def test_limit_auth_requests_and_allow_normal_sessions(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        token = client.get("/api/v1/session").json()["token"]
        client.headers["X-NeuroStudio"] = token
        response = client.post("/api/v1/auth/login", json={"identifier": "a" * 16384})
        assert response.status_code == 413
        assert response.json()["code"] == "REQUEST_TOO_LARGE"
        assert response.headers["Cache-Control"] == "no-store"
        denied = client.post("/api/v1/datasets/import", files={"file": ("a.csv", b"a")})
        assert denied.status_code == 401
        assert client.get("/api/v1/session").status_code == 200


@pytest.mark.parametrize("size", [None, "1", "9", "9" * 5000])
@pytest.mark.parametrize("multipart", [True, False])
def test_streamed_size_is_enforced_before_submission(
    tmp_path, monkeypatch, size, multipart
):
    monkeypatch.setattr(body_limit, "API_LIMIT", 128)
    app = create_app(tmp_path, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        token = client.get("/api/v1/session").json()["token"].encode()

    headers = [
        (b"host", b"localhost"),
        (b"x-neurostudio", token),
        (b"cookie", b"neuro_session=" + token),
    ]
    if size is not None:
        headers.append((b"content-length", size.encode()))
    if multipart:
        headers.append((b"content-type", b"multipart/form-data; boundary=test"))
        first = b'--test\r\nContent-Disposition: form-data; name="file"; filename="x.csv"\r\n\r\na,b\n'
        path = "/api/v1/datasets/import"
    else:
        headers.append((b"content-type", b"application/json"))
        first = b'{"name":"'
        path = "/api/v1/projects"
    chunks = iter([first, b"x" * 128, b"end"])
    messages = []

    async def receive():
        body = next(chunks, None)
        if body is None:
            return {"type": "http.disconnect"}
        return {"type": "http.request", "body": body, "more_body": body != b"end"}

    async def send(message):
        messages.append(message)

    scope = dict(
        type="http",
        http_version="1.1",
        method="POST",
        path=path,
        headers=headers,
        scheme="http",
        query_string=b"",
        server=("localhost", 80),
    )
    asyncio.run(app(scope, receive, send))
    assert [m["status"] for m in messages if m["type"] == "http.response.start"] == [
        413
    ]
    assert not app.state.store.jobs()
    assert not app.state.store.projects()
