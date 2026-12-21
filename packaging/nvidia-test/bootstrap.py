"""Shared Windows/Linux NVIDIA bootstrap. Standard library only until setup completes."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback
import uuid
from urllib.parse import unquote, urlparse

# -I intentionally excludes the script directory from sys.path.
ROOT = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('gpu_test_report', ROOT / 'reporting.py')
_reporting = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_reporting)
save_report = _reporting.save_report


def acquire_environment_lock(work):
    handle = (work / 'nvidia-test.lock').open('a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            if handle.seek(0, 2) == 0:
                handle.write(b'0')
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise RuntimeError('ENVIRONMENT_BUSY: Another test uses this work directory. Wait for it to finish or choose another --work-dir.') from None
    return handle


def import_deadline(raw):
    try:
        value = int(raw)
    except ValueError:
        raise argparse.ArgumentTypeError('Import timeout must be an integer from 60 to 1800 seconds.') from None
    if not 60 <= value <= 1800:
        raise argparse.ArgumentTypeError('Import timeout must be from 60 to 1800 seconds.')
    return value


def clean_environment(work, *, system=None):
    system = system or sys.platform
    env = dict(os.environ)
    for key in list(env):
        upper = key.upper()
        if system == 'linux' and upper == 'CUDA_VISIBLE_DEVICES':
            continue  # Respect GPUs allocated by a scheduler/container/operator.
        if (upper.startswith(('UV_', 'PIP_', 'PYTHON', 'NEUROSTUDIO_', 'CONDA_'))
                or upper in {'VIRTUAL_ENV', 'CUDA_VISIBLE_DEVICES', 'CUDA_DEVICE_ORDER', 'PYTORCH_CUDA_ALLOC_CONF',
                             'PYTORCH_ALLOC_CONF', 'CUDA_LAUNCH_BLOCKING'}):
            del env[key]
    env.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONNOUSERSITE='1',
               UV_PYTHON_DOWNLOADS='never', UV_CACHE_DIR=str(work / 'cache'), UV_NO_CONFIG='1',
               UV_DEFAULT_INDEX='https://pypi.org/simple', UV_HTTP_RETRIES='3', UV_HTTP_TIMEOUT='120',
               UV_CONCURRENT_DOWNLOADS='2', UV_LINK_MODE='copy', UV_NO_PROGRESS='1',
               CUDA_DEVICE_ORDER=(os.environ.get('CUDA_DEVICE_ORDER', 'FASTEST_FIRST')
                                  if system == 'linux' and 'CUDA_VISIBLE_DEVICES' in os.environ else 'PCI_BUS_ID'),
               CUBLAS_WORKSPACE_CONFIG=':4096:8',
               OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MPLBACKEND='Agg',
               TEMP=str(work / 'tmp'), TMP=str(work / 'tmp'), TMPDIR=str(work / 'tmp'))
    if system == 'linux':
        env.pop('LD_PRELOAD', None)
        env.pop('LD_LIBRARY_PATH', None)
    return env


def query_gpus(*, system=None):
    system = system or sys.platform
    candidates = [shutil.which('nvidia-smi.exe'),
                  str(Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'System32/nvidia-smi.exe'),
                  str(Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'NVIDIA Corporation/NVSMI/nvidia-smi.exe')] if system == 'win32' else [
                      shutil.which('nvidia-smi'), '/usr/bin/nvidia-smi', '/usr/local/bin/nvidia-smi']
    executable = next((path for path in candidates if path and Path(path).is_file()), None)
    if not executable:
        raise RuntimeError('NVIDIA_DRIVER_MISSING: Install/update the NVIDIA driver using your OS/vendor instructions, reboot if requested, then run again.')
    base = 'index,name,memory.total,driver_version,pci.bus_id'
    for fields in (base + ',compute_cap', base):
        result = subprocess.run([executable, '--query-gpu=' + fields, '--format=csv,noheader,nounits'],
                                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
        if result.returncode == 0:
            rows = [dict(zip(fields.split(','), (cell.strip() for cell in row), strict=True))
                    for row in csv.reader(result.stdout.splitlines(), skipinitialspace=True) if row]
            if rows:
                return sorted(rows, key=lambda row: row['pci.bus_id'])
    raise RuntimeError('NVIDIA_DRIVER_UNAVAILABLE: nvidia-smi could not communicate with the driver. Check driver/device permissions and reboot if needed.')


def select_profile(gpu, requested='auto', *, system=None):
    system = system or sys.platform
    driver = tuple(int(part) for part in gpu['driver_version'].split('.'))
    driver = (driver + (0, 0, 0))[:3]
    legacy_min = (522, 6, 0) if system == 'win32' else (520, 61, 5)
    modern_min = (570, 65, 0) if system == 'win32' else (570, 26, 0)
    legacy_text = '522.06' if system == 'win32' else '520.61.05'
    modern_text = '570.65' if system == 'win32' else '570.26'
    try:
        capability = float(gpu.get('compute_cap', 'nan'))
    except ValueError:
        capability = float('nan')
    if driver < legacy_min:
        raise RuntimeError(f'NVIDIA_DRIVER_TOO_OLD: Need NVIDIA driver >= {legacy_text} on this OS.')
    if capability < 5:
        raise RuntimeError('GPU_TOO_OLD: This CUDA runtime requires compute capability >= 5.0.')
    modern = driver >= modern_min and (capability >= 7.5 or capability != capability)
    profile = ('cuda' if modern else 'cuda-legacy') if requested == 'auto' else requested
    if capability >= 10 and (profile != 'cuda' or driver < modern_min):
        raise RuntimeError(f'NVIDIA_DRIVER_TOO_OLD: Blackwell requires CUDA 12.8 profile and driver >= {modern_text}.')
    if profile == 'cuda' and not modern:
        raise RuntimeError(f'CUDA_PROFILE_UNSUPPORTED: CUDA 12.8 needs driver >= {modern_text} and compute capability >= 7.5. Try --profile cuda-legacy.')
    return profile


def dependency_environment(work, profile, *, system=None):
    """Reuse dependencies across app builds, including the first shipped bundles."""
    system = system or sys.platform
    names = ['core-runtime.lock', 'engine-base.lock']
    if profile != 'setup-only':
        names.append('torch-' + profile + '.lock')
    digest = hashlib.sha256((system + '|cpython-3.12.10|' + profile).encode())
    for name in names:
        digest.update((ROOT / 'locks' / name).read_bytes())
    key = digest.hexdigest()[:12]
    canonical = work / ('env-' + profile + '-' + key)
    executable = Path('Scripts/python.exe' if system == 'win32' else 'bin/python')
    if (canonical / executable).is_file():
        return canonical, key
    # Older bundles named the venv after app content. Preserve its location;
    # moving a Windows venv would invalidate embedded script launcher paths.
    candidates = [path for path in work.glob('env-' + profile + '-*')
                  if re.fullmatch(re.escape('env-' + profile + '-') + r'[0-9a-f]{12}', path.name)
                  and not path.is_symlink() and (path / executable).is_file()
                  and runtime_installed(path, profile, system=system)]
    if candidates:
        return max(candidates, key=lambda path: path.stat().st_mtime), key
    return canonical, key


def runtime_installed(venv, profile, *, system=None):
    """Observe large locked packages without importing any Torch DLLs.

    This is a disk-space/reuse hint, not package verification or a GPU pass.
    The usual hash-locked install, pip check and real import still follow.
    """
    system = system or sys.platform
    if profile == 'setup-only':
        return False
    site = venv / ('Lib/site-packages' if system == 'win32' else 'lib/python3.12/site-packages')
    expected = {}
    for line in (ROOT / 'locks' / ('torch-' + profile + '.lock')).read_text(encoding='utf-8').splitlines():
        if line.startswith(('torch @ ', 'torchvision @ ')) and f"sys_platform == '{system}'" in line:
            filename = Path(unquote(urlparse(line.split(' @ ', 1)[1].split(';', 1)[0].strip()).path)).name
            name, version, *_ = filename.split('-')
            expected[name] = version
    if set(expected) != {'torch', 'torchvision'}:
        return False
    for name, version in expected.items():
        metadata = site / f'{name}-{version}.dist-info/METADATA'
        if not metadata.is_file() or not (site / name / '__init__.py').is_file():
            return False
        try:
            headers = metadata.read_text(encoding='utf-8', errors='replace').split('\n\n', 1)[0].splitlines()
        except OSError:
            return False
        if f'Name: {name}' not in headers or f'Version: {version}' not in headers:
            return False
    return True


def probe_runtime(python, directory, env, report, *, timeout=600):
    status_file = directory / 'torch-probe.json'
    status_file.unlink(missing_ok=True)
    command = [python, '-I', '-u', '-X', 'utf8', '-X', 'faulthandler', '-X', 'importtime',
               ROOT / 'torch_probe.py', '--status-file', status_file]
    timed_out = False
    try:
        code = run_logged(command, directory / 'torch-import.log', env, timeout=timeout, progress_file=status_file)
    except TimeoutError:
        timed_out = True
        code = None
    data = json.loads(status_file.read_text(encoding='utf-8')) if status_file.is_file() else {
        'stage': 'before_python_probe', 'state': 'NOT_STARTED'}
    report['runtime_probe'] = {**data, 'exit_code': code, 'timeout_seconds': timeout}
    if timed_out:
        report['runtime_probe']['state'] = 'TIMED_OUT'
        pending = status_file.with_suffix('.pending')
        pending.write_text(json.dumps(report['runtime_probe'], indent=2) + '\n', encoding='utf-8')
        pending.replace(status_file)
        save_report(directory, report, archive=False)
        raise TimeoutError(f'TORCH_IMPORT_TIMEOUT: Exceeded {timeout}s at {data["stage"]}. '
                           'See torch-import.log and torch-probe.json. GPU tests have not started. '
                           'For a slow first import, retry with --import-timeout-seconds 1200.')
    if code == 0 and data.get('state') != 'COMPLETED':
        raise RuntimeError('TORCH_IMPORT_INCOMPLETE: Probe exited without a completed import record.')
    return code


def run_logged(command, log_path, env, *, timeout=3600, progress_file=None):
    print('  ' + Path(command[0]).name + ' ' + ' '.join(str(a) for a in command[1:3]), flush=True)
    # Write straight to a file to avoid pipe deadlocks and console encoding failures.
    with log_path.open('a', encoding='utf-8') as log:
        log.write('\nCOMMAND: ' + json.dumps([str(item) for item in command], ensure_ascii=False) + '\n')
        log.flush()
        process = subprocess.Popen([str(item) for item in command], stdout=log, stderr=log,
                                   env=env, cwd=ROOT, stdin=subprocess.DEVNULL, start_new_session=os.name != 'nt')
        deadline = time.monotonic() + timeout
        heartbeat = time.monotonic() + 20
        try:
            while process.poll() is None:
                if time.monotonic() > deadline:
                    raise TimeoutError(f'Command exceeded {timeout} seconds; see {log_path.name}')
                if time.monotonic() > heartbeat:
                    print(f'  Still running... {log_path.name}: {log_path.stat().st_size // 1024} KiB logged', flush=True)
                    if progress_file and progress_file.is_file():
                        try:
                            progress = json.loads(progress_file.read_text(encoding='utf-8'))
                            print('  Runtime stage: ' + progress.get('stage', 'starting'), flush=True)
                        except (ValueError, OSError):
                            pass
                    heartbeat = time.monotonic() + 20
                time.sleep(.25)
            return process.returncode
        finally:
            if process.poll() is None:
                if os.name == 'nt':
                    subprocess.run([str(Path(os.environ['SystemRoot']) / 'System32/taskkill.exe'),
                                    '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=30)
                else:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                process.wait(timeout=30)


def new_report_directory(work):
    name = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    for base in (ROOT / 'Reports', work / 'Reports', Path(os.environ.get('TMPDIR', os.environ.get('TEMP', '.'))) / 'LAILA-Reports'):
        try:
            directory = base / name
            directory.mkdir(parents=True)
            (directory / 'write-test').touch()
            (directory / 'write-test').unlink()
            return directory
        except OSError:
            continue
    raise RuntimeError('Cannot create a report folder. Extract the ZIP to a writable local disk.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-dir', type=Path)
    parser.add_argument('--profile', choices=['auto', 'cuda', 'cuda-legacy'], default='auto')
    parser.add_argument('--device-index', type=int, default=0, help='CUDA ordinal in PCI bus order')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--setup-check-only', action='store_true', help='CI bootstrap check; NEVER a GPU pass')
    modes.add_argument('--runtime-check-only', action='store_true', help='Install/import CUDA wheels only; NEVER a GPU pass')
    parser.add_argument('--import-timeout-seconds', type=import_deadline, default=600,
                        metavar='60..1800', help='First Torch import deadline, default 600 seconds')
    parser.add_argument('--no-open', action='store_true')
    args = parser.parse_args(argv)
    default_work = (Path(os.environ.get('LOCALAPPDATA', str(ROOT))) / 'LAILA/NvidiaTest' if sys.platform == 'win32'
                    else Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))) / 'laila/nvidia-test')
    work = (args.work_dir or default_work).resolve()
    directory = new_report_directory(work)
    report = {'status': 'NOT_TESTED', 'message': 'Preparing isolated environment', 'stages': [],
              'selected_cuda_index': args.device_index, 'setup_check_only': args.setup_check_only,
              'runtime_check_only': args.runtime_check_only,
              'platform': platform.platform()}
    exit_code = 1
    environment_lock = None
    try:
        save_report(directory, report)
        if sys.platform not in {'win32', 'linux'} or sys.maxsize < 2**32 or platform.machine().lower() not in {'amd64', 'x86_64'}:
            raise RuntimeError('This portable bundle requires Windows/Linux x86_64.')
        if sys.platform == 'linux':
            libc, version = platform.libc_ver()
            if libc != 'glibc' or tuple(int(part) for part in version.split('.')[:2]) < (2, 28):
                raise RuntimeError('GLIBC_UNSUPPORTED: Need glibc >= 2.28 (e.g. Ubuntu 20.04+, Debian 11+); musl/Alpine is not supported.')
            try:
                distro = platform.freedesktop_os_release()
                report['linux_distribution'] = {key: distro.get(key) for key in ('ID', 'VERSION_ID', 'PRETTY_NAME')}
            except OSError:
                pass
        if sys.platform == 'win32' and len(str(work)) > 100:
            raise RuntimeError('WORK_PATH_TOO_LONG: Run with --work-dir C:\\LailaGpu (or another short writable folder).')
        if work.is_relative_to(ROOT / 'python'):
            raise RuntimeError('Choose a work folder outside the bundled Python runtime.')
        work.mkdir(parents=True, exist_ok=True)
        environment_lock = acquire_environment_lock(work)
        for folder in ('cache', 'tmp'):
            (work / folder).mkdir(exist_ok=True)
        env = clean_environment(work)
        # Own job object ensures interrupted setup reclaims its own children.
        spec = importlib.util.spec_from_file_location('winjob', ROOT / 'winjob.py')
        winjob = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(winjob)
        winjob.bind_worker()
        manifest = json.loads((ROOT / 'bundle.json').read_text(encoding='utf-8'))
        report['bundle'] = {key: manifest[key] for key in ('commit', 'build', 'wheel')}
        if args.setup_check_only:
            profile = 'setup-only'
        elif args.runtime_check_only:
            if args.profile == 'auto':
                raise RuntimeError('Runtime-only checks require --profile cuda or --profile cuda-legacy; no GPU success will be reported.')
            profile = args.profile
        else:
            gpus = query_gpus()
            report['nvidia_inventory'] = gpus
            visibility = env.get('CUDA_VISIBLE_DEVICES') if sys.platform == 'linux' else None
            visible_count = len(gpus)
            if visibility is not None:
                tokens = [token.strip() for token in visibility.split(',') if token.strip()]
                if not tokens or '-1' in tokens:
                    raise RuntimeError('CUDA_HIDDEN: CUDA_VISIBLE_DEVICES hides GPUs. Run within a valid GPU allocation; the tool will preserve the operator mask.')
                visible_count = len(tokens)
                report['cuda_visibility_restricted'] = True
                report['cuda_device_order'] = env['CUDA_DEVICE_ORDER']
            if not 0 <= args.device_index < visible_count:
                raise RuntimeError('INVALID_DEVICE_INDEX: Select an index listed in the NVIDIA inventory.')
            # nvidia-smi lists physical devices; a mask/UUID/MIG allocation can
            # reorder them. Do not infer masked capabilities from another card.
            # Torch's real kernel probe is authoritative; legacy can be forced.
            gpu = gpus[args.device_index] if visibility is None else {**gpus[0], 'compute_cap': 'N/A'}
            profile = select_profile(gpu, args.profile)
        report['profile'] = profile
        report['stages'].append({'name': 'preflight', 'status': 'PASSED'})
        save_report(directory, report, archive=False)
        venv, dependency_key = dependency_environment(work, profile)
        reused = runtime_installed(venv, profile)
        report.update(environment_name=venv.name, dependency_key=dependency_key, existing_runtime_detected=reused)
        minimum = 3 if args.setup_check_only else (2 if reused else (18 if sys.platform == 'win32' else 30))
        free = shutil.disk_usage(work).free / 1024**3
        report['free_disk_gib'] = round(free, 2)
        if free < minimum:
            alternate = ('Run-NVIDIA-Test.bat --work-dir D:\\LailaGpu' if sys.platform == 'win32'
                         else 'bash Run-NVIDIA-Test.sh --work-dir /path/on/another/drive/laila-gpu')
            raise RuntimeError(f'DISK_SPACE: Need {minimum} GiB free on the work drive; found {free:.1f}. Run {alternate} to use another drive.')
        python_home = work / 'python-3.12.10'
        # Copy to a stable path: the venv must survive moving/deleting the original ZIP folder.
        if not (python_home / '.ready').is_file():
            shutil.copytree(ROOT / 'python', python_home, dirs_exist_ok=True)
            (python_home / '.ready').touch()
        uv = ROOT / ('tools/uv.exe' if sys.platform == 'win32' else 'tools/uv')
        python = venv / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
        setup_log = directory / 'setup.log'

        def checked(command, *, timeout=3600):
            code = run_logged(command, setup_log, env, timeout=timeout)
            if code:
                raise RuntimeError(f'SETUP_FAILED: {Path(command[0]).name} exited {code}; see setup.log. '
                                   'Check internet, disk space, proxy/firewall and rerun; downloaded cache is reused.')

        if not python.exists():
            base_python = python_home / ('python.exe' if sys.platform == 'win32' else 'bin/python3')
            checked([uv, '--no-config', 'venv', venv, '--python', base_python], timeout=120)
        install = [uv, '--no-config', 'pip', 'install', '--python', python, '--require-hashes',
                   '--only-binary', ':all:',
                   '--index-url', 'https://pypi.org/simple', '-r', ROOT / 'locks/core-runtime.lock',
                   '-r', ROOT / 'locks/engine-base.lock']
        if not args.setup_check_only:
            install.extend(['-r', ROOT / ('locks/torch-' + profile + '.lock')])
        print(f'Setting up {profile}. First run downloads large libraries; keep this window open.', flush=True)
        # uv itself retries requests; one complete retry also handles transient resolver/download failures.
        if run_logged(install, setup_log, env) != 0:
            print('Retrying library installation once...', flush=True)
            checked(install)
        checked([uv, '--no-config', 'pip', 'install', '--python', python, '--no-deps', '--reinstall',
                 ROOT / manifest['wheel']])
        checked([uv, '--no-config', 'pip', 'check', '--python', python])
        report['stages'].append({'name': 'dependencies', 'status': 'PASSED'})
        save_report(directory, report, archive=False)
        if args.setup_check_only:
            checked([python, '-I', '-X', 'utf8', '-c',
                     'import sklearn, numpy, pandas; from neurostudio.build_info import get_build_info; '
                     f'assert get_build_info()["content_sha256"] == {manifest["build"]["content_sha256"]!r}; '
                     'from neurostudio.nvidia_acceptance import CASES; print(CASES)'], timeout=120)
            report['stages'].append({'name': 'library_setup', 'status': 'PASSED'})
            report['message'] = 'Bootstrap verified only. GPU tests were NOT run.'
            exit_code = 0
        else:
            print(f'Loading Torch/torchvision (up to {args.import_timeout_seconds}s on first launch)...', flush=True)
            code = probe_runtime(python, directory, env, report, timeout=args.import_timeout_seconds)
            if code:
                import_log = (directory / 'torch-import.log').read_text(encoding='utf-8', errors='replace')
                if sys.platform == 'win32' and any(error in import_log for error in ('WinError 126', 'WinError 127', 'DLL load failed')):
                    print('Torch needs Microsoft Visual C++ runtime. Accept the Windows UAC prompt to install it.', flush=True)
                    powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
                    installer_code = run_logged([powershell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                                                 ROOT / 'repair-vc.ps1', '-Installer', ROOT / 'tools/vc_redist.x64.exe'],
                                                directory / 'vc-runtime.log', env, timeout=600)
                    report['vc_installer_exit'] = installer_code
                    if installer_code == 3010:
                        raise RuntimeError('RESTART_REQUIRED: Visual C++ runtime requests a restart. Restart Windows manually then run again.')
                    if installer_code not in (0, 1638):
                        raise RuntimeError('VC_RUNTIME: Installer failed/cancelled; see vc-runtime.log. Install the Microsoft Visual C++ x64 runtime and retry.')
                    code = probe_runtime(python, directory, env, report, timeout=args.import_timeout_seconds)
                if code:
                    raise RuntimeError('TORCH_IMPORT_FAILED: See torch-import.log; GPU tests could not start. '
                                       'On Linux verify system libstdc++/libgcc and glibc requirements; no CUDA Toolkit is needed.')
            report['stages'].append({'name': 'library_setup', 'status': 'PASSED'})
            save_report(directory, report, archive=False)
            if args.runtime_check_only:
                report['message'] = 'CUDA libraries installed/imported only. GPU tests were NOT run.'
                exit_code = 0
                return exit_code
            exit_code = run_logged([python, '-I', '-X', 'utf8', '-u', '-m', 'neurostudio.nvidia_acceptance',
                                    '--report-dir', directory, '--device-index', str(args.device_index),
                                    '--parent-pid', str(os.getpid()),
                                    '--expected-content', manifest['build']['content_sha256']],
                                   directory / 'tests.log', env, timeout=2700)
            report = json.loads((directory / 'report.json').read_text(encoding='utf-8'))
            if exit_code and report['status'] != 'FAILED':
                raise RuntimeError('TEST_RUNNER_FAILED: See tests.log; test execution did not finish.')
    except (Exception, KeyboardInterrupt) as error:
        # Preserve partial case results if the runner timed out or was interrupted.
        try:
            latest = json.loads((directory / 'report.json').read_text(encoding='utf-8'))
            if latest.get('cases'):
                report = latest
        except (OSError, ValueError):
            pass
        report.update(status='FAILED' if report.get('cases') else 'NOT_TESTED', message=str(error) or 'Interrupted by user')
        (directory / 'bootstrap-error.log').write_text(traceback.format_exc(), encoding='utf-8')
        exit_code = 1
    finally:
        if environment_lock:
            environment_lock.close()
        archive = save_report(directory, report)
        print(f'\n{report["status"]}: {report.get("message", "")}\nSEND THIS REPORT ZIP:\n{archive}', flush=True)
        if not args.no_open and sys.platform == 'win32':
            try:
                os.startfile(directory)
            except OSError:
                pass
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
