"""Validate image plans and offline wheel references without downloading GPU wheels."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("worker_build", ROOT / "packaging/worker/build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


@pytest.mark.parametrize("profile", build.PROFILES)
def test_each_image_has_one_runtime_and_pinned_locks(profile):
    plan = build.plan(profile)
    assert all((ROOT / "src/neurostudio" / name).is_file() for name in plan['locks'])
    assert (ROOT / "packaging/worker" / plan['dockerfile']).is_file()
    assert len([name for name in plan['locks'] if name.startswith('torch-')]) == (profile != 'cpu')
    assert (plan['worker_profile']=='torch-gpu') == (profile in {'cuda','cuda-legacy','rocm','xpu'})


@pytest.mark.parametrize("domain", ['download.pytorch.org','download-r2.pytorch.org'])
def test_local_wheels_keep_digest_and_markers_and_decode_filename(tmp_path, domain):
    wheel = 'torch-2.8.0+cpu-cp312-cp312-linux_x86_64.whl'
    (tmp_path / wheel).touch()
    text = f'--index-url https://pypi.org/simple\ntorch @ https://{domain}/whl/cpu/{wheel.replace("+", "%2B")}#sha256=abc ; sys_platform == "linux" \\\n    --hash=sha256:abc\n'
    local = build.local_requirements(text, tmp_path)
    assert 'file:///wheels/' + wheel + '#sha256=abc' in local
    assert '; sys_platform == "linux"' in local and '--hash=sha256:abc' in local
    assert '--index-url https://pypi.org/simple' in local
    with pytest.raises(ValueError, match='BUILD_WHEEL_ORIGIN'):
        build.local_requirements(text.replace(domain, 'untrusted.invalid'), tmp_path)
    (tmp_path / wheel).unlink()
    with pytest.raises(ValueError, match='BUILD_WHEEL_MISSING'):
        build.local_requirements(text, tmp_path)


def test_auto_plan_refuses_ambiguous_vendors_or_missing_pinned_device(monkeypatch):
    from neurostudio import gpu_worker
    monkeypatch.setattr(gpu_worker, 'discover', lambda _: [gpu_worker.GpuDevice('amd.com/gpu=0'), gpu_worker.GpuDevice('intel.com/gpu=0')])
    with pytest.raises(ValueError, match='AMBIGUOUS'):
        build.select_profile('auto', inventory={'recommended_profile':'rocm'})
    assert build.select_profile('auto', device='intel.com/gpu=0', inventory={'recommended_profile':'rocm'}) == 'xpu'
    with pytest.raises(ValueError, match='Pinned'):
        build.select_profile('auto', device='nvidia.com/gpu=0', inventory={'recommended_profile':'cpu'})
    monkeypatch.setattr(gpu_worker, 'discover', lambda _: [])
    assert build.select_profile('auto', inventory={'recommended_profile':'cpu'}) == 'torch-cpu'
    with pytest.raises(ValueError, match='MPS_NATIVE'):
        build.select_profile('auto', inventory={'recommended_profile':'mps'})


def test_inactive_platform_wheel_is_localized_but_not_required(tmp_path):
    text='torch @ https://download.pytorch.org/whl/cpu/torch-2.8.0%2Bcpu-cp312-cp312-win_amd64.whl#sha256=abc ; sys_platform == "win32" \\\n    --hash=sha256:abc\n'
    result=build.local_requirements(text,tmp_path)
    assert 'file:///wheels/torch-2.8.0+cpu-cp312-cp312-win_amd64.whl#sha256=abc' in result
    assert 'sys_platform == "win32"' in result and '--hash=sha256:abc' in result
    with pytest.raises(ValueError,match='MISSING'):
        build.local_requirements(text.replace('win32','linux'),tmp_path)
