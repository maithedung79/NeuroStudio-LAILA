"""End-to-end tests for sklearn training, holdout evaluation, CV, exploration, and export."""

from pathlib import Path

import pytest

from neurostudio.compiler import compile_project, export_run
from neurostudio.core.templates import template
from neurostudio.engine.exploration import run_exploration
from neurostudio.engine.portable import (
    audit_duplicate_splits,
    cross_validate_training,
    evaluate_holdout,
    inference,
    train,
)
from neurostudio.exploration_export import export_exploration


def test_sklearn_classification_end_to_end_and_export(tmp_path: Path) -> None:
    project = template("iris")
    run_dir = tmp_path / "runs" / "iris-cls"
    spec = compile_project(project, run_dir / "compiled-project")
    descriptor = {"kind": "iris", "hash": "sklearn-iris-v1"}

    val_result = train(spec, descriptor, run_dir)
    assert val_result["accuracy"] > 0.7
    assert (run_dir / "pipeline.joblib").is_file()

    test_result = evaluate_holdout(spec, descriptor, run_dir)
    assert test_result["split"] == "test"
    assert test_result["accuracy"] > 0.7

    preds = inference(run_dir)
    assert len(preds) == 1
    assert abs(sum(preds[0]["scores"]) - 1.0) < 1e-5

    export_dir = tmp_path / "exports" / "iris-cls"
    archive = export_run(run_dir, export_dir)
    assert archive.is_file()
    exported_preds = inference(export_dir / "artifacts")
    assert len(exported_preds) == 1


def test_sklearn_regression_and_cv_study(tmp_path: Path) -> None:
    project = template("regression")
    run_dir = tmp_path / "runs" / "diabetes-reg"
    spec = compile_project(project, run_dir / "compiled-project")
    descriptor = {"kind": "diabetes", "hash": "sklearn-diabetes-v1"}

    val_result = train(spec, descriptor, run_dir)
    assert val_result["task"] == "regression"
    assert val_result["rmse"] > 0

    preds = inference(run_dir)
    assert isinstance(preds[0]["value"], float)

    cv = cross_validate_training(spec, descriptor, folds=3)
    assert len(cv["folds"]) == 3
    assert "r2_mean" in cv


def test_duplicate_split_leakage_is_rejected() -> None:
    with pytest.raises(ValueError, match="DATA_LEAKAGE"):
        audit_duplicate_splits(["dup", "unique", "dup"], {"train": [0, 1], "validation": [2], "test": []})


def test_exploration_kmeans_pca_and_export(tmp_path: Path) -> None:
    run_dir = tmp_path / "exploration"
    result = run_exploration(
        {
            "dataset_id": "iris",
            "target": "target",
            "features": [],
            "method": "kmeans",
            "projection": "pca",
            "clusters": 3,
            "sample_limit": 150,
            "seed": 42,
        },
        {"kind": "iris"},
        run_dir,
    )
    assert result["metrics"]["clusters"] == 3
    assert len(result["points"]) == 150

    archive = export_exploration(run_dir, tmp_path / "exploration-export")
    assert archive.is_file()


def test_negative_rmse_ranks_only_original_training_rows(tmp_path):
    from copy import deepcopy
    import json
    from statistics import mean
    from neurostudio.engine.study import study

    run = tmp_path / "diabetes"
    spec = compile_project(template("regression"), run / "compiled-project")
    data = {"kind": "diabetes", "hash": "sklearn-diabetes-v1"}
    train(spec, data, run)
    split = json.loads((run / "splits.json").read_text())
    candidates = []
    for alpha in (0.1, 10):
        candidate = deepcopy(spec)
        model = next(g for g in candidate["graphs"] if g["kind"] == "model")["nodes"][0]
        model["params"]["alpha"] = alpha
        candidates.append(candidate)
    task = dict(estimator=model["type"], candidates=candidates, dataset=data, run_directory=str(run),
                source_run="diabetes", mode="search", metric="neg_rmse_mean", folds=3, budget_seconds=120)
    report = study(task, tmp_path / "study", lambda *_: None, lambda: None)
    assert report["source_train_indices"] == split["train"]
    assert set(split["train"]).isdisjoint(split["validation"] + split["test"])
    assert len(report["trials"]) == 2
    for trial in report["trials"]:
        scores = [fold["neg_rmse"] for fold in trial["folds"]]
        assert len(scores) == 3 and max(scores) < 0
        assert trial["neg_rmse_mean"] == pytest.approx(mean(scores))
    assert report["best"] == max(report["trials"], key=lambda trial: trial["neg_rmse_mean"])


def test_study_reports_failures_timeout_and_cancellation(tmp_path, monkeypatch):
    from neurostudio.engine import study as module

    spec = compile_project(template("regression"), tmp_path / "project")
    task = dict(estimator="Ridge", candidates=[spec, spec], dataset={}, run_directory=str(tmp_path),
                source_run="source", mode="search", metric="neg_rmse_mean", folds=3, budget_seconds=120)

    def run(*outcomes):
        queue = iter(outcomes)

        def fold(*args):
            result = next(queue)
            if isinstance(result, Exception):
                raise result
            return {"source_train_indices": [0, 1], "neg_rmse_mean": result}

        monkeypatch.setattr(module, "cross_validate_training", fold)
        return module.study(task, tmp_path / "job", lambda *_: None, lambda: None)

    assert run(ValueError("invalid trial"), -1.0)["best"]["index"] == 2
    with pytest.raises(ValueError, match="STUDY_FAILED"):
        run(ValueError("first"), ValueError("second"))
    timed = run(-2.0, TimeoutError())
    assert timed["budget_exhausted"] and timed["best"]["index"] == 1
    with pytest.raises(InterruptedError):
        run(InterruptedError("cancel"))
