"""Phase 2 (#102): Visual ModelGraph support for tabular and 1D sequence PyTorch models."""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from fastapi.testclient import TestClient
import joblib
import numpy as np
import pytest

from neurostudio.api import create_app
from neurostudio.compiler import compile_project, export_run
from neurostudio.core.schema import Project
from neurostudio.core.templates import chain, template
from neurostudio.core.validation import validate
from neurostudio.docker_worker import validate_task
from neurostudio.engine import portable, preview
from neurostudio.util import file_hash


def _run_standalone(cwd: Path, script: str, *args: str) -> str:
    env = {**os.environ, "PYTHONUTF8": "1"}
    out = subprocess.check_output(
        [sys.executable, "-E", script, *args],
        cwd=cwd,
        env=env,
        timeout=90,
    )
    return out.decode("utf-8")


def _write_mixed_csv(path: Path, *, corrupt_val_test: bool = False) -> Path:
    rng = np.random.default_rng(7)
    lines = ["f1,f2,f3,cat,label"]
    cats = ["alpha", "beta", "gamma"]
    rows = []
    for idx in range(45):
        cls_id = idx % 3
        base = float(cls_id * 3)
        v1 = base + float(rng.normal(0, 0.2))
        v2 = base + float(rng.normal(0, 0.2))
        v3 = base + float(rng.normal(0, 0.2))
        cat = cats[cls_id]
        s1 = "" if idx % 9 == 0 else f"{v1:.4f}"
        rows.append([s1, f"{v2:.4f}", f"{v3:.4f}", cat, f"cls_{cls_id}"])
    if corrupt_val_test:
        for idx in range(30, 45):
            rows[idx][1] = f"{float(rows[idx][1]) + 10000.0:.4f}"
            rows[idx][2] = f"{float(rows[idx][2]) + 10000.0:.4f}"
    for r in rows:
        lines.append(",".join(r))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _make_seq_lf_transformer_project(dataset_id: str, seq_len: int, feat_dim: int, classes: int = 3) -> Project:
    data = chain(
        "data",
        [("Dataset", {}), ("Split", {}), ("Imputer", {}), ("StandardScaler", {}), ("OneHotEncoder", {})],
    )
    exp = chain("experiment", [("Train", {}), ("Evaluate", {}), ("Export", {})])
    model = chain(
        "model",
        [
            ("Input", {"shape": ["B", seq_len, feat_dim]}),
            (
                "TransformerEncoderLayer",
                {
                    "d_model": feat_dim,
                    "nhead": 1 if feat_dim % 2 else 2,
                    "dim_feedforward": 16,
                    "dropout": 0.0,
                    "activation": "relu",
                    "layer_norm_eps": 1e-5,
                    "batch_first": True,
                    "norm_first": False,
                    "bias": True,
                },
            ),
            ("ReduceMean", {"dim": 1, "keepdim": False}),
            ("Linear", {"in_features": feat_dim, "out_features": classes, "bias": True}),
            ("Output", {}),
        ],
    )
    return Project(
        name="Sequence Transformer",
        backend="torch",
        classes=classes,
        data={"dataset_id": dataset_id, "target": "label", "input_mode": "sequence_lf"},
        training={"epochs": 4, "batch_size": 8, "learning_rate": 0.01, "device": "cpu"},
        graphs=[data, model, exp],
    )


def test_102_templates_shape_inference_and_mismatch_errors(tmp_path: Path) -> None:
    for name in ("iris_mlp", "iris_seq"):
        proj = template(name)
        rep = validate(proj)
        assert rep["ok"], f"{name}: {rep['errors']}"
        out_dir = tmp_path / name
        spec = compile_project(proj, out_dir)
        assert spec["codegen_version"]
        for py in ("model.py", "runtime.py", "train.py", "evaluate.py", "inference.py"):
            ast.parse((out_dir / py).read_text(encoding="utf-8"))

    # Full 1D Conv + Pool + AdaptivePool + Flatten + Linear shape inference
    seq_conv = Project(
        name="1D ConvNet",
        backend="torch",
        classes=3,
        data={"dataset_id": "iris", "input_mode": "sequence_cl"},
        graphs=[
            chain("data", [("Dataset", {}), ("Split", {}), ("StandardScaler", {})]),
            chain(
                "model",
                [
                    ("Input", {"shape": ["B", 2, 12]}),
                    (
                        "Conv1D",
                        {
                            "in_channels": 2,
                            "out_channels": 6,
                            "kernel_size": 3,
                            "stride": 1,
                            "padding": 1,
                            "dilation": 1,
                            "groups": 1,
                            "bias": True,
                            "padding_mode": "zeros",
                        },
                    ),
                    ("ReLU", {}),
                    ("MaxPool1D", {"kernel_size": 2, "stride": 2, "padding": 0, "ceil_mode": False, "dilation": 1, "return_indices": False}),
                    ("AdaptiveAvgPool1D", {"output_size": 2}),
                    ("Flatten", {"start_dim": 1, "end_dim": -1}),
                    ("Linear", {"in_features": 12, "out_features": 3, "bias": True}),
                    ("Output", {}),
                ],
            ),
            chain("experiment", [("Train", {}), ("Evaluate", {}), ("Export", {})]),
        ],
    )
    rep_conv = validate(seq_conv)
    assert rep_conv["ok"], rep_conv["errors"]
    assert rep_conv["inferred"]["n1"]["shape"] == ["B", 6, 12]
    assert rep_conv["inferred"]["n3"]["shape"] == ["B", 6, 6]
    assert rep_conv["inferred"]["n5"]["shape"] == ["B", 12]
    assert rep_conv["inferred"]["n7"]["shape"] == ["B", 3]

    # Exact node_id reported on mismatched Linear in_features
    bad_mlp = template("iris_mlp").model_dump()
    next(n for n in bad_mlp["graphs"][1]["nodes"] if n["type"] == "Linear")["params"]["in_features"] = 99
    err_rep = validate(Project.model_validate(bad_mlp))
    assert not err_rep["ok"]
    assert any(e["code"] == "SHAPE" and e["node_id"] == "n1" for e in err_rep["errors"])

    # Exact node_id reported on mismatched Conv1D channels & GRU input_size
    bad_seq = template("iris_seq").model_dump()
    next(n for n in bad_seq["graphs"][1]["nodes"] if n["type"] == "GRU")["params"]["input_size"] = 32
    err_seq = validate(Project.model_validate(bad_seq))
    assert not err_seq["ok"]
    assert any(e["code"] == "SHAPE" and e["node_id"] == "n4" for e in err_seq["errors"])

    # Input rank check for tabular vs sequence_cl vs legacy image
    bad_rank = template("iris_mlp").model_dump()
    bad_rank["graphs"][1]["nodes"][0]["params"]["shape"] = ["B", 2, 2]
    err_rank = validate(Project.model_validate(bad_rank))
    assert not err_rank["ok"]
    assert any(e["code"] == "SHAPE" and e["node_id"] == "n0" for e in err_rank["errors"])


def test_102_leakage_guards_modality_and_docker_cpu_block(tmp_path: Path) -> None:
    # PyTorch tabular rejects preprocessing before Split (LEAKAGE)
    raw = template("iris_mlp").model_dump()
    dg = next(g for g in raw["graphs"] if g["kind"] == "data")
    dg["edges"] = [
        {"source": "n0", "target": "n2"},
        {"source": "n2", "target": "n1"},
        {"source": "n1", "target": "n3"},
        {"source": "n3", "target": "n4"},
    ]
    leak = validate(Project.model_validate(raw))
    assert not leak["ok"]
    assert any(e["code"] == "LEAKAGE" for e in leak["errors"])

    # Image PyTorch still rejects DataGraph preprocessing transforms (MODALITY)
    img_raw = template("cifar10").model_dump()
    img_dg = next(g for g in img_raw["graphs"] if g["kind"] == "data")
    img_dg["nodes"].append({"id": "n9", "type": "StandardScaler", "version": 1, "params": {}, "position": {"x": 400, "y": 100}})
    img_dg["edges"].append({"source": "n1", "target": "n9"})
    img_rep = validate(Project.model_validate(img_raw))
    assert not img_rep["ok"]
    assert any(e["code"] == "MODALITY" for e in img_rep["errors"])

    # docker-cpu worker must still block PyTorch tabular and sequence projects
    for name in ("iris_mlp", "iris_seq"):
        with pytest.raises(ValueError, match="DOCKER_CPU_ONLY"):
            validate_task("train", {"project": template(name).model_dump()})

    # API exposes iris_mlp & iris_seq templates and enforces modality per input_mode
    app = create_app(tmp_path / "ws", start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.headers["X-NeuroStudio"] = client.get("/api/v1/session").json()["token"]
        tpls = client.get("/api/v1/templates").json()
        assert "iris_mlp" in tpls and "iris_seq" in tpls

        # Legacy image torch project pointing to Iris CSV must fail with MODALITY
        bad_img = template("cifar10").model_dump()
        bad_img["data"]["dataset_id"] = "iris"
        bad_img_proj = client.post("/api/v1/projects", json=bad_img).json()
        resp = client.post(
            "/api/v1/runs",
            json={"project_id": bad_img_proj["id"], "revision": bad_img_proj["revision"]},
        )
        assert resp.status_code == 422
        assert ("MODALITY" in json.dumps(resp.json())) or ("PYTORCH_REQUIRED" in json.dumps(resp.json()))


def test_102_check_sparse_shape_before_dense_allocation(tmp_path: Path, monkeypatch) -> None:
    from types import SimpleNamespace

    import pandas as pd
    import psutil
    from scipy.sparse import issparse

    spec = compile_project(template("iris_mlp"), tmp_path / "compiled")
    frame = pd.DataFrame({"id": [f"item-{i}" for i in range(64)], "value": np.arange(64)})
    prep = portable.tabular_preprocessor(spec, frame).fit(frame)
    matrix = prep.transform(frame)
    assert issparse(matrix) and matrix.shape == (64, 65)

    # Even a narrow CSV can produce a quadratic one-hot matrix.
    def refuse_dense(*args, **kwargs):
        pytest.fail("Densified a sparse matrix incompatible with the model input")

    with monkeypatch.context() as patch:
        patch.setattr(type(matrix), "toarray", refuse_dense)
        with pytest.raises(ValueError, match="INPUT_SHAPE_MISMATCH.*65"):
            portable.transform_to_tensor_array(prep, frame, ["B", 4], "tabular")
        patch.setattr(psutil, "virtual_memory", lambda: SimpleNamespace(available=1024))
        with pytest.raises(ValueError, match="MEMORY_BUDGET"):
            portable.transform_to_tensor_array(prep, frame, ["B", 65], "tabular")

    tensor = portable.transform_to_tensor_array(prep, frame, ["B", 5, 13], "sequence_cl")
    assert tensor.shape == (64, 5, 13) and tensor.dtype == np.float32
    np.testing.assert_allclose(tensor.reshape(64, -1), matrix.toarray(), rtol=1e-6)


def test_102_torch_warns_unseen_class_can_still_receive_probability(tmp_path: Path) -> None:
    pytest.importorskip("torch")
    path = tmp_path / "unseen.csv"
    path.write_text(
        "a,b,c,d,target\n"
        + "".join(f"{i},{i+1},{i%3},{i%5},{i%2 if i < 30 else i%3}\n" for i in range(45)),
        encoding="utf-8",
    )
    desc = {
        "id": "unseen", "kind": "csv", "path": str(path), "hash": file_hash(path),
        "splits": {"train": list(range(30)), "validation": list(range(30, 39)), "test": list(range(39, 45))},
    }
    project = template("iris_mlp")
    project.data.dataset_id = desc["id"]
    project.training.epochs = 1
    run = tmp_path / "run"
    spec = compile_project(project, run / "compiled-project")
    messages = []
    portable.train(
        spec, desc, run,
        emit=lambda kind, data: messages.append(data["message"]) if kind == "log" else None,
    )
    scores = portable.inference(run, {"a": 1, "b": 2, "c": 3, "d": 4})[0]["scores"]
    assert scores[2] > 0 and sum(scores) == pytest.approx(1.0)
    warning = next(msg for msg in messages if "thiếu lớp" in msg)
    assert "vẫn có thể dự đoán" in warning and "bằng 0" not in warning


def test_102_torch_cpu_tabular_seq_train_eval_export_parity_and_no_leakage(tmp_path: Path) -> None:
    torch = pytest.importorskip("torch")
    assert torch is not None

    # 1. Tabular MLP on Iris: train -> evaluate -> inference -> export parity + stop/resume
    proj_mlp = template("iris_mlp")
    proj_mlp.training.epochs = 4
    run_mlp = tmp_path / "run_mlp"
    spec_mlp = compile_project(proj_mlp, run_mlp / "compiled-project")
    desc_iris = {"id": "iris", "kind": "iris", "name": "Iris", "hash": "iris-builtin"}

    seen = []
    with pytest.raises(portable.Stopped):
        portable.train(
            spec_mlp,
            desc_iris,
            run_mlp,
            emit=lambda k, d: seen.append(d["epoch"]) if k == "metric" else None,
            stop_requested=lambda: len(seen) >= 2,
        )
    assert seen == [1, 2]
    assert (run_mlp / "preprocessor.joblib").is_file()

    proj_mlp.training.epochs = 5
    run_mlp2 = tmp_path / "run_mlp_resumed"
    spec_mlp2 = compile_project(proj_mlp, run_mlp2 / "compiled-project")
    resumed_seen = []
    portable.train(
        spec_mlp2,
        desc_iris,
        run_mlp2,
        emit=lambda k, d: resumed_seen.append(d["epoch"]) if k == "metric" else None,
        resume=run_mlp / "last.pt",
    )
    assert resumed_seen == [3, 4, 5]
    val_eval = json.loads((run_mlp2 / "evaluation.json").read_text(encoding="utf-8"))
    holdout_eval = portable.evaluate_holdout(spec_mlp2, desc_iris, run_mlp2)
    assert val_eval["accuracy"] >= 0.0
    assert holdout_eval["split"] == "test"

    # Preview works on tabular PyTorch using train-only preprocessor
    prev = preview.preview(spec_mlp2, desc_iris)
    assert prev["kind"] == "tabular"
    assert prev["total_features"] == 4

    sample_rows = [
        {
            "sepal length (cm)": 5.1,
            "sepal width (cm)": 3.5,
            "petal length (cm)": 1.4,
            "petal width (cm)": 0.2,
        },
        {
            "sepal length (cm)": 6.7,
            "sepal width (cm)": 3.0,
            "petal length (cm)": 5.2,
            "petal width (cm)": 2.3,
        },
    ]
    inapp_pred = portable.inference(run_mlp2, sample_rows)
    row_err_pred = portable.inference(
        run_mlp2,
        [sample_rows[0], {"sepal length (cm)": "not_a_number", "sepal width (cm)": 3.0, "petal length (cm)": 1.4, "petal width (cm)": 0.2}],
        row_errors=True,
    )
    assert len(row_err_pred) == 2
    assert row_err_pred[0]["label"] == inapp_pred[0]["label"]
    assert "error" in row_err_pred[1]

    # A valid JSON number can overflow after preprocessing casts it to float32.
    huge = {**sample_rows[0], "sepal length (cm)": 1e150}
    mixed = [sample_rows[0], huge, {}, sample_rows[1]]
    with np.errstate(over="raise"):
        results = portable.inference(run_mlp2, mixed, row_errors=True)
    assert results[1] == {"error": "INFERENCE_NUMERIC_RANGE"}
    assert results[2]["error"].startswith("INFERENCE_MISSING_COLUMN")
    for result, expected in zip((results[0], results[3]), inapp_pred, strict=True):
        assert result["label"] == expected["label"]
        np.testing.assert_allclose(result["scores"], expected["scores"], atol=1e-6)
    with pytest.raises(ValueError, match="NONFINITE"):
        portable.inference(run_mlp2, [sample_rows[0], huge])

    archive_mlp = export_run(run_mlp2, tmp_path / "export_mlp")
    extracted_mlp = tmp_path / "unzipped_mlp"
    with ZipFile(archive_mlp) as z:
        z.extractall(extracted_mlp)
    assert (extracted_mlp / "artifacts" / "preprocessor.joblib").is_file()
    assert (extracted_mlp / "artifacts" / "sample.json").is_file()
    assert not (extracted_mlp / "artifacts" / "sample.npy").exists()

    # Run standalone export test + CLI inference and verify numerical parity
    sample_file = tmp_path / "mlp_input.json"
    sample_file.write_text(json.dumps(sample_rows), encoding="utf-8")
    cli_pred = json.loads(_run_standalone(extracted_mlp, "inference.py", "--input", str(sample_file)))
    assert len(cli_pred) == 2
    for a, b in zip(inapp_pred, cli_pred, strict=True):
        assert a["label"] == b["label"]
        assert max(abs(x - y) for x, y in zip(a["scores"], b["scores"], strict=True)) < 1e-6
    cli_default = json.loads(_run_standalone(extracted_mlp, "inference.py"))
    assert cli_default and abs(sum(cli_default[0]["scores"]) - 1.0) < 1e-4
    cli_eval = json.loads(_run_standalone(extracted_mlp, "evaluate.py"))
    assert abs(cli_eval["accuracy"] - holdout_eval["accuracy"]) < 1e-6

    # 2. 1D sequence Conv1D + GRU on Iris
    proj_seq = template("iris_seq")
    proj_seq.training.epochs = 4
    run_seq = tmp_path / "run_seq"
    spec_seq = compile_project(proj_seq, run_seq / "compiled-project")
    portable.train(spec_seq, desc_iris, run_seq)
    seq_inapp = portable.inference(run_seq, sample_rows)
    assert portable.inference(run_seq, [huge, huge], row_errors=True) == [
        {"error": "INFERENCE_NUMERIC_RANGE"},
        {"error": "INFERENCE_NUMERIC_RANGE"},
    ]
    archive_seq = export_run(run_seq, tmp_path / "export_seq")
    extracted_seq = tmp_path / "unzipped_seq"
    with ZipFile(archive_seq) as z:
        z.extractall(extracted_seq)
    cli_seq = json.loads(_run_standalone(extracted_seq, "inference.py", "--input", str(sample_file)))
    assert seq_inapp[0]["label"] == cli_seq[0]["label"]
    assert max(abs(x - y) for x, y in zip(seq_inapp[0]["scores"], cli_seq[0]["scores"], strict=True)) < 1e-6

    # 3. Sequence_lf Transformer on mixed numeric+categorical CSV with missing values + leakage audit
    csv_clean = _write_mixed_csv(tmp_path / "mixed_clean.csv", corrupt_val_test=False)
    csv_dirty = _write_mixed_csv(tmp_path / "mixed_dirty.csv", corrupt_val_test=True)
    # Use identical explicit splits on both so only val/test values differ wildly (+10000)
    explicit = {"train": list(range(30)), "validation": list(range(30, 38)), "test": list(range(38, 45))}
    desc_clean = {
        "id": "mixed_clean",
        "kind": "csv",
        "name": "Mixed",
        "path": str(csv_clean),
        "hash": file_hash(csv_clean),
        "splits": explicit,
    }
    desc_dirty = {**desc_clean, "id": "mixed_dirty", "path": str(csv_dirty), "hash": file_hash(csv_dirty)}

    # 3 numeric + 3 one-hot categories = 6 features -> shape [B, 3, 2]
    proj_lf = _make_seq_lf_transformer_project("mixed_clean", seq_len=3, feat_dim=2, classes=3)
    assert validate(proj_lf)["ok"]
    run_clean = tmp_path / "run_clean"
    run_dirty = tmp_path / "run_dirty"
    spec_clean = compile_project(proj_lf, run_clean / "compiled-project")
    portable.train(spec_clean, desc_clean, run_clean)
    portable.train(spec_clean, desc_dirty, run_dirty)

    prep_clean = joblib.load(run_clean / "preprocessor.joblib")
    prep_dirty = joblib.load(run_dirty / "preprocessor.joblib")
    num_pipe_clean = prep_clean.named_steps["preprocess"].named_transformers_["numeric"]
    num_pipe_dirty = prep_dirty.named_steps["preprocess"].named_transformers_["numeric"]
    np.testing.assert_allclose(num_pipe_clean.named_steps["impute"].statistics_, num_pipe_dirty.named_steps["impute"].statistics_)
    np.testing.assert_allclose(num_pipe_clean.named_steps["scale"].mean_, num_pipe_dirty.named_steps["scale"].mean_)
    np.testing.assert_allclose(num_pipe_clean.named_steps["scale"].scale_, num_pipe_dirty.named_steps["scale"].scale_)

    # Also test row inference + export on mixed categorical + missing input
    mixed_row = [{"f1": None, "f2": 0.1, "f3": 0.2, "cat": "alpha"}]
    pred_mixed = portable.inference(run_clean, mixed_row)
    assert pred_mixed and pred_mixed[0]["label"] in {"cls_0", "cls_1", "cls_2"}

    # Missing Imputer on NaN data must raise NONFINITE
    no_imp = _make_seq_lf_transformer_project("mixed_clean", seq_len=3, feat_dim=2, classes=3).model_dump()
    no_imp["graphs"][0] = chain("data", [("Dataset", {}), ("Split", {}), ("StandardScaler", {}), ("OneHotEncoder", {})])
    spec_no_imp = compile_project(Project.model_validate(no_imp), tmp_path / "no_imp_compiled")
    with pytest.raises(ValueError, match="NONFINITE"):
        portable.train(spec_no_imp, desc_clean, tmp_path / "run_no_imp")
