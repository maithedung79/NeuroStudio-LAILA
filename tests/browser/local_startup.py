"""Project startup is independent of optional learning resources."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from web_journey import browser_options, free_port, launch_browser, studio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='laila-startup-') as temp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        page = browser.new_page()
        with studio(str(args.python.absolute()), Path(temp), free_port(), local=True) as url:
            held = []
            reads = []
            page.route('**/api/v1/curriculum', lambda route: held.append(route))
            def fail_learning(route):
                reads.append(route.request.url)
                route.fulfill(status=503, content_type='application/json', body='{}')
            page.route('**/api/v1/learning', fail_learning)
            page.goto(url)
            page.locator('.demo-card').first.click()
            expect(page.locator('.studio')).to_be_visible()
            assert held, 'Curriculum request must still be held while the project is usable'
            assert len(reads) == 1
            warning = page.locator('[data-resource="/learning"]')
            warning.get_by_role('button').click()
            expect(warning).to_be_visible()
            page.wait_for_timeout(300)
            assert len(reads) == 2
            for route in held:
                route.continue_()
            page.unroute('**/api/v1/curriculum')
            page.unroute('**/api/v1/learning')
            warning.get_by_role('button').click()
            expect(warning).to_have_count(0)
            page.goto('about:blank')
        browser.close()
    print('PASS project opens while curriculum is held, learning failure and isolated retry')


if __name__ == '__main__':
    main()
