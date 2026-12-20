"""Guided human session on an uninitialized, participant-extracted Client ZIP."""
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import secrets
import shutil
import subprocess
import threading
import time
import webbrowser

import cases


def session(root, work, report, report_dir, validate, redact):
    area = work / "novice"
    area.mkdir()
    media = area / "participant"
    media.mkdir()
    archive = root / report["bundles"]["tabular"]["path"]
    cases.require(cases.digest(archive) == report["bundles"]["tabular"]["sha256"], "Novice package checksum mismatch")
    shutil.copyfile(archive, media / "LAILA-Client.zip")
    app = media / "LAILA-Client"
    token = secrets.token_urlsafe(32)
    start_requested, reset_requested, cancelled, finished = threading.Event(), threading.Event(), threading.Event(), threading.Event()
    state = {"phase": "waiting_for_participant", "app": None, "error": None,
             "cold_start_observed": False, "startup_seconds": None,
             "first_completed_training_seconds": None, "clean_workspace_retests": 0}
    observations = None
    attempts = []
    entered = False
    context = None
    api = None
    opened_at = time.monotonic()
    training_clock = opened_at
    training_since = time.time()
    fixture = (root / "diem_thi_mau.csv").read_bytes()
    template = (root / "novice.html").read_text(encoding="utf-8").replace("__CONFIG__", json.dumps({
        "app": None, "token": token, "package_directory": str(media),
        "expected_installation": str(app), "build": report["bundles"]["tabular"]["build"],
        "offline_confirmation": report.get("network", {}).get("operator_confirmation")},
        ensure_ascii=False).replace("<", "\\u003c"))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, code, value, kind="application/json; charset=utf-8"):
            body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/?token=" + token:
                self.reply(200, template.encode("utf-8"), "text/html; charset=utf-8")
            elif self.path == "/diem_thi_mau.csv?token=" + token:
                self.reply(200, fixture, "text/csv; charset=utf-8")
            elif self.path == "/state?token=" + token:
                self.reply(200, dict(state))
            else:
                self.reply(404, {"error": "Not found"})

        def do_POST(self):
            nonlocal observations
            if not secrets.compare_digest(self.headers.get("X-Local-Test", ""), token):
                self.reply(403, {"error": "Forbidden"})
                return
            try:
                if self.path == "/open-folder":
                    # Fixed owned test directory only. No client-supplied path or command.
                    if os.name == "nt":
                        os.startfile(media)
                    else:
                        subprocess.Popen(["xdg-open", str(media)], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    self.reply(200, {"opened": True})
                    return
                if self.path == "/start":
                    if state["phase"] not in {"waiting_for_participant", "startup_error"}:
                        self.reply(409, {"error": "Already starting or running"})
                        return
                    if not (app / "OFFLINE_MANIFEST.json").is_file():
                        self.reply(400, {"error": "Extract LAILA-Client.zip into the LAILA-Client folder first"})
                        return
                    if (app / ".venv").exists():
                        self.reply(400, {"error": "T1 needs a fresh extraction without .venv; remove only this test extraction and extract again"})
                        return
                    state.update(phase="starting", error=None, cold_start_observed=True)
                    start_requested.set()
                    self.reply(202, {"starting": True})
                    return
                if self.path not in {"/finish", "/reset"}:
                    self.reply(404, {"error": "Not found"})
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 32768:
                    raise ValueError("Invalid observation size")
                value = json.loads(self.rfile.read(length))
                result = validate(value)
                for row in result["tasks"].values():
                    if row["outcome"] != "not_tested" and row["seconds"] <= 0:
                        raise ValueError("Record elapsed seconds for each attempted task")
                result.update(setup="participant-extracted-package; user-started-cold-Client-launcher",
                              package_extracted_by_participant=value.get("package_extracted_by_participant") is True,
                              installation=dict(state), elapsed_session_seconds=round(time.monotonic() - opened_at, 3))
                if self.path == "/reset":
                    if not entered or state["phase"] != "ready":
                        raise ValueError("Start the Client before requesting a clean-workspace retest")
                    attempts.append(result)
                    # Keep submitted observations if Ctrl+C interrupts the clean retest.
                    report["manual"] = {**result, "attempts_before_clean_retest": list(attempts[:-1]),
                                        "recorded_at": datetime.now(timezone.utc).isoformat()}
                    (report_dir / "manual.json").write_text(json.dumps(report["manual"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    state["phase"] = "resetting"
                    reset_requested.set()
                    self.reply(202, {"resetting": True})
                    return
                observations = result
                cancelled.set()
                self.reply(200, {"saved": True})
                finished.set()
            except (ValueError, TypeError, AttributeError, OSError) as exc:
                self.reply(400, {"error": redact(str(exc))})

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}/?token={token}"
        print("\nNOVICE TEST: " + url + "\nThe participant extracts the Client ZIP before starting T1. Finish in the form to save and clean up.", flush=True)
        try:
            webbrowser.open(url)
            while not finished.wait(0.5):
                if reset_requested.is_set():
                    reset_requested.clear()
                    context.__exit__(None, None, None)
                    entered, api = False, None
                    state["clean_workspace_retests"] += 1
                    state["first_completed_training_seconds"] = None
                    training_clock = time.monotonic()
                    training_since = time.time()
                    start_requested.set()
                if start_requested.is_set() and not entered:
                    start_requested.clear()
                    began = time.monotonic()
                    generation = state["clean_workspace_retests"]
                    context = cases.service(app, area / f"Kho người mới {generation + 1}", area / f"novice-{generation + 1}-launch.log", cancel=cancelled)
                    try:
                        api = context.__enter__()
                        entered = True
                        state.update(phase="ready", app=api.origin, startup_seconds=round(time.monotonic() - began, 3))
                    except Exception as exc:
                        context = None
                        state.update(phase="startup_error", error=redact(type(exc).__name__ + ": " + str(exc)))
                if api is not None and state["first_completed_training_seconds"] is None:
                    try:
                        runs = api.json("runs")
                        if any(run.get("kind") == "train" and run.get("state") == "COMPLETED"
                               and isinstance(run.get("created"), (int, float)) and run["created"] >= training_since
                               for run in runs):
                            state["first_completed_training_seconds"] = round(time.monotonic() - training_clock, 3)
                    except Exception:
                        pass  # A transient read must not turn a human observation into a pass or abort the session.
        finally:
            cancelled.set()
            if entered:
                context.__exit__(None, None, None)
            server.shutdown()
            thread.join(timeout=5)
    if observations is not None:
        observations["installation"] = dict(state)
        observations["attempts_before_clean_retest"] = attempts
        observations["recorded_at"] = datetime.now(timezone.utc).isoformat()
        report["manual"] = observations
        (report_dir / "manual.json").write_text(json.dumps(observations, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
