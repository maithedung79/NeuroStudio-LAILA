"""Report failures must never become a hardware acceptance pass."""
import importlib.util
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('gpu_runner',ROOT/'tests/ops/gpu_acceptance.py')
runner=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


@pytest.mark.parametrize('tests,failures,errors,skipped,passed', [
    (6,0,0,0,True),(5,0,0,0,False),(6,1,0,0,False),(6,0,1,0,False),(6,0,0,1,False),
])
def test_report_requires_all_hardware_cases_without_skips(tmp_path,tests,failures,errors,skipped,passed):
    path=tmp_path/'junit.xml'
    path.write_text(f'<testsuites><testsuite tests="{tests}" failures="{failures}" errors="{errors}" skipped="{skipped}"/></testsuites>')
    counts,result=runner.summarize(path)
    assert result is passed and counts['tests']==tests


def test_real_fixture_csv_and_training_spec_run_on_cpu_only_as_a_helper_check(tmp_path):
    # Reuse the real hardware fixture preparation, but never issue an acceptance report.
    from test_gpu_acceptance import dataset, spec
    from test_account_workspace import account
    from neurostudio.api import create_app
    from neurostudio.engine.portable import train
    from neurostudio.util import read_json
    pytest.importorskip('torch')
    app=create_app(tmp_path/'data',accounts=True,start_worker=False)
    with account(app,'helper_cpu') as client:
        owner=app.state.store.for_owner(client.headers['X-Neuro-Account'])
        data=dataset(owner,0)
        task=spec(data)
        task['project']['training']['device']='cpu'
        out=tmp_path/'cpu-run'
        train(task['project'],data,out)
        manifest=read_json(out/'manifest.json')
        assert manifest['completed'] and manifest['accelerator_backend']=='cpu'
        assert spec(data,epochs=10000)['project']['training']['patience']==1000


def test_cleanup_is_limited_to_journaled_broker_labels(tmp_path,monkeypatch):
    import json
    import psutil
    from neurostudio import broker
    label='io.laila.broker='+'a'*32
    (tmp_path/'resources.jsonl').write_text(json.dumps({'pid':123,'created':0,'label':label})+'\n')
    def gone(pid):
        raise psutil.NoSuchProcess(pid)
    monkeypatch.setattr(psutil,'Process',gone)
    calls=[]
    monkeypatch.setattr(broker,'reconcile',calls.append)
    monkeypatch.setattr(broker,'docker',lambda *a:'')
    runner.cleanup(tmp_path)
    assert set(calls)=={label,label.replace('broker','probe')}
    (tmp_path/'resources.jsonl').write_text(json.dumps({'pid':123,'created':0,'label':'io.laila.gpu-slot=shared'})+'\n')
    with pytest.raises(ValueError,match='journal'):
        runner.cleanup(tmp_path)


def test_manual_gpu_workflow_never_runs_pull_request_code():
    import yaml
    workflow=yaml.safe_load((ROOT/'.github/workflows/gpu-acceptance.yml').read_text())
    events=workflow.get('on',workflow.get(True))
    assert set(events)=={'workflow_dispatch'}
    job=workflow['jobs']['acceptance']
    assert "refs/heads/main" in job['if']
    assert job['environment']=='gpu-acceptance'
    assert job['runs-on']==['self-hosted','linux','x64','neurostudio-gpu']
    commands=[step.get('run','') for step in job['steps']]
    verify=next(i for i,c in enumerate(commands) if 'merge-base --is-ancestor' in c)
    build=next(i for i,c in enumerate(commands) if 'packaging/worker/build.py' in c)
    assert verify<build


@pytest.mark.parametrize('endpoint,options,expected', [
    ('unix:///var/run/docker.sock','["name=seccomp"]',True),
    ('unix:///run/user/1000/docker.sock','["name=rootless"]',False),
    ('ssh://gpu-host','[]',False),
])
def test_acceptance_pid_observation_refuses_remote_or_rootless(monkeypatch,endpoint,options,expected):
    import json
    monkeypatch.setenv('DOCKER_CONTEXT','operator-context')
    monkeypatch.setenv('DOCKER_HOST','unix:///ignored.sock')
    def query(command,**kwargs):
        if 'inspect' in command:
            return json.dumps([{'Endpoints':{'docker':{'Host':endpoint}}}])
        return options
    monkeypatch.setattr(runner.subprocess,'check_output',query)
    if expected:
        runner.local_docker()
    else:
        with pytest.raises(ValueError):
            runner.local_docker()
