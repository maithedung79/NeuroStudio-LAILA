import pytest
from pydantic import ValidationError
from neurostudio.automl import PlanInput, make_plan
from neurostudio.core.templates import template
from neurostudio.core.validation import resolve
from neurostudio.storage import Store
from neurostudio.util import atomic_json


def source(tmp_path, regression=False):
    store = Store(tmp_path)
    project = resolve(template('regression' if regression else 'iris'))
    record = store.create(template('regression' if regression else 'iris').model_dump())
    job = store.enqueue('train', dict(project=project, dataset=store.dataset('diabetes' if regression else 'iris'), project_revision=1), project_id=record['id'])
    store.state(job['id'], 'COMPLETED')
    directory = tmp_path / 'runs' / job['id']
    directory.mkdir(parents=True)
    atomic_json(directory / 'manifest.json', dict(dataset_hash='1'*64, split_hash='2'*64, features=['a','b']))
    return store, job, project


def request(job, regression=False, **changes):
    return PlanInput.model_validate(dict(source_run=job['id'], families=['Ridge','DecisionTreeRegressor'] if regression else ['LogisticRegression','DecisionTree'], metric='neg_rmse_mean' if regression else 'accuracy_mean', **changes))


@pytest.mark.parametrize('regression', [False, True])
def test_plan_is_deterministic_bounded_and_has_no_data_or_paths(tmp_path, regression):
    store, job, _ = source(tmp_path, regression)
    intent = request(job, regression)
    first = make_plan(store, tmp_path / 'runs', intent)
    second = make_plan(store, tmp_path / 'runs', intent)
    assert first == second
    assert len(first['candidates']) == 6
    assert first['max_fits'] == 18
    assert first['direction'] == 'maximize'
    assert len({item['candidate_id'] for item in first['candidates']}) == 6
    assert str(tmp_path) not in str(first)
    assert set(intent.families) == {item['family'] for item in first['candidates']}
    assert make_plan(store, tmp_path / 'runs', request(job, regression, budget_seconds=30))['plan_hash'] != first['plan_hash']
    assert len(store.jobs()) == 1


@pytest.mark.parametrize('field,value', [('folds',True),('folds',2.5),('candidates',13),('budget_seconds',None),('families',['Ridge','Ridge']),('unknown',1)])
def test_invalid_requests_fail_before_enqueue(tmp_path, field, value):
    _, job, _ = source(tmp_path)
    body = dict(source_run=job['id'],families=['DecisionTree','LogisticRegression'],metric='accuracy_mean')
    body[field] = value
    with pytest.raises(ValidationError):
        PlanInput.model_validate(body)


def test_incompatible_task_and_missing_manifest_fail(tmp_path):
    store, job, _ = source(tmp_path)
    with pytest.raises(ValueError, match='AUTOML_TASK'):
        make_plan(store,tmp_path/'runs',request(job,True))
    (tmp_path/'runs'/job['id']/'manifest.json').unlink()
    with pytest.raises(ValueError, match='AUTOML_MANIFEST'):
        make_plan(store,tmp_path/'runs',request(job))


def test_ten_plan_requests_do_not_create_jobs(tmp_path):
    from fastapi.testclient import TestClient
    from neurostudio.api import create_app
    store, job, _ = source(tmp_path)
    app = create_app(tmp_path, start_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/v1/session")
        client.headers.update({"X-NeuroStudio": app.state.token})
        for _ in range(10):
            response = client.post("/api/v1/local/automl/plan", json=request(job).model_dump())
            assert response.status_code == 200, response.text
        assert len(store.jobs()) == 1
