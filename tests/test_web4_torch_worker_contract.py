"""Contract and security isolation tests for Web 4 RFC & torch-cpu broker profile prototype (#111)."""

from __future__ import annotations

from pathlib import Path

import pytest

from neurostudio import broker, docker_worker, transport
from neurostudio.core.templates import template
from neurostudio.storage import Store
from neurostudio.supervisor import Supervisor

ROOT = Path(__file__).resolve().parents[1]


def _torch_tabular_spec():
    proj = template("iris_mlp").model_dump()
    return {
        "project": proj,
        "dataset": {"id": "iris", "kind": "iris", "name": "Iris"},
    }


def _torch_seq_spec():
    proj = template("iris_seq").model_dump()
    return {
        "project": proj,
        "dataset": {"id": "iris", "kind": "iris", "name": "Iris"},
    }


def test_default_tabular_profile_unchanged_and_rejects_torch():
    spec = _torch_tabular_spec()
    with pytest.raises(ValueError, match="DOCKER_CPU_ONLY"):
        docker_worker.validate_task("train", spec)
    assert transport.output_files("train") == transport.TRAIN_FILES


def test_torch_cpu_profile_allows_builtin_tabular_and_seq_only():
    for spec in (_torch_tabular_spec(), _torch_seq_spec()):
        docker_worker.validate_task("train", spec, profile="torch-cpu")

    # Vision/image workloads remain rejected in torch-cpu CPU prototype.
    img_spec = {
        "project": template("cifar10").model_dump(),
        "dataset": {"id": "cifar10", "kind": "cifar10"},
    }
    with pytest.raises(ValueError, match="DOCKER_CPU_ONLY|DOCKER_TORCH_CPU_ONLY"):
        docker_worker.validate_task("train", img_spec, profile="torch-cpu")

    # Output wire allowlist expands only to include model.safetensors and preprocessor.joblib.
    torch_outputs = transport.output_files("train", profile="torch-cpu")
    assert {"model.safetensors", "preprocessor.joblib"} <= torch_outputs

    with pytest.raises(ValueError, match="WORKER_PROFILE_UNSUPPORTED"):
        docker_worker.validate_task("train", _torch_tabular_spec(), profile="torch-gpu")
    with pytest.raises(ValueError, match="WORKER_PROFILE_UNSUPPORTED"):
        transport.output_files("train", profile="torch-gpu")


def test_torch_cpu_strictly_blocks_custom_code_and_untrusted_weights():
    for field, val in (
        ("loss_code", "def custom_loss(y_hat, y): return (y_hat - y).abs().mean()"),
        ("metric_code", "def custom_metric(y_hat, y): return 1.0"),
        ("hf_model", "bert-base-uncased"),
        ("pretrained_path", "/etc/passwd"),
    ):
        spec = _torch_tabular_spec()
        spec["project"]["training"][field] = val
        with pytest.raises(ValueError, match="DOCKER_TORCH_CPU_ONLY"):
            docker_worker.validate_task("train", spec, profile="torch-cpu")

    pretrained_node_spec = _torch_tabular_spec()
    pretrained_node_spec["project"]["graphs"][1]["nodes"].append(
        {"id": "extra", "type": "ResNetBackbone", "version": 1, "params": {"pretrained": True}, "position": {"x": 0, "y": 0}}
    )
    with pytest.raises(ValueError, match="DOCKER_TORCH_CPU_ONLY"):
        docker_worker.validate_task("train", pretrained_node_spec, profile="torch-cpu")

    resume_spec = {**_torch_tabular_spec(), "resume": "a" * 32}
    with pytest.raises(ValueError, match="DOCKER_CPU_ONLY"):
        docker_worker.validate_task("train", resume_spec, profile="torch-cpu")


def test_torch_cpu_broker_retains_full_container_hardening_and_never_falls_back(tmp_path):
    cmd = broker.create_args(
        "neurostudio-worker:torch-cpu",
        "io.laila.broker=test",
        "train",
        "a" * 32,
        require_limits=True,
        profile="torch-cpu",
    )
    required_flags = {
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65532:65532",
        "--log-driver=none",
        "--memory=4g",
        "--memory-swap=4g",
        "--cpus=2",
        "--pids-limit=128",
        "--env=NEUROSTUDIO_ISOLATED=1",
        "--env=NEUROSTUDIO_WORKER_PROFILE=torch-cpu",
        "--env=HF_HUB_OFFLINE=1",
        "--env=TRANSFORMERS_OFFLINE=1",
        "--env=TORCH_NUM_THREADS=2",
        "--env=OMP_NUM_THREADS=2",
        "--env=NEUROSTUDIO_REQUIRE_LIMITS=1",
    }
    assert required_flags <= set(cmd)
    assert not any("--mount" in a or "--volume" in a or "bind" in a for a in cmd)
    assert not any("--gpus" in a or "--privileged" in a for a in cmd)

    # Multi-tenant broker supervisor must remain isolated even if socket is offline (no host fallback).
    store = Store(tmp_path)
    sup = Supervisor(store, worker_socket=tmp_path / "missing.sock")
    assert sup.isolated is True
    assert sup.worker_available() is False


def test_web4_rfc_and_torch_dockerfile_present_with_security_invariants():
    rfc = (ROOT / "docs" / "DOCKER_GPU_WORKER_RFC.md").read_text(encoding="utf-8")
    dockerfile = (ROOT / "packaging" / "worker" / "Dockerfile.torch-cpu").read_text(encoding="utf-8")
    assert "loss_code" in rfc and "metric_code" in rfc and "torch-gpu" in rfc
    assert "--network=none" in rfc and "--cap-drop=ALL" in rfc
    assert "USER 65532:65532" in dockerfile
    assert "HF_HUB_OFFLINE=1" in dockerfile
