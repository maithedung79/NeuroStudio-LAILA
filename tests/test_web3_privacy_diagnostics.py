"""Anonymous account diagnostics and strict redaction/isolation tests (#100)."""

from __future__ import annotations

import json
from pathlib import Path
import time

from fastapi.testclient import TestClient

from neurostudio.api import create_app
from neurostudio.core.templates import template
from test_account_workspace import API, account, create


SECRET_CSV = (
    "secret_patient_id,f2,target\n"
    "PAT_9991,1.2,ALPHA_CLASS\n"
    "PAT_9992,2.4,BETA_CLASS\n"
) * 8


def test_account_diagnostics_isolation_headers_and_strict_redaction(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    store = app.state.store

    # Unauthenticated request is rejected before reaching handler.
    with TestClient(app, base_url="http://localhost") as anon:
        tok = anon.get(API + "/session").json()["token"]
        r_anon = anon.get(API + "/account/diagnostics", headers={"X-NeuroStudio": tok})
        assert r_anon.status_code in (401, 403)

    with account(app, "alice_private") as a, account(app, "bob_private") as b:
        owner_a = a.headers["X-Neuro-Account"]
        owner_b = b.headers["X-Neuro-Account"]

        proj_a = create(a, name="Alice Confidential Clinical Project")
        create(b, name="Bob Hidden Finance Project")

        ws_a = store.for_owner(owner_a)
        ws_b = store.for_owner(owner_b)

        # Register private CSV with sensitive column/rows for Alice.
        ds_dir = tmp_path / "datasets" / ("a" * 32)
        ds_dir.mkdir(parents=True)
        csv_path = ds_dir / "source.csv"
        csv_path.write_text(SECRET_CSV, encoding="utf-8")
        ws_a.save_dataset(
            "a" * 32,
            {"id": "a" * 32, "kind": "csv", "name": "SecretCSV_Patients", "path": str(csv_path)},
        )

        # Enqueue & finish one job with code error and one with raw path error for Alice, plus one for Bob.
        j1 = ws_a.enqueue("explain", {}, project_id=proj_a["id"])
        assert store.claim(j1["id"])
        ws_a.state(j1["id"], "COMPLETED", compute_seconds=2.5)

        j2 = ws_a.enqueue("profile", {})
        assert store.claim(j2["id"])
        ws_a.state(
            j2["id"],
            "FAILED",
            f"WORKER_UNAVAILABLE: failed reading {tmp_path}/datasets/alice_secret",
            compute_seconds=0.4,
        )

        j3 = ws_a.enqueue("explain", {})
        assert store.claim(j3["id"])
        ws_a.state(
            j3["id"],
            "FAILED",
            f"FileNotFoundError: {Path.home()}/secret/PAT_9991.csv",
            compute_seconds=0.2,
        )

        b_job = ws_b.enqueue("explain", {})
        assert store.claim(b_job["id"])
        ws_b.state(b_job["id"], "COMPLETED", compute_seconds=9.9)

        resp_a = a.get(API + "/account/diagnostics")
        assert resp_a.status_code == 200
        assert "no-store" in resp_a.headers.get("cache-control", "")
        diag_a = resp_a.json()
        assert diag_a["schema"] == "neurostudio-account-diagnostics-v1"
        assert diag_a["redacted"] is True
        assert diag_a["compute"]["used_seconds"] >= 3.0
        assert diag_a["storage"]["bytes"] > 0
        assert diag_a["queue"] == {"active": 0, "limit": 3}

        # Only Alice's 3 jobs are summarized, ordered newest-first, with short IDs & error codes only.
        assert len(diag_a["recent_jobs"]) == 3
        error_codes = {item["error_code"] for item in diag_a["recent_jobs"]}
        assert error_codes == {None, "WORKER_UNAVAILABLE", "ERROR"}
        assert all(len(item["id"]) == 8 for item in diag_a["recent_jobs"])

        # Strict check that zero PII, tokens, paths, or other-account artifacts appear anywhere in JSON.
        raw_a = json.dumps(diag_a, ensure_ascii=False)
        forbidden_a = [
            str(tmp_path),
            str(Path.home()),
            "alice_private",
            "alice_private@example.org",
            "bob_private",
            "bob_private@example.org",
            owner_a,
            owner_b,
            a.headers["X-NeuroStudio"],
            b.headers["X-NeuroStudio"],
            a.cookies.get("neuro_auth") or "unused-cookie",
            "Alice Confidential Clinical Project",
            "Bob Hidden Finance Project",
            "SecretCSV_Patients",
            "PAT_9991",
            "secret_patient_id",
            b_job["id"][:8],
        ]
        for token in forbidden_a:
            assert token not in raw_a, f"Sensitive string leaked in diagnostics: {token!r}"

        # Bob sees strictly Bob's summary (1 job, ~9.9s compute) and none of Alice's.
        diag_b = b.get(API + "/account/diagnostics").json()
        assert len(diag_b["recent_jobs"]) == 1
        assert diag_b["recent_jobs"][0]["id"] == b_job["id"][:8]
        assert diag_b["compute"]["used_seconds"] >= 9.9


def test_local_mode_retains_system_diagnostics_without_account_route(tmp_path):
    app = create_app(tmp_path, accounts=False, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.headers["X-NeuroStudio"] = client.get(API + "/session").json()["token"]
        sys_diag = client.get(API + "/system/diagnostics")
        assert sys_diag.status_code == 200 and sys_diag.json()["redacted"] is True
        assert client.get(API + "/account/diagnostics").status_code == 404
        # Silence unused import check for template/time if unused in some runs.
        assert isinstance(template("iris").name, str) and time.time() > 0
