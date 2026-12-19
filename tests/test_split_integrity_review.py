"""Keep held-out row identities through cleanup and subsequent evaluation."""

import json
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from neurostudio.api import create_app
from neurostudio.compiler import compile_project, export_run
from neurostudio.core.templates import template
from neurostudio.engine.portable import train
from neurostudio.engine.split_import import build
from neurostudio.storage import Store
from neurostudio.util import atomic_json, file_hash


def wait(client, job):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        current = client.get('/api/v1/runs/'+job['id']).json()
        if current['state'] in {'COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'}:
            return current
        time.sleep(.1)
    raise TimeoutError('worker')


def test_clean_api_preserves_manual_split_row_identity_and_source(tmp_path):
    workspace = tmp_path/'ws'
    store = Store(workspace)
    files = {}
    for name, rows in {'train': [*range(60), 0], 'validation': range(60, 80), 'test': range(80, 100)}.items():
        path = tmp_path/(name+'.csv')
        path.write_text('x,target\n'+''.join(f'{index},{2*index+1}\n' for index in rows))
        files[name] = str(path)
    source = build(dict(directory=str(workspace/'datasets'/'source'), files=files, dataset_id='source', name='source', mode='manual', task='regression', target='target'))
    store.save_dataset('source', source)
    original = json.loads(json.dumps(source))
    source_bytes = Path(source['path']).read_bytes()
    app = create_app(workspace)
    with TestClient(app, base_url='http://localhost') as client:
        client.get('/api/v1/session')
        client.headers['X-NeuroStudio'] = app.state.token
        response = client.post('/api/v1/datasets/source/deduplicate')
        assert response.status_code == 200, response.text
        result = wait(client, response.json())
        assert result['state'] == 'COMPLETED', result.get('error')
        cleaned = result['result']['dataset']
        assert cleaned['task'] == 'regression'
        assert cleaned['split_counts'] == {'train': 60, 'validation': 20, 'test': 20}
        frame = pd.read_csv(cleaned['path'])
        for key, expected in {'train': set(range(60)), 'validation': set(range(60, 80)), 'test': set(range(80, 100))}.items():
            assert set(frame.iloc[cleaned['splits'][key]]['x']) == expected
        config = template('regression')
        config.data.dataset_id = cleaned['id']
        out = tmp_path/'trained'
        spec = compile_project(config, out/'compiled-project')
        train(spec, cleaned, out)
        used = json.loads((out/'splits.json').read_text())
        assert used == cleaned['splits']
    assert store.dataset('source') == original
    assert Path(source['path']).read_bytes() == source_bytes


def test_api_and_export_reject_changed_split_without_overwriting_test_result(tmp_path):
    workspace = tmp_path/'ws'
    store = Store(workspace)
    project = template('iris')
    record = store.create(project.model_dump())
    run = store.enqueue('train', {}, project_id=record['id'])
    out = workspace/'runs'/run['id']
    spec = compile_project(project, out/'compiled-project')
    dataset = store.dataset('iris')
    # Persist the same resolved spec that a normal submit writes.
    with store.connect() as db:
        db.execute('UPDATE jobs SET spec=? WHERE id=?', (json.dumps(dict(project=spec, dataset=dataset)), run['id']))
    train(spec, dataset, out)
    store.state(run['id'], 'COMPLETED')
    app = create_app(workspace)
    with TestClient(app, base_url='http://localhost') as client:
        client.get('/api/v1/session')
        client.headers['X-NeuroStudio'] = app.state.token
        url = '/api/v1/runs/'+run['id']+'/evaluate-test'
        good = wait(client, client.post(url).json())
        assert good['state'] == 'COMPLETED', good.get('error')
        assert len(good['result']['predictions']) == 23
        previous = (out/'test-evaluation.json').read_bytes()
        splits = json.loads((out/'splits.json').read_text())
        splits['train'], splits['test'] = splits['test'], splits['train']
        atomic_json(out/'splits.json', splits)
        bad = wait(client, client.post(url).json())
        assert bad['state'] == 'FAILED'
        assert 'SPLIT_HASH_MISMATCH' in bad['error']
        assert (out/'test-evaluation.json').read_bytes() == previous
    # Export must enforce the check even for a historical runtime. Emulate its
    # missing guard while keeping the original model and all other code intact.
    runtime = out/'compiled-project'/'runtime.py'
    runtime.write_text(runtime.read_text(encoding='utf-8').replace(
        "    if digest(splits) != manifest.get('split_hash'):\n        raise ValueError('SPLIT_HASH_MISMATCH: Saved split indices do not match the training manifest.')\n", ''), encoding='utf-8')
    with ZipFile(export_run(out, tmp_path/'export')) as archive:
        archive.extractall(tmp_path/'standalone')
    standalone = tmp_path/'standalone'
    before = file_hash(standalone/'artifacts/test-evaluation.json')
    bad = subprocess.run([sys.executable, '-E', 'evaluate.py'], cwd=standalone, capture_output=True, text=True, timeout=60)
    assert bad.returncode != 0 and 'SPLIT_HASH_MISMATCH' in bad.stderr
    assert file_hash(standalone/'artifacts/test-evaluation.json') == before
    splits['train'], splits['test'] = splits['test'], splits['train']
    atomic_json(standalone/'artifacts/splits.json', splits)
    good = subprocess.run([sys.executable, '-E', 'evaluate.py'], cwd=standalone, capture_output=True, text=True, timeout=60)
    assert good.returncode == 0, good.stderr
    assert len(json.loads(good.stdout)['predictions']) == 23


def test_clean_refuses_to_publish_an_empty_held_out_split(tmp_path):
    from neurostudio.engine.data import deduplicate_dataset

    source = tmp_path/'source.csv'
    source.write_text('x,target\n0,1\n0,1\n2,5\n3,7\n')
    descriptor = dict(kind='csv', path=str(source), hash=file_hash(source),
                      splits={'train': [0], 'validation': [1], 'test': [2, 3]})
    output = tmp_path/'output.csv'
    with pytest.raises(ValueError, match='SPLIT_INDICES'):
        deduplicate_dataset(descriptor, dict(path=str(output)))
    assert not output.exists()
    assert file_hash(source) == descriptor['hash']
