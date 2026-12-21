"""Acceptance evidence cannot promote automation into human/offline acceptance."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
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


def test_full_readiness_requires_offline_cold_start_and_real_retest_observations(kit):
    report = {"automated_status": "PASSED", "manual": None, "network": {}}
    evidence = kit.local_readiness(report)
    assert evidence["automatic"] is True
    assert evidence["novice_seven_tasks_recorded"] is False
    assert evidence["offline_operator_confirmation"] is False
    assert evidence["clean_workspace_retest_training_observed"] is False
    report["network"]["operator_confirmation"] = "disconnected_before_tests"
    report["manual"] = {"novice": True, "package_extracted_by_participant": True, "completed_tasks": 7,
                        "installation": {"phase": "ready", "cold_start_observed": True, "clean_workspace_retests": 1,
                                         "first_completed_training_seconds": 42}}
    result = kit.local_readiness(report)
    assert all(result[key] for key in result if key != "decision")
    report["manual"]["ui"] = {"keyboard": "fail"}
    assert kit.local_readiness(report)["no_unresolved_observed_ui_failure"] is False
    report["manual"]["ui"]["keyboard"] = "pass"
    report["manual"]["installation"]["first_completed_training_seconds"] = None
    assert kit.local_readiness(report)["clean_workspace_retest_training_observed"] is False


def test_junit_skips_and_errors_are_preserved(tmp_path, kit):
    path = tmp_path / "results.xml"
    path.write_text('<testsuites><testsuite tests="3" failures="0" errors="1" skipped="1">'
                    '<testcase><skipped message="Windows only"/></testcase></testsuite></testsuites>')
    summary = kit.closure.junit_summary(path)
    assert summary == {"tests": 3, "failures": 0, "errors": 1, "skipped": 1, "skip_reasons": ["Windows only"]}


def test_shared_junit_removes_hostname_and_redacts_paths_without_breaking_xml(tmp_path, kit):
    import xml.etree.ElementTree as ET
    path = tmp_path / "results.xml"
    private = tmp_path / "Bộ thử ! & (riêng)"
    document = ET.Element("testsuites")
    suite = ET.SubElement(document, "testsuite", hostname="private-pc", tests="1")
    ET.SubElement(suite, "testcase", file=str(private / "case.py"))
    ET.ElementTree(document).write(path, encoding="utf-8")
    value = kit.closure.sanitized_junit(path, lambda text: text.replace(str(private), "<test-work>"))
    assert "private-pc" not in value and str(tmp_path) not in value
    assert ET.fromstring(value).find("testsuite/testcase").get("file") == "[test-work]" + os.sep + "case.py"


def test_linux_distribution_collects_only_allowlisted_fields(kit, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(kit.network, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(kit.network.platform, "freedesktop_os_release", lambda: {
        "ID": "ubuntu", "VERSION_ID": "22.04", "PRETTY_NAME": "Ubuntu 22.04", "SECRET_HOST_PATH": "/private"})
    assert kit.network.distribution() == {"id": "ubuntu", "version": "22.04", "name": "Ubuntu 22.04"}


def test_cold_novice_protocol_requires_extraction_and_cleans_retest_session(tmp_path, kit, monkeypatch):
    from contextlib import contextmanager
    root, work, reports = (tmp_path / name for name in ("kit", "work", "reports"))
    for folder in (root, work, reports):
        folder.mkdir()
    (root / "novice.html").write_bytes((TEMPLATES / "novice.html").read_bytes())
    (root / "diem_thi_mau.csv").write_text("x,target\n1,yes\n")
    archive = root / "tabular.zip"
    with ZipFile(archive, "w") as bundle:
        bundle.writestr("OFFLINE_MANIFEST.json", "{}")
    report = {"bundles": {"tabular": {"path": archive.name, "sha256": kit.cases.digest(archive),
                                      "build": {"build_id": "fixture"}}}}
    opened, closed, errors, clients, polls = [], [], [], [], {}

    @contextmanager
    def fake_client(app, data, log, **kwargs):
        assert not data.exists()
        data.mkdir()
        opened.append(data)
        def read_runs(path):
            polls[data] = polls.get(data, 0) + 1
            # A restored historical run alone must not certify a new training.
            return [{"kind": "train", "state": "COMPLETED", "created": 0 if polls[data] == 1 else time.time()}]
        try:
            yield SimpleNamespace(origin="http://127.0.0.1:12345", json=read_runs)
        finally:
            closed.append(data)

    def open_form(url):
        def operator():
            try:
                parsed = urlsplit(url)
                origin, token = "http://" + parsed.netloc, parsed.query.removeprefix("token=")

                def post(path, value=None, *, secret=token):
                    request = Request(origin + path, data=json.dumps(value or {}).encode(),
                                      headers={"X-Local-Test": secret, "Content-Type": "application/json"})
                    with urlopen(request, timeout=5) as response:
                        return json.load(response)

                def ready(generation):
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        with urlopen(origin + "/state?token=" + token, timeout=5) as response:
                            state = json.load(response)
                        if state["phase"] == "ready" and state["clean_workspace_retests"] == generation and state["first_completed_training_seconds"] is not None:
                            assert polls[opened[generation]] >= 2
                            return
                        time.sleep(0.02)
                    raise AssertionError("Human form protocol failed to become ready")

                with pytest.raises(HTTPError) as forbidden:
                    post("/start", secret="wrong")
                assert forbidden.value.code == 403
                with pytest.raises(HTTPError) as missing:
                    post("/start")
                assert missing.value.code == 400
                participant = work / "novice/participant/LAILA-Client"
                with ZipFile(work / "novice/participant/LAILA-Client.zip") as bundle:
                    bundle.extractall(participant)
                post("/start")
                ready(0)
                with pytest.raises(HTTPError) as invalid:
                    post("/reset", {"tasks": {"T1": {"outcome": "independent", "seconds": 0}}})
                assert invalid.value.code == 400
                post("/reset")
                ready(1)
                post("/finish")  # Fixture automation never invents novice task observations.
            except BaseException as exc:
                errors.append(exc)
                try:
                    post("/finish")
                except Exception:
                    pass
        client = threading.Thread(target=operator, daemon=True)
        clients.append(client)
        client.start()
        return True

    monkeypatch.setattr(kit.novice.cases, "service", fake_client)
    monkeypatch.setattr(kit.novice.webbrowser, "open", open_form)
    kit.novice.session(root, work, report, reports, kit.validate_manual, str)
    clients[0].join(timeout=5)
    assert not errors, errors
    assert len(opened) == 2 and closed == opened and opened[0] != opened[1]
    manual = report["manual"]
    assert manual["completed_tasks"] == 0 and manual["novice"] is False
    assert manual["package_extracted_by_participant"] is False
    assert manual["installation"]["cold_start_observed"] is True
    assert manual["installation"]["clean_workspace_retests"] == 1
    assert len(manual["attempts_before_clean_retest"]) == 1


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
    (reports / ".pending-launcher-report.json").write_text(json.dumps({"archive": "run.zip"}))
    with ZipFile(reports / "older-report.zip", "w") as archive:
        archive.writestr("report.json", '{"kind":"older unfinished report"}')
    older = (reports / "older-report.zip").read_bytes()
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
    assert (reports / "older-report.zip").read_bytes() == older
    assert not (reports / ".pending-launcher-report.json").exists()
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
