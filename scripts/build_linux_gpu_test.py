"""Build a Linux x64 NVIDIA acceptance ZIP with Python/uv, without GPU wheel downloads."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / 'packaging/linux-gpu-test'
_spec = importlib.util.spec_from_file_location('_nvidia_bundle_common', ROOT / 'scripts/build_windows_gpu_test.py')
common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(common)


def build(wheel, output, cache, *, allow_dirty=False):
    status = subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True)
    if status.strip() and not allow_dirty:
        raise ValueError('Commit changes before building a distributable (or --allow-dirty for development only)')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    build_info = common.wheel_build_info(wheel)
    if not allow_dirty and (not build_info['git_clean'] or build_info['git_sha'] != commit[:12]):
        raise ValueError('Rebuild wheel from the clean current commit before distribution')
    runtime = json.loads((TEMPLATES / 'runtime.json').read_text(encoding='utf-8'))
    uv = json.loads((ROOT / 'packaging/uv.json').read_text(encoding='utf-8'))['files']['linux-x64']
    python = common.download(runtime['python'], cache)
    uv_path = common.download({'filename': 'uv.whl', 'url': uv['url'], 'sha256': uv['digests']['sha256']}, cache)
    output.mkdir(parents=True, exist_ok=True)
    target = output / 'LAILA-NVIDIA-Test-Linux-x64.zip'
    with tempfile.TemporaryDirectory(prefix='laila-nvidia-build-', dir=cache.parent) as temporary:
        stage = Path(temporary)
        common.extract_python(python, stage, system='linux')
        # ZIP members are regular files, including internal Python file aliases.
        # This keeps the package usable after GitHub drops symlinks/permissions.
        for path in stage.rglob('*'):
            if path.is_symlink():
                if not path.is_file():
                    raise ValueError('Unexpected non-file alias in portable Python: ' + str(path))
                source = path.resolve()
                path.unlink()
                shutil.copyfile(source, path)
        tools = stage / 'tools'
        tools.mkdir()
        with zipfile.ZipFile(uv_path) as bundle:
            executable = next(name for name in bundle.namelist() if name.endswith('/scripts/uv'))
            (tools / 'uv').write_bytes(bundle.read(executable))
            for name in bundle.namelist():
                if '/licenses/' in name and not name.endswith('/'):
                    (tools / Path(name).name).write_bytes(bundle.read(name))
        for name in ('Run-NVIDIA-Test.sh', 'README-VI.txt'):
            shutil.copyfile(TEMPLATES / name, stage / name)
        launcher = stage / 'Run-NVIDIA-Test.sh'
        launcher.write_bytes(launcher.read_bytes().replace(b'\r\n', b'\n'))
        for source, name in [(ROOT / 'packaging/nvidia-test/bootstrap.py', 'bootstrap.py'),
                             (ROOT / 'packaging/nvidia-test/torch_probe.py', 'torch_probe.py'),
                             (ROOT / 'src/neurostudio/gpu_test_report.py', 'reporting.py'),
                             (ROOT / 'src/neurostudio/winjob.py', 'winjob.py')]:
            shutil.copyfile(source, stage / name)
        (stage / 'app').mkdir()
        shutil.copyfile(wheel, stage / 'app' / wheel.name)
        (stage / 'locks').mkdir()
        with zipfile.ZipFile(wheel) as bundle:
            for name in ('core-runtime.lock', 'engine-base.lock', 'torch-cuda.lock', 'torch-cuda-legacy.lock'):
                (stage / 'locks' / name).write_bytes(bundle.read('neurostudio/' + name))
        for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'THIRD_PARTY_WEB_LICENSES.txt'):
            shutil.copyfile(ROOT / name, stage / name)
        manifest = {'schema': 1, 'platform': 'linux-x64', 'commit': commit, 'source_dirty': bool(status.strip()),
                    'build': build_info, 'wheel': 'app/' + wheel.name, 'sources': {'runtime': runtime, 'uv': uv},
                    'files': {path.relative_to(stage).as_posix(): common.digest(path)
                              for path in sorted(stage.rglob('*')) if path.is_file()}}
        (stage / 'bundle.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        (stage / 'SHA256SUMS').write_text(''.join(
            common.digest(path) + '  ' + path.relative_to(stage).as_posix() + '\n'
            for path in sorted(stage.rglob('*')) if path.is_file()), encoding='utf-8')
        with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(stage.rglob('*')):
                if path.is_file():
                    bundle.write(path, 'LAILA-NVIDIA-Test/' + path.relative_to(stage).as_posix())
    target.with_suffix('.zip.sha256').write_text(common.digest(target) + '\n', encoding='ascii')
    print(target, flush=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wheel', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--cache-dir', type=Path, default=ROOT / 'work/linux-gpu/cache')
    parser.add_argument('--allow-dirty', action='store_true')
    args = parser.parse_args()
    build(args.wheel, args.output_dir, args.cache_dir, allow_dirty=args.allow_dirty)


if __name__ == '__main__':
    main()
