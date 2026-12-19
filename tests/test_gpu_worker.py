"""CDI and broker contracts; these tests do not exercise GPU hardware."""
from contextlib import ExitStack
import json
import os
import subprocess

import pytest

from neurostudio import broker
from neurostudio.gpu_worker import GpuDevice, discover

pytestmark = pytest.mark.skipif(os.name != "posix", reason="CDI broker requires POSIX permissions and flock")


def spec(directory, devices, *, suffix="json", kind="nvidia.com/gpu"):
    path = directory / ("gpu." + suffix)
    path.write_text(json.dumps({"kind": kind, "devices": devices}))
    return path


def test_aliases_share_lock_and_all_is_ignored(tmp_path):
    nodes = {"deviceNodes": [{"path": "/dev/nvidia0"}]}
    spec(tmp_path, [{"name": name, "containerEdits": nodes} for name in ("0", "GPU-long-uuid", "all")])
    devices = discover([tmp_path])
    assert len(devices) == 1
    assert devices[0].selector == "nvidia.com/gpu=GPU-long-uuid"
    assert devices[0].aliases == ("nvidia.com/gpu=0",)
    spec(tmp_path, [{"name": "0", "containerEdits": nodes}])
    assert discover([tmp_path])[0].lock_name == devices[0].lock_name


@pytest.mark.parametrize("mode", [0o666, 0o664])
def test_writable_spec_is_rejected(tmp_path, mode):
    path = spec(tmp_path, [{"name": "0"}])
    path.chmod(mode)
    with pytest.raises(ValueError, match="GPU_CDI_FILE"):
        discover([tmp_path])


def test_directory_permissions_and_symlinks_are_rejected(tmp_path):
    directory = tmp_path / "cdi"
    directory.mkdir(mode=0o700)
    path = spec(directory, [{"name": "0"}])
    link = tmp_path / "link"
    link.symlink_to(directory, target_is_directory=True)
    with pytest.raises(ValueError, match="GPU_CDI_DIRECTORY"):
        discover([link])
    directory.chmod(0o777)
    with pytest.raises(ValueError, match="GPU_CDI_DIRECTORY"):
        discover([directory])
    directory.chmod(0o700)
    (directory / "alias.json").symlink_to(path)
    with pytest.raises(ValueError, match="GPU_CDI_FILE"):
        discover([directory])


def test_invalid_yaml_has_stable_configuration_error(tmp_path):
    pytest.importorskip("yaml")
    (tmp_path / "gpu.yaml").write_text("devices: [unterminated")
    with pytest.raises(ValueError, match="GPU_CDI_YAML"):
        discover([tmp_path])


@pytest.mark.parametrize("name", ["all", "../gpu", "*", "", "gpu;id"])
def test_selector_cannot_expand_to_multiple_devices(name):
    with pytest.raises(ValueError, match="GPU_DEVICE_INVALID"):
        GpuDevice("nvidia.com/gpu=" + name)


@pytest.mark.skipif(os.name != "posix", reason="Linux broker uses flock")
def test_auto_fallback_is_startup_only_and_strict_never_uses_cpu(tmp_path, monkeypatch):
    monkeypatch.setattr(broker, "discover", lambda _: [GpuDevice("intel.com/gpu=0")])
    profiles = []
    def probe(image, label, profile, **kwargs):
        profiles.append(profile)
        if profile == "torch-gpu":
            raise subprocess.TimeoutExpired("probe", 90)
        return {"backend": "cpu", "torch_version": "fixture"}
    monkeypatch.setattr(broker, "probe_runtime", probe)
    with ExitStack() as stack:
        profile, gpu, caps = broker.select_profile(stack, "image", "auto", tmp_path, "label")
    assert profile == "torch-cpu" and gpu is None
    assert caps["gpu_fallback_reason"] == "GPU_NOT_AVAILABLE"
    assert profiles == ["torch-gpu", "torch-cpu"]
    profiles.clear()
    with ExitStack() as stack, pytest.raises(ValueError, match="GPU_UNAVAILABLE"):
        broker.select_profile(stack, "image", "torch-gpu", tmp_path, "label")
    assert profiles == ["torch-gpu"]


@pytest.mark.skipif(os.name != "posix", reason="Linux broker uses flock")
def test_alias_lock_prevents_second_broker_and_releases_on_shutdown(tmp_path, monkeypatch):
    monkeypatch.setattr(broker, "discover", lambda _: [GpuDevice("amd.com/gpu=0", "shared-node")])
    monkeypatch.setattr(broker, "probe_runtime", lambda *a, **k: {"backend": "rocm", "memory_mib": 256, "torch_version": "fixture"})
    with ExitStack() as first:
        assert broker.select_profile(first, "image", "torch-gpu", tmp_path, "label")[0] == "torch-gpu"
        with ExitStack() as second, pytest.raises(ValueError, match="GPU_UNAVAILABLE"):
            broker.select_profile(second, "image", "torch-gpu", tmp_path, "label")
    with ExitStack() as restarted:
        assert broker.select_profile(restarted, "image", "torch-gpu", tmp_path, "label")[0] == "torch-gpu"


@pytest.mark.skipif(os.name != "posix", reason="Linux broker uses flock")
def test_probe_cleanup_failure_blocks_auto_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(broker, "discover", lambda _: [GpuDevice("nvidia.com/gpu=0")])
    calls = []
    def docker(*args, **kwargs):
        calls.append(args[0])
        raise subprocess.TimeoutExpired("create", 45)
    monkeypatch.setattr(broker, "docker", docker)
    def reconcile(label):
        raise OSError("cannot remove orphan")
    monkeypatch.setattr(broker, "reconcile", reconcile)
    with ExitStack() as stack, pytest.raises(broker.ProbeCleanupError, match="GPU_PROBE_CLEANUP"):
        broker.select_profile(stack, "image", "auto", tmp_path, "label")
    assert calls == ["create"]


@pytest.mark.skipif(os.name != "posix", reason="Linux broker uses flock")
def test_explicit_ordinal_selects_coalesced_uuid_device(tmp_path, monkeypatch):
    nodes = {"deviceNodes": [{"path": "/dev/nvidia0"}]}
    spec(tmp_path, [{"name": name, "containerEdits": nodes} for name in ("0", "GPU-long-uuid")])
    monkeypatch.setattr(broker, "probe_runtime", lambda *a, **k: {"backend": "cuda", "memory_mib": 256, "torch_version": "fixture"})
    with ExitStack() as stack:
        _, device, _ = broker.select_profile(stack, "image", "torch-gpu", tmp_path, "label",
                                             device="nvidia.com/gpu=0", cdi_directories=[tmp_path])
        assert device.selector == "nvidia.com/gpu=GPU-long-uuid"


@pytest.mark.parametrize("backend,device,expected,accepted", [
    ("cuda", "cuda:0", "cuda", True),
    ("rocm", "cuda:0", "rocm", True),
    ("xpu", "xpu:0", "xpu", True),
    ("cpu", "cpu", "cuda", False),
    ("cuda", "cuda:1", "cuda", False),
    ("cuda", "cuda:0", "rocm", False),
    ("mps", "mps", "mps", False),
])
def test_gpu_result_must_match_assigned_backend(tmp_path, backend, device, expected, accepted):
    from neurostudio.broker_client import validate_result
    from neurostudio.util import atomic_json

    project = {"backend": "torch"}
    job = {"kind": "train", "id": "run", "spec": {"project": project}}
    files = {"config.json", "manifest.json", "splits.json", "sample.json", "evaluation.json",
             "model.safetensors", "preprocessor.joblib"}
    for name in files:
        if name.endswith(".json"):
            atomic_json(tmp_path / name, {})
    atomic_json(tmp_path / "config.json", project)
    atomic_json(tmp_path / "manifest.json", {"run_id": "run", "backend": "torch", "completed": True,
                                             "accelerator_backend": backend, "effective_device": device})
    if accepted:
        validate_result(None, job, tmp_path, files, profile="torch-gpu", expected_backend=expected)
    else:
        with pytest.raises(ValueError, match="WORKER_GPU_MANIFEST"):
            validate_result(None, job, tmp_path, files, profile="torch-gpu", expected_backend=expected)


@pytest.mark.parametrize("changes,accepted", [
    ({}, True), ({"backend": "rocm"}, True), ({"backend": "xpu"}, True),
    ({"backend": "cpu"}, False), ({"backend": "mps"}, False),
    ({"memory_mib": True}, False), ({"memory_mib": 63}, False),
    ({"torch_version": 2.8}, False), ({"ready": False}, False),
    ({"profile": "unknown"}, False),
])
def test_capability_negotiation_filters_untrusted_details(monkeypatch, changes, accepted):
    from contextlib import contextmanager
    import io
    from neurostudio import broker_client, transport

    reply = {"v": 1, "ready": True, "profile": "torch-gpu", "backend": "cuda",
             "memory_mib": 256, "torch_version": "fixture", "host_path": "/secret",
             "gpu_uuid": "private", "groups": [44], **changes}
    @contextmanager
    def connect(*args, **kwargs):
        reader, writer = io.BytesIO(), io.BytesIO()
        transport.send(reader, reply)
        reader.seek(0)
        yield None, reader, writer
    monkeypatch.setattr(broker_client, "connect", connect)
    result = broker_client.capabilities("unused")
    assert (result is not None) == accepted
    if accepted:
        assert set(result) == {"profile", "backend", "torch_version", "memory_mib"}


@pytest.mark.parametrize("resource,initial_profile,new_profile", [
    ("gpu", "torch-gpu", "torch-cpu"), ("cpu", "torch-cpu", "torch-gpu"),
])
def test_queued_job_retains_profile_change_reason_without_execution(tmp_path, monkeypatch, resource, initial_profile, new_profile):
    from neurostudio import broker_client
    from neurostudio.api import create_app
    from test_account_workspace import account

    app = create_app(tmp_path, accounts=True, start_worker=False, worker_socket=tmp_path / "offline.sock")
    supervisor = app.state.supervisor
    monkeypatch.setattr(supervisor, "worker_capabilities", lambda: {"profile": initial_profile})
    executed = []
    monkeypatch.setattr(broker_client, "execute", lambda *a, **k: executed.append(True))
    with account(app, "alice") as client:
        workspace = app.state.store.for_owner(client.headers["X-Neuro-Account"])
        job = supervisor.submit(workspace, "profile", {"dataset": workspace.dataset("iris")})
        assert job["compute_resource"] == resource
        supervisor.ready(job["id"])
        monkeypatch.setattr(supervisor, "worker_capabilities", lambda: {"profile": new_profile})
        supervisor.start()
        try:
            import time
            deadline = time.monotonic() + 5
            while workspace.job(job["id"])["state"] != "FAILED":
                assert time.monotonic() < deadline
                time.sleep(.02)
            assert workspace.job(job["id"])["error"].startswith("WORKER_PROFILE_CHANGED:")
            assert not executed
        finally:
            supervisor.close()
