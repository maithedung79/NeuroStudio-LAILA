"""Standard-library reporting shared by the portable bootstrap and GPU tests."""
from __future__ import annotations

import html
import json
from pathlib import Path
import time
import zipfile

SCOPE = ('Native Windows/Linux NVIDIA: CUDA kernels, ModelGraph MLP/1D, AMP where supported, '
         'inference/export, cancellation, timeout and allocator budget. '
         'Does not certify Docker/broker multi-account isolation, other GPUs or Task Studio modalities. '
         'Allocator budget is not a hardware VRAM partition.')


def save_report(directory: Path, report: dict, *, archive: bool = True) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    report.setdefault('schema', 1)
    report.setdefault('scope', SCOPE)
    report['updated_at'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    temporary = directory / 'report.pending'
    temporary.write_text(encoded, encoding='utf-8')
    temporary.replace(directory / 'report.json')
    status = html.escape(report.get('status', 'NOT_TESTED'))
    explanation = html.escape(report.get('message', ''))
    (directory / 'report.html').write_text(
        '<!doctype html><html lang="vi"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>LAILA NVIDIA test report</title><style>body{font:16px system-ui;'
        'max-width:1000px;margin:32px auto;padding:16px}pre{white-space:pre-wrap;'
        'overflow-wrap:anywhere;background:#f3f4f6;padding:20px}h1{font-size:26px}</style>'
        f'<h1>LAILA NVIDIA: {status}</h1><p>{explanation}</p>'
        f'<p>{html.escape(SCOPE)}</p><pre>{html.escape(encoded)}</pre></html>', encoding='utf-8')
    (directory / 'READ-ME.txt').write_text(
        f'LAILA NVIDIA: {report.get("status")}\n{report.get("message", "")}\n\n'
        'Gui lai file ZIP bao cao ben canh thu muc nay. Khong can gui thu muc moi truong thu vien.\n'
        'PASSED = cac muc native GPU bat buoc da dat tren GPU duoc chon.\n'
        'FAILED = co bai test GPU loi. NOT_TESTED = chua chay duoc GPU.\n'
        'Khong tu dong gui du lieu len mang. Log co the chua duong dan ten tai khoan he dieu hanh.\n', encoding='utf-8')
    target = directory.with_suffix('.zip')
    if archive:
        pending = target.with_suffix('.zip.pending')
        with zipfile.ZipFile(pending, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(directory.rglob('*')):
                # Exclude runtime, model binaries, datasets and generated export archives.
                if path.is_file() and path.suffix in {'.json', '.jsonl', '.html', '.txt', '.log'}:
                    if 'export' not in path.relative_to(directory).parts:
                        bundle.write(path, path.relative_to(directory).as_posix())
        pending.replace(target)
    return target
