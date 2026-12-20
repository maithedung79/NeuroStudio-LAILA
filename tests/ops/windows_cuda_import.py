"""Import real CUDA wheels on a Windows CPU runner. Never certify GPU hardware."""
import json
import os
from pathlib import Path
import subprocess


def main():
    root = Path('dist/delivered').resolve()
    work = Path('work/cuda Thư viện ! & (test)').resolve()
    launcher = root / 'Run-NVIDIA-Test.bat'
    cmd = Path(os.environ['SystemRoot']) / 'System32/cmd.exe'
    env = dict(os.environ, LAILA_GPU_TEST_NO_PAUSE='1')
    environments = []
    for _ in range(2):
        command = (f'"{cmd}" /d /s /c ""{launcher}" --runtime-check-only --profile cuda-legacy '
                   f'--no-open --work-dir "{work}""')
        result = subprocess.run(command, env=env, timeout=1800)
        assert result.returncode == 0, f'CUDA import check failed: {result.returncode}'
        report_path = sorted((root / 'Reports').glob('*/report.json'))[-1]
        report = json.loads(report_path.read_text(encoding='utf-8'))
        assert report['status'] == 'NOT_TESTED' and report['runtime_check_only']
        assert report['runtime_probe']['state'] == 'COMPLETED'
        assert report['runtime_probe']['torch'] == '2.7.1+cu118'
        assert report['runtime_probe']['torchvision'] == '0.22.1+cu118'
        assert report['runtime_probe']['gpu_tests_run'] is False
        assert (report_path.parent / 'torch-import.log').stat().st_size > 1000
        assert 'windows_memory_before_import' in report['runtime_probe']
        environments.append(report['environment_name'])
        if len(environments) == 2:
            assert report['existing_runtime_detected'] is True
    assert environments[0] == environments[1]
    print('Real Windows CUDA 11.8 wheels imported successfully twice; GPU hardware NOT_TESTED.')


if __name__ == '__main__':
    main()
