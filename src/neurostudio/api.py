from __future__ import annotations
import asyncio
from contextlib import asynccontextmanager
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import time
import uuid
from fastapi import APIRouter, Depends, FastAPI, Query, Request, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError
from . import experiments, account_data, operations, personal_data, project_routes, quota
from .body_limit import BodyLimit
from .restore_files import cleanup_stale_uploads, routes as restore_file_routes
from .auth.bootstrap import configure_accounts
from .auth.contracts import AuthError
from .auth.dependencies import auth_error_response
from .auth.permissions import (
    CurrentWorkspace, check_training_options, current_workspace, local_only, require_resource_owner
)
from . import __version__
from .build_info import get_build_info
from .installation import get_installation_profile
from .core.schema import Project, effective_input_mode
from .core.templates import template
from .core.registry import REGISTRY
from .core.validation import validate, resolve, GraphError
from .storage import Store,Conflict,QueueFull
from .supervisor import Supervisor,TERMINAL
from .util import atomic_json,canonical,read_json,data_home,file_hash,safe_child
from .compiler import compile_project,export_run
from .run_manifest import read_run_manifest


class ResourceCache:
    def __init__(self):
        import threading
        self.lock=threading.Lock();self.value=None;self.timestamp=0
    def get(self,loader):
        import time
        with self.lock:
            if self.value is None or time.monotonic()-self.timestamp>2:
                self.value=loader();self.timestamp=time.monotonic()
            return self.value


class RunInput(BaseModel):
    project_id: str = Field(min_length=1, max_length=128)
    revision: int = Field(strict=True, ge=1)
    resume_from: str | None = Field(default=None, min_length=1, max_length=128)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=256)


_HOME_PATH_RE=re.compile(r'(?i)(?:[A-Z]:[\\/]+Users[\\/]+[^\\/\s"\']+|/(?:home|Users)/[^/\s"\']+)')


def sanitize_diagnostics(value,workspace_root:Path|None=None,home_dir:Path|None=None):
    """Recursively redact local workspace paths and OS user home directories from diagnostics."""
    home=Path(home_dir) if home_dir is not None else Path.home()
    roots=[]
    if workspace_root is not None:
        ws=Path(workspace_root)
        for cand in {str(ws),str(ws.resolve()),ws.as_posix(),ws.resolve().as_posix()}:
            if cand:roots.append((cand,'<workspace>'))
    for cand in {str(home),str(home.resolve()),home.as_posix(),home.resolve().as_posix()}:
        if cand:roots.append((cand,'<home>'))
    roots.sort(key=lambda item:len(item[0]),reverse=True)

    def clean(obj):
        if isinstance(obj,str):
            text=obj
            for needle,token in roots:
                if needle in text:text=text.replace(needle,token)
                elif os.name=='nt' and needle.lower() in text.lower():
                    text=re.sub(re.escape(needle),token,text,flags=re.IGNORECASE)
            return _HOME_PATH_RE.sub('<home>',text)
        if isinstance(obj,dict):return {k:clean(v) for k,v in obj.items()}
        if isinstance(obj,list):return [clean(v) for v in obj]
        if isinstance(obj,tuple):return [clean(v) for v in obj]
        return obj

    return clean(value)


_ERROR_CODE_RE = re.compile(r"^([A-Z][A-Z0-9_]{1,48})(?:\s*:|$)")


def _safe_error_code(message: str | None) -> str | None:
    if not message:
        return None
    match = _ERROR_CODE_RE.match(str(message).strip())
    return match.group(1) if match else "ERROR"


def create_app(
    root=None, engine_python=None, start_worker=True, *, accounts=False, trusted_origin=None,
    worker_image=None, worker_socket=None, production=False,
):
    """The launcher enables accounts. Embedded local callers retain the v1 default."""
    resources_cache=ResourceCache()
    if worker_socket is not None and not accounts:
        raise ValueError("A worker socket requires account mode.")
    root = root or data_home()
    mailer = None
    if production:
        mailer = operations.deployment_mailer(
            accounts=accounts, start_worker=start_worker, worker_image=worker_image,
            worker_socket=worker_socket, trusted_origin=trusted_origin, root=root,
        )
    store=Store(root)
    supervisor=Supervisor(store,engine_python,worker_image=worker_image,worker_socket=worker_socket,
                          require_service=production)
    token=secrets.token_urlsafe(32)
    @asynccontextmanager
    async def lifespan(app):
        from .setup import recover_setup
        recover_setup(store.root)
        setup_state=read_json(store.root/'setup.json',{})
        if setup_state.get('state')=='RUNNING':
            setup_state.update(state='FAILED',message='Cài đặt bị gián đoạn khi ứng dụng dừng. Có thể thử lại; môi trường cũ vẫn được giữ.')
            atomic_json(store.root/'setup.json',setup_state)
        if start_worker:supervisor.start()
        if not accounts:cleanup_stale_uploads(store)
        yield
        from .setup import stop_setup
        stop_setup(store.root)
        if start_worker:supervisor.close()
    app=FastAPI(title='Neuro Studio',version=__version__,lifespan=lifespan,
                openapi_url=None if production else "/openapi.json")
    app.include_router(operations.router)
    app.state.store=store;app.state.supervisor=supervisor;app.state.token=token
    configure_accounts(app, accounts, trusted_origin, mailer=mailer)
    workspace = APIRouter(dependencies=[Depends(current_workspace)])
    workspace.include_router(project_routes.router)
    workspace.include_router(experiments.router)
    if accounts:
        quota.Limits.configured()
        quota.ComputeLimits.configured()
        quota.ComputeLimits.configured('gpu')
        workspace.include_router(account_data.router)
        workspace.include_router(personal_data.router)

        @workspace.get('/api/v1/account/diagnostics')
        def account_diagnostics(store: CurrentWorkspace):
            # Strict allowlist: never include owner_id, email, username, paths, tokens, or raw CSV/error payloads.
            status = system_status(store)
            storage = personal_data.storage_status(store)
            recent_jobs = [
                {
                    "id": j["id"][:8],
                    "kind": j["kind"],
                    "state": j["state"],
                    "created": j["created"],
                    "updated": j["updated"],
                    "compute_seconds": j.get("compute_seconds", 0.0),
                    "error_code": _safe_error_code(j.get("error")),
                }
                for j in store.jobs()[:25]
            ]
            payload = sanitize_diagnostics(
                {
                    "schema": "neurostudio-account-diagnostics-v1",
                    "generated_at": round(time.time(), 3),
                    "version": __version__,
                    "build": get_build_info(),
                    "worker_mode": status["worker_mode"],
                    "worker_service": bool(status.get("worker_service")),
                    "engine_ready": bool(status.get("engine_ready")),
                    "storage": {
                        k: storage[k]
                        for k in (
                            "bytes",
                            "limit_bytes",
                            "files",
                            "limit_files",
                            "reserved_bytes",
                            "reserved_files",
                            "categories",
                            "pending",
                        )
                    },
                    "queue": store.queue_usage(),
                    "compute": storage.get("compute"),
                    "recent_jobs": recent_jobs,
                    "redacted": True,
                },
                store.root,
            )
            return JSONResponse(payload, headers={"Cache-Control": "no-store"})
    maintenance = APIRouter(dependencies=[Depends(local_only)])

    @app.exception_handler(AuthError)
    async def account_error(request, error):
        return auth_error_response(error)

    @app.exception_handler(ValidationError)
    async def validation_error(request, error):
        first = error.errors()[0]
        loc = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
        detail = f"{loc}: {first['msg']}" if loc else first["msg"]
        return JSONResponse({"code": "VALIDATION_ERROR", "detail": detail, "field": loc or None}, status_code=422)

    app.add_middleware(BodyLimit)

    @app.middleware('http')
    async def security(request,call_next):
        def reject(code, status=403):
            return JSONResponse({"code": code, "detail": code}, status_code=status,
                                headers={"Cache-Control": "no-store"})

        trusted = app.state.trusted_origin
        host = request.headers.get("host", "").lower()
        if trusted:
            if host != trusted.netloc:
                return reject("HOST_REJECTED")
            expected_origin = trusted.geturl()
        else:
            if request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
                return reject("LOCAL_ONLY")
            expected_origin = str(request.base_url).rstrip("/")
        origin = request.headers.get("origin")
        if origin is not None and origin != expected_origin:
            return reject("ORIGIN_REJECTED")
        is_api = request.url.path.startswith("/api/")
        if is_api and request.url.path != "/api/v1/session":
            bearer = accounts and request.headers.get("authorization", "").lower().startswith("bearer ")
            browser = "neuro_session" in request.cookies or "neuro_auth" in request.cookies
            if browser or not bearer or request.url.path in ("/api/v1/auth/login", "/api/v1/auth/register"):
                if not secrets.compare_digest(request.cookies.get("neuro_session","").encode(), token.encode()):
                    return reject("SESSION_REQUIRED", 401)
                if request.method not in {"GET", "HEAD"} and not secrets.compare_digest(
                    request.headers.get("x-neurostudio", "").encode(), token.encode()
                ):
                    return reject("CSRF_REJECTED")
        # FastAPI normally parses multipart files before dependencies run.
        if accounts and is_api and request.headers.get('content-type', '').lower().strip().startswith('multipart/'):
            try:
                await run_in_threadpool(current_workspace, request)
            except AuthError as error:
                return auth_error_response(error)
        response=await call_next(request)
        if is_api:response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff';response.headers['Referrer-Policy']='no-referrer';response.headers['X-Frame-Options']='DENY'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'"
        return response
    @app.exception_handler(operations.WorkerUnavailable)
    async def unavailable(request, error):
        return JSONResponse(
            {"code": "WORKER_UNAVAILABLE", "detail": "Dịch vụ huấn luyện tạm dừng. Hãy thử lại sau."},
            status_code=503, headers={"Retry-After": "10"},
        )
    @app.exception_handler(quota.StorageFull)
    async def storage_full(request, error):
        return JSONResponse({
            'code': 'STORAGE_LIMIT', 'reason': error.reason,
            'detail': 'Đã hết dung lượng hoặc số tệp cho phép. Mở Tài khoản để dọn dữ liệu.',
        }, status_code=413)
    @app.exception_handler(QueueFull)
    async def queue_full(request, e):
        return JSONResponse({
            'code': 'JOB_LIMIT_REACHED',
            'detail': 'Tài khoản đã hết chỗ chạy tác vụ. Hãy chờ hoặc hủy một tác vụ trong Task Manager rồi thử lại.',
        }, status_code=429)
    @app.exception_handler(quota.CpuQuotaExceeded)
    async def compute_quota_exceeded(request, error):
        retry_after = max(1, math.ceil((error.reset_at or time.time()) - time.time()))
        return JSONResponse(
            {
                'code': error.resource + '_QUOTA_EXCEEDED',
                'detail': str(error),
                'used_seconds': error.used_seconds,
                'limit_seconds': error.limit_seconds,
                'reset_at': error.reset_at,
            },
            status_code=429,
            headers={'Retry-After': str(retry_after)},
        )
    @app.exception_handler(Conflict)
    async def conflict(request,e):return JSONResponse({'detail':str(e),'code':'REVISION_CONFLICT'},status_code=409)
    @app.exception_handler(KeyError)
    async def missing(request,e):return JSONResponse({'detail':'Không tìm thấy dữ liệu.','code':'NOT_FOUND'},status_code=404)
    @app.exception_handler(ValueError)
    async def invalid(request,e):return JSONResponse({'detail':str(e),'code':'INVALID_INPUT'},status_code=422)
    @app.get('/api/v1/session')
    def session(request: Request):
        response = JSONResponse(dict(
            token=token, version=__version__, accounts=accounts,
            has_account_cookie=accounts and bool(request.cookies.get("neuro_auth")),
            email_enabled=bool(app.state.email_actions),
        ))
        response.set_cookie("neuro_session", token, httponly=True, samesite="strict",
                            secure=app.state.secure_cookies or request.url.scheme == "https")
        return response


    @workspace.get('/api/v1/system/status')
    def system_status(store: CurrentWorkspace):
        progress=None
        active=supervisor.active
        if active and app.state.ownership.get_owner_id("run", active) != store.owner_id:
            active = None
        if active and store.job(active)['kind']=='download':
            events=supervisor.directory(active)/'events.jsonl'
            if events.is_file():
                for line in reversed(events.read_text(encoding='utf-8').splitlines()):
                    try:
                        event=json.loads(line)
                        if event['type']=='download':progress=event['data'];break
                    except ValueError:pass
        if supervisor.isolated:
            capability = supervisor.worker_capabilities()
            worker_profile = capability['profile']
            ready = supervisor.worker_available()
            return dict(
                version=__version__, build=get_build_info(), progress=progress, torch_version=capability.get('torch_version'),
                engine_profile=worker_profile, engine_ready=ready,
                engine_torch=ready and worker_profile in {'torch-cpu','torch-gpu'}, engine_nlp=False, data_directory=None, engine_python=None,
                worker_mode="docker-gpu" if worker_profile == 'torch-gpu' else "docker-cpu", worker_service=bool(supervisor.worker_socket),
                accelerator_backend=capability.get('backend','cpu'),gpu_memory_limit_mib=capability.get('memory_mib'),gpu_fallback_reason=capability.get('gpu_fallback_reason'),
                queue=store.queue_usage(),
                local_active_jobs=None if accounts else store.active_job_count(),
                installation_profile=None if accounts else get_installation_profile(),
                queue_position=supervisor.queue_position(store.owner_id),
                compute=store.compute_usage(),
                gpu_compute=store.compute_usage(resource='gpu'),
                active_job=active,
                disk_free_gb=round(shutil.disk_usage(store.root).free/1024**3, 2), setup={"state": "IDLE"},
            )
        import importlib.util
        executable=Path(supervisor.engine_python)
        site=executable.parent.parent/('Lib/site-packages' if os.name=='nt' else 'lib/python3.12/site-packages')
        sites=[site]
        if site.is_dir():
            for pth in site.glob('*.pth'):
                for line in pth.read_text(encoding='utf-8',errors='replace').splitlines():
                    line=line.strip()
                    if line and not line.startswith(('import ','#')):
                        extra=(site/line).resolve()
                        if extra.is_dir():sites.append(extra)
        def installed(name):
            if any((directory/name).exists() for directory in sites):return True
            return str(executable)==sys.executable and importlib.util.find_spec(name) is not None
        engine_ready=executable.is_file() and installed('numpy') and installed('sklearn')
        engine_torch=installed('torch')
        from importlib import metadata
        torch_version=next((metadata.Distribution.at(directory).version for site_directory in sites for directory in site_directory.glob('torch-*.dist-info')),None)
        if torch_version is None and str(executable)==sys.executable:
            try:torch_version=metadata.version('torch')
            except metadata.PackageNotFoundError:pass
        engine_nlp = installed('transformers')
        engine_peft = installed('peft')
        profile = read_json(store.root/'engine.json',{}).get('profile')
        return dict(version=__version__,build=get_build_info(),progress=progress,torch_version=torch_version,engine_profile=profile,engine_ready=engine_ready,engine_torch=engine_torch,engine_nlp=engine_nlp,engine_peft=engine_peft,data_directory=None if accounts else str(store.root),engine_python=None if accounts else supervisor.engine_python,
                    worker_mode="process",worker_service=False,queue=store.queue_usage(),
                    local_active_jobs=None if accounts else store.active_job_count(),
                    installation_profile=None if accounts else get_installation_profile(),
                    queue_position=supervisor.queue_position(store.owner_id),compute=store.compute_usage(),
                    active_job=active,disk_free_gb=round(shutil.disk_usage(store.root).free/1024**3,2),setup={'state':'IDLE'} if accounts else read_json(store.root/'setup.json',{'state':'IDLE'}))
    @maintenance.post('/api/v1/system/offline-bundle')
    def offline_bundle(store: CurrentWorkspace, body:dict):
        profile=body.get('profile','tabular')
        if profile not in ['tabular','analysis','cpu']:raise ValueError('OFFLINE_PROFILE: Choose tabular, analysis or cpu.')
        if shutil.disk_usage(store.root).free<3*1024**3:raise ValueError('DISK_FULL: At least 3 GB of free space is required.')
        return enqueue(store, 'offline_bundle',dict(profile=profile,output_directory=str(store.root/'exports'),timeout_seconds=7200))
    @workspace.get('/api/v1/system/resources')
    def resources():
        from .hardware import system_resources
        return resources_cache.get(lambda: system_resources(include_gpu=not supervisor.isolated))
    @workspace.get('/api/v1/system/hardware')
    def hardware():
        if supervisor.isolated:
            return dict(gpus=[],recommended_profile="cpu",error=None)
        from .hardware import hardware_inventory
        return hardware_inventory()
    @maintenance.get('/api/v1/system/offline-readiness')
    def offline_readiness():
        from .offline_readiness import readiness
        return readiness(store, supervisor.engine_python)

    @maintenance.post('/api/v1/system/doctor')
    def doctor(store: CurrentWorkspace):return enqueue(store, 'doctor',{})
    @workspace.get('/api/v1/templates')
    def templates():return {name:template(name).model_dump() for name in ['iris','iris_rf','iris_svm','iris_pca','regression','diabetes_forest','cifar10','iris_mlp','iris_seq','iris_res_mlp','iris_concat_mlp','diabetes_mlp','diabetes_seq_reg']}
    @workspace.get('/api/v1/catalog/blocks')
    def blocks():return list(REGISTRY.values())
    @workspace.post('/api/v1/graphs/validate')
    def graph_validate(store: CurrentWorkspace, project:Project):
        check_training_options(store, project.training.model_dump())
        return validate(project)
    @workspace.post('/api/v1/graphs/code')
    def code(store: CurrentWorkspace, project:Project):
        check_training_options(store, project.training.model_dump())
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p=compile_project(project,tmp)
            source=(Path(tmp)/'model.py').read_text(encoding='utf-8')
        return dict(code=source,resolved=p)
    def project_dataset(store, project):
        check_training_options(store, project.training.model_dump())
        desc=store.dataset(project.data.dataset_id)
        if desc.get('task') and desc['task']!=project.task:raise ValueError('DATASET_TASK: Dataset mẫu không phù hợp với loại bài toán; chọn Diabetes cho hồi quy hoặc Iris cho phân loại.')
        mode=effective_input_mode(project)
        expected_tabular=project.backend=='sklearn' or mode!='image'
        if (desc['kind'] in {'iris','csv','diabetes'}) != expected_tabular:
            expected='ảnh (CIFAR-10, ZIP hoặc thư mục ảnh)' if not expected_tabular else 'bảng (Iris hoặc CSV)'
            raise ValueError(f"MODALITY: Dự án {project.backend} ({mode}) cần dữ liệu {expected}. Dataset đang chọn: {desc.get('name',desc['kind'])}. Mở Dữ liệu để chọn lại; kiến trúc mô hình được giữ nguyên.")
        return desc
    async def check_upload(store, uploads, archive=False):
        if not store.owner_id:
            return
        def capacity():
            with store.connect(snapshot=True) as db:
                quota.check(db, store, extra_bytes=sum(file.size or 0 for file in uploads),
                            extra_files=1 if archive else len(uploads))
        await run_in_threadpool(capacity)

    def enqueue(store, kind,spec,project_id=None,parent=None,key=None):
        if read_json(store.root/'setup.json',{}).get('state')=='RUNNING':raise Conflict('Đang cài môi trường, vui lòng chờ.')
        job=supervisor.submit(store, kind,spec,project_id,parent,key);supervisor.ready(job['id']);return job
    @workspace.post('/api/v1/exploration')
    def exploration(store: CurrentWorkspace, body:dict):
        from .exploration_schema import Exploration
        config=Exploration.model_validate(body).model_dump();dataset=store.dataset(config['dataset_id'])
        if dataset['kind'] not in {'iris','diabetes','csv'}:raise ValueError('EXPLORATION_DATA: Chọn dữ liệu bảng.')
        return enqueue(store, 'exploration',dict(config=config,dataset=dataset,timeout_seconds=600))
    @workspace.post('/api/v1/exploration/{id}/export')
    def exploration_export(store: CurrentWorkspace, id:str):
        job=store.job(id)
        if job['kind']!='exploration' or job['state']!='COMPLETED':raise Conflict('Chọn lần khám phá đã hoàn tất.')
        return enqueue(store, 'exploration_export',dict(run_directory=str(supervisor.directory(id)),output_directory=str(store.root/'exports'/id)),parent=id)
    @workspace.get('/api/v1/tasks/catalog')
    def tasks_catalog(store: CurrentWorkspace):
        from .advanced_schema import TASK_MODELS
        from .task_datasets import catalog,benchmark_root
        capabilities=system_status(store)
        images = [d for d in store.datasets() if d.get('kind')=='images']
        return dict(models=TASK_MODELS,datasets=catalog(store),images=images,benchmark_directory=None if accounts else str(benchmark_root(store.root)),capabilities={key:capabilities.get(key,False) for key in ['engine_torch','engine_nlp','engine_peft']},benchmarks=[] if accounts else [dict(id='penn-fudan',name='Penn-Fudan · ảnh + mask + bbox',size_mb=51,tasks=['segmentation','detection'],terms='Dữ liệu nghiên cứu; giữ attribution gốc.'),dict(id='spoken-digits',name='Spoken Digits · WAV',size_mb=16,tasks=['audio_classification'],terms='CC-BY-SA-4.0'),dict(id='ag-news',name='AG News · văn bản',size_mb=30,tasks=['text_classification'],terms='Nguồn gốc giới hạn nghiên cứu / phi thương mại; xem README đi kèm.')])
    @maintenance.post('/api/v1/tasks/benchmarks/{name}/download')
    def benchmark_download(store: CurrentWorkspace, name:str):
        from .task_datasets import benchmark_root
        if name not in {'penn-fudan','spoken-digits','ag-news'}:raise ValueError('DATASET_UNKNOWN')
        return enqueue(store, 'benchmark_download',dict(name=name,root=str(benchmark_root(store.root)),timeout_seconds=1800))
    @workspace.post('/api/v1/tasks/series/import')
    async def import_series(store: CurrentWorkspace, file:UploadFile=File(...),value_column:str=Form('value'),time_column:str=Form(''),window:int=Form(16),horizon:int=Form(1)):
        if Path(file.filename or '').suffix.lower()!='.csv' or not 2<=window<=256 or not 1<=horizon<=256:raise ValueError('SERIES_IMPORT: CSV required; window/horizon must be within limits.')
        await check_upload(store, [file])
        identifier=uuid.uuid4().hex;directory=store.root/'datasets'/identifier;directory.mkdir(parents=True);path=directory/'source.csv';total=0
        try:
            with path.open('wb') as out:
                while chunk:=await file.read(1024**2):
                    total+=len(chunk)
                    if total>100*1024**2:raise HTTPException(413,'Maximum 100 MB.')
                    out.write(chunk)
            return enqueue(store, 'task_import',dict(series_csv=str(path),value_column=value_column,time_column=time_column,window=window,horizon=horizon,directory=str(directory/'data'),dataset_id=identifier,name=file.filename))
        except Exception:
            shutil.rmtree(directory,ignore_errors=True);raise
    @workspace.post('/api/v1/tasks/datasets/import')
    async def task_import(store: CurrentWorkspace, file:UploadFile=File(...),text_column:str=Form('text'),target_column:str=Form('label')):
        ext=Path(file.filename or '').suffix.lower()
        if ext not in {'.zip','.csv'}:raise ValueError('DATASET_FILE: Chọn ZIP chứa manifest.json hoặc CSV văn bản.')
        if not text_column.strip() or not target_column.strip() or max(len(text_column),len(target_column))>500:raise ValueError('CSV_COLUMNS: Tên cột không hợp lệ.')
        await check_upload(store, [file])
        id=uuid.uuid4().hex;folder=store.root/'datasets'/id;folder.mkdir(parents=True)
        archive=folder/('source'+ext);total=0
        try:
            with open(archive,'wb') as out:
                while chunk:=await file.read(1024**2):
                    total+=len(chunk)
                    if total>100*1024**2:raise HTTPException(413,'Dataset ZIP tối đa 100 MB.')
                    out.write(chunk)
            return enqueue(store, 'task_import',dict(archive=str(archive),directory=str(folder/'data'),dataset_id=id,name=file.filename,text_column=text_column,target_column=target_column))
        except Exception:
            shutil.rmtree(folder,ignore_errors=True);raise
    @workspace.post('/api/v1/tasks/datasets/from-images/{id}')
    def task_from_images(store: CurrentWorkspace, id:str):
        source=store.dataset(id)
        if source['kind']!='images':raise ValueError('IMAGE_DATASET: Chọn bộ ảnh đã nhập.')
        return enqueue(store, 'task_import',dict(source_images=source,dataset_id=uuid.uuid4().hex,name=source['name']))
    @workspace.post('/api/v1/tasks/datasets/adapt/{id}')
    def task_adapt(store: CurrentWorkspace, id:str,body:dict):
        from .task_datasets import catalog
        source=next((d for d in catalog(store) if d['id']==id),None)
        if not source:store.dataset(id)
        target=body.get('task')
        if not source or {'image_reconstruction':'image_classification','text_generation':'text_classification'}.get(target)!=source['task']:raise ValueError('DATASET_ADAPT: Chọn dữ liệu nguồn tương thích.')
        identifier=uuid.uuid4().hex
        return enqueue(store, 'task_import',dict(adapt_source=source,adapt_task=target,directory=str(store.root/'datasets'/identifier/'data'),dataset_id=identifier,name=source['name']+' · '+target))
    @workspace.post('/api/v1/tasks/demo/{task}')
    def task_demo(store: CurrentWorkspace, task:str):
        if task not in {'image_classification','image_reconstruction','text_classification','text_generation'}:raise ValueError('DEMO_TASK: Chọn demo ảnh hoặc văn bản.')
        identifier=uuid.uuid4().hex
        return enqueue(store, 'task_import',dict(demo_task=task,directory=str(store.root/'datasets'/identifier/'data'),dataset_id=identifier,name='LAILA demo · '+task))
    @workspace.post('/api/v1/tasks/train')
    def task_train(store: CurrentWorkspace, body:dict):
        from .advanced_schema import TaskTraining
        from .task_datasets import catalog
        config=TaskTraining.model_validate(body).model_dump()
        check_training_options(store, config)
        dataset=next((d for d in catalog(store) if d['id']==config['dataset_id']),None)
        if not dataset:store.dataset(config['dataset_id'])
        capabilities=system_status(store)
        if not capabilities['engine_torch']:raise ValueError('PYTORCH_REQUIRED: Mở Máy & cài đặt để cài PyTorch tự động.')
        if config['model'] in ['bert_tiny','bert_tiny_lora','bert_base','distilbert','deberta','hf_classifier','gpt2','distilgpt2','hf_causal'] and not capabilities['engine_nlp']:raise ValueError('NLP_REQUIRED: Mở Máy & cài đặt và chọn Cài môi trường NLP + GPU / CPU (hoặc dùng BiGRU / Transformer / Causal GRU offline).')
        if config['model']=='bert_tiny_lora' and not capabilities.get('engine_peft'):raise ValueError('PEFT_REQUIRED: Mô hình LoRA cần thêm gói peft (Cài môi trường NLP + GPU / CPU trong Máy & cài đặt).')
        if not dataset:raise ValueError('DATASET_MISSING: Chọn dataset trước khi train.')
        if dataset['task']!=config['task']:raise ValueError('DATASET_TASK: Dataset và bài toán không tương thích.')
        if shutil.disk_usage(store.root).free<1024**3:raise ValueError('DISK_FULL: Cần ít nhất 1 GB trống.')
        return enqueue(store, 'task_train',dict(config=config,dataset=dataset,timeout_seconds=config['timeout_seconds']))
    @workspace.post('/api/v1/tasks/study')
    def task_study(store: CurrentWorkspace, body:dict):
        from .advanced_schema import TaskStudy
        from .task_datasets import catalog
        study=TaskStudy.model_validate(body);capabilities=system_status(store)
        for candidate in study.candidates:check_training_options(store, candidate.model_dump())
        first=study.candidates[0];dataset=next((d for d in catalog(store) if d['id']==first.dataset_id),None)
        if not dataset:store.dataset(first.dataset_id)
        if not capabilities['engine_torch']:raise ValueError('PYTORCH_REQUIRED')
        if any(c.model in ['bert_tiny','bert_tiny_lora','bert_base','distilbert','deberta','hf_classifier','gpt2','distilgpt2','hf_causal'] for c in study.candidates) and not capabilities['engine_nlp']:raise ValueError('NLP_REQUIRED')
        if any(c.model=='bert_tiny_lora' for c in study.candidates) and not capabilities.get('engine_peft'):raise ValueError('PEFT_REQUIRED: LoRA cần gói peft.')
        if not dataset or dataset['task']!=first.task:raise ValueError('DATASET_TASK: Chọn dữ liệu phù hợp.')
        return enqueue(store, 'task_study',dict(candidates=[c.model_dump() for c in study.candidates],dataset=dataset,timeout_seconds=min(86400,sum(c.timeout_seconds for c in study.candidates))))
    @workspace.post('/api/v1/tasks/{id}/evaluate')
    def task_evaluate(store: CurrentWorkspace, id:str):
        job=store.job(id)
        if job['kind']!='task_train' or job['state']!='COMPLETED':raise Conflict('Chọn lần train đã hoàn tất.')
        return enqueue(store, 'task_evaluate',dict(run_directory=str(supervisor.directory(id)),dataset=job['spec']['dataset']),parent=id)
    @workspace.post('/api/v1/tasks/{id}/predict')
    def task_predict(store: CurrentWorkspace, id:str,body:dict):
        job=store.job(id)
        if job['kind']!='task_train' or job['state']!='COMPLETED':raise Conflict('Chọn lần train đã hoàn tất.')
        text=body.get('text');task_kind=job['spec']['config']['task']
        if task_kind not in ['text_classification','text_generation','time_series'] or not isinstance(text,str) or not text.strip() or len(text)>100000:
            raise ValueError('SERIES_INPUT: Nhập mảng JSON gồm các giá trị số bằng độ dài cửa sổ.' if task_kind=='time_series' else 'PREDICT_TEXT: Cần văn bản hợp lệ cho model văn bản.')
        return enqueue(store, 'task_predict',dict(run_directory=str(supervisor.directory(id)),sample=text),parent=id)
    @workspace.post('/api/v1/tasks/{id}/predict-file')
    async def task_predict_file(store: CurrentWorkspace, id:str,file:UploadFile=File(...)):
        job=store.job(id)
        if job['kind']!='task_train' or job['state']!='COMPLETED':raise Conflict('Chọn lần train đã hoàn tất.')
        task_kind=job['spec']['config']['task']
        if task_kind in ['text_classification','text_generation','time_series']:raise ValueError('SERIES_INPUT: Nhập mảng JSON vào ô dự báo thay vì tải tệp.' if task_kind=='time_series' else 'PREDICT_TEXT: Dùng ô văn bản để dự đoán.')
        ext=Path(file.filename or '').suffix.lower();audio=task_kind=='audio_classification'
        if ext not in ({'.wav'} if audio else {'.png','.jpg','.jpeg','.bmp','.webp'}):raise ValueError('PREDICT_FILE: Cần WAV cho audio hoặc PNG/JPG/BMP/WEBP cho ảnh.')
        await check_upload(store, [file])
        folder=store.root/'uploads';folder.mkdir(exist_ok=True);path=folder/(uuid.uuid4().hex+ext);size=0
        try:
            with open(path,'wb') as out:
                while chunk:=await file.read(1024**2):
                    size+=len(chunk)
                    if size>10*1024**2:raise HTTPException(413,'Mẫu dự đoán tối đa 10 MB.')
                    out.write(chunk)
            return enqueue(store, 'task_predict',dict(run_directory=str(supervisor.directory(id)),sample=str(path),uploaded_sample=True),parent=id)
        except Exception:
            path.unlink(missing_ok=True);raise
    @workspace.post('/api/v1/tasks/{id}/export')
    def task_export(store: CurrentWorkspace, id:str):
        job=store.job(id)
        if job['kind']!='task_train' or job['state']!='COMPLETED':raise Conflict('Chọn lần train đã hoàn tất.')
        return enqueue(store, 'task_export',dict(run_directory=str(supervisor.directory(id)),output_directory=str(store.root/'exports'/id)),parent=id)
    @workspace.get('/api/v1/datasets')
    def datasets(store: CurrentWorkspace):
        return [store.dataset('iris'), store.dataset('diabetes')] + store.datasets()
    @workspace.get('/api/v1/datasets/{id}/verify')
    def verify_dataset(store: CurrentWorkspace, id: str):
        desc = store.dataset(id)
        if desc['kind'] == 'csv':
            path = Path(desc['path'])
            if not path.is_file() or file_hash(path) != desc.get('hash'):
                raise ValueError('DATASET_CHANGED: Kiểm tra tệp hoặc nhập lại dữ liệu.')
        elif desc['kind'] not in ('iris', 'diabetes'):
            raise ValueError('TABULAR_DATASET_REQUIRED')
        return {'id': id, 'hash': desc['hash']}

    @workspace.post('/api/v1/datasets/{id}/profile')
    async def dataset_profile(store: CurrentWorkspace, id:str,request:Request):
        body=await request.json();return enqueue(store, 'profile',dict(dataset=store.dataset(id),target=body.get('target','target'),library=body.get('library') is True))
    @workspace.post('/api/v1/datasets/import-splits')
    async def import_splits(store: CurrentWorkspace, request:Request):
        async with request.form(max_files=3,max_fields=8) as form:
            mode=str(form.get('mode','auto'));target=str(form.get('target','target'));task=str(form.get('task','classification'))
            required={'auto':{'train'},'manual':{'train','validation','test'},'external_test':{'train','test'},'external_validation':{'train','validation'},'validation_test':{'train','validation'}}
            files={key:form[key] for key in ['train','validation','test'] if form.get(key) and getattr(form[key],'filename',None)}
            if mode not in required or set(files)!=required[mode] or task not in ['classification','regression'] or not 1<=len(target)<=500:raise ValueError('SPLIT_FILES: Upload the files required by the selected mode.')
            extensions={Path(file.filename).suffix.lower() for file in files.values()}
            if len(extensions)!=1 or not extensions<={'.csv','.zip'} or extensions=={'.zip'} and task!='classification':raise ValueError('SPLIT_FORMAT: Use matching CSV files or image ZIPs. Images support classification.')
            fraction=float(form.get('holdout_test_fraction',.5))
            if not 0<fraction<1:raise ValueError('SPLIT_RATIO: Holdout test fraction must be between 0 and 1.')
            await check_upload(store, list(files.values()))
            identifier=uuid.uuid4().hex;folder=store.root/'datasets'/identifier;folder.mkdir(parents=True);paths={}
            try:
                for key,file in files.items():
                    path=folder/(key+next(iter(extensions)));total=0
                    with path.open('wb') as out:
                        while chunk:=await file.read(1024**2):
                            total+=len(chunk)
                            if total>100*1024**2:raise HTTPException(413,'Maximum 100 MB per split.')
                            out.write(chunk)
                    if not total:raise ValueError('SPLIT_EMPTY: Empty upload.')
                    paths[key]=str(path)
                spec=dict(directory=str(folder/'prepared'),files=paths,dataset_id=identifier,name=Path(files['train'].filename).stem+' - explicit splits',mode=mode,target=target,task=task,holdout_test_fraction=fraction)
                return enqueue(store, 'import',dict(dataset={'kind':'csv'},split_import=spec,target=target))
            except Exception:
                shutil.rmtree(folder,ignore_errors=True);raise
    @workspace.post('/api/v1/datasets/import')
    async def import_dataset(store: CurrentWorkspace, file:UploadFile=File(...)):
        ext=Path(file.filename or '').suffix.lower()
        if ext not in {'.csv','.zip'}:raise ValueError('FILE_TYPE: Chỉ nhận CSV hoặc ZIP ảnh.')
        await check_upload(store, [file])
        id=uuid.uuid4().hex;folder=store.root/'datasets'/id;folder.mkdir(parents=True)
        path=folder/('source'+ext);size=0
        try:
            with open(path,'wb') as f:
                while chunk:=await file.read(1024**2):
                    size+=len(chunk)
                    if size>100*1024**2:raise HTTPException(413,'Tối đa 100 MB mỗi lần nhập.')
                    f.write(chunk)
            if not size:raise ValueError('EMPTY_DATASET: File trống.')
            desc=dict(id=id,kind='csv' if ext=='.csv' else 'images',name=Path(file.filename).name,hash=file_hash(path),path=str(path if ext=='.csv' else folder/'images'))
            if ext=='.zip':desc['archive']=str(path)
            return enqueue(store, 'import',dict(dataset=desc))
        except Exception:
            shutil.rmtree(folder,ignore_errors=True);raise
    @workspace.post('/api/v1/datasets/folder')
    async def import_folder(store: CurrentWorkspace, request:Request):
        import zipfile
        from pathlib import PurePosixPath
        async with request.form(max_files=5000,max_fields=10) as form:
            uploads=form.getlist('files')
            if not uploads:raise ValueError('EMPTY_DATASET: Thư mục không có ảnh.')
            paths=[PurePosixPath(f.filename.replace('\\','/')) for f in uploads]
            strip_root=all(len(p.parts)>=3 for p in paths) and len({p.parts[0] for p in paths})==1
            await check_upload(store, uploads, archive=True)
            id=uuid.uuid4().hex;folder=store.root/'datasets'/id;folder.mkdir(parents=True)
            archive=folder/'source.zip';total=0
            try:
                with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_STORED) as z:
                    for upload,path in zip(uploads,paths):
                        parts=path.parts[1:] if strip_root else path.parts
                        if path.is_absolute() or len(parts)!=2 or any(part in ('.','..') or ':' in part for part in parts):raise ValueError('IMAGE_LAYOUT: Chọn thư mục chứa class_name/image.jpg.')
                        with z.open('/'.join(parts),'w') as dest:
                            while chunk:=await upload.read(1024**2):
                                total+=len(chunk)
                                if total>100*1024**2:raise HTTPException(413,'Tối đa 100 MB cho folder import; dùng ZIP cho cấu trúc lớn hơn.')
                                dest.write(chunk)
                desc=dict(id=id,kind='images',name='Image folder',path=str(folder/'images'),archive=str(archive),hash=file_hash(archive))
                return enqueue(store, 'import',dict(dataset=desc))
            except Exception:
                shutil.rmtree(folder,ignore_errors=True);raise
    @workspace.post('/api/v1/datasets/{id}/deduplicate')
    def deduplicate(store: CurrentWorkspace, id:str):
        source=store.dataset(id)
        if source['kind'] not in {'csv','iris'}:raise ValueError('Chỉ hỗ trợ xóa dòng trùng CSV/Iris ở Alpha.')
        new_id=uuid.uuid4().hex;folder=store.root/'datasets'/new_id;folder.mkdir(parents=True)
        descriptor=dict(id=new_id,kind='csv',name=source.get('name','Dataset')+' · deduplicated',path=str(folder/'data.csv'),parent_id=id)
        try:
            return enqueue(store, 'clean',dict(dataset=source,output_dataset=descriptor))
        except Exception:
            shutil.rmtree(folder,ignore_errors=True)
            raise
    @workspace.post('/api/v1/preview')
    def transform_preview(store: CurrentWorkspace, project:Project):
        return enqueue(store, 'preview',dict(project=resolve(project),dataset=project_dataset(store, project)))
    @workspace.post('/api/v1/explain')
    def explain(store: CurrentWorkspace):return enqueue(store, 'explain',{})
    @workspace.post('/api/v1/datasets/cifar10/download')
    def download_cifar(store: CurrentWorkspace):
        if not system_status(store)['engine_torch']:raise ValueError('PYTORCH_REQUIRED: Cài PyTorch trước khi tải CIFAR-10.')
        return enqueue(store, 'download',dict(dataset=dict(id='cifar10',kind='cifar10',name='CIFAR-10',hash='cifar10-official-torchvision-md5',path=str(store.root/'datasets'/(store.owner_id or '')/'cifar10'))))
    @workspace.get('/api/v1/datasets/{id}/image')
    def dataset_image(store: CurrentWorkspace, id:str,name:str):
        desc=store.dataset(id)
        if desc['kind']!='images':raise HTTPException(404)
        path=safe_child(desc['path'],name)
        if not path.is_file():raise HTTPException(404)
        return FileResponse(path)
    @maintenance.post('/api/v1/local/csv-preflight')
    def csv_preflight(store: CurrentWorkspace, project: Project):
        desc = project_dataset(store, project)
        if desc['kind'] != 'csv':
            raise ValueError('PREFLIGHT_CSV_REQUIRED')
        return enqueue(store, 'profile', dict(dataset=desc, target=project.data.target,
                       project=resolve(project), library=True, preflight=True))

    @workspace.post('/api/v1/runs')
    def submit_run(store: CurrentWorkspace, submission: RunInput):
        body=submission.model_dump()
        if read_json(store.root/'setup.json',{}).get('state')=='RUNNING':raise Conflict('Đang cài môi trường, vui lòng chờ.')
        saved=store.project(body['project_id'])
        if saved['revision']!=body['revision']:raise Conflict('Phiên bản project đã thay đổi. Lưu/tải lại trước khi train.')
        project=Project.model_validate(saved['project']);resolved=resolve(project)
        if project.backend=='torch' and not system_status(store)['engine_torch']:raise ValueError('PYTORCH_REQUIRED: Mở Máy & cài đặt để bổ sung PyTorch (Auto GPU/CPU).')
        desc=project_dataset(store, project)
        if shutil.disk_usage(store.root).free<250*1024**2:raise ValueError('DISK_FULL: Cần tối thiểu 250 MB trống để chạy.')
        spec=dict(project=resolved,dataset=desc,project_revision=saved['revision'])
        parent=body.get('resume_from')
        if parent:
            previous=store.job(parent)
            if project.backend!='torch':raise ValueError('RESUME_UNSUPPORTED: Mô hình scikit-learn huấn luyện một bước và không hỗ trợ tiếp tục từ checkpoint.')
            if previous['kind']!='train' or previous['project_id']!=saved['id']:
                raise Conflict('Lượt chạy không thuộc dự án này.')
            if previous['state'] not in {'FAILED','INTERRUPTED','CANCELLED','COMPLETED'}:raise Conflict('Run trước chưa dừng.')
            prev_cfg=read_json(supervisor.directory(parent)/'config.json',{}) or {}
            prev_epochs=prev_cfg.get('training',{}).get('epochs')
            if previous['state']=='COMPLETED' and isinstance(prev_epochs,int) and project.training.epochs<=prev_epochs:
                raise ValueError(f'RESUME_COMPLETED: Lần chạy trước đã hoàn tất {prev_epochs} epoch. Hãy tăng số epochs lớn hơn {prev_epochs} hoặc tạo lần chạy mới.')
            checkpoint=supervisor.directory(parent)/'last.pt'
            if not checkpoint.is_file():raise ValueError('NO_CHECKPOINT: Chưa có checkpoint epoch để resume.')
            spec.update(resume=str(checkpoint),resume_hash=file_hash(checkpoint))
        job=supervisor.submit(store, 'train',spec,saved['id'],parent,body.get('idempotency_key'))
        out=supervisor.directory(job['id'])
        if not (out/'ready').exists():
            try:
                compile_project(project,out/'compiled-project');supervisor.ready(job['id'])
            except Exception as e:
                store.state(job['id'],'FAILED','Không thể chuẩn bị file thực thi.')
                raise ValueError('STAGING_FAILED: Không thể ghi file thực thi. Kiểm tra dung lượng và quyền ghi workspace.') from e
        return job
    def _summarize_job(job: dict) -> dict:
        summary = {key: value for key, value in job.items() if key != "spec"}
        spec = job.get("spec") or {}
        if job["kind"] in ("profile", "import"):
            summary["dataset_id"] = (spec.get("dataset") or {}).get("id") or (spec.get("split_import") or {}).get("dataset_id")
        if job["kind"] == "task_train":
            summary["name"] = (spec.get("config") or {}).get("name")
        elif job["kind"] == "offline_bundle":
            summary["profile"] = spec.get("profile")
            if job["state"] == "COMPLETED":
                res = read_json(supervisor.directory(job["id"]) / "result.json") or {}
                for k in ("sha256", "bytes", "platform", "architecture"):
                    if k in res:
                        summary[k] = res[k]
        elif job["kind"] == "backup" and job["state"] == "COMPLETED":
            res = read_json(supervisor.directory(job["id"]) / "result.json") or {}
            for k in ("sha256", "bytes"):
                if k in res:
                    summary[k] = res[k]
        elif job["kind"] == "exploration":
            cfg = spec.get("config") or {}
            ds = spec.get("dataset") or {}
            summary["method"] = cfg.get("method")
            summary["projection"] = cfg.get("projection")
            summary["dataset_id"] = cfg.get("dataset_id")
            summary["dataset_name"] = ds.get("name") or cfg.get("dataset_id")
        elif job["kind"] == "train":
            proj = spec.get("project") or {}
            ds = spec.get("dataset") or {}
            summary["project_revision"] = spec.get("project_revision")
            summary["task"] = proj.get("task")
            summary["backend"] = proj.get("backend")
            summary["dataset_id"] = ds.get("id") or (proj.get("data") or {}).get("dataset_id")
            summary["dataset_name"] = ds.get("name") or summary["dataset_id"]
            model_graph = next((g for g in proj.get("graphs", []) if g.get("kind") == "model"), None)
            summary["model_type"] = "PyTorch" if proj.get("backend") == "torch" else (model_graph["nodes"][0]["type"] if model_graph and model_graph.get("nodes") else None)
            data_cfg = proj.get("data") or {}
            if ds.get("split_counts"):
                sc = ds["split_counts"]
                summary["split_summary"] = f"{sc.get('train', 0)}/{sc.get('validation', 0)}/{sc.get('test', 0)}"
            elif all(k in data_cfg for k in ("train", "validation", "test")):
                summary["split_summary"] = f"{round(data_cfg['train']*100)}/{round(data_cfg['validation']*100)}/{round(data_cfg['test']*100)}%"
        return summary

    @workspace.get('/api/v1/runs')
    def runs(store: CurrentWorkspace):
        return [_summarize_job(job) for job in store.jobs()]

    @workspace.get('/api/v1/runs/history')
    def runs_history(
        store: CurrentWorkspace,
        kind: list[str] | None = Query(default=None),
        project_id: str | None = None,
        state: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ):
        kinds: list[str] = []
        for item in kind or []:
            for part in item.split(","):
                part = part.strip()
                if part:
                    kinds.append(part)
        if kind is not None and not kinds:
            raise ValueError("INVALID_KIND: Bộ lọc loại tác vụ không hợp lệ.")
        page = store.jobs_page(
            kinds=kinds or None,
            project_id=project_id,
            state=state,
            limit=limit,
            cursor=cursor,
        )
        return {
            "items": [_summarize_job(job) for job in page["items"]],
            "total": page["total"],
            "has_more": page["has_more"],
            "next_cursor": page["next_cursor"],
        }

    @workspace.get('/api/v1/runs/{id}')
    def run(store: CurrentWorkspace, id:str):
        job=store.job(id);out=supervisor.directory(id)
        export_ready=(store.root/'exports'/f'{id}.zip').is_file()
        return dict(**job,export_ready=export_ready,manifest=read_run_manifest(store,job,out),evaluation=read_json(out/'evaluation.json'),test_evaluation=read_json(out/'test-evaluation.json'),test_history=read_json(out/'test-history.json'),result=read_json(out/'result.json'),study=read_json(out/'study.json'),history=read_json(out/'history.json'),predictions=read_json(out/'predictions.json'))
    @workspace.post('/api/v1/runs/{id}/study')
    async def submit_study(store: CurrentWorkspace, id:str,request:Request):
        import copy,math,random
        previous=store.job(id)
        if previous['kind']!='train' or previous['state']!='COMPLETED' or previous['spec']['project']['backend']!='sklearn':raise Conflict('Chọn run scikit-learn đã hoàn tất để kiểm tra chéo.')
        try:
            body = await request.json()
        except (ValueError, UnicodeError) as exc:
            raise ValueError('STUDY_OPTIONS_INVALID') from exc
        if not isinstance(body, dict):
            raise ValueError('STUDY_OPTIONS_INVALID')
        folds=body.get('folds',5);budget=body.get('budget_seconds',120);trials=body.get('trials',10)
        if type(folds) is not int or not 2<=folds<=10 or type(trials) is not int or not 1<=trials<=20 or type(budget) is not int or not 10<=budget<=1800:raise ValueError('STUDY_LIMIT: folds 2–10, trials 1–20, budget 10–1800 giây.')
        mode=body.get('mode','cv');metric=body.get('metric','r2_mean' if previous['spec']['project'].get('task')=='regression' else 'accuracy_mean')
        if not isinstance(mode, str) or not isinstance(metric, str):
            raise ValueError('STUDY_OPTIONS_INVALID')
        if mode not in {'cv','search'} or metric not in {'accuracy_mean','macro_f1_mean','r2_mean','neg_rmse_mean'}:raise ValueError('STUDY_OPTIONS_INVALID')
        base=Project.model_validate({k:v for k,v in previous['spec']['project'].items() if k in Project.model_fields})
        if (base.task=='regression')!=(metric in {'r2_mean','neg_rmse_mean'}):raise ValueError('STUDY_METRIC: Tiêu chí không phù hợp với loại bài toán.')
        node=next(g for g in base.graphs if g.kind=='model').nodes[0]
        space=body.get('space',{}) if mode=='search' else {}
        if not isinstance(space,dict) or len(space)>5:raise ValueError('SEARCH_SPACE: Tối đa 5 tham số.')
        for key,values in space.items():
            if key not in REGISTRY[node.type]['params'] or not isinstance(values,list) or not 1<=len(values)<=10:raise ValueError('SEARCH_SPACE: Mỗi tham số hợp lệ cần 1–10 lựa chọn.')
        keys=sorted(space);count=math.prod(len(space[k]) for k in keys)
        indices=random.Random(base.training.seed).sample(range(count),min(trials,count))
        candidates=[]
        for index in indices:
            candidate=copy.deepcopy(base);params=next(g for g in candidate.graphs if g.kind=='model').nodes[0].params
            for key in reversed(keys):
                choices=space[key];params[key]=choices[index%len(choices)];index//=len(choices)
            candidates.append(resolve(candidate))
        return enqueue(store, 'study',dict(project=previous['spec']['project'],dataset=previous['spec']['dataset'],estimator=node.type,mode=mode,metric=metric,folds=folds,budget_seconds=budget,timeout_seconds=budget+10,candidates=candidates,run_directory=str(supervisor.directory(id)),source_run=id),previous['project_id'],id)
    @workspace.post('/api/v1/runs/{id}/cancel', dependencies=[Depends(require_resource_owner('run'))])
    def cancel(store: CurrentWorkspace, id:str):return supervisor.cancel(store, id)
    @workspace.post('/api/v1/runs/{id}/stop')
    def stop(store: CurrentWorkspace, id:str):
        j=store.job(id)
        if j['kind']!='train' or j['spec']['project']['backend']!='torch':raise ValueError('STOP_UNSUPPORTED: Tác vụ này dùng Hủy.')
        return supervisor.cancel(store, id,True)
    @workspace.get('/api/v1/runs/{id}/events')
    def events(store: CurrentWorkspace, request: Request, id:str,after_seq:int=0,stream:bool=False):
        store.job(id);path=supervisor.directory(id)/'events.jsonl'
        def read(after):
            if not path.exists():return []
            lines=[]
            with open(path,encoding='utf-8') as f:
                for line in f:
                    try:
                        e=json.loads(line)
                        if e['seq']>after:lines.append(e)
                    except json.JSONDecodeError:break
            return lines
        if not stream:return read(after_seq)
        async def generate():
            seq=after_seq
            while True:
                if accounts:
                    try:
                        current = await run_in_threadpool(current_workspace, request)
                    except AuthError:
                        break
                    if current.owner_id != store.owner_id:
                        break
                for event in read(seq):
                    seq=event['seq'];yield f"id: {seq}\ndata: {json.dumps(event,ensure_ascii=False)}\n\n"
                try:
                    if store.job(id)['state'] in TERMINAL:break
                except KeyError:
                    break
                yield ': heartbeat\n\n';await asyncio.sleep(0.7)
        return StreamingResponse(generate(),media_type='text/event-stream',headers={'Cache-Control':'no-cache'})
    @workspace.post('/api/v1/runs/{id}/evaluate-test')
    def test_evaluate(store: CurrentWorkspace, id:str):
        j=store.job(id)
        if j['kind']!='train' or j['state']!='COMPLETED':raise Conflict('Chờ training hoàn tất trước khi đánh giá test.')
        return enqueue(store, 'evaluate',dict(**j['spec'],run_directory=str(supervisor.directory(id))),j['project_id'],id)
    @workspace.post('/api/v1/runs/{id}/inference')
    async def predict(store: CurrentWorkspace, id:str,request:Request):
        j=store.job(id)
        if j['kind']!='train' or j['state']!='COMPLETED':raise Conflict('Chờ training hoàn tất.')
        body = await request.json()
        if not isinstance(body, dict) or ('sample' in body and body['sample'] is None):
            raise ValueError('INFERENCE_INPUT: Mẫu JSON không được là null.')
        if 'row_errors' in body and type(body['row_errors']) is not bool:
            raise ValueError('INFERENCE_INPUT: row_errors phải là giá trị boolean.')
        sample = body.get('sample')
        proj_spec = j['spec']['project']
        tabular = proj_spec['backend'] == 'sklearn' or effective_input_mode(proj_spec) != 'image'
        if sample is not None and len(canonical(sample).encode('utf-8')) > 4 * 1024 * 1024:
            raise ValueError('INFERENCE_BATCH_LIMIT: Kích thước lô dự đoán vượt quá 4 MiB.')
        spec = dict(run_directory=str(supervisor.directory(id)), sample=sample)
        # Batch CSV inference opts into per-row errors in 128-row chunks (local and accounts).
        # Ordinary JSON requests keep all-or-nothing validation and omitted-sample demo.
        if body.get('row_errors') is True:
            if (not tabular or not isinstance(sample, list)
                    or not 1 <= len(sample) <= 128 or not all(isinstance(row, dict) for row in sample)):
                raise ValueError('INFERENCE_INPUT: Cần từ 1 đến 128 mẫu bảng.')
            spec['row_errors'] = True
        elif sample is not None and (
            proj_spec['backend'] == 'sklearn'
            or isinstance(sample, dict)
            or (isinstance(sample, list) and sample and isinstance(sample[0], dict))
        ):
            if not tabular:
                raise ValueError('INFERENCE_INPUT: Mẫu dạng cột chỉ dùng cho dữ liệu bảng hoặc chuỗi 1D.')
            if isinstance(sample, list) and len(sample) > 512:
                raise ValueError('INFERENCE_BATCH_LIMIT: Tối đa 512 mẫu mỗi yêu cầu dự đoán.')
            from .engine.tabular_inference import validate_rows
            manifest = read_run_manifest(store, j, supervisor.directory(id))
            validate_rows(sample, manifest['features'], manifest.get('feature_dtypes', {}))
        elif sample is not None and sample == []:
            raise ValueError('INFERENCE_INPUT: Cần ít nhất một mẫu.')
        return enqueue(store, 'inference', spec, j['project_id'], id)
    @workspace.post('/api/v1/runs/{id}/feature-maps')
    async def feature_maps(store: CurrentWorkspace, id:str,request:Request):
        j=store.job(id)
        if j['kind']!='train' or j['state']!='COMPLETED':raise Conflict('Chọn run PyTorch hoàn tất.')
        body=await request.json()
        return enqueue(store, 'feature_maps',dict(run_directory=str(supervisor.directory(id)),layer=body.get('layer')),j['project_id'],id)
    @workspace.get("/api/v1/runs/{id}/model-card.{extension}")
    def download_model_card(store: CurrentWorkspace, id: str, extension: str, lang: str = "vi"):
        from fastapi.responses import PlainTextResponse
        from .model_card import build_card, markdown

        job = store.job(id)
        if job["kind"] != "train" or job["state"] != "COMPLETED":
            raise Conflict("Chỉ xuất lần train hoàn tất.")
        if extension not in ("md", "json") or lang not in ("vi", "en"):
            raise HTTPException(404)
        card = build_card(supervisor.directory(id), lang)
        headers = {"Content-Disposition": f'attachment; filename="model-card.{extension}"',
                   "Cache-Control": "private, no-store"}
        if extension == "json":
            return JSONResponse(card, headers=headers)
        return PlainTextResponse(markdown(card, lang), media_type="text/markdown", headers=headers)

    @workspace.post('/api/v1/runs/{id}/export')
    async def export(store: CurrentWorkspace, id:str):
        j=store.job(id)
        if j['kind']!='train' or j['state']!='COMPLETED':raise Conflict('Chỉ xuất lần train hoàn tất.')
        return enqueue(store, 'export',dict(run_directory=str(supervisor.directory(id)),output_directory=str(store.root/'exports'/id)),j['project_id'],id)
    @workspace.get('/api/v1/runs/{id}/download')
    def download(store: CurrentWorkspace, id:str):
        store.job(id);p=store.root/'exports'/f'{id}.zip'
        if not p.exists():raise HTTPException(404)
        return FileResponse(p,filename=f'NeuroStudio-{id[:8]}.zip')
    @workspace.get('/api/v1/runs/{id}/metrics.csv')
    def metrics_csv(store: CurrentWorkspace, id:str):
        import csv,io
        store.job(id);path=supervisor.directory(id)/'events.jsonl';rows=[]
        if path.exists():
            for line in path.read_text(encoding='utf-8').splitlines():
                try:
                    e=json.loads(line)
                    if e['type']=='metric':
                        flat={}
                        for k,v in e['data'].items():
                            if isinstance(v,dict):
                                for sk,sv in v.items():flat[f'{k}_{sk}']=sv
                            else:flat[k]=v
                        rows.append(flat)
                except json.JSONDecodeError:pass
        buffer=io.StringIO();writer=csv.DictWriter(buffer,fieldnames=sorted({k for row in rows for k in row}));writer.writeheader();writer.writerows(rows)
        return StreamingResponse(iter([buffer.getvalue()]),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=metrics.csv'})
    @workspace.get('/api/v1/curriculum')
    def curriculum():
        return read_json(Path(__file__).with_name('curriculum.json'))
    @workspace.put('/api/v1/learning/{id}')
    async def learning(store: CurrentWorkspace, id:str,request:Request):
        body=await request.json()
        account_data.validate_progress(id, body)
        store.save_progress(id, body)
        return body
    @workspace.get('/api/v1/learning')
    def learning_progress(store: CurrentWorkspace):
        return store.progress()
    @maintenance.post('/api/v1/system/setup')
    async def setup(request:Request):
        from .setup import start_setup
        body=await request.json()
        with supervisor.operation_lock:
            if bool(store.pending_jobs()):raise Conflict('Dừng hoặc chờ các tác vụ trước khi sửa môi trường.')
            return start_setup(store.root,body.get('profile','cpu'),supervisor)
    @maintenance.post('/api/v1/system/backup')
    def workspace_backup(store: CurrentWorkspace):
        id=uuid.uuid4().hex
        return enqueue(store, 'backup',dict(root=str(store.root),destination=str(store.root/'backups'/f'{id}.zip')))
    @maintenance.get('/api/v1/system/backups/{id}/download')
    def backup_download(store: CurrentWorkspace, id:str):
        j=store.job(id)
        if j['kind']!='backup' or j['state']!='COMPLETED':raise Conflict('Backup chưa sẵn sàng.')
        result=read_json(supervisor.directory(id)/'result.json')
        return FileResponse(result['path'],filename=f'NeuroStudio-workspace-{id[:8]}.zip')
    @maintenance.post('/api/v1/system/backups/{id}/restore')
    def restore_backup(store: CurrentWorkspace, id:str):
        j=store.job(id)
        if j['kind']!='backup' or j['state']!='COMPLETED':raise Conflict('Backup chưa sẵn sàng.')
        result=read_json(supervisor.directory(id)/'result.json')
        dest=store.root.parent/('NeuroStudio-restored-'+uuid.uuid4().hex[:8])
        return enqueue(store, 'restore',dict(archive=result['path'],sha256=result['sha256'],destination=str(dest)))
    @maintenance.get('/api/v1/system/environments')
    def environments():
        return dict(active=read_json(store.root/'engine.json'),previous=read_json(store.root/'engine-history.json',[]))
    @maintenance.post('/api/v1/system/environments/activate')
    async def activate_environment(request:Request):
        body=await request.json()
        with supervisor.operation_lock:
            if bool(store.pending_jobs()) or read_json(store.root/'setup.json',{}).get('state')=='RUNNING':raise Conflict('Chờ các tác vụ hoàn tất trước khi đổi môi trường.')
            history=read_json(store.root/'engine-history.json',[])
            index=body.get('index')
            if type(index) is not int or not 0<=index<len(history):raise ValueError('ENVIRONMENT_NOT_FOUND')
            selected=history[index]
            if not Path(selected['python']).is_file():raise ValueError('ENVIRONMENT_MISSING: Cài lại profile này.')
            active=read_json(store.root/'engine.json')
            if active and active not in history:history.append(active)
            atomic_json(store.root/'engine-history.json',history);atomic_json(store.root/'engine.json',selected)
            supervisor.engine_python=selected['python']
            return selected
    @maintenance.get('/api/v1/local/state')
    def get_local_state():
        return read_json(store.root/'settings.json',{})
    @maintenance.put('/api/v1/local/state')
    async def put_local_state(request:Request):
        body=await request.json()
        if not isinstance(body,dict):raise ValueError('INVALID_STATE')
        current=read_json(store.root/'settings.json',{})
        if not isinstance(current,dict):current={}
        if isinstance(body.get('last_project_id'),str):current['last_project_id']=body['last_project_id']
        if isinstance(body.get('last_lesson_id'),str):current['last_lesson_id']=body['last_lesson_id']
        if isinstance(body.get('project_labs'),dict):
            labs=dict(current.get('project_labs') or {})
            for pid,step in body['project_labs'].items():
                if isinstance(pid,str) and isinstance(step,int) and 0<=step<=4:labs[pid]=step
            current['project_labs']=labs
        atomic_json(store.root/'settings.json',current)
        return current
    @maintenance.get('/api/v1/system/diagnostics')
    def diagnostics():
        # Excludes datasets, serialized artifacts, task paths, local home paths and session credentials.
        payload=dict(version=__version__,build=get_build_info(),jobs=[dict(id=j['id'],kind=j['kind'],state=j['state'],created=j['created']) for j in store.jobs()],setup=read_json(store.root/'setup.json',{}),redacted=True)
        return sanitize_diagnostics(payload,store.root)
    app.include_router(workspace)
    from .automl import routes as automl_routes
    maintenance.include_router(automl_routes(store, supervisor, enable_jobs=True))
    maintenance.include_router(restore_file_routes(store, enqueue))
    maintenance.include_router(experiments.legacy_local_router)
    app.include_router(maintenance)
    static=Path(__file__).with_name('static')
    if static.exists():app.mount('/',StaticFiles(directory=static,html=True),name='web')
    return app
