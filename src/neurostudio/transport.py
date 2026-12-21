"""Bounded wire format for the CPU broker. No pickle or archive extraction."""

from __future__ import annotations

import json
from pathlib import Path
import re
import struct

from .util import canonical

MIB = 1024**2
HEADER_BYTES = 16 * MIB
EVENT_BYTES = 4 * MIB
FILE_BYTES = 256 * MIB
TRANSFER_BYTES = 480 * MIB
TIME_LIMIT = 3600
CPU_TASKS = {
    "train",
    "evaluate",
    "inference",
    "study",
    "export",
    "import",
    "profile",
    "clean",
    "preview",
    "exploration",
    "exploration_export",
}
TRAIN_FILES = {
    "pipeline.joblib",
    "manifest.json",
    "config.json",
    "splits.json",
    "sample.json",
    "evaluation.json",
    "predictions.json",
    "history.json",
}
EXPLORATION_FILES = {
    "pipeline.joblib",
    "config.json",
    "result.json",
    "sample.json",
    "dataset-source.json",
    "clusters.csv",
}
PARENT_FILES = (
    TRAIN_FILES
    | EXPLORATION_FILES
    | {"study.json", "test-evaluation.json", "model.safetensors", "preprocessor.joblib"}
)
TORCH_CPU_TRAIN_FILES = TRAIN_FILES | {"model.safetensors", "preprocessor.joblib"}
WORKER_PROFILES = ("tabular", "torch-cpu", "torch-gpu")
CSV_FILES = {"train.csv", "validation.csv", "test.csv", "source.csv"}
INPUT_FILES = CSV_FILES | PARENT_FILES


def output_files(kind: str, profile: str = "tabular") -> set[str]:
    if profile not in WORKER_PROFILES:
        raise ValueError(f"WORKER_PROFILE_UNSUPPORTED: {profile}")
    if kind == "train":
        return TORCH_CPU_TRAIN_FILES if profile in {"torch-cpu", "torch-gpu"} else TRAIN_FILES
    if kind == "exploration":
        return EXPLORATION_FILES
    if kind in {"export", "exploration_export"}:
        return {"export.zip", "result.json"}
    if kind in {"import", "clean"}:
        return {"data.csv", "result.json"}
    return {"result.json"}


def valid_id(value) -> bool:
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{32}", value) is not None


def send(writer, data: dict, limit: int = HEADER_BYTES):
    payload = canonical(data).encode()
    if not 0 < len(payload) <= limit:
        raise ValueError("WORKER_MESSAGE_SIZE")
    writer.write(struct.pack("!I", len(payload)))
    writer.write(payload)
    writer.flush()


def receive(reader, limit: int = HEADER_BYTES) -> dict:
    prefix = reader.read(4)
    if len(prefix) != 4:
        raise EOFError("Worker disconnected")
    (size,) = struct.unpack("!I", prefix)
    if not 0 < size <= limit:
        raise ValueError("WORKER_MESSAGE_SIZE")
    payload = reader.read(size)
    if len(payload) != size:
        raise EOFError("Incomplete worker reply")
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("WORKER_MESSAGE_TYPE")
    return data


def copy_exact(reader, writer, size):
    while size:
        block = reader.read(min(size, MIB))
        if not block:
            raise EOFError("Incomplete worker file")
        writer.write(block)
        size -= len(block)


def send_files(writer, files: dict[str, Path]):
    remaining = TRANSFER_BYTES
    for name, path in files.items():
        if path.is_symlink() or not path.is_file():
            raise ValueError("WORKER_FILE_TYPE")
        with path.open("rb") as source:
            size = path.stat().st_size
            if size > min(remaining, FILE_BYTES):
                raise ValueError("WORKER_FILE_SIZE")
            remaining -= size
            send(writer, {"type": "file", "name": name, "size": size}, 1024)
            copy_exact(source, writer, size)
    send(writer, {"type": "done"}, 1024)


def receive_files(
    reader,
    folder: Path,
    allowed: set[str],
    *,
    first=None,
    budget=TRANSFER_BYTES,
    allowance=None,
):
    """Only map names to a fixed list of direct children in a new private folder."""
    remaining = min(budget, TRANSFER_BYTES)
    seen = set()
    frame = first if first is not None else receive(reader, 1024)
    while frame != {"type": "done"}:
        name, size = frame.get("name"), frame.get("size")
        if (
            frame.get("type") != "file"
            or not isinstance(name, str)
            or name not in allowed
            or name in seen
            or type(size) is not int
            or not 0 <= size <= min(remaining, FILE_BYTES)
            or (name.endswith(".json") and size > HEADER_BYTES)
        ):
            raise ValueError("WORKER_FILE_REJECTED")
        if allowance is not None:
            from .quota import StorageFull

            if size > allowance[0] - (min(budget, TRANSFER_BYTES) - remaining):
                raise StorageFull("bytes")
            if len(seen) >= allowance[1]:
                raise StorageFull("files")
        seen.add(name)
        remaining -= size
        with (folder / name).open("xb") as output:
            copy_exact(reader, output, size)
        frame = receive(reader, 1024)
    return seen
