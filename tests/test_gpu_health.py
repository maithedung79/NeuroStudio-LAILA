"""Lifecycle contracts; no fake runtime is described as GPU hardware acceptance."""
import threading
from types import SimpleNamespace

import pytest

from neurostudio import broker
from neurostudio.gpu_worker import GpuDevice


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(broker, 'reconcile', lambda _: None)
    monkeypatch.setattr(broker.ImageHealth, 'available', lambda _: True)
    return SimpleNamespace(image='image', gpu=GpuDevice('intel.com/gpu=0',memory_mib=256),
                           require_limits=True, stopping=threading.Event(), unavailable=threading.Event(), slot=threading.BoundedSemaphore(1),
                           capabilities={'backend':'xpu','memory_mib':256,'torch_version':'fixture'})


def test_health_failure_and_recovery_keep_backend_and_budget(server, monkeypatch):
    health = broker.GpuHealth(server, 'probe')
    monkeypatch.setattr(broker, 'probe_runtime', lambda *a, **k: {'backend':'cpu'})
    health.check()
    assert not health.available()
    monkeypatch.setattr(broker, 'probe_runtime', lambda *a, **k: server.capabilities)
    health.check()
    assert health.available()


def test_probe_does_not_overlap_jobs_or_block_dashboard(server, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    def probe(*a, **k):
        entered.set()
        assert release.wait(2)
        return server.capabilities
    monkeypatch.setattr(broker, 'probe_runtime', probe)
    health = broker.GpuHealth(server, 'probe')
    server.slot.acquire()
    health.check()
    assert not entered.is_set()
    server.slot.release()
    worker = threading.Thread(target=health.check)
    worker.start()
    try:
        assert entered.wait(2)
        assert health.available()  # cached result; no wait on the kernel probe
        assert not server.slot.acquire(blocking=False)
    finally:
        release.set()
        worker.join(3)
    assert server.slot.acquire(blocking=False)


def test_failed_cleanup_never_starts_another_probe(server, monkeypatch):
    health = broker.GpuHealth(server, 'probe')
    calls=[]
    monkeypatch.setattr(broker, 'probe_runtime', lambda *a, **k: calls.append(True))
    def fail(label):
        raise OSError('cleanup pending')
    monkeypatch.setattr(broker, 'reconcile', fail)
    health.check()
    assert not calls and not health.available()


def test_invalidation_wakes_monitor_and_close_waits_for_cleanup(server, monkeypatch):
    done=threading.Event()
    monkeypatch.setattr(broker, 'probe_runtime', lambda *a, **k: (done.set() or server.capabilities))
    health=broker.GpuHealth(server, 'probe', interval=60)
    health.thread.start()
    try:
        health.invalidate()
        assert done.wait(2)
    finally:
        health.close()
    assert not health.thread.is_alive()


def test_failed_probe_between_health_check_and_ack_is_not_accepted(server,monkeypatch):
    import socket
    from neurostudio import transport
    values=iter([True,False])
    server.profile='torch-gpu'
    server.unavailable=threading.Event()
    server.health=SimpleNamespace(available=lambda: next(values))
    calls=[]
    monkeypatch.setattr(broker,'run_job',lambda *a:calls.append(True))
    peer,request=socket.socketpair()
    with peer,request,peer.makefile('rb') as reader,peer.makefile('wb') as writer:
        transport.send(writer,{'v':1,'op':'run','profile':'torch-gpu','backend':'xpu'})
        broker.Handler(request,None,server)
        assert transport.receive(reader)=={'error':'UNAVAILABLE'}
        assert not calls and server.slot.acquire(blocking=False)


def test_pending_job_cleanup_also_blocks_health_probe(server,monkeypatch):
    server.unavailable.set()
    calls=[]
    monkeypatch.setattr(broker,'probe_runtime',lambda *a,**k:calls.append(True))
    broker.GpuHealth(server,'probe').check()
    assert not calls
    assert server.slot.acquire(blocking=False)
