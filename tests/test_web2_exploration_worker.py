"""Isolated Docker CPU & broker wire contract tests for tabular exploration (#98)."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile

import pytest

from neurostudio import broker, broker_client, docker_worker, isolated, quota, transport
from neurostudio.api import create_app
from test_account_workspace import API, account, assert_denied


EXPLORE_CSV = (
    "f1,f2,cat_col,target\n"
    + "\n".join(
        f"{(i % 6) * 1.1:.2f},{((i * 3) % 7) * 0.9:.2f},{'gA' if i % 2 == 0 else 'gB'},{'cls0' if i < 12 else 'cls1'}"
        for i in range(24)
    )
    + "\n"
)


def _run_wire(iso_root: Path, ws, job: dict, stage: Path, allowance=None):
    task, files = broker_client.prepare(ws, job)
    assert "run_directory" not in task and "output_directory" not in task
    if task.get("dataset", {}).get("kind") == "csv":
        assert "path" not in task["dataset"]

    pipe_in = io.BytesIO()
    transport.send(pipe_in, task)
    transport.send_files(pipe_in, files)
    pipe_in.seek(0)
    pipe_out = io.BytesIO()
    isolated.execute(iso_root, pipe_in, pipe_out, job["kind"], job["id"])
    pipe_out.seek(0)

    received = set()
    while True:
        frame = transport.receive(pipe_out, transport.EVENT_BYTES)
        if frame.get("type") != "event":
            received = transport.receive_files(
                pipe_out,
                stage,
                transport.output_files(job["kind"]),
                first=frame,
                allowance=allowance,
            )
            break
    assert received
    broker_client.validate_result(ws, job, stage, received)
    out = docker_worker.child(ws.root.resolve(), "runs", job["id"])
    for name in received:
        os.replace(stage / name, out / name)
    docker_worker.publish(ws, job)
    ws.state(job["id"], "COMPLETED")
    return received


def test_exploration_validate_task_and_broker_hardening():
    valid_spec = {
        "config": {
            "dataset_id": "iris",
            "target": "target",
            "features": [],
            "method": "kmeans",
            "projection": "pca",
            "clusters": 3,
            "sample_limit": 100,
            "seed": 42,
        },
        "dataset": {"id": "iris", "kind": "iris"},
    }
    docker_worker.validate_task("exploration", valid_spec)
    docker_worker.validate_task(
        "exploration",
        {
            **valid_spec,
            "config": {**valid_spec["config"], "method": "dbscan", "projection": "tsne", "perplexity": 10},
            "dataset": {"id": "a" * 32, "kind": "csv"},
        },
    )
    docker_worker.validate_task("exploration_export", {"run_directory": "/ignored", "output_directory": "/ignored"})

    # Reject images, UMAP, out-of-range parameters, and extra fields
    with pytest.raises(ValueError, match="DOCKER_CPU_ONLY"):
        docker_worker.validate_task(
            "exploration",
            {**valid_spec, "dataset": {"id": "img1", "kind": "images"}},
        )
    with pytest.raises(ValueError, match="DOCKER_CPU_ONLY"):
        docker_worker.validate_task(
            "exploration",
            {**valid_spec, "config": {**valid_spec["config"], "projection": "umap"}},
        )
    with pytest.raises(ValueError, match="EXPLORATION_INVALID"):
        docker_worker.validate_task(
            "exploration",
            {**valid_spec, "config": {**valid_spec["config"], "clusters": 999}},
        )

    for kind in ("exploration", "exploration_export"):
        cmd = broker.create_args("img", "managed", kind, "b" * 32)
        assert {
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--user=65532:65532",
            "--security-opt=no-new-privileges",
            "--memory=2g",
            "--memory-swap=2g",
            "--cpus=2",
            "--pids-limit=128",
        } <= set(cmd)
        assert not any("bind" in arg or "mount" in arg for arg in cmd)


def test_exploration_and_export_wire_roundtrip_and_isolation(tmp_path):
    app = create_app(tmp_path / "ws", accounts=True, engine_python=sys.executable)
    store = app.state.store
    with account(app, "alice") as a, account(app, "bob") as b:
        owner_a = a.headers["X-Neuro-Account"]
        ws_a = store.for_owner(owner_a)

        # Import a CSV for Alice via the real API worker so it has a real hash and path.
        imp = a.post(
            API + "/datasets/import",
            files={"file": ("segments.csv", EXPLORE_CSV.encode("utf-8"))},
        )
        assert imp.status_code == 200
        imp_id = imp.json()["id"]
        deadline = time.monotonic() + 20
        while True:
            imp_job = a.get(f"{API}/runs/{imp_id}").json()
            if imp_job["state"] == "COMPLETED":
                break
            assert imp_job["state"] != "FAILED", imp_job.get("error")
            assert time.monotonic() < deadline
            time.sleep(0.05)
        ds_id = imp_job["result"]["dataset"]["id"]

        # Close background loop before running deterministic wire simulation for exploration + export.
        app.state.supervisor.close()

        for ds_kind, desc, proj in (
            ("iris", ws_a.dataset("iris"), "pca"),
            ("csv", ws_a.dataset(ds_id), "tsne"),
        ):
            cfg = {
                "dataset_id": desc["id"],
                "target": "target",
                "features": [],
                "method": "kmeans" if ds_kind == "iris" else "agglomerative",
                "projection": proj,
                "clusters": 3 if ds_kind == "iris" else 2,
                "eps": 0.5,
                "min_samples": 5,
                "neighbors": 15,
                "perplexity": 8.0 if proj == "tsne" else 30.0,
                "sample_limit": 50 if ds_kind == "iris" else 24,
                "seed": 42,
            }
            exp_job = ws_a.enqueue("exploration", {"config": cfg, "dataset": desc, "timeout_seconds": 600})
            (store.root / "runs" / exp_job["id"]).mkdir(parents=True, exist_ok=True)
            iso_work = tmp_path / f"iso-{ds_kind}"
            iso_work.mkdir()
            stage = tmp_path / f"stage-{ds_kind}"
            stage.mkdir()
            _run_wire(iso_work, ws_a, exp_job, stage)

            run_data = a.get(f"{API}/runs/{exp_job['id']}").json()
            assert run_data["state"] == "COMPLETED"
            assert run_data["result"]["method"] == cfg["method"]
            assert run_data["result"]["projection"] == cfg["projection"]
            assert len(run_data["result"]["points"]) == cfg["sample_limit"]
            assert (store.root / "runs" / exp_job["id"] / "clusters.csv").is_file()
            ds_src = json.loads(
                (store.root / "runs" / exp_job["id"] / "dataset-source.json").read_text(encoding="utf-8")
            )
            assert "path" not in ds_src and "/work" not in json.dumps(ds_src)

            # Submit & execute exploration_export through wire + publish.
            export_req = a.post(f"{API}/exploration/{exp_job['id']}/export")
            assert export_req.status_code == 200
            exp_export = export_req.json()
            assert exp_export["parent_id"] == exp_job["id"]
            assert_denied(b.post(f"{API}/exploration/{exp_job['id']}/export"))

            iso_exp = tmp_path / f"iso-exp-{ds_kind}"
            iso_exp.mkdir()
            stage_exp = tmp_path / f"stage-exp-{ds_kind}"
            stage_exp.mkdir()
            _run_wire(iso_exp, ws_a, exp_export, stage_exp)

            assert_denied(b.get(f"{API}/runs/{exp_job['id']}/download"))
            dl = a.get(f"{API}/runs/{exp_job['id']}/download")
            assert dl.status_code == 200
            unpack = tmp_path / f"unpack-{ds_kind}"
            with zipfile.ZipFile(io.BytesIO(dl.content)) as zf:
                assert {
                    "clusters.csv",
                    "result.json",
                    "pipeline.joblib",
                    "inference.py",
                    "manifest.json",
                } <= set(zf.namelist())
                zf.extractall(unpack)

            # Verify standalone CLI inference.py parity for PCA + KMeans export
            if ds_kind == "iris":
                cli_clusters = json.loads(
                    subprocess.check_output(
                        [sys.executable, "-E", "inference.py", "--input", "sample.json"],
                        cwd=unpack,
                        timeout=60,
                    )
                )
                assert len(cli_clusters) == 2
                cli_proj = json.loads(
                    subprocess.check_output(
                        [sys.executable, "-E", "inference.py", "--input", "sample.json", "--project"],
                        cwd=unpack,
                        timeout=60,
                    )
                )
                assert len(cli_proj["projection"]) == 2 and "x" in cli_proj["projection"][0]

            # Tight allowance rejects over-budget worker result BEFORE publishing
            over_job = ws_a.enqueue(
                "exploration_export",
                {"run_directory": str(store.root / "runs" / exp_job["id"])},
                parent=exp_job["id"],
            )
            (store.root / "runs" / over_job["id"]).mkdir(parents=True, exist_ok=True)
            iso_over = tmp_path / f"iso-over-{ds_kind}"
            iso_over.mkdir()
            stage_over = tmp_path / f"stage-over-{ds_kind}"
            stage_over.mkdir()
            with pytest.raises(quota.StorageFull, match="bytes"):
                _run_wire(iso_over, ws_a, over_job, stage_over, allowance=(1024, 10))
            ws_a.state(over_job["id"], "FAILED", "STORAGE_LIMIT")


def _wait_broker_job(client, job_id: str, *, label: str, timeout: float | None = None) -> dict:
    """Wait for a single broker job with its own fresh deadline and clear timeout diagnostics."""
    budget = (
        float(os.environ.get("NEUROSTUDIO_TEST_BROKER_JOB_TIMEOUT", "120"))
        if timeout is None
        else float(timeout)
    )
    deadline = time.monotonic() + budget
    last: dict = {}
    while True:
        last = client.get(f"{API}/runs/{job_id}").json()
        if last.get("state") == "COMPLETED":
            return last
        if last.get("state") in {"FAILED", "CANCELLED", "INTERRUPTED"}:
            raise AssertionError(
                f"{label} job {job_id} ended with state={last.get('state')!r}: {last.get('error')!r}"
            )
        if time.monotonic() >= deadline:
            raise AssertionError(
                f"{label} job {job_id} timed out after {budget:.1f}s "
                f"(last state={last.get('state')!r}, error={last.get('error')!r})"
            )
        time.sleep(0.1)


def test_wait_broker_job_reports_last_state_on_timeout():
    class _FakeResp:
        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    class _FakeClient:
        def __init__(self, payload):
            self._payload = payload

        def get(self, _url):
            return _FakeResp(self._payload)

    with pytest.raises(AssertionError, match=r"export job j1 timed out.*last state='RUNNING'"):
        _wait_broker_job(_FakeClient({"id": "j1", "state": "RUNNING", "error": None}), "j1", label="export", timeout=0.05)

    with pytest.raises(AssertionError, match=r"exploration job j2 ended with state='FAILED'.*OOM"):
        _wait_broker_job(_FakeClient({"id": "j2", "state": "FAILED", "error": "OOM"}), "j2", label="exploration", timeout=1.0)


@pytest.mark.skipif(
    not os.environ.get("NEUROSTUDIO_TEST_BROKER"), reason="Needs a Linux broker"
)
def test_exploration_and_export_over_real_linux_broker(tmp_path):
    app = create_app(
        tmp_path,
        accounts=True,
        worker_socket=os.environ["NEUROSTUDIO_TEST_BROKER"],
    )
    with account(app, "alice") as a, account(app, "bob") as b:
        job = a.post(
            API + "/exploration",
            json={"dataset_id": "iris", "method": "kmeans", "projection": "pca", "clusters": 3},
        ).json()
        state = _wait_broker_job(a, job["id"], label="exploration")
        assert len(state["result"]["points"]) == 150
        exp = a.post(f"{API}/exploration/{job['id']}/export").json()
        exp_state = _wait_broker_job(a, exp["id"], label="exploration_export")
        assert_denied(b.get(exp_state["result"]["url"]))
        assert a.get(exp_state["result"]["url"]).status_code == 200
