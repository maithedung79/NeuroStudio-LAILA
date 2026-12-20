"""Real offline Local checks using only the Python standard library."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import http.cookiejar
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import urllib.request
import urllib.error
import uuid
import zipfile


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def extract(archive, destination):
    destination.mkdir()
    with zipfile.ZipFile(archive) as bundle:
        for info in bundle.infolist():
            path = Path(info.filename)
            require(not path.is_absolute() and ".." not in path.parts and "\\" not in info.filename
                    and ":" not in info.filename, "Unsafe ZIP path")
        bundle.extractall(destination)
    if os.name != "nt":
        for path in [destination / "tools/uv", *destination.glob("tools/python/**/bin/python*")]:
            if path.is_file():
                path.chmod(path.stat().st_mode | 0o100)
    return destination


def environment(folder):
    env = {k: v for k, v in os.environ.items() if not k.startswith((
        "NEUROSTUDIO_", "PYTHON", "UV_", "PIP_", "CONDA", "VIRTUAL_ENV"))}
    cache = folder.parent / (folder.name + "-cache")
    cache.mkdir(exist_ok=True)
    env.update(UV_OFFLINE="1", UV_NO_INDEX="1", UV_PYTHON_DOWNLOADS="never", UV_CACHE_DIR=str(cache),
               PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTHONNOUSERSITE="1",
               XDG_DATA_HOME=str(folder.parent / "isolated-user-data"),
               LOCALAPPDATA=str(folder.parent / "isolated-user-data"),
               OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="2", MKL_NUM_THREADS="2")
    return env


def interpreter(folder):
    return folder / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def stop(proc):
    if os.name == "nt":
        if proc.poll() is None:
            subprocess.run([str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/taskkill.exe"),
                            "/PID", str(proc.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                pass
            # The shell may have exited before its children. Always reap the whole group.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        except ProcessLookupError:
            pass
    proc.wait(timeout=30)


class API:
    def __init__(self, origin):
        self.origin = origin
        self.base = origin + "/api/v1/"
        self.headers = {}
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                               urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        session = self.json("session")
        require(session["accounts"] is False, "Local unexpectedly requires accounts")
        self.headers["X-NeuroStudio"] = session["token"]

    def raw(self, path, method="GET", *, data=None, body=None, content_type=None):
        headers = dict(self.headers)
        if data is not None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            content_type = "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(self.base + path, data=body, headers=headers, method=method)
        try:
            with self.http.open(req, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"HTTP {exc.code} {path}: " + exc.read(1500).decode("utf-8", errors="replace")) from exc

    def json(self, path, method="GET", **kwargs):
        return json.loads(self.raw(path, method, **kwargs))

    def job(self, path, **kwargs):
        job = self.json(path, "POST", **kwargs)
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            detail = self.json("runs/" + job["id"])
            if detail["state"] == "COMPLETED":
                return detail
            require(detail["state"] not in {"FAILED", "CANCELLED", "INTERRUPTED"},
                    "Job failed: " + str(detail.get("error")))
            time.sleep(0.25)
        raise TimeoutError("Job exceeded 180 seconds")

    def train(self, project):
        return self.job("runs", data={"project_id": project["id"], "revision": project["revision"]})


@contextmanager
def service(folder, data, log, *, kind="offline", expected_build=None, extra_env=None, cancel=None):
    if kind == "wheel":
        command = [str(interpreter(folder)), "-I", "-B", "-X", "utf8", "-m", "neurostudio.launcher", "--local"]
    else:
        name = "Start LAILA Client.cmd" if kind == "offline" else "Start LAILA Local.cmd"
        shell_name = "Start LAILA Client.sh" if kind == "offline" else "start-local.sh"
        command = (["cmd.exe", "/d", "/c", "call", name] if os.name == "nt" else ["bash", shell_name])
    if os.name == "nt":
        # Job Object closes on wrapper death, including unexpected launcher exit.
        command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--owned-launch", *command]
    env = environment(folder)
    if extra_env:
        env.update(extra_env)
    if kind == "wheel":
        env["NEUROSTUDIO_ENGINE_PYTHON"] = str(interpreter(folder))
    with log.open("wb") as output:
        proc = subprocess.Popen([*command, "--no-browser", "--port", "0", "--data-dir", str(data)],
                                cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                stdout=output, stderr=subprocess.STDOUT, start_new_session=os.name != "nt")
    try:
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            if cancel is not None and cancel.is_set():
                raise InterruptedError("Startup cancelled by the observer")
            match = re.search(rb"Neuro Studio: (http://127\.0\.0\.1:\d+)", log.read_bytes())
            if match:
                api = API(match[1].decode("ascii"))
                status = api.json("system/status")
                require(status["engine_ready"] and status["worker_mode"] == "process", "Engine not ready")
                require(Path(status["data_directory"]).samefile(data), "Wrong workspace")
                require(Path(status["engine_python"]).parent.parent.samefile(folder / ".venv"), "Reused another app's environment")
                if expected_build is None:
                    manifest = json.loads((folder / "OFFLINE_MANIFEST.json").read_text(encoding="utf-8"))
                    build = manifest["build"]
                else:
                    build = expected_build
                require(status["build"]["build_id"] == build["build_id"], "Wrong Build ID")
                yield api
                return
            if proc.poll() is not None:
                raise RuntimeError("Launcher exited before ready; see launch log")
            time.sleep(0.25)
        raise TimeoutError("Launcher exceeded 600 seconds; see launch log")
    finally:
        stop(proc)


def csv_pair(api):
    # Target deliberately second, UTF-8 BOM, two missing feature values.
    rows = "x,kết_quả,bài_tập\n" + "".join(
        f"{i},{'đạt' if i % 2 else 'chưa'},{'' if i in (4, 8) else i % 7}\n" for i in range(60))
    boundary = "laila-" + uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="sample.csv"\r\n'
            'Content-Type: text/csv\r\n\r\n').encode() + rows.encode("utf-8-sig") + f"\r\n--{boundary}--\r\n".encode()
    imported = api.job("datasets/import", body=body, content_type="multipart/form-data; boundary=" + boundary)
    config = api.json("templates")["iris"]
    config["name"] = "CSV nghiệm thu — dữ liệu giả"
    config["data"].update(dataset_id=imported["result"]["dataset"]["id"], target="kết_quả", features=[])
    config["classes"] = 2
    project = api.json("projects", "POST", data=config)
    first = api.train(project)
    model = next(graph for graph in config["graphs"] if graph["kind"] == "model")
    estimator = next(node for node in model["nodes"] if node["type"] == "LogisticRegression")
    estimator["params"]["C"] = 0.25
    project = api.json("projects/" + project["id"], "PUT", data={"revision": project["revision"], "project": config})
    second = api.train(project)
    for run in (first, second):
        require(run["evaluation"]["split"] == "validation", "Wrong evaluation split")
        require(run["manifest"]["dataset_hash"] == hashlib.sha256(rows.encode("utf-8-sig")).hexdigest(), "Wrong CSV")
    require(first["manifest"]["split_hash"] == second["manifest"]["split_hash"], "Comparison uses different split")
    return project, [first, second]


def profile_check(folder, work, profile, emit, *, serve=None):
    serve = serve or service
    data = work / "Kho dữ liệu mới"
    start = time.monotonic()
    with serve(folder, data, work / "first-launch.log") as api:
        boot = round(time.monotonic() - start, 3)
        project = api.json("projects", "POST", data=api.json("templates")["iris"])
        iris = api.train(project)
        require(iris["evaluation"]["split"] == "validation", "Iris did not use validation")
        csv, runs = csv_pair(api)
        inference = api.job("runs/" + runs[-1]["id"] + "/inference", data={"sample": {"x": 45, "bài_tập": 7}})
        require(len(inference["result"]) == 1, "Prediction missing")
        require(abs(sum(inference["result"][0]["scores"]) - 1) < 1e-5, "Invalid probabilities")
        api.job("runs/" + runs[-1]["id"] + "/export")
        raw = api.raw("runs/" + runs[-1]["id"] + "/download")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            require({"train.py", "evaluate.py", "inference.py"} <= set(archive.namelist()), "Python export incomplete")
            require(not any(name.endswith(".csv") for name in archive.namelist()), "Export includes dataset")
        export_zip = work / "export.zip"
        export_zip.write_bytes(raw)
        export = extract(export_zip, work / "Python xuất")
        env = environment(folder)
        env.pop("PYTHONPATH", None)
        output = subprocess.check_output([str(interpreter(folder)), "-E", "inference.py"], cwd=export, env=env, timeout=120)
        require(len(json.loads(output)[0]["scores"]) == 2, "Standalone inference failed")
        backup = api.job("system/backup")
        path = "system/backups/" + backup["id"]
        raw = api.raw(path + "/download")
        require(hashlib.sha256(raw).hexdigest() == backup["result"]["sha256"], "Backup checksum mismatch")
        restored = Path(api.job(path + "/restore")["result"]["directory"])
        require(restored.parent == data.parent and restored != data, "Restore overwrote source")
        projects = api.json("projects")
    with serve(folder, data, work / "restart.log") as api:
        require(api.json("projects") == projects, "Restart changed projects")
        for run in [iris, *runs]:
            require(api.json("runs/" + run["id"])["evaluation"] == run["evaluation"], "Restart lost evaluation")
    with serve(folder, restored, work / "restored-launch.log") as api:
        require(api.json("projects") == projects, "Restore changed projects")
        for run in runs:
            require(api.json("runs/" + run["id"])["evaluation"] == run["evaluation"], "Restore lost evaluation")
        again = api.train(csv)
        require(again["manifest"]["dataset_hash"] == runs[-1]["manifest"]["dataset_hash"], "Restore changed dataset")
        require(again["evaluation"] == runs[-1]["evaluation"], "Restored training not reproducible")
    if profile in {"analysis", "cpu"}:
        code = ("import umap,numpy as np;x=np.random.default_rng(1).normal(size=(30,4));"
                "y=umap.UMAP(n_neighbors=3,random_state=1).fit_transform(x);assert y.shape==(30,2)"
                if profile == "analysis" else
                "import torch;torch.set_num_threads(2);assert '+cpu' in torch.__version__ or not torch.cuda.is_available();"
                "m=torch.nn.Linear(4,2);o=torch.optim.SGD(m.parameters(),lr=.1);"
                "x=torch.ones(8,4);loss=m(x).square().mean();loss.backward();o.step();"
                "assert torch.isfinite(loss);print(torch.__version__)")
        with (work / "profile-import.log").open("wb") as out:
            subprocess.run([str(interpreter(folder)), "-I", "-B", "-X", "utf8", "-c", code], env=environment(folder),
                           stdout=out, stderr=subprocess.STDOUT, check=True, timeout=600)
    emit({"startup_seconds": boot, "training_runs": 4, "csv_rows": 60,
          "checks": ["fresh-offline-install", "build-identity", "iris", "csv-target-second-missing-values",
                     "same-split-two-revisions", "prediction", "standalone-python-export", "offline-restart",
                     "backup-sha256", "restore-new-workspace", "restored-retrain"], "profile": profile})


def maintenance(folder, *args):
    env = environment(folder)
    env["PYTHONPATH"] = str(folder / "app")
    raw = subprocess.check_output([str(interpreter(folder)), "-B", "-X", "utf8", "-m", "neurostudio.maintenance",
                                   *map(str, args)], env=env, timeout=180)
    return json.loads(raw)


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): digest(p) for p in folder.rglob("*") if p.is_file()}


def upgrade_check(previous, candidate, work, emit):
    source = work / "Kho cũ giữ nguyên"
    with service(previous, source, work / "previous-launch.log") as api:
        project, runs = csv_pair(api)
        versions = api.json("projects/" + project["id"] + "/versions")
        require(len(versions) == 2, "Expected two previous revisions")
        api.json("learning/data", "PUT", data={"completed": True, "quiz_answer": 0})
        progress = api.json("learning")
    archive = work / "Trước nâng cấp.zip"
    backup = maintenance(previous, "backup", "--data-dir", source, "--output", archive)
    checksum = digest(archive)
    require(backup["sha256"] == checksum, "Previous backup checksum mismatch")
    original = snapshot(source)
    for label, app in (("Nâng cấp", candidate), ("Quay lui", previous)):
        target = work / label
        maintenance(app, "restore", "--archive", archive, "--destination", target, "--sha256", checksum)
        with service(app, target, work / (label + ".log")) as api:
            require(api.json("projects") == [project], "Upgrade changed projects")
            require(api.json("projects/" + project["id"] + "/versions") == versions, "Upgrade lost revisions")
            require(api.json("learning") == progress, "Upgrade lost lessons")
            for run in runs:
                require(api.json("runs/" + run["id"])["evaluation"] == run["evaluation"], "Upgrade changed history")
            again = api.train(project)
            require(again["manifest"]["dataset_hash"] == runs[-1]["manifest"]["dataset_hash"], "Upgrade changed CSV")
            require(again["evaluation"] == runs[-1]["evaluation"], "Upgrade retraining changed result")
        require(snapshot(source) == original and digest(archive) == checksum, "Original data or backup changed")
    emit({"checks": ["two-real-builds", "separate-environments", "previous-two-csv-revisions",
                     "verified-backup", "upgrade-restored-copy", "history-lessons-retrain", "rollback-old-app",
                     "original-unchanged"], "baseline_profile": "tabular", "candidate_profile": "tabular"})


if __name__ == "__main__" and sys.argv[1:2] == ["--owned-launch"]:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from winjob import bind_worker
    bind_worker()
    raise SystemExit(subprocess.call(sys.argv[2:]))
