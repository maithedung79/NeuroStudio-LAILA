"""Automated verification of multi-account load rehearsal, broker outage recovery, and ENOSPC/rollback drills (#99)."""

from __future__ import annotations

import sys

from ops.load_rehearsal import (
    run_broker_outage_rehearsal,
    run_disk_full_and_rollback_rehearsal,
    run_load_rehearsal,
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
    assert rollback_report["rollback_session_invalidated"] is True
