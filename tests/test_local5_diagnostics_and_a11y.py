"""Local 5 tests (#66, #67): Diagnostics PII/home-path redaction and EN translation coverage."""

from __future__ import annotations

import json
from pathlib import Path
import re

from fastapi.testclient import TestClient

from neurostudio.api import create_app, sanitize_diagnostics
from neurostudio.util import atomic_json


def test_67_diagnostics_redacts_workspace_home_and_os_paths(tmp_path: Path) -> None:
    ws = tmp_path / "local-ws"
    ws.mkdir(parents=True)
    home_str = str(Path.home())
    ws_str = str(ws.resolve())
    atomic_json(
        ws / "setup.json",
        {
            "state": "FAILED",
            "profile": "cpu",
            "python": str(ws / "engine" / "Scripts" / "python.exe"),
            "home_path": f"{home_str}\\AppData\\Local\\uv\\cache",
            "win_user_path": r"C:\Users\alice_secret\Documents\private.csv",
            "linux_user_path": "/home/bob_secret/data/secret.csv",
            "macos_user_path": "/Users/carol_secret/Desktop/file.png",
            "logs": [f"Working in {ws_str}", f"Cache at {home_str}"],
        },
    )

    app = create_app(ws, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        resp = client.get("/api/v1/system/diagnostics")
        assert resp.status_code == 200
        data = resp.json()
        assert data["redacted"] is True
        dumped = json.dumps(data, ensure_ascii=False)
        assert ws_str not in dumped
        assert home_str not in dumped
        assert "alice_secret" not in dumped
        assert "bob_secret" not in dumped
        assert "carol_secret" not in dumped
        assert "<workspace>" in dumped
        assert "<home>" in dumped
        assert not re.search(r"(?i)C:\\\\Users\\\\[^<]", dumped)


def test_67_sanitize_diagnostics_handles_nested_structures() -> None:
    cleaned = sanitize_diagnostics(
        {
            "a": r"Error reading C:\Users\jane\file.csv",
            "b": ["/home/jane/work", ("/Users/jane/x", 123, None, True)],
        },
        workspace_root=Path("/tmp/ws-test"),
        home_dir=Path("/home/jane"),
    )
    assert cleaned["a"] == r"Error reading <home>\file.csv"
    assert cleaned["b"][0] == "<home>/work"
    assert cleaned["b"][1] == ["<home>/x", 123, None, True]
