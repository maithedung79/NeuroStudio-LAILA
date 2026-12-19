"""#187: declared forecast horizons cannot conceal a target across split bounds."""

from io import BytesIO
import json
import math
import sys
import time
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pytest

from neurostudio.advanced_schema import TaskTraining
from neurostudio.api import create_app
from neurostudio.engine import tasks
from neurostudio.task_datasets import create_series_csv


def series(tmp_path, horizon=3):
    csv = tmp_path / "source.csv"
    csv.write_text("value\n" + "".join(f"{i}\n" for i in range(100)))
    path = create_series_csv(csv, tmp_path / "series", window=4, horizon=horizon)
    return path, json.loads(path.read_text())


def hidden_target(data, end):
    data["splits"]["train"].append(dict(
        values=[64, 65, 66, 67], target=70, label=0,
        source_start=64, source_end=end,
    ))


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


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


def import_manifest(client, data):
    archive = BytesIO()
    with ZipFile(archive, "w") as bundle:
        bundle.writestr("manifest.json", json.dumps(data))
    return completed(client, client.post(
        "/api/v1/tasks/datasets/import",
        files={"file": ("series.zip", archive.getvalue(), "application/zip")},
    ))


@pytest.mark.parametrize("end", [69, 70])
def test_declared_horizon_cannot_hide_a_target_in_validation(tmp_path, end):
    path, data = series(tmp_path)
    hidden_target(data, end)
    with pytest.raises(ValueError, match="SERIES_TIME"):
        tasks.load_dataset(write(path, data))


@pytest.mark.parametrize("delta", [-1, 1])
def test_source_end_matches_horizon_even_away_from_split_boundary(tmp_path, delta):
    path, data = series(tmp_path)
    data["splits"]["train"][0]["source_end"] += delta
    with pytest.raises(ValueError, match="SERIES_TIME"):
        tasks.load_dataset(write(path, data))


@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("horizon", [0, -1, True, False, None, 1.0, "3"])
def test_declared_horizon_is_a_positive_integer(tmp_path, horizon, indexed):
    path, data = series(tmp_path)
    data["source"]["horizon"] = horizon
    if not indexed:
        for rows in data["splits"].values():
            for row in rows:
                row.pop("source_start")
                row.pop("source_end")
    with pytest.raises(ValueError, match="SERIES_TIME.*horizon"):
        tasks.load_dataset(write(path, data))


def test_missing_source_uses_legacy_one_step_default(tmp_path):
    path, data = series(tmp_path, horizon=1)
    data.pop("source")
    assert tasks.load_dataset(write(path, data))["chronology_checked"] is True


@pytest.mark.parametrize("end", [None, 69, 70])
def test_zip_worker_rejects_inconsistent_or_overlapping_targets_before_publish(tmp_path, end):
    _, data = series(tmp_path)
    assert data["splits"]["train"][-1]["source_end"] == 69
    assert data["splits"]["validation"][0]["source_start"] == 70
    if end is not None:
        hidden_target(data, end)
    app = create_app(tmp_path / "workspace", engine_python=sys.executable)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers["X-NeuroStudio"] = app.state.token
        before = client.get("/api/v1/datasets").json()
        before_tasks = client.get("/api/v1/tasks/catalog").json()["datasets"]
        job = import_manifest(client, data)
        if end is None:
            assert job["state"] == "COMPLETED", job.get("error")
            assert job["result"]["dataset"]["source"]["horizon"] == 3
        else:
            assert job["state"] == "FAILED", job
            assert "SERIES_TIME" in job["error"]
            assert not job.get("result")
            assert client.get("/api/v1/datasets").json() == before
            assert client.get("/api/v1/tasks/catalog").json()["datasets"] == before_tasks
            assert not (tmp_path / "workspace" / "runs" / job["id"] / "result.json").exists()


@pytest.mark.parametrize("horizon", [1, 3])
@pytest.mark.parametrize("legacy", [False, True])
def test_valid_and_legacy_zip_train_and_holdout_with_honest_audit(tmp_path, horizon, legacy):
    pytest.importorskip("torch")
    _, data = series(tmp_path, horizon)
    if legacy:
        for rows in data["splits"].values():
            for row in rows:
                row.pop("source_start")
                row.pop("source_end")
    workspace = tmp_path / "workspace"
    app = create_app(workspace, engine_python=sys.executable)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers["X-NeuroStudio"] = app.state.token
        imported = import_manifest(client, data)
        assert imported["state"] == "COMPLETED", imported.get("error")
        trained = completed(client, client.post("/api/v1/tasks/train", json=dict(
            task="time_series", model="linear_forecaster", device="cpu",
            dataset_id=imported["result"]["dataset"]["id"], epochs=1,
            batch_size=8, metrics=["rmse"], primary_metric="rmse",
        )))
        assert trained["state"] == "COMPLETED", trained.get("error")
        run = workspace / "runs" / trained["id"]
        assert json.loads((run / "config.json").read_text())["series_scaler"]["horizon"] == horizon
        assert json.loads((run / "data-audit.json").read_text())["chronology_checked"] is (not legacy)
        evaluated = completed(client, client.post("/api/v1/tasks/" + trained["id"] + "/evaluate"))
        assert evaluated["state"] == "COMPLETED", evaluated.get("error")
        assert math.isfinite(json.loads((run / "test-evaluation.json").read_text())["rmse"])


def test_invalid_interval_stops_before_model_creation(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    path, data = series(tmp_path)
    hidden_target(data, 69)
    write(path, data)
    config = TaskTraining.model_validate(dict(
        dataset_id="fixture", task="time_series", model="linear_forecaster",
        device="cpu", epochs=1,
    )).model_dump()

    def forbidden(*args, **kwargs):
        pytest.fail("Model creation must not run for an invalid source interval")

    monkeypatch.setattr(tasks, "make_model", forbidden)
    output = tmp_path / "run"
    with pytest.raises(ValueError, match="SERIES_TIME"):
        tasks.train(config, path, output)
    assert not (output / "config.json").exists()
