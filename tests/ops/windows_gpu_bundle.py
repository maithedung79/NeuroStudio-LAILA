"""Exercise the actual BAT on Windows, including Unicode, spaces and CMD metacharacters.

No physical GPU is assumed. Setup-only must always report NOT_TESTED.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--bundle', type=Path)
    source.add_argument('--extracted-dir', type=Path)
    parser.add_argument('--check-integrity-only', action='store_true')
    args = parser.parse_args()
    if os.name != 'nt':
        raise RuntimeError('Run this check on native Windows')
    if args.bundle:
        base = Path('work/gpu Bộ cài ! & (test)').resolve()
        base.mkdir(parents=True)
        with zipfile.ZipFile(args.bundle) as bundle:
            bundle.extractall(base)
        root = base / 'LAILA-NVIDIA-Test'
    else:
        root = args.extracted_dir.resolve()
    manifest = json.loads((root / 'bundle.json').read_text(encoding='utf-8'))
    for name, expected in manifest['files'].items():
        with (root / name).open('rb') as stream:
            assert hashlib.file_digest(stream, 'sha256').hexdigest() == expected, name
    assert (root / 'Run-NVIDIA-Test.bat').is_file()
    if args.check_integrity_only:
        print(f'Delivered artifact verified: all {len(manifest["files"])} sealed files present, including hidden files.')
        return
    work = Path('work/gpu Thư viện ! & (test)').resolve()
    env = dict(os.environ, LAILA_GPU_TEST_NO_PAUSE='1', UV_OFFLINE='1',
               NEUROSTUDIO_WORKER_PROFILE='torch-cpu', PYTHONHOME='C:\\nonexistent-python',
               PSModulePath='C:\\nonexistent-ps-module')
    cmd = Path(os.environ['SystemRoot']) / 'System32/cmd.exe'
    launcher = root / 'Run-NVIDIA-Test.bat'
    powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    verified = subprocess.run([str(powershell), '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                               str(root / 'repair-vc.ps1'), '-Installer',
                               str(root / 'tools/vc_redist.x64.exe'), '-VerifyOnly'], timeout=120)
    assert verified.returncode == 0, 'Bundled VC++ installer signature did not verify'
    for _ in range(2):
        command = f'"{cmd}" /d /s /c ""{launcher}" --setup-check-only --no-open --work-dir "{work}""'
        result = subprocess.run(command, env=env, timeout=1200)
        assert result.returncode == 0, f'BAT failed: {result.returncode}'
        reports = sorted((root / 'Reports').glob('*/report.json'))
        report = json.loads(reports[-1].read_text(encoding='utf-8'))
        assert report['status'] == 'NOT_TESTED' and report['setup_check_only']
        assert report['stages'][-1] == {'name': 'library_setup', 'status': 'PASSED'}
        assert reports[-1].parent.with_suffix('.zip').is_file()
    # Standard hosted Windows runners have no NVIDIA GPU. Test the friend's
    # default invocation and its failure report before any CUDA downloads.
    command = f'"{cmd}" /d /s /c ""{launcher}" --no-open --work-dir "{work}""'
    assert subprocess.run(command, env=env, timeout=180).returncode == 1
    report_path = sorted((root / 'Reports').glob('*/report.json'))[-1]
    report = json.loads(report_path.read_text(encoding='utf-8'))
    assert report['status'] == 'NOT_TESTED' and 'NVIDIA_DRIVER_' in report['message']
    # Corruption is caught before any damaged Python/bootstrap file executes.
    with (root / 'bootstrap.py').open('a', encoding='utf-8') as stream:
        stream.write('\n# corruption fixture\n')
    command = f'"{cmd}" /d /s /c ""{launcher}" --setup-check-only --no-open --work-dir "{work}""'
    assert subprocess.run(command, env=env, timeout=120).returncode != 0
    assert 'Damaged or changed file' in (root / 'Reports/launcher-error.txt').read_text(encoding='utf-8-sig')
    print('Windows BAT verified: setup, cached rerun, Unicode/metacharacter paths, inherited env, '
          'missing NVIDIA driver, installer signature and corruption detection.')


if __name__ == '__main__':
    main()
