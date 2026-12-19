"""Acceptance for #185 after integrating #179 with #197."""

import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from neurostudio.api import create_app


def completed(client, response):
    assert response.status_code == 200, response.text
    job = response.json()
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        current = client.get("/api/v1/runs/" + job["id"]).json()
        if current["state"] in {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}:
            return current
        time.sleep(0.05)
    pytest.fail("Worker did not finish")


@pytest.mark.parametrize("operation", ["profile", "deduplicate", "exploration"])
@pytest.mark.parametrize("changed", [False, True])
def test_all_csv_readers_validate_imported_source_at_execution(
    tmp_path, operation, changed
):
    app = create_app(tmp_path, engine_python=sys.executable)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers["X-NeuroStudio"] = app.state.token
        original = "x,target\n" + "".join(f"{i},{i % 2}\n" for i in range(30))
        imported = completed(
            client,
            client.post(
                "/api/v1/datasets/import",
                files={"file": ("source.csv", original.encode())},
            ),
        )
        assert imported["state"] == "COMPLETED", imported.get("error")
        dataset = imported["result"]["dataset"]
        before = client.get("/api/v1/datasets").json()
        if changed:
            Path(dataset["path"]).write_text(
                "x,target\n" + "".join(f"{i},{i % 2}\n" for i in range(60)) + "0,0\n",
                encoding="utf-8",
            )
        if operation == "exploration":
            response = client.post(
                "/api/v1/exploration",
                json={
                    "dataset_id": dataset["id"],
                    "method": "kmeans",
                    "clusters": 2,
                    "projection": "pca",
                },
            )
        else:
            response = client.post(
                f"/api/v1/datasets/{dataset['id']}/{operation}", json={}
            )
        job = completed(client, response)
        if changed:
            assert job["state"] == "FAILED", job
            assert "DATASET_CHANGED" in job["error"]
            assert not job.get("result")
            assert client.get("/api/v1/datasets").json() == before
            assert not (tmp_path / "runs" / job["id"] / "result.json").exists()
        else:
            assert job["state"] == "COMPLETED", job.get("error")
            if operation == "exploration":
                assert job["result"]["metrics"]["samples"] == 30
            elif operation == "profile":
                assert job["result"]["rows"] == 30
            else:
                assert job["result"]["dataset"]["removed_rows"] == 0
                assert job["result"]["profile"]["rows"] == 30
