from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
import pytest

from neurostudio.api import create_app
from neurostudio.auth.throttle import AuthThrottle


def test_window_release_and_bounded_memory():
    now = [0.0]
    throttle = AuthThrottle(clock=lambda: now[0])
    for i in range(throttle.GLOBAL_LIMIT):
        assert throttle.retry_after("login", str(i)) == 0
    now[0] = 59.1
    assert throttle.retry_after("register", "another") == 1
    now[0] = 60
    assert throttle.retry_after("register", "another") == 0
    assert len(throttle.counts) == len(throttle.events) == 1


def test_simultaneous_reservations_are_atomic():
    throttle = AuthThrottle(clock=lambda: 0)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(lambda _: throttle.retry_after("login", "client"), range(30))
        )
    assert results.count(0) == 10
    assert results.count(60) == 20
    assert throttle.retry_after("register", "client") == 0
    assert throttle.retry_after("login", "another") == 0


@pytest.mark.parametrize("action", ["register", "login", "password"])
def test_http_throttle_and_recovery(tmp_path, action):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    now = [1.0]
    limiter = app.state.auth_throttle = AuthThrottle(clock=lambda: now[0])
    with TestClient(app, base_url="http://localhost") as client:
        token = client.get("/api/v1/session").json()["token"]
        client.headers["X-NeuroStudio"] = token
        url = "/api/v1/auth/" + action
        for _ in range(limiter.LIMITS[action]):
            assert client.post(url, json={}).status_code in (401, 422)
        response = client.post(url, json={})
        assert response.status_code == 429
        assert response.headers["Retry-After"] == "60"
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json()["code"] == "AUTH_RATE_LIMITED"
        assert client.get("/api/v1/session").status_code == 200
        now[0] += 60
        assert client.post(url, json={}).status_code in (401, 422)
