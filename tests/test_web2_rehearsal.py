"""Automated verification of multi-account load rehearsal, broker outage recovery, and ENOSPC/rollback drills (#99)."""

from __future__ import annotations

import sys

import pytest

from ops.load_rehearsal import (
    _read_project_versions,
    run_broker_outage_rehearsal,
    run_disk_full_and_rollback_rehearsal,
    run_load_rehearsal,
    verify_rolled_back_workspace,
)


def test_multi_account_load_rehearsal_and_fault_drills(tmp_path):
    load_report = run_load_rehearsal(python_exe=sys.executable, accounts=3, iterations=2)
    assert load_report["accounts"] == 3
    assert load_report["total_saves"] == 6
    assert load_report["http_5xx"] == 0
    assert load_report["save_latency_ms_p95"] >= load_report["save_latency_ms_p50"] > 0

    outage_report = run_broker_outage_rehearsal(tmp_path)
    assert outage_report["host_ml_fallback_calls"] == 0
    assert outage_report["recovered_ready_status"] == 200

    rollback_report = run_disk_full_and_rollback_rehearsal(tmp_path)
    assert rollback_report["enospc_clean_rollback"] is True
    assert rollback_report["rollback_restored_revisions"] == 2
    assert rollback_report["rollback_verified_revisions"] == [1, 2]
    assert rollback_report["rollback_session_invalidated"] is True
    assert rollback_report["cross_wheel_verified"] is False
    assert rollback_report["external_python_used"] is False


def test_same_interpreter_is_not_a_cross_wheel_rollback(tmp_path):
    report = run_disk_full_and_rollback_rehearsal(tmp_path, legacy_python=sys.executable)
    assert report["rollback_verified_revisions"] == [1, 2]
    assert report["cross_wheel_verified"] is False
    assert report["external_python_used"] is True
    assert report["cross_build_verified"] is False
    assert report["legacy_build_sha256"] == report["current_build_sha256"]


def test_rollback_verification_detects_missing_v1_in_versions_table_and_supports_external_python(tmp_path):
    """Regression for #99 review: deleting v1 after restore must fail rollback verification."""
    from fastapi.testclient import TestClient
    from neurostudio.api import create_app
    from neurostudio.backup import restore_workspace
    from neurostudio.core.templates import template
    from neurostudio.maintenance import snapshot
    from neurostudio.storage import Store

    live = tmp_path / "live"
    app = create_app(live, accounts=True, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.headers["X-NeuroStudio"] = client.get("/api/v1/session").json()["token"]
        u1 = client.post(
            "/api/v1/auth/register",
            json={"username": "rb_alice", "email": "rb_alice@example.org", "password": "rollback-pass-1"},
        ).json()["user"]["id"]
        client.headers["X-Neuro-Account"] = u1
        p1 = client.post("/api/v1/projects", json=template("iris").model_dump()).json()
        lesson = client.get("/api/v1/curriculum").json()["lessons"][0]
        lesson_id, correct_choice = lesson["id"], lesson["correct"]
        p1 = client.put(
            f"/api/v1/projects/{p1['id']}",
            json={"revision": 1, "project": dict(p1["project"], name="Rev2 Name")},
        ).json()
        assert (
            client.put(
                f"/api/v1/learning/{lesson_id}",
                json={"completed": True, "quiz_answer": correct_choice},
            ).status_code
            == 200
        )
        revs, details = _read_project_versions(client, p1["id"])
        assert revs == [1, 2]
        assert details[1]["name"] != details[2]["name"]
        old_cookie = client.cookies.get("neuro_auth")

    archive = tmp_path / "snap.zip"
    snap = snapshot(live, archive)
    restored = tmp_path / "restored"
    restore_workspace(archive, restored, snap["sha256"])

    # Subprocess verification path (--legacy-python support) passes on intact restored workspace.
    verified = verify_rolled_back_workspace(
        restored,
        owner_id=u1,
        project_id=p1["id"],
        expected_revisions=revs,
        expected_versions=details,
        lesson_id=lesson_id,
        correct_choice=correct_choice,
        old_cookie=old_cookie,
        python_exe=sys.executable,
    )
    assert verified == [1, 2]

    # Simulate a broken restore that loses v1 in `versions` while keeping projects.revision == 2.
    with Store(restored).connect(write=True) as db:
        db.execute("DELETE FROM versions WHERE project_id=? AND revision=1", (p1["id"],))
    with pytest.raises(AssertionError):
        verify_rolled_back_workspace(
            restored,
            owner_id=u1,
            project_id=p1["id"],
            expected_revisions=revs,
            expected_versions=details,
            lesson_id=lesson_id,
            correct_choice=correct_choice,
            old_cookie=old_cookie,
        )
