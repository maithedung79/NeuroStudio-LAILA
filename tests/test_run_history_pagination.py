"""Pagination, filtering, isolation, and export metadata tests for /api/v1/runs/history (#105)."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
import pytest

from neurostudio.api import create_app
from tests.test_account_workspace import API, account, assert_denied, create


def _insert_job(
    store,
    *,
    job_id: str,
    kind: str,
    state: str,
    created: float,
    owner_id: str | None = None,
    project_id: str | None = None,
    parent_id: str | None = None,
    spec: dict | None = None,
) -> None:
    payload = spec or {"dataset": {"id": "iris"}}
    with store.connect() as db:
        db.execute(
            "INSERT INTO jobs(id,owner_id,kind,state,project_id,parent_id,spec,created,error) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                job_id,
                owner_id,
                kind,
                state,
                project_id,
                parent_id,
                json.dumps(payload),
                created,
                None,
            ),
        )


def _client_local(tmp_path):
    app = create_app(tmp_path, accounts=False, start_worker=False)
    client = TestClient(app, base_url="http://localhost")
    token = client.get(API + "/session").json()["token"]
    client.headers["X-NeuroStudio"] = token
    return client


@pytest.mark.parametrize("newer_count", [0, 199, 200, 500])
def test_history_discovers_old_runs_beyond_200_newer_jobs(tmp_path, newer_count):
    with _client_local(tmp_path) as client:
        project = create(client, name="Iris History")
        store = client.app.state.store
        base_ts = 1_700_000_000.0

        train_spec = {
            "project_revision": 1,
            "project": project["project"],
            "dataset": {"id": "iris", "name": "Iris"},
        }
        exp_spec = {
            "config": {"method": "kmeans", "projection": "pca", "dataset_id": "iris"},
            "dataset": {"id": "iris", "name": "Iris"},
        }
        task_spec = {"config": {"name": "Task One"}}

        _insert_job(
            store,
            job_id="0001" + "a" * 28,
            kind="train",
            state="COMPLETED",
            created=base_ts + 1.0,
            project_id=project["id"],
            spec=train_spec,
        )
        _insert_job(
            store,
            job_id="0002" + "b" * 28,
            kind="exploration",
            state="COMPLETED",
            created=base_ts + 2.0,
            spec=exp_spec,
        )
        _insert_job(
            store,
            job_id="0003" + "c" * 28,
            kind="task_train",
            state="COMPLETED",
            created=base_ts + 3.0,
            spec=task_spec,
        )
        _insert_job(
            store,
            job_id="0004" + "d" * 28,
            kind="task_study",
            state="COMPLETED",
            created=base_ts + 4.0,
            spec=task_spec,
        )

        # Flood newer inference jobs after the historical runs.
        for idx in range(newer_count):
            _insert_job(
                store,
                job_id=f"{idx:08x}" + "e" * 24,
                kind="inference",
                state="COMPLETED",
                created=base_ts + 100.0 + idx,
            )

        legacy = client.get(API + "/runs")
        assert legacy.status_code == 200
        legacy_list = legacy.json()
        assert isinstance(legacy_list, list)
        assert len(legacy_list) == min(200, newer_count + 4)

        exp_hist = client.get(API + "/runs/history", params={"kind": "exploration"}).json()
        assert exp_hist["total"] == 1
        assert [x["id"] for x in exp_hist["items"]] == ["0002" + "b" * 28]
        assert exp_hist["items"][0]["method"] == "kmeans"
        assert exp_hist["items"][0]["projection"] == "pca"
        assert exp_hist["has_more"] is False
        assert exp_hist["next_cursor"] is None

        task_hist_comma = client.get(
            API + "/runs/history", params={"kind": "task_train,task_study"}
        ).json()
        assert task_hist_comma["total"] == 2
        assert [x["kind"] for x in task_hist_comma["items"]] == ["task_study", "task_train"]

        task_hist_multi = client.get(
            API + "/runs/history", params=[("kind", "task_train"), ("kind", "task_study")]
        ).json()
        assert task_hist_multi == task_hist_comma

        train_hist = client.get(
            API + "/runs/history",
            params={"kind": "train", "project_id": project["id"]},
        ).json()
        assert train_hist["total"] == 1
        assert train_hist["items"][0]["id"] == "0001" + "a" * 28

        other_proj = client.get(
            API + "/runs/history",
            params={"kind": "train", "project_id": "nonexistent"},
        ).json()
        assert other_proj == {"items": [], "total": 0, "has_more": False, "next_cursor": None}


def test_equal_timestamp_ties_and_live_insert_during_pagination(tmp_path):
    with _client_local(tmp_path) as client:
        store = client.app.state.store
        same_ts = 1_700_005_000.0
        ids = [f"{i:04d}" + "f" * 28 for i in range(10)]
        for jid in ids:
            _insert_job(store, job_id=jid, kind="exploration", state="COMPLETED", created=same_ts)

        seen: list[str] = []
        cursor = None
        inserted_live = False
        while True:
            params: dict[str, object] = {"kind": "exploration", "limit": 3}
            if cursor:
                params["cursor"] = cursor
            page = client.get(API + "/runs/history", params=params).json()
            batch = [item["id"] for item in page["items"]]
            seen.extend(batch)
            if not inserted_live:
                inserted_live = True
                _insert_job(
                    store,
                    job_id="zzzz" + "0" * 28,
                    kind="exploration",
                    state="COMPLETED",
                    created=same_ts + 50.0,
                )
            if not page["has_more"]:
                assert page["next_cursor"] is None
                break
            assert page["next_cursor"]
            cursor = page["next_cursor"]

        expected_desc = sorted(ids, reverse=True)
        assert seen == expected_desc
        assert len(set(seen)) == 10


def test_history_validation_state_filters_and_export_ready(tmp_path):
    with _client_local(tmp_path) as client:
        store = client.app.state.store
        run_a = "1111" + "a" * 28
        run_b = "2222" + "b" * 28
        _insert_job(store, job_id=run_a, kind="exploration", state="COMPLETED", created=100.0)
        _insert_job(store, job_id=run_b, kind="exploration", state="QUEUED", created=200.0)
        (store.root / "runs" / run_a).mkdir(parents=True, exist_ok=True)
        (store.root / "runs" / run_a / "result.json").write_text("{}", encoding="utf-8")
        (store.root / "exports").mkdir(parents=True, exist_ok=True)
        (store.root / "exports" / f"{run_a}.zip").write_bytes(b"zip")

        active = client.get(API + "/runs/history", params={"state": "active"}).json()
        assert [x["id"] for x in active["items"]] == [run_b]

        failed = client.get(API + "/runs/history", params={"state": "FAILED"}).json()
        assert failed["total"] == 0

        detail_a = client.get(API + f"/runs/{run_a}").json()
        assert detail_a["export_ready"] is True

        (store.root / "runs" / run_b).mkdir(parents=True, exist_ok=True)
        detail_b = client.get(API + f"/runs/{run_b}").json()
        assert detail_b["export_ready"] is False

        for bad_params in (
            {"limit": 0},
            {"limit": 201},
            {"state": "BOGUS"},
            {"cursor": "not-valid-cursor"},
            {"kind": " , "},
        ):
            resp = client.get(API + "/runs/history", params=bad_params)
            assert resp.status_code == 422, (bad_params, resp.text)


def test_history_account_and_local_isolation(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    with account(app, "alice") as alice, account(app, "bob") as bob:
        store = app.state.store
        alice_id = alice.headers["X-Neuro-Account"]
        bob_id = bob.headers["X-Neuro-Account"]
        p_a = create(alice, name="Alice Proj")
        p_b = create(bob, name="Bob Proj")

        alice_run = "aaaa" + "1" * 28
        bob_run = "bbbb" + "2" * 28
        local_run = "cccc" + "3" * 28

        _insert_job(
            store,
            job_id=alice_run,
            kind="exploration",
            state="COMPLETED",
            created=10.0,
            owner_id=alice_id,
            project_id=p_a["id"],
        )
        _insert_job(
            store,
            job_id=bob_run,
            kind="exploration",
            state="COMPLETED",
            created=20.0,
            owner_id=bob_id,
            project_id=p_b["id"],
        )
        _insert_job(
            store,
            job_id=local_run,
            kind="exploration",
            state="COMPLETED",
            created=30.0,
            owner_id=None,
        )

        # Flood Alice with 220 inference jobs to ensure Alice still finds her old exploration run.
        for idx in range(220):
            _insert_job(
                store,
                job_id=f"{idx:08x}" + "9" * 24,
                kind="inference",
                state="COMPLETED",
                created=100.0 + idx,
                owner_id=alice_id,
            )

        a_hist = alice.get(API + "/runs/history", params={"kind": "exploration"}).json()
        assert a_hist["total"] == 1
        assert [x["id"] for x in a_hist["items"]] == [alice_run]

        b_hist = bob.get(API + "/runs/history", params={"kind": "exploration"}).json()
        assert b_hist["total"] == 1
        assert [x["id"] for x in b_hist["items"]] == [bob_run]

        # Alice cannot use Bob's next_cursor or view Bob's/local's runs.
        assert_denied(alice.get(API + f"/runs/{bob_run}"))
        assert_denied(bob.get(API + f"/runs/{alice_run}"))
        assert_denied(alice.get(API + f"/runs/{local_run}"))
