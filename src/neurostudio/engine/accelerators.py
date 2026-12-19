"""PyTorch accelerator adapters; importing this module never imports PyTorch.

CUDA and ROCm share PyTorch's ``cuda`` device API. XPU and Metal have their
own namespaces. A successful inventory lookup is not a successful kernel probe.
"""

from __future__ import annotations

import importlib
import math
import os
import threading

MIB = 1024**2
GPU_BACKENDS = {"cuda", "rocm", "xpu", "mps"}
_budget = None
_budget_lock = threading.Lock()


def runtime():
    return importlib.import_module("torch")


def backend(device, torch=None):
    torch = torch or runtime()
    kind = device.type
    if kind == "cuda" and getattr(torch.version, "hip", None):
        return "rocm"
    return kind


def namespace(device, torch=None):
    torch = torch or runtime()
    return getattr(torch, device.type, None) if device.type != "cpu" else None


def available_devices(torch=None):
    torch = torch or runtime()
    result = []
    for kind in ("cuda", "xpu"):
        api = getattr(torch, kind, None)
        try:
            if api is not None and api.is_available():
                result.extend(torch.device(f"{kind}:{i}") for i in range(api.device_count()))
        except (RuntimeError, AssertionError, OSError):
            continue
    mps = getattr(getattr(torch, "backends", None), "mps", None)
    try:
        if mps is not None and mps.is_available():
            result.append(torch.device("mps"))
    except (RuntimeError, AssertionError, OSError):
        pass
    return result


def memory_info(device, torch=None):
    """Return free/budgetable bytes, using Metal's recommended unified-memory cap."""
    torch = torch or runtime()
    api = namespace(device, torch)
    if device.type == "mps":
        total = int(api.recommended_max_memory())
        free = max(0, total - int(api.driver_allocated_memory()))
    else:
        free, total = map(int, api.mem_get_info(device))
    if total <= 0 or free < 0 or free > total:
        raise RuntimeError("GPU_MEMORY_ACCOUNTING_UNAVAILABLE")
    return free, total


def memory_used(device, *, peak=False, torch=None):
    torch = torch or runtime()
    api = namespace(device, torch)
    if api is None:
        return 0
    if device.type == "mps":
        return int(api.driver_allocated_memory())
    name = "max_memory_reserved" if peak else "memory_reserved"
    return int(getattr(api, name)(device))


def isolated_gpu():
    return os.environ.get("NEUROSTUDIO_WORKER_PROFILE") == "torch-gpu"


def configure_memory(device, fraction, torch=None):
    """Apply the allocator cap where supported and publish the watchdog budget.

    PyTorch XPU currently has no allocator fraction API. Its isolated worker uses
    the watchdog below. Neither is a substitute for a hardware memory partition.
    """
    global _budget
    torch = torch or runtime()
    if device.type == "cpu":
        return None
    if not isinstance(fraction, (int, float)) or isinstance(fraction, bool) or not math.isfinite(fraction) or not 0 < fraction <= .9:
        raise ValueError("GPU_MEMORY_FRACTION")
    free, total = memory_info(device, torch)
    limit = int(total * fraction)
    if isolated_gpu():
        configured = os.environ.get("NEUROSTUDIO_GPU_MEMORY_MIB", "auto")
        if configured != "auto":
            try:
                ceiling = int(configured)
            except ValueError as exc:
                raise ValueError("GPU_MEMORY_BUDGET") from exc
            if not 64 <= ceiling <= 1024**2:
                raise ValueError("GPU_MEMORY_BUDGET")
            limit = min(limit, ceiling * MIB)
    reserve = min(512 * MIB, int(total * .1))
    if free < limit + reserve:
        raise RuntimeError("GPU_MEMORY_BUDGET: Giảm batch size/ngân sách hoặc chọn thiết bị khác.")
    api = namespace(device, torch)
    if hasattr(api, "set_device"):
        api.set_device(device)
    setter = getattr(api, "set_per_process_memory_fraction", None)
    if setter:
        if device.type == "mps":
            setter(limit / total)
        else:
            setter(limit / total, device)
    # Prove the observed allocator statistic exists before accepting a GPU job.
    memory_used(device, torch=torch)
    with _budget_lock:
        _budget = (device, limit)
    return limit


def synchronize(device, torch=None):
    torch = torch or runtime()
    api = namespace(device, torch)
    if api is not None:
        api.synchronize() if device.type == "mps" else api.synchronize(device)


def choose_device(requested, *, fraction=.2, strict=False, torch=None):
    torch = torch or runtime()
    if os.environ.get("NEUROSTUDIO_WORKER_PROFILE") == "torch-cpu":
        if requested not in {"auto", "cpu"}:
            raise RuntimeError("GPU_UNAVAILABLE: This worker is CPU-only.")
        return torch.device("cpu"), "CPU worker profile" if requested == "auto" else None
    if requested == "cpu":
        return torch.device("cpu"), None
    strict = strict or isolated_gpu()
    if requested == "auto":
        candidates = available_devices(torch)
        def free(device):
            try:
                return memory_info(device, torch)[0]
            except (RuntimeError, AttributeError, OSError):
                return -1
        candidates.sort(key=free, reverse=True)
    else:
        value = requested
        if value.startswith("rocm:"):
            if not getattr(torch.version, "hip", None):
                raise RuntimeError("GPU_UNAVAILABLE: ROCm runtime chưa khả dụng.")
            value = "cuda:" + value.split(":", 1)[1]
        try:
            selected = torch.device(value)
        except (ValueError, RuntimeError) as exc:
            raise RuntimeError("GPU_UNAVAILABLE: Thiết bị không hợp lệ.") from exc
        candidates = [device for device in available_devices(torch) if device == selected]
    failures = []
    for device in candidates:
        try:
            if isolated_gpu() and (device.type == "mps" or device.index != 0):
                raise RuntimeError("GPU_DEVICE_NOT_ASSIGNED")
            # Set the budget before creating even the first probe tensor.
            configure_memory(device, fraction, torch)
            a = torch.ones((4, 4), device=device, requires_grad=True)
            (a @ a).sum().backward()
            synchronize(device, torch)
            del a
            return device, None
        except (RuntimeError, AssertionError, OSError, AttributeError) as exc:
            failures.append(str(exc))
    reason = "; ".join(failures) or "Không có GPU tương thích với PyTorch, driver và hệ điều hành hiện tại."
    if requested != "auto" or strict:
        raise RuntimeError(f"GPU_UNAVAILABLE: {reason}")
    return torch.device("cpu"), reason


def describe(device, torch=None):
    torch = torch or runtime()
    if device.type == "cpu":
        return {"device": "cpu", "backend": "cpu", "name": "CPU"}
    api = namespace(device, torch)
    name = "Apple Metal GPU" if device.type == "mps" else str(api.get_device_properties(device).name)
    _, total = memory_info(device, torch)
    return dict(device=str(device), backend=backend(device, torch), name=name, memory_mb=total // MIB)


def seed_all(seed, torch=None):
    torch = torch or runtime()
    if os.environ.get("NEUROSTUDIO_WORKER_PROFILE") == "torch-cpu":
        return
    for kind in ("cuda", "xpu", "mps"):
        api = getattr(torch, kind, None)
        if api is None:
            continue
        try:
            if api.is_available():
                (api.manual_seed_all if hasattr(api, "manual_seed_all") else api.manual_seed)(seed)
        except (RuntimeError, AssertionError):
            pass


def rng_state(device, torch=None):
    torch = torch or runtime()
    api = namespace(device, torch)
    if api is None:
        return None
    value = api.get_rng_state() if device.type == "mps" else api.get_rng_state(device)
    return {"type": device.type, "state": value}


def restore_rng(device, value, torch=None):
    torch = torch or runtime()
    if value and value.get("type") == device.type:
        api = namespace(device, torch)
        if device.type == "mps":
            api.set_rng_state(value["state"].cpu())
        else:
            api.set_rng_state(value["state"].cpu(), device)


def reset_peak(device, torch=None):
    torch = torch or runtime()
    api = namespace(device, torch)
    if api is not None and hasattr(api, "reset_peak_memory_stats"):
        api.reset_peak_memory_stats(device)


def empty_cache(torch=None):
    torch = torch or runtime()
    for device in available_devices(torch):
        api = namespace(device, torch)
        if hasattr(api, "empty_cache"):
            api.empty_cache()


def start_watchdog(*, stop=None, terminate=os._exit, interval=.1):
    """Bound observed memory in isolated GPU workers, including XPU's allocator.

    A limit breach kills this disposable process; the broker owns container
    teardown. Sampling can overshoot between observations; use MIG/partitions
    for a hardware boundary. Never run this watchdog in the API process.
    """
    if not isolated_gpu():
        raise RuntimeError("GPU_WATCHDOG_REQUIRES_ISOLATED_WORKER")
    stop = stop or threading.Event()
    def watch():
        while not stop.wait(interval):
            with _budget_lock:
                budget = _budget
            if budget is None:
                continue
            try:
                if memory_used(budget[0]) > budget[1]:
                    terminate(79)
                    return
            except (RuntimeError, OSError, AttributeError):
                terminate(78)
                return
    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    return stop, thread
