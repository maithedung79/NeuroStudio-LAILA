from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from fastapi.testclient import TestClient
from neurostudio.api import create_app
from neurostudio.engine.automl import automl
from neurostudio.util import atomic_json
from test_automl_execution import prepare


def test_corrupt_fold_reports_never_create_projects_or_receipts(tmp_path):
    store, intent, task = prepare(tmp_path)
    source = store.job(intent.source_run)
    job = store.enqueue('automl', task, project_id=source['project_id'], parent=source['id'])
    report = automl(task, tmp_path/'runs'/job['id'], lambda *_: None, lambda: None)
    store.state(job['id'], 'COMPLETED')
    app = create_app(tmp_path, start_worker=False)
    candidate_id = report['best']['candidate_id']
    trial_index = next(index for index, item in enumerate(report['candidates']) if item['candidate_id'] == candidate_id)
    path = tmp_path/'runs'/job['id']/'result.json'
    with TestClient(app, base_url='http://localhost') as client:
        client.get('/api/v1/session')
        client.headers['X-NeuroStudio'] = app.state.token
        url = '/api/v1/local/automl/jobs/'+job['id']+'/copy'
        for index, fault in enumerate(('duplicate', 'missing', 'id', 'train_hash', 'validation_hash', 'train_count', 'validation_count', 'common_duplicate', 'boolean')):
            before = len(store.projects())
            broken = deepcopy(report)
            folds = broken['candidates'][trial_index]['folds']
            if fault == 'duplicate':
                folds[:] = [deepcopy(folds[0]) for _ in folds]
            elif fault == 'missing':
                folds.pop()
            elif fault == 'id':
                folds[0]['fold'] = 4
            elif fault == 'common_duplicate':
                broken['folds'][1] = deepcopy(broken['folds'][0])
            elif fault == 'boolean':
                folds[0]['fold'] = True
            elif fault.endswith('hash'):
                folds[0][fault] = '0'*64
            else:
                folds[0][fault] += 1
            atomic_json(path, broken)
            body = dict(candidate_id=candidate_id, name='Copy', idempotency_key='fault-'+str(index))
            assert client.post(url, json=body).status_code == 422
            assert len(store.projects()) == before
            # Reusing the failed key after repairing the report must work: no
            # copy intent/receipt was consumed by the rejected request.
            atomic_json(path, report)
            response = client.post(url, json=body)
            assert response.status_code == 200, response.text
            assert client.post(url, json=body).json()['id'] == response.json()['id']
            assert len(store.projects()) == before + 1


def test_copy_is_transactional_keeps_source_and_does_not_train(tmp_path):
    store,intent,task = prepare(tmp_path)
    source = store.job(intent.source_run)
    original = store.project(source['project_id'])
    job = store.enqueue('automl', task, project_id=source['project_id'],parent=source['id'])
    report = automl(task,tmp_path/'runs'/job['id'],lambda *_:None,lambda:None)
    store.state(job['id'],'COMPLETED')
    app = create_app(tmp_path,start_worker=False)
    with TestClient(app,base_url='http://localhost') as client:
        client.get('/api/v1/session')
        client.headers.update({'X-NeuroStudio':app.state.token})
        body = dict(candidate_id=report['best']['candidate_id'],name='New configuration',idempotency_key='one-copy')
        url = '/api/v1/local/automl/jobs/'+job['id']+'/copy'
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses=list(pool.map(lambda _: client.post(url,json=body),range(2)))
        assert all(response.status_code==200 for response in responses),[response.text for response in responses]
        copy=responses[0].json()
        assert responses[1].json()['id']==copy['id']
        assert copy['id']!=original['id']
        assert store.project(original['id'])==original
        assert len(store.projects())==2
        assert len([item for item in store.jobs() if item['kind']=='train'])==1
        assert copy['project']['data']==original['project']['data']
        body['name']='Different intention'
        assert client.post(url,json=body).status_code==409
        body.update(idempotency_key='new-copy',name='Partial')
        report['reason']='BUDGET_EXHAUSTED'
        atomic_json(tmp_path/'runs'/job['id']/'result.json',report)
        assert client.post(url,json=body).status_code==409
        body['allow_partial']=True
        assert client.post(url,json=body).status_code==200
        assert len([item for item in store.jobs() if item['kind']=='train'])==1
