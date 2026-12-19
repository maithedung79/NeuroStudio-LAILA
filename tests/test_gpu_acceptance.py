"""Opt-in real hardware tests. Only tests/ops/gpu_acceptance.py may claim acceptance."""
from contextlib import contextmanager
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from uuid import uuid4

import psutil
import pytest

from neurostudio import broker, broker_client
from neurostudio.api import create_app
from neurostudio.build_info import get_build_info
from neurostudio.core.schema import Project
from neurostudio.core.templates import template
from neurostudio.core.validation import resolve
from neurostudio.gpu_worker import discover
from neurostudio.hardware import hardware_inventory
from neurostudio.util import atomic_json, file_hash, read_json
from test_account_workspace import account, API, create

pytestmark=pytest.mark.skipif(os.environ.get('NEUROSTUDIO_GPU_ACCEPTANCE')!='1',reason='Opt-in dedicated GPU host only')


def until(predicate, timeout=180):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        value=predicate()
        if value:
            return value
        time.sleep(.2)
    raise TimeoutError('GPU acceptance operation did not finish')


class Rig:
    def __init__(self, folder):
        self.folder=folder
        self.path=folder/'worker.sock'
        self.image=os.environ['NEUROSTUDIO_ACCEPTANCE_IMAGE']
        self.backend=os.environ['NEUROSTUDIO_ACCEPTANCE_BACKEND']
        self.selector=os.environ['NEUROSTUDIO_ACCEPTANCE_DEVICE']
        self.memory=int(os.environ['NEUROSTUDIO_ACCEPTANCE_MEMORY'])
        self.directories=json.loads(os.environ['NEUROSTUDIO_ACCEPTANCE_CDI'])
        choices=[d for d in discover(self.directories) if self.selector==d.selector or self.selector in d.aliases]
        assert len(choices)==1, 'Pin exactly one installed CDI GPU device'
        self.gpu=replace(choices[0],memory_mib=self.memory)
        self.label='io.laila.broker='+hashlib.sha256(str(self.path.resolve()).encode()).hexdigest()[:32]
        self.proc=None
        self.log=None
        self.pids=[]

    def start(self):
        command=[sys.executable,'-I','-m','neurostudio.broker','--socket',str(self.path),
                 '--image',self.image,'--profile','torch-gpu','--gpu-device',self.selector,
                 '--gpu-memory-mib',str(self.memory),'--gpu-health-seconds','300','--require-limits']
        for directory in self.directories:
            command+=['--cdi-dir',directory]
        self.log=(self.folder/'broker.log').open('ab')
        self.proc=subprocess.Popen(command,stdout=self.log,stderr=subprocess.STDOUT)
        journal=Path(os.environ['NEUROSTUDIO_ACCEPTANCE_REPORT'])/'resources.jsonl'
        with journal.open('a') as stream:
            stream.write(json.dumps({'label':self.label,'pid':self.proc.pid,
                                     'created':psutil.Process(self.proc.pid).create_time()})+'\n')
        def ready():
            assert self.proc.poll() is None, (self.folder/'broker.log').read_text()[-4000:]
            return broker_client.capabilities(self.path)
        caps=until(ready)
        assert caps['profile']=='torch-gpu' and caps['backend']==self.backend
        assert caps['memory_mib']==self.memory, caps
        return caps

    def stop(self, *, crash=False):
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGKILL if crash else signal.SIGTERM)
            self.proc.wait(timeout=200)
        if self.log:
            self.log.close()

    def containers(self):
        return broker.docker('ps','-a','-q','--no-trunc','--filter','label='+self.label).splitlines()

    def observe(self):
        for identifier in self.containers():
            pid=int(broker.docker('inspect','--format={{.State.Pid}}',identifier))
            if pid:
                process=psutil.Process(pid)
                self.pids += [(p.pid,p.create_time()) for p in [process,*process.children(recursive=True)]]
        assert self.pids, 'Must observe actual worker host PIDs'

    def assert_clean(self):
        assert not self.containers()
        for pid,created in self.pids:
            def ended():
                try:
                    process=psutil.Process(pid)
                    return process.create_time()!=created or process.status() in {psutil.STATUS_ZOMBIE,psutil.STATUS_DEAD}
                except psutil.NoSuchProcess:
                    return True
            until(ended,timeout=10)

@pytest.fixture
def rig(tmp_path):
    # The caller's work/TMPDIR may be long; the socket must fit AF_UNIX.
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(prefix='laila-gpu-') as short:
        value=Rig(Path(short))
        try:
            value.start()
            yield value
        finally:
            value.stop()
            broker.reconcile(value.label)
            broker.reconcile(value.label.replace('io.laila.broker=','io.laila.probe='))
            value.assert_clean()


def test_gpu_kernel_build_and_strict_limits(rig):
    value=broker.docker('run','--rm',*broker.container_options('torch-gpu',gpu=rig.gpu),
                        '--env=NEUROSTUDIO_REQUIRE_LIMITS=1',rig.image,'-I','-m','neurostudio.gpu_worker','--details',timeout=150)
    result=json.loads(value)
    assert result['backend']==rig.backend and result['devices'][0]['backend']==rig.backend
    assert result['build']['content_sha256']==get_build_info()['content_sha256'], 'Rebuild stale worker image'
    evidence={'runtime':result,'host_inventory':hardware_inventory(),'kernel':os.uname().release}
    atomic_json(Path(os.environ['NEUROSTUDIO_ACCEPTANCE_REPORT'])/'hardware.json',evidence)


def dataset(owner, offset, rows=120):
    key=uuid4().hex
    folder=owner.root/'datasets'/key
    folder.mkdir(parents=True)
    path=folder/'source.csv'
    path.write_text('f0,f1,f2,f3,target\n'+''.join(f'{i+offset},{i%7},{i%11},{i%5},{i%3}\n' for i in range(rows)))
    value=dict(id=key,kind='csv',name='synthetic-private',path=str(path),hash=file_hash(path),rows=rows)
    owner.save_dataset(key,value)
    return value


def spec(data, epochs=2):
    project=template('iris_mlp').model_dump()
    project['data']['dataset_id']=data['id']
    project['training'].update(device='auto',epochs=epochs,batch_size=1 if epochs>2 else 16,patience=1000)
    return dict(project=resolve(Project.model_validate(project)),dataset=data)


def execute(rig, store, owner, job):
    out=store.root/'runs'/job['id']
    out.mkdir(parents=True,exist_ok=True)
    assert store.claim(job['id'])
    started=time.monotonic()
    deadline=started+180
    while True:
        state,error=broker_client.execute(rig.path,owner,job,threading.Event(),profile='torch-gpu',expected_backend=rig.backend)
        if state!='QUEUED':
            break
        assert time.monotonic()<deadline
        time.sleep(.2)
    owner.state(job['id'],state,error,compute_seconds=time.monotonic()-started)
    return state,error


def test_two_accounts_private_csv_real_gpu_training(rig,tmp_path):
    app=create_app(tmp_path/'data',accounts=True,start_worker=False)
    store=app.state.store
    with account(app,'alice_gpu') as alice, account(app,'bob_gpu') as bob:
        owners=[store.for_owner(c.headers['X-Neuro-Account']) for c in (alice,bob)]
        data=[dataset(owners[i],i*1000) for i in range(2)]
        assert data[0]['hash']!=data[1]['hash']
        for i,owner in enumerate(owners):
            job=owner.enqueue('train',spec(data[i]),resource='gpu')
            with pytest.raises(ValueError,match='WORKER_ACCOUNT'):
                broker_client.prepare(owners[1-i],job,profile='torch-gpu')
            state,error=execute(rig,store,owner,job)
            assert state=='COMPLETED', error
            out=store.root/'runs'/job['id']
            manifest=read_json(out/'manifest.json')
            assert manifest['accelerator_backend']==rig.backend
            assert manifest['effective_device']==('xpu:0' if rig.backend=='xpu' else 'cuda:0')
            assert (out/'model.safetensors').stat().st_size>0 and not (out/'pipeline.joblib').exists()
            assert not any(j['id']==job['id'] for j in owners[1-i].jobs())
            assert owner.compute_usage(resource='gpu')['used_seconds']>0
            assert (bob if i==0 else alice).get(API+'/runs/'+job['id']).status_code==403
            assert broker_client.capabilities(rig.path)['backend']==rig.backend


@contextmanager
def running_job(rig,tmp_path,timeout=180):
    app=create_app(tmp_path/uuid4().hex,accounts=True,start_worker=False)
    with account(app,'lifecycle_gpu') as client:
        store=app.state.store
        owner=store.for_owner(client.headers['X-Neuro-Account'])
        task=spec(dataset(owner,0,rows=10000),epochs=10000)
        task['project']['training']['timeout_seconds']=timeout
        job=owner.enqueue('train',task,resource='gpu')
        out=store.root/'runs'/job['id']
        results=[]
        def run():
            try:
                results.append(execute(rig,store,owner,job))
            except Exception as error:
                results.append(error)
        thread=threading.Thread(target=run,daemon=True)
        thread.start()
        def gpu_running():
            assert not results, results
            path=out/'events.jsonl'
            if not path.exists():
                return False
            events=[json.loads(line) for line in path.read_text().splitlines() if line.endswith('}')]
            return any(e['type']=='device' and e['data'].get('accelerator_backend')==rig.backend for e in events)
        try:
            until(gpu_running,timeout=120)
            rig.observe()  # Kernel forward/backward and device event happened before teardown.
            yield owner,job,thread,results
        finally:
            if thread.is_alive():
                owner.worker_progress(job['id'],'CANCEL_REQUESTED')
            thread.join(timeout=200)
            assert not thread.is_alive(), 'GPU job did not stop'


def test_gpu_timeout_and_cancel_teardown(rig,tmp_path):
    with running_job(rig,tmp_path,timeout=60) as (_,job,thread,results):
        thread.join(timeout=120)
        assert results==[('FAILED','WORKER_TIMEOUT')], results
    rig.assert_clean()
    with running_job(rig,tmp_path) as (owner,job,thread,results):
        owner.worker_progress(job['id'],'CANCEL_REQUESTED')
        thread.join(timeout=120)
        assert results==[('CANCELLED',None)], results
    rig.assert_clean()


def test_gpu_restart_reclaims_orphan_contexts(rig,tmp_path):
    with running_job(rig,tmp_path) as (_,job,thread,results):
        rig.stop(crash=True)
        assert rig.containers()
        thread.join(timeout=120)
        assert results and isinstance(results[0],Exception), results
        rig.start()
        rig.assert_clean()
    with running_job(rig,tmp_path) as (_,job,thread,results):
        rig.proc.terminate()
        thread.join(timeout=120)
        assert results==[('INTERRUPTED','WORKER_STOPPED')], results
        rig.proc.wait(timeout=200)
    rig.assert_clean()


def test_gpu_budget_exit_is_observed_without_host_oom(rig):
    # Bounded retained allocations: at most 512 MiB, inside 4 GiB cgroup RAM.
    # CUDA/HIP allocator caps and XPU watchdog are observations, not partitions.
    program='''
import os, time, torch
from neurostudio.engine import accelerators as a
from neurostudio.worker_limits import enforced
assert enforced()
d,_=a.choose_device("auto",strict=True)
a.start_watchdog()
blocks=[]
try:
    for _ in range(512):
        blocks.append(torch.ones(256*1024, device=d))
        a.synchronize(d)
        time.sleep(.01)
except torch.OutOfMemoryError:
    os._exit(79)
os._exit(5)
'''
    limited=replace(rig.gpu,memory_mib=128)
    identifier=broker.docker('create','--label',rig.label,*broker.container_options('torch-gpu',gpu=limited),
                             rig.image,'-I','-c',program)
    try:
        result=subprocess.run(['docker','start','-a',identifier],capture_output=True,text=True,timeout=150)
        state=json.loads(broker.docker('inspect','--format={{json .State}}',identifier))
        assert state['ExitCode']==79 and state['OOMKilled'] is False, (result.returncode,result.stderr[-1000:])
    finally:
        broker.docker('rm','-f',identifier)


def test_gpu_quota_live_heartbeat_admission_and_idempotency(rig,tmp_path,monkeypatch):
    monkeypatch.setenv('NEUROSTUDIO_GPU_SECONDS_DAILY','3')
    monkeypatch.setenv('NEUROSTUDIO_CPU_SECONDS_DAILY','1000')
    app=create_app(tmp_path/'quota',accounts=True,start_worker=False,worker_socket=rig.path)
    store=app.state.store
    with account(app,'quota_alice') as alice, account(app,'quota_bob') as bob:
        owner=store.for_owner(alice.headers['X-Neuro-Account'])
        data=dataset(owner,0)
        cfg=spec(data,epochs=10000)['project']
        project=create(alice,**{k:v for k,v in cfg.items() if k in Project.model_fields and k!='name'})
        body={'project_id':project['id'],'revision':1,'idempotency_key':'quota-live'}
        response=alice.post(API+'/runs',json=body)
        assert response.status_code==200,response.text
        job=owner.job(response.json()['id'])
        state,error=execute(rig,store,owner,job)
        assert state=='FAILED' and error.startswith('GPU_QUOTA_EXCEEDED:'), (state,error)
        blocked=alice.post(API+'/runs',json={**body,'idempotency_key':'new-job'})
        assert blocked.status_code==429 and blocked.json()['code']=='GPU_QUOTA_EXCEEDED'
        assert int(blocked.headers['retry-after'])>=1
        assert alice.post(API+'/runs',json=body).json()['id']==job['id']
        other=create(bob)
        assert bob.post(API+'/runs',json={'project_id':other['id'],'revision':1}).status_code==200
        assert not (store.root/'runs'/job['id']/'model.safetensors').exists()
        # Expire Alice's completed usage without pretending another GPU ran.
        with owner.connect(write=True) as db:
            db.execute('UPDATE job_compute SET finished_at=? WHERE job_id=?',(time.time()-90000,job['id']))
        assert owner.compute_usage(resource='gpu')['remaining_seconds']==3
