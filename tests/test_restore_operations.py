"""Durable, read-only lookup after the confirm response is lost."""
import hashlib
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from neurostudio.api import create_app
from neurostudio.maintenance import snapshot
from neurostudio.storage import Store

PATH = "/api/v1/system/restore-file"


def client_for(root):
    app = create_app(root, start_worker=False)
    client = TestClient(app, base_url="http://localhost")
    client.get("/api/v1/session")
    client.headers.update({"X-NeuroStudio": app.state.token})
    return client


def prepare(client, raw, folder="Destination"):
    ticket = client.post(PATH, json=dict(folder=folder, size=len(raw), sha256=hashlib.sha256(raw).hexdigest())).json()
    response = client.post(PATH + "/" + ticket["token"] + "/chunk?offset=0", files={"file": ("backup.zip", raw)})
    assert response.is_success, response.text
    return ticket


def archive_bytes(tmp_path):
    Store(tmp_path / "source")
    archive = tmp_path / "backup.zip"
    snapshot(tmp_path / "source", archive)
    return archive.read_bytes()


def test_lookup_survives_lost_response_concurrent_confirm_and_restart(tmp_path):
    raw = archive_bytes(tmp_path)
    root = tmp_path / "working"
    with client_for(root) as client:
        ticket = prepare(client, raw)
        operation = ticket["operation_id"]
        assert operation != ticket["token"]
        url = PATH + "/" + ticket["token"] + "/confirm?operation_id=" + operation
        with ThreadPoolExecutor(max_workers=2) as executor:
            replies = list(executor.map(lambda _: client.post(url), range(2)))
        assert all(response.is_success for response in replies), [r.text for r in replies]
        job_id = replies[0].json()["id"]
        assert replies[1].json()["id"] == job_id
        # A browser which lost both responses only knows the operation ID.
        lookup = client.get(PATH + "/operations/" + operation).json()
        assert lookup == dict(id=job_id, state="QUEUED", folder="Destination", restored=False)
        assert len(Store(root).jobs()) == 1
        assert not (tmp_path / "Destination").exists()
        assert client.delete(PATH + "/" + ticket["token"]).json() == {"discarded": False}
        assert (root / ".restore-input" / (ticket["token"] + ".zip")).is_file()
    with client_for(root) as restarted:
        assert restarted.get(PATH + "/operations/" + operation).json()["id"] == job_id
        assert restarted.post(url).json()["id"] == job_id
    with client_for(tmp_path / "other") as other:
        assert other.get(PATH + "/operations/" + operation).status_code == 404


def test_lookup_rejects_unknown_ids_and_mismatched_token(tmp_path):
    raw = archive_bytes(tmp_path)
    with client_for(tmp_path / "working") as client:
        ticket = prepare(client, raw)
        operation = ticket["operation_id"]
        first = PATH + "/" + ticket["token"] + "/confirm?operation_id=" + operation
        assert client.post(first).is_success
        other = prepare(client, raw, "Other destination")
        assert client.post(PATH + "/" + other["token"] + "/confirm?operation_id=" + operation).status_code == 422
        assert client.get(PATH + "/operations/" + "0" * 32).status_code == 404
        assert client.get(PATH + "/operations/not-an-id").status_code == 404
        assert len(Store(tmp_path / "working").jobs()) == 1
