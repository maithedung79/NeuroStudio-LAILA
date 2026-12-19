"""Mixed CSV/manual split contracts and independent CV scores (#142/#143)."""

from copy import deepcopy
import hashlib
import json

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
from pydantic import ValidationError
import pytest

from neurostudio.api import create_app
from neurostudio.automl import PlanInput, make_plan
from neurostudio.core.templates import template
from neurostudio.core.validation import resolve
from neurostudio.engine.automl import automl
from neurostudio.engine.portable import train
from neurostudio.engine.split_import import build
from neurostudio.storage import Store
from neurostudio.util import file_hash, read_json


def mixed_source(root, regression=False, manual=False):
    store = Store(root/'workspace')
    frame = pd.DataFrame({
        'row_id': np.arange(120),
        'amount': [np.nan if i % 17 == 0 else i * 2.5 for i in range(120)],
        'category': [None if i % 19 == 0 else f'private-{i}' for i in range(120)],
        'target': [2*i + i % 3 if regression else i % 2 for i in range(120)],
    })
    if manual:
        files = {}
        for name, rows in {'train': slice(0, 84), 'validation': slice(84, 102), 'test': slice(102, 120)}.items():
            path = root/(name+'.csv')
            frame.iloc[rows].to_csv(path, index=False)
            files[name] = str(path)
        desc = build(dict(directory=str(root/'prepared'), files=files, dataset_id='a'*32,
                          name='Mixed manual CSV', mode='manual', task='regression' if regression else 'classification', target='target'))
    else:
        path = root/'mixed.csv'
        frame.to_csv(path, index=False)
        desc = dict(id='a'*32, kind='csv', name='Mixed CSV', path=str(path), hash=file_hash(path))
    store.save_dataset(desc['id'], desc)
    config = template('regression' if regression else 'iris')
    config.data.dataset_id = desc['id']
    config.data.features = ['row_id', 'amount', 'category']
    config.classes = 2
    record = store.create(config.model_dump())
    project = resolve(config)
    spec = dict(project=project, dataset=desc, project_revision=record['revision'])
    source = store.enqueue('train', spec, project_id=record['id'])
    out = store.root/'runs'/source['id']
    train(project, desc, out)
    store.state(source['id'], 'COMPLETED')
    intent = PlanInput(source_run=source['id'], families=['DecisionTreeRegressor', 'Ridge'] if regression else ['DecisionTree', 'LogisticRegression'],
                       metric='neg_rmse_mean' if regression else 'accuracy_mean', candidates=2, folds=3, budget_seconds=30)
    plan = make_plan(store, store.root/'runs', intent)
    task = dict(plan=plan, source_spec=spec, source_directory=str(out))
    return store, intent, task, frame


@pytest.mark.parametrize('regression', [False, True])
@pytest.mark.parametrize('manual', [False, True])
def test_real_mixed_csv_plan_is_repeatable_private_and_read_only(tmp_path, regression, manual):
    store, intent, task, _ = mixed_source(tmp_path, regression, manual)
    jobs, projects = store.jobs(), store.projects()
    baseline = {str(path.relative_to(store.root)): file_hash(path) for path in (store.root/'runs').rglob('*') if path.is_file()}
    with TestClient(create_app(store.root, start_worker=False), base_url='http://localhost') as client:
        client.get('/api/v1/session')
        client.headers['X-NeuroStudio'] = client.app.state.token
        plans = [client.post('/api/v1/local/automl/plan', json=intent.model_dump()) for _ in range(10)]
        assert all(item.status_code == 200 for item in plans)
        assert all(item.json() == task['plan'] for item in plans)
    assert store.jobs() == jobs and store.projects() == projects
    assert baseline == {str(path.relative_to(store.root)): file_hash(path) for path in (store.root/'runs').rglob('*') if path.is_file()}
    serialized = json.dumps(task['plan'])
    assert str(tmp_path) not in serialized and 'private-' not in serialized
    assert 'validation_score' not in serialized and 'test_score' not in serialized
    assert task['plan']['direction'] == 'maximize'
    for change in ({'folds': 4}, {'budget_seconds': 60}, {'metric': 'r2_mean' if regression else 'macro_f1_mean'}):
        changed = PlanInput(**{**intent.model_dump(), **change})
        assert make_plan(store, store.root/'runs', changed)['plan_hash'] != task['plan']['plan_hash']
    exhausted = make_plan(store, store.root/'runs', PlanInput(**{**intent.model_dump(), 'candidates': 12}))
    assert len(exhausted['candidates']) == 6
    assert 'SPACE_EXHAUSTED' in exhausted['warnings']


def independent_pipeline(candidate, seed):
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
    from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

    parameters = deepcopy(candidate['parameters'])
    for field, sentinel in [('max_depth', 0), ('class_weight', 'none')]:
        if parameters.get(field) == sentinel:
            parameters[field] = None
    model = {'DecisionTree': DecisionTreeClassifier, 'LogisticRegression': LogisticRegression,
             'DecisionTreeRegressor': DecisionTreeRegressor, 'Ridge': Ridge}[candidate['family']](random_state=seed, **parameters)
    preprocessing = ColumnTransformer([
        ('numeric', Pipeline([('impute', SimpleImputer(strategy='median', keep_empty_features=True)), ('scale', StandardScaler())]), ['row_id', 'amount']),
        ('categorical', Pipeline([('impute', SimpleImputer(strategy='most_frequent')), ('encode', OneHotEncoder(handle_unknown='ignore', min_frequency=1))]), ['category']),
    ])
    return Pipeline([('preprocess', preprocessing), ('model', model)])


@pytest.mark.parametrize('regression', [False, True])
@pytest.mark.parametrize('manual', [False, True])
def test_fold_scores_match_independent_sklearn_and_preprocessing_never_sees_holdout(tmp_path, monkeypatch, regression, manual):
    from neurostudio.engine import automl as engine
    from sklearn.metrics import accuracy_score, mean_squared_error
    from sklearn.model_selection import KFold, StratifiedKFold

    store, intent, task, _ = mixed_source(tmp_path, regression, manual)
    frame = pd.read_csv(task['source_spec']['dataset']['path'])
    features = frame[['row_id', 'amount', 'category']]
    targets = frame['target'].to_numpy()
    splits = read_json(store.root/'runs'/intent.source_run/'splits.json')
    source = np.asarray(splits['train'])
    splitter = (KFold if regression else StratifiedKFold)(n_splits=3, shuffle=True, random_state=42)
    folds = list(splitter.split(features.iloc[source], targets[source]))
    observed = []
    original = engine.sklearn_model

    def instrument(config, data):
        model = original(config, data)
        fit, predict = model.fit, model.predict
        entry = {}
        observed.append(entry)

        def fitted(x, y):
            entry.update(train=list(x.index), values=x.copy(), model=model)
            return fit(x, y)

        def predicted(x):
            entry['validation'] = list(x.index)
            return predict(x)

        model.fit, model.predict = fitted, predicted
        return model

    monkeypatch.setattr(engine, 'sklearn_model', instrument)
    report = automl(task, tmp_path/'report', lambda *_: None, lambda: None)
    assert report['reason'] == 'COMPLETED' and report['completed_folds'] == 6
    for candidate_index, candidate in enumerate(report['candidates']):
        expected_scores, evaluated = [], []
        for fold_index, (learn, check) in enumerate(folds):
            train_indices, check_indices = source[learn], source[check]
            entry = observed[candidate_index*3+fold_index]
            assert entry['train'] == train_indices.tolist()
            assert entry['validation'] == check_indices.tolist()
            assert not (set(entry['train']) | set(entry['validation'])) & set(splits['validation']+splits['test'])
            assert not set(entry['train']) & set(entry['validation'])
            evaluated.extend(entry['validation'])
            transform = entry['model'].named_steps['preprocess']
            numeric = transform.named_transformers_['numeric'].named_steps
            np.testing.assert_allclose(numeric['impute'].statistics_, np.nanmedian(entry['values'][['row_id', 'amount']].to_numpy(), axis=0))
            categories = set(transform.named_transformers_['categorical'].named_steps['encode'].categories_[0])
            assert categories <= set(entry['values']['category'].dropna())
            model = independent_pipeline(candidate, 42)
            model.fit(features.iloc[train_indices], targets[train_indices])
            prediction = model.predict(features.iloc[check_indices])
            score = -np.sqrt(mean_squared_error(targets[check_indices], prediction)) if regression else accuracy_score(targets[check_indices], prediction)
            actual = candidate['folds'][fold_index]
            assert actual['score'] == pytest.approx(score)
            assert actual['train_hash'] == hashlib.sha256(json.dumps(train_indices.tolist()).encode()).hexdigest()
            assert actual['validation_hash'] == hashlib.sha256(json.dumps(check_indices.tolist()).encode()).hexdigest()
            expected_scores.append(score)
        assert sorted(evaluated) == sorted(splits['train'])
        assert candidate['mean'] == pytest.approx(np.mean(expected_scores))
        assert candidate['std'] == pytest.approx(np.std(expected_scores))
    assert report['best']['candidate_id'] == max(report['candidates'], key=lambda item: item['mean'])['candidate_id']


@pytest.mark.parametrize('change', [{'folds': False}, {'folds': 2.5}, {'folds': 6}, {'budget_seconds': 9}, {'budget_seconds': 601},
                                   {'candidates': 13}, {'candidates': 1}, {'metric': 'arbitrary'}, {'families': ['DecisionTree', 'DecisionTree']},
                                   {'candidate': {'code': 'not accepted'}}])
def test_bad_contract_values_never_create_a_job(tmp_path, change):
    from test_automl_plan import request, source

    store, job, _ = source(tmp_path)
    with TestClient(create_app(tmp_path, start_worker=False), base_url='http://localhost') as client:
        client.get('/api/v1/session')
        client.headers['X-NeuroStudio'] = client.app.state.token
        response = client.post('/api/v1/local/automl/plan', json={**request(job).model_dump(), **change})
        assert response.status_code == 422
        assert len(store.jobs()) == 1
    with pytest.raises((ValidationError, ValueError)):
        PlanInput.model_validate({**request(job).model_dump(), **change})


def test_all_candidates_fail_without_a_winner_or_executable_copy(tmp_path, monkeypatch):
    from neurostudio.engine import automl as engine
    store, _, task, _ = mixed_source(tmp_path)
    original = engine.sklearn_model

    def failed(config, frame):
        model = original(config, frame)

        def fit(*_):
            raise ValueError('synthetic candidate fit failure')

        model.fit = fit
        return model

    monkeypatch.setattr(engine, 'sklearn_model', failed)
    report = automl(task, tmp_path/'failed', lambda *_: None, lambda: None)
    assert report['best'] is None and report['completed_folds'] == 0
    assert all(item['state'] == 'FAILED' and item['mean'] is None for item in report['candidates'])
    assert len(store.jobs()) == 1


def test_signed_in_account_cannot_use_operator_automl_routes(tmp_path):
    from test_automl_plan import request, source
    store, job, _ = source(tmp_path)
    with TestClient(create_app(tmp_path, accounts=True, start_worker=False), base_url='http://localhost') as client:
        client.get('/api/v1/session')
        client.headers['X-NeuroStudio'] = client.app.state.token
        registration = client.post('/api/v1/auth/register', json=dict(username='acceptance', email='acceptance@example.org', display_name='Acceptance', password='acceptance-password-2026'))
        assert registration.status_code == 201, registration.text
        client.headers['X-Neuro-Account'] = client.get('/api/v1/auth/me').json()['user']['id']
        response = client.post('/api/v1/local/automl/plan', json=request(job).model_dump())
        assert response.status_code == 403
        assert len(store.jobs()) == 1


@pytest.mark.parametrize('after_folds', [0, 1, 3])
def test_budget_boundaries_never_start_a_fit_after_expiry(tmp_path, monkeypatch, after_folds):
    from neurostudio.engine import automl as engine
    store, _, task, _ = mixed_source(tmp_path)
    task['plan']['budget_seconds'] = 10
    clock = {'now': 0}
    monkeypatch.setattr(engine.time, 'monotonic', lambda: clock['now'])

    def control():
        if after_folds == 0:
            clock['now'] = 11

    def emit(_, data):
        if data['completed_folds'] == after_folds:
            clock['now'] = 11

    report = automl(task, tmp_path/'budget', emit, control)
    assert report['reason'] == 'BUDGET_EXHAUSTED'
    assert report['completed_folds'] == after_folds
    assert len(report['candidates']) == (0 if after_folds == 0 else 1)
    assert (report['best'] is not None) == (after_folds == 3)
    if after_folds == 1:
        assert report['candidates'][0]['state'] == 'PARTIAL'
    assert len(store.jobs()) == 1
