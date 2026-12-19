"""Paired A0 startup measurements for #133: two rounds, empty and 50/500 workspaces.

Both builds run through this same driver. Measures startup only; the original
CSV/chart/idle benchmark remains in local_performance.py and is not conflated.
"""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

from playwright.sync_api import expect, sync_playwright
from local_api import LocalApi
from local_run_history_200 import _inject_inference_jobs
from performance_stats import Traffic, summary
from web_journey import DESKTOP, free_port, studio


def target(python, sha):
    python = str(Path(python).absolute())
    script = "import json; from pathlib import Path; import neurostudio; from neurostudio.build_info import get_build_info; print(json.dumps(dict(build=get_build_info(),index=str(Path(neurostudio.__file__).parent/'static'/'index.html'))))"
    metadata = json.loads(subprocess.check_output([python, '-I', '-c', script], text=True))
    assert metadata['build']['git_sha'] == sha[:12], metadata['build']
    return dict(python=python, index=Path(metadata['index']), sha=sha, build=metadata['build'])


@contextmanager
def running(build, root):
    with studio(build['python'], root, free_port(), local=True, expected_index=build['index']) as url:
        yield url


def large_source(build, root, page):
    with running(build, root) as url:
        api = LocalApi(page, url)
        config = api.get('templates').json()['iris']
        for index in range(50):
            record = api.write('projects', data={**config, 'name': f'Benchmark {index:02}'})
        runs = [api.train(record) for _ in range(6)]
        assert len({run['manifest']['split_hash'] for run in runs}) == 1
    _inject_inference_jobs(root, 494, max(run['created'] for run in runs))


def measure(browser, build, root, large, held=False):
    with browser.new_context(viewport=DESKTOP, locale='vi-VN') as context:
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        launch = time.perf_counter()
        with running(build, root) as url:
            api = LocalApi(page, url)
            assert len(api.get('projects').json()) == (50 if large else 0)
            assert api.get('runs/history?limit=1').json()['total'] == (500 if large else 0)
            launcher_ms = (time.perf_counter()-launch)*1000
            traffic = Traffic()
            page.on('request', traffic.start)
            page.on('requestfinished', traffic.finish)
            page.on('requestfailed', traffic.finish)
            routes = []
            if held:
                page.route('**/api/v1/curriculum', lambda route: routes.append(route))
            start = time.perf_counter()
            page.goto(url, wait_until='domcontentloaded')
            button = page.locator('.open-project' if large else '.demo-card').first
            if held:
                page.wait_for_timeout(3000)
                before = button.is_visible()
                if before:
                    button.click()
                    expect(page.locator('.studio')).to_be_visible(timeout=3000)
                result = dict(home_before_curriculum=before, studio_before_curriculum=page.locator('.studio').is_visible(), held_ms=round((time.perf_counter()-start)*1000, 2))
                assert routes, 'Expected a genuinely withheld curriculum request'
                for route in routes:
                    route.continue_()
                if not before:
                    button.click(timeout=15000)
                    expect(page.locator('.studio')).to_be_visible()
                assert not errors, errors
                page.goto('about:blank')
                return result
            button.click(trial=True, timeout=20000)
            home_ms = (time.perf_counter()-start)*1000
            initial = traffic.result()
            button.click()
            expect(page.locator('.studio')).to_be_visible(timeout=15000)
            open_ms = (time.perf_counter()-start)*1000
            assert not errors, errors
            page.goto('about:blank')
            return dict(launcher_ms=round(launcher_ms,2), home_ms=round(home_ms,2), open_ms=round(open_ms,2), initial_traffic=initial)


def preview_timing(browser, build, root):
    with browser.new_context() as context, running(build, root) as url:
        api = LocalApi(context.new_page(), url)
        source = api.get('runs/history?kind=train&limit=1').json()['items'][0]
        before = api.get('runs/history?limit=1').json()['total']
        intent = dict(source_run=source['id'], families=['DecisionTree', 'LogisticRegression'],
                      metric='accuracy_mean', candidates=6, folds=3, budget_seconds=120)
        plans, timings = [], []
        for _ in range(10):
            start = time.perf_counter()
            plans.append(api.write('local/automl/plan', data=intent))
            timings.append(round((time.perf_counter()-start)*1000, 2))
        after = api.get('runs/history?limit=1').json()['total']
        assert all(plan == plans[0] for plan in plans) and before == after == 500
        return dict(samples_ms=timings, summary_ms=summary(timings), jobs_before=before, jobs_after=after)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-python', required=True)
    parser.add_argument('--candidate-python', required=True)
    parser.add_argument('--baseline-sha', required=True)
    parser.add_argument('--candidate-sha', required=True)
    parser.add_argument('--chromium', required=True)
    parser.add_argument('--repeat', type=int, default=5)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    assert args.repeat >= 5 and not args.report.exists()
    builds = {'baseline': target(args.baseline_python, args.baseline_sha), 'candidate': target(args.candidate_python, args.candidate_sha)}
    report = dict(os=platform.system(), python=platform.python_version(), cores=os.cpu_count(), seed=42,
                  scope='A0 startup subset, same driver and machine, warmup excluded, fresh context/launcher/workspace per sample',
                  builds={name: {'sha': item['sha'], 'build': item['build']} for name,item in builds.items()}, rounds=[])
    with TemporaryDirectory(prefix='laila-startup-benchmark-') as temp, sync_playwright() as pw:
        home = Path(temp)
        browser = pw.chromium.launch(executable_path=args.chromium)
        report['browser'] = browser.version
        sources = {}
        for name, build in builds.items():
            sources[name] = home/(name+'-large-source')
            with browser.new_context() as context:
                large_source(build, sources[name], context.new_page())
        for round_number in (1, 2):
            round_result = {'round': round_number, 'measurements': {}}
            for kind in ('empty', 'large'):
                for name in (('baseline','candidate') if round_number == 1 else ('candidate','baseline')):
                    key = name+'-'+kind
                    samples = []
                    for index in range(args.repeat+1):
                        root = home/f'{round_number}-{key}-{index}'
                        if kind == 'large':
                            shutil.copytree(sources[name], root)
                        sample = measure(browser, builds[name], root, kind=='large')
                        samples.append(sample)
                        print(round_number, key, index, sample['home_ms'], flush=True)
                    warmup = samples.pop(0)
                    root = home/f'{round_number}-{key}-held'
                    if kind == 'large':
                        shutil.copytree(sources[name], root)
                    fault = measure(browser, builds[name], root, kind=='large', held=True)
                    if name == 'candidate':
                        assert fault['home_before_curriculum'] and fault['studio_before_curriculum'], fault
                    round_result['measurements'][key] = dict(warmup=warmup, samples=samples,
                        summary_ms={field:summary([sample[field] for sample in samples]) for field in ('launcher_ms','home_ms','open_ms')}, faults=fault)
            report['rounds'].append(round_result)
        report['candidate_large_workspace_preview'] = preview_timing(browser, builds['candidate'], sources['candidate'])
        browser.close()
    report['regressions_over_10_percent'] = {
        kind: {field: all(item['measurements']['candidate-'+kind]['summary_ms'][field]['median'] > 1.1*item['measurements']['baseline-'+kind]['summary_ms'][field]['median'] for item in report['rounds'])
               for field in ('home_ms', 'open_ms')}
        for kind in ('empty','large')
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x') as out:
        json.dump(report, out, indent=2, allow_nan=False)


if __name__ == '__main__':
    main()
