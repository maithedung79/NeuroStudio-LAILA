"""Portable setup contracts; none of these tests certify a physical GPU."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tarfile
from types import SimpleNamespace
import zipfile

import pytest

from neurostudio import nvidia_acceptance as runner
from neurostudio.gpu_test_report import save_report

ROOT = Path(__file__).resolve().parents[1]


def load_script(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def bootstrap(tmp_path):
    directory = tmp_path / 'Bộ cài ! & (test)'
    directory.mkdir()
    shutil.copyfile(ROOT / 'packaging/nvidia-test/bootstrap.py', directory / 'bootstrap.py')
    shutil.copyfile(ROOT / 'src/neurostudio/gpu_test_report.py', directory / 'reporting.py')
    return load_script('_gpu_bootstrap', directory / 'bootstrap.py')


@pytest.mark.parametrize('driver,cap,expected', [
    ('580.88', '8.6', 'cuda'), ('570.65', '7.5', 'cuda'), ('570.64', '8.6', 'cuda-legacy'),
    ('566.36', '8.6', 'cuda-legacy'), ('522.06', '6.1', 'cuda-legacy'),
    ('580.88', '7.0', 'cuda-legacy'), ('580.88', 'N/A', 'cuda'), ('580.88', '12.0', 'cuda'),
])
def test_driver_and_architecture_selection(bootstrap, driver, cap, expected):
    assert bootstrap.select_profile({'driver_version': driver, 'compute_cap': cap}, system='win32') == expected


@pytest.mark.parametrize('gpu,requested,code', [
    ({'driver_version': '511.79', 'compute_cap': '8.6'}, 'auto', 'NVIDIA_DRIVER_TOO_OLD'),
    ({'driver_version': '580.88', 'compute_cap': '3.5'}, 'auto', 'GPU_TOO_OLD'),
    ({'driver_version': '566.36', 'compute_cap': '12.0'}, 'auto', 'Blackwell'),
    ({'driver_version': '580.88', 'compute_cap': '12.0'}, 'cuda-legacy', 'Blackwell'),
    ({'driver_version': '566.36', 'compute_cap': '8.6'}, 'cuda', 'CUDA_PROFILE_UNSUPPORTED'),
])
def test_unsupported_driver_does_not_download_a_fake_gpu_runtime(bootstrap, gpu, requested, code):
    with pytest.raises(RuntimeError, match=code):
        bootstrap.select_profile(gpu, requested, system='win32')


def test_parent_python_and_cpu_profile_cannot_override_runner(bootstrap, monkeypatch, tmp_path):
    for key in ('PYTHONHOME', 'PYTHONPATH', 'PIP_INDEX_URL', 'UV_OFFLINE', 'UV_FIND_LINKS',
                'VIRTUAL_ENV', 'NEUROSTUDIO_WORKER_PROFILE', 'CUDA_VISIBLE_DEVICES', 'PYTORCH_ALLOC_CONF'):
        monkeypatch.setenv(key, 'unwanted-value')
    env = bootstrap.clean_environment(tmp_path, system='win32')
    assert 'PYTHONHOME' not in env and 'UV_OFFLINE' not in env and 'CUDA_VISIBLE_DEVICES' not in env
    assert 'NEUROSTUDIO_WORKER_PROFILE' not in env and 'PYTORCH_ALLOC_CONF' not in env
    assert env['UV_DEFAULT_INDEX'] == 'https://pypi.org/simple'
    assert env['CUDA_DEVICE_ORDER'] == 'PCI_BUS_ID'
    assert env['TEMP'] == str(tmp_path / 'tmp')


def test_inventory_retries_old_driver_without_compute_cap(bootstrap, monkeypatch, tmp_path):
    executable = tmp_path / 'nvidia-smi.exe'
    executable.touch()
    monkeypatch.setattr(bootstrap.shutil, 'which', lambda _: str(executable))
    calls = []

    def query(command, **kwargs):
        calls.append(command)
        if 'compute_cap' in command[1]:
            return SimpleNamespace(returncode=1, stdout='')
        return SimpleNamespace(returncode=0, stdout='1, GPU B, 8192, 566.36, 00000000:02:00.0\n'
                               '0, GPU A, 4096, 566.36, 00000000:01:00.0\n')

    monkeypatch.setattr(bootstrap.subprocess, 'run', query)
    result = bootstrap.query_gpus()
    assert len(calls) == 2 and result[0]['name'] == 'GPU A'
    assert 'compute_cap' not in result[0]


def test_reports_include_failure_logs_without_model_or_executable(tmp_path):
    directory = tmp_path / 'Báo cáo & GPU'
    directory.mkdir()
    (directory / 'failure.log').write_text('details', encoding='utf-8')
    (directory / 'model.pt').write_bytes(b'not-a-real-model')
    (directory / 'tool.exe').write_bytes(b'not-an-executable')
    archive = save_report(directory, {'status': 'NOT_TESTED', 'message': '<script>bad</script>'})
    assert '&lt;script&gt;bad&lt;/script&gt;' in (directory / 'report.html').read_text(encoding='utf-8')
    with zipfile.ZipFile(archive) as bundle:
        assert 'failure.log' in bundle.namelist()
        assert 'model.pt' not in bundle.namelist() and 'tool.exe' not in bundle.namelist()
        assert json.loads(bundle.read('report.json'))['status'] == 'NOT_TESTED'


@pytest.mark.parametrize('name,kind', [('../escape', tarfile.REGTYPE), ('python/link', tarfile.SYMTYPE),
                                       ('python/C:/bad', tarfile.REGTYPE), ('python\\bad', tarfile.REGTYPE)])
def test_builder_rejects_unsafe_runtime_archive(tmp_path, name, kind):
    builder = load_script('_gpu_builder', ROOT / 'scripts/build_windows_gpu_test.py')
    archive = tmp_path / 'test.tar.gz'
    with tarfile.open(archive, 'w:gz') as bundle:
        member = tarfile.TarInfo(name)
        member.type = kind
        bundle.addfile(member, io.BytesIO())
    with pytest.raises(ValueError, match='Unsafe Python archive'):
        builder.extract_python(archive, tmp_path / 'out')


def test_builder_never_accepts_bad_cached_executable(tmp_path, monkeypatch):
    builder = load_script('_gpu_builder', ROOT / 'scripts/build_windows_gpu_test.py')
    (tmp_path / 'uv.exe').write_bytes(b'corrupted')
    good = b'correct verified download'
    monkeypatch.setattr(builder.urllib.request, 'urlopen', lambda *a, **kw: io.BytesIO(good))
    entry = {'filename': 'uv.exe', 'url': 'https://example.invalid/uv.exe',
             'sha256': hashlib.sha256(good).hexdigest()}
    assert builder.download(entry, tmp_path).read_bytes() == good


def test_case_failure_is_reported_and_returns_nonzero(tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError('CUDA fixture failure; not real GPU evidence')
    monkeypatch.setattr(runner, 'run_case', fail)
    monkeypatch.setattr(runner, 'bind_owner', lambda *a: None)
    code = runner.main(['--report-dir', str(tmp_path), '--expected-content', 'fixture', '--case', 'kernel'])
    result = json.loads((tmp_path / 'case.json').read_text(encoding='utf-8'))
    assert code == 1 and result['status'] == 'FAILED' and 'fixture failure' in result['error']


def test_cpu_torch_is_never_reported_as_cuda(tmp_path):
    torch = pytest.importorskip('torch')
    if torch.version.cuda:
        pytest.skip('This negative contract requires the CPU Torch build')
    with pytest.raises(RuntimeError, match='not NVIDIA CUDA'):
        runner.run_case('kernel', tmp_path, 0)


@pytest.mark.parametrize('name', ['iris_mlp', 'iris_seq'])
def test_export_check_uses_real_cpu_training_without_claiming_gpu(tmp_path, name):
    pytest.importorskip('torch')
    from neurostudio.engine.portable import train
    spec, dataset = runner.prepare_training(tmp_path, 'cpu', name=name)
    train(spec, dataset, tmp_path)
    manifest = json.loads((tmp_path / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['accelerator_backend'] == 'cpu'
    result = runner.validate_export(tmp_path, spec, dataset)
    assert result['export_bytes'] > 0 and result['inference'] and result['holdout']
