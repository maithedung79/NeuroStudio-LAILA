"""Distribution defaults and failure paths must preserve mode and build identity."""

import importlib.util
import json
from pathlib import Path
import runpy
import subprocess
import sys
import zipfile

import pytest

from neurostudio import editions, offline
from neurostudio import api
from neurostudio.build_info import get_build_info

ROOT = Path(__file__).resolve().parents[1]


def test_editions_separate_modes_and_workspaces(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(editions, "data_home", lambda: tmp_path)
    monkeypatch.setattr(editions.launcher, "main", calls.append)
    editions.client_main(["--no-browser"])
    editions.server_main([])
    assert "--local" in calls[0] and "--local" not in calls[1]
    assert str(tmp_path / "client") in calls[0]
    assert str(tmp_path / "server") in calls[1]
    assert "8765" in calls[0] and "8766" in calls[1]
    with pytest.raises(SystemExit, match="uses accounts"):
        editions.server_main(["--local"])


def test_client_cannot_listen_on_network(monkeypatch, tmp_path):
    monkeypatch.setenv("NEUROSTUDIO_DATA", str(tmp_path))
    with pytest.raises(SystemExit):
        editions.client_main(["--host", "0.0.0.0", "--trusted-origin", "https://example.org"])
    assert not (tmp_path / "client").exists()
    # An abbreviated flag must not bypass Server's explicit --local rejection.
    with pytest.raises(SystemExit):
        editions.server_main(["--loc"])
    assert not (tmp_path / "server").exists()


def test_client_offline_archive_is_named_and_enters_personal_mode(tmp_path, monkeypatch):
    fake_uv = tmp_path / "uv"
    fake_uv.write_bytes(b"uv fixture")
    monkeypatch.setenv("NEUROSTUDIO_UV", str(fake_uv))
    monkeypatch.setattr(offline.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(offline.subprocess, "check_output", lambda *a, **k: "--no-bin")
    result = offline.build_offline(tmp_path / "client", edition="client", license_files=[ROOT / "LICENSE"])
    with zipfile.ZipFile(result["path"]) as archive:
        names = archive.namelist()
        assert "Start LAILA Client.cmd" in names and "Start LAILA Client.sh" in names
        assert "Start Offline.cmd" not in names and "Start Local.cmd" not in names
        assert "LICENSE" in names
        archive.extractall(tmp_path / "extract")
    folder = tmp_path / "extract"
    manifest = json.loads((folder / "OFFLINE_MANIFEST.json").read_text())
    assert manifest["edition"] == "client"
    # Execute the shipped bootstrap: its actual process must use the edition,
    # independently of launcher filename or the shell's current directory.
    python = folder / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    python.parent.mkdir(parents=True)
    python.write_bytes(b"python fixture")
    (folder / ".venv/offline-ready").write_text(offline.file_hash(folder / "OFFLINE_MANIFEST.json"))
    calls = []
    environments = []
    monkeypatch.delenv("NEUROSTUDIO_ENGINE_PYTHON", raising=False)
    for option in ("UV_OFFLINE", "UV_PYTHON_DOWNLOADS", "UV_NO_INDEX", "UV_FIND_LINKS"):
        monkeypatch.delenv(option, raising=False)
    def capture(command, **kwargs):
        calls.append(command)
        environments.append(kwargs["env"])
        return 0
    monkeypatch.setattr(offline.subprocess, "call", capture)
    monkeypatch.setattr(sys, "argv", [str(folder / "offline_bootstrap.py"), "--no-browser"])
    with pytest.raises(SystemExit) as error:
        runpy.run_path(str(folder / "offline_bootstrap.py"), run_name="__main__")
    assert error.value.code == 0
    assert calls[0][-3:] == ["neurostudio.editions", "client", "--no-browser"]
    assert "NEUROSTUDIO_ENGINE_PYTHON" not in environments[0]
    assert "UV_OFFLINE" not in environments[0] and "UV_NO_INDEX" not in environments[0]
    monkeypatch.setenv("UV_OFFLINE", "1")
    with pytest.raises(SystemExit):
        runpy.run_path(str(folder / "offline_bootstrap.py"), run_name="__main__")
    assert environments[-1]["UV_OFFLINE"] == "1"


def test_client_restart_uses_saved_optional_engine(tmp_path, monkeypatch):
    root = tmp_path / "client-data"
    root.mkdir()
    selected = root / "environments/cuda/python.exe"
    selected.parent.mkdir(parents=True)
    selected.touch()
    (root / "engine.json").write_text(json.dumps({"python": str(selected), "profile": "cuda"}))
    monkeypatch.delenv("NEUROSTUDIO_ENGINE_PYTHON", raising=False)
    captured = []
    class StopBeforeListening(Exception):
        pass
    def capture(_root, engine, **kwargs):
        captured.append((engine, kwargs["accounts"]))
        raise StopBeforeListening
    monkeypatch.setattr(api, "create_app", capture)
    with pytest.raises(StopBeforeListening):
        editions.client_main(["--data-dir", str(root), "--no-browser"])
    assert captured == [(str(selected), False)]


def test_server_rejects_stale_wheel_and_modified_installer_files(tmp_path):
    spec = importlib.util.spec_from_file_location("build_distributions", ROOT / "scripts/build_distributions.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    wheel = tmp_path / "neurostudio-0.0.1b1-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("neurostudio/_build_meta.json", json.dumps({"content_sha256": "stale"}))
    with pytest.raises(ValueError, match="differs"):
        builder.build_server(tmp_path / "server.zip", wheel)
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("neurostudio/_build_meta.json", json.dumps(get_build_info()))
    result = builder.build_server(tmp_path / "server.zip", wheel)
    folder = tmp_path / "server"
    with zipfile.ZipFile(result["path"]) as archive:
        archive.extractall(folder)
        assert not any("studio.db" in name or ".auth-key" in name for name in archive.namelist())
        assert b"\r\n" not in archive.read("start-server.sh")
    verify = [sys.executable, str(folder / "install.py"), "--verify-only"]
    assert subprocess.run(verify, capture_output=True).returncode == 0
    (folder / "start-server.sh").write_text("changed")
    failed = subprocess.run(verify, capture_output=True, text=True)
    assert failed.returncode != 0 and "SERVER_CHECKSUM" in failed.stderr
