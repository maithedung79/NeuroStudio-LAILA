"""Exercise only disposable loopback servers installed from wheels.

Requires Python with httpx, Nginx, OpenSSL, bubblewrap and an isolated test
broker. No option accepts a destination URL or an existing data directory.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, ExitStack
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit
import zipfile

import httpx

from https_studio import broker_offline, https_studio, process, unused_port

API = "/api/v1"
LIMITS = {
    "NEUROSTUDIO_STORAGE_BYTES": str(4 * 1024**2),
    "NEUROSTUDIO_STORAGE_FILES": "96",
}
ENV = {"PATH": os.defpath, "LANG": "C.UTF-8"}


def request(client, path, method="GET", expected=200, **kwargs):
    response = client.request(method, API + path, **kwargs)
    if response.status_code != expected:
        # Never print credentials, links or raw responses.
        raise AssertionError(
            f"{method} {path.split('/')[1]} returned {response.status_code}, expected {expected}"
        )
    return response


def client_at(origin, context=True):
    assert urlsplit(origin).hostname == "127.0.0.1"
    client = httpx.Client(
        base_url=origin,
        verify=context,
        trust_env=False,
        headers={"Origin": origin},
        timeout=15,
    )
    try:
        client.headers["X-NeuroStudio"] = request(client, "/session").json()["token"]
        return closing(client)
    except Exception:
        client.close()
        raise


def register(client, origin, inbox, name, password, root):
    email = name + "@example.org"
    request(
        client,
        "/auth/register",
        "POST",
        201,
        json={"username": name, "email": email, "password": password},
    )
    link = inbox.link(origin, "verify", email)
    # SMTP receives DATA before the send task has returned and committed its
    # receipt. Wait for that transition rather than racing a one-use link.
    with closing(
        sqlite3.connect((root / "studio.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        for _ in range(100):
            if db.execute(
                "SELECT 1 FROM email_actions WHERE recipient=? AND purpose='verify' AND delivered=1",
                (email,),
            ).fetchone():
                break
            time.sleep(0.05)
        else:
            raise TimeoutError("Local SMTP delivery was not acknowledged")
    request(
        client,
        "/auth/verify-email",
        "POST",
        json={"token": urlsplit(link).fragment.split("=")[1], "password": password},
    )
    login(client, name, password)


def login(client, name, password):
    user = request(
        client, "/auth/login", "POST", json={"identifier": name, "password": password}
    ).json()["user"]
    assert user["email_verified"]
    client.headers["X-Neuro-Account"] = user["id"]


def create_project(client, name):
    body = request(client, "/templates").json()["iris"]
    body["name"] = name
    project = request(client, "/projects", "POST", json=body).json()
    body["name"] += " v2"
    updated = request(
        client,
        "/projects/" + project["id"],
        "PUT",
        json={"project": body, "revision": 1},
    ).json()
    assert updated["revision"] == 2
    return updated


def save_lesson(client):
    lesson = request(client, "/curriculum").json()["lessons"][0]
    progress = {"completed": True, "quiz_answer": lesson["correct"]}
    request(client, "/learning/" + lesson["id"], "PUT", json=progress)
    return lesson["id"], progress


def maintenance(python, *args, expect_error=None):
    result = subprocess.run(
        [python, "-I", "-m", "neurostudio.maintenance", *args],
        env=ENV,
        timeout=45,
        capture_output=True,
        text=True,
    )
    if expect_error:
        assert result.returncode == 2 and expect_error in result.stderr, result.stderr[
            -200:
        ]
        return
    if result.returncode:
        raise RuntimeError(result.stderr[-300:])
    return json.loads(result.stdout)


@contextmanager
def local_studio(python, root, *, legacy=False):
    port = unused_port()
    origin = f"http://127.0.0.1:{port}"
    command = [
        python,
        "-I",
        "-m",
        "neurostudio.launcher",
        "--no-browser",
        "--port",
        str(port),
        "--data-dir",
        str(root),
    ]
    if not legacy:
        command.append("--local")
    with process(command, root.parent, ENV, "local.log") as server:
        for _ in range(150):
            if server.poll() is not None:
                raise RuntimeError("The local wheel failed to start")
            try:
                session = client_at(origin)
                break
            except httpx.ConnectError:
                time.sleep(0.1)
        else:
            raise TimeoutError("Local wheel startup timeout")
        with session as client:
            yield client


def prior_version(python, legacy_python, root):
    with local_studio(legacy_python, root, legacy=True) as old:
        project = create_project(old, "Local only")
        save_lesson(old)
        expected = request(old, "/learning").json()
    # Verify that an unmodified schema 1 snapshot can be used with the old wheel.
    backup = root.parent / "before-upgrade.zip"
    rollback = root.parent / "rollback"
    record = maintenance(python, "backup", "--data-dir", root, "--output", backup)
    maintenance(
        python,
        "restore",
        "--archive",
        backup,
        "--sha256",
        record["sha256"],
        "--destination",
        rollback,
    )
    with local_studio(legacy_python, rollback, legacy=True) as old:
        assert request(old, "/projects/" + project["id"]).json() == project
        assert request(old, "/learning").json() == expected
    print(
        "PASS previous wheel, snapshot and rollback to original schema in a new directory"
    )
    return project, expected


def verify_local(python, folder, project, progress):
    with local_studio(python, folder / "data") as client:
        rows = request(client, "/projects").json()
        assert [p["id"] for p in rows] == [project["id"]]
        current = request(client, "/projects/" + project["id"]).json()
        assert current["revision"] == project["revision"]
        assert current["project"] == project["project"]
        assert (
            len(request(client, "/projects/" + project["id"] + "/versions").json()) == 2
        )
        assert request(client, "/learning").json() == progress
        assert request(client, "/runs").json() == []
    print(
        "PASS --local after upgrade sees the original ID, revision history and progress only"
    )


def exercise_load(clients, projects, lesson):
    key, body = lesson
    paths = [
        "/projects",
        "/runs",
        "/system/status",
        "/learning",
        "/datasets",
        "/account/storage",
        "/auth/me",
        "/learning/" + key,
    ]

    def series(pair):
        client, project = pair
        timings = []
        for step in range(64):
            path = paths[step % len(paths)]
            start = time.monotonic()
            response = (
                request(client, path, "PUT", json=body)
                if path.startswith("/learning/")
                else request(client, path)
            )
            data = response.json()
            timings.append((time.monotonic() - start) * 1000)
            if path == "/projects":
                assert [p["id"] for p in data] == [project["id"]]
            if path == "/auth/me":
                assert data["user"]["id"] == client.headers["X-Neuro-Account"]
            if path == "/system/status":
                assert data["engine_ready"] and data["worker_service"]
        return timings

    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=len(clients)) as pool:
        samples = sorted(
            t for group in pool.map(series, zip(clients, projects)) for t in group
        )
    elapsed = time.monotonic() - t0

    def percentile(p):
        return samples[math.ceil(p * len(samples)) - 1]

    print(
        f"PASS {len(clients)} accounts, {len(samples)} mixed HTTPS requests, "
        f"0 errors, {elapsed:.2f}s, {len(samples) / elapsed:.1f} req/s, "
        f"p50 {percentile(0.50):.1f}ms, p95 {percentile(0.95):.1f}ms, "
        f"p99 {percentile(0.99):.1f}ms"
    )


def wait_for_job(client, response):
    key = response.json()["id"]
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        record = request(client, "/runs/" + key).json()
        if record["state"] == "COMPLETED":
            return record
        assert record["state"] not in {"FAILED", "INTERRUPTED", "CANCELLED"}, (
            record["kind"],
            record["state"],
        )
        time.sleep(0.35)
    raise TimeoutError("CPU task did not complete in the test window")


def run_case(args, temp):
    original, recovered = temp / "original", temp / "recovered"
    original.mkdir()
    recovered.mkdir()
    root, snapshot = original / "data", temp / "snapshot.zip"
    before = (
        prior_version(args.python, args.legacy_python, root)
        if args.legacy_python
        else None
    )
    settings = dict(
        python=args.python,
        nginx=args.nginx,
        production=True,
        limits=LIMITS,
        worker_socket=os.environ["NEUROSTUDIO_TEST_BROKER"],
    )
    people = [(f"sample{number}", secrets.token_urlsafe(18)) for number in range(4)]
    with (
        https_studio(original, **settings) as (origin, inbox, tls),
        ExitStack() as stack,
    ):
        maintenance(
            args.python,
            "backup",
            "--data-dir",
            root,
            "--output",
            snapshot,
            expect_error="WORKSPACE_BUSY",
        )
        assert not snapshot.exists()
        clients = []
        projects = []
        for username, password in people:
            client = stack.enter_context(client_at(origin, tls))
            register(client, origin, inbox, username, password, root)
            assert request(client, "/projects").json() == []
            assert request(client, "/learning").json() == {}
            if before:
                request(client, "/projects/" + before[0]["id"], expected=403)
            clients.append(client)
            projects.append(create_project(client, username))
        first, second = clients[:2]
        pid = projects[0]["id"]
        request(second, "/projects/" + pid, expected=403)
        request(second, "/projects/" + pid + "/versions", expected=403)
        request(first, "/system/backup", "POST", 403)
        lesson = save_lesson(first)
        exercise_load(clients, projects, lesson)
        usage = request(first, "/account/storage").json()
        assert usage["limit_files"] == 96 and usage["limit_bytes"] == 4 * 1024**2
        oversized = request(
            first,
            "/datasets/import",
            "POST",
            413,
            files={"file": ("large.csv", b"0" * usage["limit_bytes"])},
        )
        assert oversized.json()["code"] == "STORAGE_LIMIT"
        assert request(first, "/account/storage").json()["bytes"] == usage["bytes"]
        assert request(first, "/runs").json() == []
        submission = {"project_id": pid, "revision": 2, "idempotency_key": "iris-demo"}
        with broker_offline(original):
            assert first.get("/health/live").status_code == 200
            assert first.get("/health/ready").status_code == 503
            assert not request(first, "/system/status").json()["engine_ready"]
            denied = request(first, "/runs", "POST", 503, json=submission)
            assert denied.json()["code"] == "WORKER_UNAVAILABLE"
            assert request(first, "/runs").json() == []
            assert request(first, "/projects/" + pid).json()["revision"] == 2
        assert first.get("/health/ready").status_code == 200
        print(
            "PASS account boundaries, stopped-only backup, storage 413 and broker outage 200/503/200"
        )
        csv = b"x,target\n" + b"".join(f"{i},{i % 2}\n".encode() for i in range(60))
        imported = wait_for_job(
            first,
            request(
                first, "/datasets/import", "POST", files={"file": ("rows.csv", csv)}
            ),
        )
        dataset = imported["result"]["dataset"]["id"]
        run = wait_for_job(first, request(first, "/runs", "POST", json=submission))
        assert run["evaluation"] and run["manifest"]["completed"]
        assert (
            request(first, "/runs", "POST", json=submission).json()["id"] == run["id"]
        )
        job_path = "/runs/" + run["id"]
        exported = wait_for_job(first, request(first, job_path + "/export", "POST"))
        assert exported["result"]["url"] == API + job_path + "/download"
        archive = request(first, job_path + "/download").content
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            assert any(name.endswith("train.py") for name in z.namelist())
        request(second, job_path + "/download", expected=403)
        print(
            "PASS CSV import, Iris train, repeated request, ZIP download and ownership on real CPU broker"
        )
    record = maintenance(
        args.python, "backup", "--data-dir", root, "--output", snapshot
    )
    digest = record["sha256"]
    assert sha256(snapshot.read_bytes()).hexdigest() == digest
    target = recovered / "data"
    maintenance(
        args.python,
        "restore",
        "--archive",
        snapshot,
        "--sha256",
        "0" * 64,
        "--destination",
        target,
        expect_error="BACKUP_CHECKSUM_MISMATCH",
    )
    assert not target.exists()
    maintenance(
        args.python,
        "restore",
        "--archive",
        snapshot,
        "--sha256",
        digest,
        "--destination",
        root,
        expect_error="RESTORE_DESTINATION_EXISTS",
    )
    start = time.monotonic()
    maintenance(
        args.python,
        "restore",
        "--archive",
        snapshot,
        "--sha256",
        digest,
        "--destination",
        target,
    )
    print(
        f"PASS {record['bytes']} byte snapshot, checksum mismatch, overwrite refusal, "
        f"restore to fresh directory in {time.monotonic() - start:.2f}s"
    )
    with https_studio(recovered, **settings) as (origin, _, tls):
        with client_at(origin, tls) as owner, client_at(origin, tls) as peer:
            login(owner, *people[0])
            login(peer, *people[1])
            assert request(owner, "/projects/" + pid).json()["revision"] == 2
            assert len(request(owner, "/projects/" + pid + "/versions").json()) == 2
            assert request(owner, "/learning").json()[lesson[0]] == lesson[1]
            assert len(request(owner, "/runs").json()) == 3
            assert request(owner, job_path).json()["evaluation"]
            assert request(owner, job_path + "/download").content == archive
            request(peer, job_path + "/download", expected=403)
            assert request(peer, "/runs").json() == []
            assert not any(
                d["id"] == dataset for d in request(peer, "/datasets").json()
            )
            assert wait_for_job(
                owner,
                request(owner, "/datasets/" + dataset + "/profile", "POST", json={}),
            )["result"]
            print(
                "PASS restart, verified identities, versions, learning, run history, identical ZIP and restored CSV"
            )
    if before:
        verify_local(args.python, recovered, *before)
    for folder in (original, recovered):
        assert not any(
            k in (folder / "web.log").read_text()
            for k in ("#verify=", "#reset=", "#change=")
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument(
        "--legacy-python", type=Path, help="Optional Python with pre-account main wheel"
    )
    parser.add_argument("--nginx", default="nginx")
    args = parser.parse_args()
    args.python = args.python.absolute()
    if args.legacy_python:
        args.legacy_python = args.legacy_python.absolute()
    if not os.environ.get("NEUROSTUDIO_TEST_BROKER"):
        parser.error("Set NEUROSTUDIO_TEST_BROKER to a disposable test broker socket")
    with TemporaryDirectory(prefix="laila-release-") as folder:
        run_case(args, Path(folder))


if __name__ == "__main__":
    main()
