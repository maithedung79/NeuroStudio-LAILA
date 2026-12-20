"""Linux packaging/cleanup contracts. CPU CI is not physical CUDA acceptance."""
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time

import psutil
import pytest

from neurostudio import nvidia_acceptance as runner

ROOT = Path(__file__).resolve().parents[1]


def load_script(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def bootstrap(tmp_path):
    directory = tmp_path / 'Bộ cài Linux & test'
    directory.mkdir()
    shutil.copyfile(ROOT / 'packaging/nvidia-test/bootstrap.py', directory / 'bootstrap.py')
    shutil.copyfile(ROOT / 'src/neurostudio/gpu_test_report.py', directory / 'reporting.py')
    return load_script('_linux_gpu_bootstrap', directory / 'bootstrap.py')


@pytest.mark.parametrize('driver,cap,expected', [
    ('520.61.05', '6.1', 'cuda-legacy'), ('570.25.01', '8.6', 'cuda-legacy'),
    ('570.26', '8.6', 'cuda'), ('570.26.01', '12.0', 'cuda'),
    ('580.88', '7.0', 'cuda-legacy'), ('570.26', 'N/A', 'cuda'),
])
def test_linux_driver_thresholds_differ_from_windows(bootstrap, driver, cap, expected):
    assert bootstrap.select_profile({'driver_version': driver, 'compute_cap': cap}, system='linux') == expected


@pytest.mark.parametrize('driver,cap,requested,match', [
    ('520.61.04', '6.1', 'auto', '520.61.05'),
    ('570.25.01', '12.0', 'auto', 'Blackwell'),
    ('570.26', '6.1', 'cuda', 'CUDA_PROFILE_UNSUPPORTED'),
])
def test_linux_old_drivers_and_wrong_runtime_fail_closed(bootstrap, driver, cap, requested, match):
    with pytest.raises(RuntimeError, match=match):
        bootstrap.select_profile({'driver_version': driver, 'compute_cap': cap}, requested, system='linux')


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux library loader environment')
def test_linux_environment_clears_old_cuda_libraries(bootstrap, tmp_path, monkeypatch):
    monkeypatch.setenv('LD_LIBRARY_PATH', '/old-conda/lib')
    monkeypatch.setenv('LD_PRELOAD', '/old-library.so')
    env = bootstrap.clean_environment(tmp_path)
    assert 'LD_LIBRARY_PATH' not in env and 'LD_PRELOAD' not in env
    assert env['TMPDIR'] == str(tmp_path / 'tmp')


@pytest.mark.parametrize('mask', ['2,3', 'GPU-test-allocation', 'MIG-test-allocation', '', '-1'])
def test_linux_preserves_operator_gpu_visibility_mask(bootstrap, tmp_path, monkeypatch, mask):
    monkeypatch.setenv('CUDA_VISIBLE_DEVICES', mask)
    monkeypatch.setenv('CUDA_DEVICE_ORDER', 'PCI_BUS_ID')
    env = bootstrap.clean_environment(tmp_path, system='linux')
    assert env['CUDA_VISIBLE_DEVICES'] == mask and env['CUDA_DEVICE_ORDER'] == 'PCI_BUS_ID'


def test_linux_archive_allows_internal_file_aliases_and_rejects_escape(tmp_path):
    builder = load_script('_linux_archive', ROOT / 'scripts/build_windows_gpu_test.py')
    archive = tmp_path / 'python.tar.gz'
    with tarfile.open(archive, 'w:gz') as bundle:
        executable = tarfile.TarInfo('python/bin/python3.12')
        executable.size = 1
        bundle.addfile(executable, io.BytesIO(b'x'))
        link = tarfile.TarInfo('python/bin/python3')
        link.type = tarfile.SYMTYPE
        link.linkname = 'python3.12'
        bundle.addfile(link)
    if os.name != 'nt':
        builder.extract_python(archive, tmp_path / 'good', system='linux')
        assert (tmp_path / 'good/python/bin/python3').read_bytes() == b'x'
    with tarfile.open(archive, 'w:gz') as bundle:
        link = tarfile.TarInfo('python/escape')
        link.type = tarfile.SYMTYPE
        link.linkname = '../../outside'
        bundle.addfile(link)
    with pytest.raises(ValueError, match='Unsafe Python archive link'):
        builder.extract_python(archive, tmp_path / 'bad', system='linux')


def alive(pid):
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def await_file(path, process):
    deadline = time.monotonic() + 15
    while not path.is_file() and time.monotonic() < deadline and process.poll() is None:
        time.sleep(.05)
    assert path.is_file(), f'Child did not start; supervisor returncode={process.poll()}'


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux parent-death guard')
def test_linux_guard_reclaims_child_when_supervisor_is_killed(tmp_path):
    pidfile = tmp_path / 'guard-child.pid'
    child_code = ("import time,os; from pathlib import Path; "
                  "from neurostudio.nvidia_acceptance import bind_owner; bind_owner(int(__import__('sys').argv[1])); "
                  f"Path({str(pidfile)!r}).write_text(str(os.getpid())); time.sleep(60)")
    parent_code = ("import subprocess,sys,os,time; subprocess.Popen([sys.executable,'-I','-c',"
                   f"{child_code!r},str(os.getpid())]); time.sleep(60)")
    parent = subprocess.Popen([sys.executable, '-I', '-c', parent_code], start_new_session=True)
    pid = None
    try:
        await_file(pidfile, parent)
        pid = int(pidfile.read_text())
        assert alive(pid)
        parent.kill()
        parent.wait(timeout=10)
        deadline = time.monotonic() + 10
        while alive(pid) and time.monotonic() < deadline:
            time.sleep(.05)
        assert not alive(pid), 'GPU test child survived loss of supervisor'
    finally:
        runner.stop_process(parent)
        if pid and alive(pid):
            psutil.Process(pid).kill()


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux process-group cleanup')
def test_setup_timeout_kills_its_child_process_tree(bootstrap, tmp_path):
    pidfile = tmp_path / 'setup-child.pid'
    code = ("import subprocess,sys,time; from pathlib import Path; "
            "p=subprocess.Popen([sys.executable,'-I','-c','import time; time.sleep(60)']); "
            f"Path({str(pidfile)!r}).write_text(str(p.pid)); time.sleep(60)")
    try:
        with pytest.raises(TimeoutError):
            bootstrap.run_logged([sys.executable, '-I', '-c', code], tmp_path / 'timeout.log', dict(os.environ), timeout=1)
        pid = int(pidfile.read_text())
        deadline = time.monotonic() + 5
        while alive(pid) and time.monotonic() < deadline:
            time.sleep(.05)
        assert not alive(pid), 'Setup grandchild survived timeout'
    finally:
        if pidfile.is_file() and alive(int(pidfile.read_text())):
            psutil.Process(int(pidfile.read_text())).kill()


def test_native_worker_wrapper_honors_cancellation(tmp_path):
    pytest.importorskip('torch')
    spec, dataset = runner.prepare_training(tmp_path, 'cpu')
    (tmp_path / 'task.json').write_text(json.dumps({'kind': 'train', 'project': spec, 'dataset': dataset}))
    (tmp_path / 'cancel').touch()
    result = subprocess.run([sys.executable, '-I', '-m', 'neurostudio.nvidia_acceptance',
                             '--worker-dir', str(tmp_path), '--report-dir', str(tmp_path),
                             '--expected-content', 'CPU-helper-only', '--parent-pid', str(os.getpid())], timeout=60)
    assert result.returncode == 0
    assert json.loads((tmp_path / 'status.json').read_text())['state'] == 'CANCELLED'
