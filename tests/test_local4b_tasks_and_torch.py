"""Local 4B verification (#60-#65): PyTorch ModelGraph & all 8 Task Studio workflows."""

from __future__ import annotations

import datetime as dt
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import unicodedata
import wave
from zipfile import ZipFile

from fastapi.testclient import TestClient
import numpy as np
from PIL import Image
import pytest

from neurostudio import task_datasets
from neurostudio.advanced_schema import TaskTraining
from neurostudio.api import create_app
from neurostudio.compiler import compile_project, export_run
from neurostudio.core.templates import template
from neurostudio.core.validation import validate
from neurostudio.engine import portable, tasks
from neurostudio.engine.layers import LAYER_SPECS, infer_layer, validate_parameter
from neurostudio.task_export import export_task


def _write_png(path: Path, size: tuple[int, int], rgb: tuple[int, int, int], *, fmt: str = "PNG") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, rgb)
    img.save(path, format=fmt)
    return path


def _write_wav(
    path: Path,
    *,
    rate: int = 8000,
    channels: int = 1,
    seconds: float = 0.5,
    freq: float = 440.0,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = max(0, int(rate * seconds))
    samples = bytearray()
    for i in range(frames):
        val = int(12000 * math.sin(2.0 * math.pi * freq * i / max(1, rate)))
        packed = struct.pack("<h", max(-32767, min(32767, val)))
        samples.extend(packed * channels)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(samples))
    return path


def _task_cfg(task: str, model: str, **overrides) -> dict:
    base = TaskTraining.model_validate(
        {
            "name": f"test-{task}-{model}",
            "dataset_id": f"ds-{task}",
            "task": task,
            "model": model,
            "epochs": 1,
            "batch_size": 2,
            "learning_rate": 0.005,
            "device": "cpu",
            "pretrained": False,
        }
    ).model_dump()
    base.update(overrides)
    return base


def _run_standalone_inference(extracted: Path, *args: str) -> str:
    env = {**os.environ, "PYTHONUTF8": "1"}
    out = subprocess.check_output(
        [sys.executable, "-E", "inference.py", *args],
        cwd=extracted,
        env=env,
        timeout=90,
    )
    return out.decode("utf-8")


# ---------------------------------------------------------------------------
# Pure-Python checks (always run, with or without PyTorch installed)
# ---------------------------------------------------------------------------


def test_60_layers_negative_reduce_dims_and_graph_validation() -> None:
    for layer_name in ("ReduceMean", "ReduceSum", "ReduceMax"):
        rule = LAYER_SPECS[layer_name]["params"]["dim"]
        assert validate_parameter(-1, rule) is True
        assert validate_parameter([-1, -2], rule) is True
        assert validate_parameter([-9], rule) is False
        shape, params = infer_layer(layer_name, {"dim": [-1, -2], "keepdim": False}, [["B", 4, 8, 8]])
        assert shape == ["B", 4]
        assert params == 0

    cifar = template("cifar10")
    rep = validate(cifar)
    assert rep["ok"] is True


@pytest.mark.parametrize("variant", ["unicode", "spacing"])
def test_63_equivalent_vietnamese_text_cannot_cross_splits(tmp_path: Path, variant: str) -> None:
    def equivalent(text):
        if variant == "unicode":
            return unicodedata.normalize("NFD", text)
        return text.replace("!", " !")

    csv = tmp_path / "text.csv"
    lines = ["text,label"]
    for label in ("tốt", "kém"):
        for i in range(10):
            line = f"Tiếng Việt {label} {i}!,{label}"
            lines.extend([line, equivalent(line)])
    csv.write_text("\n".join(lines), encoding="utf-8")
    manifest = task_datasets.create_text_csv(csv, tmp_path / "import", seed=42)
    data = tasks.load_dataset(manifest)
    assert data["labels"] == ["kém", "tốt"]
    assert data["deduplication"]["removed"] == 20
    assert sum(data["counts"].values()) == 20
    seen = set()
    for rows in data["splits"].values():
        for row in rows:
            key = tuple(tasks.tokens(row["text"]))
            assert key not in seen
            seen.add(key)

    # A manually supplied manifest bypasses CSV import. Check it independently.
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    original = raw["splits"]["train"][0]["text"]
    raw["splits"]["test"][0]["text"] = equivalent(original)
    for task in ("text_classification", "text_generation"):
        raw["task"] = task
        manifest.write_text(json.dumps(raw), encoding="utf-8")
        with pytest.raises(ValueError, match="DATASET_LEAKAGE"):
            tasks.load_dataset(manifest)

    lines[2] = lines[2].rsplit(",", 1)[0] + ",kém"
    csv.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(ValueError, match="LABEL_CONFLICT"):
        task_datasets.create_text_csv(csv, tmp_path / "conflict")


def test_61_to_65_dataset_contracts_and_rejections(tmp_path: Path) -> None:
    # 1. Text CSV with UTF-8 BOM + mixed NFC/NFD Vietnamese + stripped labels
    nfc = unicodedata.normalize("NFC", "tiếng Việt rất hay")
    nfd = unicodedata.normalize("NFD", "sản phẩm tuyệt vời")
    txt_csv = tmp_path / "vi_text.csv"
    lines = ["text,label"]
    for i in range(16):
        txt = f"{nfc} {i}" if i % 2 == 0 else f"{nfd} {i}"
        lbl = " tích_cực " if i % 2 == 0 else " tiêu_cực "
        lines.append(f"{txt},{lbl}")
    txt_csv.write_bytes(("\ufeff" + "\n".join(lines) + "\n").encode("utf-8"))
    txt_manifest = Path(task_datasets.create_text_csv(txt_csv, tmp_path / "txt_ds"))
    txt_meta = json.loads(txt_manifest.read_text(encoding="utf-8"))
    assert set(txt_meta["labels"]) == {"tích_cực", "tiêu_cực"}

    bad_txt = tmp_path / "bad_text.csv"
    bad_txt.write_text("text,label\nhello,\nworld,pos\n", encoding="utf-8")
    with pytest.raises(ValueError, match="CSV_MISSING"):
        task_datasets.create_text_csv(bad_txt, tmp_path / "txt_bad")

    malformed_txt = tmp_path / "malformed.csv"
    malformed_txt.write_bytes(b"\xff\xfe\x00not_utf8")
    with pytest.raises(ValueError, match="CSV_FORMAT"):
        task_datasets.create_text_csv(malformed_txt, tmp_path / "txt_bad_fmt")

    # 2. Time series CSV strictly chronological 70/15/15 (no shuffle) + error paths
    base_dt = dt.datetime(2025, 1, 1)
    series_csv = tmp_path / "series.csv"
    s_lines = ["ts,val"]
    for i in range(60):
        s_lines.append(f"{(base_dt + dt.timedelta(days=i)).strftime('%Y-%m-%d')},{10.0 + i:.2f}")
    series_csv.write_bytes(("\ufeff" + "\n".join(s_lines) + "\n").encode("utf-8"))
    series_manifest = Path(
        task_datasets.create_series_csv(series_csv, tmp_path / "series_ds", value_column="val", time_column="ts", window=4, horizon=1)
    )
    series_meta = json.loads(series_manifest.read_text(encoding="utf-8"))
    tr = series_meta["splits"]["train"]
    va = series_meta["splits"]["validation"]
    te = series_meta["splits"]["test"]
    assert max(item["target"] for item in tr) < min(item["target"] for item in va)
    assert max(item["target"] for item in va) < min(item["target"] for item in te)

    bad_num = tmp_path / "bad_num.csv"
    bad_num.write_text("ts,val\n" + "\n".join(f"2025-01-01,{i if i != 5 else 'oops'}" for i in range(55)), encoding="utf-8")
    with pytest.raises(ValueError, match="SERIES_VALUES"):
        task_datasets.create_series_csv(bad_num, tmp_path / "bad_s1", value_column="val")

    bad_time = tmp_path / "bad_time.csv"
    bad_time.write_text("ts,val\n" + "\n".join(f"{'not-a-date' if i == 3 else '2025-01-01'},{i}" for i in range(55)), encoding="utf-8")
    with pytest.raises(ValueError, match="SERIES_TIME"):
        task_datasets.create_series_csv(bad_time, tmp_path / "bad_s2", value_column="val", time_column="ts")

    with pytest.raises(ValueError, match="SERIES_SPLIT"):
        task_datasets.create_series_csv(series_csv, tmp_path / "bad_s3", value_column="val", time_column="ts", window=50, horizon=5)

    # 3. Image folder task manifest stores POSIX paths (4 distinct images per class)
    img_root = tmp_path / "img_src"
    for cls_name, rgb in [("cat", (180, 30, 30)), ("dog", (30, 30, 180))]:
        for idx in range(4):
            _write_png(img_root / cls_name / f"{idx}.png", (16, 16), (rgb[0] + idx * 8, rgb[1] + idx * 5, rgb[2]))
    img_manifest = Path(task_datasets.create_image_task({"id": "img1", "name": "img_ds", "path": str(img_root), "hash": "h1"}))
    img_meta = json.loads(img_manifest.read_text(encoding="utf-8"))
    for split_items in img_meta["splits"].values():
        for item in split_items:
            assert "\\" not in item["image"]

    # 4. Corrupt image / single class / bad mask / bad bbox / bad WAV / uneven series window
    corrupt_dir = tmp_path / "corrupt_ds"
    corrupt_dir.mkdir()
    (corrupt_dir / "bad.png").write_bytes(b"not-a-png")
    _write_png(corrupt_dir / "ok.png", (16, 16), (10, 20, 30))
    _write_png(corrupt_dir / "v.png", (16, 16), (20, 30, 40))
    _write_png(corrupt_dir / "t.png", (16, 16), (30, 40, 50))
    (corrupt_dir / "manifest.json").write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "image_classification",
                "labels": ["a", "b"],
                "splits": {
                    "train": [{"image": "bad.png", "label": 0}, {"image": "ok.png", "label": 1}],
                    "validation": [{"image": "v.png", "label": 0}],
                    "test": [{"image": "t.png", "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="IMAGE_CORRUPT"):
        tasks.load_dataset(corrupt_dir / "manifest.json", task="image_classification")

    one_cls = tmp_path / "one_cls_ds"
    one_cls.mkdir()
    _write_png(one_cls / "a.png", (16, 16), (10, 20, 30))
    _write_png(one_cls / "b.png", (16, 16), (20, 30, 40))
    _write_png(one_cls / "c.png", (16, 16), (30, 40, 50))
    _write_png(one_cls / "d.png", (16, 16), (40, 50, 60))
    (one_cls / "manifest.json").write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "image_classification",
                "labels": ["only", "unused"],
                "splits": {
                    "train": [{"image": "a.png", "label": 0}, {"image": "b.png", "label": 0}],
                    "validation": [{"image": "c.png", "label": 1}],
                    "test": [{"image": "d.png", "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="DATASET_CLASSES"):
        tasks.load_dataset(one_cls / "manifest.json", task="image_classification")

    # Mask mismatch & multiclass bounds
    seg_bad = tmp_path / "seg_bad"
    seg_bad.mkdir()
    _write_png(seg_bad / "img.png", (16, 16), (100, 100, 100))
    _write_png(seg_bad / "img_v.png", (16, 16), (110, 100, 100))
    _write_png(seg_bad / "img_t.png", (16, 16), (120, 100, 100))
    Image.new("L", (8, 8), 1).save(seg_bad / "mask_small.png")
    Image.new("L", (16, 16), 1).save(seg_bad / "mask_ok.png")
    (seg_bad / "manifest.json").write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "segmentation",
                "labels": ["bg", "fg"],
                "splits": {
                    "train": [{"image": "img.png", "mask": "mask_small.png", "label": 1}],
                    "validation": [{"image": "img_v.png", "mask": "mask_ok.png", "label": 1}],
                    "test": [{"image": "img_t.png", "mask": "mask_ok.png", "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="MASK_SIZE"):
        tasks.load_dataset(seg_bad / "manifest.json", task="segmentation")

    Image.new("L", (16, 16), 9).save(seg_bad / "mask_oob.png")
    (seg_bad / "manifest.json").write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "segmentation",
                "labels": ["bg", "c1", "c2"],
                "splits": {
                    "train": [{"image": "img.png", "mask": "mask_oob.png", "label": 1}],
                    "validation": [{"image": "img_v.png", "mask": "mask_ok.png", "label": 1}],
                    "test": [{"image": "img_t.png", "mask": "mask_ok.png", "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="MASK_CLASSES"):
        tasks.load_dataset(seg_bad / "manifest.json", task="segmentation")

    # Bad detection box
    det_bad = tmp_path / "det_bad"
    det_bad.mkdir()
    _write_png(det_bad / "img.png", (16, 16), (100, 100, 100))
    _write_png(det_bad / "img_v.png", (16, 16), (110, 100, 100))
    _write_png(det_bad / "img_t.png", (16, 16), (120, 100, 100))
    (det_bad / "manifest.json").write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "detection",
                "labels": ["bg", "obj"],
                "splits": {
                    "train": [{"image": "img.png", "boxes": [[10, 10, 5, 12]], "label": 1}],
                    "validation": [{"image": "img_v.png", "boxes": [[1, 1, 8, 8]], "label": 1}],
                    "test": [{"image": "img_t.png", "boxes": [[1, 1, 8, 8]], "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="DATASET_BOX"):
        tasks.load_dataset(det_bad / "manifest.json", task="detection")

    # Audio checks (corrupt header, >30s WAV, valid mono + stereo audit)
    aud_bad = tmp_path / "aud_bad"
    aud_bad.mkdir()
    (aud_bad / "bad.wav").write_bytes(b"NOT_A_WAVE_FILE")
    _write_wav(aud_bad / "ok_v.wav", rate=8000, channels=1, seconds=0.3, freq=220.0)
    _write_wav(aud_bad / "ok_t.wav", rate=8000, channels=1, seconds=0.3, freq=440.0)
    (aud_bad / "manifest.json").write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "audio_classification",
                "labels": ["a", "b"],
                "splits": {
                    "train": [{"audio": "bad.wav", "label": 0}, {"audio": "ok_v.wav", "label": 1}],
                    "validation": [{"audio": "ok_v.wav", "label": 0}],
                    "test": [{"audio": "ok_t.wav", "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="AUDIO_FORMAT"):
        tasks.load_dataset(aud_bad / "manifest.json", task="audio_classification")

    _write_wav(aud_bad / "long.wav", rate=8000, channels=1, seconds=31.0)
    (aud_bad / "manifest.json").write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "audio_classification",
                "labels": ["a", "b"],
                "splits": {
                    "train": [{"audio": "long.wav", "label": 0}, {"audio": "ok_v.wav", "label": 1}],
                    "validation": [{"audio": "ok_v.wav", "label": 0}],
                    "test": [{"audio": "ok_t.wav", "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="AUDIO_LENGTH"):
        tasks.load_dataset(aud_bad / "manifest.json", task="audio_classification")

    aud_ok = tmp_path / "aud_ok"
    _write_wav(aud_ok / "m1.wav", rate=8000, channels=1, seconds=0.4, freq=220.0)
    _write_wav(aud_ok / "s1.wav", rate=16000, channels=2, seconds=0.4, freq=880.0)
    _write_wav(aud_ok / "v1.wav", rate=8000, channels=1, seconds=0.4, freq=330.0)
    _write_wav(aud_ok / "t1.wav", rate=16000, channels=2, seconds=0.4, freq=660.0)
    (aud_ok / "manifest.json").write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "audio_classification",
                "labels": ["low", "high"],
                "splits": {
                    "train": [{"audio": "m1.wav", "label": 0}, {"audio": "s1.wav", "label": 1}],
                    "validation": [{"audio": "v1.wav", "label": 0}],
                    "test": [{"audio": "t1.wav", "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    loaded_aud = tasks.load_dataset(aud_ok / "manifest.json", task="audio_classification")
    assert set(loaded_aud["audio_audit"]["sample_rates_hz"]) == {8000, 16000}
    assert loaded_aud["audio_audit"]["channels"] == [1, 2]

    # Uneven time_series window rejected
    ts_bad = tmp_path / "ts_bad.json"
    ts_bad.write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "time_series",
                "labels": ["forecast"],
                "splits": {
                    "train": [
                        {"values": [1.0, 2.0, 3.0], "target": 4.0, "label": 0},
                        {"values": [1.0, 2.0], "target": 3.0, "label": 0},
                    ],
                    "validation": [{"values": [4.0, 5.0, 6.0], "target": 7.0, "label": 0}],
                    "test": [{"values": [7.0, 8.0, 9.0], "target": 10.0, "label": 0}],
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="SERIES_WINDOW"):
        tasks.load_dataset(ts_bad, task="time_series")


def test_60_to_65_api_torch_fallback_and_resume_guards(tmp_path: Path) -> None:
    app = create_app(tmp_path / "ws", start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.headers["X-NeuroStudio"] = client.get("/api/v1/session").json()["token"]
        status = client.get("/api/v1/system/status").json()
        assert isinstance(status["engine_nlp"], bool)
        assert isinstance(status["engine_peft"], bool)

        # In environments without PyTorch (e.g. default CI tabular env), torch endpoints return structured errors, never 500
        if not status["engine_torch"]:
            cifar = client.post("/api/v1/datasets/cifar10/download")
            assert cifar.status_code in (400, 422, 503)
            assert "PYTORCH_REQUIRED" in json.dumps(cifar.json())

            torch_proj = client.post("/api/v1/projects", json=template("cifar10").model_dump()).json()
            run_torch = client.post("/api/v1/runs", json={"project_id": torch_proj["id"], "revision": torch_proj["revision"]})
            assert run_torch.status_code in (400, 422, 503)
            assert "PYTORCH_REQUIRED" in json.dumps(run_torch.json())

        # Resume on sklearn project is rejected cleanly with RESUME_UNSUPPORTED
        sk_proj = client.post("/api/v1/projects", json=template("iris").model_dump()).json()
        sk_run = client.post("/api/v1/runs", json={"project_id": sk_proj["id"], "revision": sk_proj["revision"]}).json()
        bad_resume = client.post(
            "/api/v1/runs",
            json={"project_id": sk_proj["id"], "revision": sk_proj["revision"], "resume_from": sk_run["id"]},
        )
        assert bad_resume.status_code == 422
        assert "RESUME_UNSUPPORTED" in json.dumps(bad_resume.json())


# ---------------------------------------------------------------------------
# Real PyTorch CPU end-to-end tests (#60-#65)
# ---------------------------------------------------------------------------


def _cpu_image_project(tmp_path):
    # Synthetic 2-class image folder for PyTorch CNN train -> stop/resume -> export parity
    img_root = tmp_path / "img_cls"
    for cls_idx, (cname, rgb) in enumerate([("red", (180, 20, 20)), ("blue", (20, 20, 180))]):
        for j in range(6):
            _write_png(img_root / cname / f"{cls_idx}_{j}.png", (32, 32), (rgb[0] + j * 5, rgb[1] + j * 3, rgb[2]))
    desc = {"id": "custom_imgs", "kind": "images", "name": "imgs", "path": str(img_root), "hash": "custom-img-v1"}

    proj = template("cifar10")
    proj.classes = 2
    proj.data.dataset_id = "custom_imgs"
    mg = next(g for g in proj.graphs if g.kind == "model")
    next(n for n in mg.nodes if n.type == "Linear").params["out_features"] = 2
    proj.training.epochs = 2
    proj.training.batch_size = 4
    proj.training.device = "cpu"
    return proj, desc


@pytest.mark.parametrize(("epochs", "min_lr"), [(3, 0.0), (5, 0.0001)])
def test_60_resume_completed_cosine_recomputes_lr_and_updates_weights(tmp_path, epochs, min_lr):
    torch = pytest.importorskip("torch")
    project, desc = _cpu_image_project(tmp_path)
    project.training.scheduler = "CosineAnnealingLR"
    project.training.min_lr = min_lr
    first = tmp_path / "first"
    portable.train(compile_project(project, first / "compiled"), desc, first)
    previous = torch.load(first / "last.pt", map_location="cpu", weights_only=False)
    assert previous["optimizer"]["param_groups"][0]["lr"] == pytest.approx(min_lr)

    project.training.epochs = epochs
    resumed = tmp_path / "resumed"
    rates = []
    portable.train(
        compile_project(project, resumed / "compiled"),
        desc,
        resumed,
        resume=first / "last.pt",
        emit=lambda kind, row: rates.append(row["lr"]) if kind == "metric" else None,
    )
    expected = [
        min_lr + (project.training.learning_rate - min_lr) * (1 + math.cos(math.pi * i / epochs)) / 2
        for i in range(previous["epoch"], epochs)
    ]
    assert rates == pytest.approx(expected)
    checkpoint = torch.load(resumed / "last.pt", map_location="cpu", weights_only=False)
    assert checkpoint["scheduler"]["T_max"] == checkpoint["scheduler"]["last_epoch"] == epochs
    assert checkpoint["optimizer"]["param_groups"][0]["lr"] == pytest.approx(min_lr)
    assert any(not torch.equal(weight, checkpoint["model"][k]) for k, weight in previous["model"].items())


def test_60_torch_graph_layers_resume_and_export(tmp_path: Path, monkeypatch) -> None:
    torch = pytest.importorskip("torch")
    from neurostudio.engine.layers import make_layer

    layer_cases = [
        ("Conv2D", {"in_channels": 3, "out_channels": 6, "kernel_size": 3, "stride": 1, "padding": 1, "dilation": 1, "groups": 1, "bias": True, "padding_mode": "zeros"}, (2, 3, 8, 8)),
        ("ReduceMean", {"dim": [-1, -2], "keepdim": False}, (2, 6, 8, 8)),
        ("Linear", {"in_features": 6, "out_features": 2, "bias": True}, (2, 6)),
        ("GRU", {"input_size": 4, "hidden_size": 5, "num_layers": 1, "bias": True, "batch_first": True, "dropout": 0.0, "bidirectional": False, "output_mode": "last"}, (2, 3, 4)),
        ("SelfAttention", {"embed_dim": 8, "num_heads": 2, "dropout": 0.0, "bias": True, "add_bias_kv": False, "add_zero_attn": False, "causal": True}, (2, 4, 8)),
        ("Upsample", {"size": None, "scale_factor": 2.0, "mode": "nearest", "align_corners": None, "recompute_scale_factor": None}, (2, 3, 4, 4)),
    ]
    for name, params, in_shape in layer_cases:
        expected_shape, expected_count = infer_layer(name, params, [["B", *in_shape[1:]]])
        mod = make_layer(name, params)
        out = mod(torch.zeros(*in_shape))
        assert ["B", *out.shape[1:]] == expected_shape
        assert sum(p.numel() for p in mod.parameters() if p.requires_grad) == expected_count, name

    proj, desc = _cpu_image_project(tmp_path)

    # Interrupt cleanly at epoch 1 so we can resume to epoch 3
    run1 = tmp_path / "run1"
    spec1 = compile_project(proj, run1 / "compiled-project")
    # Explicit GPU selection must never silently run on CPU. Simulate limited RAM
    # through the preflight reading so the test cannot exhaust the host.
    from types import SimpleNamespace
    with monkeypatch.context() as patch:
        patch.setattr(torch.cuda, "is_available", lambda: False)
        with pytest.raises(RuntimeError, match="GPU_UNAVAILABLE"):
            portable.choose_device("cuda:0")
        device, reason = portable.choose_device("auto")
        assert device.type == "cpu" and reason
        patch.setattr("psutil.virtual_memory", lambda: SimpleNamespace(available=1024))
        with pytest.raises(ValueError, match="MEMORY_BUDGET.*batch size"):
            portable.train(spec1, desc, tmp_path / "low-ram")
        assert not (tmp_path / "low-ram" / "last.pt").exists()
    seen_epochs = []
    with pytest.raises(portable.Stopped):
        portable.train(
            spec1,
            desc,
            run1,
            emit=lambda kind, data: seen_epochs.append(data["epoch"]) if kind == "metric" else None,
            stop_requested=lambda: len(seen_epochs) >= 1,
        )
    assert len(seen_epochs) == 1
    assert (run1 / "last.pt").is_file()

    # Extend to 3 epochs on resume and verify completion
    proj.training.epochs = 3
    run2 = tmp_path / "run2"
    spec2 = compile_project(proj, run2 / "compiled-project")
    assert portable.compatible_execution(spec1, spec2) is True
    resumed_epochs = []
    portable.train(
        spec2,
        desc,
        run2,
        emit=lambda kind, data: resumed_epochs.append(data["epoch"]) if kind == "metric" else None,
        resume=run1 / "last.pt",
    )
    m2 = json.loads((run2 / "manifest.json").read_text(encoding="utf-8"))
    assert m2["completed"] is True
    assert resumed_epochs == [2, 3]

    # Attempting to resume an already completed run at same epochs fails clearly
    with pytest.raises(ValueError, match="RESUME_COMPLETED"):
        portable.train(spec2, desc, tmp_path / "run3", resume=run2 / "last.pt")

    # Incompatible graph (hidden conv channels changed while still valid for 2 classes) rejected
    proj_bad = proj.model_copy(deep=True)
    mg_bad = next(g for g in proj_bad.graphs if g.kind == "model")
    next(n for n in mg_bad.nodes if n.type == "Conv2D").params["out_channels"] = 8
    next(n for n in mg_bad.nodes if n.type == "Linear").params["in_features"] = 8
    spec_bad = compile_project(proj_bad, tmp_path / "compiled_bad")
    assert portable.compatible_execution(spec2, spec_bad) is False
    with pytest.raises(ValueError, match="RESUME_INCOMPATIBLE"):
        portable.train(spec_bad, desc, tmp_path / "wrong-model", resume=run1 / "last.pt")
    with pytest.raises(ValueError, match="RESUME_INCOMPATIBLE"):
        portable.train(spec2, {**desc, "hash": "different"}, tmp_path / "wrong-data", resume=run1 / "last.pt")

    # Standalone export parity
    archive = export_run(run2, tmp_path / "export_cnn")
    extracted = tmp_path / "standalone_cnn"
    with ZipFile(archive) as zf:
        assert not any(n.endswith(".png") for n in zf.namelist())
        zf.extractall(extracted)
    api_pred = portable.inference(run2)
    cli_pred = json.loads(_run_standalone_inference(extracted))
    assert cli_pred[0]["label"] == api_pred[0]["label"]
    np.testing.assert_allclose(cli_pred[0]["scores"], api_pred[0]["scores"], atol=1e-5)


def test_61_image_classification_and_reconstruction_cpu(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("torch")
    import torchvision.models as tvm

    # Synthetic 2-class images with distinct train/validation/test files (no cross-split leakage)
    ds = tmp_path / "img_ds"
    items_tr, items_va, items_te = [], [], []
    for cls_idx, rgb in enumerate([(150, 20, 20), (20, 20, 150)]):
        for i in range(4):
            rel = f"c{cls_idx}_{i}.png"
            _write_png(ds / rel, (32, 32), (rgb[0] + i * 8, rgb[1] + i * 5, rgb[2]))
            items_tr.append({"image": rel, "label": cls_idx})
        vrel = f"v{cls_idx}.png"
        _write_png(ds / vrel, (32, 32), (rgb[0] + 40, rgb[1] + 25, rgb[2]))
        items_va.append({"image": vrel, "label": cls_idx})
        trel = f"t{cls_idx}.png"
        _write_png(ds / trel, (32, 32), (rgb[0] + 60, rgb[1] + 35, rgb[2]))
        items_te.append({"image": trel, "label": cls_idx})
    manifest = ds / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "image_classification",
                "labels": ["red", "blue"],
                "splits": {"train": items_tr, "validation": items_va, "test": items_te},
            }
        ),
        encoding="utf-8",
    )

    # MobileNetV3-Small classification + WebP prediction
    cls_out = tmp_path / "run_cls"
    tasks.train(_task_cfg("image_classification", "mobilenet_v3_small", image_size=32), manifest, cls_out)
    cls_holdout = tasks.holdout(cls_out, manifest)
    assert "accuracy" in cls_holdout
    probe_webp = _write_png(tmp_path / "probe.webp", (32, 32), (210, 30, 30), fmt="WEBP")
    api_cls = tasks.predict(cls_out, str(probe_webp))
    assert api_cls["label"] in ("red", "blue")
    cls_zip = export_task(cls_out, tmp_path / "exp_cls")
    cls_ext = tmp_path / "ext_cls"
    with ZipFile(cls_zip) as zf:
        zf.extractall(cls_ext)
    cli_cls = json.loads(_run_standalone_inference(cls_ext, "--input", str(probe_webp)))
    assert cli_cls["label"] == api_cls["label"]

    # Image reconstruction: conv_autoencoder + vae (uses image_reconstruction manifest)
    recon_manifest = ds / "recon-manifest.json"
    recon_manifest.write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "image_reconstruction",
                "labels": ["red", "blue"],
                "splits": {"train": items_tr, "validation": items_va, "test": items_te},
            }
        ),
        encoding="utf-8",
    )
    for recon_model in ("conv_autoencoder", "vae"):
        rout = tmp_path / f"run_{recon_model}"
        tasks.train(_task_cfg("image_reconstruction", recon_model, image_size=32), recon_manifest, rout)
        pred = tasks.predict(rout, str(probe_webp))
        assert "mae" in pred and "psnr" in pred and "output_shape" in pred
        assert pred["reconstruction"].startswith("data:image/")
        rzip = export_task(rout, tmp_path / f"exp_{recon_model}")
        rext = tmp_path / f"ext_{recon_model}"
        with ZipFile(rzip) as zf:
            zf.extractall(rext)
        rcli = json.loads(_run_standalone_inference(rext, "--input", str(probe_webp)))
        assert abs(rcli["mae"] - pred["mae"]) < 1e-4

    # Pretrained unavailable wraps download failure clearly
    def _offline_fail(*args, **kwargs):
        raise OSError("network disabled")

    monkeypatch.setattr(tvm, "get_model", _offline_fail)
    with pytest.raises(RuntimeError, match="PRETRAINED_UNAVAILABLE"):
        tasks.train(_task_cfg("image_classification", "mobilenet_v3_small", image_size=32, pretrained=True), manifest, tmp_path / "fail_pre")


def test_62_segmentation_and_detection_cpu(tmp_path: Path) -> None:
    pytest.importorskip("torch")

    # 1. Binary segmentation with LA mask (channel 0 = mask, alpha = 255) & disjoint splits
    seg_bin = tmp_path / "seg_bin"
    seg_bin.mkdir()
    _write_png(seg_bin / "img0.png", (32, 32), (10, 200, 10))
    _write_png(seg_bin / "img1.png", (32, 32), (200, 10, 10))
    _write_png(seg_bin / "img_v.png", (32, 32), (20, 190, 20))
    _write_png(seg_bin / "img_t.png", (32, 32), (30, 180, 30))
    # LA image where channel 0 has foreground center box, alpha channel is 255 everywhere
    mask_l = Image.new("L", (32, 32), 0)
    for y in range(8, 24):
        for x in range(8, 24):
            mask_l.putpixel((x, y), 255)
    mask_la = Image.merge("LA", (mask_l, Image.new("L", (32, 32), 255)))
    mask_la.save(seg_bin / "mask0.png")
    Image.new("L", (32, 32), 0).save(seg_bin / "mask1.png")
    mask_l.save(seg_bin / "mask_v.png")
    mask_l.save(seg_bin / "mask_t.png")
    seg_manifest = seg_bin / "manifest.json"
    seg_manifest.write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "segmentation",
                "labels": ["bg", "obj"],
                "splits": {
                    "train": [
                        {"image": "img0.png", "mask": "mask0.png", "label": 1},
                        {"image": "img1.png", "mask": "mask1.png", "label": 0},
                    ],
                    "validation": [{"image": "img_v.png", "mask": "mask_v.png", "label": 1}],
                    "test": [{"image": "img_t.png", "mask": "mask_t.png", "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    loaded_bin = tasks.load_dataset(seg_manifest, task="segmentation")
    assert loaded_bin["splits"]["train"][0]["image"] == "img0.png"
    sbin_out = tmp_path / "run_sbin"
    tasks.train(_task_cfg("segmentation", "unet", image_size=32, segmentation_mode="binary"), seg_manifest, sbin_out)
    sbin_holdout = tasks.holdout(sbin_out, seg_manifest)
    assert "iou" in sbin_holdout and "dice" in sbin_holdout
    sbin_pred = tasks.predict(sbin_out, str(seg_bin / "img0.png"))
    assert "mask" in sbin_pred

    # 2. Multiclass segmentation (classes 0, 1, 2) with disjoint splits
    seg_mc = tmp_path / "seg_mc"
    seg_mc.mkdir()
    _write_png(seg_mc / "img0.png", (32, 32), (50, 150, 200))
    _write_png(seg_mc / "img1.png", (32, 32), (10, 20, 30))
    _write_png(seg_mc / "img_v.png", (32, 32), (60, 140, 190))
    _write_png(seg_mc / "img_t.png", (32, 32), (70, 130, 180))
    mc_m = Image.new("L", (32, 32), 0)
    for y in range(16):
        for x in range(16):
            mc_m.putpixel((x, y), 1)
            mc_m.putpixel((x + 16, y + 16), 2)
    mc_m.save(seg_mc / "m0.png")
    Image.new("L", (32, 32), 0).save(seg_mc / "m1.png")
    mc_m.save(seg_mc / "mv.png")
    mc_m.save(seg_mc / "mt.png")
    mc_manifest = seg_mc / "manifest.json"
    mc_manifest.write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "segmentation",
                "labels": ["bg", "part_a", "part_b"],
                "splits": {
                    "train": [{"image": "img0.png", "mask": "m0.png", "label": 1}, {"image": "img1.png", "mask": "m1.png", "label": 0}],
                    "validation": [{"image": "img_v.png", "mask": "mv.png", "label": 1}],
                    "test": [{"image": "img_t.png", "mask": "mt.png", "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    smc_out = tmp_path / "run_smc"
    tasks.train(_task_cfg("segmentation", "unet", image_size=32, segmentation_mode="multiclass", segmentation_loss="cross_entropy"), mc_manifest, smc_out)
    smc_pred = tasks.predict(smc_out, str(seg_mc / "img0.png"))
    assert "mask" in smc_pred

    # 3. Detection (including 0-object image + original_boxes/label_names + export parity)
    det_dir = tmp_path / "det_ds"
    det_dir.mkdir()
    _write_png(det_dir / "obj.png", (64, 48), (180, 60, 60))
    _write_png(det_dir / "empty.png", (64, 48), (30, 30, 30))
    _write_png(det_dir / "val.png", (64, 48), (170, 70, 60))
    _write_png(det_dir / "test.png", (64, 48), (160, 80, 60))
    det_manifest = det_dir / "manifest.json"
    det_manifest.write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "detection",
                "labels": ["background", "box"],
                "splits": {
                    "train": [
                        {"image": "obj.png", "boxes": [[8, 6, 40, 36]], "label": 1},
                        {"image": "empty.png", "boxes": [], "label": 0},
                    ],
                    "validation": [{"image": "val.png", "boxes": [[8, 6, 40, 36]], "label": 1}],
                    "test": [{"image": "test.png", "boxes": [[8, 6, 40, 36]], "label": 1}],
                },
            }
        ),
        encoding="utf-8",
    )
    det_out = tmp_path / "run_det"
    tasks.train(_task_cfg("detection", "fasterrcnn_mobilenet", image_size=64), det_manifest, det_out)
    det_holdout = tasks.holdout(det_out, det_manifest)
    assert isinstance(det_holdout, dict) and det_holdout
    det_pred = tasks.predict(det_out, str(det_dir / "obj.png"))
    assert "original_boxes" in det_pred and "label_names" in det_pred
    dzip = export_task(det_out, tmp_path / "exp_det")
    dext = tmp_path / "ext_det"
    with ZipFile(dzip) as zf:
        zf.extractall(dext)
    dcli = json.loads(_run_standalone_inference(dext, "--input", str(det_dir / "obj.png")))
    assert "original_boxes" in dcli


def test_63_vietnamese_text_classification_and_generation_cpu(tmp_path: Path) -> None:
    pytest.importorskip("torch")

    # 1. Text classification: UTF-8 BOM + mixed NFC/NFD Vietnamese + no peft in non-LoRA export
    nfc = unicodedata.normalize("NFC", "bài học tiếng Việt tuyệt vời")
    nfd = unicodedata.normalize("NFD", "lỗi kết nối chậm quá")
    tcsv = tmp_path / "vi_cls.csv"
    rows = ["text,label"]
    for i in range(20):
        rows.append(f"{nfc if i % 2 == 0 else nfd} {i},{'tốt' if i % 2 == 0 else 'kém'}")
    tcsv.write_bytes(("\ufeff" + "\n".join(rows) + "\n").encode("utf-8"))
    txt_manifest = Path(task_datasets.create_text_csv(tcsv, tmp_path / "vi_txt_ds"))

    for model in ("bigru", "transformer"):
        out = tmp_path / f"run_{model}"
        tasks.train(_task_cfg("text_classification", model, max_length=16, hidden_size=32), txt_manifest, out)
        assert "accuracy" in tasks.holdout(out, txt_manifest)
        pred = tasks.predict(out, "tiếng Việt")
        assert pred["label"] in ("tốt", "kém")
        tzip = export_task(out, tmp_path / f"exp_{model}")
        text_ext = tmp_path / f"ext_{model}"
        with ZipFile(tzip) as zf:
            zf.extractall(text_ext)
        req_text = (text_ext / "requirements.txt").read_text(encoding="utf-8")
        assert "peft==" not in req_text
        cli = json.loads(_run_standalone_inference(text_ext, "--input", "tiếng Việt"))
        assert cli["label"] == pred["label"]

    # 2. Text generation: causal_gru + seq2seq_gru non-empty output & prompt preserved (disjoint splits)
    gen_manifest = tmp_path / "gen_ds" / "manifest.json"
    gen_manifest.parent.mkdir()
    pairs = [
        ("mèo trắng ngồi gần cây", "mèo kích thước nhỏ"),
        ("chó nâu chạy nhanh ngoài sân", "chó kích thước lớn"),
    ]
    tr = [{"text": f"{t} tập {i}", "target_text": tgt, "label": i % 2} for i in range(12) for t, tgt in [pairs[i % 2]]]
    va = [{"text": f"{p[0]} kiểm {idx}", "target_text": p[1], "label": idx} for idx, p in enumerate(pairs)]
    te = [{"text": f"{p[0]} thử {idx}", "target_text": p[1], "label": idx} for idx, p in enumerate(pairs)]
    gen_manifest.write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "text_generation",
                "labels": ["nhỏ", "lớn"],
                "splits": {"train": tr, "validation": va, "test": te},
            }
        ),
        encoding="utf-8",
    )
    for gmodel in ("causal_gru", "seq2seq_gru"):
        gout = tmp_path / f"run_{gmodel}"
        tasks.train(_task_cfg("text_generation", gmodel, max_length=16, hidden_size=32), gen_manifest, gout)
        gpred = tasks.predict(gout, "mèo")
        assert gpred["prompt"] == "mèo"
        assert gpred["text"].strip() != ""
        gzip_path = export_task(gout, tmp_path / f"exp_{gmodel}")
        gext = tmp_path / f"ext_{gmodel}"
        with ZipFile(gzip_path) as zf:
            zf.extractall(gext)
        gcli = json.loads(_run_standalone_inference(gext, "--input", "mèo"))
        assert gcli["text"].strip() != ""


def test_64_audio_classification_cpu(tmp_path: Path) -> None:
    pytest.importorskip("torch")
    aud_dir = tmp_path / "aud_ds"
    tr, va, te = [], [], []
    for i in range(5):
        m = f"low_{i}.wav"
        s = f"high_{i}.wav"
        _write_wav(aud_dir / m, rate=8000, channels=1, seconds=0.5, freq=200.0 + i * 15.0)
        _write_wav(aud_dir / s, rate=16000, channels=2, seconds=0.5, freq=800.0 + i * 25.0)
        target_list = tr if i < 3 else (va if i == 3 else te)
        target_list.extend([{"audio": m, "label": 0}, {"audio": s, "label": 1}])
    manifest = aud_dir / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "format": "neurostudio.task-dataset.v1",
                "task": "audio_classification",
                "labels": ["low", "high"],
                "splits": {"train": tr, "validation": va, "test": te},
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "run_aud"
    tasks.train(_task_cfg("audio_classification", "spectrogram_cnn", hidden_size=16), manifest, out)
    assert "accuracy" in tasks.holdout(out, manifest)
    probe_wav = aud_dir / "high_0.wav"
    pred = tasks.predict(out, str(probe_wav))
    assert pred["audio"]["sample_rate_hz"] == 16000
    assert pred["audio"]["channels"] == 2
    assert pred["label"] in ("low", "high")
    azip = export_task(out, tmp_path / "exp_aud")
    aext = tmp_path / "ext_aud"
    with ZipFile(azip) as zf:
        zf.extractall(aext)
    acli = json.loads(_run_standalone_inference(aext, "--input", str(probe_wav)))
    assert acli["label"] == pred["label"]


def test_65_saved_forecast_exposes_only_input_dimensions(tmp_path: Path) -> None:
    from neurostudio.run_manifest import read_run_manifest

    manifest = {"task": "time_series", "completed": True}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    job = dict(kind="task_train", state="COMPLETED")
    assert read_run_manifest(None, job, tmp_path) == manifest
    config = {"series_scaler": {"window": 4, "horizon": 3, "mean": 12.5, "std": 7.0}}
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    assert read_run_manifest(None, job, tmp_path) == {
        **manifest, "series_input": {"window": 4, "horizon": 3}
    }
    assert read_run_manifest(None, {**job, "state": "RUNNING"}, tmp_path) == manifest
    assert read_run_manifest(None, {**job, "kind": "task_predict"}, tmp_path) == manifest
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"series_scaler": {"window": 4}}), encoding="utf-8")
    assert read_run_manifest(None, job, tmp_path)["series_input"] == {"window": 4, "horizon": 1}
    for scaler in (None, [], {"window": True}, {"window": 4, "horizon": -1}, {"window": "4"}):
        config_path.write_text(json.dumps({"series_scaler": scaler}), encoding="utf-8")
        assert read_run_manifest(None, job, tmp_path) == manifest
    (tmp_path / "config.json").write_bytes(b"{")
    assert read_run_manifest(None, job, tmp_path) == manifest


def test_65_time_series_train_only_scaler_and_export_cpu(tmp_path: Path) -> None:
    pytest.importorskip("torch")
    base_dt = dt.datetime(2025, 1, 1)

    def write_series(name: str, poison_holdout: bool) -> Path:
        p = tmp_path / name
        lines = ["ts,val"]
        for i in range(60):
            val = (10.0 + i * 0.5) if (i < 42 or not poison_holdout) else (1e6 + i)
            lines.append(f"{(base_dt + dt.timedelta(days=i)).strftime('%Y-%m-%d')},{val:.3f}")
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return Path(task_datasets.create_series_csv(p, tmp_path / f"{name}_ds", value_column="val", time_column="ts", window=6, horizon=1))

    clean_m = write_series("clean.csv", poison_holdout=False)
    poison_m = write_series("poison.csv", poison_holdout=True)

    run_clean = tmp_path / "ts_clean"
    run_poison = tmp_path / "ts_poison"
    tasks.train(_task_cfg("time_series", "linear_forecaster", epochs=2), clean_m, run_clean)
    tasks.train(_task_cfg("time_series", "linear_forecaster", epochs=2), poison_m, run_poison)

    sc_clean = json.loads((run_clean / "config.json").read_text(encoding="utf-8"))["series_scaler"]
    sc_poison = json.loads((run_poison / "config.json").read_text(encoding="utf-8"))["series_scaler"]
    assert abs(sc_clean["mean"] - sc_poison["mean"]) < 1e-6
    assert abs(sc_clean["std"] - sc_poison["std"]) < 1e-6

    # GRU forecaster + wrong window error + holdout + standalone CLI inference
    gru_out = tmp_path / "ts_gru"
    tasks.train(_task_cfg("time_series", "gru_forecaster", epochs=2, hidden_size=16), clean_m, gru_out)
    assert "mae" in tasks.holdout(gru_out, clean_m)

    with pytest.raises(ValueError, match=r"SERIES_INPUT.*6"):
        tasks.predict(gru_out, "[1.0, 2.0]")

    sample_json = json.dumps([10.0, 10.5, 11.0, 11.5, 12.0, 12.5])
    api_pred = tasks.predict(gru_out, sample_json)
    assert isinstance(api_pred["prediction"], float)

    ts_zip = export_task(gru_out, tmp_path / "exp_ts")
    ts_ext = tmp_path / "ext_ts"
    with ZipFile(ts_zip) as zf:
        zf.extractall(ts_ext)
    cli_pred = json.loads(_run_standalone_inference(ts_ext, "--input", sample_json))
    assert abs(cli_pred["prediction"] - api_pred["prediction"]) < 1e-5
