"""Deterministic, local-only bounded AutoML plans and jobs."""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import random
import re
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .build_info import get_build_info
from .core.schema import Project
from .core.validation import resolve
from .storage import Conflict
from .util import atomic_json, read_json
from .engine.portable import verify_dataset

SPACE = {
    'LogisticRegression': [{'C': value} for value in [.1, 1., 10.]],
    'DecisionTree': [{'max_depth': value} for value in [3, 6, 0]],
    'RandomForest': [{'n_estimators': n, 'max_depth': depth} for n in [50, 100] for depth in [5, 0]],
    'Ridge': [{'alpha': value} for value in [.1, 1., 10.]],
    'DecisionTreeRegressor': [{'max_depth': value} for value in [3, 6, 0]],
    'RandomForestRegressor': [{'n_estimators': n, 'max_depth': depth} for n in [50, 100] for depth in [5, 0]],
}
FAMILIES = Literal['LogisticRegression', 'DecisionTree', 'RandomForest', 'Ridge', 'DecisionTreeRegressor', 'RandomForestRegressor']


def finalize_report(job, directory, reason, elapsed_seconds=None):
    """Seal a partial report after its worker has stopped, including recovery.

    A blocked fit cannot run the engine's finally block when it is killed.
    Keep completed folds and the last eligible best; never promote a partial fit.
    """
    if job['kind'] != 'automl':
        return
    path = Path(directory) / 'result.json'
    try:
        report = read_json(path)
        if not isinstance(report, dict) or report.get('schema_version') != 1 or report.get('plan') != job['spec'].get('plan'):
            return
        report['reason'] = reason
        for trial in report.get('candidates', []):
            if trial.get('state') == 'RUNNING':
                trial.update(state='PARTIAL', mean=None, std=None)
        if elapsed_seconds is not None:
            report['elapsed_seconds'] = max(report.get('elapsed_seconds', 0), elapsed_seconds)
        atomic_json(path, report)
    except (OSError, ValueError, TypeError, AttributeError):
        # A corrupt/read-only report must not prevent recovery of the queue.
        import logging
        logging.getLogger(__name__).warning('Could not finalize the interrupted AutoML report')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


class PlanInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_run: str = Field(pattern=r'^[a-f0-9]{32}$')
    families: list[FAMILIES] = Field(min_length=2, max_length=3)
    metric: Literal['accuracy_mean', 'macro_f1_mean', 'r2_mean', 'neg_rmse_mean']
    folds: int = Field(default=3, strict=True, ge=2, le=5)
    candidates: int = Field(default=6, strict=True, ge=2, le=12)
    budget_seconds: int = Field(default=120, strict=True, ge=10, le=600)

    @model_validator(mode='after')
    def unique_families(self):
        if len(set(self.families)) != len(self.families) or self.candidates < len(self.families):
            raise ValueError('AUTOML_FAMILIES')
        return self


class JobInput(PlanInput):
    plan_hash: str = Field(pattern=r'^[a-f0-9]{64}$')
    idempotency_key: str = Field(min_length=1, max_length=128)


def candidate_project(source, candidate):
    project = deepcopy(source)
    model = next(graph for graph in project['graphs'] if graph['kind'] == 'model')
    if len(model['nodes']) != 1:
        raise ValueError('AUTOML_MODEL_GRAPH')
    node = model['nodes'][0]
    node.update(type=candidate['family'], params=candidate['parameters'], version=1)
    project['training'].update(device='cpu', cpu_threads=1)
    return resolve(Project.model_validate({key: value for key, value in project.items() if key in Project.model_fields}))


def make_plan(store, directory, request):
    source = store.job(request.source_run)
    spec = source['spec']
    project = spec.get('project', {})
    manifest = read_json(Path(directory) / request.source_run / 'manifest.json', {})
    if source['kind'] != 'train' or source['state'] != 'COMPLETED' or project.get('backend') != 'sklearn' or spec.get('dataset', {}).get('kind') not in {'csv', 'iris', 'diabetes'}:
        raise ValueError('AUTOML_SOURCE')
    data_digest = manifest.get('dataset_sha256') or manifest.get('dataset_hash')
    if not re.fullmatch('[a-f0-9]{64}', str(manifest.get('split_hash', ''))) or not re.fullmatch('[a-f0-9]{64}', str(data_digest)) or not manifest.get('features'):
        raise ValueError('AUTOML_MANIFEST')
    regression = project.get('task') == 'regression'
    allowed = set(list(SPACE)[3:] if regression else list(SPACE)[:3])
    metrics = {'r2_mean', 'neg_rmse_mean'} if regression else {'accuracy_mean', 'macro_f1_mean'}
    if not set(request.families) <= allowed or request.metric not in metrics:
        raise ValueError('AUTOML_TASK')
    families = sorted(request.families)
    randomizer = random.Random(project['training']['seed'])
    grids = {family: deepcopy(SPACE[family]) for family in families}
    for grid in grids.values():
        randomizer.shuffle(grid)
    candidates = []
    for index in range(max(map(len, grids.values()))):
        for family in families:
            if index >= len(grids[family]) or len(candidates) >= request.candidates:
                continue
            item = dict(family=family, parameters=grids[family][index])
            item['candidate_id'] = digest(item)[:16]
            # Validate complete defaults for this family through the registry.
            resolved = candidate_project(project, item)
            item['parameters'] = next(g for g in resolved['graphs'] if g['kind'] == 'model')['nodes'][0]['params']
            candidates.append(item)
    plan = dict(schema_version=1, space_version=1, source_run=source['id'],
                project_id=source['project_id'], revision=spec.get('project_revision'),
                dataset_hash=data_digest, split_hash=manifest['split_hash'],
                source_spec_hash=digest(project), seed=project['training']['seed'],
                task=project.get('task', 'classification'), target=project['data']['target'],
                features=manifest['features'], metric=request.metric, direction='maximize',
                folds=request.folds, budget_seconds=request.budget_seconds,
                candidates=candidates, max_fits=len(candidates)*request.folds,
                build=get_build_info()['build_id'],
                warnings=['BUDGET_MAY_STOP_EARLY'] + (['SPACE_EXHAUSTED'] if len(candidates) < request.candidates else []))
    plan['plan_hash'] = digest(plan)
    return plan


class CopyInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    candidate_id: str = Field(pattern=r'^[a-f0-9]{16}$')
    name: str = Field(min_length=1, max_length=120)
    idempotency_key: str = Field(min_length=1, max_length=128)
    allow_partial: bool = Field(default=False, strict=True)


def complete_candidate_folds(trial, expected, count):
    """A completed trial must cover each declared fold exactly once."""
    def numbered(items):
        if not isinstance(items, list) or len(items) != count:
            return None
        by_id = {}
        for fold in items:
            if not isinstance(fold, dict) or type(fold.get('fold')) is not int:
                return None
            number = fold['fold']
            if number not in range(1, count + 1) or number in by_id:
                return None
            by_id[number] = fold
        return by_id

    declared, observed = numbered(expected), numbered(trial.get('folds'))
    if declared is None or observed is None:
        return False
    if type(trial.get('mean')) not in (int, float) or not math.isfinite(trial['mean']):
        return False
    for number, fold in observed.items():
        reference = declared[number]
        for key in ('train_count', 'validation_count'):
            if type(reference.get(key)) is not int or reference[key] <= 0 or type(fold.get(key)) is not int or fold[key] != reference[key]:
                return False
        for key in ('train_hash', 'validation_hash'):
            value = reference.get(key)
            if not isinstance(value, str) or len(value) != 64 or any(char not in '0123456789abcdef' for char in value) or fold.get(key) != value:
                return False
        if type(fold.get('score')) not in (int, float) or not math.isfinite(fold['score']):
            return False
    return True


def routes(store, supervisor, *, enable_jobs=False):
    router = APIRouter(prefix='/api/v1/local/automl')

    @router.post('/plan')
    def plan(body: PlanInput):
        return make_plan(store, store.root / 'runs', body)

    if enable_jobs:
        @router.post('/jobs')
        def submit(body: JobInput):
            intent = PlanInput.model_validate(body.model_dump(include=set(PlanInput.model_fields)))
            current = make_plan(store, store.root / 'runs', intent)
            if current['plan_hash'] != body.plan_hash:
                raise Conflict('AUTOML_PLAN_CHANGED')
            source = store.job(body.source_run)
            job = supervisor.submit(store, 'automl', dict(plan=current, source_spec=source['spec'],
                source_directory=str(store.root / 'runs' / source['id']), timeout_seconds=body.budget_seconds+3),
                source['project_id'], source['id'], 'automl-'+body.idempotency_key)
            supervisor.ready(job['id'])
            return job
    @router.post('/jobs/{identifier}/copy')
    def copy_candidate(identifier: str, body: CopyInput):
        job = store.job(identifier)
        if job['kind'] != 'automl' or job['state'] not in {'COMPLETED', 'CANCELLED', 'INTERRUPTED', 'FAILED'}:
            raise ValueError('AUTOML_REPORT_NOT_FINAL')
        report = read_json(store.root / 'runs' / identifier / 'result.json', {})
        if report.get('schema_version') != 1 or report.get('plan') != job['spec'].get('plan'):
            raise ValueError('AUTOML_REPORT_SCHEMA')
        if (job['state'] != 'COMPLETED' or report.get('reason') != 'COMPLETED') and not body.allow_partial:
            raise Conflict('AUTOML_PARTIAL_CONFIRMATION')
        trial = next((trial for trial in report.get('candidates', []) if trial.get('candidate_id') == body.candidate_id), None)
        candidate = next((item for item in job['spec']['plan']['candidates'] if item['candidate_id'] == body.candidate_id), None)
        if not trial or trial.get('state') != 'COMPLETED' or not candidate:
            raise ValueError('AUTOML_CANDIDATE_INCOMPLETE')
        if not complete_candidate_folds(trial, report.get('folds'), job['spec']['plan']['folds']):
            raise ValueError('AUTOML_CANDIDATE_INCOMPLETE')
        spec = job['spec']['source_spec']
        source = store.job(job['parent_id'])
        if source['spec'] != spec or source['kind'] != 'train' or digest(spec['project']) != job['spec']['plan']['source_spec_hash']:
            raise Conflict('AUTOML_SOURCE_CHANGED')
        verify_dataset(spec['dataset'])
        project = candidate_project(spec['project'], candidate)
        project = Project.model_validate({key:value for key,value in project.items() if key in Project.model_fields}).model_dump()
        project['name'] = body.name
        return store.create_local_copy_once(project, key='automl-copy-'+body.idempotency_key, source_job=identifier, candidate=body.candidate_id)

    return router
