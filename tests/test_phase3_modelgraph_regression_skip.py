"""Phase 3 (#112): PyTorch ModelGraph regression, residual Add/Concatenate skip templates, and export parity."""

from __future__ import annotations

import ast
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from fastapi.testclient import TestClient
import numpy as np
import pytest

from neurostudio.api import create_app
from neurostudio.compiler import compile_project, export_run
from neurostudio.core.templates import template
from neurostudio.core.validation import validate
from neurostudio.engine import portable

HAS_TORCH = importlib.util.find_spec("torch") is not None


def test_phase3_templates_validate_and_compile_without_torch(tmp_path: Path) -> None:
    for name in ("iris_res_mlp", "iris_concat_mlp", "diabetes_mlp", "diabetes_seq_reg"):
        proj = template(name)
        report = validate(proj)
        assert report["ok"], f"{name}: {report['errors']}"
        out_dir = tmp_path / name
        spec = compile_project(proj, out_dir)
        model_py = (out_dir / "model.py").read_text(encoding="utf-8")
        ast.parse(model_py)
        if name == "iris_res_mlp":
            assert " + " in model_py
        if name == "iris_concat_mlp":
            assert "torch.cat" in model_py
        if proj.task == "regression":
            out_node = next(
                n for g in spec["graphs"] if g["kind"] == "model" for n in g["nodes"] if n["type"] == "Output"
            )
            assert report["inferred"][out_node["id"]]["shape"] == ["B", 1]


def test_torch_regression_validation_rejects_mismatched_output_loss_and_image_mode() -> None:
    bad_out = template("diabetes_mlp").model_copy(deep=True)
    model_graph = next(g for g in bad_out.graphs if g.kind == "model")
    head = next(n for n in model_graph.nodes if n.type == "Linear" and n.params.get("out_features") == 1)
    head.params["out_features"] = 3
    rep_out = validate(bad_out)
    assert not rep_out["ok"]
    assert any(err["code"] == "SHAPE" and "['B', 1]" in err["message"] for err in rep_out["errors"])

    bad_loss = template("diabetes_mlp").model_copy(deep=True)
    bad_loss.training.loss = "cross_entropy"
    rep_loss = validate(bad_loss)
    assert not rep_loss["ok"]
    assert any(err["code"] == "LOSS_TASK_MISMATCH" for err in rep_loss["errors"])

    bad_mode = template("cifar10").model_copy(deep=True)
    bad_mode.task = "regression"
    bad_mode.training.loss = "mse"
    rep_mode = validate(bad_mode)
    assert not rep_mode["ok"]
    assert any(err["code"] == "TASK_BACKEND" for err in rep_mode["errors"])


def test_templates_endpoint_lists_phase3_architectures(tmp_path: Path) -> None:
    app = create_app(tmp_path, accounts=False, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        tok = client.get("/api/v1/session").json()["token"]
        tpls = client.get("/api/v1/templates", headers={"X-NeuroStudio": tok}).json()
        assert {"iris_res_mlp", "iris_concat_mlp", "diabetes_mlp", "diabetes_seq_reg"} <= set(tpls)
        assert tpls["diabetes_mlp"]["task"] == "regression"
        assert tpls["diabetes_mlp"]["backend"] == "torch"


@pytest.mark.skipif(not HAS_TORCH, reason="Requires PyTorch CPU engine")
@pytest.mark.parametrize(
    ("template_name", "loss_override"),
    [
        ("diabetes_mlp", "mse"),
        ("diabetes_mlp", "l1"),
        ("diabetes_seq_reg", "huber"),
        ("iris_res_mlp", "auto"),
        ("iris_concat_mlp", "auto"),
    ],
)
def test_pytorch_regression_and_skip_train_eval_export_parity(
    tmp_path: Path, template_name: str, loss_override: str
) -> None:
    proj = template(template_name).model_copy(deep=True)
    proj.training.epochs = 3
    proj.training.loss = loss_override
    run_dir = tmp_path / f"{template_name}_{loss_override}"
    spec = compile_project(proj, run_dir / "compiled-project")
    ds_id = proj.data.dataset_id
    descriptor = {"kind": ds_id, "name": ds_id.title(), "hash": ds_id}

    events: list[tuple[str, dict]] = []
    val_eval = portable.train(
        spec,
        descriptor,
        run_dir,
        emit=lambda kind, payload: events.append((kind, payload)),
    )
    metric_events = [payload for kind, payload in events if kind == "metric"]
    assert len(metric_events) == 3

    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["completed"] is True
    assert manifest["backend"] == "torch"
    assert (run_dir / "preprocessor.joblib").is_file()
    assert (run_dir / "model.safetensors").is_file()

    test_eval = portable.evaluate_holdout(spec, descriptor, run_dir, save=True)
    if proj.task == "regression":
        assert val_eval["task"] == "regression"
        assert test_eval["task"] == "regression"
        assert math.isfinite(val_eval["rmse"]) and math.isfinite(val_eval["mae"]) and math.isfinite(val_eval["r2"])
        assert math.isfinite(test_eval["rmse"]) and math.isfinite(test_eval["mae"]) and math.isfinite(test_eval["r2"])
        assert "val_rmse" in metric_events[-1] and "val_r2" in metric_events[-1]
    else:
        assert math.isfinite(val_eval["accuracy"]) and 0.0 <= val_eval["accuracy"] <= 1.0
        assert math.isfinite(test_eval["accuracy"]) and 0.0 <= test_eval["accuracy"] <= 1.0

    # Inference parity: live portable.inference vs exported standalone CLI and pytest.
    live_preds = portable.inference(run_dir)
    assert len(live_preds) == 1
    if proj.task == "regression":
        assert isinstance(live_preds[0]["value"], float) and math.isfinite(live_preds[0]["value"])
    else:
        assert live_preds[0]["label"] and abs(sum(live_preds[0]["scores"]) - 1.0) < 1e-4

    export_dir = tmp_path / f"export_{template_name}_{loss_override}"
    zip_path = export_run(run_dir, export_dir)
    assert zip_path.is_file()
    unpack_dir = tmp_path / f"unpack_{template_name}_{loss_override}"
    with ZipFile(zip_path) as zf:
        zf.extractall(unpack_dir)

    env = {**os.environ, "PYTHONUTF8": "1"}
    cli_out = subprocess.check_output(
        [sys.executable, "-E", "inference.py"],
        cwd=unpack_dir,
        env=env,
        text=True,
        timeout=90,
    )
    cli_preds = json.loads(cli_out)
    assert len(cli_preds) == 1
    if proj.task == "regression":
        assert np.isclose(cli_preds[0]["value"], live_preds[0]["value"], atol=1e-5)
    else:
        assert cli_preds[0]["label"] == live_preds[0]["label"]

    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_inference.py"],
        cwd=unpack_dir,
        env=env,
        check=True,
        timeout=90,
    )


@pytest.mark.skipif(not HAS_TORCH, reason="Requires PyTorch CPU engine")
def test_custom_regression_loss_pairs_rows_without_broadcast():
    import torch
    from neurostudio.engine.objectives import loss_value

    prediction = torch.tensor([[1.0], [4.0]])
    target = torch.tensor([1.0, 4.0])
    config = {"loss": "custom", "loss_code": "def custom_loss(p, y): return ((p - y)**2).mean()"}
    assert loss_value(prediction, target, config, "regression").item() == 0
    with pytest.raises(ValueError, match="REGRESSION_SHAPE"):
        loss_value(prediction, target[:1], config, "regression")


@pytest.mark.skipif(not HAS_TORCH, reason="Requires PyTorch CPU engine")
@pytest.mark.parametrize("name", ["diabetes_mlp", "iris_res_mlp"])
def test_phase3_resume_starts_after_last_saved_epoch(tmp_path, name):
    project = template(name)
    project.training.epochs = 3
    first, resumed = tmp_path / "first", tmp_path / "resumed"
    ds = project.data.dataset_id
    descriptor = {"id": ds, "kind": ds, "name": ds.title(), "hash": ds}
    epochs = []

    def record(kind, data):
        if kind == "metric":
            epochs.append(data["epoch"])

    with pytest.raises(portable.Stopped):
        portable.train(compile_project(project, first / "compiled-project"), descriptor, first,
                       emit=record, stop_requested=lambda: len(epochs) == 1)
    assert epochs == [1]
    result = portable.train(compile_project(project, resumed / "compiled-project"), descriptor,
                            resumed, emit=record, resume=first / "last.pt")
    assert epochs == [1, 2, 3]
    metric = "rmse" if project.task == "regression" else "accuracy"
    assert math.isfinite(result[metric])
