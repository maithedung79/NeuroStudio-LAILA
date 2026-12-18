import json
import platform
import sys

from fastapi.testclient import TestClient
import pytest

from neurostudio.api import create_app
from neurostudio.build_info import build_info_for_package
from neurostudio.installation import profile_for_package
from neurostudio.storage import Store


@pytest.fixture
def package(tmp_path):
    root = tmp_path / "Bundle có dấu" / "app" / "neurostudio"
    root.mkdir(parents=True)
    (root / "__init__.py").write_text('__version__ = "0.0.1b1"\n')
    return root


def manifest(package, profile="tabular", **changes):
    path = package.parent.parent / "OFFLINE_MANIFEST.json"
    value = dict(
        profile=profile,
        platform=sys.platform,
        architecture=platform.machine(),
        build=build_info_for_package(package),
    )
    value.update(changes)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


@pytest.mark.parametrize("profile", ["tabular", "analysis", "cpu"])
def test_profile_is_from_this_installation_not_workspace_engine(
    package, tmp_path, monkeypatch, profile
):
    manifest(package, profile)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.chdir(workspace)
    (workspace / "engine.json").write_text('{"profile":"cpu"}')
    (workspace / "OFFLINE_MANIFEST.json").write_text('{"profile":"not-trusted"}')
    assert profile_for_package(package) == profile
    (workspace / "engine.json").write_text('{"profile":"tabular"}')
    assert profile_for_package(package) == profile


def test_unknown_stale_or_malformed_installation_profile_stays_unknown(
    package, monkeypatch
):
    assert profile_for_package(package) is None
    path = manifest(package, profile=["tabular"])
    assert profile_for_package(package) is None
    manifest(package, platform="not-this-platform")
    assert profile_for_package(package) is None
    manifest(package, build={"build_id": "old"})
    assert profile_for_package(package) is None
    path.write_text('{"profile":"cpu","profile":"tabular"}')
    assert profile_for_package(package) is None
    manifest(package)
    (package / "__init__.py").write_text('__version__ = "0.0.2"\n')
    assert profile_for_package(package) is None
    manifest(package)
    monkeypatch.setattr("neurostudio.installation.MAX_MANIFEST", 10)
    assert profile_for_package(package) is None


def test_api_counts_local_jobs_beyond_recent_history_and_separates_profiles(
    tmp_path, monkeypatch
):
    monkeypatch.setattr("neurostudio.api.get_installation_profile", lambda: "tabular")
    app = create_app(tmp_path, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        store = Store(tmp_path)
        initial = client.get("/api/v1/system/status").json()
        assert initial["queue"] is None
        assert initial["local_active_jobs"] == 0
        assert initial["installation_profile"] == "tabular"
        assert initial["engine_profile"] is None
        active = store.enqueue("train", {})
        for _ in range(201):
            old = store.enqueue("train", {})
            store.state(old["id"], "COMPLETED")
        (tmp_path / "engine.json").write_text('{"profile":"cpu"}')
        busy = client.get("/api/v1/system/status").json()
        assert busy["local_active_jobs"] == 1
        assert busy["installation_profile"] == "tabular"
        assert busy["engine_profile"] == "cpu"
        store.state(active["id"], "RUNNING")
        assert client.get("/api/v1/system/status").json()["local_active_jobs"] == 1
        store.state(active["id"], "COMPLETED")
        assert client.get("/api/v1/system/status").json()["local_active_jobs"] == 0
