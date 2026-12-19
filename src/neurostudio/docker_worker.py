"""Opt-in CPU worker for trusted groups. No Docker socket inside the worker."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from pydantic import ValidationError

from .exploration_schema import Exploration
from .util import atomic_json, read_json
from .transport import CPU_TASKS, WORKER_PROFILES


def worker_image(reference):
    if sys.platform != "linux" or os.getuid() == 0:
        raise ValueError("Docker worker requires a non-root Linux launcher.")
    try:
        image = subprocess.check_output(
            ["docker", "image", "inspect", "--format={{.Id}}", "--", reference],
            text=True,
            timeout=15,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Cannot inspect the local Docker worker image.") from exc
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("Invalid Docker worker image ID.")
    return image


def _has_unsafe_isolated_code_or_weights(project: dict) -> bool:
    training = project.get("training") or {}
    if any(training.get(key) for key in ("metric_code", "loss_code", "hf_model", "pretrained_path")):
        return True
    for graph in project.get("graphs") or []:
        for node in graph.get("nodes") or []:
            params = node.get("params") or {}
            if params.get("pretrained") is True:
                return True
    return False


def validate_task(kind, spec, *, profile="tabular"):
    if profile not in WORKER_PROFILES:
        raise ValueError(f"WORKER_PROFILE_UNSUPPORTED: {profile}")
    if kind not in CPU_TASKS:
        raise ValueError("DOCKER_CPU_ONLY: Chế độ Docker CPU chỉ hỗ trợ dữ liệu bảng.")
    torch_profile = profile in {"torch-cpu", "torch-gpu"}
    allowed_backends = {"sklearn", "torch"} if torch_profile else {"sklearn"}
    for project in [spec.get("project", {}), *spec.get("candidates", [])]:
        backend = project.get("backend", "sklearn")
        if backend not in allowed_backends or _has_unsafe_isolated_code_or_weights(project):
            prefix = "DOCKER_TORCH_ONLY" if profile == "torch-gpu" else "DOCKER_TORCH_CPU_ONLY" if torch_profile else "DOCKER_CPU_ONLY"
            raise ValueError(
                f"{prefix}: Isolated mode blocks custom Python code, pretrained downloads, and unsupported backends."
            )
        if backend == "torch" and kind == "study":
            raise ValueError("DOCKER_STUDY_SKLEARN_ONLY")
        if backend == "torch" and kind == "train":
            requested = (project.get("training") or {}).get("device", "auto")
            if profile == "torch-gpu" and requested not in {"auto", "cuda:0", "rocm:0", "xpu:0"}:
                raise ValueError("GPU_DEVICE_NOT_ASSIGNED: Choose Auto or device 0 inside the assigned worker.")
            if profile == "torch-cpu" and requested not in {"cpu", "auto"}:
                raise ValueError("GPU_UNAVAILABLE: This broker is CPU-only.")
    if spec.get("resume"):
        raise ValueError("DOCKER_CPU_ONLY: Checkpoints require the local engine.")
    dataset = spec.get("dataset", {})
    proj = spec.get("project", {})
    if dataset.get("kind") not in (None, "iris", "diabetes", "csv") or proj.get("backend", "sklearn") not in allowed_backends:
        raise ValueError("DOCKER_CPU_ONLY: Chọn Iris, Diabetes hoặc CSV.")
    if torch_profile and proj.get("backend") == "torch":
        mode = (proj.get("data") or {}).get("input_mode", "image")
        if mode not in {"tabular", "sequence_cl", "sequence_lf"}:
            raise ValueError(
                "DOCKER_TORCH_CPU_ONLY: Isolated PyTorch supports tabular and 1D sequence datasets only."
            )
    if profile == "torch-gpu" and spec.get("force_cpu_reason"):
        raise ValueError("GPU_FALLBACK_FORBIDDEN")
    if any(
        Path(path).suffix != ".csv"
        for path in spec.get("split_import", {}).get("files", {}).values()
    ):
        raise ValueError("DOCKER_CPU_ONLY: Chỉ nhận tệp CSV.")
    if kind == "exploration":
        dataset = spec.get("dataset", {})
        if dataset.get("kind") not in {"iris", "diabetes", "csv"}:
            raise ValueError("DOCKER_CPU_ONLY: Chọn Iris, Diabetes hoặc CSV.")
        try:
            config = Exploration.model_validate(spec.get("config") or {})
        except ValidationError as exc:
            raise ValueError(f"EXPLORATION_INVALID: {exc.errors()[0]['msg']}") from exc
        if config.projection == "umap":
            raise ValueError(
                "DOCKER_CPU_ONLY: Worker Docker CPU cơ bản chỉ hỗ trợ PCA và t-SNE (không gồm UMAP)."
            )
    if kind == "inference" and spec.get("row_errors") is not None:
        sample = spec.get("sample")
        if (
            spec.get("row_errors") is not True
            or not isinstance(sample, list)
            or not 1 <= len(sample) <= 128
            or not all(isinstance(row, dict) for row in sample)
        ):
            raise ValueError("INFERENCE_INPUT: Cần từ 1 đến 128 mẫu bảng.")


def child(root, section, identifier):
    if not re.fullmatch("[0-9a-f]{32}", identifier):
        raise ValueError("Invalid worker directory ID")
    path = root / section / identifier
    if path.resolve(strict=True) != path or "," in str(path) or not path.is_dir():
        raise ValueError("Invalid worker directory")
    return path


def container_name(identifier):
    return "neurostudio-" + identifier


def remove_container(identifier):
    # --rm handles normal exits. Also remove the container if the CLI was killed.
    subprocess.run(
        ["docker", "rm", "-f", container_name(identifier)],
        timeout=10,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


def recover(root):
    recovered = set()
    for marker in root.glob("docker-*"):
        identifier = marker.name.removeprefix("docker-")
        if re.fullmatch("[0-9a-f]{32}", identifier) and marker.is_file():
            remove_container(identifier)
            marker.unlink()
            recovered.add(identifier)
    return recovered


def command(image, workspace, job):
    spec = job["spec"]
    kind = job["kind"]
    validate_task(kind, spec)
    if workspace.owner_id is None or workspace.owner_id != job["owner_id"]:
        raise ValueError("Worker requires an account")
    root = workspace.root.resolve()
    out = child(root, "runs", job["id"])
    args = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        container_name(job["id"]),
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--memory=2g",
        "--memory-swap=2g",
        "--cpus=2",
        "--pids-limit=128",
        "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=256m",
        "--log-driver=none",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--env",
        "NEUROSTUDIO_ISOLATED=1",
    ]

    def mount(path, writable=False):
        flags = "" if writable else ",readonly"
        args.extend(["--mount", f"type=bind,src={path},dst={path}{flags}"])

    mount(out, writable=True)
    if job["parent_id"]:
        parent = workspace.job(job["parent_id"])
        if kind == "exploration_export" and (
            parent["kind"] != "exploration" or parent["state"] != "COMPLETED"
        ):
            raise ValueError("WORKER_PARENT")
        mount(child(root, "runs", parent["id"]))
    dataset = spec.get("dataset", {})
    if kind == "import":
        identifier = spec.get("split_import", {}).get("dataset_id") or dataset["id"]
        mount(child(root, "datasets", identifier), writable="split_import" in spec)
    elif dataset.get("kind") == "csv":
        owned = workspace.dataset(dataset["id"])
        if owned["path"] != dataset["path"]:
            raise ValueError("Dataset changed")
        mount(child(root, "datasets", dataset["id"]))
    if kind == "clean":
        mount(child(root, "datasets", spec["output_dataset"]["id"]), writable=True)
    return [*args, image, str(out)]


def publish(workspace, job):
    """Only the supervisor may update a parent run or the shared exports directory."""
    kind = job["kind"]
    if kind not in {"evaluate", "study", "export", "exploration_export"}:
        return
    parent = workspace.job(job["parent_id"])
    root = workspace.root.resolve()
    out = child(root, "runs", job["id"])
    target = child(root, "runs", parent["id"])
    if kind in {"export", "exploration_export"}:
        archive = out / "export.zip"
        if archive.is_symlink() or not archive.is_file():
            raise ValueError("Missing worker archive")
        exports = root / "exports"
        exports.mkdir(exist_ok=True)
        archive.replace(exports / (parent["id"] + ".zip"))
        # The UI serves only the ZIP. Do not retain another model per export.
        shutil.rmtree(out / "export", ignore_errors=True)
    else:
        result = out / "result.json"
        if result.is_symlink() or not result.is_file():
            raise ValueError("Missing worker result")
        filename = "study.json" if kind == "study" else "test-evaluation.json"
        atomic_json(target / filename, read_json(result))
