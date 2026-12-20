"""Standard-library coordinator; every test uses disposable, explicitly selected data."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import webbrowser
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import cases  # noqa: E402
import closure  # noqa: E402
import network  # noqa: E402
import novice  # noqa: E402

OUTCOMES = {"not_tested", "independent", "assisted", "abandoned"}
UI_RESULTS = {"not_tested", "pass", "fail", "not_applicable"}
SCREENS = ["projects", "studio", "training", "evaluation", "exploration", "tasks", "automl", "lessons", "system", "guide"]


def validate_manual(value):
    """Allowlist observations. Nothing is inferred from a successful automated run."""
    if not isinstance(value, dict):
        raise ValueError("Expected an observation object")
    result = {"setup": "application_prepared_by_automation; T1 covers opening the prepared Local app",
              "novice": value.get("novice") is True,
              "browser": str(value.get("browser", ""))[:240],
              "network_before_start": value.get("network_before_start", "not_observed"),
              "tasks": {}, "ui": {}, "notes": str(value.get("notes", ""))[:2000]}
    if result["network_before_start"] not in {"not_observed", "connected", "disconnected"}:
        raise ValueError("Invalid network observation")
    for name in [f"T{i}" for i in range(1, 8)]:
        row = value.get("tasks", {}).get(name, {})
        outcome = row.get("outcome", "not_tested")
        seconds, hints = row.get("seconds", 0), row.get("hints", 0)
        if outcome not in OUTCOMES or type(seconds) is not int or type(hints) is not int:
            raise ValueError("Invalid task observation")
        if not (0 <= seconds <= 86400 and 0 <= hints <= 1000):
            raise ValueError("Task time/hints out of range")
        if outcome == "independent" and hints:
            raise ValueError("An independent task cannot have hints")
        result["tasks"][name] = {"outcome": outcome, "seconds": seconds, "hints": hints,
                                 "notes": str(row.get("notes", ""))[:1000]}
    for name in SCREENS + ["vi_en", "three_themes", "keyboard", "downloads", "desktop", "viewport_320", "real_mobile"]:
        status = value.get("ui", {}).get(name, "not_tested")
        if status not in UI_RESULTS:
            raise ValueError("Invalid UI observation")
        result["ui"][name] = status
    result["completed_tasks"] = sum(row["outcome"] in {"independent", "assisted"} for row in result["tasks"].values())
    result["novice_observation_recorded"] = result["novice"] and any(
        row["outcome"] != "not_tested" for row in result["tasks"].values())
    return result


def redact(text, work=None):
    for path, replacement in [(work, "<test-work>"), (ROOT, "<kit>"), (Path.home(), "<home>")]:
        if path:
            variants = {str(path), str(path).replace("\\", "/"),
                        json.dumps(str(path), ensure_ascii=False)[1:-1], json.dumps(str(path))[1:-1]}
            for variant in sorted(variants, key=len, reverse=True):
                text = text.replace(variant, replacement)
    return text


def save_report(folder, report):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows = "".join("<tr><td>" + html.escape(case["id"]) + "</td><td>" + html.escape(case["status"]) +
                   "</td><td>" + html.escape(str(case.get("details", case.get("error", "")))) + "</td></tr>"
                   for case in report["cases"])
    manual = html.escape(json.dumps(report.get("manual"), ensure_ascii=False, indent=2))
    document = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                "<title>LAILA Local acceptance</title><style>body{font:16px system-ui;max-width:1100px;margin:2rem auto;padding:1rem}"
                "td,th{padding:.6rem;border:1px solid #bbb;vertical-align:top}table{border-collapse:collapse;width:100%}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>"
                f"<h1>LAILA Local: {html.escape(report['status'])}</h1>"
                f"<p>Tự động: {html.escape(report['automated_status'])}. SHA: {html.escape(report['commit'])}</p>"
                "<p>Bằng chứng tự động không thay thế máy ngắt mạng, người mới, ma trận UI hoặc nghiệm thu staging/GPU. "
                "Không tự đóng issue từ báo cáo này. Nhật ký chỉ chứa kho thử và dữ liệu giả.</p>"
                "<table><tr><th>Bước</th><th>Kết quả</th><th>Chi tiết</th></tr>" + rows + "</table>"
                "<h2>Quan sát bằng tay</h2><pre>" + manual + "</pre><h2>Dọn dẹp</h2><pre>" +
                html.escape(json.dumps(report.get("cleanup"), ensure_ascii=False, indent=2)) + "</pre>"
                "<p>Kết quả xóa bộ cài sau khi Python thoát nằm trong ../cleanup.json.</p>")
    (folder / "report.html").write_text(document, encoding="utf-8")
    target = folder.with_suffix(".zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(folder).as_posix())
    # The launcher must attach its receipt only to this invocation's archive.
    (folder.parent / ".pending-launcher-report.json").write_text(json.dumps({"archive": target.name}), encoding="utf-8")
    print("SEND REPORT: " + str(target), flush=True)


def gather_logs(work, destination):
    destination.mkdir(exist_ok=True)
    for path in sorted(work.rglob("*.log")):
        # Only launcher logs created by this runner, never arbitrary app artifacts/datasets.
        if path.parent.name not in {"prerequisites", "tabular", "analysis", "cpu", "upgrade", "manual", "closure", "source", "wheel", "novice"}:
            continue
        text = path.read_bytes()[-2 * 1024 * 1024:].decode("utf-8", errors="replace")
        (destination / (path.parent.name + "-" + path.name)).write_text(redact(text, work), encoding="utf-8")


def windows_crt(work):
    if os.name != "nt":
        return {"visual_cpp": "not_applicable"}
    import ctypes
    try:
        ctypes.WinDLL("msvcp140.dll")
        return {"visual_cpp": "already_available"}
    except OSError:
        pass
    folder = work / "prerequisites"
    folder.mkdir()
    ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    print("Microsoft Visual C++ runtime is missing. The bundled, signature-checked official installer may request UAC; no reboot is automatic.", flush=True)
    with (folder / "visual-cpp.log").open("wb") as output:
        result = subprocess.run([str(ps), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "repair-vc.ps1"),
                                 "-Installer", str(ROOT / "tools/vc_redist.x64.exe")],
                                stdout=output, stderr=subprocess.STDOUT, timeout=600)
    cases.require(result.returncode in {0, 1638, 3010}, "Visual C++ installation denied/failed; see prerequisite log")
    ctypes.WinDLL("msvcp140.dll")
    return {"visual_cpp": "installed_or_repaired", "installer_exit": result.returncode,
            "shared_system_runtime_retained": True, "automatic_reboot": False}


def manual_session(app, work, report, report_dir):
    manual_work = work / "manual"
    manual_work.mkdir()
    fixture = (ROOT / "diem_thi_mau.csv").read_bytes()
    token = secrets.token_urlsafe(32)
    observation = None
    with cases.service(app, manual_work / "Kho người mới", manual_work / "manual-launch.log") as api:
        template = (ROOT / "manual.html").read_text(encoding="utf-8")
        template = template.replace("__CONFIG__", json.dumps({"app": api.origin, "token": token,
                                                              "build": report["bundles"]["tabular"]["build"]}, ensure_ascii=False).replace("<", "\\u003c"))

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, status, data, content_type):
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/?token=" + token:
                    self.reply(200, template.encode("utf-8"), "text/html; charset=utf-8")
                elif self.path == "/diem_thi_mau.csv?token=" + token:
                    self.reply(200, fixture, "text/csv; charset=utf-8")
                else:
                    self.reply(404, b"Not found", "text/plain")

            def do_POST(self):
                nonlocal observation
                try:
                    if self.path != "/finish" or not secrets.compare_digest(self.headers.get("X-Local-Test", ""), token):
                        self.reply(403, b"Forbidden", "text/plain")
                        return
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 32768:
                        raise ValueError("Invalid request size")
                    observation = validate_manual(json.loads(self.rfile.read(size)))
                    self.reply(200, b'{"saved":true}', "application/json")
                except (ValueError, TypeError, AttributeError) as exc:
                    self.reply(400, str(exc).encode(), "text/plain; charset=utf-8")

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.timeout = 1
            url = f"http://127.0.0.1:{server.server_port}/?token={token}"
            print("\nMANUAL TEST: " + url + "\nUse the form's Finish button to save and clean up. Ctrl+C skips manual observations.", flush=True)
            webbrowser.open(url)
            while observation is None:
                server.handle_request()
    report["manual"] = observation
    (report_dir / "manual.json").write_text(json.dumps(observation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def remove_work(work):
    errors = []
    # TemporaryDirectory ownership is established by mkdtemp in this invocation, not by a user path.
    def retry(function, path, _exc):
        try:
            os.chmod(path, 0o700)
            function(path)
        except OSError as exc:
            errors.append(str(exc))
    for attempt in range(3):
        if not work.exists():
            break
        errors.clear()
        shutil.rmtree(work, onerror=retry)
        if work.exists():
            time.sleep(1)
    return {"test_data_deleted": not work.exists(), "errors": [redact(e, work) for e in errors],
            "kit_payload_removal": "launcher_after_python_exit", "original_download_zip_deleted": False}


def local_readiness(report):
    manual = report.get("manual") or {}
    attempts = [*manual.get("attempts_before_clean_retest", []), manual]
    completed = any(attempt.get("novice") and attempt.get("package_extracted_by_participant")
                    and attempt.get("completed_tasks") == 7 for attempt in attempts)
    installation = manual.get("installation") or {}
    cold = installation.get("cold_start_observed") is True and installation.get("phase") == "ready"
    retested = installation.get("clean_workspace_retests", 0) > 0 and installation.get("first_completed_training_seconds") is not None
    offline = report.get("network", {}).get("operator_confirmation") == "disconnected_before_tests"
    observed_ui = {}
    for attempt in attempts:
        observed_ui.update({name: status for name, status in attempt.get("ui", {}).items() if status != "not_tested"})
    return {"automatic": report.get("automated_status") == "PASSED", "offline_operator_confirmation": offline,
            "novice_seven_tasks_recorded": completed, "cold_client_start_observed": cold,
            "clean_workspace_retest_training_observed": retested,
            "no_unresolved_observed_ui_failure": "fail" not in observed_ui.values(),
            "decision": "review_required; never an automatic issue closure"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--automated-only", action="store_true", help="CI/skip human session; manual remains NOT_TESTED")
    parser.add_argument("--final-local", dest="final_local", action="store_true", default=True,
                        help="Complete Local checks and guided cold-start novice session (default)")
    parser.add_argument("--basic", dest="final_local", action="store_false", help="Legacy four automatic groups only")
    args = parser.parse_args()
    manifest = json.loads((ROOT / "bundle.json").read_text(encoding="utf-8"))
    report_dir = ROOT / "Reports" / (datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3))
    report_dir.mkdir(parents=True)
    work = Path(tempfile.mkdtemp(prefix=".laila-local-test-", dir=ROOT))
    report = {"schema": 2, "scope": "local-acceptance", "commit": manifest["commit"],
              "previous_commit": manifest["previous_commit"], "bundles": manifest["bundles"],
              "started_at": datetime.now(timezone.utc).isoformat(), "platform": platform.platform(),
              "architecture": platform.machine(), "python": platform.python_version(),
              "distribution": network.distribution(), "final_local": args.final_local,
              "source_dirty": manifest["source_dirty"], "automated_only": args.automated_only,
              "runtime_sources": manifest["runtime"],
              "network": {"dependency_install": "offline-no-index-fresh-cache", "physical_disconnect": "not_observed"},
              "cases": [], "manual": None, "status": "NEEDS_MANUAL", "automated_status": "NOT_TESTED",
              "not_covered": ["novice-unless-human-observed", "full-ui-matrix-unless-human-observed", "source-install",
                              "wheel-install", "signed-upgrade-plan-apply-interruption-disk-full", "all-advanced-modalities",
                              "other-browser-device-sessions", "gpu-production", "staging"]}
    report["deferred_by_user"] = ["VPS deployment", "domain", "SMTP", "server staging"]
    if args.final_local:
        report["not_covered"] = ["novice-unless-human-observed", "physical-network-disconnect-unless-observed",
                                 "real-phone-Safari", "external-pretrained-models", "physical-power-loss",
                                 "production-release-key", "gpu-production", "server-staging-deferred"]
    success = False
    prepared = {}
    closure_work = work / "closure"
    closure_work.mkdir()

    def run_case(name, operation, *, requires=()):
        start = time.monotonic()
        item = {"id": name, "status": "FAILED"}
        report["cases"].append(item)
        print("RUN " + name, flush=True)
        try:
            for prerequisite in requires:
                cases.require(any(c["id"] == prerequisite and c["status"] == "PASSED" for c in report["cases"]),
                              "Prerequisite did not pass: " + prerequisite)
            operation(lambda details: item.update(details=json.loads(redact(json.dumps(details, ensure_ascii=False), work))))
            item["status"] = "PASSED"
        except Exception as exc:
            item["error"] = redact(type(exc).__name__ + ": " + str(exc), work)
            (report_dir / (name + "-error.txt")).write_text(redact(traceback.format_exc(), work), encoding="utf-8")
        finally:
            item["seconds"] = round(time.monotonic() - start, 3)
            print(item["status"] + " " + name, flush=True)

    try:
        cases.require(manifest["platform"] == sys.platform and platform.machine().lower() in {"amd64", "x86_64"}, "Wrong OS/architecture")
        minimum = 8 if args.final_local else 5
        cases.require(shutil.disk_usage(ROOT).free >= minimum * 1024**3, f"Need at least {minimum} GiB free on the extracted kit's drive")
        cases.require(not args.final_local or "closure" in manifest, "Extract the new final Local kit, or use --basic with the old kit")
        report["prerequisites"] = windows_crt(work)
        if args.final_local:
            report["network"] = network.observe_start(interactive=not args.automated_only)
        for profile in ("tabular", "analysis", "cpu"):
            case_work = work / profile
            case_work.mkdir()

            def check(emit, profile=profile, case_work=case_work):
                item = manifest["bundles"][profile]
                archive = ROOT / item["path"]
                cases.require(cases.digest(archive) == item["sha256"], "Payload checksum mismatch")
                app = cases.extract(archive, case_work / "LAILA thử ! & (cài mới)")
                prepared[profile] = app
                cases.profile_check(app, case_work, profile, emit)
            run_case(profile, check)
            if args.final_local and profile == "tabular":
                def tools(emit):
                    prepared["runner"] = closure.prepare(ROOT, manifest, closure_work, emit)
                run_case("test-runtime", tools)
                run_case("source-install", lambda emit: closure.source_check(ROOT, manifest, closure_work, prepared["tabular"], emit),
                         requires=("tabular", "test-runtime"))
                run_case("wheel-install", lambda emit: closure.wheel_check(ROOT, manifest, closure_work, prepared["runner"], emit),
                         requires=("test-runtime",))
            if args.final_local and profile == "cpu":
                run_case("cpu-advanced", lambda emit: closure.cpu_advanced(ROOT, manifest, closure_work, prepared["cpu"], report_dir, emit),
                         requires=("cpu", "test-runtime"))
            # Analysis/Torch environments are large; retain only the tabular app needed below.
            if profile != "tabular":
                gather_logs(work, report_dir / "logs")
                cleanup = remove_work(case_work)
                cases.require(cleanup["test_data_deleted"], "Cannot remove completed profile data")
        upgrade_work = work / "upgrade"
        upgrade_work.mkdir()

        def upgrade(emit):
            cases.require(any(c["id"] == "tabular" and c["status"] == "PASSED" for c in report["cases"]), "Tabular prerequisite failed")
            item = manifest["bundles"]["previous"]
            archive = ROOT / item["path"]
            cases.require(cases.digest(archive) == item["sha256"], "Previous payload checksum mismatch")
            previous = cases.extract(archive, upgrade_work / "LAILA bản cũ")
            cases.upgrade_check(previous, prepared["tabular"], upgrade_work, emit)
        run_case("side-by-side-upgrade-rollback", upgrade)
        if args.final_local:
            run_case("signed-cli-upgrade", lambda emit: closure.signed_upgrade(ROOT, manifest, closure_work, prepared["runner"], emit),
                     requires=("test-runtime",))
            run_case("upgrade-faults", lambda emit: closure.faults(ROOT, closure_work, prepared["runner"], report_dir, emit),
                     requires=("test-runtime",))
            run_case("browser-local", lambda emit: closure.browser_checks(ROOT, closure_work, prepared["runner"], emit),
                     requires=("wheel-install",))
        success = all(c["status"] == "PASSED" for c in report["cases"])
        report["automated_status"] = "PASSED" if success else "FAILED"
        if success and not args.automated_only:
            if args.final_local:
                novice.session(ROOT, work, report, report_dir, validate_manual, lambda text: redact(text, work))
            else:
                manual_session(prepared["tabular"], work, report, report_dir)
    except KeyboardInterrupt:
        report["interrupted"] = True
        print("Interrupted; saving report and cleaning disposable data.", flush=True)
    except Exception as exc:
        report["error"] = redact(type(exc).__name__ + ": " + str(exc), work)
        success = False
    finally:
        try:
            if args.final_local:
                report["network"]["after"] = network.snapshot()
                for name in ("upgrade-faults.xml", "cpu-advanced.xml"):
                    path = closure_work / name
                    if path.is_file():
                        value = closure.sanitized_junit(path, lambda text: redact(text, work))
                        (report_dir / name).write_text(value, encoding="utf-8")
            gather_logs(work, report_dir / "logs")
        finally:
            report["cleanup"] = remove_work(work)
            if not report["cleanup"]["test_data_deleted"]:
                success = False
            report["status"] = "NEEDS_MANUAL_REVIEW" if success else "FAILED"
            if args.final_local:
                report["readiness"] = local_readiness(report)
                evidence = report["readiness"]
                if success and all(evidence[name] for name in ("automatic", "offline_operator_confirmation", "novice_seven_tasks_recorded",
                                                             "cold_client_start_observed", "clean_workspace_retest_training_observed")):
                    if evidence["no_unresolved_observed_ui_failure"]:
                        report["status"] = "READY_FOR_REVIEW"
            report["finished_at"] = datetime.now(timezone.utc).isoformat()
            save_report(report_dir, report)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
