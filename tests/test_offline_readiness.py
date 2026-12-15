import hashlib
import sys
from fastapi.testclient import TestClient
from neurostudio.api import create_app
from neurostudio.offline_readiness import check_file, readiness


def test_preflight_rechecks_csv_and_never_returns_paths(tmp_path):
    app = create_app(tmp_path, start_worker=False)
    store = app.state.store
    source = tmp_path / "private-file.csv"
    content = b"x,y\n1,2\n"
    source.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    store.save_dataset(
        "abc",
        dict(kind="csv", id="abc", name="demo.csv", path=str(source), hash=digest),
    )
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        response = client.get("/api/v1/system/offline-readiness")
        assert str(tmp_path) not in response.text
        rows = {r["name"]: r["status"] for r in response.json()}
        assert rows["iris"] == rows["diabetes"] == rows["KMeans / PCA"] == "ready"
        assert rows["CSV · demo.csv · " + digest[:10]] == "ready"
        assert rows["CIFAR-10"] != "ready"
        assert rows["Hugging Face"] == "unknown"
        source.unlink()
        after = readiness(store, sys.executable)
        assert (
            next(r for r in after if r["name"].startswith("CSV"))["status"] == "missing"
        )
        assert not store.jobs()
        assert readiness(store, tmp_path / "removed-python")[0]["status"] == "unknown"


def test_cached_weight_hash_prefix_without_deserializing(tmp_path):
    payload = b"synthetic fixture"
    prefix = hashlib.sha256(payload).hexdigest()[:8]
    path = tmp_path / "weights.pth"
    assert not check_file(path, prefix)
    path.write_bytes(payload)
    assert check_file(path, prefix)
    path.write_bytes(b"truncated")
    assert not check_file(path, prefix)
