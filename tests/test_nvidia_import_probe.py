"""First-import regression contracts; these do not certify a GPU."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def bootstrap(tmp_path):
    directory = tmp_path / 'Bộ cài import & test'
    directory.mkdir()
    for name in ('bootstrap.py', 'torch_probe.py'):
        shutil.copyfile(ROOT / 'packaging/nvidia-test' / name, directory / name)
    shutil.copyfile(ROOT / 'src/neurostudio/gpu_test_report.py', directory / 'reporting.py')
    (directory / 'locks').mkdir()
    for name in ('core-runtime.lock', 'engine-base.lock', 'torch-cuda.lock', 'torch-cuda-legacy.lock'):
        shutil.copyfile(ROOT / 'src/neurostudio' / name, directory / 'locks' / name)
    return load_module('_nvidia_import_bootstrap', directory / 'bootstrap.py')


def old_runtime(work, *, incomplete=False):
    # Shape of the original shipped Windows bundle, using synthetic files only.
    venv = work / 'env-cuda-legacy-a65db1ffa1ba'
    (venv / 'Scripts').mkdir(parents=True)
    (venv / 'Scripts/python.exe').touch()
    site = venv / 'Lib/site-packages'
    for name, version in [('torch', '2.7.1+cu118'), ('torchvision', '0.22.1+cu118')]:
        package = site / name
        package.mkdir(parents=True)
        (package / '__init__.py').touch()
        metadata = site / f'{name}-{version}.dist-info'
        metadata.mkdir()
        if not incomplete:
            (metadata / 'METADATA').write_text(f'Name: {name}\nVersion: {version}\n\n', encoding='utf-8')
    return venv


def test_original_cuda_legacy_environment_is_reused_without_moving_it(bootstrap, tmp_path):
    old = old_runtime(tmp_path)
    selected, key = bootstrap.dependency_environment(tmp_path, 'cuda-legacy', system='win32')
    assert selected == old and len(key) == 12
    assert old.is_dir() and not (tmp_path / ('env-cuda-legacy-' + key)).exists()
    assert bootstrap.runtime_installed(old, 'cuda-legacy', system='win32')
    assert not bootstrap.runtime_installed(old, 'cuda', system='win32')


def test_partial_install_is_not_a_reusable_large_runtime(bootstrap, tmp_path):
    old = old_runtime(tmp_path, incomplete=True)
    selected, _ = bootstrap.dependency_environment(tmp_path, 'cuda-legacy', system='win32')
    assert selected != old and not bootstrap.runtime_installed(old, 'cuda-legacy', system='win32')


def test_shared_environment_cannot_be_modified_by_two_test_runs(bootstrap, tmp_path):
    with bootstrap.acquire_environment_lock(tmp_path):
        with pytest.raises(RuntimeError, match='ENVIRONMENT_BUSY'):
            bootstrap.acquire_environment_lock(tmp_path)
    with bootstrap.acquire_environment_lock(tmp_path):
        pass  # OS lock is released, including after a process exits.


def test_dependency_key_changes_with_locks_but_can_reuse_compatible_torch(bootstrap, tmp_path):
    old = old_runtime(tmp_path)
    _, before = bootstrap.dependency_environment(tmp_path, 'cuda-legacy', system='win32')
    with (bootstrap.ROOT / 'locks/engine-base.lock').open('a') as stream:
        stream.write('\n# synthetic lock revision\n')
    selected, after = bootstrap.dependency_environment(tmp_path, 'cuda-legacy', system='win32')
    assert before != after and selected == old


def test_import_probe_reports_progress_and_does_not_claim_gpu_pass(tmp_path, capsys):
    probe = load_module('_torch_import_probe', ROOT / 'packaging/nvidia-test/torch_probe.py')
    imported = []

    def importer(name):
        imported.append(name)
        return SimpleNamespace(__version__='synthetic-' + name, version=SimpleNamespace(cuda='fixture'))

    status = tmp_path / 'torch-probe.json'
    result = probe.run_probe(status, importer=importer, trace_after=0)
    assert imported == ['torch', 'torchvision']
    assert result['state'] == 'COMPLETED' and result['gpu_tests_run'] is False
    assert json.loads(status.read_text())['stage'] == 'completed'
    output = capsys.readouterr().out
    assert output.index('python_started') < output.index('import_torch') < output.index('import_torchvision')


@pytest.mark.parametrize('failed_module', ['torch', 'torchvision'])
def test_import_probe_records_exact_failing_phase(tmp_path, failed_module):
    probe = load_module('_failing_import_probe', ROOT / 'packaging/nvidia-test/torch_probe.py')

    def importer(name):
        if name == failed_module:
            raise OSError('WinError 126 synthetic DLL failure')
        return SimpleNamespace(__version__='fixture', version=SimpleNamespace(cuda='fixture'))

    status = tmp_path / 'torch-probe.json'
    with pytest.raises(OSError, match='synthetic DLL'):
        probe.run_probe(status, importer=importer, trace_after=0)
    result = json.loads(status.read_text())
    assert result['state'] == 'FAILED' and result['stage'] == 'import_' + failed_module


def test_timeout_retains_import_phase_and_reports_not_tested(bootstrap, tmp_path, monkeypatch):
    def timeout(command, log, env, **kwargs):
        assert '-u' in command and 'importtime' in command and kwargs['timeout'] == 600
        kwargs['progress_file'].write_text(json.dumps({'state': 'RUNNING', 'stage': 'import_torch'}))
        raise TimeoutError('synthetic first import longer than old deadline')

    monkeypatch.setattr(bootstrap, 'run_logged', timeout)
    report = {'status': 'NOT_TESTED', 'stages': [{'name': 'dependencies', 'status': 'PASSED'}]}
    with pytest.raises(TimeoutError, match='TORCH_IMPORT_TIMEOUT.*import_torch'):
        bootstrap.probe_runtime(Path(sys.executable), tmp_path, {}, report)
    saved = json.loads((tmp_path / 'report.json').read_text())
    assert saved['status'] == 'NOT_TESTED' and saved['runtime_probe']['state'] == 'TIMED_OUT'
    assert saved['stages'][0]['status'] == 'PASSED' and not saved.get('cases')


def test_success_exit_without_completed_probe_is_rejected(bootstrap, tmp_path, monkeypatch):
    def incomplete(command, log, env, **kwargs):
        kwargs['progress_file'].write_text(json.dumps({'state': 'RUNNING', 'stage': 'import_torch'}))
        return 0

    monkeypatch.setattr(bootstrap, 'run_logged', incomplete)
    with pytest.raises(RuntimeError, match='TORCH_IMPORT_INCOMPLETE'):
        bootstrap.probe_runtime(Path(sys.executable), tmp_path, {}, {'status': 'NOT_TESTED'})


def test_hung_import_emits_stack_trace_before_deadline(tmp_path):
    probe_path = ROOT / 'packaging/nvidia-test/torch_probe.py'
    code = ('import importlib.util,time; from pathlib import Path\n'
            f'spec=importlib.util.spec_from_file_location("probe",{str(probe_path)!r})\n'
            'probe=importlib.util.module_from_spec(spec);spec.loader.exec_module(probe)\n'
            'def hang_import(name): time.sleep(60)\n'
            f'probe.run_probe(Path({str(tmp_path / "torch-probe.json")!r}),importer=hang_import,trace_after=.2)\n')
    with pytest.raises(subprocess.TimeoutExpired) as caught:
        subprocess.run([sys.executable, '-I', '-u', '-c', code], capture_output=True, timeout=3)
    assert b'hang_import' in caught.value.stderr and b'Timeout' in caught.value.stderr
    assert json.loads((tmp_path / 'torch-probe.json').read_text())['stage'] == 'import_torch'
