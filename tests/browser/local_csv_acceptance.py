"""CSV confirmation against real revisions, failed writes and delayed replies (#134)."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from local_api import LocalApi, intercepted, stable_interception
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def seed(page, url):
    api = LocalApi(page, url)
    content = (Path(__file__).resolve().parents[2]/'docs/fixtures/diem_thi_mau.csv').read_bytes()
    imported = api.job('datasets/import', multipart={'file': {'name': 'sample.csv', 'mimeType': 'text/csv', 'buffer': content}})
    config = api.get('templates').json()['iris']
    config['classes'] = 2
    config['data'].update(dataset_id=imported['result']['dataset']['id'], target='kết_quả', features=['phút_ôn', 'bài_tập', 'buổi'])
    record = api.write('projects', data=config)
    page.goto(url)
    page.locator('.open-project').click()
    expect(page.locator('.studio')).to_be_visible()
    nav(page, 'Huấn luyện')
    return api, record


def confirmation(page):
    page.get_by_role('button', name='Bắt đầu huấn luyện').click()
    dialog = page.get_by_role('dialog', name='Kiểm tra CSV trước khi huấn luyện')
    expect(dialog).to_contain_text('60 dòng', timeout=30000)
    expect(dialog.get_by_role('button', name='Xác nhận và huấn luyện')).to_be_enabled()
    return dialog


def train_jobs(api):
    return [job for job in api.get('runs').json() if job['kind'] == 'train']


def complete(page, api, record):
    expect(page.locator('.run-status .pill')).to_have_text('Hoàn tất', timeout=60000)
    jobs = train_jobs(api)
    assert len(jobs) == 1, jobs
    detail = api.get('runs/'+jobs[0]['id']).json()
    latest = api.get('projects/'+record['id']).json()
    assert detail['spec']['project_revision'] == latest['revision']
    assert detail['spec']['project']['data'] == latest['project']['data']
    assert detail['manifest']['project_revision'] == latest['revision']
    assert detail['manifest']['dataset_hash'] == detail['spec']['dataset']['hash']
    return detail


def stale_tab(page, python, root):
    with studio(python, root, free_port(), local=True) as url:
        api, record = seed(page, url)
        dialog = confirmation(page)
        peer = page.context.new_page()
        peer.goto(url)
        peer.locator('.open-project').click()
        nav(peer, 'Dữ liệu')
        peer.get_by_label('train %', exact=True).fill('65')
        peer.get_by_label('validation %', exact=True).fill('20')
        expect(peer.locator('.saved')).to_have_text('Đã lưu', timeout=15000)
        changed = api.get('projects/'+record['id']).json()
        assert changed['revision'] > record['revision']
        page.bring_to_front()
        with page.expect_response(lambda r: r.url.endswith('/api/v1/runs') and r.request.method == 'POST') as rejected:
            dialog.get_by_role('button', name='Xác nhận và huấn luyện').click()
        assert rejected.value.status == 409
        assert train_jobs(api) == []
        page.reload()
        page.locator('.open-project').click()
        nav(page, 'Huấn luyện')
        confirmation(page).get_by_role('button', name='Xác nhận và huấn luyện').click()
        detail = complete(page, api, record)
        assert detail['spec']['project']['data']['train'] == .65
        assert detail['spec']['project']['data']['validation'] == .2
        peer.close()
        page.goto('about:blank')
    print('PASS #134 stale tab confirmation returns 409 without a job; reload confirms and trains the new revision', flush=True)


def failed_save(page, python, root):
    with studio(python, root, free_port(), local=True) as url:
        api, record = seed(page, url)
        failed = []

        def reject(route):
            if route.request.method == 'PUT':
                failed.append(route.request.post_data_json)
                route.abort()
            else:
                route.continue_()

        page.route('**/api/v1/projects/*', reject)
        page.get_by_role('button', name='Đổi tên dự án').click()
        page.locator('#project-name').fill('CSV chưa lưu')
        page.locator('#project-name').press('Enter')
        expect(page.locator('.local-draft')).to_be_visible()
        confirmation(page).get_by_role('button', name='Xác nhận và huấn luyện').click()
        expect(page.locator('.local-draft')).to_be_visible()
        assert failed and train_jobs(api) == []
        assert api.get('projects/'+record['id']).json() == record
        page.unroute('**/api/v1/projects/*', reject)
        page.get_by_role('button', name='Thử lưu lại').click()
        expect(page.locator('.saved')).to_have_text('Đã lưu')
        page.get_by_role('button', name='Bắt đầu huấn luyện').click()
        complete(page, api, record)
        assert api.get('projects/'+record['id']).json()['project']['name'] == 'CSV chưa lưu'
        page.goto('about:blank')
    print('PASS #134 failed save keeps the draft and never queues training; retry uses the saved revision', flush=True)


def lost_train_ack(page, python, root):
    with studio(python, root, free_port(), local=True) as url:
        api, record = seed(page, url)
        accepted = []

        def lose(route):
            if route.request.method != 'POST':
                route.continue_()
                return
            response = route.fetch()
            assert response.ok
            accepted.append((route.request.post_data_json, response.json()))
            if len(accepted) == 1:
                route.abort()
            else:
                route.fulfill(response=response)

        with stable_interception(page):
            page.route('**/api/v1/runs', lose)
            confirmation(page).get_by_role('button', name='Xác nhận và huấn luyện').click()
            expect(page.locator('.banner.error')).to_be_visible()
            assert len(train_jobs(api)) == 1
            page.get_by_role('button', name='Bắt đầu huấn luyện').evaluate('(button) => { button.click(); button.click(); }')
            detail = complete(page, api, record)
            assert len(accepted) == 2
            assert accepted[0][0]['idempotency_key'] == accepted[1][0]['idempotency_key']
            assert accepted[0][1]['id'] == accepted[1][1]['id'] == detail['id']
            page.unroute('**/api/v1/runs', lose)
        page.goto('about:blank')
    print('PASS #134 lost training acknowledgement and double-click retry keep one key, job and manifest revision', flush=True)


def stale_preflight(page, python, root):
    with studio(python, root, free_port(), local=True) as url:
        api, _ = seed(page, url)
        nav(page, 'Dữ liệu')
        page.locator('main').get_by_role('button', name='Khám phá dữ liệu', exact=True).click()
        expect(page.get_by_label('Cột nhãn (target)', exact=True)).to_be_visible(timeout=30000)
        nav(page, 'Huấn luyện')
        held = []

        def hold(route):
            response = route.fetch()
            data = response.json()
            if not held and data.get('kind') == 'profile' and (data.get('result') or {}).get('schema_version') == 1:
                held.append((route, data))
            else:
                route.fulfill(response=response)

        with stable_interception(page):
            page.route('**/api/v1/runs/*', hold)
            page.get_by_role('button', name='Bắt đầu huấn luyện').click()
            route, data = intercepted(page, held)
            page.get_by_role('dialog').get_by_role('button', name='Quay lại').click()
            nav(page, 'Dữ liệu')
            target = page.get_by_label('Cột nhãn (target)', exact=True)
            target.select_option('buổi')
            target.select_option('kết_quả')
            expect(page.locator('.stat').filter(has_text='SỐ LỚP').locator('strong')).to_have_text('2', timeout=30000)
            expect(page.locator('.saved')).to_have_text('Đã lưu', timeout=15000)
            nav(page, 'Huấn luyện')
            dialog = confirmation(page)
            data['result']['rows'] = 999  # Identify the deliberately delayed old response.
            route.fulfill(json=data)
            page.evaluate('() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))')
            expect(dialog).to_contain_text('60 dòng')
            expect(dialog).not_to_contain_text('999')
            assert train_jobs(api) == []
            dialog.get_by_role('button', name='Quay lại').click()
            page.unroute('**/api/v1/runs/*', hold)
        page.goto('about:blank')
    print('PASS #134 A-B-A target changes invalidate an old preflight generation; no implicit training', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--case', choices=['all', 'two-tabs', 'save-failure', 'lost-ack', 'aba'], default='all')
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='laila-csv-acceptance-') as tmp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        context = browser.new_context(viewport=DESKTOP)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        for name, case in [('two-tabs', stale_tab), ('save-failure', failed_save), ('lost-ack', lost_train_ack), ('aba', stale_preflight)]:
            if args.case in ('all', name):
                case(page, str(args.python.absolute()), Path(tmp)/name)
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    main()
