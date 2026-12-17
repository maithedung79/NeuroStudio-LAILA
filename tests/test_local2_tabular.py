"""Automated verification for Local 2 issues (#51-#55): data, splits, graph validation, runs, and export parity."""

from __future__ import annotations

import json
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
from neurostudio.core.templates import template
from neurostudio.core.validation import validate
from neurostudio.engine.data import profile
from neurostudio.engine.exploration import frame_data
from neurostudio.engine.portable import (
    audit_duplicate_splits,
    classification_result,
    evaluate_holdout,
    inference,
    tabular_data,
    train,
)
from neurostudio.engine.split_import import build as build_splits
from neurostudio.util import file_hash


def test_89_class_names_cannot_be_replaced_by_summary_metrics():
    labels = ["accuracy", "macro avg", "weighted avg", "0"]
    result = classification_result([0, 1, 1, 2, 3], [0, 0, 1, 2, 0], labels)
    assert result["accuracy"] == pytest.approx(3 / 5)
    rows = [result["report"][label] for label in labels]
    assert [row["support"] for row in rows] == [1, 2, 1, 1]
    assert [row["precision"] for row in rows] == pytest.approx([1 / 3, 1, 1, 0])
    assert [row["recall"] for row in rows] == [1, 0.5, 1, 0]
    assert [row["f1-score"] for row in rows] == pytest.approx([0.5, 2 / 3, 1, 0])


def test_85_diabetes_uses_the_previewed_target_in_training_and_export(tmp_path):
    from sklearn.datasets import load_diabetes

    data = load_diabetes(as_frame=True).frame
    desc = {"id": "diabetes", "kind": "diabetes", "hash": "sklearn-diabetes-v1"}
    config = template("regression")
    config.data.target = "bmi"
    run = tmp_path / "run"
    spec = compile_project(config, run / "compiled-project")
    frame, target, _ = tabular_data(spec, desc)
    np.testing.assert_array_equal(target, data["bmi"])
    assert "bmi" not in frame and "target" in frame
    assert "bmi" not in frame_data(desc, "bmi")
    assert profile(desc, "bmi")["summary"]["bmi"]["max"] == max(target)
    train(spec, desc, run)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["features"] == list(frame.columns)
    with ZipFile(export_run(run, tmp_path / "export")) as archive:
        archive.extractall(tmp_path / "standalone")
    result = subprocess.check_output(
        [sys.executable, "-E", "evaluate.py"], cwd=tmp_path / "standalone", timeout=60
    )
    assert json.loads(result)["rmse"] == pytest.approx(
        evaluate_holdout(spec, desc, run, save=False)["rmse"]
    )
    spec["data"]["target"] = "missing"
    with pytest.raises(ValueError, match="TARGET_MISSING"):
        tabular_data(spec, desc)


def _write_vietnamese_csv(path: Path, *, include_missing_target: bool = False, include_dup: bool = True) -> Path:
    lines = ["độ_dài,nhãn_loài,độ_rộng,nhóm"]
    labels = ["hoa_đỏ", "hoa_xanh"]
    cats = ["A", "B", "C"]
    for i in range(60):
        lbl = "" if (include_missing_target and i == 5) else labels[i % 2]
        feat_w = "" if i == 3 else f"{(i * 1.5) % 11:.2f}"
        lines.append(f"{i * 0.5 + 1.0:.2f},{lbl},{feat_w},{cats[i % 3]}")
    if include_dup:
        lines.append(lines[1])  # exact duplicate
    # Write with UTF-8 BOM (Excel style) to verify BOM stripping.
    path.write_bytes(("\ufeff" + "\n".join(lines) + "\n").encode("utf-8"))
    return path


def test_52_vietnamese_csv_profile_middle_target_and_bom(tmp_path: Path) -> None:
    csv_path = _write_vietnamese_csv(tmp_path / "vn_bom.csv", include_missing_target=True, include_dup=True)
    desc = {"id": "vn1", "kind": "csv", "name": "vn_bom.csv", "path": str(csv_path), "hash": file_hash(csv_path)}
    prof = profile(desc, target="nhãn_loài")
    assert [c["name"] for c in prof["columns"]] == ["độ_dài", "nhãn_loài", "độ_rộng", "nhóm"]
    assert prof["rows"] == 61
    assert prof["duplicates"] == 1
    assert prof["target_missing"] == 1
    # Missing target value must NOT inflate valid class count.
    assert prof["classes"] == 2
    assert "(missing)" in prof["class_counts"]
    assert any("TARGET_MISSING" in w for w in prof["warnings"])
    assert any("dòng trùng" in w for w in prof["warnings"])


@pytest.mark.parametrize("missing", [0, 1])
def test_52_literal_missing_label_is_a_class(tmp_path: Path, missing: int) -> None:
    path = tmp_path / "labels.csv"
    rows = [f"{i},{'A' if i % 2 else '(missing)'}" for i in range(80)]
    if missing:
        rows.append("80,")
    path.write_text("x,target\n" + "\n".join(rows), encoding="utf-8")
    result = profile({"kind": "csv", "path": str(path)})
    assert result["classes"] == 2
    assert result["class_counts"] == {"A": 40, "(missing)": 40}
    assert result["target_missing"] == missing
    assert not any("CLASS_COUNT" in warning for warning in result["warnings"])
    assert any("TARGET_MISSING" in warning for warning in result["warnings"]) == bool(missing)


def test_52_explicit_splits_classification_regression_and_rejections(tmp_path: Path) -> None:
    # Build clean 3-file classification splits with middle target column.
    def make_split_csv(name: str, start: int, count: int, *, regression: bool = False) -> Path:
        p = tmp_path / name
        rows = ["x1,mục_tiêu,x2"]
        for i in range(start, start + count):
            y = f"{i * 2.5 + 1.0:.2f}" if regression else ("lớp_A" if i % 2 == 0 else "lớp_B")
            rows.append(f"{i},{y},{i * 3 + 7}")
        p.write_bytes(("\ufeff" + "\n".join(rows) + "\n").encode("utf-8"))
        return p

    cls_spec = {
        "directory": str(tmp_path / "cls_prepared"),
        "files": {
            "train": str(make_split_csv("c_tr.csv", 0, 20)),
            "validation": str(make_split_csv("c_va.csv", 100, 10)),
            "test": str(make_split_csv("c_te.csv", 200, 10)),
        },
        "dataset_id": "cls_split",
        "name": "VN splits",
        "mode": "manual",
        "target": "mục_tiêu",
        "task": "classification",
    }
    desc = build_splits(cls_spec)
    assert desc["split_counts"] == {"train": 20, "validation": 10, "test": 10}

    reg_spec = {
        "directory": str(tmp_path / "reg_prepared"),
        "files": {
            "train": str(make_split_csv("r_tr.csv", 0, 20, regression=True)),
            "validation": str(make_split_csv("r_va.csv", 100, 10, regression=True)),
            "test": str(make_split_csv("r_te.csv", 200, 10, regression=True)),
        },
        "dataset_id": "reg_split",
        "name": "Reg splits",
        "mode": "manual",
        "target": "mục_tiêu",
        "task": "regression",
    }
    reg_desc = build_splits(reg_spec)
    assert reg_desc["task"] == "regression"

    # Reject non-numeric regression target.
    bad_reg = tmp_path / "bad_reg.csv"
    bad_reg.write_text("x1,mục_tiêu,x2\n1,not_a_num,2\n3,4.5,6\n", encoding="utf-8")
    with pytest.raises(ValueError, match="INVALID_TARGET"):
        build_splits({**reg_spec, "directory": str(tmp_path / "bad_reg_out"), "files": {**reg_spec["files"], "train": str(bad_reg)}})

    # Reject single-class classification training split (with disjoint feature rows).
    one_tr = tmp_path / "one_tr.csv"
    one_va = tmp_path / "one_va.csv"
    one_te = tmp_path / "one_te.csv"
    one_tr.write_text("x1,mục_tiêu,x2\n1,only,2\n3,only,4\n5,only,6\n", encoding="utf-8")
    one_va.write_text("x1,mục_tiêu,x2\n11,only,12\n13,only,14\n", encoding="utf-8")
    one_te.write_text("x1,mục_tiêu,x2\n21,only,22\n23,only,24\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SPLIT_CLASS_COUNT"):
        build_splits({**cls_spec, "directory": str(tmp_path / "one_cls_out"), "files": {"train": str(one_tr), "validation": str(one_va), "test": str(one_te)}})

    # Reject cross-split duplicates and verify pair detail in DATA_LEAKAGE message.
    with pytest.raises(ValueError, match=r"DATA_LEAKAGE.*train↔validation"):
        audit_duplicate_splits(["dup", "u1", "dup"], {"train": [0, 1], "validation": [2], "test": []})


def test_52_preprocessing_fits_strictly_on_train_only(tmp_path: Path) -> None:
    """Prove Imputer, StandardScaler, OneHotEncoder, and PCA are unaffected by val/test extremes."""
    rng = np.random.default_rng(7)
    n_train, n_val, n_test = 40, 10, 10
    total = n_train + n_val + n_test
    splits = {
        "train": list(range(0, n_train)),
        "validation": list(range(n_train, n_train + n_val)),
        "test": list(range(n_train + n_val, total)),
    }

    def write_data(path: Path, *, poison_holdout: bool) -> dict:
        rows = ["f1,f2,f3,cat,target"]
        for i in range(total):
            is_holdout = i >= n_train
            if is_holdout and poison_holdout:
                f1, f2, f3, cat = 1e6 + i, -1e6 - i, 5e5 + i, "UNSEEN_VAL_CAT"
            else:
                f1 = float(rng.normal(10, 2)) if i != 2 else float("nan")
                f2 = float(rng.normal(20, 3))
                f3 = float(rng.normal(30, 4))
                cat = ["catA", "catB"][i % 2]
            f1_s = "" if np.isnan(f1) else f"{f1:.4f}"
            rows.append(f"{f1_s},{f2:.4f},{f3:.4f},{cat},{'c0' if i % 2 == 0 else 'c1'}")
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return {"id": path.stem, "kind": "csv", "path": str(path), "hash": file_hash(path), "splits": splits}

    # Re-seed for identical train rows in both runs.
    rng = np.random.default_rng(7)
    clean_desc = write_data(tmp_path / "clean.csv", poison_holdout=False)
    rng = np.random.default_rng(7)
    poisoned_desc = write_data(tmp_path / "poisoned.csv", poison_holdout=True)

    proj = template("iris_pca")
    proj.classes = 2
    proj.data.dataset_id = "custom"
    # Ensure PCA n_components=2 fits cleanly.
    data_graph = next(g for g in proj.graphs if g.kind == "data")
    pca_node = next(n for n in data_graph.nodes if n.type == "PCA")
    pca_node.params["n_components"] = 2

    run_clean = tmp_path / "run_clean"
    run_poison = tmp_path / "run_poison"
    spec_c = compile_project(proj, run_clean / "compiled-project")
    spec_p = compile_project(proj, run_poison / "compiled-project")
    train(spec_c, clean_desc, run_clean)
    train(spec_p, poisoned_desc, run_poison)

    pipe_c = joblib.load(run_clean / "pipeline.joblib")
    pipe_p = joblib.load(run_poison / "pipeline.joblib")

    prep_c = pipe_c.named_steps["preprocess"]
    prep_p = pipe_p.named_steps["preprocess"]
    num_c = prep_c.named_transformers_["numeric"]
    num_p = prep_p.named_transformers_["numeric"]
    cat_c = prep_c.named_transformers_["categorical"]
    cat_p = prep_p.named_transformers_["categorical"]

    np.testing.assert_allclose(num_c.named_steps["impute"].statistics_, num_p.named_steps["impute"].statistics_)
    np.testing.assert_allclose(num_c.named_steps["scale"].mean_, num_p.named_steps["scale"].mean_)
    np.testing.assert_allclose(num_c.named_steps["scale"].scale_, num_p.named_steps["scale"].scale_)
    assert [c.tolist() for c in cat_c.named_steps["encode"].categories_] == [
        c.tolist() for c in cat_p.named_steps["encode"].categories_
    ]
    assert "UNSEEN_VAL_CAT" not in cat_p.named_steps["encode"].categories_[0]
    np.testing.assert_allclose(pipe_c.named_steps["reduce"].mean_, pipe_p.named_steps["reduce"].mean_)
    np.testing.assert_allclose(pipe_c.named_steps["reduce"].components_, pipe_p.named_steps["reduce"].components_)


def test_53_graph_validation_pinpoints_node_ids_and_blocks_runs(tmp_path: Path) -> None:
    # 1. Wrong task estimator -> TASK_ESTIMATOR with node_id
    raw = template("regression").model_dump()
    next(g for g in raw["graphs"] if g["kind"] == "model")["nodes"][0]["type"] = "LogisticRegression"
    rep = validate(Project.model_validate(raw))
    assert not rep["ok"]
    err = next(e for e in rep["errors"] if e["code"] == "TASK_ESTIMATOR")
    assert err["node_id"] == "n0" and err["graph"] == "model"

    # 2. Wrong preprocessing order (StandardScaler before Imputer) -> TRANSFORM_ORDER with exact node_id
    raw_order = template("iris").model_dump()
    dg = next(g for g in raw_order["graphs"] if g["kind"] == "data")
    # n0(Dataset)->n1(Split)->n3(StandardScaler)->n2(Imputer)->n4(OneHotEncoder)
    dg["edges"] = [
        {"source": "n0", "target": "n1"},
        {"source": "n1", "target": "n3"},
        {"source": "n3", "target": "n2"},
        {"source": "n2", "target": "n4"},
    ]
    rep_order = validate(Project.model_validate(raw_order))
    assert not rep_order["ok"]
    err_order = next(e for e in rep_order["errors"] if e["code"] == "TRANSFORM_ORDER")
    assert err_order["node_id"] == "n2" and err_order["graph"] == "data"

    # 3. Missing connection (disconnected Imputer) -> ARITY with node_id and NO spurious LEAKAGE
    raw_arity = template("iris").model_dump()
    dg_a = next(g for g in raw_arity["graphs"] if g["kind"] == "data")
    dg_a["edges"] = [e for e in dg_a["edges"] if e["target"] != "n2"]
    rep_arity = validate(Project.model_validate(raw_arity))
    assert not rep_arity["ok"]
    assert any(e["code"] == "ARITY" and e["node_id"] == "n2" for e in rep_arity["errors"])
    assert not any(e["code"] == "LEAKAGE" and e["node_id"] == "n2" for e in rep_arity["errors"])

    # 4. Out-of-range parameter -> PARAMETER with node_id & bounds, AND blocked by POST /api/v1/runs
    raw_param = template("iris").model_dump()
    next(g for g in raw_param["graphs"] if g["kind"] == "model")["nodes"][0]["params"]["C"] = -5.0
    rep_param = validate(Project.model_validate(raw_param))
    assert not rep_param["ok"]
    err_p = next(e for e in rep_param["errors"] if e["code"] == "PARAMETER")
    assert err_p["node_id"] == "n0" and "C" in err_p["message"] and ".." in err_p["message"]

    app = create_app(tmp_path / "ws", start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.headers["X-NeuroStudio"] = client.get("/api/v1/session").json()["token"]
        saved = client.post("/api/v1/projects", json=raw_param).json()
        run_resp = client.post("/api/v1/runs", json={"project_id": saved["id"], "revision": saved["revision"]})
        assert run_resp.status_code == 422


def test_54_and_55_inference_validation_and_standalone_export_parity(tmp_path: Path) -> None:
    # 1. Classification with Vietnamese labels
    vn_csv = _write_vietnamese_csv(tmp_path / "vn_clean.csv", include_missing_target=False, include_dup=False)
    desc = {"id": "vn2", "kind": "csv", "name": "vn_clean.csv", "path": str(vn_csv), "hash": file_hash(vn_csv)}
    proj = template("iris")
    proj.classes = 2
    proj.data.dataset_id = "vn2"
    proj.data.target = "nhãn_loài"

    run_dir = tmp_path / "runs" / "cls"
    spec = compile_project(proj, run_dir / "compiled-project")
    train(spec, desc, run_dir)

    # Structured errors for missing column & invalid numeric type.
    with pytest.raises(ValueError, match=r"INFERENCE_MISSING_COLUMN.*độ_rộng"):
        inference(run_dir, [{"độ_dài": 2.5, "nhóm": "A"}])
    with pytest.raises(ValueError, match=r"INFERENCE_INVALID_TYPE.*độ_dài"):
        inference(run_dir, [{"độ_dài": "không_phải_số", "độ_rộng": 3.0, "nhóm": "A"}])

    # Export package & verify exact parity with standalone Python outside repo tree.
    export_dir = tmp_path / "exports" / "cls"
    sample_path = run_dir / "sample.json"
    example = [{"độ_dài": 0.125, "độ_rộng": 0.125, "nhóm": "example"}]
    assert json.loads(sample_path.read_text(encoding="utf-8")) == example
    sample_path.write_text('[{"private":"sentinel"}]', encoding="utf-8")
    archive = export_run(run_dir, export_dir)
    with ZipFile(archive) as zf:
        assert json.loads(zf.read("artifacts/sample.json")) == example
        assert not any(name.endswith(".csv") for name in zf.namelist())
        extracted = tmp_path / "standalone_cls"
        zf.extractall(extracted)

    custom_sample = [{"độ_dài": 4.2, "độ_rộng": 3.5, "nhóm": "B"}]
    api_pred = inference(run_dir, custom_sample)
    sample_file = tmp_path / "sample_cls.json"
    sample_file.write_text(json.dumps(custom_sample, ensure_ascii=False), encoding="utf-8")
    out = subprocess.check_output(
        [sys.executable, "-E", "inference.py", "--input", str(sample_file)],
        cwd=extracted,
        timeout=60,
    )
    cli_pred = json.loads(out.decode("utf-8"))
    assert cli_pred[0]["label"] == api_pred[0]["label"]
    np.testing.assert_allclose(cli_pred[0]["scores"], api_pred[0]["scores"], atol=1e-6)

    # 2. Regression export parity + standalone evaluate.py & pytest smoke test
    reg_proj = template("regression")
    reg_run = tmp_path / "runs" / "reg"
    reg_spec = compile_project(reg_proj, reg_run / "compiled-project")
    reg_desc = {"kind": "diabetes", "hash": "sklearn-diabetes-v1"}
    train(reg_spec, reg_desc, reg_run)
    reg_export = tmp_path / "exports" / "reg"
    reg_zip = export_run(reg_run, reg_export)
    extracted_reg = tmp_path / "standalone_reg"
    with ZipFile(reg_zip) as zf:
        zf.extractall(extracted_reg)

    reg_sample = json.loads((reg_run / "sample.json").read_text(encoding="utf-8"))
    reg_sample[0]["bmi"] = 0.05
    reg_api_pred = inference(reg_run, reg_sample)
    reg_input = tmp_path / "sample_reg.json"
    reg_input.write_text(json.dumps(reg_sample), encoding="utf-8")
    reg_out = subprocess.check_output(
        [sys.executable, "-E", "inference.py", "--input", str(reg_input)],
        cwd=extracted_reg,
        timeout=60,
    )
    reg_cli_pred = json.loads(reg_out.decode("utf-8"))
    assert abs(reg_cli_pred[0]["value"] - reg_api_pred[0]["value"]) < 1e-6

    # Standalone evaluate.py on built-in Diabetes matches evaluate_holdout.
    eval_out = subprocess.check_output([sys.executable, "-E", "evaluate.py"], cwd=extracted_reg, timeout=60)
    eval_cli = json.loads(eval_out.decode("utf-8"))
    eval_api = evaluate_holdout(reg_spec, reg_desc, reg_run, save=False)
    assert abs(eval_cli["rmse"] - eval_api["rmse"]) < 1e-6

    # Export on incomplete run must fail cleanly.
    incomplete = tmp_path / "runs" / "incomplete"
    incomplete.mkdir(parents=True)
    with pytest.raises(ValueError, match="RUN_NOT_COMPLETE"):
        export_run(incomplete, tmp_path / "exports" / "fail")


def test_67_novice_fixture_supports_two_comparable_runs(tmp_path):
    path = Path(__file__).resolve().parents[1] / "docs/fixtures/diem_thi_mau.csv"
    desc = dict(id="pilot", kind="csv", path=str(path), hash=file_hash(path))
    preview = profile(desc, "kết_quả")
    assert preview["rows"] == 60 and preview["classes"] == 2
    assert preview["columns"][2]["missing"] == 2 and not preview["target_missing"]
    config = template("iris")
    config.data.dataset_id = "pilot"
    config.data.target = "kết_quả"
    config.classes = 2
    splits = set()
    for c in [1.0, 0.25]:
        model = next(g for g in config.graphs if g.kind == "model")
        model.nodes[0].params["C"] = c
        out = tmp_path / str(c)
        train(compile_project(config, out / "compiled-project"), desc, out)
        splits.add(json.loads((out / "manifest.json").read_text(encoding="utf-8"))["split_hash"])
        result = inference(out, {"phút_ôn": 45, "bài_tập": 7, "buổi": "Sáng"})
        assert result[0]["label"] in {"Đạt", "Cần ôn"}
        assert sum(result[0]["scores"]) == pytest.approx(1)
    assert len(splits) == 1


def test_82_legacy_sklearn_export_recovers_categorical_dtypes_from_pipeline(tmp_path: Path) -> None:
    vn_csv = _write_vietnamese_csv(tmp_path / "vn_legacy.csv", include_missing_target=False, include_dup=False)
    desc = {"id": "vn_legacy", "kind": "csv", "name": "vn_legacy.csv", "path": str(vn_csv), "hash": file_hash(vn_csv)}
    proj = template("iris")
    proj.classes = 2
    proj.data.dataset_id = "vn_legacy"
    proj.data.target = "nhãn_loài"

    run_dir = tmp_path / "runs" / "legacy"
    spec = compile_project(proj, run_dir / "compiled-project")
    train(spec, desc, run_dir)

    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest.pop("feature_dtypes", None)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    archive = export_run(run_dir, tmp_path / "exports" / "legacy")
    extracted = tmp_path / "standalone_legacy"
    with ZipFile(archive) as zf:
        zf.extractall(extracted)

    expected_sample = [{"độ_dài": 0.125, "độ_rộng": 0.125, "nhóm": "example"}]
    assert json.loads((extracted / "artifacts" / "sample.json").read_text(encoding="utf-8")) == expected_sample
    out = subprocess.check_output([sys.executable, "-E", "inference.py"], cwd=extracted, timeout=60)
    pred = json.loads(out.decode("utf-8"))
    assert pred[0]["label"] in {"hoa_đỏ", "hoa_xanh"}
    assert sum(pred[0]["scores"]) == pytest.approx(1)


@pytest.fixture
def strict_run(tmp_path):
    path = _write_vietnamese_csv(tmp_path / "strict.csv", include_dup=False)
    desc = dict(
        id="strict", kind="csv", name=path.name, path=str(path), hash=file_hash(path)
    )
    project = template("iris")
    project.classes = 2
    project.data.dataset_id = desc["id"]
    project.data.target = "nhãn_loài"
    encoder = next(
        n for g in project.graphs for n in g.nodes if n.type == "OneHotEncoder"
    )
    encoder.params["handle_unknown"] = "error"
    run = tmp_path / "strict"
    train(compile_project(project, run / "compiled-project"), desc, run)
    return run


def test_82_strict_demo_uses_fitted_categories_only_in_memory(tmp_path, strict_run):
    sample = [{"độ_dài": 0.125, "độ_rộng": 0.125, "nhóm": "example"}]
    assert json.loads((strict_run / "sample.json").read_bytes()) == sample
    expected = inference(strict_run, [{**sample[0], "nhóm": "A"}])
    assert inference(strict_run) == expected
    # Explicit inputs must still obey the fitted encoder.
    with pytest.raises(ValueError, match="unknown categories"):
        inference(strict_run, sample)

    # Re-export a legacy run without trusting its original sample or demo script.
    (strict_run / "sample.json").write_text(
        '[{"private":"sentinel"}]', encoding="utf-8"
    )
    (strict_run / "compiled-project" / "tabular_inference.py").unlink()
    (strict_run / "compiled-project" / "inference.py").write_text(
        "raise AssertionError('legacy CLI')", encoding="utf-8"
    )
    manifest = strict_run / "manifest.json"
    data = json.loads(manifest.read_bytes())
    data.pop("feature_dtypes")
    manifest.write_text(json.dumps(data), encoding="utf-8")
    cli = tmp_path / "cli"
    with ZipFile(export_run(strict_run, tmp_path / "export")) as archive:
        assert json.loads(archive.read("artifacts/sample.json")) == sample
        archive.extractall(cli)
    result = subprocess.check_output(
        [sys.executable, "-E", "inference.py"], cwd=cli, timeout=60
    )
    assert json.loads(result) == expected
    assert json.loads((cli / "artifacts" / "sample.json").read_bytes()) == sample


@pytest.mark.parametrize("mode", ["error", "ignore"])
def test_82_boolean_features_keep_their_types_in_demos_and_csv(tmp_path, mode):
    path = tmp_path / "flags.csv"
    path.write_text(
        "x,member,target\n" + "".join(f"{i},{bool(i % 2)},{i % 2}\n" for i in range(80)),
        encoding="utf-8",
    )
    desc = dict(id="flags", kind="csv", path=str(path), hash=file_hash(path))
    project = template("iris")
    project.classes = 2
    project.data.dataset_id = "flags"
    encoder = next(n for g in project.graphs for n in g.nodes if n.type == "OneHotEncoder")
    encoder.params["handle_unknown"] = mode
    run = tmp_path / "run"
    train(compile_project(project, run / "compiled-project"), desc, run)
    manifest = json.loads((run / "manifest.json").read_bytes())
    assert manifest["feature_dtypes"] == {"x": "numeric", "member": "boolean"}
    assert json.loads((run / "sample.json").read_bytes())[0]["member"] is False
    rows = [{"x": 1, "member": True}, {"x": 1, "member": False}]
    expected = inference(run, rows)
    assert [p["label"] for p in expected] == ["1", "0"]
    batch = [{"x": 1, "member": value} for value in ("True", "bad", " FALSE ")]
    predictions = inference(run, batch, row_errors=True)
    assert [predictions[0], predictions[2]] == expected
    assert "member" in predictions[1]["error"]
    with pytest.raises(ValueError, match="boolean"):
        inference(run, {"x": True, "member": False})
    demo = inference(run)
    # Older manifests declared this boolean numeric. The fitted vocabulary wins.
    manifest.pop("feature_dtypes_version")
    manifest["feature_dtypes"]["member"] = "numeric"
    (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    before = (run / "manifest.json").read_bytes()
    assert inference(run, rows) == expected
    cli = tmp_path / "cli"
    with ZipFile(export_run(run, tmp_path / "export")) as archive:
        assert json.loads(archive.read("artifacts/sample.json"))[0]["member"] is False
        exported = json.loads(archive.read("artifacts/manifest.json"))
        assert exported["feature_dtypes"]["member"] == "boolean"
        assert json.loads(archive.read("manifest.json"))["run"] == exported
        archive.extractall(cli)
    assert (run / "manifest.json").read_bytes() == before
    assert json.loads(subprocess.check_output(
        [sys.executable, "-E", "inference.py"], cwd=cli, timeout=60
    )) == demo
    assert json.loads(subprocess.check_output(
        [sys.executable, "-E", "inference.py", "--input", "artifacts/sample.json"],
        cwd=cli, timeout=60,
    )) == demo


def test_87_probabilities_follow_manifest_when_train_misses_a_class(tmp_path):
    import pandas as pd

    path = tmp_path / "rare.csv"
    labels = "A" * 13 + "B" + "C" * 4
    path.write_text(
        "x,target\n" + "".join(f"{i},{v}\n" for i, v in enumerate(labels)),
        encoding="utf-8",
    )
    project = template("iris")
    project.data.dataset_id = "rare"
    project.data.stratify = False
    desc = dict(id="rare", kind="csv", path=str(path), hash=file_hash(path))
    run = tmp_path / "run"
    spec = compile_project(project, run / "compiled-project")
    events = []
    train(spec, desc, run, emit=lambda kind, data: events.append((kind, data)))
    assert any(
        kind == "log" and "thiếu lớp" in data["message"] for kind, data in events
    )
    model = joblib.load(run / "pipeline.joblib")
    assert model.classes_.tolist() == [0, 2]
    rows = [{"x": 0}, {"x": 17}]
    raw = model.predict_proba(pd.DataFrame(rows))
    expected = inference(run, rows, row_errors=True)
    assert [p["label"] for p in expected] == ["A", "C"]
    for p, (a, c) in zip(expected, raw, strict=True):
        assert p["scores"] == pytest.approx([a, 0.0, c])
    assert inference(run, rows[1])[0]["label"] == "C"
    assert evaluate_holdout(spec, desc, run, save=False)["labels"] == ["A", "B", "C"]

    cli = tmp_path / "standalone"
    with ZipFile(export_run(run, tmp_path / "export")) as archive:
        archive.extractall(cli)
    (cli / "rows.json").write_text(json.dumps(rows), encoding="utf-8")
    result = subprocess.check_output(
        [sys.executable, "-E", "inference.py", "--input", "rows.json"], cwd=cli, timeout=60
    )
    assert json.loads(result) == expected


def test_87_svm_decision_matches_holdout_batch_and_export(tmp_path):
    run = tmp_path / "svm"
    desc = dict(id="iris", kind="iris", hash="sklearn-iris-v1")
    spec = compile_project(template("iris_svm"), run / "compiled-project")
    train(spec, desc, run)
    frame, _, labels = tabular_data(spec, desc)
    model = joblib.load(run / "pipeline.joblib")
    # Iris row 134 is in the default holdout. SVC's vote and calibrated
    # probability ranking disagree here, even with all three classes present.
    sample = frame.iloc[[134]]
    prediction = int(model.predict(sample)[0])
    scores = model.predict_proba(sample)[0]
    assert prediction != scores.argmax()
    row = sample.to_dict("records")[0]
    single = inference(run, row)
    assert single[0]["label"] == labels[prediction]
    assert single[0]["scores"] == pytest.approx(scores)
    assert inference(run, [row], row_errors=True) == single
    holdout = evaluate_holdout(spec, desc, run, save=False)
    record = next(p for p in holdout["predictions"] if p["index"] == 134)
    assert record["predicted"] == single[0]["label"]
    assert record["confidence"] == pytest.approx(scores[prediction])

    cli = tmp_path / "cli"
    with ZipFile(export_run(run, tmp_path / "export")) as archive:
        archive.extractall(cli)
    (cli / "row.json").write_text(json.dumps(row), encoding="utf-8")
    result = subprocess.check_output(
        [sys.executable, "-E", "inference.py", "--input", "row.json"], cwd=cli, timeout=60
    )
    assert json.loads(result) == single


def test_87_bad_category_keeps_other_predictions_in_order(strict_run):
    rows = [{"độ_dài": 2.5, "độ_rộng": 3, "nhóm": value} for value in ("A", "Z", "B")]
    with pytest.raises(ValueError, match="unknown categories"):
        inference(strict_run, rows)
    results = inference(strict_run, rows, row_errors=True)
    assert [results[0], results[2]] == inference(strict_run, [rows[0], rows[2]])
    assert results[1] == {"error": "INFERENCE_UNKNOWN_CATEGORY", "column": "nhóm"}
    assert inference(strict_run, [rows[1]] * 3, row_errors=True) == [results[1]] * 3
    # A model error must fail the job rather than look like a bad input.
    (strict_run / "pipeline.joblib").unlink()
    with pytest.raises(FileNotFoundError):
        inference(strict_run, rows, row_errors=True)


def test_87_float32_overflow_is_local_to_its_row(tmp_path, monkeypatch):
    from sklearn.pipeline import Pipeline

    project = template("iris_rf")
    run = tmp_path / "forest"
    desc = dict(id="iris", kind="iris", hash="sklearn-iris-v1")
    train(compile_project(project, run / "compiled-project"), desc, run)
    features = json.loads((run / "manifest.json").read_bytes())["features"]
    first = dict(zip(features, [5.1, 3.5, 1.4, 0.2], strict=True))
    last = dict(zip(features, [6.3, 3.3, 6.0, 2.5], strict=True))
    bad = {**first, features[0]: 1e50}
    with np.errstate(over="ignore"):
        result = inference(run, [bad, first, bad, last], row_errors=True)
        with pytest.raises(ValueError, match="float32"):
            inference(run, [first, bad])
    assert result[0] == result[2] == {"error": "INFERENCE_NUMERIC_RANGE"}
    assert [result[1], result[3]] == inference(run, [first, last])

    def broken_pipeline(*args, **kwargs):
        raise ValueError("broken pipeline")

    monkeypatch.setattr(Pipeline, "predict_proba", broken_pipeline)
    with pytest.raises(ValueError, match="broken pipeline"):
        inference(run, [bad, first], row_errors=True)


@pytest.mark.parametrize("kind", ["import", "profile", "clean"])
def test_82_old_csv_web_types_require_the_same_owner_and_dataset(tmp_path, kind):
    from neurostudio.run_manifest import read_run_manifest
    from neurostudio.storage import Store

    store = Store(tmp_path)
    source = {"kind": "csv", "id": "flags", "hash": "same-data"}
    spec = {
        "import": {"dataset": {"kind": "csv"}, "split_import": {"dataset_id": "flags"}},
        "profile": {"dataset": source},
        "clean": {"dataset": {"id": "older"}, "output_dataset": source},
    }[kind]
    job = store.enqueue(kind, spec)
    store.state(job["id"], "COMPLETED")
    profile = {
        "columns": [
            {"name": "x", "dtype": "int64"},
            {"name": "member", "dtype": "object"},
            {"name": "target", "dtype": "bool"},
        ],
        "preview": [{"x": 987654321, "member": None}, {"x": 42, "member": True}],
    }
    result = profile if kind == "profile" else {"dataset": source, "profile": profile}
    saved = tmp_path / "runs" / job["id"]
    saved.mkdir(parents=True)
    (saved / "result.json").write_text(json.dumps(result), encoding="utf-8")
    run = dict(kind="train", state="COMPLETED", spec={"dataset": source})
    manifest = dict(backend="sklearn", features=["x", "member"], dataset_hash="same-data")
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    # No fitted model or sample file is present in the web process.
    assert read_run_manifest(store, run, tmp_path) == {
        **manifest, "feature_dtypes": {"x": "numeric", "member": "boolean"}
    }
    assert read_run_manifest(store.for_owner("other"), run, tmp_path) == manifest
    different = dict(run, spec={"dataset": dict(source, hash="different")})
    manifest["dataset_hash"] = "different"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert read_run_manifest(store, different, tmp_path) == manifest
    (saved / "result.json").write_bytes(b"{")
    assert read_run_manifest(store, different, tmp_path) == manifest


def test_87_csv_mode_is_opt_in_and_bounded(tmp_path):
    app = create_app(tmp_path / "local", start_worker=False)
    store = app.state.store
    project = template("iris").model_dump()
    job = store.enqueue("train", {"project": project}, store.create(project)["id"])
    store.state(job["id"], "COMPLETED")
    directory = app.state.supervisor.directory(job["id"])
    directory.mkdir(parents=True)
    manifest = {"features": ["x"], "feature_dtypes": {"x": "numeric"}}
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    path = f"/api/v1/runs/{job['id']}/inference"
    with TestClient(app, base_url="http://localhost") as client:
        client.headers["X-NeuroStudio"] = client.get("/api/v1/session").json()["token"]
        for sample in [None, [], {}, [None], [{"x": 1}] * 129]:
            assert (
                client.post(
                    path, json={"sample": sample, "row_errors": True}
                ).status_code
                == 422
            )
        rows = [{"x": 1}, {"x": "invalid"}]
        assert client.post(path, json={"sample": rows}).status_code == 422
        assert not store.pending_jobs()
        result = client.post(path, json={"sample": rows, "row_errors": True}).json()
        task = json.loads(
            (app.state.supervisor.directory(result["id"]) / "task.json").read_bytes()
        )
        assert task["row_errors"] is True and task["sample"] == rows
        assert task["parent_run"] == job["id"]


@pytest.mark.parametrize("mode", ["error", "ignore"])
def test_87_regression_preserves_encoder_policy_and_multiple_columns(tmp_path, mode):
    path = tmp_path / "reg.csv"
    path.write_text(
        "x,nhóm,buổi,target\n"
        + "".join(
            f"{i},{'ABC'[i % 3]},{'sáng' if i % 2 else 'chiều'},{2 * i}\n"
            for i in range(90)
        ),
        encoding="utf-8",
    )
    project = template("regression")
    project.data.dataset_id = "reg"
    encoder = next(
        n for g in project.graphs for n in g.nodes if n.type == "OneHotEncoder"
    )
    encoder.params["handle_unknown"] = mode
    desc = dict(id="reg", kind="csv", path=str(path), hash=file_hash(path))
    run = tmp_path / "run"
    train(compile_project(project, run / "compiled-project"), desc, run)
    assert np.isfinite(inference(run)[0]["value"])
    row = {"x": 5, "nhóm": "A", "buổi": "chiều"}
    unknown = {**row, "buổi": "tối"}
    results = inference(
        run, [row, unknown, {**row, "x": "invalid"}, row], row_errors=True
    )
    assert results[0]["value"] == pytest.approx(inference(run, row)[0]["value"])
    assert results[0] == results[3] and "INFERENCE_INVALID_TYPE" in results[2]["error"]
    if mode == "error":
        assert results[1] == {"error": "INFERENCE_UNKNOWN_CATEGORY", "column": "buổi"}
    else:
        assert results[1]["value"] == pytest.approx(inference(run, unknown)[0]["value"])
