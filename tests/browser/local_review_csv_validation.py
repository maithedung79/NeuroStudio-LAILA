"""Library blockers and regression split checks on real imported CSVs."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from local_api import LocalApi
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='laila-csv-blockers-') as temp, sync_playwright() as pw:
        root = Path(temp)
        browser = launch_browser(pw, args)
        page = browser.new_page(viewport=DESKTOP)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        with studio(str(args.python.absolute()), root/'workspace', free_port(), local=True) as url:
            api = LocalApi(page, url)
            datasets = {}
            contents = {
                'one-column': 'target\n'+''.join(f'{index%2}\n' for index in range(120)),
                'features': 'x,target\n'+''.join(f'{index},{index%2}\n' for index in range(120)),
                'inf': 'x,target\n'+''.join(f'{index},{2*index}\n' for index in range(119))+'119,inf\n',
                '-inf': 'x,target\n'+''.join(f'{index},{2*index}\n' for index in range(119))+'119,-inf\n',
                'missing-feature': 'x,target\n'+''.join(f'{index if index != 5 else ""},{2*index}\n' for index in range(120)),
            }
            for name, content in contents.items():
                result = api.job('datasets/import', multipart={'file': {'name': name+'.csv', 'mimeType': 'text/csv', 'buffer': content.encode()}})
                datasets[name] = result['result']['dataset']
            page.goto(url)
            panel = page.locator('.dataset-library')
            panel.locator('summary').click()
            create = panel.get_by_role('button', name='Tạo dự án từ dữ liệu')
            cancel = panel.get_by_role('button', name='Hủy', exact=True)

            def choose(name):
                panel.get_by_text(datasets[name]['hash'][:12], exact=False).click()
                expect(panel.locator('tbody tr')).to_have_count(5, timeout=20000)

            choose('one-column')
            expect(create).to_be_disabled()
            expect(panel.get_by_role('alert')).to_contain_text('ít nhất một cột đặc trưng')
            assert api.get('projects').json() == []
            cancel.click()
            for name in ('inf', '-inf'):
                choose(name)
                panel.locator('select').nth(0).select_option('regression')
                expect(create).to_be_disabled()
                expect(panel.get_by_role('alert')).to_contain_text('giá trị vô hạn')
                assert api.get('projects').json() == []
                panel.locator('select').nth(1).select_option('x')
                expect(create).to_be_enabled(timeout=20000)
                expect(panel.get_by_role('alert')).to_have_count(0)
                cancel.click()
            choose('missing-feature')
            panel.locator('select').nth(0).select_option('regression')
            expect(create).to_be_enabled()
            cancel.click()
            choose('features')
            expect(create).to_be_enabled()
            create.click()
            expect(page.locator('.studio')).to_be_visible()
            project = api.get('projects').json()[0]['project']
            assert project['data']['features'] == []
            assert project['data']['target'] == 'target'
            print('PASS #166/#167 one-column and +/-inf blocked, valid target and missing input allowed; features=[] retained', flush=True)

            nav(page, 'Dự án của tôi')
            short = root/'short.csv'
            short.write_text('x,target\n'+''.join(f'{index},{2*index+1}\n' for index in range(10)))
            page.locator('details.split-import summary').click()
            form = page.locator('details.split-import form')
            form.locator('[aria-label="Split mode"]').select_option('auto')
            form.locator('select').nth(1).select_option('regression')
            form.locator('[aria-label="Upload train"]').set_input_files(short)
            form.get_by_role('button', name='Nhập dataset').click()
            expect(page.locator('.studio')).to_be_visible(timeout=45000)
            nav(page, 'Huấn luyện')
            writes = []
            page.on('request', lambda request: writes.append(request.url) if request.url.endswith('/api/v1/runs') and request.method == 'POST' else None)
            page.get_by_role('button', name='Bắt đầu huấn luyện').click()
            dialog = page.get_by_role('dialog', name='Kiểm tra CSV trước khi huấn luyện')
            expect(dialog).to_contain_text('REGRESSION_VALIDATION_SAMPLES', timeout=30000)
            expect(dialog).to_contain_text('ít nhất hai dòng')
            expect(dialog).to_contain_text('7 / 1 / 2')
            expect(dialog.get_by_role('button', name='Xác nhận và huấn luyện')).to_be_disabled()
            assert not writes, writes
            assert not errors, errors
            print('PASS #165 validation one row blocks confirmation before POST /runs', flush=True)
            page.goto('about:blank')
        browser.close()


if __name__ == '__main__':
    main()
