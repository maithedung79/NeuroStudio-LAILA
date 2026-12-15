"""Offline checks for the service contract. No external mail or Docker required."""

from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from neurostudio import broker, broker_client, operations, worker_limits
from neurostudio.api import create_app
from neurostudio.auth.mailer import Mailer
from neurostudio.storage import Store
from neurostudio.supervisor import Supervisor


ORIGIN = "https://studio.example.org"


@pytest.fixture
def deployment(tmp_path, monkeypatch):
    monkeypatch.setattr(operations, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(operations.os, "geteuid", lambda: 1000, raising=False)
    monkeypatch.setattr(operations, "docker_access", lambda: False)
    monkeypatch.setattr(Mailer, "configured", lambda: object())
    return dict(
        root=tmp_path / "data",
        production=True,
        accounts=True,
        worker_socket=tmp_path / "broker.sock",
        trusted_origin=ORIGIN,
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"accounts": False},
        {"start_worker": False},
        {"worker_socket": None},
        {"worker_socket": "worker.sock"},
        {"worker_image": "cpu"},
        {"trusted_origin": None},
        {"trusted_origin": "http://studio.example.org"},
    ],
)
def test_invalid_configuration_stops_before_migration(deployment, changes):
    with pytest.raises(ValueError):
        create_app(**(deployment | changes))
    assert not deployment["root"].exists()


def test_no_web_privileges_or_implicit_mail(deployment, monkeypatch):
    with pytest.raises(ValueError, match="outside"):
        create_app(**(deployment | {"worker_socket": deployment["root"] / "cpu.sock"}))
    with monkeypatch.context() as changes:
        changes.setattr(operations, "docker_access", lambda: True)
        with pytest.raises(ValueError, match="Docker"):
            create_app(**deployment)
    with monkeypatch.context() as changes:
        changes.setattr(operations.os, "geteuid", lambda: 0)
        with pytest.raises(ValueError, match="non-root"):
            create_app(**deployment)
    monkeypatch.setattr(Mailer, "configured", lambda: None)
    with pytest.raises(ValueError, match="SMTP"):
        create_app(**deployment)
    assert not deployment["root"].exists()


def test_private_launcher_requires_loopback(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "neurostudio.launcher",
            "--production",
            "--no-browser",
            "--host",
            "0.0.0.0",
            "--trusted-origin",
            ORIGIN,
            "--worker-socket",
            str(tmp_path / "worker.sock"),
            "--data-dir",
            str(tmp_path / "data"),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 2
    assert not (tmp_path / "data").exists()


def test_minimal_health_and_recovery(deployment, monkeypatch):
    healthy = [True]
    monkeypatch.setattr(broker_client, "available", lambda p: healthy[0])
    app = create_app(**deployment)
    with TestClient(app, base_url=ORIGIN) as client:
        for path in ("/health/ready", "/health/live"):
            r = client.get(path)
            assert r.status_code == 200 and r.json() == {"status": "ok"}
            assert r.headers["cache-control"] == "no-store"
            assert not r.cookies
        assert (
            client.get(
                "/health/ready", headers={"Host": "wrong.example.org"}
            ).status_code
            == 403
        )
        assert app.openapi_url is None
        with monkeypatch.context() as changes:
            changes.setattr(
                operations.shutil, "disk_usage", lambda root: SimpleNamespace(free=0)
            )
            assert client.get("/health/ready").status_code == 503
            assert client.get("/health/live").status_code == 200
        healthy[0] = False
        r = client.get("/health/ready")
        assert r.status_code == 503 and r.json() == {"status": "unavailable"}
        healthy[0] = True
        assert client.get("/health/ready").status_code == 200
        with app.state.store.connect(write=True) as db:
            db.execute("UPDATE meta SET value='unknown' WHERE key='schema'")
        assert client.get("/health/ready").status_code == 503
    assert not operations.ready(app.state)


def test_no_new_jobs_during_outage(deployment, monkeypatch):
    from urllib.parse import urlsplit

    secrets = []

    class Inbox:
        def send(self, email, purpose, link, minutes):
            secrets.append(urlsplit(link).fragment.split("=")[1])

    monkeypatch.setattr(Mailer, "configured", lambda: Inbox())
    monkeypatch.setattr(broker_client, "available", lambda p: False)
    app = create_app(**deployment)
    api = "/api/v1"
    with TestClient(app, base_url=ORIGIN) as client:
        client.headers["X-NeuroStudio"] = client.get(api + "/session").json()["token"]
        person = {
            "username": "learner",
            "email": "learner@example.org",
            "password": "workspace-test",
        }
        assert client.post(api + "/auth/register", json=person).status_code == 201
        assert client.post(
            api + "/auth/verify-email",
            json={"token": secrets.pop(), "password": person["password"]},
        ).is_success
        assert client.post(
            api + "/auth/login",
            json={"identifier": person["email"], "password": person["password"]},
        ).is_success
        status = client.get(api + "/system/status").json()
        assert status["worker_service"] and not status["engine_ready"]
        assert status["data_directory"] is status["engine_python"] is None
        assert client.get(api + "/system/hardware").json()["gpus"] == []
        assert client.get(api + "/system/resources").json()["gpus"] == []
        result = client.post(api + "/datasets/iris/profile", json={})
        assert result.status_code == 503
        assert result.json()["code"] == "WORKER_UNAVAILABLE"
        assert result.headers["retry-after"] == "10"
        result = client.post(
            api + "/datasets/import", files={"file": ("test.csv", b"x,y\n1,2")}
        )
        assert result.status_code == 503
        assert not list((deployment["root"] / "datasets").iterdir())
        assert client.get(api + "/runs").json() == []


def test_pending_job_waits_for_recovery(tmp_path, monkeypatch):
    from neurostudio.auth.repository import SQLiteUserRepository

    store = Store(tmp_path)
    user = SQLiteUserRepository(tmp_path / "studio.db").create_user(
        username="learner",
        display_name="Learner",
        password_hash="test",
        email="learner@example.org",
    )
    space = store.for_owner(user.id)
    supervisor = Supervisor(
        store, worker_socket=tmp_path / "cpu.sock", require_service=True
    )
    healthy = [True]
    monkeypatch.setattr(supervisor, "worker_available", lambda: healthy[0])
    job = supervisor.submit(space, "profile", {"dataset": space.dataset("iris")})
    supervisor.ready(job["id"])
    healthy[0] = False
    assert supervisor.claim_next() is None
    assert space.job(job["id"])["state"] == "QUEUED"
    healthy[0] = True
    assert supervisor.claim_next()["id"] == job["id"]


def test_broker_probes_only_the_expected_image(monkeypatch):
    calls = []
    now = [10.0]

    def docker(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired("docker", 0.7)
        return "pinned"

    monkeypatch.setattr(broker, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(broker, "docker", docker)
    health = broker.ImageHealth("pinned")
    assert not health.available() and not health.available() and len(calls) == 1
    now[0] += 6
    assert health.available() and len(calls) == 2
    assert calls[-1][-1] == "pinned"
    with pytest.raises(ValueError, match="limits"):
        broker.verify_limits("pinned")
    assert set(broker.container_options()) <= set(calls[-1])
    assert "--env=NEUROSTUDIO_REQUIRE_LIMITS=1" in broker.create_args(
        "pinned", "managed", "train", "b" * 32, require_limits=True
    )


@pytest.mark.parametrize(
    "key,bad",
    [
        ("cpu.max", "400000 100000"),
        ("cpu.max", "max 100000"),
        ("memory.max", "17179869184"),
        ("memory.swap.max", "max"),
        ("pids.max", "129"),
    ],
)
def test_check_real_cgroup_values(tmp_path: Path, key, bad):
    assert not worker_limits.enforced(tmp_path)
    for name, value in {
        "cpu.max": "200000 100000",
        "memory.max": "2147483648",
        "memory.swap.max": "0",
        "pids.max": "128",
    }.items():
        (tmp_path / name).write_text(value)
    assert worker_limits.enforced(tmp_path)
    (tmp_path / key).write_text(bad)
    assert not worker_limits.enforced(tmp_path)
