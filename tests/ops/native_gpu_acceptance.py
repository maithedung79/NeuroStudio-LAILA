"""Native GPU smoke for Apple Metal, Windows XPU/CUDA, or Linux GPU runtimes.

This is deliberately a native ModelGraph smoke, not broker/container acceptance.
"""
import argparse
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend',choices=['cuda','rocm','xpu','mps'],required=True)
    parser.add_argument('--commit',required=True)
    parser.add_argument('--report-dir',type=Path,required=True)
    args=parser.parse_args()
    args.report_dir.mkdir(parents=True,exist_ok=False)
    report={'schema':1,'status':'failed','scope':'native ModelGraph MLP/1D smoke only',
            'backend':args.backend,'commit':args.commit,'started_at':time.time()}
    try:
        if not re.fullmatch('[0-9a-f]{40}',args.commit):
            raise ValueError('Supply an audited full commit SHA')
        if subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()!=args.commit:
            raise ValueError('Checkout does not match audited commit')
        if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip():
            raise ValueError('Native smoke requires a clean audited checkout')
        if args.backend=='mps' and (sys.platform!='darwin' or platform.machine().lower() not in {'arm64','aarch64'}):
            raise ValueError('Metal requires native Apple Silicon macOS')
        if args.backend=='rocm' and sys.platform!='linux':
            raise ValueError('ROCm is supported on Linux only')
        from neurostudio.engine import accelerators
        from neurostudio.engine.portable import train
        from neurostudio.core.templates import template
        from neurostudio.core.validation import resolve
        from neurostudio.util import read_json
        from neurostudio.build_info import get_build_info
        requested='mps' if args.backend=='mps' else args.backend+':0'
        device,_=accelerators.choose_device(requested,strict=True)
        assert accelerators.backend(device)==args.backend
        report.update(device=accelerators.describe(device),build=get_build_info(),torch_version=str(accelerators.runtime().__version__),platform=platform.platform())
        for name in ('iris_mlp','iris_seq'):
            project=template(name)
            project.training.device=requested
            project.training.epochs=2
            out=args.report_dir/name
            train(resolve(project),{'kind':'iris','hash':'sklearn-iris-v1'},out)
            manifest=read_json(out/'manifest.json')
            assert manifest['completed'] and manifest['accelerator_backend']==args.backend
            assert manifest['effective_device']==str(device)
            assert (out/'model.safetensors').is_file()
        report['status']='passed'
    except Exception as error:
        report['error']=str(error)
    finally:
        report['finished_at']=time.time()
        (args.report_dir/'acceptance.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    return 0 if report['status']=='passed' else 1


if __name__=='__main__':
    raise SystemExit(main())
