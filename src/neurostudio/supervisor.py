from __future__ import annotations
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
import threading
import time
from . import broker_client, docker_worker, quota
from .util import atomic_json,read_json
from .restore_files import discard_upload
from .automl import finalize_report as finalize_automl_report

TERMINAL={'COMPLETED','FAILED','CANCELLED','INTERRUPTED'}


def kill_tree(process):
    import psutil
    try:
        parent=psutil.Process(process.pid);children=parent.children(recursive=True)
        for p in children:
            try:p.terminate()
            except psutil.NoSuchProcess:pass
        process.terminate()
        _,alive=psutil.wait_procs(children,timeout=2)
        for p in alive:
            try:p.kill()
            except psutil.NoSuchProcess:pass
        try:process.wait(timeout=2)
        except subprocess.TimeoutExpired:process.kill();process.wait()
    except psutil.NoSuchProcess:pass


class Supervisor:
    def __init__(self,store,engine_python=None,*,worker_image=None,worker_socket=None,require_service=False):
        if worker_socket is not None and (worker_image is not None or not Path(worker_socket).is_absolute()):
            raise ValueError("Provide an absolute worker socket path without --worker-image.")
        if require_service and worker_socket is None:
            raise ValueError("An independent broker is required.")
        self.require_service = require_service
        self.worker_socket = worker_socket
        self.image = docker_worker.worker_image(worker_image) if worker_image is not None else None
        self.store=store;self.root=store.root;self.engine_python=engine_python or os.environ.get('NEUROSTUDIO_ENGINE_PYTHON',sys.executable)
        self.operation_lock=threading.RLock()
        self._turn_lock = threading.Lock()
        self._turns = {}
        self._last_owner = object()
        self.halt=threading.Event();self.process=None;self.active=None;self.thread=None
    @property
    def isolated(self):
        return bool(self.image or self.worker_socket)

    def worker_available(self):
        if self.require_service and (self.halt.is_set() or not self.thread or not self.thread.is_alive()):
            return False
        return not self.worker_socket or broker_client.available(self.worker_socket)

    def worker_capabilities(self):
        if self.worker_socket:
            value = broker_client.capabilities(self.worker_socket)
            if value:
                self._last_worker_capabilities = value
            return value or getattr(self, '_last_worker_capabilities', {'profile': 'tabular'})
        return {'profile': 'tabular'}

    def start(self):
        # Workspace lock in launcher prevents multiple owners. A previous supervisor owns no surviving processes:
        # recovery records include PID + creation time to avoid PID-reuse kills.
        import psutil
        recovered = set() if self.worker_socket else docker_worker.recover(self.root)
        for job in self.store.pending_jobs():
            workspace=self.store.for_owner(job['owner_id'])
            if job['state']=='QUEUED' and not (self.directory(job['id'])/'ready').exists():
                workspace.state(job['id'],'FAILED','Job staging bị gián đoạn. Hãy tạo lần chạy mới.',compute_seconds=0.0);continue
            if job['state'] not in TERMINAL|{'QUEUED'}:
                if self.worker_socket or job['id'] in recovered:
                    finalize_automl_report(job, self.directory(job['id']), 'INTERRUPTED')
                    workspace.state(job['id'], 'INTERRUPTED', 'Docker worker bị gián đoạn.')
                    continue
                info=read_json(self.directory(job['id'])/'process.json',{})
                try:
                    p=psutil.Process(info['pid'])
                    if abs(p.create_time()-info['created'])<0.01:
                        for child in p.children(recursive=True):child.kill()
                        p.kill()
                except (psutil.Error,KeyError):pass
                finalize_automl_report(job, self.directory(job['id']), 'INTERRUPTED')
                workspace.state(job['id'],'INTERRUPTED','Ứng dụng bị dừng. Có thể tiếp tục từ checkpoint hợp lệ.')
        self.thread=threading.Thread(target=self.loop,daemon=True);self.thread.start()
    def directory(self,id):return self.root/'runs'/id
    def check_export_space(self, kind, parent):
        if kind not in {'export', 'task_export', 'exploration_export'}:
            return
        # Allow room for a staging copy, an incompressible archive and overhead.
        source = self.directory(parent)
        large = ('model.safetensors', 'pipeline.joblib', 'sample.npy', 'clusters.csv')
        size = sum((source / name).stat().st_size for name in large if (source / name).is_file())
        if shutil.disk_usage(self.root).free < 2 * size + 250 * 1024**2:
            raise ValueError('DISK_FULL: Không đủ dung lượng trống để xuất ZIP. Hãy giải phóng dung lượng đĩa rồi thử lại.')

    def submit(self,workspace,kind,spec,project_id=None,parent=None,key=None):
        from .storage import Conflict
        profile = self.worker_capabilities()['profile'] if self.worker_socket else 'tabular'
        if self.isolated:
            docker_worker.validate_task(kind, spec, profile=profile)
        if self.require_service and not self.worker_available():
            from .operations import WorkerUnavailable
            raise WorkerUnavailable()
        if kind in {'export', 'task_export', 'exploration_export'}:
            workspace.job(parent)
            self.check_export_space(kind, parent)
        with self.operation_lock:
            if read_json(self.root/'setup.json',{}).get('state')=='RUNNING':raise Conflict('Đang cài môi trường, vui lòng chờ.')
            job=workspace.enqueue(kind,spec,project_id,parent,key,resource='gpu' if profile == 'torch-gpu' else 'cpu')
            out=self.directory(job['id']);out.mkdir(parents=True,exist_ok=True)
            if job['state']!='QUEUED' or (out/'ready').exists():return job
            task=dict(spec,kind=kind,run_id=job['id'],project_id=project_id,parent_run=parent)
            if self.isolated:
                task['docker_required'] = True
            if self.worker_socket:
                task['broker_required'] = True
            try:atomic_json(out/'task.json',task)
            except OSError as e:
                workspace.state(job['id'],'FAILED','Không thể ghi task: '+str(e));raise
            return job
    def cancel(self,workspace,id,stop=False):
        job=workspace.job(id)
        if job['state'] in TERMINAL:return job
        if job['state']=='QUEUED':
            if workspace.cancel_queued(id):
                discard_upload(workspace.root, job)
                return workspace.job(id)
            job=workspace.job(id)
            if job['state'] in TERMINAL:return job
        flag='stop' if stop else 'cancel';(self.directory(id)/flag).touch()
        workspace.worker_progress(id,'STOP_REQUESTED' if stop else 'CANCEL_REQUESTED')
        return workspace.job(id)
    def _turn_order(self, heads):
        # Retain waiting owners' order. New arrivals join before the previous
        # winner, so a burst from one account never monopolizes the worker.
        turns = dict.fromkeys(owner for owner in self._turns if owner in heads)
        turns.update(dict.fromkeys(heads))
        if self._last_owner in heads:
            del turns[self._last_owner]
            turns[self._last_owner] = None
        return turns

    def queue_position(self, owner_id: str | None) -> int | None:
        if owner_id is None:
            return None
        heads = self.store.queue_heads()
        if owner_id not in heads:
            return None
        with self._turn_lock:
            order = list(self._turn_order(heads))
        return order.index(owner_id) + 1 if owner_id in order else None

    def claim_next(self):
        heads = self.store.queue_heads()
        if not heads or (self.require_service and not self.worker_available()):
            return None
        with self._turn_lock:
            self._turns = self._turn_order(heads)
            for owner in self._turns:
                identifier = heads[owner]
                if (self.directory(identifier)/'ready').exists() and self.store.claim(identifier):
                    self._last_owner = owner
                    return self.store.for_owner(owner).job(identifier)
        return None

    def loop(self):
        while not self.halt.wait(0.2):
            job = self.claim_next()
            if not job:continue
            out=self.directory(job['id'])
            workspace=self.store.for_owner(job['owner_id'])
            self.active=job['id']
            env=os.environ.copy()
            for key in list(env):
                if key.startswith(('NEUROSTUDIO_AUTH_', 'NEUROSTUDIO_SMTP_')):
                    del env[key]
            env.pop('NEUROSTUDIO_ISOLATED',None)
            env['PYTHONPATH']=str(Path(__file__).resolve().parents[1])+os.pathsep+env.get('PYTHONPATH','')
            for key in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:env[key]='2'
            env['PYTHONUNBUFFERED']='1';env['CUBLAS_WORKSPACE_CONFIG']=':4096:8'
            marker = self.root / ('docker-' + job['id'])
            exec_began = time.monotonic()
            try:
                self.check_export_space(job['kind'], job['parent_id'])
                exec_began = time.monotonic()
                if self.worker_socket:
                    try:
                        capabilities = self.worker_capabilities()
                        profile = capabilities['profile']
                        resource = job.get('compute_resource', 'cpu')
                        if (resource == 'gpu') != (profile == 'torch-gpu'):
                            state, message = 'FAILED', 'WORKER_PROFILE_CHANGED: Worker đã đổi loại tài nguyên sau khi xếp hàng. Hãy gửi lại tác vụ.'
                        else:
                            if job.get('compute_resource') == 'gpu':
                                with workspace.connect(snapshot=True) as db:
                                    quota.check_compute(db, workspace, resource='gpu')
                            state, message = broker_client.execute(self.worker_socket, workspace, job, self.halt,profile=profile,expected_backend=capabilities.get('backend'))
                    except quota.GpuQuotaExceeded as error:
                        state,message='FAILED',str(error)
                    except quota.StorageFull:
                        raise
                    except Exception:
                        if self.halt.is_set():
                            state, message = "INTERRUPTED", "WORKER_STOPPED"
                        elif workspace.job(job['id'])['state'] == "CANCEL_REQUESTED":
                            state, message = "CANCELLED", None
                        else:
                            import logging
                            logging.getLogger(__name__).exception("Broker job failed")
                            state, message = "FAILED", "WORKER_UNAVAILABLE: Không thể nhận kết quả từ dịch vụ huấn luyện."
                    if state == "COMPLETED" and job["kind"] == "evaluate":
                        self.record_test(job)
                    atomic_json(out / 'status.json', {'state': state, 'message': message})
                    workspace.state(job['id'], state, message, compute_seconds=max(0.0, time.monotonic() - exec_began))
                    continue
                if read_json(out/'task.json', {}).get('broker_required'):
                    raise ValueError('Tác vụ cần dịch vụ CPU. Sử dụng --worker-socket.')
                if self.image:
                    command = docker_worker.command(self.image, workspace, job)
                    marker.touch()
                else:
                    if read_json(out/'task.json', {}).get('docker_required'):
                        raise ValueError('Tác vụ cần Docker. Khởi động lại máy chủ với --worker-image.')
                    command = [self.engine_python,'-m','neurostudio.worker',str(out)]
                with open(out/'worker.log','ab') as log:
                    self.process=subprocess.Popen(command,env=env,stdout=log,stderr=log,start_new_session=os.name!='nt',creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=='nt' else 0)
                    import psutil
                    if not self.image:
                        atomic_json(out/'process.json',dict(pid=self.process.pid,created=psutil.Process(self.process.pid).create_time()))
                    cancel_started=None;began=time.monotonic();last_beat=began;timed_out=False
                    timeout=job['spec'].get('timeout_seconds',job['spec'].get('project',{}).get('training',{}).get('timeout_seconds',3600))
                    while self.process.poll() is None:
                        state=read_json(out/'status.json',{}).get('state','PREPARING')
                        current=workspace.job(job['id'])['state']
                        if current not in {'CANCEL_REQUESTED','STOP_REQUESTED'} and state not in TERMINAL:
                            workspace.worker_progress(job['id'],state)
                            last_beat=time.monotonic()
                        elif time.monotonic()-last_beat>=1.0:
                            workspace.heartbeat(job['id'])
                            last_beat=time.monotonic()
                        expired = time.monotonic()-began>timeout
                        timed_out = timed_out or expired
                        if self.halt.is_set() or (out/'cancel').exists() or expired:
                            if cancel_started is None:cancel_started=time.monotonic()
                            if time.monotonic()-cancel_started>3:kill_tree(self.process);break
                        time.sleep(0.15)
                    if self.image and self.process.returncode != 0:
                        docker_worker.remove_container(job['id'])
                    status=read_json(out/'status.json',{})
                    retry=read_json(out/'retry-device.json')
                    task=read_json(out/'task.json',{})
                    if retry and job['kind']=='train' and status.get('state')=='PREPARING' and not task.get('force_cpu_reason') and not (out/'cancel').exists() and not self.halt.is_set():
                        task['force_cpu_reason']=retry['reason'];atomic_json(out/'task.json',task)
                        workspace.state(job['id'],'QUEUED',compute_seconds=max(0.0,time.monotonic()-exec_began));continue
                    state=status.get('state','FAILED');message=status.get('message')
                    if (out/'cancel').exists():state='CANCELLED'
                    elif self.halt.is_set():state='INTERRUPTED'
                    elif timed_out:state='FAILED';message='TIMEOUT: Đã vượt thời gian cho phép.'
                    elif self.process.returncode!=0 or state not in TERMINAL:state='FAILED';message=message or 'Worker dừng bất thường. Xem worker.log trong gói chẩn đoán.'
                    if workspace.owner_id:
                        quota.allowance(workspace, job["id"])
                    if state == "COMPLETED" and job["kind"] == "evaluate":
                        self.record_test(job)
                    if state=='COMPLETED' and self.image:
                        docker_worker.publish(workspace, job)
                    if state=='COMPLETED' and job['kind'] in ('import','download','clean','task_import'):
                        result=read_json(out/'result.json')
                        with workspace.connect(write=True) as db:
                            workspace.record_dataset(db, result['dataset']['id'],result['dataset'])
                            if workspace.owner_id:
                                quota.require_space(quota.usage(db, workspace, finishing=job["id"]))
                    if state!='COMPLETED':
                        manifest=read_json(out/'manifest.json')
                        if manifest:
                            manifest.update(completed=False,terminal_state=state);atomic_json(out/'manifest.json',manifest)
                    if state != 'COMPLETED':
                        reason = 'BUDGET_EXHAUSTED' if state == 'FAILED' and (message or '').startswith('TIMEOUT') else state
                        finalize_automl_report(job, out, reason, max(0.0, time.monotonic()-began))
                    workspace.state(job['id'],state,message,compute_seconds=max(0.0,time.monotonic()-exec_began))
                if self.image:
                    marker.unlink(missing_ok=True)
            except quota.StorageFull as error:
                if self.image:
                    marker.unlink(missing_ok=True)
                quota.discard_unpublished(workspace, job, error, compute_seconds=max(0.0, time.monotonic() - exec_began))
            except Exception as e:
                if self.image and marker.exists():
                    try:
                        docker_worker.remove_container(job['id'])
                        marker.unlink()
                    except (OSError, subprocess.SubprocessError):
                        # Keep the durable marker for launch-time recovery.
                        self.halt.set()
                workspace.state(job['id'],'FAILED',str(e),compute_seconds=max(0.0,time.monotonic()-exec_began))
            finally:
                discard_upload(workspace.root,job)
                self.process=None;self.active=None
    def record_test(self, job):
        path = self.directory(job["parent_id"]) / "test-history.json"
        history = read_json(path, [])
        atomic_json(path, [*history, time.time()])

    def close(self):
        self.halt.set()
        if self.thread:self.thread.join(timeout=8)
        if self.process and self.process.poll() is None:kill_tree(self.process)
    def ready(self,id):(self.directory(id)/'ready').touch()
