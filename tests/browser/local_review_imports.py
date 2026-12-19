"""Real browser regressions for large CSV targets and out-of-order startup reads."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from local_api import intercepted
from local_import import VALID_CSV, _datasets, _projects, _runs, _upload_via_button
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def template_races(browser, python, root):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    errors, held = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))

    def hold_first(route):
        if not held:
            held.append(route)
        else:
            route.continue_()

    page.route('**/api/v1/templates', hold_first)
    csv = root / 'valid.csv'
    csv.write_text(VALID_CSV)
    with studio(python, root / 'templates', free_port(), local=True) as url:
        page.goto(url)
        intercepted(page, held)
        _upload_via_button(page, 'Nhập CSV', csv)
        expect(page.locator('.studio')).to_be_visible(timeout=45000)
        held[0].fulfill(response=held[0].fetch())
        assert len(_projects(page)) == 1
        assert len([job for job in _runs(page) if job['kind'] == 'import']) == 1
        assert not errors, errors
        page.unroute('**/api/v1/templates', hold_first)

        # Saved projects stay usable while templates are unavailable.
        held.clear()
        page.route('**/api/v1/templates', hold_first)
        page.reload()
        intercepted(page, held)
        page.locator('.open-project').first.click()
        expect(page.locator('.studio')).to_be_visible()
        held[0].fulfill(response=held[0].fetch())
        page.unroute('**/api/v1/templates', hold_first)

        # Failed template reads upload nothing; retrying does not duplicate data.
        page.route('**/api/v1/templates', lambda route: route.abort())
        page.reload()
        _upload_via_button(page, 'Nhập CSV', csv)
        expect(page.locator('.banner.error')).to_be_visible(timeout=15000)
        assert len([job for job in _runs(page) if job['kind'] == 'import']) == 1
        page.unroute('**/api/v1/templates')
        _upload_via_button(page, 'Nhập CSV', csv)
        expect(page.locator('.studio')).to_be_visible(timeout=45000)
        assert len(_projects(page)) == 2
        assert len([job for job in _runs(page) if job['kind'] == 'import']) == 2
        assert not errors, errors
        page.goto('about:blank')
    context.close()
    print('PASS #160 delayed/failed templates, one upload/project per intent, saved project navigation', flush=True)


def dataset_race(browser, python, root):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    held = []

    def hold_first(route):
        if not held:
            response = route.fetch()
            held.append((route, response))
        else:
            route.continue_()

    page.route('**/api/v1/datasets', hold_first)
    csv = root / 'new.csv'
    csv.write_text(VALID_CSV)
    with studio(python, root / 'datasets', free_port(), local=True) as url:
        page.goto(url)
        intercepted(page, held)
        _upload_via_button(page, 'Nhập CSV', csv)
        expect(page.locator('.studio')).to_be_visible(timeout=45000)
        nav(page, 'Huấn luyện')
        start = page.get_by_role('button', name='Bắt đầu huấn luyện')
        expect(start).to_be_enabled(timeout=15000)
        route, response = held[0]
        route.fulfill(response=response)
        page.wait_for_timeout(300)
        expect(start).to_be_enabled()
        assert len(_datasets(page)) == 3
        start.click()
        expect(page.get_by_role('dialog', name='Kiểm tra CSV trước khi huấn luyện')).to_be_visible(timeout=30000)
        page.goto('about:blank')
    context.close()
    print('PASS #161 stale startup dataset response cannot disable imported CSV training', flush=True)


def large_targets(browser, python, root):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    csv = root / 'continuous-180000.csv'
    csv.write_text('x,target\n' + ''.join(f'{i},{2*i+1}\n' for i in range(180000)))
    with studio(python, root / 'large', free_port(), local=True) as url:
        page.goto(url)
        page.locator('details.split-import summary').click()
        form = page.locator('details.split-import form')
        form.locator('[aria-label="Split mode"]').select_option('auto')
        form.locator('select').nth(1).select_option('regression')
        form.locator('[aria-label="Upload train"]').set_input_files(csv)
        form.get_by_role('button', name='Nhập dataset').click()
        expect(page.locator('.studio')).to_be_visible(timeout=120000)
        expect(page.get_by_label('Cột nhãn (target)', exact=True)).to_have_value('target')
        expect(page.locator('.context-help')).not_to_contain_text('Accuracy có thể bỏ qua lớp ít gặp')
        assert not errors, errors
        assert _projects(page)[0]['project']['task'] == 'regression'
        nav(page, 'Dự án của tôi')
        imbalanced = root / 'imbalanced.csv'
        imbalanced.write_text('x,target\n' + ''.join(f'{i},{int(i >= 114)}\n' for i in range(120)))
        _upload_via_button(page, 'Nhập CSV', imbalanced)
        expect(page.locator('.studio')).to_be_visible(timeout=45000)
        expect(page.locator('.context-help')).to_contain_text('Accuracy có thể bỏ qua lớp ít gặp', timeout=30000)
        assert not errors, errors
        page.goto('about:blank')
    context.close()
    print('PASS #159 180000 distinct regression targets open Studio without pageerror or class imbalance', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='laila-review-imports-') as temp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        root = Path(temp)
        python = str(args.python.absolute())
        template_races(browser, python, root)
        dataset_race(browser, python, root)
        large_targets(browser, python, root)
        browser.close()


if __name__ == '__main__':
    main()
