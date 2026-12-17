from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from neurostudio.api import create_app
from neurostudio.automl import PlanInput, make_plan
from neurostudio.core.templates import template
from neurostudio.core.validation import resolve
from neurostudio.engine.automl import automl
from neurostudio.engine.portable import Cancelled, train
from neurostudio.storage import Store
from neurostudio.util import atomic_json, read_json


def prepare(tmp_path, regression=False):
    store = Store(tmp_path)
    project = resolve(template('regression' if regression else 'iris'))
    record = store.create(template('regression' if regression else 'iris').model_dump())
    spec = dict(project=project, dataset=store.dataset('diabetes' if regression else 'iris'), project_revision=1)
    job = store.enqueue('train', spec, project_id=record['id'])
    out = tmp_path/'runs'/job['id']
    out.mkdir(parents=True)
    train(project, spec['dataset'], out)
    store.state(job['id'], 'COMPLETED')
    request = PlanInput(source_run=job['id'],families=['Ridge','DecisionTreeRegressor'] if regression else ['LogisticRegression','DecisionTree'],metric='neg_rmse_mean' if regression else 'macro_f1_mean',candidates=2,folds=3)
    plan = make_plan(store,tmp_path/'runs',request)
    task = dict(plan=plan,source_spec=spec,source_directory=str(out))
    return store,request,task


@pytest.mark.parametrize('regression',[False,True])
def test_real_folds_use_saved_train_only_with_new_pipeline_per_fold(tmp_path, monkeypatch, regression):
    from neurostudio.engine import automl as engine
    store,intent,task = prepare(tmp_path,regression)
    original = deepcopy(task)
    trained = []
    real_model = engine.sklearn_model
    def model(spec, frame):
        trained.append(set(frame.index.tolist()))
        return real_model(spec,frame)
    monkeypatch.setattr(engine,'sklearn_model',model)
    report = automl(task,tmp_path/'automl',lambda *_:None,lambda:None)
    splits = read_json(tmp_path/'runs'/intent.source_run/'splits.json')
    assert len(trained) == report['completed_folds'] == 6
    assert all(rows <= set(splits['train']) for rows in trained)
    assert all(not (rows & set(splits['validation']+splits['test'])) for rows in trained)
    assert report['reason'] == 'COMPLETED'
    assert len(report['candidates']) == 2
    assert report['best'] is not None
    assert all(trial['state']=='COMPLETED' for trial in report['candidates'])
    assert [fold['validation_hash'] for fold in report['candidates'][0]['folds']] == [fold['validation_hash'] for fold in report['candidates'][1]['folds']]
    assert len(store.jobs()) == 1
    assert task == original
    assert 'train_indices' not in str(report)


def test_bad_saved_split_fails_before_fitting_and_cancellation_keeps_report(tmp_path,monkeypatch):
    store,intent,task = prepare(tmp_path)
    path = tmp_path/'runs'/intent.source_run/'splits.json'
    original = read_json(path)
    atomic_json(path,{'train':[0],'validation':[1],'test':[2]})
    with pytest.raises(ValueError,match='AUTOML_SPLIT_HASH'):
        automl(task,tmp_path/'bad',lambda *_:None,lambda:None)
    assert read_json(tmp_path/'bad'/'result.json')['best'] is None
    atomic_json(path,original)
    calls = 0
    def cancel():
        nonlocal calls
        calls += 1
        if calls > 3:
            raise Cancelled('cancel')
    with pytest.raises(Cancelled):
        automl(task,tmp_path/'cancel',lambda *_:None,cancel)
    report = read_json(tmp_path/'cancel'/'result.json')
    assert report['reason'] == 'CANCELLED'
    assert report['best'] is None


def test_jobs_recompute_plan_and_idempotency(tmp_path):
    store,intent,task = prepare(tmp_path)
    app = create_app(tmp_path,start_worker=False)
    with TestClient(app,base_url='http://localhost') as client:
        client.get('/api/v1/session')
        client.headers.update({'X-NeuroStudio':app.state.token})
        body = dict(**intent.model_dump(),plan_hash=task['plan']['plan_hash'],idempotency_key='same-intent')
        first = client.post('/api/v1/local/automl/jobs',json=body)
        assert first.status_code==200,first.text
        assert (tmp_path/'runs'/first.json()['id']/'ready').is_file()
        second = client.post('/api/v1/local/automl/jobs',json=body)
        assert second.json()['id']==first.json()['id']
        body['budget_seconds']=30
        assert client.post('/api/v1/local/automl/jobs',json=body).status_code==409
        assert len(store.jobs())==2
