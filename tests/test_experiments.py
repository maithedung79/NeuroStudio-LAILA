from fastapi.testclient import TestClient
from neurostudio.api import create_app
from neurostudio.core.templates import template
from neurostudio.maintenance import snapshot
from neurostudio.backup import restore_workspace


def test_annotations_conflicts_ownership_and_restore(tmp_path):
    root = tmp_path / "original"
    app = create_app(root, start_worker=False)
    store = app.state.store
    project = template("iris").model_dump()
    a, b = [store.create(project)["id"] for _ in range(2)]
    spec = dict(project=project, dataset=store.dataset("iris"), project_revision=1)
    first, second, other = [
        store.enqueue("train", spec, pid)["id"] for pid in (a, a, b)
    ]
    store.state(first, "COMPLETED")
    store.state(other, "COMPLETED")
    before = store.job(first)
    path = "/api/v1/local/experiments/" + a
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers.update({"X-NeuroStudio": app.state.token})
        assert client.get(path).json().get("chosen", False) is None, client.get(
            path
        ).text
        body = dict(title="Đã chọn", note="Ghi chú riêng", revision=0)
        assert client.put(path + "/notes/" + first, json=body).status_code == 200
        assert client.put(path + "/notes/" + first, json=body).status_code == 409
        assert client.put(path + "/notes/" + other, json=body).status_code == 404
        for choice in (other, second):
            assert (
                client.put(
                    path + "/selection", json=dict(chosen=choice, previous=None)
                ).status_code
                == 422
            )
        assert client.put(
            path + "/selection", json=dict(chosen=first, previous=None)
        ).is_success
        assert (
            client.put(
                path + "/selection", json=dict(chosen=None, previous=None)
            ).status_code
            == 409
        )
        assert store.job(first) == before
    archive = tmp_path / "snapshot.zip"
    info = snapshot(root, archive)
    restored = tmp_path / "restored"
    restore_workspace(archive, restored, info["sha256"])
    app = create_app(restored, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers.update({"X-NeuroStudio": app.state.token})
        result = client.get(path).json()
        assert result["chosen"] == first
        assert (
            next(r for r in result["runs"] if r["id"] == first)["note"] == body["note"]
        )
        assert client.put(
            path + "/selection", json=dict(chosen=None, previous=first)
        ).is_success
