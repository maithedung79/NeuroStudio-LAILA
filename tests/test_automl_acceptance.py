"""Acceptance of real AutoML process termination and paginated recovery (#143)."""

from copy import deepcopy
import subprocess
import sys
import time

from fastapi.testclient import TestClient
import psutil
import pytest

from neurostudio.api import create_app
from neurostudio.automl import PlanInput, make_plan
from neurostudio.storage import Store
from neurostudio.supervisor import Supervisor
from neurostudio.util import atomic_json, read_json
from test_automl_execution import prepare


# Execute the real worker and real first candidate, then block a subsequent fit
# with a real descendant process. No parent-side fake process/clock is used.
BLOCKED_WORKER = r'''
import os, pathlib, runpy, subprocess, sys, time
from neurostudio.engine import automl as engine
root = pathlib.Path(sys.argv[1])
original = engine.sklearn_model
calls = 0
def make_model(*args):
    global calls
    calls += 1
    model = original(*args)
    if calls > 3:
        def blocked(*args, **kwargs):
            child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])
            (root/'blocked.json').write_text(__import__('json').dumps({'pid': os.getpid(), 'child': child.pid}))
            time.sleep(120)
        model.fit = blocked
    return model
engine.sklearn_model = make_model
sys.argv = ['neurostudio.worker', str(root)]
runpy.run_module('neurostudio.worker', run_name='__main__')
'''


def until(read, accept, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = read()
        if accept(value):
            return value
        time.sleep(.05)
    raise AssertionError(f'Timed out waiting for acceptance condition: {value}')


def task_and_job(tmp_path):
    store, intent, task = prepare(tmp_path)
    intent = PlanInput(**{**intent.model_dump(), 'budget_seconds': 10})
    task['plan'] = make_plan(store, tmp_path/'runs', intent)
    task['timeout_seconds'] = 13  # Same budget + 3 as the public submit route.
    supervisor = Supervisor(store)
    job = supervisor.submit(store, 'automl', task, task['plan']['project_id'], intent.source_run)
    supervisor.ready(job['id'])
    return store, supervisor, job


def dead(pid):
    try:
        return not psutil.Process(pid).is_running() or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


@pytest.mark.parametrize('termination', ['timeout', 'cancel', 'shutdown'])
def test_blocked_fit_is_bounded_preserves_partial_report_and_reaps_children(tmp_path, monkeypatch, termination):
    from neurostudio import supervisor as module

    store, supervisor, job = task_and_job(tmp_path)
    original = module.subprocess.Popen

    def launch(command, **kwargs):
        if isinstance(command, list) and command[1:3] == ['-m', 'neurostudio.worker']:
            command = [sys.executable, '-c', BLOCKED_WORKER, command[-1]]
        return original(command, **kwargs)

    monkeypatch.setattr(module.subprocess, 'Popen', launch)
    out = tmp_path/'runs'/job['id']
    before = deepcopy(store.project(job['project_id']))
    started = time.monotonic()
    supervisor.start()
    try:
        ids = until(lambda: read_json(out/'blocked.json'), bool)
        partial = read_json(out/'result.json')
        assert partial['completed_folds'] == 3 and partial['best']['state'] == 'COMPLETED'
        if termination == 'cancel':
            supervisor.cancel(store, job['id'])
        elif termination == 'shutdown':
            supervisor.close()
        state = {'timeout': 'FAILED', 'cancel': 'CANCELLED', 'shutdown': 'INTERRUPTED'}[termination]
        result = until(lambda: store.job(job['id']), lambda item: item['state'] == state, 25)
        assert time.monotonic() - started < 25
        until(lambda: all(dead(pid) for pid in ids.values()), bool, 5)
        report = read_json(out/'result.json')
        assert report['reason'] == {'timeout': 'BUDGET_EXHAUSTED', 'cancel': 'CANCELLED', 'shutdown': 'INTERRUPTED'}[termination]
        assert report['candidates'][0] == partial['candidates'][0]
        assert report['candidates'][1]['state'] == 'PARTIAL'
        assert report['best'] == partial['best']
        assert report['completed_folds'] == 3
        assert store.project(job['project_id']) == before
        if termination == 'timeout':
            assert 'TIMEOUT' in result['error']
    finally:
        supervisor.close()


def test_restart_recovers_partial_report_and_finds_old_sessions_after_205_jobs(tmp_path):
    store, staged, job = task_and_job(tmp_path)
    out = tmp_path/'runs'/job['id']
    process = subprocess.Popen([sys.executable, '-c', BLOCKED_WORKER, str(out)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    recovered = Supervisor(store)
    try:
        ids = until(lambda: read_json(out/'blocked.json'), bool)
        store.state(job['id'], 'RUNNING')
        atomic_json(out/'process.json', {'pid': process.pid, 'created': psutil.Process(process.pid).create_time()})
        partial = read_json(out/'result.json')
        recovered.start()
        until(lambda: store.job(job['id']), lambda item: item['state'] == 'INTERRUPTED')
        process.wait(timeout=5)
        until(lambda: all(dead(pid) for pid in ids.values()), bool, 5)
        report = read_json(out/'result.json')
        assert report['reason'] == 'INTERRUPTED'
        assert report['best'] == partial['best'] and report['completed_folds'] == 3
    finally:
        recovered.close()
        if process.poll() is None:
            process.kill()
            process.wait()
    second = staged.submit(store, 'automl', job['spec'], job['project_id'], job['parent_id'])
    store.state(second['id'], 'CANCELLED')
    for _ in range(205):
        item = store.enqueue('inference', {}, project_id=job['project_id'])
        store.state(item['id'], 'COMPLETED')
    old_report = (out/'result.json').read_bytes()
    with TestClient(create_app(tmp_path, start_worker=False), base_url='http://localhost') as client:
        client.get('/api/v1/session')
        assert job['id'] not in {item['id'] for item in client.get('/api/v1/runs').json()}
        history = client.get('/api/v1/runs/history?kind=automl&limit=20').json()
        assert {item['id'] for item in history['items']} == {job['id'], second['id']}
        assert history['total'] == 2
        actual = client.get('/api/v1/runs/'+job['id']).json()
        assert actual['result'] == report and actual['state'] == 'INTERRUPTED'
        assert (out/'result.json').read_bytes() == old_report
    assert len(Store(tmp_path).projects()) == 1
