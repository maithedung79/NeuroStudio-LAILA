"""Validate a CSV with the same target and split rules as training, without fitting."""
from .data import profile
from .portable import audit_duplicate_splits, digest, resolved_splits, tabular_data, verify_dataset


def csv_preflight(project, dataset):
    verify_dataset(dataset)
    info = profile(dataset, project['data']['target'])
    columns = [column['name'] for column in info['columns']]
    features = project['data']['features'] or [name for name in columns if name != project['data']['target']]
    report = dict(schema_version=1, dataset_hash=dataset['hash'], target=project['data']['target'],
                  task=project['task'], features=features, rows=info['rows'],
                  columns=info['columns'], target_missing=info['target_missing'],
                  class_counts=info['class_counts'] if project['task'] != 'regression' else {},
                  explicit_splits=bool(dataset.get('splits')), warnings=[], errors=[], split_counts=None)
    for column in info['columns']:
        if column['name'] in features and column['missing']:
            report['warnings'].append(dict(code='FEATURE_MISSING_VALUES', field='features', count=column['missing'], column=column['name']))
    if info.get('feature_duplicates', 0):
        report['warnings'].append(dict(code='DUPLICATE_FEATURES', field='features', count=info['feature_duplicates']))
    counts = info['class_counts']
    if project['task'] != 'regression' and len(counts) >= 2 and min(counts.values()) / max(counts.values()) < .2:
        report['warnings'].append(dict(code='IMBALANCE', field='target'))
    try:
        frame, target, _ = tabular_data(project, dataset)
        data = {**project['data'], 'stratify': False} if project['task'] == 'regression' else project['data']
        splits = resolved_splits(target, data, project['training']['seed'], dataset)
        audit_duplicate_splits(frame.astype(str).apply(lambda row: digest(row.tolist()), axis=1).tolist(), splits)
        report['split_counts'] = {key: len(value) for key, value in splits.items()}
        if project['task'] == 'regression':
            if len(splits['validation']) < 2:
                report['errors'].append(dict(code='REGRESSION_VALIDATION_SAMPLES', field='split', count=len(splits['validation'])))
            if len(splits['test']) < 2:
                report['warnings'].append(dict(code='REGRESSION_TEST_SAMPLES', field='split', count=len(splits['test'])))
    except ValueError as exc:
        code = str(exc).split(':', 1)[0]
        field = 'features' if code in {'FEATURE_MISSING', 'EMPTY_FEATURES', 'DATA_LEAKAGE'} else 'split' if code.startswith('SPLIT') or code.startswith('DUPLICATE') else 'target'
        report['errors'].append(dict(code=code, field=field))
    return report
