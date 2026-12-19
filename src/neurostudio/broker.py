"""Separate Linux service. Only this process can contact Docker.

The web service has access to one Unix socket. Neither a host path, a command,
nor an image name can be specified by the client. Docker receives data over
stdin/stdout and the job container has no host mounts or external network.
"""

from __future__ import annotations

import argparse
from contextlib import ExitStack
from dataclasses import replace
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import select
import signal
import socketserver
import stat
import subprocess
import sys
import threading
import time

from . import transport as wire
from .docker_worker import worker_image
from .gpu_worker import GpuDevice, VENDORS, discover

LOG = logging.getLogger("neurostudio.broker")
CONTAINER_ID = re.compile("[0-9a-f]{64}")


class ProbeCleanupError(RuntimeError):
    pass


def docker(*args, timeout=15):
    return subprocess.check_output(
        ["docker", *args],
        text=True,
        timeout=timeout,
        stderr=subprocess.DEVNULL,
    ).strip()


def container_options(profile: str = "tabular", *, gpu: GpuDevice | None = None):
    if profile not in wire.WORKER_PROFILES:
        raise ValueError(f"Unsupported worker profile: {profile}")
    if (profile == "torch-gpu") != (gpu is not None):
        raise ValueError("GPU_DEVICE_REQUIRED: Only GPU workers may receive a device.")
    mem = "4g" if profile in {"torch-cpu", "torch-gpu"} else "2g"
    opts = [
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--memory={mem}",
        f"--memory-swap={mem}",
        "--cpus=2",
        "--pids-limit=128",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=192m,nr_inodes=2048,mode=1777",
        "--tmpfs=/work:rw,noexec,nosuid,nodev,size=768m,nr_inodes=2048,mode=1777",
        "--log-driver=none",
        "--user=65532:65532",
        "--env=NEUROSTUDIO_ISOLATED=1",
        f"--env=NEUROSTUDIO_WORKER_PROFILE={profile}",
        "--env=NVIDIA_VISIBLE_DEVICES=void",
    ]
    if profile in {"torch-cpu", "torch-gpu"}:
        opts.extend(
            [
                "--env=HF_HUB_OFFLINE=1",
                "--env=TRANSFORMERS_OFFLINE=1",
                "--env=TORCH_NUM_THREADS=2",
                "--env=OMP_NUM_THREADS=2",
            ]
        )
    if gpu is not None:
        opts.extend([
            "--label=" + gpu.label,
            "--device=" + gpu.selector,
            "--env=NEUROSTUDIO_GPU_MEMORY_MIB=" + (str(gpu.memory_mib) if gpu.memory_mib is not None else "auto"),
            # CDI supplies device nodes/libraries; never combine it with the legacy NVIDIA hook.
            "--env=NVIDIA_DRIVER_CAPABILITIES=compute,utility",
        ])
        opts.extend("--group-add=" + str(group) for group in gpu.groups)
    opts.append("--entrypoint=python")
    return opts


def verify_limits(image: str, profile: str = "tabular", *, gpu=None):
    """Run an empty probe with the same resource options as a real job."""
    try:
        result = docker(
            "run",
            "--rm",
            *container_options(profile, gpu=gpu),
            image,
            "-I",
            "-m",
            "neurostudio.worker_limits",
            timeout=90,
        )
    except (OSError, subprocess.SubprocessError):
        result = ""
    if result != "limits-ok":
        raise ValueError(
            "Cannot verify CPU, memory, swap and PID limits. Check Docker cgroup v2 "
            "delegation and rebuild the worker image before starting the service."
        )


def probe_runtime(image, label, profile, *, gpu=None, require_limits=False):
    """Probe a disposable container and remove it even if create/start times out."""
    try:
        identifier = docker("create", "--label", label, *container_options(profile, gpu=gpu),
                            *(["--env=NEUROSTUDIO_REQUIRE_LIMITS=1"] if require_limits else []),
                            image, "-I", "-m", "neurostudio.gpu_worker", *(["--cpu"] if profile == "torch-cpu" else []), timeout=45)
        if not CONTAINER_ID.fullmatch(identifier):
            raise ValueError("WORKER_PROBE_ID")
        payload = docker("start", "-a", identifier, timeout=90)
        if len(payload) > 2048:
            raise ValueError("WORKER_PROBE_OUTPUT")
        value = json.loads(payload)
        if not isinstance(value, dict) or value.get("v") != 1 or not isinstance(value.get("torch_version"), str) or len(value["torch_version"]) > 80:
            raise ValueError("WORKER_PROBE_OUTPUT")
        if profile == "torch-cpu":
            if value.get("backend") != "cpu":
                raise ValueError("WORKER_PROBE_BACKEND")
        elif (value.get("backend") not in VENDORS[gpu.vendor] or type(value.get("memory_mib")) is not int
              or not 64 <= value["memory_mib"] <= 1024**2 or gpu.memory_mib is not None and value["memory_mib"] > gpu.memory_mib):
            raise ValueError("WORKER_PROBE_BACKEND")
        return {key:value[key] for key in ("backend", "torch_version", "memory_mib") if key in value}
    finally:
        try:
            reconcile(label)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise ProbeCleanupError("GPU_PROBE_CLEANUP: Refusing work until the probe container is removed.") from exc


def select_profile(stack, image, profile, directory, label, *, device="auto", memory_mib=None,
                   cdi_directories=(Path("/etc/cdi"), Path("/var/run/cdi")), require_limits=False):
    import fcntl

    if memory_mib is not None and (type(memory_mib) is not int or not 64 <= memory_mib <= 1024**2):
        raise ValueError("GPU_MEMORY_BUDGET")
    if device != "auto":
        GpuDevice(device, memory_mib=memory_mib)
        if profile not in {"auto", "torch-gpu"}:
            raise ValueError("GPU_DEVICE_WITH_CPU_PROFILE")
    if profile in {"auto", "torch-gpu"}:
        candidates = discover(cdi_directories)
        if device != "auto":
            candidates = [candidate for candidate in candidates if candidate.selector == device or device in candidate.aliases]
        for candidate in candidates:
            candidate = replace(candidate, memory_mib=memory_mib)
            slot = None
            try:
                descriptor = os.open(directory / candidate.lock_name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
                slot = os.fdopen(descriptor, "a+b")
                fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
                # The previous owner may have died with another socket name.
                # Only the holder of this physical GPU lock may reap its orphans.
                try:
                    reconcile(candidate.label)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    raise ProbeCleanupError("GPU_PROBE_CLEANUP: GPU slot still has orphan containers.") from exc
                capabilities = probe_runtime(image, label, "torch-gpu", gpu=candidate, require_limits=require_limits)
                stack.callback(slot.close)
                slot = None
                return "torch-gpu", replace(candidate, memory_mib=capabilities["memory_mib"]), capabilities
            except (OSError, ValueError, subprocess.SubprocessError):
                LOG.warning("A GPU slot is busy or failed its runtime probe")
            finally:
                if slot is not None:
                    slot.close()
        if profile == "torch-gpu" or device != "auto":
            raise ValueError("GPU_UNAVAILABLE: No compatible, unreserved CDI GPU passed the kernel probe.")
        profile = "torch-cpu"
        capabilities = probe_runtime(image, label, profile, require_limits=require_limits)
        return profile, None, {**capabilities, "gpu_fallback_reason": "GPU_NOT_AVAILABLE"}
    if profile == "torch-cpu":
        return profile, None, probe_runtime(image, label, profile, require_limits=require_limits)
    return profile, None, {}


class ImageHealth:
    """Coalesce dashboard polls into at most one daemon check every five seconds."""

    def __init__(self, image):
        self.image = image
        self.lock = threading.Lock()
        self.expires = 0.0
        self.ready = False

    def available(self):
        with self.lock:
            if time.monotonic() >= self.expires:
                try:
                    self.ready = (
                        docker(
                            "image",
                            "inspect",
                            "--format={{.Id}}",
                            "--",
                            self.image,
                            timeout=0.7,
                        )
                        == self.image
                    )
                except (OSError, subprocess.SubprocessError):
                    self.ready = False
                self.expires = time.monotonic() + 5
            return self.ready


class GpuHealth:
    """Run serialized kernel probes off the request path, only between jobs."""

    def __init__(self, server, probe_label, interval=15):
        self.server = server
        self.image = ImageHealth(server.image)
        self.probe_label = probe_label
        self.interval = interval
        self.ready = True  # select_profile just completed the startup kernel probe
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)

    def available(self):
        with self.lock:
            ready = self.ready
        return ready and self.image.available()

    def invalidate(self):
        with self.lock:
            self.ready = False
        self.wake.set()

    def check(self):
        if self.server.stopping.is_set() or not self.server.slot.acquire(blocking=False):
            return
        try:
            if self.server.stopping.is_set() or self.server.unavailable.is_set():
                return
            # Never start a new probe after an earlier probe failed to clean up.
            reconcile(self.probe_label)
            value = probe_runtime(self.server.image, self.probe_label, "torch-gpu",
                                  gpu=self.server.gpu, require_limits=self.server.require_limits)
            if value != self.server.capabilities:
                raise ValueError("WORKER_PROFILE_CHANGED")
            with self.lock:
                self.ready = True
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            with self.lock:
                self.ready = False
            LOG.warning("GPU kernel health check failed; no CPU fallback")
        finally:
            self.server.slot.release()

    def watch(self):
        while not self.stop.is_set():
            self.wake.wait(self.interval)
            self.wake.clear()
            if not self.stop.is_set():
                self.check()

    def close(self):
        self.stop.set()
        self.wake.set()
        # Docker create/start/cleanup have their own bounded timeouts. Keep the
        # GPU lock held until an in-flight probe has completed its cleanup.
        self.thread.join()


def create_args(
    image: str, label: str, kind: str, identifier: str, *, require_limits=False, profile: str = "tabular", gpu=None
):
    if profile not in wire.WORKER_PROFILES:
        raise ValueError("Unsupported worker profile")
    if kind not in wire.CPU_TASKS or not wire.valid_id(identifier):
        raise ValueError("Unsupported worker request")
    return [
        "create",
        "--interactive",
        "--label",
        label,
        "--label",
        "io.laila.run=" + identifier,
        *container_options(profile, gpu=gpu),
        *(["--env=NEUROSTUDIO_REQUIRE_LIMITS=1"] if require_limits else []),
        image,
        "-I",
        "-m",
        "neurostudio.isolated",
        kind,
        identifier,
    ]


def reconcile(label: str):
    # An interrupted docker create can succeed even if the CLI never returned an ID.
    ids = docker("ps", "-a", "-q", "--no-trunc", "--filter", "label=" + label)
    for identifier in ids.splitlines():
        if not CONTAINER_ID.fullmatch(identifier):
            raise ValueError("Invalid container ID")
        docker("rm", "-f", identifier)


def stop_worker(process, identifier):
    # A cancellation can arrive between docker create and docker start, or
    # just as the worker exits. Treat only those two races as expected.
    deadline = time.monotonic() + 5
    while process.poll() is None:
        try:
            docker("kill", identifier)
            return
        except subprocess.CalledProcessError:
            status = docker("inspect", "--format={{.State.Status}}", identifier)
            if status in {"exited", "dead"}:
                return
            if status != "created" or time.monotonic() >= deadline:
                raise
            try:
                process.wait(timeout=0.15)
            except subprocess.TimeoutExpired:
                pass


def supervise(server, connection, identifier, timeout):
    peer = select.poll()
    peer.register(connection, select.POLLRDHUP | select.POLLERR | select.POLLHUP)
    deadline = time.monotonic() + timeout
    reason = None
    process = subprocess.Popen(
        ["docker", "start", "-ai", identifier],
        stdin=connection,
        stdout=connection,
        stderr=subprocess.DEVNULL,
    )
    try:
        while process.poll() is None:
            if server.stopping.is_set():
                reason = "shutdown"
            elif time.monotonic() >= deadline:
                reason = "timeout"
            elif peer.poll(150):
                reason = "cancelled"
            if reason:
                stop_worker(process, identifier)
                break
        process.wait(timeout=8)
        result = docker(
            "inspect",
            "--format={{.State.ExitCode}} {{.State.OOMKilled}} {{.State.Running}}",
            identifier,
        )
        code, oom, running = result.split()
        if running != "false":
            raise RuntimeError("Docker client stopped before the job")
        if reason is None and getattr(server, "profile", "tabular") == "torch-gpu":
            reason = {78: "gpu_unavailable", 79: "gpu_memory"}.get(int(code))
            if reason == "gpu_unavailable":
                server.health.invalidate()
        return {
            "type": "exit",
            "code": int(code),
            "oom": oom == "true",
            "reason": reason,
        }
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=3)


def run_job(server, connection, header):
    kind, identifier, timeout = header["kind"], header["id"], header["timeout"]
    if type(timeout) is not int or not 1 <= timeout <= wire.TIME_LIMIT:
        raise ValueError("Invalid timeout")
    if getattr(server, "profile", "tabular") == "torch-gpu":
        timeout = min(timeout, 900)
    args = create_args(
        server.image,
        server.label,
        kind,
        identifier,
        require_limits=server.require_limits,
        profile=getattr(server, "profile", "tabular"),
        gpu=getattr(server, "gpu", None),
    )
    try:
        actual = docker(*args, timeout=45)
        if not CONTAINER_ID.fullmatch(actual):
            raise ValueError("Invalid Docker ID")
        return supervise(server, connection, actual, timeout)
    finally:
        try:
            reconcile(server.label)
        except (OSError, ValueError, subprocess.SubprocessError):
            # Refuse another job until this worker has been accounted for.
            server.unavailable.set()
            LOG.error("Worker cleanup pending")
            raise


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        connection = self.request
        try:
            connection.settimeout(5)
            with (
                connection.makefile("rb") as reader,
                connection.makefile("wb") as writer,
            ):
                header = wire.receive(reader, 1024)
                if (
                    header.get("v") != 1
                    or self.server.stopping.is_set()
                    or self.server.unavailable.is_set()
                    or not self.server.health.available()
                ):
                    wire.send(writer, {"error": "UNAVAILABLE"})
                    return
                if header.get("op") == "ping":
                    reply = {"v": 1, "ready": True}
                    if getattr(self.server, "profile", "tabular") != "tabular":
                        reply["profile"] = self.server.profile
                        reply.update(getattr(self.server, "capabilities", {}))
                    wire.send(writer, reply)
                    return
                if header.get("op") == "run" and (
                    header.get("profile", "tabular") != getattr(self.server, "profile", "tabular")
                    or getattr(self.server, "profile", "tabular") == "torch-gpu" and
                    header.get("backend") != self.server.capabilities.get("backend")
                ):
                    wire.send(writer, {"error": "WORKER_PROFILE_CHANGED"})
                    return
                if header.get("op") != "run" or not self.server.slot.acquire(
                    blocking=False
                ):
                    wire.send(writer, {"error": "BUSY"})
                    return
                try:
                    # A background GPU probe could have failed after the first
                    # availability check but before this slot was acquired.
                    if not self.server.health.available() or self.server.unavailable.is_set() or self.server.stopping.is_set():
                        wire.send(writer, {"error": "UNAVAILABLE"})
                        return
                    # No body is sent until this acknowledgement. Leave the data
                    # stream to docker start, never decode training files here.
                    connection.setblocking(True)
                    wire.send(writer, {"accepted": True})
                    outcome = run_job(self.server, connection, header)
                    wire.send(writer, outcome)
                finally:
                    self.server.slot.release()
        except (
            OSError,
            EOFError,
            KeyError,
            ValueError,
            TypeError,
            RuntimeError,
            subprocess.SubprocessError,
        ) as exc:
            LOG.warning("Worker request ended (%s)", type(exc).__name__)


def serve(path: Path, image: str, *, require_limits=False, profile: str = "tabular", gpu_device="auto",
          gpu_memory_mib=None, cdi_directories=(Path("/etc/cdi"), Path("/var/run/cdi")), gpu_health_seconds=15):
    import fcntl

    if profile not in (*wire.WORKER_PROFILES, "auto"):
        raise ValueError(f"Unsupported worker profile: {profile}")
    if not 5 <= gpu_health_seconds <= 300:
        raise ValueError("GPU_HEALTH_INTERVAL: Choose 5..300 seconds")

    class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        request_queue_size = 8
        timeout = 0.5

    if not path.is_absolute() or not path.parent.is_dir() or path.is_symlink():
        raise ValueError("Use an absolute socket path in a dedicated directory")
    info = path.parent.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise ValueError(
            "The socket directory must belong to the broker and not be writable by others"
        )
    label = (
        "io.laila.broker="
        + hashlib.sha256(str(path.resolve()).encode()).hexdigest()[:32]
    )
    with ExitStack() as stack, path.with_suffix(".lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        reconcile(label)
        probe_label = label.replace("io.laila.broker=", "io.laila.probe=")
        reconcile(probe_label)
        profile, gpu, capabilities = select_profile(stack, image, profile, path.parent, probe_label,
            device=gpu_device, memory_mib=gpu_memory_mib, cdi_directories=cdi_directories, require_limits=require_limits)
        if require_limits and profile == "tabular":
            verify_limits(image, profile=profile, gpu=gpu)
        if path.exists():
            if not stat.S_ISSOCK(path.stat().st_mode):
                raise ValueError("Refusing to replace a non-socket file")
            path.unlink()
        previous = os.umask(0o117)
        try:
            server = Server(str(path), Handler)
        finally:
            os.umask(previous)
        with server:
            server.stopping = threading.Event()
            server.unavailable = threading.Event()
            server.slot = threading.BoundedSemaphore(1)
            server.label = label
            server.image = image
            server.health = ImageHealth(image)
            server.require_limits = require_limits
            server.profile = profile
            server.gpu = gpu
            server.capabilities = capabilities
            if profile == "torch-gpu":
                server.health = GpuHealth(server, probe_label, gpu_health_seconds)
                server.health.thread.start()
                stack.callback(server.health.close)
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, lambda *_: server.stopping.set())
            LOG.info("%s broker ready on %s", profile, path)
            retry = 0.0
            try:
                while not server.stopping.is_set():
                    server.handle_request()
                    if server.unavailable.is_set() and time.monotonic() >= retry:
                        try:
                            reconcile(label)
                            server.unavailable.clear()
                        except (OSError, ValueError, subprocess.SubprocessError):
                            retry = time.monotonic() + 5
            finally:
                path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description="Neuro Studio isolated CPU/GPU broker for Linux"
    )
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument(
        "--image", required=True, help="Local worker image controlled by the operator"
    )
    parser.add_argument(
        "--require-limits",
        action="store_true",
        help="Require effective cgroup v2 limits at startup and for every job",
    )
    parser.add_argument(
        "--profile",
        default="tabular",
        choices=[*wire.WORKER_PROFILES, "auto"],
        help="Isolated container capability profile (default: tabular)",
    )
    parser.add_argument("--gpu-device", default="auto", help="Automatically select one compatible CDI device, or pin its fully qualified name")
    parser.add_argument("--gpu-memory-mib", type=int, help="Operator VRAM ceiling in MiB; default is 70%% of budgetable device memory")
    parser.add_argument("--gpu-health-seconds", type=int, default=15, help="Kernel health checks between jobs, 5..300 seconds")
    parser.add_argument("--cdi-dir", type=Path, action="append", help="Trusted CDI directory configured in Docker; repeat for multiple directories")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("The broker requires Linux")
    logging.basicConfig(level=logging.INFO)
    try:
        serve(
            args.socket,
            worker_image(args.image),
            require_limits=args.require_limits,
            profile=args.profile,
            gpu_device=args.gpu_device,
            gpu_memory_mib=args.gpu_memory_mib,
            gpu_health_seconds=args.gpu_health_seconds,
            cdi_directories=args.cdi_dir or (Path("/etc/cdi"), Path("/var/run/cdi")),
        )
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
