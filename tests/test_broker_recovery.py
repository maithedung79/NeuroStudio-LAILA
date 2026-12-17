"""Broker outage rehearsal using only our own throw-away socket and containers."""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

import pytest

from neurostudio import broker, broker_client, transport

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or not os.environ.get("NEUROSTUDIO_TEST_WORKER_IMAGE"),
    reason="Needs a disposable Linux CPU worker image",
)


def wait_until(condition, timeout):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() >= deadline:
            raise TimeoutError("Test broker did not reach the expected state")
        time.sleep(0.2)


@contextmanager
def service(path, *, image=None, profile="tabular"):
    env = {k: v for k, v in os.environ.items() if not k.startswith("NEUROSTUDIO_")}
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-m",
            "neurostudio.broker",
            "--socket",
            str(path),
            "--image",
            image or os.environ["NEUROSTUDIO_TEST_WORKER_IMAGE"],
            "--profile", profile,
        ],
        env=env,
    )
    try:

        def ready():
            assert child.poll() is None
            return broker_client.available(path)

        wait_until(ready, 45)
        yield child
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=45)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)
                raise


@contextmanager
def waiting_job(path, timeout):
    # The worker blocks waiting for synthetic input. No data or model is sent.
    with broker_client.connect(path, timeout=90) as (_, reader, writer):
        transport.send(
            writer,
            {
                "v": 1,
                "op": "run",
                "id": uuid4().hex,
                "kind": "profile",
                "timeout": timeout,
            },
        )
        assert transport.receive(reader, 1024) == {"accepted": True}
        yield reader


def test_timeout_recovery_after_abrupt_exit_and_clean_stop():
    # Short paths work with the Linux Unix socket length limit.
    with TemporaryDirectory(prefix="laila-test-") as tmp:
        path = Path(tmp) / "broker.sock"
        label = (
            "io.laila.broker="
            + hashlib.sha256(str(path.resolve()).encode()).hexdigest()[:32]
        )

        def containers(*options):
            return broker.docker("ps", "-q", *options, "--filter", "label=" + label)

        try:
            with service(path) as child:
                with waiting_job(path, 3) as response:
                    outcome = transport.receive(response, 1024)
                    assert outcome["type"] == "exit" and outcome["reason"] == "timeout"
                    assert not containers("-a")
                assert broker_client.available(path)
                with waiting_job(path, 90):
                    wait_until(containers, 60)
                    # Stop just the test broker. Simulate a supervisor restart
                    # while its worker is still attached to the client.
                    child.kill()
                    child.wait(timeout=5)
                    assert not broker_client.available(path)
                    with service(path) as restarted:
                        assert not containers("-a")
                        with waiting_job(path, 90) as response:
                            wait_until(containers, 60)
                            restarted.terminate()
                            outcome = transport.receive(response, 1024)
                            assert outcome["reason"] == "shutdown"
                            assert restarted.wait(timeout=20) == 0
                            assert not containers("-a")
            assert not path.exists()
        finally:
            # This UUID-scoped label can only belong to this fixture.
            broker.reconcile(label)
