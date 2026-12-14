"""Quotas, concurrent writers and cleanup on throw-away account databases."""

from concurrent.futures import ThreadPoolExecutor
import io
import json
from uuid import uuid4

import pytest

from neurostudio import quota, transport
from neurostudio.api import create_app
from neurostudio.core.templates import template
from neurostudio.personal_data import drain_removals
from neurostudio.project_routes import InputProject
from neurostudio.storage import Store
from neurostudio.util import canonical
from test_account_workspace import API, account


@pytest.fixture
def clients(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "alice") as a, account(app, "bob") as b:
        yield a, b


def workspace(client):
    return client.app.state.store.for_owner(client.headers["X-Neuro-Account"])


def status(client):
    reply = client.get(API + "/account/storage")
    assert reply.status_code == 200, reply.text
    return reply.json()


def cleanup(client, target, snapshot=None):
    previous = snapshot if snapshot is not None else status(client)
    revision = previous["actions"][target]["confirmation"]
    return client.post(
        API + "/account/cleanup", json={"target": target, "confirmation": revision}
    )


def dataset(ws, name="Input", **extra):
    key = uuid4().hex
    folder = ws.root / "datasets" / key
    folder.mkdir(parents=True)
    source = folder / "source.csv"
    source.write_bytes(b"x,y\n1,2\n")
    ws.save_dataset(key, dict(id=key, kind="csv", path=str(source), name=name, **extra))
    return key, source


def test_exact_bytes_shared_between_writers_and_versions(clients, monkeypatch):
    a, b = clients
    ws = workspace(a)
    body = InputProject.model_validate(template("iris").model_dump()).model_dump()
    limit = 2 * len(canonical(body).encode())
    monkeypatch.setenv("NEUROSTUDIO_STORAGE_BYTES", str(limit))

    def attempt(_):
        try:
            return ws.create(body)
        except quota.StorageFull:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        created = [item for item in pool.map(attempt, range(4)) if item]
    assert len(created) == 1
    assert status(a)["bytes"] == status(a)["categories"]["config"] == limit
    assert status(b)["bytes"] == 0
    entry = created[0]
    path = API + "/projects/" + entry["id"]
    for response in (
        a.post(path + "/clone", json={}),
        a.put(path, json={"revision": 1, "project": dict(body, name="new")}),
        a.post(
            API + "/account/import",
            files={"file": ("archive.zip", a.get(API + "/account/export").content)},
        ),
    ):
        assert response.status_code == 413, response.text
        assert response.json()["code"] == "STORAGE_LIMIT"
    assert a.get(path).json() == entry
    assert len(a.get(path + "/versions").json()) == 1
    assert b.post(API + "/projects", json=body).status_code == 200
    monkeypatch.setenv("NEUROSTUDIO_STORAGE_BYTES", "1")
    assert a.get(API + "/account/export").status_code == 200
    assert a.request("DELETE", path, json={"revision": 1}).status_code == 200
    assert cleanup(a, "trash").json()["bytes"] == 0
    assert status(b)["bytes"] == limit
    assert a.app.state.store.create(body)["revision"] == 1


def test_upload_rollback_reservations_and_idempotence(clients, monkeypatch, tmp_path):
    a, _ = clients
    ws = workspace(a)
    monkeypatch.setenv("NEUROSTUDIO_STORAGE_FILES", "6")
    reply = a.post(API + "/datasets/import", files={"file": ("data.csv", b"a,b\n1,2")})
    assert reply.status_code == 413 and reply.json()["reason"] == "files"
    assert not list((tmp_path / "datasets").iterdir())
    assert ws.jobs() == []
    job = ws.enqueue("profile", {}, key="same")
    assert ws.enqueue("profile", {}, key="same") == job
    assert status(a)["reserved_files"] == 6
    assert cleanup(a, "runs").status_code == 409
    with pytest.raises(quota.StorageFull):
        ws.enqueue("profile", {})
    ws.cancel_queued(job["id"])
    assert status(a)["reserved_files"] == 0
    assert cleanup(a, "runs").status_code == 200
    monkeypatch.setenv("NEUROSTUDIO_STORAGE_BYTES", "2")
    reply = a.post(API + "/datasets/import", files={"file": ("data.csv", b"a,b\n1,2")})
    assert reply.status_code == 413 and reply.json()["reason"] == "bytes"
    assert not list((tmp_path / "datasets").iterdir())


def test_trash_keeps_cloned_and_historical_dependencies(clients):
    a, b = clients
    ws = workspace(a)
    key, source = dataset(ws)
    other_id, other_source = dataset(workspace(b))
    body = template("iris").model_dump()
    body["data"]["dataset_id"] = key
    live = ws.create(body)
    copied = ws.clone(live["id"])
    ws.update(copied["id"], 1, template("iris").model_dump())
    job = ws.enqueue("train", {}, live["id"])
    ws.state(job["id"], "COMPLETED")
    folder = ws.root / "runs" / job["id"]
    folder.mkdir(parents=True)
    (folder / "history.json").write_bytes(b"[]")
    ws.archive_project(live["id"], 1)
    assert status(a)["actions"]["unused"]["count"] == 0
    assert cleanup(a, "trash").status_code == 200
    assert not folder.exists() and source.is_file()
    assert ws.version(copied["id"], 1)["project"]["data"]["dataset_id"] == key
    assert cleanup(a, "unused").json()["actions"]["unused"]["count"] == 0
    assert source.is_file()
    ws.archive_project(copied["id"], 2)
    assert status(a)["actions"]["unused"]["count"] == 0
    assert cleanup(a, "trash").status_code == 200
    assert status(a)["actions"]["unused"]["count"] == 1
    assert cleanup(a, "unused").json()["bytes"] == 0
    assert not source.exists()
    assert other_source.exists() and workspace(b).dataset(other_id)


def test_clear_runs_includes_exports_and_retains_registered_uploads(clients):
    a, b = clients
    ws = workspace(a)
    key, source = dataset(ws)
    job = ws.enqueue("import", {"dataset": ws.dataset(key)})
    ws.state(job["id"], "COMPLETED")
    path = ws.root / "exports" / (job["id"] + ".zip")
    path.parent.mkdir()
    path.write_bytes(b"archive")
    assert status(a)["categories"]["exports"] == 7
    assert status(a)["files"] == 2
    assert status(a)["actions"]["unused"]["count"] == 0
    previous = status(a)
    another = ws.enqueue("profile", {"dataset": ws.dataset(key)})
    ws.state(another["id"], "CANCELLED")
    for stale in (previous, status(b)):
        assert cleanup(a, "runs", stale).status_code == 409
    assert path.exists()
    assert cleanup(a, "runs").json()["files"] == 1
    assert not path.exists() and source.is_file() and ws.dataset(key)
    derived, second = dataset(ws, parent_id=key)
    assert status(a)["actions"]["unused"]["count"] == 1
    assert cleanup(a, "unused").status_code == 200
    assert source.is_file() and not second.exists()


def test_pending_deletions_survive_restart_without_following_links(
    clients, tmp_path, monkeypatch
):
    a, b = clients
    ws = workspace(a)
    _, source = dataset(ws)
    _, other = dataset(workspace(b))
    try:
        (source.parent / "linked").symlink_to(other)
    except OSError:
        pass  # Windows may not grant the symlink privilege.
    assert status(a)["files"] == 1
    with monkeypatch.context() as patch:

        def deny(path):
            raise PermissionError

        patch.setattr("neurostudio.personal_data.shutil.rmtree", deny)
        assert cleanup(a, "unused").json()["pending"] == 1
        assert source.is_file()
    Store(tmp_path)
    assert not source.exists() and other.exists()
    assert drain_removals(ws) == 0
    with pytest.raises(ValueError):
        quota.managed_path(tmp_path, "datasets/../studio.db")


def test_output_stream_never_copies_over_limit(tmp_path):
    payload = io.BytesIO()
    transport.send(payload, {"type": "file", "name": "result.json", "size": 1000})
    for limits, reason in [((999, 4), "bytes"), ((2000, 0), "files")]:
        payload.seek(0)
        with pytest.raises(quota.StorageFull, match=reason):
            transport.receive_files(
                payload, tmp_path, {"result.json"}, allowance=limits
            )
        assert not (tmp_path / "result.json").exists()


def test_quota_failure_drops_only_the_unpublished_result(clients):
    a, _ = clients
    ws = workspace(a)
    key, source = dataset(ws)
    job = ws.enqueue("profile", {"dataset": ws.dataset(key)})
    folder = ws.root / "runs" / job["id"]
    folder.mkdir(parents=True)
    (folder / "result.json").write_text(json.dumps({"profile": 1}))
    quota.discard_unpublished(ws, job, quota.StorageFull("files"))
    assert ws.job(job["id"])["state"] == "FAILED"
    assert ws.job(job["id"])["error"].startswith("STORAGE_LIMIT")
    assert not folder.exists() and source.is_file()
