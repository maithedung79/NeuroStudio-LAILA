"""Native hardware tests invoked by portable Windows/Linux NVIDIA test bundles.

Each case gets a fresh process. CPU unit tests of this runner are not GPU acceptance.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import signal
import subprocess
import sys
import time
import traceback

from .gpu_test_report import save_report

CASES = ('kernel', 'mlp', 'sequence', 'amp', 'cancel', 'timeout', 'memory', 'recovery')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def bind_owner(expected_parent=None):
    """Kill GPU descendants if the test supervisor disappears, on either OS."""
    from .winjob import bind_worker
    if os.name == 'nt':
        return bind_worker()
    if sys.platform == 'linux':
        import ctypes
        parent = expected_parent if expected_parent is not None else os.getppid()
        require(os.getppid() == parent, 'Test supervisor disappeared before child startup')
        libc = ctypes.CDLL(None, use_errno=True)
        libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
        libc.prctl.restype = ctypes.c_int
        if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0:  # PR_SET_PDEATHSIG
            raise OSError(ctypes.get_errno(), 'Could not bind test child to its Linux supervisor')
        require(os.getppid() == parent, 'Test supervisor disappeared while binding child')
        return True
    raise RuntimeError('Native NVIDIA acceptance supports Windows/Linux only')


def stop_process(process):
    """Stop only our process tree, then reap it before proceeding."""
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


def prepare_training(directory, device, *, name='iris_mlp', precision='fp32', long=False):
    from .compiler import compile_project
    from .core.templates import template
    project = template(name)
    project.training.device = device
    project.training.precision = precision
    project.training.epochs = 10000 if long else 2
    project.training.patience = 1000 if long else 10
    project.training.batch_size = 1 if long else 16
    project.training.gpu_memory_fraction = .2
    dataset = {'kind': 'iris', 'hash': 'sklearn-iris-v1'}
    if long:
        # A real but small synthetic workload cannot finish/early-stop before the
        # timeout on a fast GPU. Give slow Windows imports enough startup time.
        directory.mkdir(parents=True, exist_ok=True)
        source = directory / 'synthetic.csv'
        rng = random.Random(426)
        with source.open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['a', 'b', 'c', 'd', 'target'])
            for index in range(8000):
                writer.writerow([rng.random() + index % 3 for _ in range(4)] + [index % 3])
        project.data.dataset_id = 'synthetic'
        project.data.target = 'target'
        dataset = {'kind': 'csv', 'path': str(source), 'hash': hashlib.sha256(source.read_bytes()).hexdigest()}
    spec = compile_project(project, directory / 'compiled-project')
    return spec, dataset


def worker_lifecycle(directory, device, *, cancel):
    spec, dataset = prepare_training(directory, device, long=True)
    task = {'kind': 'train', 'project': spec, 'dataset': dataset,
            'timeout_seconds': 180 if cancel else 90}
    (directory / 'task.json').write_text(json.dumps(task), encoding='utf-8')
    observed_gpu = False
    with (directory / 'worker.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable, '-I', '-X', 'utf8', '-u', '-m',
                                    'neurostudio.nvidia_acceptance', '--worker-dir', str(directory),
                                    '--report-dir', str(directory), '--expected-content', 'worker-child',
                                    '--parent-pid', str(os.getpid())], stdout=log, stderr=log,
                                   start_new_session=os.name != 'nt')
        try:
            deadline = time.monotonic() + 230
            while process.poll() is None and time.monotonic() < deadline:
                manifest_path = directory / 'manifest.json'
                if manifest_path.is_file():
                    try:
                        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
                        observed_gpu = (manifest.get('accelerator_backend') == 'cuda'
                                        and manifest.get('effective_device') == device)
                    except (ValueError, OSError):
                        pass  # Atomic writer can be replacing the file on Windows.
                if observed_gpu and cancel:
                    (directory / 'cancel').touch()
                time.sleep(.15)
            require(process.poll() is not None, 'Worker did not exit within the test deadline')
            require(process.returncode == 0, f'Worker crashed: {process.returncode}')
            require(observed_gpu, 'Worker never confirmed training on the selected CUDA GPU')
            status = json.loads((directory / 'status.json').read_text(encoding='utf-8'))
            require(status['state'] == ('CANCELLED' if cancel else 'FAILED'), f'Unexpected status: {status}')
            if not cancel:
                require('TIMEOUT' in status.get('message', ''), f'Failure was not a timeout: {status}')
            return {'worker_status': status, 'process_exited': True, 'observed_cuda_training': True}
        finally:
            stop_process(process)


def training_case(directory, device, *, name='iris_mlp', precision='fp32'):
    from .engine.portable import train
    spec, dataset = prepare_training(directory, device, name=name, precision=precision)
    train(spec, dataset, directory)
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    require(manifest.get('completed'), 'Training did not complete')
    require(manifest.get('effective_device') == device and manifest.get('accelerator_backend') == 'cuda',
            'GPU job fell back or used another device')
    require(manifest.get('precision') == ('amp-fp16' if precision == 'amp' else 'fp32'), 'Wrong precision')
    return {'manifest': {key: manifest.get(key) for key in
                         ('completed', 'effective_device', 'accelerator_backend', 'precision', 'versions')},
            **validate_export(directory, spec, dataset)}


def validate_export(directory, spec, dataset):
    """Shared export check, also exercised on real CPU training by ordinary CI."""
    from .engine.portable import inference, evaluate_holdout
    from .compiler import export_run
    prediction = inference(directory)
    require(bool(prediction), 'Inference returned no prediction')
    evaluation = evaluate_holdout(spec, dataset, directory)
    exported = directory / 'export'
    archive = export_run(directory, exported)
    # Standalone runtime imports its sibling files, so use -E instead of -I here.
    run = subprocess.run([sys.executable, '-E', '-X', 'utf8', str(exported / 'inference.py')],
                         cwd=exported, capture_output=True, text=True, encoding='utf-8', timeout=120)
    require(run.returncode == 0, f'Export inference failed: {run.stderr}')
    exported_prediction = json.loads(run.stdout)
    require(exported_prediction == prediction, 'Export predictions differ from the saved model')
    return {'inference': prediction, 'holdout': evaluation, 'export_bytes': archive.stat().st_size}


def run_case(name, directory, index):
    import torch
    from .engine import accelerators
    torch.set_num_threads(1)
    require(torch.version.cuda and not torch.version.hip, 'Installed Torch is not NVIDIA CUDA')
    require(torch.cuda.is_available(), 'CUDA unavailable: check NVIDIA driver / compatible GPU')
    require(0 <= index < torch.cuda.device_count(), 'Selected GPU index is unavailable')
    device = torch.device(f'cuda:{index}')
    properties = torch.cuda.get_device_properties(device)
    if name == 'memory':
        # Bound the allocation even if the allocator cap fails. No unbounded stress loop.
        cap = 256 * 1024**2
        accelerators.choose_device(str(device), fraction=cap / properties.total_memory, strict=True)
        chunks = []
        oom = False
        try:
            for _ in range(48):
                chunks.append(torch.empty(8 * 1024**2, dtype=torch.uint8, device=device))
        except torch.OutOfMemoryError:
            oom = True
        peak = torch.cuda.max_memory_reserved(device)
        require(oom, 'Allocator did not enforce the requested 256 MiB budget')
        require(peak <= cap, f'Allocator exceeded budget: {peak}')
        del chunks
        torch.cuda.empty_cache()
        return {'budget_bytes': cap, 'peak_reserved_bytes': peak, 'expected_oom': True,
                'boundary': 'PyTorch allocator only; not hard VRAM partition'}
    accelerators.choose_device(str(device), strict=True)
    if name in {'kernel', 'recovery'}:
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.manual_seed(426)
        a = torch.randn(64, 64, requires_grad=True)
        b = torch.randn(64, 64, requires_grad=True)
        cpu = a @ b
        cpu.square().mean().backward()
        x = a.detach().to(device).requires_grad_(True)
        y = b.detach().to(device).requires_grad_(True)
        gpu = x @ y
        gpu.square().mean().backward()
        torch.cuda.synchronize(device)
        torch.testing.assert_close(cpu, gpu.cpu(), rtol=3e-4, atol=3e-4)
        torch.testing.assert_close(a.grad, x.grad.cpu(), rtol=3e-4, atol=3e-4)
        torch.testing.assert_close(b.grad, y.grad.cpu(), rtol=3e-4, atol=3e-4)
        return {'torch': str(torch.__version__), 'torch_cuda': torch.version.cuda,
                'device': str(device), 'name': properties.name,
                'capability': list(torch.cuda.get_device_capability(device)),
                'memory_bytes': properties.total_memory, 'fp32_forward_backward_matches_cpu': True}
    if name in {'cancel', 'timeout'}:
        return worker_lifecycle(directory, str(device), cancel=name == 'cancel')
    if name == 'amp' and properties.major < 7:
        return {'not_applicable': 'AMP omitted on compute capability < 7.0; FP32 still required'}
    return training_case(directory, str(device), name='iris_seq' if name == 'sequence' else 'iris_mlp',
                         precision='amp' if name == 'amp' else 'fp32')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report-dir', type=Path, required=True)
    parser.add_argument('--device-index', type=int, default=0)
    parser.add_argument('--expected-content', required=True)
    parser.add_argument('--case', choices=CASES)
    parser.add_argument('--parent-pid', type=int)
    parser.add_argument('--worker-dir', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    if args.worker_dir:
        bind_owner(args.parent_pid)
        from .worker import main as worker_main
        worker_main(str(args.worker_dir))
        return 0
    if args.case:
        result = {'name': args.case, 'status': 'FAILED'}
        try:
            bind_owner(args.parent_pid)
            result['details'] = run_case(args.case, args.report_dir, args.device_index)
            result['status'] = 'NOT_APPLICABLE' if result['details'].get('not_applicable') else 'PASSED'
        except Exception:
            result['error'] = traceback.format_exc()
        (args.report_dir / 'case.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        return 0 if result['status'] in {'PASSED', 'NOT_APPLICABLE'} else 1
    from .build_info import get_build_info
    bind_owner(args.parent_pid)
    report = json.loads((args.report_dir / 'report.json').read_text(encoding='utf-8'))
    report.update(status='RUNNING', build=get_build_info(), platform=platform.platform(), cases=[])
    require(report['build']['content_sha256'] == args.expected_content, 'Installed app differs from bundle')
    save_report(args.report_dir, report, archive=False)
    for name in CASES:
        print(f'Test {name} ...', flush=True)
        directory = args.report_dir / name
        directory.mkdir()
        started = time.monotonic()
        with (directory / 'case.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen([sys.executable, '-I', '-X', 'utf8', '-u', '-m',
                                        'neurostudio.nvidia_acceptance', '--case', name,
                                        '--parent-pid', str(os.getpid()),
                                        '--device-index', str(args.device_index), '--expected-content', args.expected_content,
                                        '--report-dir', str(directory)], stdout=log, stderr=log,
                                       start_new_session=os.name != 'nt')
            try:
                process.wait(timeout=300)
            except subprocess.TimeoutExpired:
                pass
            finally:
                stop_process(process)
        case_path = directory / 'case.json'
        case = json.loads(case_path.read_text(encoding='utf-8')) if case_path.is_file() else {
            'name': name, 'status': 'FAILED', 'error': 'Case crashed or exceeded 300 seconds; see case.log'}
        if process.returncode != 0:
            case['status'] = 'FAILED'
        case['seconds'] = round(time.monotonic() - started, 2)
        report['cases'].append(case)
        save_report(args.report_dir, report, archive=False)
    report['status'] = 'PASSED' if all(c['status'] in {'PASSED', 'NOT_APPLICABLE'} for c in report['cases']) else 'FAILED'
    report['message'] = 'Native GPU tests completed. See individual cases and scope.'
    save_report(args.report_dir, report)
    return 0 if report['status'] == 'PASSED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
