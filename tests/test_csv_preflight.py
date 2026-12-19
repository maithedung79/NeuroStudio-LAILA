from pathlib import Path
import pytest

from neurostudio.core.templates import template
from neurostudio.engine.preflight import csv_preflight
from neurostudio.util import file_hash


@pytest.mark.parametrize('explicit', [False, True])
@pytest.mark.parametrize('rows,valid', [(10, False), (12, True)])
def test_regression_validation_requires_two_rows_without_evaluating_test(tmp_path, explicit, rows, valid):
    from neurostudio.engine.portable import train, evaluate_holdout

    path = tmp_path/'regression.csv'
    path.write_text('x,target\n'+''.join(f'{index},{2*index+1}\n' for index in range(rows)))
    spec = template('regression').model_dump()
    descriptor = dict(kind='csv', path=str(path), hash=file_hash(path))
    if explicit:
        descriptor['splits'] = {'train': list(range(rows-4 if valid else rows-3)),
                                'validation': list(range(rows-4 if valid else rows-3, rows-2)),
                                'test': [rows-2, rows-1]}
    report = csv_preflight(spec, descriptor)
    assert report['split_counts'] == ({'train': 8, 'validation': 2, 'test': 2} if valid else {'train': 7, 'validation': 1, 'test': 2})
    assert report['errors'] == ([] if valid else [dict(code='REGRESSION_VALIDATION_SAMPLES', field='split', count=1)])
    assert not (tmp_path/'test-evaluation.json').exists()
    if valid:
        from neurostudio.compiler import compile_project
        resolved = compile_project(template('regression'), tmp_path/'compiled-project')
        train(resolved, descriptor, tmp_path)
        assert len(evaluate_holdout(resolved, descriptor, tmp_path)['predictions']) == 2


def test_small_test_split_is_explained_but_never_evaluated_in_preflight(tmp_path):
    path = tmp_path/'regression.csv'
    path.write_text('x,target\n'+''.join(f'{index},{2*index+1}\n' for index in range(11)))
    descriptor = dict(kind='csv', path=str(path), hash=file_hash(path),
                      splits={'train': list(range(8)), 'validation': [8, 9], 'test': [10]})
    report = csv_preflight(template('regression').model_dump(), descriptor)
    assert not report['errors']
    assert dict(code='REGRESSION_TEST_SAMPLES', field='split', count=1) in report['warnings']


@pytest.mark.parametrize('infinity', ['inf', '-inf'])
def test_profile_reports_infinite_targets_outside_preview_but_not_missing_features(tmp_path, infinity):
    from neurostudio.engine.data import profile
    path = tmp_path/'data.csv'
    path.write_text('x,target\n'+''.join(f'{index if index != 5 else ""},{index}\n' for index in range(119))+f'119,{infinity}\n')
    result = profile(dict(kind='csv', path=str(path)))
    columns = {item['name']: item for item in result['columns']}
    assert columns['target']['nonfinite'] == 1
    assert columns['x']['nonfinite'] == 0 and columns['x']['missing'] == 1
    assert len(result['preview']) == 30


def setup(tmp_path, content=None):
    path = tmp_path / 'data.csv'
    path.write_bytes((Path(__file__).resolve().parents[1] / 'docs/fixtures/diem_thi_mau.csv').read_bytes() if content is None else content.encode())
    spec = template('iris').model_dump()
    spec['data'].update(target='kết_quả', features=['phút_ôn', 'bài_tập', 'buổi'])
    spec['classes'] = 2
    return spec, dict(kind='csv', id='sample', path=str(path), hash=file_hash(path))


def test_sample_features_missing_values_are_not_missing_targets(tmp_path):
    spec, desc = setup(tmp_path)
    report = csv_preflight(spec, desc)
    assert report['rows'] == 60
    assert report['target_missing'] == 0
    assert not report['errors'], report
    assert report['features'] == ['phút_ôn', 'bài_tập', 'buổi']
    assert sum(item.get('count', 0) for item in report['warnings'] if item['code'] == 'FEATURE_MISSING_VALUES') == 2
    assert sum(report['split_counts'].values()) == 60


def test_missing_target_feature_class_count_and_regression_are_distinct(tmp_path):
    spec, desc = setup(tmp_path)
    spec['data']['target'] = 'absent'
    assert csv_preflight(spec, desc)['errors'][0]['code'] == 'TARGET_MISSING'
    spec['data']['target'] = 'kết_quả'
    spec['data']['features'] = ['absent']
    assert csv_preflight(spec, desc)['errors'][0]['code'] == 'FEATURE_MISSING'
    spec['data']['features'] = []
    spec['classes'] = 7
    assert csv_preflight(spec, desc)['errors'][0]['code'] == 'CLASS_COUNT'
    spec['task'] = 'regression'
    assert csv_preflight(spec, desc)['errors'][0]['code'] == 'INVALID_TARGET'
    assert not csv_preflight(spec, desc)['class_counts']


def test_literal_missing_label_is_not_a_blank(tmp_path):
    spec, desc = setup(tmp_path, 'x,kết_quả\n1,(missing)\n2,A\n3,\n4,A\n5,(missing)\n')
    spec['data']['features'] = ['x']
    spec['classes'] = 2
    report = csv_preflight(spec, desc)
    assert report['class_counts']['(missing)'] == 2
    assert report['target_missing'] == 1
    assert report['errors'][0]['code'] == 'TARGET_MISSING'
