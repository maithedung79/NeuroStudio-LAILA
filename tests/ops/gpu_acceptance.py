"""Fail-closed real-GPU acceptance entrypoint for an operator-owned dedicated host."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]


def local_docker():
    # DOCKER_CONTEXT takes precedence over DOCKER_HOST in Docker's CLI.
    context=os.environ.get('DOCKER_CONTEXT')
    endpoint=os.environ.get('DOCKER_HOST') if not context else None
    if not endpoint:
        context=context or subprocess.check_output(['docker','context','show'],text=True).strip()
        info=json.loads(subprocess.check_output(['docker','context','inspect',context],text=True))[0]
        endpoint=info['Endpoints']['docker']['Host']
    if not endpoint.startswith('unix://'):
        raise ValueError('Acceptance requires a local Unix Docker endpoint, not a remote daemon')
    options=json.loads(subprocess.check_output(['docker','info','--format={{json .SecurityOptions}}'],text=True))
    if not isinstance(options,list) or any('rootless' in item for item in options):
        raise ValueError('Host PID/context observation requires a rootful Docker daemon; the operator and worker must remain non-root')


def cleanup(directory):
    import psutil
    sys.path.insert(0,str(ROOT/'src'))
    from neurostudio import broker
    journal=directory/'resources.jsonl'
    entries=[json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
    labels=set()
    for entry in entries:
        label=entry['label']
        if not re.fullmatch('io.laila.broker=[0-9a-f]{32}',label):
            raise ValueError('Invalid acceptance resource journal')
        labels.update([label,label.replace('io.laila.broker=','io.laila.probe=')])
        try:
            proc=psutil.Process(entry['pid'])
            if proc.create_time()==entry['created'] and 'neurostudio.broker' in proc.cmdline():
                proc.terminate()
                try:
                    proc.wait(timeout=200)
                except psutil.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=15)
        except psutil.NoSuchProcess:
            pass
    for label in labels:
        broker.reconcile(label)
        if broker.docker('ps','-a','-q','--filter','label='+label):
            raise RuntimeError('GPU acceptance container cleanup failed')


def summarize(junit):
    root = ET.parse(junit).getroot()
    suites = [root] if root.tag == 'testsuite' else list(root.iter('testsuite'))
    counts = {key: sum(int(s.get(key, '0')) for s in suites) for key in ('tests','failures','errors','skipped')}
    return counts, counts['tests'] >= 6 and not any(counts[k] for k in ('failures','errors','skipped'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True, help='Audited full 40-character commit SHA')
    parser.add_argument('--image', required=True)
    parser.add_argument('--backend', required=True, choices=['cuda','rocm','xpu'])
    parser.add_argument('--gpu-device', required=True, help='One fully qualified CDI selector, never all')
    parser.add_argument('--cdi-dir', type=Path, action='append')
    parser.add_argument('--memory-mib', type=int, default=1024)
    parser.add_argument('--report-dir', type=Path, required=True)
    parser.add_argument('--dedicated-host', action='store_true', help='Confirm the chosen GPU is not serving any other workload')
    args=parser.parse_args()
    args.report_dir.mkdir(parents=True, exist_ok=False)
    report={'schema':1,'status':'failed','commit':args.commit,'backend':args.backend,
            'started_at':time.time(),'scope':'real GPU ModelGraph tabular/1D worker, not all modalities'}
    report_path=args.report_dir/'acceptance.json'
    code=1
    try:
        if not args.dedicated_host or not re.fullmatch('[0-9a-f]{40}', args.commit):
            raise ValueError('Confirm --dedicated-host and supply an audited full commit SHA')
        if sys.platform!='linux' or os.getuid()==0:
            raise ValueError('Run as a non-root Linux operator with local Docker access')
        if not 256 <= args.memory_mib <= 16384:
            raise ValueError('Acceptance budget must be 256..16384 MiB')
        actual=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        dirty=subprocess.check_output(['git','status','--porcelain','--untracked-files=normal'],cwd=ROOT,text=True).strip()
        if actual!=args.commit or dirty:
            raise ValueError('Acceptance requires the exact clean audited checkout; commit changes first')
        # Exclude a remote Docker daemon: teardown checks observe local host PIDs.
        local_docker()
        image=subprocess.check_output(['docker','image','inspect','--format={{.Id}}','--',args.image],text=True).strip()
        if not re.fullmatch('sha256:[0-9a-f]{64}',image):
            raise ValueError('Invalid worker image identity')
        report['image']=image
        env={k:v for k,v in os.environ.items() if not k.startswith(('NEUROSTUDIO_', 'PYTEST_', 'PYTHONPATH'))}
        env['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
        env.update(NEUROSTUDIO_GPU_ACCEPTANCE='1',NEUROSTUDIO_ACCEPTANCE_IMAGE=image,
                   NEUROSTUDIO_ACCEPTANCE_BACKEND=args.backend,NEUROSTUDIO_ACCEPTANCE_DEVICE=args.gpu_device,
                   NEUROSTUDIO_ACCEPTANCE_MEMORY=str(args.memory_mib),NEUROSTUDIO_ACCEPTANCE_REPORT=str(args.report_dir.resolve()),
                   NEUROSTUDIO_ACCEPTANCE_CDI=json.dumps([str(p.resolve()) for p in args.cdi_dir] if args.cdi_dir else ['/etc/cdi','/var/run/cdi']))
        junit=args.report_dir.resolve()/'junit.xml'
        with (args.report_dir/'pytest.log').open('w') as log:
            process=subprocess.Popen([sys.executable,'-m','pytest','-vv','-ra','tests/test_gpu_acceptance.py',
                                      '--junitxml='+str(junit)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                result=process.wait(timeout=2400)
            except BaseException:
                os.killpg(process.pid,signal.SIGINT)
                try:
                    process.wait(timeout=200)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL)
                    process.wait(timeout=15)
                raise
        report['counts'], passed=summarize(junit)
        if result==0 and passed:
            report['status']='passed'
            code=0
        else:
            report['error']='GPU acceptance failed or skipped; inspect pytest.log and junit.xml'
    except Exception as error:
        report['error']=str(error)
    finally:
        try:
            cleanup(args.report_dir)
        except Exception as error:
            report['status']='failed'
            report['cleanup_error']=str(error)
            code=1
        report['finished_at']=time.time()
        report_path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    return code


if __name__=='__main__':
    raise SystemExit(main())
