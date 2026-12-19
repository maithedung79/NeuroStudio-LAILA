"""AutoML history beyond 200 jobs and corrupt/partial result recovery (#144)."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from local_api import LocalApi, stable_interception
from web_journey import DESKTOP, SMALL, browser_options, fits, free_port, launch_browser, nav, studio


SEED_HISTORY = '''
import json,sys
from neurostudio.storage import Store
from neurostudio.util import atomic_json
from pathlib import Path
data=json.load(sys.stdin);store=Store(sys.argv[1]);source=data['job'];ids=[]
for _ in range(205):
    job=store.enqueue('automl', source['spec'], project_id=source['project_id'], parent=source['parent_id'])
    path=Path(sys.argv[1])/'runs'/job['id'];path.mkdir(parents=True,exist_ok=True)
    atomic_json(path/'result.json',data['report'])
    store.state(job['id'],'COMPLETED');ids.append(job['id'])
print(json.dumps(ids))
'''

STAGE_WAITING_JOB = '''
import json,sys
from neurostudio.storage import Store
from neurostudio.supervisor import Supervisor
data=json.load(sys.stdin);store=Store(sys.argv[1]);source=data['source']
job=Supervisor(store).submit(store,'automl',dict(plan=data['plan'],source_spec=source['spec'],
    source_directory=str(store.root/'runs'/source['id']),timeout_seconds=33),source['project_id'],source['id'])
# Deliberately leave out the ready marker: exercise queued cancellation without a timing race.
print(json.dumps(job))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--screenshots', type=Path)
    browser_options(parser)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    python = str(args.python.absolute())
    with TemporaryDirectory(prefix='laila-automl-acceptance-') as tmp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        page = browser.new_page(viewport=DESKTOP, accept_downloads=True)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        with studio(python, Path(tmp)/'workspace', free_port(), local=True) as url:
            api = LocalApi(page, url)
            record = api.write('projects', data=api.get('templates').json()['iris'])
            source = api.train(record)
            intent = dict(source_run=source['id'], families=['DecisionTree', 'LogisticRegression'], metric='accuracy_mean', folds=3, candidates=2, budget_seconds=30)
            plan = api.write('local/automl/plan', data=intent)
            job = api.job('local/automl/jobs', data={**intent, 'plan_hash': plan['plan_hash'], 'idempotency_key': 'real-history-source'})
            assert job['result']['best'] and len(job['result']['candidates']) == 2
            report = job['result']
            seed = subprocess.run([python, '-c', SEED_HISTORY, str(Path(tmp)/'workspace')], input=json.dumps({'job':job,'report':report}), text=True, capture_output=True, check=True)
            newer = json.loads(seed.stdout)
            assert job['id'] not in {item['id'] for item in api.get('runs').json()}
            page.goto(url)
            page.locator('.open-project').click()
            nav(page, 'Huấn luyện')
            panel = page.locator('.automl-panel')
            select = panel.get_by_label('Lịch sử AutoML của lượt nguồn')
            for _ in range(12):
                if select.locator(f'option[value="{job["id"]}"]').count():
                    break
                more = panel.get_by_role('button', name='Tải lịch sử cũ')
                expect(more).to_be_visible(timeout=15000)
                before = select.locator('option').count()
                with page.expect_response(lambda r: '/runs/history?' in r.url):
                    more.click()
                expect(select.locator('option')).not_to_have_count(before, timeout=15000)
            expect(select.locator(f'option[value="{job["id"]}"]')).to_have_count(1)
            select.select_option(job['id'])
            expect(panel.locator('tbody tr')).to_have_count(2, timeout=15000)
            page.reload()
            page.locator('.open-project').click()
            nav(page, 'Huấn luyện')
            assert len([j for j in api.get('runs').json() if j['kind']=='train']) == 0  # Old train is outside the live 200.
            all_trains = api.get('runs/history?kind=train&limit=20').json()['total']
            assert all_trains == 1
            select = panel.get_by_label('Lịch sử AutoML của lượt nguồn')
            select.select_option(newer[-1])
            expect(panel.locator('tbody tr')).to_have_count(2, timeout=15000)
            order = panel.locator('tbody tr td:first-child').all_text_contents()
            page.locator('.language-toggle').click()
            expect(panel).to_contain_text('Highest score among completed candidates')
            assert panel.locator('tbody tr td:first-child').all_text_contents() == order
            page.locator('.language-toggle').click()
            expect(panel).to_contain_text(str(report['best']['mean']))
            print('PASS #144 206 AutoML sessions: paginate to the oldest, reload and find existing results without submitting again', flush=True)

            response_value = {'report': deepcopy(report)}

            def result(route):
                response = route.fetch()
                value = response.json()
                value['result'] = response_value['report']
                route.fulfill(json=value)

            endpoint = '**/api/v1/runs/'+newer[-1]
            with stable_interception(page):
                page.route(endpoint, result)
                for broken in [dict(report, schema_version=99), dict(report, candidates=None),
                               {**report, 'candidates': [{**report['candidates'][0], 'elapsed_seconds': None}]}]:
                    response_value['report'] = broken
                    select.select_option(newer[-2])
                    select.select_option(newer[-1])
                    expect(panel.get_by_role('alert')).to_contain_text('báo cáo', timeout=15000)
                    expect(panel.get_by_role('button', name='Thử trong dự án mới')).to_have_count(0)
                    expect(panel.get_by_role('button', name='Tải tóm tắt AutoML')).to_have_count(0)
                    assert not errors, errors
                response_value['report'] = deepcopy(report)
                panel.get_by_role('button', name='Thử đọc lại').click()
                expect(panel.locator('tbody tr')).to_have_count(2, timeout=15000)
                print('PASS #144 unknown schema and malformed report are explicit, cannot copy/download, and can recover', flush=True)

                failed = deepcopy(report)
                failed['best'] = None
                failed['completed_folds'] = 0
                for item in failed['candidates']:
                    item.update(state='FAILED', mean=None, std=None, folds=[])
                response_value['report'] = failed
                select.select_option(newer[-2])
                select.select_option(newer[-1])
                expect(panel.locator('tbody')).to_contain_text('FAILED', timeout=15000)
                expect(panel.get_by_text('Điểm cao nhất trong các ứng viên đã hoàn tất', exact=False)).to_have_count(0)
                expect(panel.get_by_role('button', name='Thử trong dự án mới')).to_have_count(0)

                partial = deepcopy(report)
                partial['reason'] = 'BUDGET_EXHAUSTED'
                partial['completed_folds'] = len(partial['candidates'][0]['folds'])
                partial['candidates'][1].update(state='PARTIAL', mean=None, std=None, folds=[])
                partial['best'] = deepcopy(partial['candidates'][0])
                response_value['report'] = partial
                select.select_option(newer[-2])
                select.select_option(newer[-1])
                expect(panel.get_by_text('Báo cáo chưa đầy đủ', exact=False)).to_be_visible(timeout=15000)
                if args.screenshots:
                    panel.screenshot(path=args.screenshots/'automl-partial.png')
                expect(panel.get_by_role('button', name='Thử trong dự án mới')).to_have_count(1)
                panel.get_by_role('button', name='Thử trong dự án mới').click()
                dialog = page.get_by_role('dialog', name='Thử cấu hình trong bản sao')
                create = dialog.get_by_role('button', name='Tạo bản sao cấu hình')
                expect(create).to_be_disabled()
                dialog.get_by_role('checkbox').check()
                expect(create).to_be_enabled()
                dialog.get_by_role('button', name='Đóng', exact=True).click()

                response_value['report']['source_directory'] = '/private/operator/path'
                response_value['report']['secret_note'] = 'must not be exported'
                select.select_option(newer[-2])
                select.select_option(newer[-1])
                expect(panel.get_by_role('button', name='Tải tóm tắt AutoML')).to_be_visible()
                page.set_viewport_size(SMALL)
                fits(page)
                with page.expect_download() as download:
                    panel.get_by_role('button', name='Tải tóm tắt AutoML').click()
                summary = Path(download.value.path()).read_text()
                assert '/private/' not in summary and 'secret_note' not in summary
                assert json.loads(summary)['reason'] == 'BUDGET_EXHAUSTED'
                assert api.get('runs/history?kind=train&limit=1').json()['total'] == 1
                assert api.get('runs/history?kind=evaluate&limit=1').json()['total'] == 0
                assert api.get('projects').json() == [record]
                page.unroute(endpoint, result)
                print('PASS #144 partial candidates need consent; safe JSON at 320px has no private extras or automatic train/test/copy', flush=True)
            page.set_viewport_size(DESKTOP)
            panel.get_by_label('Chỉ số AutoML').select_option('accuracy_mean')
            panel.get_by_label('Ứng viên tối đa').fill('2')
            panel.get_by_label('Ngân sách giây').fill('30')
            panel.get_by_role('button', name='Xem trước AutoML').click()
            expect(panel.get_by_role('button', name='Xác nhận chạy AutoML')).to_be_visible()
            waiting = []

            def stage_waiting(route):
                body = route.request.post_data_json
                preview = api.write('local/automl/plan', data={key:value for key,value in body.items() if key not in ('plan_hash', 'idempotency_key')})
                assert preview['plan_hash'] == body['plan_hash']
                result = subprocess.run([python, '-c', STAGE_WAITING_JOB, str(Path(tmp)/'workspace')],
                                        input=json.dumps({'source': source, 'plan': preview}), text=True, capture_output=True, check=True)
                staged = json.loads(result.stdout)
                waiting.append(staged['id'])
                route.fulfill(json=staged)

            page.route('**/api/v1/local/automl/jobs', stage_waiting, times=1)
            panel.get_by_role('button', name='Xác nhận chạy AutoML').click()
            with page.expect_response('**/api/v1/runs/*/cancel') as cancellation:
                panel.get_by_role('button', name='Hủy AutoML').click()
            assert cancellation.value.ok
            assert api.get('runs/'+waiting[0]).json()['state'] == 'CANCELLED'
            page.reload()
            page.locator('.open-project').click()
            nav(page, 'Huấn luyện')
            panel.get_by_label('Lịch sử AutoML của lượt nguồn').select_option(waiting[0])
            expect(panel.get_by_role('status').filter(has_text=waiting[0][:8])).to_contain_text('CANCELLED')
            expect(panel.get_by_role('button', name='Thử trong dự án mới')).to_have_count(0)
            assert api.get('runs/history?kind=train&limit=1').json()['total'] == 1
            assert api.get('runs/history?kind=evaluate&limit=1').json()['total'] == 0
            assert api.get('projects').json() == [record]
            print('PASS #144 cancel a staged queued job through the real API, reload and read it without resubmission or copy', flush=True)
            page.goto('about:blank')
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    main()
