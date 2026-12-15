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
