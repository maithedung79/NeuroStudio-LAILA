"""Multi-account load rehearsal and fault-injection drills (broker outage, disk full, rollback) (#99).

Uses loopback HTTP, synthetic datasets, in-memory mailbox, and temporary directories only.
Never opens public sockets, sends real emails, or grants Docker access to web processes.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import errno
import hashlib
from importlib.metadata import Distribution
import io
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen
import zipfile

from fastapi.testclient import TestClient
import httpx

import neurostudio
from neurostudio import broker_client, operations
from neurostudio.api import create_app
from neurostudio.auth.mailer import Mailer
from neurostudio.backup import backup_workspace, restore_workspace
from neurostudio.core.templates import template
from neurostudio.maintenance import snapshot
from neurostudio.storage import Store
from neurostudio.supervisor import Supervisor
from neurostudio.util import file_hash

API = "/api/v1"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(pct / 100.0 * len(ordered)) - 1))
    return ordered[idx]


def _synthetic_csv(rows: int = 36) -> bytes:
    lines = ["f1,f2,target"]
    for i in range(rows):
        lines.append(f"{i * 0.5:.2f},{(i % 5) * 1.3:.2f},{'c0' if i % 2 == 0 else 'c1'}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _wait_job(client: httpx.Client, job_id: str, timeout_s: float = 90.0) -> dict:
    deadline = time.monotonic() + timeout_s
    while True:
        res = client.get(f"{API}/runs/{job_id}")
        assert res.status_code == 200, res.text
        data = res.json()
        if data["state"] == "COMPLETED":
            return data
        if data["state"] in {"FAILED", "CANCELLED", "INTERRUPTED"}:
            raise AssertionError(f"Job {job_id} ended in {data['state']}: {data.get('error')}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Job {job_id} timed out")
        time.sleep(0.08)


def _account_session_worker(base_url: str, index: int, iterations: int) -> dict:
    username = f"loaduser{index}"
    save_latencies_ms: list[float] = []
    http_5xx = 0
    sse_events = 0

    with httpx.Client(base_url=base_url, timeout=60.0) as client:
        sess = client.get(f"{API}/session")
        if sess.status_code >= 500:
            http_5xx += 1
        assert sess.status_code == 200
        client.headers["X-NeuroStudio"] = sess.json()["token"]

        reg = client.post(
            f"{API}/auth/register",
            json={
                "username": username,
                "email": f"{username}@example.org",
                "password": f"rehearsal-pass-{index}",
            },
        )
        assert reg.status_code == 201, reg.text
        client.headers["X-Neuro-Account"] = reg.json()["user"]["id"]

        # 1. Create and repeatedly save a project while measuring save latency.
        proj_body = template("iris").model_dump()
        created = client.post(f"{API}/projects", json=proj_body)
        if created.status_code >= 500:
            http_5xx += 1
        assert created.status_code == 200, created.text
        proj = created.json()
        for step in range(iterations):
            updated_body = dict(proj["project"], name=f"Rehearsal {index}-{step}")
            t0 = time.perf_counter()
            put = client.put(
                f"{API}/projects/{proj['id']}",
                json={"revision": proj["revision"], "project": updated_body},
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if put.status_code >= 500:
                http_5xx += 1
            assert put.status_code == 200, put.text
            save_latencies_ms.append(elapsed_ms)
            proj = put.json()

        # 2. Import synthetic CSV.
        imp = client.post(
            f"{API}/datasets/import",
            files={"file": (f"synthetic_{index}.csv", _synthetic_csv())},
        )
        assert imp.status_code == 200, imp.text
        imp_done = _wait_job(client, imp.json()["id"])
        ds_id = imp_done["result"]["dataset"]["id"]

        # 3. Create CSV classification project + train + follow SSE stream.
        csv_proj_body = template("iris_rf").model_dump()
        csv_proj_body["name"] = f"CSV Train {index}"
        csv_proj_body["classes"] = 2
        csv_proj_body["data"]["dataset_id"] = ds_id
        csv_proj_body["data"]["target"] = "target"
        csv_proj = client.post(f"{API}/projects", json=csv_proj_body).json()

        run_req = client.post(
            f"{API}/runs",
            json={"project_id": csv_proj["id"], "revision": csv_proj["revision"]},
        )
        assert run_req.status_code == 200, run_req.text
        run_id = run_req.json()["id"]

        with client.stream("GET", f"{API}/runs/{run_id}/events?stream=true") as stream:
            assert stream.status_code == 200
            for line in stream.iter_lines():
                if line.startswith("data: "):
                    sse_events += 1

        run_done = _wait_job(client, run_id)
        wait_seconds = 0.0
        if run_done.get("started_at") is not None:
            wait_seconds = max(0.0, float(run_done["started_at"]) - float(run_done["created"]))

        # 4. Export account configuration ZIP and validate structure.
        exp = client.get(f"{API}/account/export")
        if exp.status_code >= 500:
            http_5xx += 1
        assert exp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(exp.content)) as zf:
            names = set(zf.namelist())
            assert "manifest.json" in names and "progress.json" in names
            assert len([n for n in names if n.startswith("projects/")]) == 2

    return {
        "username": username,
        "save_latencies_ms": save_latencies_ms,
        "queue_wait_seconds": wait_seconds,
        "compute_seconds": float(run_done.get("compute_seconds") or 0.0),
        "sse_events": sse_events,
        "http_5xx": http_5xx,
    }


def run_load_rehearsal(
    *,
    python_exe: str = sys.executable,
    accounts: int = 4,
    iterations: int = 3,
) -> dict:
    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    with TemporaryDirectory(prefix="laila-load-", ignore_cleanup_errors=True) as root:
        env = {k: v for k, v in os.environ.items() if not k.startswith("NEUROSTUDIO_")}
        log_path = Path(root) / "uvicorn.log"
        log_file = log_path.open("wb")
        server = subprocess.Popen(
            [
                os.path.abspath(python_exe),
                "-I",
                "-c",
                "import sys, uvicorn; from neurostudio.api import create_app; "
                "uvicorn.run(create_app(sys.argv[1], accounts=True, engine_python=sys.executable), "
                "host='127.0.0.1', port=int(sys.argv[2]), log_level='warning')",
                root,
                str(port),
            ],
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 45
            while True:
                if server.poll() is not None or time.monotonic() > deadline:
                    log_file.flush()
                    raise RuntimeError(
                        "Load rehearsal server failed to start: "
                        + log_path.read_text(encoding="utf-8", errors="replace")[-1000:]
                    )
                try:
                    with urlopen(f"{url}/api/v1/session", timeout=2) as resp:
                        resp.read()
                        break
                except URLError:
                    time.sleep(0.1)

            wall_start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=accounts) as pool:
                futures = [
                    pool.submit(_account_session_worker, url, i + 1, iterations)
                    for i in range(accounts)
                ]
                results = [f.result() for f in futures]
            wall_seconds = time.perf_counter() - wall_start
        finally:
            server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            log_file.close()

    saves = [lat for r in results for lat in r["save_latencies_ms"]]
    waits = [r["queue_wait_seconds"] for r in results]
    total_5xx = sum(r["http_5xx"] for r in results)
    assert total_5xx == 0
    return {
        "accounts": accounts,
        "iterations_per_account": iterations,
        "total_saves": len(saves),
        "save_latency_ms_p50": round(_percentile(saves, 50), 2),
        "save_latency_ms_p95": round(_percentile(saves, 95), 2),
        "save_latency_ms_max": round(max(saves), 2),
        "queue_wait_seconds_p50": round(_percentile(waits, 50), 3),
        "queue_wait_seconds_p95": round(_percentile(waits, 95), 3),
        "queue_wait_seconds_max": round(max(waits), 3),
        "total_sse_events": sum(r["sse_events"] for r in results),
        "http_5xx": total_5xx,
        "wall_seconds": round(wall_seconds, 2),
    }


def _register_verified(client: TestClient, secrets_box: list[str], username: str) -> str:
    sess = client.get(API + "/session")
    assert sess.status_code == 200
    client.headers["X-NeuroStudio"] = sess.json()["token"]
    password = f"rehearsal-auth-{username}"
    assert (
        client.post(
            API + "/auth/register",
            json={"username": username, "email": f"{username}@example.org", "password": password},
        ).status_code
        == 201
    )
    assert (
        client.post(
            API + "/auth/verify-email",
            json={"token": secrets_box.pop(), "password": password},
        ).status_code
        == 200
    )
    login = client.post(
        API + "/auth/login",
        json={"identifier": username, "password": password},
    )
    assert login.status_code == 200
    uid = login.json()["user"]["id"]
    client.headers["X-Neuro-Account"] = uid
    return uid


def run_broker_outage_rehearsal(base_dir: Path) -> dict:
    secrets_box: list[str] = []

    class MemoryInbox:
        def send(self, email, purpose, link, minutes):
            secrets_box.append(urlsplit(link).fragment.split("=")[1])

    broker_ok = [True]
    host_spawn_attempts: list = []

    def forbid_host_popen(*args, **kwargs):
        host_spawn_attempts.append(args)
        raise AssertionError("HOST_ML_FALLBACK_FORBIDDEN")

    data_root = base_dir / "broker_outage_ws"
    sock = base_dir / "broker.sock"
    origin = "https://studio.example.org"

    with ExitStack() as stack:
        stack.enter_context(patch.object(operations, "sys", SimpleNamespace(platform="linux")))
        stack.enter_context(patch.object(operations.os, "geteuid", lambda: 1000, create=True))
        stack.enter_context(patch.object(operations, "docker_access", lambda: False))
        stack.enter_context(patch.object(Mailer, "configured", lambda: MemoryInbox()))
        stack.enter_context(patch.object(broker_client, "available", lambda _: broker_ok[0]))
        stack.enter_context(patch.object(subprocess, "Popen", forbid_host_popen))

        app = create_app(
            data_root,
            accounts=True,
            production=True,
            worker_socket=sock,
            trusted_origin=origin,
        )
        with TestClient(app, base_url=origin) as client:
            _register_verified(client, secrets_box, "outageuser")
            assert client.get("/health/ready").status_code == 200
            created = client.post(API + "/projects", json=template("iris").model_dump()).json()

            # Simulate broker dropping mid-operation.
            broker_ok[0] = False
            assert client.get("/health/live").status_code == 200
            assert client.get("/health/ready").status_code == 503
            assert client.get(API + "/projects").status_code == 200
            saved = client.put(
                f"{API}/projects/{created['id']}",
                json={
                    "revision": created["revision"],
                    "project": dict(created["project"], name="Saved While Outage"),
                },
            )
            assert saved.status_code == 200 and saved.json()["revision"] == 2

            for path, kw in (
                (API + "/datasets/iris/profile", {"json": {}}),
                (API + "/runs", {"json": {"project_id": created["id"], "revision": 2}}),
                (API + "/datasets/import", {"files": {"file": ("x.csv", b"a,b\n1,2\n")}}),
            ):
                resp = client.post(path, **kw)
                assert resp.status_code == 503, f"{path} returned {resp.status_code}"
                assert resp.json()["code"] == "WORKER_UNAVAILABLE"

            if (data_root / "datasets").exists():
                assert not list((data_root / "datasets").iterdir())

            # Restore broker socket availability.
            broker_ok[0] = True
            assert client.get("/health/ready").status_code == 200
            with patch.object(broker_client, "execute", return_value=("COMPLETED", None)):
                prof_ok = client.post(API + "/datasets/iris/profile", json={})
                assert prof_ok.status_code == 200
                prof_id = prof_ok.json()["id"]
                deadline = time.monotonic() + 10
                while True:
                    st = client.get(f"{API}/runs/{prof_id}").json()
                    if st["state"] == "COMPLETED":
                        break
                    assert st["state"] != "FAILED", st.get("error")
                    assert time.monotonic() < deadline
                    time.sleep(0.05)

        # Also verify a job queued prior to an outage waits and claims cleanly once the broker returns.
        sup = Supervisor(app.state.store, worker_socket=sock, require_service=True)
        ws = app.state.store.for_owner(client.headers["X-Neuro-Account"])
        with patch.object(sup, "worker_available", lambda: True):
            queued = sup.submit(ws, "profile", {"dataset": ws.dataset("iris")})
            sup.ready(queued["id"])
        with patch.object(sup, "worker_available", lambda: False):
            assert sup.claim_next() is None
        with patch.object(sup, "worker_available", lambda: True):
            claimed = sup.claim_next()
            assert claimed is not None and claimed["id"] == queued["id"]

    assert not host_spawn_attempts
    return {
        "outage_project_read_save": "200 OK",
        "outage_compute_reject": "503 WORKER_UNAVAILABLE",
        "host_ml_fallback_calls": len(host_spawn_attempts),
        "recovered_ready_status": 200,
    }


def _read_project_versions(client: TestClient, project_id: str) -> tuple[list[int], dict[int, dict]]:
    """Fetch version listing and full payload for every stored revision via API."""
    list_res = client.get(f"{API}/projects/{project_id}/versions")
    assert list_res.status_code == 200, list_res.text
    revisions = sorted(int(entry["revision"]) for entry in list_res.json())
    details: dict[int, dict] = {}
    for rev in revisions:
        ver_res = client.get(f"{API}/projects/{project_id}/versions/{rev}")
        assert ver_res.status_code == 200, f"Missing revision {rev}: {ver_res.status_code} {ver_res.text}"
        details[rev] = ver_res.json()["project"]
    return revisions, details


def verify_rolled_back_workspace(
    rolled_back: Path,
    *,
    owner_id: str,
    project_id: str,
    expected_revisions: list[int],
    expected_versions: dict[int, dict],
    lesson_id: str,
    correct_choice: int,
    old_cookie: str | None,
    python_exe: str | None = None,
) -> list[int]:
    """Verify rolled-back workspace sessions, project head, every version payload, and learning progress."""
    if python_exe is not None:
        payload = json.dumps(
            {
                "rolled_back": str(rolled_back),
                "owner_id": owner_id,
                "project_id": project_id,
                "expected_revisions": expected_revisions,
                "expected_versions": {str(k): v for k, v in expected_versions.items()},
                "lesson_id": lesson_id,
                "correct_choice": correct_choice,
                "old_cookie": old_cookie,
            }
        )
        probe = r"""
import json, sys
from pathlib import Path
from fastapi.testclient import TestClient
from neurostudio.api import create_app

cfg = json.loads(sys.argv[1])
API = "/api/v1"
app = create_app(Path(cfg["rolled_back"]), accounts=True, start_worker=False)
with TestClient(app, base_url="http://localhost") as client:
    client.headers["X-NeuroStudio"] = client.get(API + "/session").json()["token"]
    if cfg["old_cookie"]:
        client.cookies.set("neuro_auth", cfg["old_cookie"], domain="localhost.local", path="/")
    assert client.get(API + "/auth/me").status_code == 401
    login = client.post(
        API + "/auth/login",
        json={"identifier": "rb_alice", "password": "rollback-pass-1"},
    )
    assert login.status_code == 200, login.text
    client.headers["X-Neuro-Account"] = cfg["owner_id"]
    projs = client.get(API + "/projects").json()
    expected_revs = cfg["expected_revisions"]
    latest_rev = expected_revs[-1]
    assert len(projs) == 1 and projs[0]["id"] == cfg["project_id"], projs
    assert projs[0]["revision"] == latest_rev, projs
    assert projs[0]["project"] == cfg["expected_versions"][str(latest_rev)]
    ver_list_res = client.get(f"{API}/projects/{cfg['project_id']}/versions")
    assert ver_list_res.status_code == 200, ver_list_res.text
    actual_revs = sorted(int(v["revision"]) for v in ver_list_res.json())
    assert actual_revs == expected_revs, (actual_revs, expected_revs)
    for rev in expected_revs:
        ver_res = client.get(f"{API}/projects/{cfg['project_id']}/versions/{rev}")
        assert ver_res.status_code == 200, (rev, ver_res.status_code, ver_res.text)
        assert ver_res.json()["project"] == cfg["expected_versions"][str(rev)]
    assert client.get(API + "/learning").json()[cfg["lesson_id"]] == {
        "completed": True,
        "quiz_answer": cfg["correct_choice"],
    }
    print(json.dumps({"verified_revisions": actual_revs}))
"""
        env = {k: v for k, v in os.environ.items() if not k.startswith("NEUROSTUDIO_")}
        proc = subprocess.run(
            [python_exe, "-I", "-X", "utf8", "-c", probe, payload],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        assert proc.returncode == 0, f"Rollback verification failed in {python_exe}:\n{proc.stderr}\n{proc.stdout}"
        return json.loads(proc.stdout.strip().splitlines()[-1])["verified_revisions"]

    with TestClient(
        create_app(rolled_back, accounts=True, start_worker=False),
        base_url="http://localhost",
    ) as rb_client:
        rb_client.headers["X-NeuroStudio"] = rb_client.get(API + "/session").json()["token"]
        if old_cookie:
            rb_client.cookies.set("neuro_auth", old_cookie, domain="localhost.local", path="/")
        assert rb_client.get(API + "/auth/me").status_code == 401
        assert (
            rb_client.post(
                API + "/auth/login",
                json={"identifier": "rb_alice", "password": "rollback-pass-1"},
            ).status_code
            == 200
        )
        rb_client.headers["X-Neuro-Account"] = owner_id
        projs = rb_client.get(API + "/projects").json()
        latest_rev = expected_revisions[-1]
        assert len(projs) == 1 and projs[0]["id"] == project_id, projs
        assert projs[0]["revision"] == latest_rev, projs
        assert projs[0]["project"] == expected_versions[latest_rev]
        restored_revisions, restored_details = _read_project_versions(rb_client, project_id)
        assert restored_revisions == expected_revisions, (restored_revisions, expected_revisions)
        for rev in expected_revisions:
            assert restored_details[rev] == expected_versions[rev], f"Mismatch on revision {rev}"
        assert rb_client.get(API + "/learning").json()[lesson_id] == {
            "completed": True,
            "quiz_answer": correct_choice,
        }
        return restored_revisions


def _seed_pre_upgrade_in_subprocess(live: Path, python_exe: str) -> dict:
    seed_code = r"""
import json, sys
from pathlib import Path
from fastapi.testclient import TestClient
import neurostudio
from neurostudio.api import create_app
from neurostudio.core.templates import template

live = Path(sys.argv[1])
API = "/api/v1"
app = create_app(live, accounts=True, start_worker=False)
with TestClient(app, base_url="http://localhost") as client:
    client.headers["X-NeuroStudio"] = client.get(API + "/session").json()["token"]
    u1 = client.post(
        API + "/auth/register",
        json={"username": "rb_alice", "email": "rb_alice@example.org", "password": "rollback-pass-1"},
    ).json()["user"]["id"]
    client.headers["X-Neuro-Account"] = u1
    p1 = client.post(API + "/projects", json=template("iris").model_dump()).json()
    lesson = client.get(f"{API}/curriculum").json()["lessons"][0]
    lesson_id, correct_choice = lesson["id"], lesson["correct"]
    p1 = client.put(
        f"{API}/projects/{p1['id']}",
        json={"revision": p1["revision"], "project": dict(p1["project"], name="Pre-Upgrade Rev2")},
    ).json()
    prog = client.put(
        f"{API}/learning/{lesson_id}",
        json={"completed": True, "quiz_answer": correct_choice},
    )
    assert prog.status_code == 200, prog.text
    ver_list = client.get(f"{API}/projects/{p1['id']}/versions").json()
    revs = sorted(int(v["revision"]) for v in ver_list)
    versions = {
        str(rev): client.get(f"{API}/projects/{p1['id']}/versions/{rev}").json()["project"]
        for rev in revs
    }
    print(json.dumps({
        "package_dir": str(Path(neurostudio.__file__).resolve().parent),
        "owner_id": u1,
        "project_id": p1["id"],
        "revisions": revs,
        "versions": versions,
        "lesson_id": lesson_id,
        "correct_choice": correct_choice,
        "old_cookie": client.cookies.get("neuro_auth"),
    }))
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("NEUROSTUDIO_")}
    proc = subprocess.run(
        [python_exe, "-I", "-X", "utf8", "-c", seed_code, str(live)],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert proc.returncode == 0, f"Pre-upgrade seed failed in {python_exe}:\n{proc.stderr}\n{proc.stdout}"
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    data["versions"] = {int(k): v for k, v in data["versions"].items()}
    return data


def _build_identity(package: Path) -> tuple[str, bool]:
    """Compare installed application contents, independent of venv paths and version labels."""
    digest = hashlib.sha256()
    for path in sorted(package.rglob("*")):
        relative = path.relative_to(package)
        if "__pycache__" in relative.parts or path.suffix == ".pyc" or not path.is_file():
            continue
        digest.update(relative.as_posix().encode("utf-8") + b"\0")
        digest.update(bytes.fromhex(file_hash(path)))
    # An editable install also has WHEEL metadata, but its RECORD points to
    # the editable loader rather than a packaged neurostudio/__init__.py.
    installed_wheel = any(
        (info / "WHEEL").is_file()
        and any(str(entry) == "neurostudio/__init__.py" for entry in Distribution.at(info).files or ())
        for info in package.parent.glob("neurostudio-*.dist-info")
    )
    return digest.hexdigest(), installed_wheel


def run_disk_full_and_rollback_rehearsal(
    base_dir: Path,
    *,
    legacy_python: str | None = None,
) -> dict:
    # 1. Simulated ENOSPC during backup and restore (complements Linux tmpfs disk_full.py).
    src = base_dir / "disk_src"
    Store(src)
    archive = base_dir / "backup.zip"
    valid = backup_workspace(src, archive)

    enospc_archive = base_dir / "enospc_partial.zip"

    def fail_enospc(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    with patch("neurostudio.backup.copy_checked", fail_enospc):
        try:
            backup_workspace(src, enospc_archive)
        except OSError as exc:
            assert exc.errno == errno.ENOSPC
        else:
            raise AssertionError("Expected ENOSPC on backup")
    assert not enospc_archive.exists()

    enospc_dest = base_dir / "enospc_dest"
    with patch("neurostudio.backup.copy_checked", fail_enospc):
        try:
            restore_workspace(archive, enospc_dest, valid["sha256"])
        except OSError as exc:
            assert exc.errno == errno.ENOSPC
        else:
            raise AssertionError("Expected ENOSPC on restore")
    assert not enospc_dest.exists()
    assert file_hash(archive) == valid["sha256"]

    # 2. Pre-upgrade snapshot -> mutated workspace -> offline rollback into new directory.
    live = base_dir / "live_ws"
    current_hash, current_wheel = _build_identity(Path(neurostudio.__file__).resolve().parent)
    legacy_hash, legacy_wheel = current_hash, current_wheel
    if legacy_python:
        seeded = _seed_pre_upgrade_in_subprocess(live, legacy_python)
        legacy_hash, legacy_wheel = _build_identity(Path(seeded["package_dir"]))
        u1 = seeded["owner_id"]
        project_id = seeded["project_id"]
        pre_revisions = seeded["revisions"]
        pre_versions = seeded["versions"]
        lesson_id = seeded["lesson_id"]
        correct_choice = seeded["correct_choice"]
        old_cookie = seeded["old_cookie"]
    else:
        app = create_app(live, accounts=True, start_worker=False)
        with TestClient(app, base_url="http://localhost") as client:
            tok = client.get(API + "/session").json()["token"]
            client.headers["X-NeuroStudio"] = tok
            u1 = client.post(
                API + "/auth/register",
                json={"username": "rb_alice", "email": "rb_alice@example.org", "password": "rollback-pass-1"},
            ).json()["user"]["id"]
            client.headers["X-Neuro-Account"] = u1
            p1 = client.post(API + "/projects", json=template("iris").model_dump()).json()
            lesson = client.get(f"{API}/curriculum").json()["lessons"][0]
            lesson_id, correct_choice = lesson["id"], lesson["correct"]
            p1 = client.put(
                f"{API}/projects/{p1['id']}",
                json={"revision": p1["revision"], "project": dict(p1["project"], name="Pre-Upgrade Rev2")},
            ).json()
            prog = client.put(
                f"{API}/learning/{lesson_id}",
                json={"completed": True, "quiz_answer": correct_choice},
            )
            assert prog.status_code == 200, prog.text
            project_id = p1["id"]
            pre_revisions, pre_versions = _read_project_versions(client, project_id)
            old_cookie = client.cookies.get("neuro_auth")

    assert pre_revisions == [1, 2], pre_revisions
    pre_zip = base_dir / "pre_upgrade.zip"
    snap_info = snapshot(live, pre_zip)

    # Simulate an upgrade writing new incompatible/extra state on live using the current build.
    Store(live).for_owner(u1).create(dict(template("iris").model_dump(), name="Post-Upgrade Mutation"))

    rolled_back = base_dir / "rolled_back_ws"
    restore_workspace(pre_zip, rolled_back, snap_info["sha256"])

    verified_revisions = verify_rolled_back_workspace(
        rolled_back,
        owner_id=u1,
        project_id=project_id,
        expected_revisions=pre_revisions,
        expected_versions=pre_versions,
        lesson_id=lesson_id,
        correct_choice=correct_choice,
        old_cookie=old_cookie,
        python_exe=legacy_python,
    )

    return {
        "enospc_clean_rollback": True,
        "rollback_restored_revisions": len(verified_revisions),
        "rollback_verified_revisions": verified_revisions,
        "rollback_session_invalidated": True,
        "external_python_used": bool(legacy_python),
        "current_build_sha256": current_hash,
        "legacy_build_sha256": legacy_hash,
        "cross_build_verified": legacy_hash != current_hash,
        "cross_wheel_verified": legacy_wheel and current_wheel and legacy_hash != current_hash,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument(
        "--legacy-python",
        default=None,
        help="Python with the older wheel and httpx. Run this script with the newer wheel to verify both installs.",
    )
    parser.add_argument("--accounts", type=int, default=4)
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--report-json", type=Path)
    parser.add_argument("--skip-load", action="store_true")
    parser.add_argument("--skip-outage", action="store_true")
    parser.add_argument("--skip-disk-rollback", action="store_true")
    args = parser.parse_args()

    report: dict = {"platform": sys.platform}
    if not args.skip_load:
        report["load"] = run_load_rehearsal(
            python_exe=args.python, accounts=args.accounts, iterations=args.iterations
        )
    with TemporaryDirectory(prefix="laila-drills-", ignore_cleanup_errors=True) as tmp:
        base = Path(tmp)
        if not args.skip_outage:
            report["broker_outage"] = run_broker_outage_rehearsal(base)
        if not args.skip_disk_rollback:
            report["disk_full_and_rollback"] = run_disk_full_and_rollback_rehearsal(
                base, legacy_python=args.legacy_python
            )
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report_json:
        args.report_json.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
