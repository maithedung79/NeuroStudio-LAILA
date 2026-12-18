"""Verify the BOM CSV summary and confirmation before any training submission."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from local_import import _upload_via_button
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='laila-preflight-') as temp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        page = browser.new_page(viewport=DESKTOP)
        with studio(str(args.python.absolute()), Path(temp), free_port(), local=True) as url:
            page.goto(url)
            _upload_via_button(page, 'Nhập CSV', Path(__file__).resolve().parents[2] / 'docs/fixtures/diem_thi_mau.csv')
            expect(page.locator('.studio')).to_be_visible(timeout=30000)
            target = page.get_by_label('Cột nhãn (target)', exact=True)
            target.select_option('kết_quả')
            expect(target).to_have_value('kết_quả')
            checkbox = page.locator('label.check').filter(has_text='buổi').get_by_role('checkbox')
            if not checkbox.is_checked():
                checkbox.check()
            nav(page, 'Huấn luyện')
            writes = []
            page.on('request', lambda request: writes.append(request.url) if request.url.endswith('/api/v1/runs') and request.method == 'POST' else None)
            page.get_by_role('button', name='Bắt đầu huấn luyện').click()
            dialog = page.get_by_role('dialog', name='Kiểm tra CSV trước khi huấn luyện')
            expect(dialog).to_contain_text('60 dòng', timeout=30000)
            expect(dialog).to_contain_text('3 đặc trưng')
            expect(dialog).to_contain_text('kết_quả')
            expect(dialog).to_contain_text('bài_tập 2')
            assert not writes
            confirm = dialog.get_by_role('button', name='Xác nhận và huấn luyện')
            expect(confirm).to_be_enabled(timeout=15000)
            confirm.focus()
            page.keyboard.press('Enter')
            expect(page.locator('.run-status .pill')).to_have_text('Hoàn tất', timeout=60000)
            assert len(writes) == 1
            page.goto('about:blank')
        browser.close()
    print('PASS BOM CSV 60 rows, target in second column, 3 features, 2 missing features and one explicit train')


if __name__ == '__main__':
    main()
