"""CPU transport, isolation policy and service lifecycle."""

import io
import os
import socket
import subprocess
import time

import pytest

from neurostudio import broker, broker_client, transport
from neurostudio.api import create_app
from neurostudio.docker_worker import validate_task
from neurostudio.storage import Store
from neurostudio.supervisor import Supervisor


def test_job_command_has_no_host_mounts_or_external_network():
    command = broker.create_args("pinned", "managed", "train", "b" * 32)
    assert {
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--user=65532:65532",
        "--security-opt=no-new-privileges",
        "--memory=2g",
        "--memory-swap=2g",
        "--cpus=2",
        "--pids-limit=128",
        "--pull=never",
        "--log-driver=none",
    } <= set(command)
    assert not any(
        "bind" in arg or "mount" in arg or "volume" in arg or ".sock" in arg
        for arg in command
    )
    assert any(
        arg.startswith("--tmpfs=/work:") and "nr_inodes=" in arg for arg in command
    )
    assert command[-5:] == ["-I", "-m", "neurostudio.isolated", "train", "b" * 32]
    for kind, identifier in [("backup", "a" * 32), ("train", "invalid")]:
        with pytest.raises(ValueError):
            broker.create_args("pinned", "managed", kind, identifier)


def test_worker_rechecks_settings_of_all_candidates():
    with pytest.raises(ValueError):
        validate_task(
            "study", {"candidates": [{"training": {"metric_code": "disabled"}}]}
        )


@pytest.mark.parametrize("limit", [1, 2**32 - 1])
def test_bounded_metadata(limit):
    with pytest.raises((ValueError, EOFError)):
        transport.receive(io.BytesIO(limit.to_bytes(4, "big")), 1024)


def test_binary_transfer_preserves_bytes_and_restricts_names(tmp_path):
    source = tmp_path / "data.csv"
    source.write_bytes(b"feature,target\n1,1\n2,0\n")
    wire = io.BytesIO()
    transport.send_files(wire, {"source.csv": source})
    for allowed, budget in [(set(), 1024), ({"source.csv"}, 4)]:
        wire.seek(0)
        with pytest.raises(ValueError, match="FILE_REJECTED"):
            transport.receive_files(wire, tmp_path, allowed, budget=budget)
    wire.seek(0)
    assert transport.receive_files(wire, tmp_path, transport.INPUT_FILES) == {
        "source.csv"
    }
    assert (tmp_path / "source.csv").read_bytes() == source.read_bytes()
    with pytest.raises(EOFError):
        transport.copy_exact(io.BytesIO(b"1"), io.BytesIO(), 2)


def test_socket_is_exclusive_and_account_only(tmp_path):
    with pytest.raises(ValueError):
        create_app(tmp_path, worker_socket=tmp_path / "worker.sock")
    with pytest.raises(ValueError):
        Supervisor(Store(tmp_path), worker_image="cpu", worker_socket=tmp_path / "one")
    with pytest.raises(ValueError):
        Supervisor(Store(tmp_path), worker_socket="relative.sock")


@pytest.mark.skipif(not hasattr(socket, "AF_UNIX"), reason="Unix sockets")
def test_unavailable_worker_never_falls_back_to_local_engine(tmp_path, monkeypatch):
    from neurostudio.auth.repository import SQLiteUserRepository

    store = Store(tmp_path)
    owner = SQLiteUserRepository(tmp_path / "studio.db").create_user(
        username="alice",
        password_hash="test",
        display_name="Alice",
        email="alice@example.org",
    )
    space = store.for_owner(owner.id)
    path = tmp_path / "offline.sock"
    assert not broker_client.available(path)
    remote = Supervisor(store, worker_socket=path)
    calls = []
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: calls.append(a))
    for executor in (remote, Supervisor(store)):
        job = remote.submit(space, "profile", {"dataset": space.dataset("iris")})
        remote.ready(job["id"])
        executor.start()
        try:
            end = time.monotonic() + 5
            while space.job(job["id"])["state"] != "FAILED":
                assert time.monotonic() < end
                time.sleep(0.1)
        finally:
            executor.close()
        assert not calls
    assert "--worker-socket" in space.job(job["id"])["error"]


@pytest.mark.skipif(
    not os.environ.get("NEUROSTUDIO_TEST_BROKER"), reason="Needs a Linux broker"
)
def test_cancellation_over_separate_broker(tmp_path):
    from neurostudio.auth.repository import SQLiteUserRepository

    store = Store(tmp_path)
    owner = SQLiteUserRepository(tmp_path / "studio.db").create_user(
        username="alice",
        password_hash="test",
        display_name="Alice",
        email="alice@example.org",
    )
    space = store.for_owner(owner.id)
    remote = Supervisor(store, worker_socket=os.environ["NEUROSTUDIO_TEST_BROKER"])
    job = remote.submit(space, "profile", {"dataset": space.dataset("iris")})
    remote.ready(job["id"])
    remote.start()
    try:
        deadline = time.monotonic() + 60
        while space.job(job["id"])["state"] == "QUEUED":
            assert time.monotonic() < deadline
            time.sleep(0.05)
        remote.cancel(space, job["id"])
        while space.job(job["id"])["state"] != "CANCELLED":
            assert time.monotonic() < deadline
            time.sleep(0.1)
        assert space.queue_usage()["active"] == 0
    finally:
        remote.close()


@pytest.mark.parametrize(
    "status,attempts", [("created", 2), ("exited", 1), ("running", 1)]
)
def test_cancel_during_start_or_exit(monkeypatch, status, attempts):
    worker = "d" * 64
    kills = []

    def docker(action, *args):
        assert args[-1] == worker
        if action == "inspect":
            return status
        assert action == "kill"
        kills.append(worker)
        if len(kills) == 1:
            raise subprocess.CalledProcessError(1, "docker")

    class Starting:
        def poll(self):
            return None

        def wait(self, timeout):
            raise subprocess.TimeoutExpired("docker", timeout)

    monkeypatch.setattr(broker, "docker", docker)
    if status == "running":
        with pytest.raises(subprocess.CalledProcessError):
            broker.stop_worker(Starting(), worker)
    else:
        broker.stop_worker(Starting(), worker)
    assert len(kills) == attempts
