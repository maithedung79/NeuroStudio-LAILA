from pathlib import Path

from neurostudio.core.templates import template
from neurostudio.engine.preflight import csv_preflight
from neurostudio.util import file_hash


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
