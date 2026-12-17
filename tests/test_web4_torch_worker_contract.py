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


def test_torch_limit_probe_respects_profile(tmp_path, monkeypatch):
    from neurostudio.worker_limits import enforced

    for key, value in {"cpu.max": "200000 100000", "memory.max": str(4 << 30),
                       "memory.swap.max": "0", "pids.max": "128"}.items():
        (tmp_path / key).write_text(value)
    monkeypatch.setenv("NEUROSTUDIO_WORKER_PROFILE", "tabular")
    assert not enforced(tmp_path)
    monkeypatch.setenv("NEUROSTUDIO_WORKER_PROFILE", "torch-cpu")
    assert enforced(tmp_path)
    (tmp_path / "memory.max").write_text(str((4 << 30) + 1))
    assert not enforced(tmp_path)


def test_two_owners_train_in_disposable_torch_containers(tmp_path):
    import os
    from threading import Event
    from neurostudio import broker_client
    from neurostudio.api import create_app
    from neurostudio.core.schema import Project
    from neurostudio.core.validation import resolve
    from tests.test_account_workspace import account
    from tests.test_broker_recovery import service

    image = os.environ.get("NEUROSTUDIO_TEST_TORCH_IMAGE")
    if not image:
        pytest.skip("Requires local torch-cpu worker image")
    root = tmp_path / "workspace"
    app = create_app(root, accounts=True, start_worker=False)
    store = Store(root)
    sock = tmp_path / "broker.sock"
    with service(sock, image=image, profile="torch-cpu"), account(app, "alice") as a, account(app, "bob") as b:
        owners = [store.for_owner(c.headers["X-Neuro-Account"]) for c in (a, b)]
        for i, spec in enumerate((_torch_tabular_spec(), _torch_seq_spec())):
            owner = owners[i]
            spec["project"]["training"]["epochs"] = 1
            spec["project"] = resolve(Project.model_validate(spec["project"]))
            spec["dataset"]["hash"] = "iris"
            job = owner.enqueue("train", spec)
            out = root / "runs" / job["id"]
            out.mkdir(parents=True, exist_ok=True)
            with pytest.raises(ValueError, match="WORKER_ACCOUNT"):
                broker_client.prepare(owners[1-i], job, profile="torch-cpu")
            state, error = broker_client.execute(sock, owner, job, Event(), profile="torch-cpu")
            assert state == "COMPLETED", error
            assert (out / "model.safetensors").stat().st_size > 0
            assert (out / "preprocessor.joblib").is_file()
            assert not (out / ".cache").exists()
            assert not (out / "checkpoint.pt").exists()
            assert all(row["id"] != job["id"] for row in owners[1-i].jobs())
