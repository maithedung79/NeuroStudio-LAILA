"""Local 4A tests (#58, #59): Exploration Studio (KMeans/DBSCAN/Agglomerative, PCA/t-SNE/UMAP) and curriculum."""

from __future__ import annotations

import builtins
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest

from neurostudio.engine.exploration import (
    predict_clusters,
    run_exploration,
    transform_projection,
)
from neurostudio.exploration_export import export_exploration


def _write_clustered_csv(path: Path) -> Path:
    """Create a small dataset with 3 distinct Gaussian-like clusters plus 2 outliers."""
    lines = ["f1,f2,f3,nhãn\n"]
    centers = [(0.0, 0.0, 0.0, "A"), (10.0, 10.0, 10.0, "B"), (-10.0, 10.0, -10.0, "C")]
    for cx, cy, cz, label in centers:
        for j in range(15):
            delta = (j - 7) * 0.05
            lines.append(f"{cx + delta:.3f},{cy - delta:.3f},{cz + delta:.3f},{label}\n")
    # Two clear outliers for DBSCAN noise testing
    lines.append("100.0,100.0,100.0,Noise1\n")
    lines.append("-100.0,-100.0,-100.0,Noise2\n")
    path.write_text("".join(lines), encoding="utf-8-sig")
    return path


def test_exploration_clustering_methods_noise_and_features(tmp_path: Path) -> None:
    csv_path = _write_clustered_csv(tmp_path / "clusters.csv")
    descriptor = {"id": "c1", "kind": "csv", "path": str(csv_path)}

    # 1. KMeans + PCA with selected features
    res_km = run_exploration(
        {
            "dataset_id": "c1",
            "target": "nhãn",
            "features": ["f1", "f2"],
            "method": "kmeans",
            "projection": "pca",
            "clusters": 3,
            "sample_limit": 100,
            "seed": 42,
        },
        descriptor,
        tmp_path / "run-km",
    )
    assert len(res_km["points"]) == 47
    assert res_km["metrics"]["samples"] == 47
    assert res_km["metrics"]["clusters"] == 3
    assert res_km["input_columns"] == ["f1", "f2"]
    assert sum(res_km["cluster_counts"].values()) == 47
    assert res_km["supports_new_samples"] == {"clustering": True, "projection": True}

    # 2. DBSCAN with outliers classified as -1 noise
    res_db = run_exploration(
        {
            "dataset_id": "c1",
            "target": "nhãn",
            "features": [],
            "method": "dbscan",
            "projection": "tsne",
            "eps": 0.4,
            "min_samples": 5,
            "perplexity": 10,
            "sample_limit": 100,
            "seed": 42,
        },
        descriptor,
        tmp_path / "run-db",
    )
    assert res_db["metrics"]["noise_samples"] >= 2
    assert res_db["cluster_counts"].get("-1", 0) == res_db["metrics"]["noise_samples"]
    assert res_db["supports_new_samples"] == {"clustering": False, "projection": False}
    with pytest.raises(ValueError, match="NO_PREDICT"):
        predict_clusters(tmp_path / "run-db", [{"f1": 0, "f2": 0, "f3": 0}])
    with pytest.raises(ValueError, match="NO_TRANSFORM"):
        transform_projection(tmp_path / "run-db", [{"f1": 0, "f2": 0, "f3": 0}])

    # 3. Agglomerative
    res_agg = run_exploration(
        {
            "dataset_id": "c1",
            "target": "nhãn",
            "features": [],
            "method": "agglomerative",
            "projection": "pca",
            "clusters": 3,
            "sample_limit": 100,
            "seed": 42,
        },
        descriptor,
        tmp_path / "run-agg",
    )
    assert res_agg["metrics"]["clusters"] == 3
    assert len(res_agg["points"]) == 47

    # 4. Invalid feature column raises EXPLORATION_FEATURES
    with pytest.raises(ValueError, match="EXPLORATION_FEATURES"):
        run_exploration(
            {
                "dataset_id": "c1",
                "target": "nhãn",
                "features": ["nonexistent_col"],
                "method": "kmeans",
                "projection": "pca",
                "clusters": 3,
                "sample_limit": 100,
                "seed": 42,
            },
            descriptor,
            tmp_path / "run-bad-feat",
        )

    # 5. Invalid t-SNE perplexity >= sample count raises PERPLEXITY
    with pytest.raises(ValueError, match="PERPLEXITY"):
        run_exploration(
            {
                "dataset_id": "c1",
                "target": "nhãn",
                "features": [],
                "method": "kmeans",
                "projection": "tsne",
                "clusters": 3,
                "perplexity": 50,
                "sample_limit": 100,
                "seed": 42,
            },
            descriptor,
            tmp_path / "run-bad-perp",
        )


def test_exploration_umap_missing_invalid_or_real(tmp_path: Path, monkeypatch) -> None:
    csv_path = _write_clustered_csv(tmp_path / "clusters.csv")
    descriptor = {"id": "c1", "kind": "csv", "path": str(csv_path)}

    try:
        import umap  # noqa: F401
        has_umap = True
    except ImportError:
        has_umap = False

    if has_umap:
        # Invalid neighbors >= sample count must raise NEIGHBORS instead of silent clamping
        with pytest.raises(ValueError, match="NEIGHBORS"):
            run_exploration(
                {
                    "dataset_id": "c1",
                    "target": "nhãn",
                    "features": [],
                    "method": "kmeans",
                    "projection": "umap",
                    "clusters": 3,
                    "neighbors": 60,
                    "sample_limit": 100,
                    "seed": 42,
                },
                descriptor,
                tmp_path / "run-bad-umap",
            )
        # Valid UMAP run + out-of-sample transform
        res_umap = run_exploration(
            {
                "dataset_id": "c1",
                "target": "nhãn",
                "features": [],
                "method": "kmeans",
                "projection": "umap",
                "clusters": 3,
                "neighbors": 10,
                "sample_limit": 100,
                "seed": 42,
            },
            descriptor,
            tmp_path / "run-umap",
        )
        assert len(res_umap["points"]) == 47
        assert res_umap["supports_new_samples"]["projection"] is True
        proj = transform_projection(tmp_path / "run-umap", [{"f1": 0.0, "f2": 0.0, "f3": 0.0}])
        assert len(proj) == 1 and "x" in proj[0] and "y" in proj[0]
    else:
        # Without umap-learn, simulate missing import & check guidance
        orig_import = builtins.__import__

        def no_umap(name, *args, **kwargs):
            if name == "umap":
                raise ImportError("No module named 'umap'")
            return orig_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", no_umap)
        with pytest.raises(ValueError, match="UMAP_REQUIRED"):
            run_exploration(
                {
                    "dataset_id": "c1",
                    "target": "nhãn",
                    "features": [],
                    "method": "kmeans",
                    "projection": "umap",
                    "clusters": 3,
                    "neighbors": 10,
                    "sample_limit": 100,
                    "seed": 42,
                },
                descriptor,
                tmp_path / "run-missing-umap",
            )


def test_umap_three_samples_can_project_another_row(tmp_path: Path) -> None:
    pytest.importorskip("umap")
    import math

    path = tmp_path / "tiny.csv"
    path.write_text("x,y\n1,2\n2,4\n3,1\n", encoding="utf-8")
    config = dict(
        method="kmeans", clusters=2, projection="umap",
        neighbors=2, sample_limit=10, seed=42,
    )
    descriptor = {"kind": "csv", "path": str(path)}
    run = tmp_path / "tiny"
    result = run_exploration(config, descriptor, run)
    assert len(result["points"]) == 3
    extra = transform_projection(run, [{"x": 1.5, "y": 2.5}])
    assert len(extra) == 1
    for point in result["points"] + extra:
        assert math.isfinite(point["x"]) and math.isfinite(point["y"])

    path.write_text("x,y\n1,2\n2,4\n", encoding="utf-8")
    with pytest.raises(ValueError, match="UMAP_SAMPLES"):
        run_exploration(dict(config, method="dbscan", eps=1, min_samples=2), descriptor, run)


def test_exploration_export_runs_standalone_outside_repo(tmp_path: Path) -> None:
    csv_path = _write_clustered_csv(tmp_path / "clusters.csv")
    run_dir = tmp_path / "run"
    run_exploration(
        {
            "dataset_id": "c1",
            "target": "nhãn",
            "features": [],
            "method": "kmeans",
            "projection": "pca",
            "clusters": 3,
            "sample_limit": 100,
            "seed": 42,
        },
        {"id": "c1", "kind": "csv", "path": str(csv_path)},
        run_dir,
    )
    archive = export_exploration(run_dir, tmp_path / "export-dir")
    extracted = tmp_path / "outside-repo"
    with ZipFile(archive) as z:
        names = set(z.namelist())
        assert "sample.json" in names
        assert {name for name in names if name.endswith(".csv")} == {"clusters.csv"}
        assert z.read("clusters.csv") == (run_dir / "clusters.csv").read_bytes()
        assert z.read("clusters.csv") != csv_path.read_bytes()
        z.extractall(extracted)

    pred_out = subprocess.check_output(
        [sys.executable, "-E", "inference.py", "--input", "sample.json"],
        cwd=extracted,
        text=True,
        timeout=60,
    )
    clusters = json.loads(pred_out)
    assert isinstance(clusters, list) and len(clusters) == 2

    proj_out = subprocess.check_output(
        [sys.executable, "-E", "inference.py", "--input", "sample.json", "--project"],
        cwd=extracted,
        text=True,
        timeout=60,
    )
    coords = json.loads(proj_out)["projection"]
    assert len(coords) == 2 and all("x" in p and "y" in p for p in coords)


@pytest.mark.parametrize("kind", ["iris", "csv"])
def test_82_export_legacy_clustering_without_input_metadata(tmp_path, kind):
    import joblib

    source = tmp_path / "legacy"
    descriptor = {"kind": kind}
    if kind == "csv":
        csv = tmp_path / "private.csv"
        csv.write_text("city,n,member\n" + "".join(
            f"private-{i % 3},{i},{bool(i % 2) if i else ''}\n" for i in range(30)
        ), encoding="utf-8")
        descriptor["path"] = str(csv)
    result = run_exploration(
        dict(seed=42, sample_limit=150, method="kmeans", projection="pca", clusters=3),
        descriptor, source,
    )
    samples = json.loads((source / "sample.json").read_bytes())
    predictions = predict_clusters(source, samples)
    coords = transform_projection(source, samples)
    # Recreate the original on-disk layout. Only transformed names were saved.
    state = joblib.load(source / "pipeline.joblib")
    for key in ("input_columns", "projection"):
        del state[key]
    joblib.dump(state, source / "pipeline.joblib")
    for key in ("input_columns", "feature_dtypes", "cluster_counts", "supports_new_samples"):
        del result[key]
    (source / "result.json").write_text(json.dumps(result), encoding="utf-8")
    (source / "sample.json").unlink()
    before = {file.name: file.read_bytes() for file in source.iterdir()}

    standalone = tmp_path / "standalone"
    with ZipFile(export_exploration(source, tmp_path / "export")) as archive:
        assert json.loads(archive.read("sample.json")) == samples
        assert b"private-" not in archive.read("sample.json")
        assert json.loads(archive.read("result.json"))["input_columns"] == list(samples[0])
        archive.extractall(standalone)
    assert {file.name: file.read_bytes() for file in source.iterdir()} == before
    for flags, expected in [([], predictions), (["--project"], {"projection": coords})]:
        output = subprocess.check_output(
            [sys.executable, "-E", "inference.py", *flags], cwd=standalone, timeout=60,
        )
        assert json.loads(output) == expected


def test_curriculum_bilingual_integrity_and_offline_flags() -> None:
    curriculum_path = (
        Path(__file__).resolve().parents[1] / "src" / "neurostudio" / "curriculum.json"
    )
    curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
    lessons = curriculum["lessons"]
    assert len(lessons) == 12
    assert lessons[0]["id"] == "data" and lessons[0]["correct"] == 0
    required_keys = (
        "id",
        "title",
        "title_en",
        "goal",
        "goal_en",
        "steps",
        "steps_en",
        "question",
        "question_en",
        "choices",
        "choices_en",
        "correct",
        "offline_ready",
        "requirements",
        "requirements_en",
        "answer",
        "answer_en",
        "exercise",
        "exercise_en",
        "template",
        "source",
        "code",
    )
    for lesson in lessons:
        for key in required_keys:
            assert key in lesson, (lesson.get("id"), key)
        assert isinstance(lesson["offline_ready"], bool)
        assert lesson["source"]["url"].startswith("https://")
        assert 0 <= lesson["correct"] < len(lesson["choices"])
        assert len(lesson["choices"]) == len(lesson["choices_en"])
        # Ensure GAN/diffusion/CLIP phantom instructions are not listed as live UI workflows
        combined = " ".join(lesson["steps"] + lesson["steps_en"]).lower()
        assert "thử gan/diffusion" not in combined
        assert "thử nhiều prompt" not in combined


@pytest.mark.parametrize("missing", [False, True])
def test_82_boolean_cluster_input_survives_imputation_and_export(tmp_path, missing):
    path = tmp_path / "membership.csv"
    path.write_text(
        "n,member\n" + "".join(
            f"{i},\n" if missing and i == 2 else f"{i},{bool(i % 2)}\n"
            for i in range(12)
        ),
        encoding="utf-8-sig",
    )
    run = tmp_path / "run"
    run_exploration(
        dict(seed=42, sample_limit=100, method="kmeans", projection="pca", clusters=2),
        {"kind": "csv", "path": str(path)}, run,
    )
    samples = [{"n": 0.125, "member": False}, {"n": 1.125, "member": True}]
    assert json.loads((run / "sample.json").read_bytes()) == samples
    clusters = predict_clusters(run, samples)
    coordinates = transform_projection(run, samples)
    (run / "sample.json").write_text('[{"private": "sentinel"}]', encoding="utf-8")
    cli = tmp_path / "cli"
    with ZipFile(export_exploration(run, tmp_path / "export")) as archive:
        assert json.loads(archive.read("sample.json")) == samples
        archive.extractall(cli)
    for args, expected in [([], clusters), (["--project"], {"projection": coordinates})]:
        result = subprocess.check_output(
            [sys.executable, "-E", "inference.py", *args], cwd=cli, timeout=60,
        )
        assert json.loads(result) == expected


@pytest.mark.parametrize("missing", [2, 8])
def test_synthetic_cluster_sample_with_missing_cells(tmp_path, missing):
    path = tmp_path / "input.csv"
    path.write_text("x,y,tag\n" + "".join(
        f"{i},,\n" if i == missing else f"{i},{i*i},private-{i}\n"
        for i in range(12)
    ), encoding="utf-8")
    run = tmp_path / "run"
    result = run_exploration(
        dict(seed=42, sample_limit=100, method="kmeans", projection="pca", clusters=2),
        {"kind": "csv", "path": str(path)}, run,
    )
    assert result["metrics"]["samples"] == 12
    assert (run / "clusters.csv").is_file()
    example = json.loads((run / "sample.json").read_text(encoding="utf-8"))
    assert example[0] == {"x": 0.125, "y": 0.125, "tag": "example-0"}
    if missing == 8:
        # Older runs have encoded feature names but no column types.
        result.pop("feature_dtypes")
        (run / "result.json").write_text(json.dumps(result), encoding="utf-8")
    (run / "sample.json").write_text('[{"tag":"private"}]', encoding="utf-8")
    with ZipFile(export_exploration(run, tmp_path / "export")) as archive:
        assert json.loads(archive.read("sample.json")) == example
        archive.extractall(tmp_path / "standalone")
    subprocess.run([sys.executable, "-E", "inference.py"],
                   check=True, cwd=tmp_path / "standalone", timeout=60)
