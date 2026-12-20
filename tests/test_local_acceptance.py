"""Acceptance evidence cannot promote automation into human/offline acceptance."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "packaging/local-acceptance"


@pytest.fixture
def kit(monkeypatch):
    monkeypatch.syspath_prepend(str(TEMPLATES))
    spec = importlib.util.spec_from_file_location("local_acceptance_bootstrap", TEMPLATES / "bootstrap.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_manual_defaults_never_count_as_novice_or_network_evidence(kit):
    report = kit.validate_manual({})
    assert report["completed_tasks"] == 0
    assert report["novice_observation_recorded"] is False
    assert report["network_before_start"] == "not_observed"
    assert all(row["outcome"] == "not_tested" for row in report["tasks"].values())


def test_manual_records_observation_without_promoting_to_acceptance(kit):
    report = kit.validate_manual({"novice": True, "network_before_start": "disconnected",
                                  "tasks": {"T1": {"outcome": "assisted", "seconds": 92, "hints": 2}},
                                  "unexpected_private_field": "do not store"})
    assert report["novice_observation_recorded"] is True
    assert report["completed_tasks"] == 1
    assert "unexpected_private_field" not in report
    assert report["tasks"]["T2"]["outcome"] == "not_tested"
    assert report["setup"].startswith("application_prepared_by_automation")


@pytest.mark.parametrize("row", [
    {"outcome": "independent", "hints": 1}, {"outcome": "passed"},
    {"seconds": float("nan")}, {"seconds": True}, {"seconds": -1}, {"hints": 1001},
])
def test_invalid_or_contradictory_manual_evidence_is_rejected(kit, row):
    with pytest.raises(ValueError):
        kit.validate_manual({"tasks": {"T1": row}})


def test_cleanup_preserves_unlisted_files_and_reports_outside_root(tmp_path):
    root = tmp_path / "kit"
    root.mkdir()
    reports = root / "Reports"
    reports.mkdir()
    (reports / "run.zip").write_bytes(b"")
    with ZipFile(reports / "run.zip", "w") as archive:
        archive.writestr("report.json", "{}")
    (root / "payloads").mkdir()
    (root / "payloads/app.zip").write_bytes(b"test")
    (root / "payloads/my-own-file.txt").write_text("keep me")
    outside = tmp_path / "private.txt"
    outside.write_text("private")
    (root / "bundle.json").write_text(json.dumps({"files": {"payloads/app.zip": "irrelevant", "../private.txt": "irrelevant"}}))
    (root / "SHA256SUMS").write_text("")
    script = root / "cleanup.py"
    script.write_bytes((TEMPLATES / "cleanup.py").read_bytes())
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    assert result.returncode == 1  # Unsafe path refused, never reported as full cleanup.
    assert outside.read_text() == "private"
    assert (root / "payloads/my-own-file.txt").read_text() == "keep me"
    assert not (root / "payloads/app.zip").exists()
    receipt = json.loads((reports / "cleanup.json").read_text())
    assert receipt["sealed_files_deleted"] is False
    with ZipFile(reports / "run.zip") as archive:
        assert json.loads(archive.read("launcher-cleanup.json")) == receipt


def test_report_escapes_manual_text_and_excludes_raw_work_data(tmp_path, kit):
    folder = tmp_path / "Reports/run"
    report = {"status": "NEEDS_MANUAL_REVIEW", "automated_status": "PASSED", "commit": "abc",
              "cases": [{"id": "tabular", "status": "PASSED"}],
              "manual": {"notes": "<script>alert(1)</script>"}}
    kit.save_report(folder, report)
    html = (folder / "report.html").read_text()
    assert "<script>alert(1)</script>" not in html
    with ZipFile(folder.with_suffix(".zip")) as archive:
        assert set(archive.namelist()) == {"report.json", "report.html"}


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlink cleanup; Windows launcher rejects ReparsePoint ancestors")
def test_cleanup_refuses_even_internal_directory_alias_to_unlisted_user_data(tmp_path):
    root = tmp_path / "kit"
    root.mkdir()
    (root / "Reports").mkdir()
    (root / "user-data").mkdir()
    private = root / "user-data/app.zip"
    private.write_text("keep")
    (root / "payloads").symlink_to(root / "user-data", target_is_directory=True)
    (root / "bundle.json").write_text(json.dumps({"files": {"payloads/app.zip": "irrelevant"}}))
    script = root / "cleanup.py"
    script.write_bytes((TEMPLATES / "cleanup.py").read_bytes())
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    assert result.returncode == 1
    assert private.read_text() == "keep"


def test_windows_crt_available_does_not_run_installer(tmp_path, kit, monkeypatch):
    import ctypes
    monkeypatch.setattr(kit, "os", SimpleNamespace(name="nt", environ={}))
    monkeypatch.setattr(ctypes, "WinDLL", lambda name: object(), raising=False)
    monkeypatch.setattr(kit.subprocess, "run", lambda *a, **k: pytest.fail("Unneeded system installation"))
    assert kit.windows_crt(tmp_path) == {"visual_cpp": "already_available"}


def test_windows_crt_install_failure_cannot_be_reported_as_success(tmp_path, kit, monkeypatch):
    import ctypes
    monkeypatch.setattr(kit, "os", SimpleNamespace(name="nt", environ={}))
    def missing(name):
        raise OSError("missing CRT")
    monkeypatch.setattr(ctypes, "WinDLL", missing, raising=False)
    monkeypatch.setattr(kit.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1))
    with pytest.raises(RuntimeError, match="denied/failed"):
        kit.windows_crt(tmp_path)


@pytest.mark.skipif(os.name != "nt", reason="Requires actual cmd.exe and Windows PowerShell")
@pytest.mark.parametrize("exit_code", [0, 7])
def test_bat_can_delete_itself_and_preserve_native_exit_status(tmp_path, exit_code):
    folder = tmp_path / "Bộ thử ! & (xóa BAT)"
    folder.mkdir()
    bat = folder / "Run-Local-Acceptance.bat"
    bat.write_bytes((TEMPLATES / bat.name).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    (folder / "Run-Local-Acceptance.cmd").write_bytes((TEMPLATES / "Run-Local-Acceptance.cmd").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    (folder / "Run-Local-Acceptance.ps1").write_text(
        "[IO.File]::Delete((Join-Path $PSScriptRoot 'Run-Local-Acceptance.bat'))\n"
        f"exit {exit_code}\n", encoding="ascii")
    result = subprocess.run(["cmd.exe", "/d", "/c", "call", bat.name], cwd=folder,
                            capture_output=True, timeout=30)
    assert result.returncode == exit_code, (result.stdout, result.stderr)
    assert not bat.exists()
    assert (folder / "Reports/launcher.cmd").is_file()
    assert b"batch file cannot be found" not in (result.stdout + result.stderr).lower()
