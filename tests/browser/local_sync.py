"""Check idle request bounds and immediate reconciliation when a tab returns."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='laila-sync-') as temp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        page = browser.new_page(viewport=DESKTOP)
        with studio(str(args.python.absolute()), Path(temp), free_port(), local=True) as url:
            page.goto(url)
            page.locator('.demo-card').first.click()
            nav(page, 'Huấn luyện')
            page.get_by_role('button', name='Bắt đầu huấn luyện').click()
            expect(page.locator('.run-status .pill')).to_have_text('Hoàn tất', timeout=60000)
            expect(page.locator('.training-main details pre').first).to_contain_text('"state":"COMPLETED"')
            page.wait_for_timeout(2500)
            requests = []
            page.on('request', lambda req: requests.append(req.url.split('/api/v1/')[-1]) if '/api/v1/' in req.url else None)
            page.wait_for_timeout(30100)
            assert requests.count('runs') <= 4, requests
            assert requests.count('system/status') <= 4, requests
            assert not any(r.startswith('runs/') and not r.startswith('runs/history') for r in requests), requests
            requests.clear()
            page.evaluate("""() => {
                Object.defineProperty(document, 'visibilityState', {configurable: true, value:'hidden'});
                document.dispatchEvent(new Event('visibilitychange'));
            }""")
            page.wait_for_timeout(30100)
            assert requests.count('runs') <= 4, requests
            requests.clear()
            with page.expect_request('**/api/v1/runs', timeout=1000):
                page.evaluate("""() => {
                    Object.defineProperty(document, 'visibilityState', {configurable: true, value:'visible'});
                    document.dispatchEvent(new Event('visibilitychange'));
                }""")
            page.goto('about:blank')
        browser.close()
    print('PASS idle and simulated hidden tab <=4 polls/30s, no terminal detail fetch, immediate return')


if __name__ == '__main__':
    main()
