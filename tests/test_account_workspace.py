"""End-to-end account isolation. Only synthetic accounts and temporary workspaces."""

from contextlib import contextmanager
import io
import json
import os
import sys
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from neurostudio.api import create_app
from neurostudio.core.templates import template
from neurostudio.storage import Store

API = "/api/v1"


@contextmanager
def account(app, name):
    with TestClient(app, base_url="http://localhost") as client:
        token = client.get(API + "/session").json()["token"]
        client.headers["X-NeuroStudio"] = token
        response = client.post(
            API + "/auth/register",
            json={
                "username": name,
                "email": name + "@example.org",
                "password": "workspace-test",
            },
        )
        assert response.status_code == 201
        client.headers["X-Neuro-Account"] = response.json()["user"]["id"]
        yield client


@pytest.fixture
def accounts(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "alice") as a, account(app, "bob") as b:
        yield a, b


def create(client, name="First", **fields):
    response = client.post(
        API + "/projects", json=dict(template("iris").model_dump(), name=name, **fields)
    )
    assert response.status_code == 200, response.text
    return response.json()


def assert_denied(response):
    assert response.status_code == 403, response.text[:250]
    assert response.json()["code"] == "FORBIDDEN_RESOURCE"


def test_projects_history_trash_and_concurrent_edits(accounts):
    a, b = accounts
    initial = create(a, owner_id=b.headers["X-Neuro-Account"])
    assert "owner_id" not in initial["project"]
    path = API + "/projects/" + initial["id"]
    edit = {"project": dict(initial["project"], name="New title"), "revision": 1}
    assert a.put(path, json=edit).json()["revision"] == 2
    for suffix in ("", "/backup", "/versions", "/versions/1"):
        assert_denied(b.get(path + suffix))
    assert_denied(b.put(path, json=edit))
    assert_denied(b.post(path + "/clone", json={}))
    assert_denied(b.request("DELETE", path, json={"revision": 2}))
    assert_denied(b.post(path + "/versions/1/restore", json={"revision": 2}))
    assert b.get(API + "/projects").json() == []
    assert b.get(API + "/projects/absent").status_code == 404
    assert a.get(path + "/versions/24").status_code == 404
    clone = a.post(
        path + "/clone", json={"name": "Independent", "owner_id": "other"}
    ).json()
    assert clone["id"] != initial["id"] and clone["revision"] == 1
    assert clone["project"]["name"] == "Independent"
    assert a.get(path).json()["project"]["name"] == "New title"
    assert [v["revision"] for v in a.get(path + "/versions").json()] == [2, 1]
    restored = a.post(path + "/versions/1/restore", json={"revision": 2}).json()
    assert restored["revision"] == 3 and restored["project"] == initial["project"]
    assert a.get(path + "/versions/2").json()["project"]["name"] == "New title"
    stale = a.post(path + "/versions/2/restore", json={"revision": 2})
    assert stale.status_code == 409 and stale.json()["code"] == "REVISION_CONFLICT"
    assert a.get(path).json() == restored
    assert a.request("DELETE", path, json={"revision": 3}).status_code == 200
    trash = API + "/project-trash"
    assert b.get(trash).json() == []
    assert a.get(trash).json()[0]["id"] == initial["id"]
    assert_denied(b.post(trash + "/" + initial["id"] + "/restore"))
    assert a.post(trash + "/" + initial["id"] + "/restore").json()["revision"] == 3
    assert len(a.get(path + "/versions").json()) == 3


def test_worker_routes_and_datasets_are_owned(accounts):
    a, b = accounts
    store = a.app.state.store
    owner = a.headers["X-Neuro-Account"]
    alice = store.for_owner(owner)
    alice.save_dataset("private", {"id": "private", "kind": "csv", "name": "Private"})
    alice.save_dataset("images", {"id": "images", "kind": "images"})
    alice.save_dataset(
        "bundle", {"id": "bundle", "kind": "task_bundle", "task": "text_classification"}
    )
    assert len(a.get(API + "/datasets").json()) == 5
    assert len(b.get(API + "/datasets").json()) == 2
    assert b.get(API + "/tasks/catalog").json()["datasets"] == []
    assert b.get(API + "/tasks/catalog").json()["images"] == []
    assert_denied(b.post(API + "/datasets/private/profile", json={}))
    assert_denied(b.post(API + "/datasets/private/deduplicate"))
    assert_denied(b.get(API + "/datasets/images/image?name=sample.png"))
    assert_denied(b.post(API + "/tasks/datasets/from-images/images"))
    assert_denied(
        b.post(API + "/tasks/datasets/adapt/bundle", json={"task": "text_generation"})
    )
    body = template("iris").model_dump()
    body["data"]["dataset_id"] = "private"
    assert_denied(b.post(API + "/projects", json=body))
    assert_denied(b.post(API + "/preview", json=body))
    project = create(a)
    run = {"project_id": project["id"], "revision": 1, "idempotency_key": "key"}
    assert_denied(b.post(API + "/runs", json=run))
    queued = a.post(API + "/runs", json=run).json()
    run_id = queued["id"]
    assert a.post(API + "/runs", json=run).json()["id"] == run_id
    assert b.get(API + "/runs").json() == []
    assert b.get(API + "/runs/absent").status_code == 404
    job = API + "/runs/" + run_id
    for suffix in ("", "/events", "/events?stream=true", "/download", "/metrics.csv"):
        assert_denied(b.get(job + suffix))
    for suffix in (
        "cancel",
        "stop",
        "evaluate-test",
        "study",
        "export",
        "inference",
        "feature-maps",
    ):
        assert_denied(b.post(job + "/" + suffix, json={}))
    for suffix in ("evaluate", "export", "predict"):
        assert_denied(b.post(API + "/tasks/" + run_id + "/" + suffix, json={}))
    assert_denied(b.post(API + "/exploration/" + run_id + "/export"))
    b_run = dict(run, project_id=create(b)["id"])
    assert_denied(b.post(API + "/runs", json=dict(b_run, resume_from=run_id)))
    assert b.post(API + "/runs", json=b_run).json()["id"] != run_id
    assert a.get(job).json()["state"] == "QUEUED"
    a.app.state.supervisor.active = run_id
    assert b.get(API + "/system/status").json()["active_job"] is None
    assert a.get(API + "/system/status").json()["active_job"] == run_id
    assert a.post(job + "/cancel").json()["state"] == "CANCELLED"


def test_maintenance_is_separate_and_no_legacy_claim(tmp_path):
    local = Store(tmp_path)
    project = local.create(template("iris").model_dump())
    job = local.enqueue("profile", {"dataset": {"id": "iris"}})
    local.save_dataset("local", {"kind": "csv"})
    local.save_progress("intro", {"completed": True})
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "first") as client:
        assert client.get(API + "/projects").json() == []
        assert client.get(API + "/learning").json() == {}
        assert client.get(API + "/runs").json() == []
        assert_denied(client.get(API + "/projects/" + project["id"]))
        assert_denied(client.get(API + "/runs/" + job["id"]))
        assert_denied(client.post(API + "/datasets/local/profile", json={}))
        for method, path in (
            ("POST", "setup"),
            ("POST", "backup"),
            ("GET", "backups/x/download"),
            ("POST", "backups/x/restore"),
            ("GET", "diagnostics"),
            ("POST", "offline-bundle"),
            ("GET", "environments"),
            ("POST", "environments/activate"),
            ("POST", "doctor"),
        ):
            r = client.request(method, API + "/system/" + path, json={})
            assert r.status_code == 403 and r.json()["code"] == "LOCAL_ONLY"
        data = template("iris").model_dump()
        data["training"]["metric_code"] = "local only"
        assert client.post(API + "/projects", json=data).json()["code"] == "LOCAL_ONLY"
        create(client)
    assert local.projects() == [project]
    assert local.job(job["id"])["owner_id"] is None


def test_account_export_and_portable_import(accounts):
    a, b = accounts
    active = create(a)
    other = create(b, "Other user")
    deleted = create(a, "Deleted")
    a.request("DELETE", API + "/projects/" + deleted["id"], json={"revision": 1})
    lesson = a.get(API + "/curriculum").json()["lessons"][0]
    path = API + "/learning/" + lesson["id"]
    completed = {"completed": True, "quiz_answer": lesson["correct"]}
    assert a.put(path, json=completed).status_code == 200
    assert b.put(path, json={"completed": False}).status_code == 200
    assert a.get(API + "/learning").json()[lesson["id"]] == completed
    exported = a.get(API + "/account/export")
    assert (
        exported.status_code == 200
        and exported.headers["content-type"] == "application/zip"
    )
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        filename = "projects/" + active["id"] + ".json"
        assert set(archive.namelist()) == {
            "README.txt",
            "manifest.json",
            "progress.json",
            filename,
        }
        assert json.loads(archive.read(filename)) == active["project"]
        assert json.loads(archive.read("progress.json")) == {lesson["id"]: completed}
    with zipfile.ZipFile(io.BytesIO(b.get(API + "/account/export").content)) as archive:
        assert "projects/" + other["id"] + ".json" in archive.namelist()
        assert filename not in archive.namelist()
        assert not json.loads(archive.read("progress.json"))[lesson["id"]]["completed"]
    upload = {"file": ("my-projects.zip", exported.content, "application/zip")}
    assert a.post(API + "/account/import", files=upload).json() == {
        "created": 1,
        "reconnect": 0,
    }
    projects = a.get(API + "/projects").json()
    assert len(projects) == 2 and projects[0]["id"] != projects[1]["id"]
    assert projects[0]["project"] == projects[1]["project"]
    assert (
        a.post(
            API + "/account/import", files={"file": ("invalid.zip", b"")}
        ).status_code
        == 422
    )
    assert a.get(API + "/projects").json() == projects
    a.post(API + "/auth/logout")
    assert a.get(API + "/account/export").status_code == 401


def wait_for_job(client, submitted):
    assert submitted.status_code == 200, submitted.text[:200]
    job = submitted.json()
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        result = client.get(API + "/runs/" + job["id"]).json()
        if result["state"] == "COMPLETED":
            return result
        assert result["state"] not in {"FAILED", "INTERRUPTED", "CANCELLED"}, (
            result.get("error")
        )
        time.sleep(0.15)
    pytest.fail(f"Timed out running {job['kind']}")


def test_real_worker_import_train_evaluate_and_download(tmp_path):
    broker = os.environ.get("NEUROSTUDIO_TEST_BROKER")
    image = None if broker else os.environ.get("NEUROSTUDIO_TEST_WORKER_IMAGE")
    app = create_app(
        tmp_path, accounts=True, engine_python=sys.executable, worker_image=image, worker_socket=broker
    )
    # Only the outer client runs the lifespan and the worker thread.
    with account(app, "alice") as a:
        b = TestClient(app, base_url="http://localhost")
        b.headers["X-NeuroStudio"] = b.get(API + "/session").json()["token"]
        assert (
            b.post(
                API + "/auth/register",
                json={
                    "username": "bob",
                    "email": "bob@example.org",
                    "password": "worker-test",
                },
            ).status_code
            == 201
        )
        csv = b"feature,target\n" + b"".join(
            f"{i},{i % 2}\n".encode() for i in range(60)
        )
        imported = wait_for_job(
            a, a.post(API + "/datasets/import", files={"file": ("data.csv", csv)})
        )
        dataset = imported["result"]["dataset"]
        if image or broker:
            assert a.get(API + "/system/status").json()["worker_mode"] == "docker-cpu"
            assert a.get(API + "/system/status").json()["worker_service"] == bool(broker)
            assert a.post(API + "/explain").status_code == 422
            profiled = wait_for_job(
                a, a.post(API + "/datasets/" + dataset["id"] + "/profile", json={})
            )
            assert profiled["result"]
        assert dataset in a.get(API + "/datasets").json()
        assert dataset not in b.get(API + "/datasets").json()
        project = create(a)
        run = wait_for_job(
            a, a.post(API + "/runs", json={"project_id": project["id"], "revision": 1})
        )
        job = API + "/runs/" + run["id"]
        assert run["evaluation"] and run["manifest"]["completed"]
        tested = wait_for_job(a, a.post(job + "/evaluate-test"))
        assert tested["parent_id"] == run["id"]
        assert a.get(job).json()["test_evaluation"]
        if broker:
            assert wait_for_job(a, a.post(job + "/inference", json={}))["result"][0]["label"]
            assert wait_for_job(a, a.post(job + "/study", json={"folds": 2}))["result"]
        exported = wait_for_job(a, a.post(job + "/export"))
        path = exported["result"]["url"]
        assert_denied(b.get(path))
        with zipfile.ZipFile(io.BytesIO(a.get(path).content)) as archive:
            assert any(name.endswith("train.py") for name in archive.namelist())
        assert b.get(API + "/runs").json() == []
        b.close()


def test_account_queue_limit_replay_and_release(accounts):
    a, b = accounts
    run = {"project_id": create(a)["id"], "revision": 1, "idempotency_key": "first"}
    first = a.post(API + "/runs", json=run).json()
    for _ in range(2):
        assert a.post(API + "/explain").status_code == 200
    assert a.get(API + "/system/status").json()["queue"] == {"active": 3, "limit": 3}
    assert b.get(API + "/system/status").json()["queue"]["active"] == 0
    assert b.post(API + "/explain").status_code == 200
    assert a.post(API + "/runs", json=run).json()["id"] == first["id"]
    denied = a.post(API + "/explain")
    assert denied.status_code == 429
    assert denied.json()["code"] == "JOB_LIMIT_REACHED"
    assert len(a.get(API + "/runs").json()) == 3
    assert a.post(API + "/runs/" + first["id"] + "/cancel").status_code == 200
    assert a.post(API + "/explain").status_code == 200


def test_atomic_queue_limit(accounts, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from neurostudio.storage import QueueFull

    store = Store(tmp_path)
    workspace = store.for_owner(accounts[0].headers["X-Neuro-Account"])

    def submit(_):
        try:
            return workspace.enqueue("explain", {})["id"]
        except QueueFull:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        accepted = list(filter(None, pool.map(submit, range(16))))
    assert len(accepted) == 3
    workspace.state(accepted[0], "CANCEL_REQUESTED")
    assert submit(None) is None
    workspace.state(accepted[0], "INTERRUPTED")
    assert submit(None)
    for _ in range(5):
        store.enqueue("explain", {})
    assert store.queue_usage() is None


def test_round_robin_keeps_fifo_and_skips_unready(accounts, tmp_path):
    from neurostudio.supervisor import Supervisor

    store = Store(tmp_path)
    supervisor = Supervisor(store)
    a, b = [store.for_owner(c.headers["X-Neuro-Account"]) for c in accounts]

    def submit(owner):
        return supervisor.submit(owner, "explain", {})["id"]

    a1, a2, a3, b1, b2 = map(submit, [a, a, a, b, b])
    for job in (a1, a2, a3, b1, b2):
        if job != a1:
            supervisor.ready(job)
    assert supervisor.claim_next()["id"] == b1
    supervisor.ready(a1)
    assert [supervisor.claim_next()["id"] for _ in range(4)] == [a1, b2, a2, a3]
    assert supervisor.claim_next() is None


def test_docker_worker_cancel(tmp_path, monkeypatch):
    import subprocess
    from neurostudio import docker_worker

    image = os.environ.get("NEUROSTUDIO_TEST_WORKER_IMAGE")
    if not image:
        pytest.skip("Set NEUROSTUDIO_TEST_WORKER_IMAGE to run Docker cancellation")
    app = create_app(tmp_path, accounts=True, worker_image=image)
    original = docker_worker.command

    def sleeping_worker(image, workspace, job):
        args = original(image, workspace, job)
        return [*args[:-2], "--entrypoint", "sleep", image, "120"]

    monkeypatch.setattr(docker_worker, "command", sleeping_worker)
    with account(app, "alice") as client:
        project = create(client)
        job = client.post(
            API + "/runs", json={"project_id": project["id"], "revision": 1}
        ).json()
        path = API + "/runs/" + job["id"]
        name = docker_worker.container_name(job["id"])

        def running():
            return (
                name
                in subprocess.check_output(
                    ["docker", "ps", "--format", "{{.Names}}"], text=True, timeout=10
                ).splitlines()
            )

        deadline = time.monotonic() + 45
        while not running():
            assert time.monotonic() < deadline
            time.sleep(0.3)
        client.post(path + "/cancel").raise_for_status()
        deadline = time.monotonic() + 30
        while client.get(path).json()["state"] != "CANCELLED":
            assert time.monotonic() < deadline
            time.sleep(0.2)
        assert not running()
        assert client.get(API + "/system/status").json()["queue"]["active"] == 0


def test_four_accounts_submit_concurrently_and_rotate(tmp_path):
    from collections import Counter
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import ExitStack

    app = create_app(tmp_path, accounts=True, start_worker=False)
    with ExitStack() as stack:
        clients = [stack.enter_context(account(app, f"demo{i}")) for i in range(4)]

        def enqueue(client):
            return client.post(API + "/explain").status_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            assert Counter(pool.map(enqueue, clients * 6)) == {200: 12, 429: 12}

        supervisor = app.state.supervisor
        order = []
        for _ in range(12):
            job = supervisor.claim_next()
            order.append(job["owner_id"])
            app.state.store.for_owner(job["owner_id"]).state(job["id"], "COMPLETED")
        assert len(set(order[:4])) == 4
        assert order[:4] == order[4:8] == order[8:]
        assert supervisor.claim_next() is None
        for client in clients:
            assert client.get(API + "/system/status").json()["queue"]["active"] == 0
