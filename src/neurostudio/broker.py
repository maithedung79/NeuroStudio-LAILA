"""Separate Linux service. Only this process can contact Docker.

The web service has access to one Unix socket. Neither a host path, a command,
nor an image name can be specified by the client. Docker receives data over
stdin/stdout and the job container has no host mounts or external network.
"""

from __future__ import annotations

import argparse
import hashlib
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

LOG = logging.getLogger("neurostudio.broker")
CONTAINER_ID = re.compile("[0-9a-f]{64}")


def docker(*args, timeout=15):
    return subprocess.check_output(
        ["docker", *args],
        text=True,
        timeout=timeout,
        stderr=subprocess.DEVNULL,
    ).strip()


def container_options(profile: str = "tabular"):
    if profile not in wire.WORKER_PROFILES:
        raise ValueError(f"Unsupported worker profile: {profile}")
    mem = "4g" if profile == "torch-cpu" else "2g"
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
    ]
    if profile == "torch-cpu":
        opts.extend(
            [
                "--env=HF_HUB_OFFLINE=1",
                "--env=TRANSFORMERS_OFFLINE=1",
                "--env=TORCH_NUM_THREADS=2",
                "--env=OMP_NUM_THREADS=2",
            ]
        )
    opts.append("--entrypoint=python")
    return opts


def verify_limits(image: str, profile: str = "tabular"):
    """Run an empty probe with the same resource options as a real job."""
    try:
        result = docker(
            "run",
            "--rm",
            *container_options(profile),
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


def create_args(
    image: str, label: str, kind: str, identifier: str, *, require_limits=False, profile: str = "tabular"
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
        *container_options(profile),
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
    args = create_args(
        server.image,
        server.label,
        kind,
        identifier,
        require_limits=server.require_limits,
        profile=getattr(server, "profile", "tabular"),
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
                    wire.send(writer, reply)
                    return
                if header.get("op") != "run" or not self.server.slot.acquire(
                    blocking=False
                ):
                    wire.send(writer, {"error": "BUSY"})
                    return
                try:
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


def serve(path: Path, image: str, *, require_limits=False, profile: str = "tabular"):
    import fcntl

    if profile not in wire.WORKER_PROFILES:
        raise ValueError(f"Unsupported worker profile: {profile}")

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
    with path.with_suffix(".lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        reconcile(label)
        if require_limits:
            verify_limits(image, profile=profile)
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
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, lambda *_: server.stopping.set())
            LOG.info("CPU broker ready on %s", path)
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
        description="Neuro Studio isolated CPU broker for Linux"
    )
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument(
        "--image", required=True, help="Local CPU image controlled by the operator"
    )
    parser.add_argument(
        "--require-limits",
        action="store_true",
        help="Require effective cgroup v2 limits at startup and for every job",
    )
    parser.add_argument(
        "--profile",
        default="tabular",
        choices=list(wire.WORKER_PROFILES),
        help="Isolated container capability profile (default: tabular)",
    )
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
        )
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
