"""Context help keeps data and jobs intact while navigating to controls and lessons."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from local_import import _upload_via_button
from web_journey import DESKTOP, SMALL, browser_options, fits, free_port, launch_browser, nav, studio


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python',type=Path,required=True)
    browser_options(parser)
    args=parser.parse_args()
    with TemporaryDirectory(prefix='laila-help-') as temp,sync_playwright() as pw:
        browser=launch_browser(pw,args)
        page=browser.new_page(viewport=DESKTOP)
        with studio(str(args.python.absolute()),Path(temp),free_port(),local=True) as url:
            page.goto(url)
            _upload_via_button(page,'Nhập CSV',Path(__file__).resolve().parents[2]/'docs/fixtures/diem_thi_mau.csv')
            expect(page.locator('.studio')).to_be_visible(timeout=30000)
            target=page.get_by_label('Cột nhãn (target)',exact=True)
            target.select_option('kết_quả')
            hint=page.get_by_role('complementary',name='Trợ giúp tại chỗ')
            expect(hint).to_contain_text('Đây là ô đầu vào trống',timeout=15000)
            expect(hint).not_to_contain_text('chọn cột có đáp án')
            expect(page.locator('.saved')).to_have_text('Đã lưu',timeout=15000)
            writes=[]
            def record(request):
                if request.method not in {'GET','HEAD'} and '/api/v1/' in request.url and not request.url.endswith('/graphs/validate'):
                    writes.append(request.url.split('/api/v1/')[-1])
            page.on('request',record)
            hint.get_by_role('button',name='Mở nơi kiểm tra').click()
            expect(page.locator('#csv-features')).to_be_focused()
            hint.get_by_role('button',name='Đọc bài liên quan').click()
            expect(page.locator('.learning-layout')).to_be_visible()
            page.get_by_role('button',name='Quay lại công việc').click()
            expect(target).to_have_value('kết_quả')
            hint.get_by_role('button',name='Đóng gợi ý').focus()
            page.keyboard.press('Escape')
            expect(hint.get_by_role('button',name='Tắt gợi ý')).to_be_focused()
            hint.get_by_role('button',name='Tắt gợi ý').click()
            expect(hint.get_by_role('button',name='Bật gợi ý')).to_be_visible()
            page.set_viewport_size(SMALL)
            fits(page)
            assert not writes,writes
            expect(page.locator('.saved')).to_have_text('Đã lưu',timeout=15000)
            page.reload()
            page.locator('.open-project').first.click()
            expect(page.get_by_role('button',name='Bật gợi ý')).to_be_visible()
            page.get_by_role('button',name='Bật gợi ý').click()
            page.locator('.language-toggle').click()
            expect(page.get_by_role('complementary',name='Context help')).to_be_visible()
            fits(page)
            nav(page,'System & setup')
            expect(page.locator('.context-help')).to_contain_text('workspace backup')
            page.goto('about:blank')
        browser.close()
    print('PASS offline context help, focus, lesson return, Escape, preference, VI/EN and 320px without writes')


if __name__=='__main__':
    main()
