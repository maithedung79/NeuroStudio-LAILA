"""Send a scoped CPU job to an independent broker. No Docker API or subprocess."""

from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import os
from pathlib import Path
import socket
import tempfile
import threading
from zipfile import ZipFile, is_zipfile

from . import docker_worker, quota, transport as wire
from .util import atomic_json, canonical, file_hash, read_json

STATES = {"PREPARING", "RUNNING", "EVALUATING"}
EVENTS = {"log", "status", "device", "metric", "study_trial", "warning", "progress"}


@contextmanager
def connect(path, timeout=5):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.settimeout(timeout)
        peer.connect(str(path))
        with peer.makefile("rb") as reader, peer.makefile("wb") as writer:
            yield peer, reader, writer


def available(path) -> bool:
    return capabilities(path) is not None


def capabilities(path):
    if not hasattr(socket, "AF_UNIX"):
        return None
    try:
        with connect(path, timeout=1) as (_, reader, writer):
            wire.send(writer, {"v": 1, "op": "ping"})
            reply = wire.receive(reader, 1024)
            if reply.get("v") != 1 or reply.get("ready") is not True:
                return None
            profile = reply.get("profile", "tabular")
            if profile not in wire.WORKER_PROFILES:
                return None
            value = {"profile": profile}
            if profile != "tabular":
                version = reply.get("torch_version")
                if not isinstance(version, str) or len(version) > 80:
                    return None
                value["torch_version"] = version
                value["backend"] = reply.get("backend")
                if profile == "torch-gpu":
                    memory = reply.get("memory_mib")
                    if value["backend"] not in {"cuda", "rocm", "xpu"} or type(memory) is not int or not 64 <= memory <= 1024**2:
                        return None
                    value["memory_mib"] = memory
                elif value["backend"] != "cpu":
                    return None
                if reply.get("gpu_fallback_reason") == "GPU_NOT_AVAILABLE":
                    value["gpu_fallback_reason"] = "GPU_NOT_AVAILABLE"
            return value
    except (OSError, EOFError, ValueError):
        return None


def prepare(workspace, job, *, profile="tabular"):
    if not workspace.owner_id or job["owner_id"] != workspace.owner_id:
        raise ValueError("WORKER_ACCOUNT")
    kind, parent = job["kind"], job["parent_id"]
    task = deepcopy(job["spec"])
    docker_worker.validate_task(kind, task, profile=profile)
    task.update(
        kind=kind, run_id=job["id"], parent_run=parent, project_id=job["project_id"]
    )
    for key in ("run_directory", "output_directory"):
        task.pop(key, None)
    files: dict[str, Path] = {}
    root = workspace.root.resolve()
    if parent:
        source = workspace.job(parent)
        if source["state"] != "COMPLETED" or source["project_id"] != job["project_id"]:
            raise ValueError("WORKER_PARENT")
        folder = docker_worker.child(root, "runs", parent)
        if kind == "exploration_export":
            if source["kind"] != "exploration":
                raise ValueError("WORKER_PARENT")
            files.update(
                {n: folder / n for n in wire.EXPLORATION_FILES if (folder / n).is_file()}
            )
        else:
            if (
                source["kind"] != "train"
                or source["spec"]["project"]["backend"] not in ({"sklearn", "torch"} if profile in {"torch-cpu", "torch-gpu"} else {"sklearn"})
            ):
                raise ValueError("WORKER_PARENT")
            if kind != "study":
                files.update(
                    {
                        n: folder / n
                        for n in (
                            wire.PARENT_FILES
                        )
                        if (folder / n).is_file()
                    }
                )
    data = task.get("dataset", {})
    split = task.get("split_import")
    if split:
        folder = docker_worker.child(root, "datasets", split["dataset_id"])
        split.pop("directory", None)
        if not set(split["files"]) <= {"train", "validation", "test"}:
            raise ValueError("WORKER_SPLIT")
        split["files"] = {key: key + ".csv" for key in split["files"]}
        files.update({name: folder / name for name in split["files"].values()})
    elif data.get("kind") == "csv":
        folder = docker_worker.child(root, "datasets", data["id"])
        source = Path(data.pop("path"))
        if kind != "import" and workspace.dataset(data["id"])["path"] != str(source):
            raise ValueError("WORKER_DATASET")
        if source.resolve(strict=True) != source or not source.is_relative_to(folder):
            raise ValueError("WORKER_DATASET")
        files["source.csv"] = source
    if "output_dataset" in task:
        task["output_dataset"].pop("path", None)
    return task, files


def validate_result(workspace, job, stage, files, *, profile="tabular", expected_backend=None):
    kind, spec = job["kind"], job["spec"]
    expected = {"result.json"}
    if kind == "train":
        expected = {
            "pipeline.joblib",
            "config.json",
            "manifest.json",
            "splits.json",
            "sample.json",
            "evaluation.json",
        }
        if spec["project"]["backend"] == "torch":
            expected.remove("pipeline.joblib")
            expected.update({"model.safetensors", "preprocessor.joblib"})
    if kind == "exploration":
        expected = {"config.json", "result.json", "pipeline.joblib", "clusters.csv"}
    if kind in {"export", "exploration_export"}:
        expected.add("export.zip")
    if kind == "clean" or "split_import" in spec:
        expected.add("data.csv")
    if not expected <= files:
        raise ValueError("WORKER_MISSING_RESULT")
    for name in files:
        if name.endswith(".json"):
            value = read_json(stage / name)
            if not isinstance(value, (dict, list)):
                raise ValueError("WORKER_INVALID_OUTPUT")
            canonical(value)
    result = read_json(stage / "result.json")
    if kind == "train":
        manifest = read_json(stage / "manifest.json")
        if (
            manifest.get("run_id") != job["id"]
            or manifest.get("backend") != spec["project"]["backend"]
            or not manifest.get("completed")
            or read_json(stage / "config.json") != spec["project"]
        ):
            raise ValueError("WORKER_MANIFEST")
        if profile == "torch-gpu" and spec["project"]["backend"] == "torch":
            backend = manifest.get("accelerator_backend")
            expected_device = "xpu:0" if backend == "xpu" else "cuda:0"
            if backend not in {"cuda", "rocm", "xpu"} or manifest.get("effective_device") != expected_device or expected_backend and backend != expected_backend:
                raise ValueError("WORKER_GPU_MANIFEST")
    elif kind == "exploration":
        cfg = read_json(stage / "config.json")
        if (
            cfg != spec["config"]
            or not isinstance(result, dict)
            or result.get("method") != cfg.get("method")
            or result.get("projection") != cfg.get("projection")
            or not isinstance(result.get("points"), list)
            or not isinstance(result.get("metrics"), dict)
        ):
            raise ValueError("WORKER_EXPLORATION_OUTPUT")
        with (stage / "clusters.csv").open("r", encoding="utf-8") as csv_file:
            header = csv_file.readline().strip()
        if header != "x,y,cluster,row":
            raise ValueError("WORKER_EXPLORATION_CSV")
        if "dataset-source.json" in files:
            src_desc = spec.get("dataset") or {}
            safe_desc = {
                k: src_desc[k]
                for k in ("id", "kind", "name", "hash", "task")
                if k in src_desc
            }
            atomic_json(stage / "dataset-source.json", safe_desc)
    elif kind == "export":
        archive = stage / "export.zip"
        if not is_zipfile(archive):
            raise ValueError("WORKER_ARCHIVE")
        atomic_json(
            stage / "result.json",
            {
                "bytes": archive.stat().st_size,
                "url": f"/api/v1/runs/{job['parent_id']}/download",
            },
        )
    elif kind == "exploration_export":
        archive = stage / "export.zip"
        if not is_zipfile(archive):
            raise ValueError("WORKER_ARCHIVE")
        with ZipFile(archive) as zf:
            names = set(zf.namelist())
            if any(
                n.startswith("/") or "\\" in n or ".." in n.split("/") for n in names
            ):
                raise ValueError("WORKER_ARCHIVE")
            required_export = {
                "clusters.csv",
                "result.json",
                "pipeline.joblib",
                "inference.py",
                "manifest.json",
            }
            if not required_export <= names:
                raise ValueError("WORKER_ARCHIVE")
        atomic_json(
            stage / "result.json",
            {
                "bytes": archive.stat().st_size,
                "url": f"/api/v1/runs/{job['parent_id']}/download",
            },
        )
    elif kind in {"clean", "import"}:
        split = spec.get("split_import")
        descriptor = spec.get("output_dataset") if kind == "clean" else spec["dataset"]
        key = split["dataset_id"] if split else descriptor["id"]
        folder = docker_worker.child(workspace.root.resolve(), "datasets", key)
        data = result["dataset"]
        if data.get("id") != key or data.get("kind") != "csv":
            raise ValueError("WORKER_DATASET")
        target = folder / ("data.csv" if "data.csv" in expected else "source.csv")
        source = stage / "data.csv" if "data.csv" in expected else target
        if data["hash"] != file_hash(source):
            raise ValueError("WORKER_DATASET_HASH")
        allowed = {
            "split_policy",
            "split_counts",
            "splits",
            "source_hashes",
            "cleaning_policy",
            "removed_rows",
        }
        result["dataset"] = {
            **{k: v for k, v in data.items() if k in allowed},
            **descriptor,
            "id": key,
            "hash": data["hash"],
            "path": str(target),
        }
        if split:
            result["dataset"].update(name=split["name"], task=split["task"])
        atomic_json(stage / "result.json", result)
        return result["dataset"]


def event_stream(reader, out, workspace, job):
    state, message, seq, size = "PREPARING", None, 0, 0
    maximum, free_files = quota.allowance(workspace, job["id"])
    if not free_files:
        raise quota.StorageFull("files")
    with (out / "events.jsonl").open("w", encoding="utf-8") as log:
        while True:
            frame = wire.receive(reader, wire.EVENT_BYTES)
            if frame.get("type") != "event":
                return frame, state, message
            event = frame["event"]
            if (
                event["run_id"] != job["id"]
                or event["seq"] != seq + 1
                or event["type"] not in EVENTS
                or not isinstance(event["data"], dict)
                or seq >= 5000
            ):
                raise ValueError("WORKER_EVENT")
            seq += 1
            line = canonical(event) + "\n"
            size += len(line.encode())
            if size > maximum:
                raise quota.StorageFull("bytes")
            if size > 12 * wire.MIB:
                raise ValueError("WORKER_EVENT_SIZE")
            if event["type"] == "status":
                state = event["data"]["state"]
                message = str(event["data"].get("message", ""))[:1000] or None
                if state in STATES:
                    workspace.worker_progress(job["id"], state)
                elif state not in {"COMPLETED", "FAILED", "INTERRUPTED", "CANCELLED"}:
                    raise ValueError("WORKER_STATE")
            log.write(line)
            log.flush()


def execute(path, workspace, job, halt, *, profile="tabular", expected_backend=None):
    out = docker_worker.child(workspace.root.resolve(), "runs", job["id"])
    task, files = prepare(workspace, job, profile=profile)
    duration = task.get(
        "timeout_seconds",
        task.get("project", {}).get("training", {}).get("timeout_seconds"),
    )
    timeout = max(1, min(int(duration or wire.TIME_LIMIT), wire.TIME_LIMIT))
    with (
        connect(path) as (peer, reader, writer),
        tempfile.TemporaryDirectory(dir=out) as temp,
    ):
        wire.send(
            writer,
            {
                "op": "run",
                "v": 1,
                "kind": job["kind"],
                "id": job["id"],
                "timeout": timeout,
                "profile": profile,
                "backend": expected_backend,
            },
        )
        reply = wire.receive(reader, 1024)
        if reply == {"error": "BUSY"}:
            # A periodic kernel probe may have won the slot after the ping.
            # No task body or artifact has been sent; let the scheduler retry.
            return "QUEUED", None
        if reply == {"error": "WORKER_PROFILE_CHANGED"}:
            return "FAILED", "WORKER_PROFILE_CHANGED: Broker đã đổi profile/backend; hãy gửi lại tác vụ."
        if reply != {"accepted": True}:
            raise RuntimeError("WORKER_BUSY")
        peer.settimeout(timeout + 60)
        finished = threading.Event()
        cancelled = threading.Event()
        quota_exhausted = threading.Event()

        def watch():
            last_beat = 0.0
            while not finished.wait(0.2):
                if (
                    halt.is_set()
                    or workspace.job(job["id"])["state"] == "CANCEL_REQUESTED"
                ):
                    cancelled.set()
                    try:
                        peer.shutdown(socket.SHUT_WR)
                    except OSError:
                        pass
                    return
                last_beat += 0.2
                if last_beat >= 1.0:
                    last_beat = 0.0
                    try:
                        workspace.heartbeat(job["id"])
                        if job.get("compute_resource") == "gpu":
                            usage = workspace.compute_usage(resource="gpu")
                            if usage and usage["remaining_seconds"] <= 0:
                                quota_exhausted.set()
                                peer.shutdown(socket.SHUT_WR)
                                return
                    except Exception:
                        pass

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            wire.send(writer, task)
            wire.send_files(writer, files)
            frame, state, message = event_stream(reader, out, workspace, job)
            stage = Path(temp)
            if frame.get("type") == "exit":
                outcome = frame
                received = set()
            else:
                received = wire.receive_files(
                    reader,
                    stage,
                    wire.output_files(job["kind"], profile=profile),
                    first=frame,
                    allowance=quota.allowance(workspace, job["id"]),
                )
                outcome = wire.receive(reader, 1024)
            if outcome.get("type") != "exit" or reader.read(1):
                raise ValueError("WORKER_EXIT")
            if halt.is_set() or outcome.get("reason") == "shutdown":
                return "INTERRUPTED", "WORKER_STOPPED"
            if quota_exhausted.is_set() and workspace.job(job["id"])["state"] != "CANCEL_REQUESTED":
                return "FAILED", "GPU_QUOTA_EXCEEDED: Đã hết thời gian GPU trong chu kỳ."
            if (
                cancelled.is_set()
                or workspace.job(job["id"])["state"] == "CANCEL_REQUESTED"
            ):
                return "CANCELLED", None
            if outcome.get("reason") == "timeout":
                return "FAILED", "WORKER_TIMEOUT"
            if outcome.get("oom") is True:
                return "FAILED", "WORKER_MEMORY"
            if outcome.get("reason") == "gpu_unavailable":
                return "FAILED", "GPU_UNAVAILABLE: Không thể khởi tạo GPU đã cấp; tác vụ không chuyển sang CPU."
            if outcome.get("reason") == "gpu_memory":
                return "FAILED", "GPU_MEMORY_BUDGET: Tác vụ đã vượt ngân sách bộ nhớ GPU."
            if outcome.get("code") != 0:
                return "FAILED", "WORKER_EXIT"
            if state != "COMPLETED":
                return "FAILED", message or "WORKER_FAILED"
            data = validate_result(workspace, job, stage, received,profile=profile,expected_backend=expected_backend)
            with workspace.connect(write=True) as db:
                current = db.execute(
                    "SELECT state FROM jobs WHERE id=?", (job["id"],)
                ).fetchone()
                if current["state"] == "CANCEL_REQUESTED":
                    return "CANCELLED", None
                if data:
                    workspace.record_dataset(db, data["id"], data)
                # The temporary directory counts towards this job's actual use.
                # Study and evaluation also copy results to the parent.
                copy = job["kind"] in {"study", "evaluate"}
                history = job["kind"] == "evaluate"
                quota.require_space(
                    quota.usage(db, workspace, finishing=job["id"]),
                    extra_bytes=128
                    + (64 if history else 0)
                    + ((stage / "result.json").stat().st_size if copy else 0),
                    extra_files=1 + int(copy) + int(history),
                )
                for name in received:
                    target = (
                        Path(data["path"])
                        if name == "data.csv" and data
                        else out / name
                    )
                    os.replace(stage / name, target)
                docker_worker.publish(workspace, job)
            return state, None
        finally:
            finished.set()
            watcher.join(timeout=1)
