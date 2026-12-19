"""Sequential CPU folds using the exact train split recorded by the source run."""
from copy import deepcopy
import importlib.metadata
import math
from pathlib import Path
import time

from ..automl import candidate_project, digest
from ..util import atomic_json, read_json
from .portable import Cancelled, audit_duplicate_splits, regression_result, sklearn_model, tabular_data, tabular_frame, verify_dataset, row_identities


def automl(task, out, emit, control):
    import numpy as np
    from sklearn.metrics import accuracy_score, f1_score
    from sklearn.model_selection import GroupKFold, KFold, StratifiedGroupKFold, StratifiedKFold
    from threadpoolctl import threadpool_limits
    plan = task['plan']
    began = time.monotonic()
    report = dict(schema_version=1, plan=plan, candidates=[], best=None, reason='RUNNING',
                  elapsed_seconds=0, completed_folds=0, versions={name: importlib.metadata.version(name) for name in ['numpy','pandas','scikit-learn']})
    def save():
        report['elapsed_seconds'] = time.monotonic() - began
        atomic_json(Path(out) / 'result.json', report)
    def guard():
        control()
        if time.monotonic() - began >= plan['budget_seconds']:
            raise TimeoutError('AUTOML_BUDGET')
    save()
    try:
        guard()
        spec = task['source_spec']
        project, dataset = spec['project'], spec['dataset']
        verify_dataset(dataset)
        if dataset['kind'] in {'iris', 'diabetes'}:
            import hashlib
            content_hash = hashlib.sha256(tabular_frame(dataset).to_csv(index=False, lineterminator='\n').encode()).hexdigest()
        else:
            content_hash = dataset['hash']
        if content_hash != plan['dataset_hash'] or digest(project) != plan['source_spec_hash']:
            raise ValueError('AUTOML_SOURCE_CHANGED')
        frame, y, _ = tabular_data(project, dataset)
        splits = read_json(Path(task['source_directory']) / 'splits.json')
        if not isinstance(splits, dict) or set(splits) != {'train','validation','test'} or digest(splits) != plan['split_hash']:
            raise ValueError('AUTOML_SPLIT_HASH')
        all_rows = [index for rows in splits.values() for index in rows]
        if len(all_rows) != len(frame) or any(type(index) is not int for index in all_rows) or set(all_rows) != set(range(len(frame))):
            raise ValueError('AUTOML_SPLIT_ROWS')
        groups = row_identities(frame).to_numpy()
        audit_duplicate_splits(groups.tolist(), splits)
        source = np.asarray(splits['train'])
        x, target, train_groups = frame.iloc[source], y[source], groups[source]
        grouped = len(set(train_groups)) < len(train_groups)
        regression = plan['task'] == 'regression'
        if not regression and (len(set(target)) != len(set(y)) or min(np.bincount(target)) < plan['folds']):
            raise ValueError('AUTOML_CLASS_COUNTS')
        if regression:
            splitter = GroupKFold(n_splits=plan['folds']) if grouped else KFold(n_splits=plan['folds'], shuffle=True, random_state=plan['seed'])
        else:
            splitter = (StratifiedGroupKFold if grouped else StratifiedKFold)(n_splits=plan['folds'],shuffle=True,random_state=plan['seed'])
        folds = list(splitter.split(x, target, train_groups) if grouped else splitter.split(x, target))
        for train, validation in folds:
            if len(validation) < (2 if regression else 1) or not len(train):
                raise ValueError('AUTOML_FOLD_SAMPLES')
            if not regression and (len(set(target[train])) != len(set(target)) or len(set(target[validation])) != len(set(target))):
                raise ValueError('AUTOML_FOLD_CLASSES')
            if set(train_groups[train]) & set(train_groups[validation]):
                raise ValueError('AUTOML_FOLD_LEAKAGE')
        report['folds'] = [dict(fold=index+1, train_count=len(train), validation_count=len(validation),
            train_hash=digest(source[train].tolist()), validation_hash=digest(source[validation].tolist())) for index,(train,validation) in enumerate(folds)]
        save()
        for candidate in plan['candidates']:
            guard()
            trial = dict(candidate, state='RUNNING', folds=[], mean=None, std=None, elapsed_seconds=0)
            report['candidates'].append(trial)
            started = time.monotonic()
            save()  # Keep the active candidate visible even if its first fit blocks.
            configuration = candidate_project(project, candidate)
            try:
                for fold_index,(train,validation) in enumerate(folds):
                    guard()
                    # A new unfitted pipeline learns every preprocessing step on this fold alone.
                    model = sklearn_model(configuration, x.iloc[train])
                    with threadpool_limits(limits=1):
                        model.fit(x.iloc[train], target[train])
                        predictions = model.predict(x.iloc[validation])
                    guard()
                    if regression:
                        result = regression_result(target[validation], predictions)
                        score = -result['rmse'] if plan['metric'] == 'neg_rmse_mean' else result['r2']
                    else:
                        score = accuracy_score(target[validation], predictions) if plan['metric'] == 'accuracy_mean' else f1_score(target[validation], predictions, average='macro', zero_division=0)
                    if not math.isfinite(float(score)):
                        raise ValueError('AUTOML_NONFINITE')
                    trial['folds'].append(dict(**report['folds'][fold_index], score=float(score)))
                    report['completed_folds'] += 1
                    trial['elapsed_seconds'] = time.monotonic()-started
                    save()
                    emit('automl_fold',dict(candidate_id=candidate['candidate_id'],fold=fold_index+1,score=float(score),completed_folds=report['completed_folds']))
                scores = [fold['score'] for fold in trial['folds']]
                trial.update(state='COMPLETED', mean=float(np.mean(scores)), std=float(np.std(scores)))
                if report['best'] is None or trial['mean'] > report['best']['mean']:
                    report['best'] = deepcopy(trial)
            except (TimeoutError, Cancelled):
                trial['state'] = 'PARTIAL'
                raise
            except (ValueError, RuntimeError):
                trial.update(state='FAILED', reason='CANDIDATE_FAILED')
            finally:
                trial['elapsed_seconds'] = time.monotonic()-started
                save()
        report['reason'] = 'COMPLETED'
    except TimeoutError:
        report['reason'] = 'BUDGET_EXHAUSTED'
    except Cancelled:
        report['reason'] = 'CANCELLED'
        raise
    except Exception:
        report['reason'] = 'FAILED'
        raise
    finally:
        save()
    return report
