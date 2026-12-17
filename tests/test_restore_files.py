import hashlib
from io import BytesIO
from zipfile import ZipFile

from fastapi.testclient import TestClient
from neurostudio.api import create_app
from neurostudio.maintenance import snapshot
from neurostudio.storage import Store

PATH = "/api/v1/system/restore-file"


def test_file_restore_checks_and_cancellation(tmp_path, monkeypatch):
    src = tmp_path / "A"
    Store(src)
    archive = tmp_path / "backup.zip"
    snapshot(src, archive)
    original = archive.read_bytes()
    app = create_app(tmp_path / "B", start_worker=False)
    inbox = tmp_path / "B" / ".restore-input"
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers.update({"X-NeuroStudio": app.state.token})

        def begin(data=original, name="Kho C"):
            return client.post(
                PATH,
                json=dict(
                    size=len(data), sha256=hashlib.sha256(data).hexdigest(), folder=name
                ),
            )

        def upload(data=original):
            token = begin(data).json()["token"]
            url = PATH + "/" + token
            split = len(data) // 2
            response = client.post(
                url + "/chunk?offset=0", files={"file": ("a.zip", data[:split])}
            )
            assert response.json() == {"received": split}
            assert client.post(url + "/confirm").status_code == 422
            return url, client.post(
                url + "/chunk?offset=" + str(split),
                files={"file": ("a.zip", data[split:])},
            )

        for name in [
            "A",
            "B",
            "../outside",
            "..",
            "sub/dir",
            "sub\\dir",
            "C:foo",
            "CON",
        ]:
            assert begin(name=name).status_code == 422
        for invalid in [b"broken", b"{}"]:
            assert upload(invalid)[1].status_code == 422
        package = BytesIO()
        with ZipFile(package, "w") as z:
            z.writestr("Start Local.cmd", "example")
        assert upload(package.getvalue())[1].status_code == 422
        assert not list(inbox.iterdir())
        url, response = upload()
        dest = tmp_path / "Kho C"
        assert response.json()["destination"] == str(dest)
        assert not dest.exists()
        dest.mkdir()
        assert client.post(url + "/confirm").status_code == 422
        assert client.delete(url).is_success and dest.is_dir()
        dest.rmdir()
        url, response = upload()
        with monkeypatch.context() as patch:
            from types import SimpleNamespace

            patch.setattr(
                "neurostudio.restore_files.shutil.disk_usage",
                lambda path: SimpleNamespace(free=0),
            )
            assert "RESTORE_SPACE" in client.post(url + "/confirm").text
        job = client.post(url + "/confirm").json()
        assert client.post(url + "/confirm").status_code == 422
        result = client.post("/api/v1/runs/" + job["id"] + "/cancel").json()
        assert result["state"] == "CANCELLED"
        assert not list(inbox.iterdir()) and not dest.exists()
        assert archive.read_bytes() == original


def test_file_restore_local_only(tmp_path):
    app = create_app(tmp_path, start_worker=False, accounts=True)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers.update({"X-NeuroStudio": app.state.token})
        assert client.post(
            PATH, json={"folder": "C", "sha256": "0" * 64, "size": 10}
        ).status_code in (401, 403)
    assert not (tmp_path / ".restore-input").exists()


def test_restart_removes_only_stale_unclaimed_uploads(tmp_path):
    import os
    import time

    root = tmp_path / "B"
    inbox = root / ".restore-input"
    Store(tmp_path / "A")
    archive = tmp_path / "original.zip"
    snapshot(tmp_path / "A", archive)
    data = archive.read_bytes()
    body = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest(), folder="C")
    app = create_app(root, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers.update({"X-NeuroStudio": app.state.token})

        def upload():
            token = client.post(PATH, json=body).json()["token"]
            url = PATH + "/" + token
            result = client.post(
                url + "/chunk?offset=0", files={"file": ("b.zip", data)}
            )
            assert result.is_success and result.json()["destination"]
            return url, inbox / (token + ".zip")

        old_url, abandoned = upload()
        _, fresh = upload()
        queued_url, queued = upload()
        job = client.post(queued_url + "/confirm").json()
        active_url, running = upload()
        active = client.post(active_url + "/confirm").json()
        app.state.store.state(active["id"], "RUNNING")

    old = time.time() - 86400
    unrelated = inbox / "my-archive.zip"
    unrelated.write_bytes(data)
    for path in (abandoned, queued, running, unrelated):
        os.utime(path, (old, old))

    app = create_app(root, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers.update({"X-NeuroStudio": app.state.token})
        assert not abandoned.exists()
        assert client.delete(old_url).json() == {"discarded": False}
        for path in (queued, running, fresh, unrelated):
            assert path.read_bytes() == data
        # Also reap previously fresh files once they age out during this session.
        os.utime(fresh, (old, old))
        live = client.post(PATH, json=body).json()["token"]
        assert not fresh.exists()
        current = inbox / (live + ".zip")
        os.utime(current, (old, old))
        assert client.post(PATH, json=body).is_success
        assert current.exists()
        assert client.delete(PATH + "/" + live).json() == {"discarded": True}
        assert client.delete(queued_url).json() == {"discarded": False}
        assert queued.read_bytes() == data and running.read_bytes() == data
        assert client.post("/api/v1/runs/" + job["id"] + "/cancel").is_success
        assert not queued.exists()
    assert archive.read_bytes() == data and unrelated.read_bytes() == data
