"""Test an installed Server ZIP on Linux, with no dependencies beyond stdlib."""

import argparse
import http.cookiejar
import json
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import tempfile
import time
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder.resolve()
    with tempfile.TemporaryDirectory(prefix="laila-server-check-") as tmp:
        log_path = Path(tmp) / "server.log"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("NEUROSTUDIO_", "PYTHONPATH", "VIRTUAL_ENV"))}
        with log_path.open("wb") as log:
            proc = subprocess.Popen(
                ["bash", str(folder / "start-server.sh"), "--port", "0", "--data-dir", str(Path(tmp) / "server data")],
                cwd=tmp, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            )
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                output = log_path.read_text(errors="replace")
                match = re.search(r"Neuro Studio: (http://127\.0\.0\.1:\d+)", output)
                if match:
                    break
                if proc.poll() is not None:
                    raise RuntimeError(output[-2000:])
                time.sleep(.2)
            else:
                raise TimeoutError("Server did not start")
            base = match[1] + "/api/v1/"
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            headers = {}

            def request(path, body=None, *, raw=None, content_type=None):
                payload = raw if raw is not None else json.dumps(body).encode() if body is not None else None
                h = dict(headers)
                if payload is not None:
                    h["Content-Type"] = content_type or "application/json"
                with opener.open(urllib.request.Request(base + path, data=payload, headers=h), timeout=20) as response:
                    return json.load(response)

            for _ in range(100):
                try:
                    session = request("session")
                    break
                except OSError:
                    time.sleep(.1)
            else:
                raise TimeoutError("Server did not become ready")
            assert session["accounts"] is True
            headers["X-NeuroStudio"] = session["token"]
            user = request("auth/register", {"username": "package.demo", "email": "package.demo@example.org", "password": secrets.token_urlsafe(24)})
            headers["X-Neuro-Account"] = user["user"]["id"]
            headers["X-NeuroStudio"] = request("session")["token"]

            def finish(job):
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    detail = request("runs/" + job["id"])
                    if detail["state"] == "COMPLETED":
                        return detail
                    assert detail["state"] not in ("FAILED", "CANCELLED", "INTERRUPTED"), detail.get("error")
                    time.sleep(.2)
                raise TimeoutError("Job did not complete")

            csv = "minutes,target,exercises\n" + "".join(f"{i},{'ready' if i >= 40 else 'practice'},{i % 11}\n" for i in range(80))
            boundary = "laila" + secrets.token_hex(12)
            upload = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="demo.csv"\r\nContent-Type: text/csv\r\n\r\n' + csv + f"\r\n--{boundary}--\r\n").encode()
            imported = finish(request("datasets/import", raw=upload, content_type="multipart/form-data; boundary=" + boundary))
            cfg = request("templates")["iris"]
            cfg["data"].update(dataset_id=imported["result"]["dataset"]["id"], target="target", features=[])
            cfg["classes"] = 2
            project = request("projects", cfg)
            run = finish(request("runs", {"project_id": project["id"], "revision": project["revision"]}))
            assert run["evaluation"]["split"] == "validation"
            finish(request("runs/" + run["id"] + "/evaluate-test", {}))
            saved = request("runs/" + run["id"])
            assert saved["test_evaluation"]["split"] == "test"
            assert finish(request("runs/" + run["id"] + "/inference", {"sample": {"minutes": 70, "exercises": 5}}))["result"]
            manifest = json.loads((folder / "SERVER_MANIFEST.json").read_text())
            assert request("account/diagnostics")["build"]["build_id"] == manifest["build"]["build_id"]
            assert request("projects")[0]["id"] == project["id"]
            print(json.dumps({"result": "PASS", "accounts": True, "csv_rows": 80,
                              "validation_accuracy": run["evaluation"]["accuracy"],
                              "test_accuracy": saved["test_evaluation"]["accuracy"],
                              "prediction": True, "build": manifest["build"]["build_id"]}))
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=10)


if __name__ == "__main__":
    main()
