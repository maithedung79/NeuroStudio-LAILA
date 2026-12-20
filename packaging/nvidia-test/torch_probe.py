"""Trace first Torch/vision imports without treating import success as GPU acceptance."""
from __future__ import annotations

import argparse
import faulthandler
import importlib
import json
import os
from pathlib import Path
import platform
import time


def windows_memory():
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes

    class Memory(ctypes.Structure):
        _fields_ = [('length', wintypes.DWORD), ('load_percent', wintypes.DWORD)] + [
            (name, ctypes.c_ulonglong) for name in ('total_phys', 'available_phys', 'commit_limit',
                                                   'available_commit', 'total_virtual', 'available_virtual', 'reserved')]
    status = Memory()
    status.length = ctypes.sizeof(status)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(Memory)]
    kernel.GlobalMemoryStatusEx.restype = wintypes.BOOL
    if not kernel.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError(ctypes.get_last_error())
    return {'ram_total_bytes': status.total_phys, 'ram_available_bytes': status.available_phys,
            'commit_limit_bytes': status.commit_limit, 'commit_available_bytes': status.available_commit,
            'memory_load_percent': status.load_percent}


def run_probe(status_file, *, importer=importlib.import_module, trace_after=30):
    began = time.monotonic()
    data = {'schema': 1, 'state': 'RUNNING', 'stage': 'python_started',
            'python': platform.python_version(), 'platform': platform.platform(), 'pid': os.getpid()}

    def checkpoint(stage, **values):
        data.update(stage=stage, elapsed_seconds=round(time.monotonic() - began, 3), **values)
        pending = status_file.with_suffix('.pending')
        pending.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        pending.replace(status_file)
        print('RUNTIME_PROBE: ' + stage, flush=True)

    status_file.parent.mkdir(parents=True, exist_ok=True)
    checkpoint('python_started')
    if trace_after > 0:
        faulthandler.enable(all_threads=True)
        faulthandler.dump_traceback_later(trace_after, repeat=True)
    try:
        checkpoint('collecting_memory')
        try:
            data['windows_memory_before_import'] = windows_memory()
        except OSError as error:
            data['memory_observation_error'] = str(error)
        checkpoint('import_torch')
        torch = importer('torch')
        checkpoint('torch_imported', torch=str(torch.__version__),
                   torch_cuda=getattr(getattr(torch, 'version', None), 'cuda', None))
        checkpoint('import_torchvision')
        vision = importer('torchvision')
        checkpoint('completed', state='COMPLETED', torchvision=str(vision.__version__),
                   gpu_tests_run=False)
    except BaseException as error:
        checkpoint(data['stage'], state='FAILED', error=f'{type(error).__name__}: {error}')
        raise
    finally:
        if trace_after > 0:
            faulthandler.cancel_dump_traceback_later()
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--status-file', type=Path, required=True)
    args = parser.parse_args()
    run_probe(args.status_file)


if __name__ == '__main__':
    main()
