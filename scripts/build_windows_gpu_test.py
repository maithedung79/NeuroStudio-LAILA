"""Cross-build a Windows x64 NVIDIA test ZIP. No CUDA wheels downloaded at build time."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / 'packaging/windows-gpu-test'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def download(entry, cache):
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / entry['filename']
    if target.is_file() and digest(target) == entry['sha256']:
        return target
    temporary = target.with_suffix(target.suffix + '.partial')
    for attempt in range(3):
        try:
            print('Downloading ' + entry['filename'], flush=True)
            with urllib.request.urlopen(entry['url'], timeout=120) as response, temporary.open('wb') as stream:
                shutil.copyfileobj(response, stream)
            if digest(temporary) != entry['sha256']:
                raise ValueError('SHA256 mismatch: ' + entry['filename'])
            temporary.replace(target)
            return target
        except (OSError, ValueError):
            temporary.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(1)
    raise RuntimeError('Unreachable download state')


def extract_python(archive, destination, *, system='win32'):
    with tarfile.open(archive) as bundle:
        for member in bundle.getmembers():
            path = Path(member.name)
            valid_type = member.isdir() or member.isfile() or (system == 'linux' and member.issym())
            if (not valid_type or path.is_absolute()
                    or '..' in path.parts or '\\' in member.name or ':' in member.name
                    or not path.parts or path.parts[0] != 'python'):
                raise ValueError('Unsafe Python archive member: ' + member.name)
            if member.issym():
                linked = (destination / path.parent / member.linkname).resolve()
                if not linked.is_relative_to((destination / 'python').resolve()):
                    raise ValueError('Unsafe Python archive link: ' + member.name)
        bundle.extractall(destination, filter='data')
    executable = 'python/python.exe' if system == 'win32' else 'python/bin/python3'
    if not (destination / executable).is_file():
        raise ValueError('Python executable absent from portable archive')


def wheel_build_info(wheel):
    spec = importlib.util.spec_from_file_location('_bundle_build_info', ROOT / 'src/neurostudio/build_info.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with zipfile.ZipFile(wheel) as bundle:
        meta = json.loads(bundle.read('neurostudio/_build_meta.json'))
        content = hashlib.sha256()
        for name in sorted(bundle.namelist()):
            if not name.startswith('neurostudio/') or name.endswith('/'):
                continue
            relative = name.removeprefix('neurostudio/')
            if relative == '_build_meta.json':
                continue
            if Path(relative).suffix in {'.py', '.json', '.lock'} or relative.startswith('static/'):
                content.update(relative.encode('utf-8') + b'\0')
                content.update(hashlib.sha256(bundle.read(name)).hexdigest().encode('ascii') + b'\n')
        if content.hexdigest() != meta['content_sha256'] or content.hexdigest() != module.compute_content_sha256():
            raise ValueError('Wheel content does not match sealed metadata and current source; rebuild the wheel')
        return {'content_sha256': content.hexdigest(), 'git_sha': meta.get('git_sha'),
                'git_clean': meta.get('git_clean')}


def build(wheel, output, cache, *, allow_dirty=False):
    status = subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True)
    if status.strip() and not allow_dirty:
        raise ValueError('Commit changes before building a distributable (or --allow-dirty for development only)')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    build_info = wheel_build_info(wheel)
    if not allow_dirty and (not build_info['git_clean'] or build_info['git_sha'] != commit[:12]):
        raise ValueError('Rebuild wheel from the clean current commit before distribution')
    runtime = json.loads((TEMPLATES / 'runtime.json').read_text(encoding='utf-8'))
    uv = json.loads((ROOT / 'packaging/uv.json').read_text(encoding='utf-8'))['files']['windows-x64']
    python = download(runtime['python'], cache)
    uv_path = download({'filename': 'uv.whl', 'url': uv['url'], 'sha256': uv['digests']['sha256']}, cache)
    visual_cpp = download(runtime['visual_cpp'], cache)
    output.mkdir(parents=True, exist_ok=True)
    target = output / 'LAILA-NVIDIA-Test-Windows-x64.zip'
    with tempfile.TemporaryDirectory(prefix='laila-nvidia-build-', dir=cache.parent) as temporary:
        stage = Path(temporary)
        extract_python(python, stage)
        tools = stage / 'tools'
        tools.mkdir()
        with zipfile.ZipFile(uv_path) as bundle:
            executable = next(name for name in bundle.namelist() if name.endswith('/scripts/uv.exe'))
            (tools / 'uv.exe').write_bytes(bundle.read(executable))
            for name in bundle.namelist():
                if '/licenses/' in name and not name.endswith('/'):
                    (tools / Path(name).name).write_bytes(bundle.read(name))
        shutil.copyfile(visual_cpp, tools / 'vc_redist.x64.exe')
        for name in ('Run-NVIDIA-Test.bat', 'Run-NVIDIA-Test.ps1', 'repair-vc.ps1', 'README-VI.txt'):
            shutil.copyfile(TEMPLATES / name, stage / name)
        shutil.copyfile(ROOT / 'packaging/nvidia-test/bootstrap.py', stage / 'bootstrap.py')
        shutil.copyfile(ROOT / 'packaging/nvidia-test/torch_probe.py', stage / 'torch_probe.py')
        # CMD scripts must also work when cross-built from an LF-only Linux checkout.
        bat = stage / 'Run-NVIDIA-Test.bat'
        bat.write_bytes(bat.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
        for source, name in [('gpu_test_report.py', 'reporting.py'), ('winjob.py', 'winjob.py')]:
            shutil.copyfile(ROOT / 'src/neurostudio' / source, stage / name)
        (stage / 'app').mkdir()
        shutil.copyfile(wheel, stage / 'app' / wheel.name)
        (stage / 'locks').mkdir()
        with zipfile.ZipFile(wheel) as bundle:
            for name in ('core-runtime.lock', 'engine-base.lock', 'torch-cuda.lock', 'torch-cuda-legacy.lock'):
                (stage / 'locks' / name).write_bytes(bundle.read('neurostudio/' + name))
        for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'THIRD_PARTY_WEB_LICENSES.txt'):
            shutil.copyfile(ROOT / name, stage / name)
        manifest = {'schema': 1, 'commit': commit, 'source_dirty': bool(status.strip()),
                    'build': build_info, 'wheel': 'app/' + wheel.name, 'sources': {'runtime': runtime, 'uv': uv},
                    'files': {path.relative_to(stage).as_posix(): digest(path)
                              for path in sorted(stage.rglob('*')) if path.is_file()}}
        (stage / 'bundle.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(stage.rglob('*')):
                if path.is_file():
                    bundle.write(path, 'LAILA-NVIDIA-Test/' + path.relative_to(stage).as_posix())
    target.with_suffix('.zip.sha256').write_text(digest(target) + '\n', encoding='ascii')
    print(target, flush=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wheel', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--cache-dir', type=Path, default=ROOT / 'work/windows-gpu/cache')
    parser.add_argument('--allow-dirty', action='store_true')
    args = parser.parse_args()
    build(args.wheel, args.output_dir, args.cache_dir, allow_dirty=args.allow_dirty)


if __name__ == '__main__':
    main()
