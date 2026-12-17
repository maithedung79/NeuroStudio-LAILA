from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from neurostudio.api import create_app
from neurostudio.engine.automl import automl
from neurostudio.util import atomic_json
from test_automl_execution import prepare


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
