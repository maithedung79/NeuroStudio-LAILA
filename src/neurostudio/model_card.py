"""Shareable, aggregate-only metadata from the original training snapshot."""

import math
from pathlib import Path
import re

from .core.registry import REGISTRY
from .engine.portable import digest
from .util import read_json

PACKAGES = (
    "numpy",
    "pandas",
    "scikit-learn",
    "scipy",
    "joblib",
    "threadpoolctl",
    "torch",
    "torchvision",
    "safetensors",
    "pillow",
)
METRICS = ("accuracy", "macro_f1", "rmse", "mae", "r2", "loss")
PARTITIONS = ("train", "validation", "test")


def _sha(value):
    return (
        value
        if isinstance(value, str) and re.fullmatch("[a-fA-F0-9]{64}", value)
        else None
    )


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _metrics(result):
    if not isinstance(result, dict):
        return None
    return {k: result[k] for k in METRICS if _number(result.get(k))}


def _architecture(config):
    graph = next((g for g in config.get("graphs", []) if g.get("kind") == "model"), {})
    nodes = graph.get("nodes", [])
    indices = {n["id"]: i for i, n in enumerate(nodes)}
    layers = []
    for node in nodes:
        kind = node["type"]
        block = REGISTRY.get(kind, {})
        # Never render user-chosen identifiers, arbitrary parameters or source code.
        params = {}
        for key, field in block.get("params", {}).items():
            value = node.get("params", {}).get(key)
            if (
                _number(value)
                or isinstance(value, bool)
                or value in (field.get("options") or [])
            ):
                params[key] = value
            elif (
                key == "shape"
                and isinstance(value, list)
                and all(x == "B" or type(x) is int for x in value)
            ):
                params[key] = value
        layers.append({"type": kind if block else "unknown", "parameters": params})
    edges = [
        [indices[e["source"]], indices[e["target"]]]
        for e in graph.get("edges", [])
        if e.get("source") in indices and e.get("target") in indices
    ]
    return {"layers": layers, "edges": edges}


def build_card(directory: Path, language="vi"):
    manifest = read_json(directory / "manifest.json") or {}
    if manifest.get("completed") is not True:
        raise ValueError("RUN_NOT_COMPLETE")
    config = (
        read_json(directory / "config.json")
        or read_json(directory / "compiled-project/config.json")
        or {}
    )
    data = config.get("data", {})
    source = manifest.get("dataset_kind", data.get("dataset_id"))
    if source not in ("iris", "diabetes", "csv", "images", "cifar10"):
        source = "uploaded"
    splits = read_json(directory / "splits.json") or {}
    counts, disjoint, verified = {}, None, None
    split_hash = _sha(manifest.get("split_hash"))
    if all(isinstance(splits.get(k), list) for k in PARTITIONS):
        counts = {k: len(splits[k]) for k in PARTITIONS}
        seen = set()
        disjoint = True
        for k in PARTITIONS:
            for i in splits[k]:
                if type(i) is not int or i < 0 or i in seen:
                    disjoint = False
                    break
                seen.add(i)
        verified = digest(splits) == split_hash if split_hash else None
    total = sum(counts.values())
    versions = manifest.get("versions", {})
    limits = [
        "These scores describe the saved splits only. Check for drift, group and time leakage before deployment."
        if language == "en"
        else "Chỉ số chỉ áp dụng cho các tập đã lưu. Cần kiểm tra thay đổi phân phối và rò rỉ theo nhóm hoặc thời gian trước khi triển khai."
    ]
    if not (verified and disjoint and manifest.get("duplicate_check_passed") is True):
        limits.append(
            "Incomplete or inconsistent split evidence. Check the source data."
            if language == "en"
            else "Bằng chứng chia tập thiếu hoặc không khớp. Cần kiểm tra dữ liệu nguồn."
        )
    return {
        "schema": "neurostudio-model-card-v1",
        "dataset": {
            "source": source,
            "sha256": _sha(manifest.get("dataset_sha256"))
            or _sha(manifest.get("dataset_hash")),
        },
        "split": {
            "counts": counts,
            "ratios": {k: v / total for k, v in counts.items()} if total else {},
            "sha256": split_hash,
            "hash_matches": verified,
            "indices_disjoint": disjoint,
            "duplicate_check_passed": True
            if manifest.get("duplicate_check_passed") is True
            else None,
        },
        "backend": manifest.get("backend")
        if manifest.get("backend") in ("sklearn", "torch")
        else None,
        "task": manifest.get("task")
        if manifest.get("task") in ("classification", "regression")
        else None,
        "architecture": _architecture(config),
        "validation": _metrics(read_json(directory / "evaluation.json")),
        "test": _metrics(read_json(directory / "test-evaluation.json")),
        "limitations": limits,
        "versions": {
            k: versions[k]
            for k in PACKAGES
            if isinstance(versions.get(k), str)
            and re.fullmatch(r"[0-9][0-9a-zA-Z.+-]{0,50}", versions[k])
        },
    }


def markdown(card, language="vi"):
    def tr(vi, en):
        return en if language == "en" else vi

    missing = tr("Chưa ghi nhận", "Not recorded")

    def show(value):
        if value is None:
            return missing
        if isinstance(value, bool):
            return tr("Có", "Yes") if value else tr("Không", "No")
        return str(value)

    def pairs(values):
        return ", ".join(f"{k} = {v}" for k, v in values.items()) if values else missing

    data, split = card["dataset"], card["split"]
    lines = [
        "# Model Card · Neuro Studio",
        "",
        f"{show(card['backend'])} · {show(card['task'])}",
        "",
        "## " + tr("Dữ liệu và kiểm tra rò rỉ", "Data and leakage checks"),
        "",
        f"- {data['source']} · SHA-256 `{show(data['sha256'])}`",
        f"- Train / validation / test — {pairs({k: f'{v:.2%}' for k, v in split['ratios'].items()})}",
        f"- {tr('Số mẫu', 'Samples')} — {pairs(split['counts'])}",
        f"- {tr('Mã băm chia tập', 'Split SHA-256')} `{show(split['sha256'])}`",
        f"- {tr('Khớp mã băm', 'Matching digest')} — {show(split['hash_matches'])}",
        f"- {tr('Chỉ mục không giao nhau', 'Disjoint indices')} — {show(split['indices_disjoint'])}",
        f"- {tr('Đạt kiểm tra trùng nội dung', 'Passed duplicate check')} — {show(split['duplicate_check_passed'])}",
        "",
        "## " + tr("Cấu trúc mô hình", "Architecture"),
        "",
    ]
    for i, layer in enumerate(card["architecture"]["layers"]):
        lines.append(
            f"- {i} · {layer['type']} "
            + (pairs(layer["parameters"]) if layer["parameters"] else "")
        )
    if card["architecture"]["edges"]:
        lines.append(
            "- " + ", ".join(f"{a} → {b}" for a, b in card["architecture"]["edges"])
        )
    lines.extend(
        [
            "",
            "## " + tr("Chỉ số", "Metrics"),
            "",
            "- Validation — " + pairs(card["validation"]),
            "- Test — " + pairs(card["test"]),
            "",
            "## " + tr("Giới hạn", "Limitations"),
            "",
            *("- " + v for v in card["limitations"]),
            "",
            "## " + tr("Thư viện", "Libraries"),
            "",
            pairs(card["versions"]),
            "",
        ]
    )
    return "\n".join(lines)
