"""Backend contracts without pretending a fake tensor is a hardware GPU test."""

from types import SimpleNamespace
import subprocess
import sys
import threading

import pytest

from neurostudio.engine import accelerators as accel


class Device:
    def __init__(self, value):
        self.type, _, index = value.partition(":")
        self.index = int(index) if index else None

    def __str__(self):
        return self.type if self.index is None else f"{self.type}:{self.index}"

    def __eq__(self, other):
        return str(self) == str(other)


def simulated_runtime(kinds=(), *, hip=False, broken=()):
    calls = []
    memory = {kind: {"free": 8 << 30, "total": 8 << 30, "used": 0} for kind in ("cuda", "xpu", "mps")}
    torch = SimpleNamespace(device=Device, version=SimpleNamespace(hip="6.4" if hip else None))
    for kind in memory:
        state = memory[kind]
        api = SimpleNamespace(
            is_available=lambda k=kind: k in kinds,
            device_count=lambda: 1,
            mem_get_info=lambda d, s=state: (s["free"], s["total"]),
            get_device_properties=lambda d, k=kind: SimpleNamespace(name=k+" fixture"),
            memory_reserved=lambda d, s=state: s["used"],
            max_memory_reserved=lambda d, s=state: s["used"],
            synchronize=lambda *args, k=kind: calls.append(("synchronize", k)),
            get_rng_state=lambda *args: SimpleNamespace(cpu=lambda: "state"),
            set_rng_state=lambda *args, k=kind: calls.append(("restore", k)),
        )
        if kind != "xpu":
            api.set_per_process_memory_fraction = lambda *args, k=kind: calls.append(("budget", k, args[0]))
        if kind == "mps":
            api.recommended_max_memory = lambda: memory["mps"]["total"]
            api.driver_allocated_memory = lambda: memory["mps"]["used"]
        setattr(torch, kind, api)
    torch.backends = SimpleNamespace(mps=torch.mps)

    class Tensor:
        def __matmul__(self, other):
            return self

        def sum(self):
            return self

        def backward(self):
            calls.append(("backward",))

    def ones(*args, device, **kwargs):
        calls.append(("probe", device.type))
        if device.type in broken:
            raise RuntimeError("no kernel image fixture")
        return Tensor()

    torch.ones = ones
    return torch, memory, calls


@pytest.mark.parametrize("kind,requested,expected", [
    ("cuda", "auto", "cuda:0"), ("cuda", "cuda:0", "cuda:0"),
    ("xpu", "auto", "xpu:0"), ("xpu", "xpu:0", "xpu:0"),
    ("mps", "auto", "mps"), ("mps", "mps", "mps"),
])
def test_device_uses_its_own_namespace_and_real_probe_contract(kind, requested, expected):
    torch, _, calls = simulated_runtime((kind,))
    device, reason = accel.choose_device(requested, torch=torch)
    assert str(device) == expected and reason is None
    assert ("probe", kind) in calls and ("backward",) in calls
    assert ("synchronize", kind) in calls
    if kind != "xpu":
        assert next(i for i,c in enumerate(calls) if c[0]=="budget") < next(i for i,c in enumerate(calls) if c[0]=="probe")
    assert accel.describe(device, torch)["backend"] == kind


def test_rocm_uses_pytorch_cuda_api_but_keeps_its_backend_identity():
    torch, _, _ = simulated_runtime(("cuda",), hip=True)
    device, _ = accel.choose_device("rocm:0", torch=torch)
    assert str(device) == "cuda:0"
    assert accel.backend(device, torch) == "rocm"
    torch.version.hip = None
    with pytest.raises(RuntimeError, match="ROCm"):
        accel.choose_device("rocm:0", torch=torch)


def test_auto_probes_other_backends_before_explicit_cpu_fallback():
    torch, _, calls = simulated_runtime(("cuda", "xpu"), broken=("cuda",))
    device, reason = accel.choose_device("auto", torch=torch)
    assert str(device) == "xpu:0" and reason is None
    assert [("probe", "cuda"), ("probe", "xpu")] == [c for c in calls if c[0]=="probe"]
    torch, _, _ = simulated_runtime(("cuda",), broken=("cuda",))
    device, reason = accel.choose_device("auto", torch=torch)
    assert str(device) == "cpu" and "no kernel image" in reason
    for request in ("cuda:0", "xpu:0", "mps"):
        with pytest.raises(RuntimeError, match="GPU_UNAVAILABLE"):
            accel.choose_device(request, torch=torch)


def test_isolated_gpu_cannot_silently_fall_back_or_select_another_device(monkeypatch):
    monkeypatch.setenv("NEUROSTUDIO_WORKER_PROFILE", "torch-gpu")
    torch, _, _ = simulated_runtime()
    with pytest.raises(RuntimeError, match="GPU_UNAVAILABLE"):
        accel.choose_device("auto", torch=torch)
    torch, _, _ = simulated_runtime(("cuda",))
    with pytest.raises(RuntimeError, match="GPU_UNAVAILABLE"):
        accel.choose_device("cuda:1", torch=torch)


def test_project_budget_cannot_raise_the_operator_ceiling(monkeypatch):
    monkeypatch.setenv("NEUROSTUDIO_WORKER_PROFILE", "torch-gpu")
    monkeypatch.setenv("NEUROSTUDIO_GPU_MEMORY_MIB", "512")
    torch, memory, calls = simulated_runtime(("cuda",))
    device = Device("cuda:0")
    assert accel.configure_memory(device, .9, torch) == 512 * accel.MIB
    assert calls[-1] == ("budget", "cuda", 512 * accel.MIB / memory["cuda"]["total"])
    for bad in ("-1", "NaN", "0", "1.5"):
        monkeypatch.setenv("NEUROSTUDIO_GPU_MEMORY_MIB", bad)
        with pytest.raises(ValueError, match="GPU_MEMORY_BUDGET"):
            accel.configure_memory(device, .9, torch)


def test_budget_rejects_contended_device_before_allocating_a_probe():
    torch, memory, calls = simulated_runtime(("cuda",))
    memory["cuda"]["free"] = 100 * accel.MIB
    with pytest.raises(RuntimeError, match="GPU_MEMORY_BUDGET"):
        accel.choose_device("cuda:0", torch=torch)
    assert not any(c[0]=="probe" for c in calls)


def test_watchdog_stops_disposable_worker_when_observed_memory_exceeds_cap(monkeypatch):
    monkeypatch.setenv("NEUROSTUDIO_WORKER_PROFILE", "torch-gpu")
    monkeypatch.setattr(accel, "_budget", (Device("xpu:0"), 128))
    monkeypatch.setattr(accel, "memory_used", lambda device: 129)
    ended = threading.Event()
    codes = []
    def terminate(code):
        codes.append(code)
        ended.set()
    stop, thread = accel.start_watchdog(terminate=terminate, interval=.001)
    try:
        assert ended.wait(2)
        thread.join(timeout=2)
        assert codes == [79] and not thread.is_alive()
    finally:
        stop.set()


def test_importing_backend_adapters_does_not_load_torch():
    result = subprocess.run([sys.executable, "-c", "import sys; from neurostudio.engine import accelerators; assert 'torch' not in sys.modules"], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr


def test_cpu_runtime_rejects_forced_accelerators_without_hardware():
    torch = pytest.importorskip("torch")
    if accel.available_devices(torch):
        pytest.skip("This CPU-negative case is only for a machine without accelerators")
    device, reason = accel.choose_device("auto")
    assert device.type == "cpu" and reason
    for requested in ("cuda:0", "rocm:0", "xpu:0", "mps"):
        with pytest.raises(RuntimeError, match="GPU_UNAVAILABLE"):
            accel.choose_device(requested)


def test_compiled_worker_budget_reaches_canonical_xpu_watchdog(tmp_path, monkeypatch):
    from neurostudio import worker
    from neurostudio.compiler import compile_project
    from neurostudio.core.templates import template
    from neurostudio.util import atomic_json

    project = compile_project(template("iris"), tmp_path / "compiled-project")
    # Keep the real generated imports, then substitute a bounded training fixture.
    # Without worker.py's canonical binding this updates only the standalone copy
    # and the service watchdog never observes the XPU project budget.
    with (tmp_path / "compiled-project" / "runtime.py").open("a") as stream:
        stream.write('''

def train(*args, **kwargs):
    torch = accelerators.runtime()
    accelerators.configure_memory(torch.device("xpu:0"), .25, torch)
    assert torch.watchdog_ended.wait(2), "canonical watchdog missed compiled budget"
''')
    atomic_json(tmp_path / "task.json", {"kind": "train", "project": project, "dataset": {}})
    torch, memory, _ = simulated_runtime(("xpu",))
    memory["xpu"]["used"] = 3 << 30
    torch.watchdog_ended = threading.Event()
    monkeypatch.setenv("NEUROSTUDIO_WORKER_PROFILE", "torch-gpu")
    monkeypatch.setattr(accel, "_budget", None)
    monkeypatch.setattr(accel, "runtime", lambda: torch)
    codes = []
    def terminate(code):
        codes.append(code)
        torch.watchdog_ended.set()
    stop, thread = accel.start_watchdog(terminate=terminate, interval=.001)
    original_path = list(sys.path)
    try:
        worker.main(tmp_path)
        assert codes == [79]
        assert accel._budget[1] == 2 << 30
        assert (tmp_path / "manifest.json").exists()
    finally:
        stop.set()
        thread.join(timeout=2)
        sys.path[:] = original_path


def test_cpu_worker_stays_cpu_even_if_host_runtime_exposes_a_gpu(monkeypatch):
    monkeypatch.setenv('NEUROSTUDIO_WORKER_PROFILE','torch-cpu')
    torch,_,calls=simulated_runtime(('cuda','xpu'))
    device,reason=accel.choose_device('auto',torch=torch)
    assert device.type=='cpu' and reason
    assert not calls
    with pytest.raises(RuntimeError,match='CPU-only'):
        accel.choose_device('cuda:0',torch=torch)
