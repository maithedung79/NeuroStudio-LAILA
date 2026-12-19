"""Cumulative per-account CPU time accounting, rolling compute quota, and relative queue position (#97)."""

from __future__ import annotations

from contextlib import closing
import json
import sqlite3
import time

import pytest

from neurostudio.api import create_app
from neurostudio.storage import Store
from neurostudio.supervisor import Supervisor
from test_account_workspace import API, account, create


def _backdate_compute(store: Store, job_id: str, *, started_at: float, finished_at: float | None, compute_seconds: float):
    with store.connect(write=True) as db:
        db.execute(
            "UPDATE job_compute SET started_at=?, finished_at=?, compute_seconds=? WHERE job_id=?",
            (started_at, finished_at, compute_seconds, job_id),
        )


def test_schema_upgrade_preserves_legacy_v1_and_v2_without_bumping_schema(tmp_path):
    db_path = tmp_path / "studio.db"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.executescript(
            """
            CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
            INSERT INTO meta VALUES('schema', '1');
            CREATE TABLE projects(id TEXT PRIMARY KEY, revision INTEGER, body TEXT, updated REAL);
            INSERT INTO projects VALUES('leg1', 1, '{"name":"Legacy Iris"}', 10.0);
            CREATE TABLE archived_projects(id TEXT PRIMARY KEY, body TEXT, deleted REAL);
            CREATE TABLE jobs(id TEXT PRIMARY KEY, kind TEXT, state TEXT, spec TEXT, project_id TEXT,
                              parent_id TEXT, created REAL, updated REAL, idempotency TEXT UNIQUE, error TEXT);
            INSERT INTO jobs VALUES('oldrun1', 'train', 'COMPLETED', '{}', 'leg1', NULL, 20.0, 25.0, NULL, NULL);
            CREATE TABLE datasets(id TEXT PRIMARY KEY, body TEXT);
            CREATE TABLE progress(id TEXT PRIMARY KEY, body TEXT);
            """
        )

    store = Store(tmp_path)
    with store.connect() as db:
        assert tuple(db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()) == ("2",)
        row = db.execute("SELECT * FROM job_compute WHERE job_id='oldrun1'").fetchone()
        assert row is not None
        assert row["compute_seconds"] == 0.0
        assert row["terminal_state"] == "COMPLETED"
        assert row["resource"] == "cpu"
    assert store.project("leg1")["project"]["name"] == "Legacy Iris"
    assert store.job("oldrun1")["compute_seconds"] == 0.0
    assert store.compute_usage() is None

    # Re-opening an already upgraded v2 Store is idempotent.
    store2 = Store(tmp_path)
    assert store2.job("oldrun1")["compute_seconds"] == 0.0


def test_compute_seconds_recorded_across_terminal_states_and_retries(tmp_path):
    store = Store(tmp_path)
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "alice") as a:
        owner = a.headers["X-Neuro-Account"]
    ws = store.for_owner(owner)

    j_done = ws.enqueue("explain", {})
    assert store.claim(j_done["id"])
    ws.state(j_done["id"], "COMPLETED", compute_seconds=1.75)

    j_fail = ws.enqueue("explain", {})
    assert store.claim(j_fail["id"])
    ws.state(j_fail["id"], "FAILED", "boom", compute_seconds=0.85)

    j_cancel = ws.enqueue("explain", {})
    assert store.claim(j_cancel["id"])
    ws.state(j_cancel["id"], "CANCELLED", compute_seconds=0.4)

    j_intr = ws.enqueue("explain", {})
    assert store.claim(j_intr["id"])
    ws.state(j_intr["id"], "INTERRUPTED", compute_seconds=2.0)

    j_queued_cancel = ws.enqueue("explain", {})
    assert ws.cancel_queued(j_queued_cancel["id"])

    j_retry = ws.enqueue("train", {})
    assert store.claim(j_retry["id"])
    ws.state(j_retry["id"], "QUEUED", compute_seconds=1.1)
    assert store.claim(j_retry["id"])
    ws.state(j_retry["id"], "COMPLETED", compute_seconds=0.9)

    assert ws.job(j_done["id"])["compute_seconds"] == pytest.approx(1.75, abs=1e-3)
    assert ws.job(j_fail["id"])["compute_seconds"] == pytest.approx(0.85, abs=1e-3)
    assert ws.job(j_cancel["id"])["compute_seconds"] == pytest.approx(0.4, abs=1e-3)
    assert ws.job(j_intr["id"])["compute_seconds"] == pytest.approx(2.0, abs=1e-3)
    assert ws.job(j_queued_cancel["id"])["compute_seconds"] == 0.0
    assert ws.job(j_retry["id"])["compute_seconds"] == pytest.approx(2.0, abs=1e-3)

    # Second terminal update does not double-count compute_seconds.
    ws.state(j_done["id"], "FAILED", "late", compute_seconds=99.0)
    assert ws.job(j_done["id"])["compute_seconds"] == pytest.approx(1.75, abs=1e-3)

    usage = ws.compute_usage()
    assert usage["used_seconds"] == pytest.approx(7.0, abs=0.02)
    assert store.compute_usage() is None


def test_real_supervisor_records_compute_seconds_on_completion(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=True)
    with account(app, "alice") as client:
        res = client.post(API + "/datasets/iris/profile", json={})
        assert res.status_code == 200
        job_id = res.json()["id"]
        deadline = time.monotonic() + 20
        while True:
            job = client.get(API + "/runs/" + job_id).json()
            if job["state"] == "COMPLETED":
                break
            assert job["state"] != "FAILED", job.get("error")
            assert time.monotonic() < deadline
            time.sleep(0.05)
        assert job["started_at"] is not None
        assert job["finished_at"] is not None
        assert job["finished_at"] >= job["started_at"]
        assert job["compute_seconds"] > 0
        status = client.get(API + "/system/status").json()
        assert status["compute"]["used_seconds"] >= job["compute_seconds"]


def test_daily_quota_blocks_new_jobs_for_exhausted_account_only_and_resets_after_window(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("NEUROSTUDIO_CPU_SECONDS_DAILY", "5")
    monkeypatch.setenv("NEUROSTUDIO_CPU_WINDOW_SECONDS", "3600")
    app = create_app(tmp_path, accounts=True, start_worker=False)
    store: Store = app.state.store

    with account(app, "alice") as a, account(app, "bob") as b:
        proj_a = create(a, name="Alice Sensitive Project")
        old_run = a.post(
            API + "/runs",
            json={"project_id": proj_a["id"], "revision": 1, "idempotency_key": "keep"},
        ).json()
        ws_a = store.for_owner(a.headers["X-Neuro-Account"])
        assert store.claim(old_run["id"])
        ws_a.state(old_run["id"], "COMPLETED", compute_seconds=5.5)
        # Prepare a downloadable export archive created before hitting quota.
        exp_dir = store.root / "exports"
        exp_dir.mkdir(exist_ok=True)
        (exp_dir / f"{old_run['id']}.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)

        # Idempotent replay of old run still works even over quota.
        replay = a.post(
            API + "/runs",
            json={"project_id": proj_a["id"], "revision": 1, "idempotency_key": "keep"},
        )
        assert replay.status_code == 200 and replay.json()["id"] == old_run["id"]

        # New compute submissions are rejected with 429 CPU_QUOTA_EXCEEDED + Retry-After + reset_at.
        blocked = a.post(API + "/explain")
        assert blocked.status_code == 429
        body = blocked.json()
        assert body["code"] == "CPU_QUOTA_EXCEEDED"
        assert body["reset_at"] is not None
        assert int(blocked.headers["retry-after"]) >= 1

        # View, save project, download old export, account export, and cleanup remain allowed.
        assert a.get(API + "/projects").status_code == 200
        saved = a.put(
            f"{API}/projects/{proj_a['id']}",
            json={"revision": 1, "project": dict(proj_a["project"], name="Saved Over Quota")},
        )
        assert saved.status_code == 200
        assert a.get(f"{API}/runs/{old_run['id']}/download").status_code == 200
        assert a.get(API + "/account/export").status_code == 200
        storage_before = a.get(API + "/account/storage").json()
        assert storage_before["compute"]["used_seconds"] >= 5.5
        assert storage_before["compute"]["remaining_seconds"] == 0.0

        # Clearing run history does NOT bypass daily compute quota.
        cleanup_res = a.post(
            API + "/account/cleanup",
            json={"target": "runs", "confirmation": storage_before["actions"]["runs"]["confirmation"]},
        )
        assert cleanup_res.status_code == 200
        assert a.post(API + "/explain").status_code == 429

        # Bob is isolated and can enqueue normally.
        assert b.post(API + "/explain").status_code == 200
        assert b.get(API + "/system/status").json()["compute"]["used_seconds"] == 0.0

        # Local store (owner_id IS NULL) has no compute quota.
        assert store.enqueue("explain", {})["owner_id"] is None

        # Once the completed job falls outside the rolling window, quota recovers.
        now = time.time()
        _backdate_compute(
            store,
            old_run["id"],
            started_at=now - 4000.0,
            finished_at=now - 3700.0,
            compute_seconds=5.5,
        )
        assert a.post(API + "/explain").status_code == 200

        # Closing Alice's account cleanly removes job_compute rows as well.
        for j in a.get(API + "/runs").json():
            a.post(f"{API}/runs/{j['id']}/cancel")
        closed = a.post(
            API + "/auth/close-account",
            json={"username": "alice", "password": "workspace-test"},
        )
        assert closed.status_code == 200
        with store.connect() as db:
            assert (
                db.execute(
                    "SELECT count(*) FROM job_compute WHERE owner_id=?",
                    (a.headers["X-Neuro-Account"],),
                ).fetchone()[0]
                == 0
            )


def test_status_queue_position_and_privacy_isolation(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    supervisor: Supervisor = app.state.supervisor

    with account(app, "alice_secret_user") as a, account(app, "bob_secret_user") as b:
        create(a, name="SecretProjectAlpha")
        create(b, name="SecretProjectBeta")

        # When idle, queue_position is None and exact queue contract is preserved.
        st_a0 = a.get(API + "/system/status").json()
        assert st_a0["queue"] == {"active": 0, "limit": 3}
        assert st_a0["queue_position"] is None

        # Submit jobs for A first, then B -> A is #1, B is #2.
        a1 = a.post(API + "/explain").json()
        b1 = b.post(API + "/explain").json()
        a2 = a.post(API + "/explain").json()

        st_a1 = a.get(API + "/system/status").json()
        st_b1 = b.get(API + "/system/status").json()
        assert st_a1["queue"] == {"active": 2, "limit": 3}
        assert st_a1["queue_position"] == 1
        assert st_b1["queue"] == {"active": 1, "limit": 3}
        assert st_b1["queue_position"] == 2

        # Claim A's turn -> next round-robin order puts B first (#1) and A's second job #2.
        claimed = supervisor.claim_next()
        assert claimed["id"] == a1["id"]
        st_a2 = a.get(API + "/system/status").json()
        st_b2 = b.get(API + "/system/status").json()
        assert st_b2["queue_position"] == 1
        assert st_a2["queue_position"] == 2

        # Status and storage responses never leak other accounts' names, projects, or IDs.
        dump_a = json.dumps([st_a2, a.get(API + "/account/storage").json()])
        dump_b = json.dumps([st_b2, b.get(API + "/account/storage").json()])
        for forbidden in ("bob_secret_user", "SecretProjectBeta", b.headers["X-Neuro-Account"]):
            assert forbidden not in dump_a
        for forbidden in ("alice_secret_user", "SecretProjectAlpha", a.headers["X-Neuro-Account"]):
            assert forbidden not in dump_b

        # Silence unused variable warning cleanly.
        assert a2["id"] != b1["id"]


@pytest.mark.parametrize("resource", ["cpu", "gpu"])
def test_restart_after_long_downtime_never_charges_downtime_and_keeps_confirmed_work(
    tmp_path, monkeypatch, resource
):
    """Regression for #97 review: server downtime must not count toward CPU quota."""
    monkeypatch.setenv("NEUROSTUDIO_CPU_SECONDS_DAILY", "3600")
    monkeypatch.setenv("NEUROSTUDIO_CPU_WINDOW_SECONDS", "86400")
    monkeypatch.setenv("NEUROSTUDIO_GPU_SECONDS_DAILY", "3600")
    monkeypatch.setenv("NEUROSTUDIO_GPU_WINDOW_SECONDS", "86400")
    app = create_app(tmp_path, accounts=True, start_worker=False)
    store: Store = app.state.store

    with account(app, "alice") as a:
        owner = a.headers["X-Neuro-Account"]
        ws = store.for_owner(owner)

        # Enqueue and claim all three jobs before simulating a long server outage.
        j_prep = ws.enqueue("explain", {}, resource=resource)
        j_ran = ws.enqueue("explain", {}, resource=resource)
        j_old = ws.enqueue("explain", {}, resource=resource)
        assert store.claim(j_prep["id"])
        assert store.claim(j_ran["id"])
        ws.worker_progress(j_ran["id"], "RUNNING")
        assert store.claim(j_old["id"])

        t0 = time.time() - 7200.0
        t_old = time.time() - 90000.0
        with store.connect(write=True) as db:
            # Case 1: Claimed into PREPARING at T, server died before worker ran, restarts at T + 2h.
            db.execute(
                "UPDATE jobs SET created=?, updated=? WHERE id=?",
                (t0, t0, j_prep["id"]),
            )
            db.execute(
                "UPDATE job_compute SET queued_at=?, started_at=?, last_heartbeat_at=NULL WHERE job_id=?",
                (t0, t0, j_prep["id"]),
            )
            # Case 2: Claimed at T, worker ran and heartbeated for 45s (T -> T+45), then 2h downtime.
            db.execute(
                "UPDATE jobs SET created=?, updated=? WHERE id=?",
                (t0, t0 + 45.0, j_ran["id"]),
            )
            db.execute(
                "UPDATE job_compute SET queued_at=?, started_at=?, last_heartbeat_at=? WHERE job_id=?",
                (t0, t0, t0 + 45.0, j_ran["id"]),
            )
            # Case 3: Older crash 25 hours ago (outside 24h window) after running 120s.
            db.execute(
                "UPDATE jobs SET state='RUNNING', created=?, updated=? WHERE id=?",
                (t_old, t_old + 120.0, j_old["id"]),
            )
            db.execute(
                "UPDATE job_compute SET queued_at=?, started_at=?, last_heartbeat_at=? WHERE job_id=?",
                (t_old, t_old, t_old + 120.0, j_old["id"]),
            )

        # Simulate server restart via Supervisor.start().
        recovered = Supervisor(store)
        recovered.start()
        try:
            prep_after = ws.job(j_prep["id"])
            ran_after = ws.job(j_ran["id"])
            old_after = ws.job(j_old["id"])
            assert prep_after["state"] == "INTERRUPTED"
            assert prep_after["compute_seconds"] == 0.0
            assert prep_after["finished_at"] == pytest.approx(t0, abs=1.0)

            assert ran_after["state"] == "INTERRUPTED"
            assert ran_after["compute_seconds"] == pytest.approx(45.0, abs=0.1)
            assert ran_after["finished_at"] == pytest.approx(t0 + 45.0, abs=1.0)

            assert old_after["state"] == "INTERRUPTED"
            assert old_after["compute_seconds"] == pytest.approx(120.0, abs=0.1)
            assert old_after["finished_at"] == pytest.approx(t_old + 120.0, abs=1.0)

            # Rolling 24h usage includes ONLY the 45s from j_ran (0s for PREPARING, 0s for 25h-old crash).
            usage = ws.compute_usage(resource=resource)
            assert usage["used_seconds"] == pytest.approx(45.0, abs=0.2)
            assert usage["remaining_seconds"] == pytest.approx(3555.0, abs=0.2)

            # Submitting a new job succeeds (200), never falsely blocked by 429 downtime.
            res = a.post(API + "/explain")
            assert res.status_code == 200
        finally:
            recovered.close()


def test_gpu_quota_admission_is_scoped_idempotent_and_resets(tmp_path, monkeypatch):
    monkeypatch.setenv("NEUROSTUDIO_CPU_SECONDS_DAILY", "1000")
    monkeypatch.setenv("NEUROSTUDIO_GPU_SECONDS_DAILY", "5")
    monkeypatch.setenv("NEUROSTUDIO_GPU_WINDOW_SECONDS", "3600")
    app = create_app(tmp_path, accounts=True, start_worker=False, worker_socket=tmp_path / "broker.sock")
    supervisor = app.state.supervisor
    # Protocol fixture only; no GPU work is executed by this admission test.
    monkeypatch.setattr(supervisor, "worker_available", lambda: True)
    monkeypatch.setattr(supervisor, "worker_capabilities", lambda: {"profile": "torch-gpu", "backend": "cuda"})
    store = app.state.store
    with account(app, "alice") as alice, account(app, "bob") as bob:
        project = create(alice)
        request = {"project_id": project["id"], "revision": 1, "idempotency_key": "gpu-run"}
        response = alice.post(API + "/runs", json=request)
        assert response.status_code == 200, response.text
        job = response.json()
        workspace = store.for_owner(alice.headers["X-Neuro-Account"])
        assert workspace.job(job["id"])["compute_resource"] == "gpu"
        assert store.claim(job["id"])
        workspace.state(job["id"], "COMPLETED", compute_seconds=5.5)
        assert workspace.compute_usage(resource="gpu")["used_seconds"] == 5.5
        assert workspace.compute_usage()["used_seconds"] == 5.5
        assert alice.post(API + "/runs", json=request).json()["id"] == job["id"]
        blocked = alice.post(API + "/runs", json={**request, "idempotency_key": "new"})
        assert blocked.status_code == 429, blocked.text
        assert blocked.json()["code"] == "GPU_QUOTA_EXCEEDED"
        assert blocked.json()["reset_at"] is not None
        assert int(blocked.headers["retry-after"]) >= 1
        other = create(bob)
        other_response = bob.post(API + "/runs", json={"project_id": other["id"], "revision": 1})
        assert other_response.status_code == 200, other_response.text
        assert store.for_owner(bob.headers["X-Neuro-Account"]).compute_usage(resource="gpu")["used_seconds"] == 0
        now = time.time()
        _backdate_compute(store, job["id"], started_at=now - 4000, finished_at=now - 3700, compute_seconds=5.5)
        assert alice.post(API + "/runs", json={**request, "idempotency_key": "after-reset"}).status_code == 200


def test_queued_gpu_cancellation_does_not_charge_or_change_legacy_cpu_usage(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    store = app.state.store
    with account(app, "alice") as client:
        workspace = store.for_owner(client.headers["X-Neuro-Account"])
        cpu = workspace.enqueue("explain", {})
        assert store.claim(cpu["id"])
        workspace.state(cpu["id"], "COMPLETED", compute_seconds=7)
        gpu = workspace.enqueue("explain", {}, resource="gpu")
        assert workspace.cancel_queued(gpu["id"])
        assert workspace.compute_usage(resource="gpu")["used_seconds"] == 0
        assert workspace.compute_usage()["used_seconds"] == 7
