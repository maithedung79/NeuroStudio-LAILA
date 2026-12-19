"""Offline report provenance and literal restore paths after lost acknowledgement."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from local_api import LocalApi
from local_extensions import file_restore, offline_reports
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def legacy_hash(page, python, root):
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        project = api.write('projects', data=api.get('templates').json()['iris'])
        run = api.train(project)
        run['manifest'].pop('dataset_sha256', None)
        run['manifest']['dataset_hash'] = 'sklearn-iris-v1'
        endpoint = '**/api/v1/runs/'+run['id']
        page.route(endpoint, lambda route: route.fulfill(json=run))
        page.goto(url)
        page.locator('.open-project').first.click()
        nav(page, 'Đánh giá')
        page.get_by_label('Chọn run đánh giá').select_option(run['id'])
        panel = page.locator('.experiment-report')
        panel.locator('summary').click()
        expect(panel.frame_locator('iframe').locator('body')).to_contain_text('Chưa có mã băm')
        with page.expect_download() as download:
            panel.get_by_role('button', name='Tải báo cáo HTML').click()
        html = Path(download.value.path()).read_text(encoding='utf-8')
        assert 'Chưa có mã băm' in html and 'sklearn-iris' not in html
        page.unroute(endpoint)
        page.goto('about:blank')
    print('PASS #168 missing legacy content hash is explicit in preview and downloaded HTML', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--section', choices=('all', 'reports', 'restore'), default='all')
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='laila-report-paths-') as temp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        context = browser.new_context(viewport=DESKTOP, accept_downloads=True)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        root, python = Path(temp), str(args.python.absolute())
        if args.section != 'restore':
            offline_reports(page, python, root/'reports')
            legacy_hash(page, python, root/'legacy-hash')
        for index, name in enumerate(('Kho $&', 'Kho $$', 'Kho tiếng Việt', "Kho 'cũ'") if args.section != 'reports' else ()):
            case = root/('restore-'+str(index))
            case.mkdir()
            file_restore(page, python, case/'A', lost_ack=True, folder_name=name)
            print('PASS #169 literal destination, original workspace, one restore after lost ack/reload case '+str(index), flush=True)
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    main()
