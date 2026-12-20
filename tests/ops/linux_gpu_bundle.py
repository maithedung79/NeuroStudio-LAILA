"""Run the actual delivered Linux launcher; never count CPU CI as GPU acceptance."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile


def verify(root):
    manifest = json.loads((root / 'bundle.json').read_text(encoding='utf-8'))
    for name, expected in manifest['files'].items():
        with (root / name).open('rb') as stream:
            assert hashlib.file_digest(stream, 'sha256').hexdigest() == expected, name
    subprocess.run(['sha256sum', '--check', '--status', 'SHA256SUMS'], cwd=root, check=True)
    assert (root / 'Run-NVIDIA-Test.sh').is_file()
    return len(manifest['files'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--bundle', type=Path)
    source.add_argument('--extracted-dir', type=Path)
    parser.add_argument('--check-integrity-only', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'linux':
        raise RuntimeError('Run this check on native Linux')
    base = Path('work/linux Bộ cài ! & (test)').resolve()
    base.mkdir(parents=True)
    if args.bundle:
        with zipfile.ZipFile(args.bundle) as bundle:
            bundle.extractall(base)
        root = base / 'LAILA-NVIDIA-Test'
    else:
        root = base / 'LAILA-NVIDIA-Test'
        shutil.copytree(args.extracted_dir, root)
    print('Verified delivered files:', verify(root), flush=True)
    if args.check_integrity_only:
        return
    # ZIP/GitHub downloads do not preserve executable permissions. Exercise the
    # exact user command in this state, with inherited Conda/uv/Python settings.
    for path in root.rglob('*'):
        if path.is_file():
            path.chmod(0o644)
    work = Path('work/linux Thư viện ! & (test)').resolve()
    env = dict(os.environ, UV_OFFLINE='1', NEUROSTUDIO_WORKER_PROFILE='torch-cpu',
               PYTHONHOME='/nonexistent-python', PYTHONPATH='/nonexistent-package-path')
    launcher = root / 'Run-NVIDIA-Test.sh'
    for _ in range(2):
        result = subprocess.run(['bash', launcher, '--setup-check-only', '--no-open', '--work-dir', work],
                                cwd=base, env=env, timeout=1200)
        assert result.returncode == 0, f'Linux launcher failed: {result.returncode}'
        reports = sorted((root / 'Reports').glob('*/report.json'))
        report = json.loads(reports[-1].read_text(encoding='utf-8'))
        assert report['status'] == 'NOT_TESTED' and report['setup_check_only']
        assert report['stages'][-1] == {'name': 'library_setup', 'status': 'PASSED'}
        assert reports[-1].parent.with_suffix('.zip').is_file()
        verify(root)  # Re-running must never rewrite sealed bytecode/runtime files.
    result = subprocess.run(['bash', launcher, '--no-open', '--work-dir', work], cwd=base, env=env, timeout=180)
    assert result.returncode == 1
    report = json.loads(sorted((root / 'Reports').glob('*/report.json'))[-1].read_text(encoding='utf-8'))
    assert report['status'] == 'NOT_TESTED' and 'NVIDIA_DRIVER_' in report['message']
    with (root / 'bootstrap.py').open('a', encoding='utf-8') as stream:
        stream.write('\n# corruption fixture\n')
    assert subprocess.run(['bash', launcher, '--setup-check-only', '--no-open', '--work-dir', work],
                          cwd=base, env=env, timeout=120).returncode != 0
    assert 'Damaged/missing' in (root / 'Reports/launcher-error.txt').read_text(encoding='utf-8')
    print('Linux SH verified: first install, cached rerun, Unicode/special paths, executable bits, inherited env, '
          'missing NVIDIA driver, integrity and failure reports.')


if __name__ == '__main__':
    main()
