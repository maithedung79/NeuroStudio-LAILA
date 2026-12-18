"""Regressions from issues #173–195 and their follow-up comments."""

import json
import struct
import wave
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image, PngImagePlugin

from neurostudio import task_datasets, worker
from neurostudio.engine import benchmarks, portable, tasks
from neurostudio.engine.exploration import run_exploration
from neurostudio.util import atomic_json, file_hash


def write_manifest(tmp_path, task, splits, labels=None):
    path = tmp_path / "manifest.json"
    atomic_json(
        path,
        dict(
            format="neurostudio.task-dataset.v1",
            task=task,
            labels=labels or ["A", "B"],
            splits=splits,
        ),
    )
    return path


@pytest.mark.parametrize("third", ["2", "A"])
def test_text_csv_retains_codes_and_text(tmp_path, third):
    source = tmp_path / "input.csv"
    source.write_text(
        "text,label\n"
        + "".join(f"00{i},{['01', '1', third][i % 3]}\n" for i in range(30))
    )
    data = tasks.load_dataset(task_datasets.create_text_csv(source, tmp_path / "out"))
    assert set(data["labels"]) == {"01", "1", third}
    rows = [r for split in data["splits"].values() for r in split]
    assert len(rows) == 30
    for row in rows:
        i = int(row["text"])
        assert row["text"] == f"00{i}"
        assert data["labels"][row["label"]] == ["01", "1", third][i % 3]


@pytest.mark.parametrize(
    "pair", [("train", "validation"), ("train", "test"), ("validation", "test")]
)
@pytest.mark.parametrize("media", ["png", "wav"])
@pytest.mark.parametrize("metadata", [False, True])
def test_decoded_media_leakage(tmp_path, pair, media, metadata):
    splits = {}
    for s, split in enumerate(["train", "validation", "test"]):
        rows = []
        for i in range(2):
            key = 0 if split in pair else 1
            path = tmp_path / f"{split}-{i}.{media}"
            if media == "png":
                info = PngImagePlugin.PngInfo()
                info.add_text("Comment", split if metadata else "same")
                Image.new("RGB", (8, 8), (20 + key * 100, i * 100, 10)).save(
                    path, pnginfo=info
                )
            else:
                with wave.open(str(path), "wb") as f:
                    f.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                    f.writeframes(struct.pack("<h", 10 + key * 100 + i) * 800)
                if metadata:
                    content = (
                        path.read_bytes()
                        + b"JUNK"
                        + struct.pack("<I", 4)
                        + split[:4].encode().ljust(4, b" ")
                    )
                    path.write_bytes(
                        content[:4] + struct.pack("<I", len(content) - 8) + content[8:]
                    )
            rows.append(
                {("image" if media == "png" else "audio"): path.name, "label": i}
            )
        splits[split] = rows
    path = write_manifest(
        tmp_path,
        "image_classification" if media == "png" else "audio_classification",
        splits,
    )
    with pytest.raises(ValueError, match="DATASET_LEAKAGE"):
        tasks.load_dataset(path)


@pytest.mark.parametrize("starts", [(0, 10, 20), (20, 10, 0), (0, 4, 20)])
def test_time_series_order(tmp_path, starts):
    splits = {
        s: [
            dict(
                values=list(range(i, i + 4)),
                target=i + 4,
                label=0,
                source_start=i,
                source_end=i + 4,
            )
            for i in range(start, start + 3)
        ]
        for s, start in zip(["train", "validation", "test"], starts)
    }
    path = write_manifest(tmp_path, "time_series", splits, ["forecast"])
    if starts == (0, 10, 20):
        assert tasks.load_dataset(path)["chronology_checked"] is True
    else:
        with pytest.raises(ValueError, match="SERIES_TIME"):
            tasks.load_dataset(path)


def test_legacy_series_is_not_claimed_chronological(tmp_path):
    splits = {
        s: [dict(values=[i, i + 1], target=i + 2, label=0)]
        for s, i in zip(["train", "validation", "test"], [0, 10, 20])
    }
    assert (
        tasks.load_dataset(
            write_manifest(tmp_path, "time_series", splits, ["forecast"])
        )["chronology_checked"]
        is False
    )


@pytest.mark.parametrize("method", ["kmeans", "agglomerative", "dbscan"])
@pytest.mark.parametrize("seed", [42, 43, 44, 45])
def test_rare_cluster_keeps_results(tmp_path, method, seed):
    path = tmp_path / "source.csv"
    pd.DataFrame({"x": [0] * 1999 + [500]}).to_csv(path, index=False)
    result = run_exploration(
        dict(
            method=method,
            seed=seed,
            clusters=2,
            projection="pca",
            sample_limit=2000,
            eps=0.5,
            min_samples=1,
        ),
        dict(kind="csv", path=str(path), hash=file_hash(path)),
        tmp_path / "out",
    )
    assert sorted(result["cluster_counts"].values()) == [1, 1999]
    assert len(result["points"]) == 2000
    assert np.isfinite(result["metrics"]["silhouette"])
    assert len(pd.read_csv(tmp_path / "out" / "clusters.csv")) == 2000


def test_profile_exploration_reject_changed_csv(tmp_path):
    from neurostudio.engine.data import profile

    path = tmp_path / "source.csv"
    path.write_text("x,target\n1,0\n2,1\n")
    desc = dict(kind="csv", path=str(path), hash=file_hash(path))
    assert profile(desc)["rows"] == 2
    path.write_text("x,target\n3,0\n4,1\n")
    for operation in [
        lambda: profile(desc),
        lambda: run_exploration({}, desc, tmp_path / "out"),
    ]:
        with pytest.raises(ValueError, match="DATASET_CHANGED"):
            operation()
    assert not (tmp_path / "out" / "result.json").exists()


@pytest.mark.parametrize("kind", ["task_study", "task_import"])
def test_worker_rejects_changed_manifest_before_publish(tmp_path, kind):
    path = task_datasets.create_demo(tmp_path / "source", "text_classification")
    descriptor = dict(path=str(path), hash=file_hash(path))
    data = json.loads(path.read_text())
    data["splits"]["train"][0]["text"] += " changed"
    atomic_json(path, data)
    out = tmp_path / "job"
    out.mkdir()
    task = dict(
        kind=kind,
        dataset=descriptor,
        candidates=[],
        adapt_source=descriptor,
        directory=str(tmp_path / "child"),
        adapt_task="text_generation",
    )
    atomic_json(out / "task.json", task)
    worker.main(out)
    assert json.loads((out / "status.json").read_text())["state"] == "FAILED"
    assert "DATASET_CHANGED" in (out / "events.jsonl").read_text()
    assert not (out / "result.json").exists()
    assert not (tmp_path / "child").exists()


def test_benchmark_uses_loader_text_identity(tmp_path):
    rows = dict(
        test=[dict(text="Café , news", label=0)],
        validation=[
            dict(text="Cafe\u0301,news", label=0),
            dict(text="other news", label=1),
        ],
        train=[dict(text="one train", label=0), dict(text="two train", label=1)],
    )
    benchmarks.write(tmp_path, "test", "text_classification", ["A", "B"], rows, {})
    data = tasks.load_dataset(tmp_path / "text_classification.json")
    assert data["counts"] == dict(test=1, validation=1, train=2)
    assert data["deduplication"]["removed"]["validation"] == 1


def test_signed_zero_identity_keeps_categorical_codes():
    frame = pd.DataFrame(
        {"x": [1.0, 1.0, 1.0], "z": [0.0, -0.0, 1.0], "code": ["001", "001", "001"]}
    )
    keys = portable.row_identities(frame).tolist()
    assert np.array_equal(frame.iloc[0].to_numpy(), frame.iloc[1].to_numpy())
    assert keys[0] == keys[1] != keys[2]
    frame.loc[1, "code"] = "1"
    assert portable.row_identities(frame)[0] != portable.row_identities(frame)[1]


@pytest.mark.parametrize(
    "pair", [("train", "validation"), ("train", "test"), ("validation", "test")]
)
def test_split_import_blocks_signed_zero(tmp_path, pair):
    from neurostudio.engine.split_import import build

    files = {}
    for split in ["train", "validation", "test"]:
        path = tmp_path / f"{split}.csv"
        z = "0.0" if split == pair[0] else "-0.0" if split == pair[1] else "2.0"
        path.write_text(
            "x,z,target\n" + "".join(f"{i},{z},{i % 2}\n" for i in range(30))
        )
        files[split] = str(path)
    with pytest.raises(ValueError, match="DATA_LEAKAGE"):
        build(
            dict(
                directory=str(tmp_path / "out"),
                files=files,
                target="target",
                task="classification",
                mode="manual",
            )
        )


def test_split_import_preserves_categories_and_model_vectors(tmp_path):
    from neurostudio.engine.split_import import build
    from neurostudio.core.templates import template
    from neurostudio.core.validation import resolve

    files = {}
    offset = 0
    for split, codes in [
        ("train", ["001", "A"] * 10),
        ("validation", ["001", "002"] * 3),
        ("test", ["A", "001"] * 3),
    ]:
        path = tmp_path / f"{split}.csv"
        pd.DataFrame(
            {
                "id": range(offset, offset + len(codes)),
                "code": codes,
                "target": [i % 2 for i in range(len(codes))],
            }
        ).to_csv(path, index=False)
        offset += len(codes)
        files[split] = str(path)
    desc = build(
        dict(
            directory=str(tmp_path / "out"),
            files=files,
            target="target",
            task="classification",
            mode="manual",
            dataset_id="qa",
            name="qa",
        )
    )
    p = template("iris_rf")
    p.classes = 2
    frame, y, _ = portable.tabular_data(resolve(p), desc)
    assert frame.iloc[20]["code"] == "001"
    prep = portable.tabular_preprocessor(resolve(p), frame)
    prep.fit(frame.iloc[desc["splits"]["train"]])
    vectors = prep.transform(frame)
    names = prep.get_feature_names_out().tolist()
    columns = [i for i, name in enumerate(names) if "code_" in name]
    if hasattr(vectors, "toarray"):
        vectors = vectors.toarray()
    assert (
        vectors[0, columns].tolist()
        == vectors[20, columns].tolist()
        == vectors[27, columns].tolist()
    )
    assert vectors[0, columns].sum() == 1


@pytest.mark.parametrize("dimension", [1, 2, 3])
@pytest.mark.parametrize("padding", [3, 4, 5, "same"])
def test_circular_padding_matches_torch(dimension, padding):
    torch = pytest.importorskip("torch")
    from neurostudio.engine.layers import LAYER_SPECS, infer_layer, make_layer

    name = f"Conv{dimension}D"
    params = {k: v["default"] for k, v in LAYER_SPECS[name]["params"].items()}
    params.update(
        in_channels=3,
        out_channels=2,
        kernel_size=10 if padding == "same" else 3,
        padding=padding,
        padding_mode="circular",
    )
    shape = [1, 3] + [4] * dimension
    if padding in [5, "same"]:
        with pytest.raises(ValueError, match="Circular padding"):
            infer_layer(name, params, [shape])
        with pytest.raises(RuntimeError, match="wrapping"):
            make_layer(name, params)(torch.zeros(shape))
    else:
        inferred, _ = infer_layer(name, params, [shape])
        assert list(make_layer(name, params)(torch.zeros(shape)).shape) == inferred


@pytest.mark.parametrize("single", ["validation", "test"])
@pytest.mark.parametrize("primary", ["rmse", "r2"])
def test_single_series_sample_json_and_explicit_r2_error(tmp_path, single, primary):
    pytest.importorskip("torch")
    from test_local4b_tasks_and_torch import _task_cfg

    splits = {
        split: [
            dict(
                values=list(range(i, i + 4)),
                target=i + 4,
                label=0,
                source_start=i,
                source_end=i + 4,
            )
            for i in range(start, start + (1 if split == single else 6))
        ]
        for split, start in [("train", 0), ("validation", 10), ("test", 20)]
    }
    path = write_manifest(tmp_path, "time_series", splits, ["forecast"])
    cfg = _task_cfg(
        "time_series", "linear_forecaster", metrics=[primary], primary_metric=primary
    )
    out = tmp_path / "run"
    if primary == "r2" and single == "validation":
        with pytest.raises(ValueError, match="SERIES_R2_SAMPLES"):
            tasks.train(cfg, path, out)
        assert not (out / "model.safetensors").exists()
        return
    tasks.train(cfg, path, out)
    if primary == "r2":
        with pytest.raises(ValueError, match="SERIES_R2_SAMPLES"):
            tasks.holdout(out, path)
        assert not (out / "test-evaluation.json").exists()
    else:
        result = tasks.holdout(out, path)
        assert np.isfinite(result["rmse"])
        for name in ["history.json", "test-evaluation.json"]:
            json.loads(
                (out / name).read_text(),
                parse_constant=lambda value: pytest.fail(value),
            )


@pytest.mark.parametrize("model_name", ["causal_gru", "seq2seq_gru"])
def test_generation_prompt_ignores_answer_for_causal(tmp_path, monkeypatch, model_name):
    pytest.importorskip("torch")
    from test_local4b_tasks_and_torch import _task_cfg

    path = task_datasets.create_demo(tmp_path, "text_generation")
    cfg = _task_cfg(
        "text_generation",
        model_name,
        hidden_size=16,
        max_length=12,
        metrics=["perplexity", "bleu", "rouge_l"],
    )
    out = tmp_path / "run"
    tasks.train(cfg, path, out)
    model, tokenizer, vocab, cfg, labels = tasks.restore(out)
    data = tasks.load_dataset(path)
    prompts = []
    original = tasks.generate_text

    def generate(model, config, vocab, prompt, tokenizer):
        prompts.append(prompt)
        return original(model, config, vocab, prompt, tokenizer)

    monkeypatch.setattr(tasks, "generate_text", generate)
    rows = data["splits"]["validation"][:2]
    tasks.evaluate(model, rows, data, cfg, vocab, tokenizer, "cpu", lambda: None)
    before = prompts[:]
    prompts.clear()
    changed = [{**row, "target_text": "unrelated alternative answer"} for row in rows]
    tasks.evaluate(model, changed, data, cfg, vocab, tokenizer, "cpu", lambda: None)
    assert prompts == before
    if model_name == "seq2seq_gru":
        assert before == [r["text"] for r in rows]
    else:
        assert before == [
            " ".join(tasks.tokens(r["text"])[: len(tasks.tokens(r["text"])) // 2])
            for r in rows
        ]


@pytest.mark.parametrize("interrupt_epoch", [1, 4])
def test_resume_recovers_best_after_failed_replace(
    tmp_path, monkeypatch, interrupt_epoch
):
    torch = pytest.importorskip("torch")
    from test_local4b_tasks_and_torch import _cpu_image_project
    from neurostudio.compiler import compile_project

    project, desc = _cpu_image_project(tmp_path)
    project.training.seed = 43
    project.training.epochs = 6
    spec = compile_project(project, tmp_path / "compiled")
    reference = tmp_path / "reference"
    portable.train(spec, desc, reference)
    parent = tmp_path / "interrupted"
    real_replace = portable.os.replace

    def interrupted(source, destination):
        destination = Path(destination)
        if destination == parent / "best.pt":
            state = torch.load(source, weights_only=False)
            if state["epoch"] == interrupt_epoch:
                raise OSError(28, "simulated ENOSPC during best publication")
        return real_replace(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(portable.os, "replace", interrupted)
        with pytest.raises(OSError, match="ENOSPC"):
            portable.train(spec, desc, parent)
    before = {p.name: p.read_bytes() for p in parent.iterdir() if p.is_file()}
    resumed = tmp_path / "resumed"
    portable.train(spec, desc, resumed, resume=parent / "last.pt")
    expected = torch.load(reference / "best.pt", weights_only=False)
    actual = torch.load(resumed / "best.pt", weights_only=False)
    assert expected["epoch"] == actual["epoch"]
    assert all(
        torch.equal(expected["model"][k], actual["model"][k]) for k in expected["model"]
    )
    assert (reference / "model.safetensors").read_bytes() == (
        resumed / "model.safetensors"
    ).read_bytes()
    assert {p.name: p.read_bytes() for p in parent.iterdir() if p.is_file()} == before


@pytest.mark.parametrize("mutation", ["replace", "add", "remove", "inventory"])
@pytest.mark.parametrize("manual", [False, True])
def test_image_conversion_verifies_inventory(tmp_path, mutation, manual):
    from test_local4b_tasks_and_torch import _cpu_image_project

    _, desc = _cpu_image_project(tmp_path)
    root = Path(desc["path"])
    inventory = {p.relative_to(root).as_posix(): file_hash(p) for p in root.glob("*/*")}
    ip = tmp_path / "inventory.json"
    atomic_json(ip, inventory)
    desc.update(inventory_path=str(ip), inventory_hash=file_hash(ip))
    if manual:
        desc["splits"] = dict(
            train=[0, 1, 6, 7], validation=[2, 3, 8, 9], test=[4, 5, 10, 11]
        )
    # Intact sources preserve every member's path and split.
    output = task_datasets.create_image_task(desc)
    original = json.loads(output.read_text())
    assert sum(len(rows) for rows in original["splits"].values()) == 12
    output.unlink()
    first = root / next(iter(inventory))
    if mutation == "replace":
        Image.new("RGB", (32, 32), (238, 10, 40)).save(first)
    elif mutation == "add":
        Image.new("RGB", (32, 32), (3, 4, 5)).save(root / first.parent.name / "000.png")
    elif mutation == "remove":
        first.unlink()
    else:
        atomic_json(ip, {})
    with pytest.raises(ValueError, match="DATASET_CHANGED"):
        task_datasets.create_image_task(desc)
    assert not output.exists()


@pytest.mark.parametrize("mutation", ["replace", "add", "remove"])
def test_image_export_checks_relocated_dataset(tmp_path, mutation):
    pytest.importorskip("torch")
    import shutil
    import subprocess
    import sys
    from test_local4b_tasks_and_torch import _cpu_image_project
    from neurostudio.compiler import compile_project, export_run
    from zipfile import ZipFile

    project, desc = _cpu_image_project(tmp_path)
    project.training.epochs = 1
    out = tmp_path / "run"
    spec = compile_project(project, out / "compiled-project")
    portable.train(spec, desc, out)
    archive = export_run(out, tmp_path / "export")
    extracted = tmp_path / "standalone"
    with ZipFile(archive) as z:
        assert not any(name.endswith(".png") for name in z.namelist())
        z.extractall(extracted)
    assert np.count_nonzero(np.load(extracted / "artifacts" / "sample.npy")) == 0
    source = json.loads((extracted / "dataset-source.json").read_text())
    assert str(tmp_path) not in json.dumps(source)
    moved = tmp_path / "relocated"
    shutil.copytree(desc["path"], moved)
    source["path"] = str(moved)
    atomic_json(extracted / "dataset-source.json", source)
    subprocess.run(
        [sys.executable, "-E", "evaluate.py"],
        cwd=extracted,
        check=True,
        capture_output=True,
    )
    sample = next(moved.glob("*/*.png"))
    if mutation == "replace":
        Image.new("RGB", (32, 32), (3, 250, 41)).save(sample)
    elif mutation == "add":
        Image.new("RGB", (32, 32), (7, 8, 9)).save(sample.parent / "new.png")
    else:
        sample.unlink()
    for command in ["evaluate.py", "train.py"]:
        result = subprocess.run(
            [sys.executable, "-E", command],
            cwd=extracted,
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0
        assert "DATASET_CHANGED" in result.stderr


def test_feature_maps_discloses_synthetic_input_and_ignores_private_sample(tmp_path):
    pytest.importorskip("torch")
    from test_local4b_tasks_and_torch import _cpu_image_project
    from neurostudio.compiler import compile_project
    from neurostudio.engine.preview import feature_maps

    project, desc = _cpu_image_project(tmp_path)
    project.training.epochs = 1
    out = tmp_path / "run"
    portable.train(compile_project(project, out / "compiled-project"), desc, out)
    result = feature_maps(out)
    assert result["sample_source"] == "synthetic_gradient"
    assert "not a validation sample" in result["note"]
    assert any(row["max"] > row["min"] for row in result["images"])
    np.save(out / "sample.npy", np.ones((3, 32, 32), dtype="float32"))
    changed = feature_maps(out)
    assert changed["images"] == result["images"]


def test_cv_and_automl_fold_matrices_have_no_signed_zero_duplicates(
    tmp_path, monkeypatch
):
    from neurostudio.core.templates import template
    from neurostudio.core.validation import resolve
    from neurostudio.engine import automl as engine
    from neurostudio.automl import PlanInput, make_plan
    from neurostudio.storage import Store
    from sklearn.pipeline import Pipeline

    frame = pd.DataFrame(
        {
            "x": list(range(30)) * 2 + list(range(30, 60)),
            "z": [0.0] * 30 + [-0.0] * 30 + [1.0] * 30,
            "target": [i % 2 for i in range(90)],
        }
    )
    path = tmp_path / "source.csv"
    frame.to_csv(path, index=False)
    splits = dict(
        train=list(range(60)), validation=list(range(60, 75)), test=list(range(75, 90))
    )
    desc = dict(
        id="signed-zero",
        kind="csv",
        path=str(path),
        hash=file_hash(path),
        splits=splits,
    )
    store = Store(tmp_path)
    project = template("iris_rf")
    project.classes = 2
    project.data.dataset_id = desc["id"]
    spec = resolve(project)
    record = store.create(project.model_dump())
    job = store.enqueue(
        "train",
        dict(project=spec, dataset=desc, project_revision=1),
        project_id=record["id"],
    )
    out = tmp_path / "runs" / job["id"]
    portable.train(spec, desc, out)
    store.state(job["id"], "COMPLETED")
    original_fit, original_predict = Pipeline.fit, Pipeline.predict
    seen = {}
    counts = []

    def fit(model, x, y, **kwargs):
        seen[id(model)] = x.to_numpy(copy=True)
        return original_fit(model, x, y, **kwargs)

    def predict(model, x, **kwargs):
        trained = seen[id(model)]
        # Compare actual numeric matrices, independently of row_identities.
        duplicates = sum(
            any(np.array_equal(a, b) for b in trained) for a in x.to_numpy()
        )
        counts.append(duplicates)
        return original_predict(model, x, **kwargs)

    monkeypatch.setattr(Pipeline, "fit", fit)
    monkeypatch.setattr(Pipeline, "predict", predict)
    portable.cross_validate_training(spec, desc, folds=3)
    assert counts == [0, 0, 0]
    counts.clear()
    plan = make_plan(
        store,
        tmp_path / "runs",
        PlanInput(
            source_run=job["id"],
            families=["DecisionTree", "LogisticRegression"],
            candidates=2,
            folds=3,
            metric="accuracy_mean",
        ),
    )
    report = engine.automl(
        dict(
            plan=plan,
            source_spec=dict(project=spec, dataset=desc),
            source_directory=str(out),
        ),
        tmp_path / "automl",
        lambda *_: None,
        lambda: None,
    )
    assert report["completed_folds"] == 6
    assert counts == [0] * 6


@pytest.mark.parametrize("dimension", [1, 2, 3])
@pytest.mark.parametrize(
    "kernel,dilation,valid", [(9, 1, True), (10, 1, False), (5, 2, True), (6, 2, False)]
)
def test_circular_same_checks_both_sides_on_each_axis(
    dimension, kernel, dilation, valid
):
    torch = pytest.importorskip("torch")
    from neurostudio.engine.layers import LAYER_SPECS, infer_layer, make_layer

    name = f"Conv{dimension}D"
    params = {k: v["default"] for k, v in LAYER_SPECS[name]["params"].items()}
    params.update(
        in_channels=3,
        out_channels=2,
        padding="same",
        padding_mode="circular",
        kernel_size=[1] * (dimension - 1) + [kernel],
        dilation=[1] * (dimension - 1) + [dilation],
    )
    shape = [1, 3] + [4] * dimension
    if valid:
        inferred, _ = infer_layer(name, params, [shape])
        assert list(make_layer(name, params)(torch.zeros(shape)).shape) == inferred
    else:
        with pytest.raises(ValueError, match="Circular padding"):
            infer_layer(name, params, [shape])
        with pytest.raises(RuntimeError, match="wrapping"):
            make_layer(name, params)(torch.zeros(shape))
