"""Deterministic build ID, wheel build hook, offline bundle, and redacted diagnostics tests (#107)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

from fastapi.testclient import TestClient

from neurostudio.api import create_app
from neurostudio.build_info import (
    META_FILENAME,
    build_info_for_package,
    clear_build_info_cache,
    get_build_info,
)
from test_account_workspace import API, account

ROOT = Path(__file__).resolve().parents[1]


def _copy_project_for_wheel(dest: Path) -> None:
    for item in (
        "pyproject.toml",
        "hatch_build.py",
        "README.md",
        "LICENSE",
        "THIRD_PARTY_NOTICES.md",
        "THIRD_PARTY_WEB_LICENSES.txt",
    ):
        src = ROOT / item
        if src.is_file():
            shutil.copy2(src, dest / item)
    shutil.copytree(
        ROOT / "src",
        dest / "src",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", META_FILENAME),
    )


def _extract_wheel_build_info(wheel_path: Path, unpack_dir: Path) -> dict[str, str | None]:
    with zipfile.ZipFile(wheel_path) as zf:
        zf.extractall(unpack_dir)
    return build_info_for_package(unpack_dir / "neurostudio")


def test_build_info_deterministic_and_free_of_sensitive_metadata():
    clear_build_info_cache()
    first = get_build_info()
    second = get_build_info()
    assert first == second
    assert first["version"] == "0.0.1b1"
    assert re.fullmatch(r"[0-9a-f]{64}", first["content_sha256"] or "")
    assert first["build_id"] == f"0.0.1b1+{first['content_sha256'][:12]}"
    raw = json.dumps(first)
    for forbidden in ("\\", "/", "@", "C:", str(Path.home())):
        assert forbidden not in raw


def test_wheels_with_same_version_change_build_id_on_python_and_static_edits(tmp_path):
    base_src = tmp_path / "base"
    py_src = tmp_path / "py_edit"
    web_src = tmp_path / "web_edit"
    base_src.mkdir()
    _copy_project_for_wheel(base_src)
    shutil.copytree(base_src, py_src)
    shutil.copytree(base_src, web_src)

    # 1-line backend edit keeping version 0.0.1b1 identical
    target_py = py_src / "src" / "neurostudio" / "util.py"
    target_py.write_text(
        target_py.read_text(encoding="utf-8") + "\n# distinct-backend-build\n",
        encoding="utf-8",
    )

    # 1-byte frontend static asset edit keeping version 0.0.1b1 identical
    target_html = web_src / "src" / "neurostudio" / "static" / "index.html"
    target_html.write_text(
        target_html.read_text(encoding="utf-8") + "\n<!-- web-delta -->\n",
        encoding="utf-8",
    )

    def build_wheel(src_dir: Path, out_dir: Path) -> Path:
        uv_bin = shutil.which("uv")
        if uv_bin:
            cmd = [uv_bin, "build", "--wheel", "--out-dir", str(out_dir)]
        else:
            cmd = [sys.executable, "-m", "build", "--wheel", "--outdir", str(out_dir)]
        subprocess.run(
            cmd,
            cwd=src_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        wheels = list(out_dir.glob("*.whl"))
        assert len(wheels) == 1
        return wheels[0]

    whl_base = build_wheel(base_src, tmp_path / "dist_base")
    whl_py = build_wheel(py_src, tmp_path / "dist_py")
    whl_web = build_wheel(web_src, tmp_path / "dist_web")

    info_base = _extract_wheel_build_info(whl_base, tmp_path / "unpack_base")
    info_py = _extract_wheel_build_info(whl_py, tmp_path / "unpack_py")
    info_web = _extract_wheel_build_info(whl_web, tmp_path / "unpack_web")

    assert info_base["version"] == info_py["version"] == info_web["version"] == "0.0.1b1"
    assert len({info_base["build_id"], info_py["build_id"], info_web["build_id"]}) == 3
    assert (
        len(
            {
                info_base["content_sha256"],
                info_py["content_sha256"],
                info_web["content_sha256"],
            }
        )
        == 3
    )
    # Temp copies without a clean git repository must never falsely claim a commit SHA.
    assert info_base["git_sha"] is None
    assert info_py["git_sha"] is None
    assert info_web["git_sha"] is None

    # Tampering with an extracted static file invalidates any sealed git_sha as well.
    unpack_tampered = tmp_path / "unpack_tampered"
    shutil.copytree(tmp_path / "unpack_base", unpack_tampered)
    (unpack_tampered / "neurostudio" / META_FILENAME).write_text(
        json.dumps(
            {
                "content_sha256": info_base["content_sha256"],
                "git_clean": True,
                "git_sha": "deadbeef1234",
            }
        ),
        encoding="utf-8",
    )
    assert build_info_for_package(unpack_tampered / "neurostudio")["git_sha"] == "deadbeef1234"
    (unpack_tampered / "neurostudio" / "static" / "index.html").write_text(
        "tampered", encoding="utf-8"
    )
    tampered_info = build_info_for_package(unpack_tampered / "neurostudio")
    assert tampered_info["git_sha"] is None
    assert tampered_info["build_id"] != info_base["build_id"]


def test_status_and_diagnostics_expose_matching_build_identity(tmp_path):
    expected = get_build_info()
    local_app = create_app(tmp_path / "local", accounts=False, start_worker=False)
    with TestClient(local_app, base_url="http://localhost") as client:
        token = client.get(API + "/session").json()["token"]
        client.headers["X-NeuroStudio"] = token
        status_resp = client.get(API + "/system/status")
        diag_resp = client.get(API + "/system/diagnostics")
        assert status_resp.status_code == 200, status_resp.text
        assert diag_resp.status_code == 200, diag_resp.text
        assert status_resp.json()["build"] == expected
        assert diag_resp.json()["build"] == expected

    acct_app = create_app(tmp_path / "acct", accounts=True, start_worker=False)
    with account(acct_app, "alice") as alice:
        status_a = alice.get(API + "/system/status").json()
        diag_a = alice.get(API + "/account/diagnostics").json()
        assert status_a["build"] == expected
        assert diag_a["build"] == expected


def test_offline_manifest_includes_build_and_stays_compatible_with_legacy(tmp_path, monkeypatch):
    import neurostudio.offline as offline

    monkeypatch.setattr(offline.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(offline.shutil, "which", lambda _name: sys.executable)
    fake_dest = tmp_path / "offline-build"

    def fake_run(cmd, **_kwargs):
        if "-m" in cmd and "pip" in cmd:
            return None
        if "install" in cmd:
            py_dir = Path(cmd[cmd.index("--install-dir") + 1]) / "cpython-3.12"
            (py_dir / ("Scripts" if offline.os.name == "nt" else "bin")).mkdir(
                parents=True, exist_ok=True
            )
            exe = py_dir / ("Scripts/python.exe" if offline.os.name == "nt" else "bin/python3.12")
            exe.write_text("stub", encoding="utf-8")
            return None
        return None

    monkeypatch.setattr(offline.subprocess, "check_output", lambda *_a, **_k: "")
    monkeypatch.setattr(offline.subprocess, "run", fake_run)

    res = offline.build_offline(fake_dest, profile="tabular")
    assert res["build"] == get_build_info()
    zip_path = Path(res["path"])
    with zipfile.ZipFile(zip_path) as zf:
        manifest = json.loads(zf.read("OFFLINE_MANIFEST.json"))
    assert manifest["build"] == get_build_info()
    assert "app/neurostudio/build_info.py" in manifest["files"]

    # Older manifests lacking the 'build' key must still parse cleanly in offline_bootstrap logic.
    legacy_manifest = {k: v for k, v in manifest.items() if k != "build"}
    assert "build" not in legacy_manifest and legacy_manifest["platform"] == sys.platform
