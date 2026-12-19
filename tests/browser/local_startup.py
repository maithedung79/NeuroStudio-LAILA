"""Project startup is independent of optional learning resources."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from local_api import LocalApi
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
        for index, endpoint in enumerate(('projects', 'local/state')):
            with studio(str(args.python.absolute()), Path(temp)/('essential-'+str(index)), free_port(), local=True) as url:
                api = LocalApi(page, url)
                record = api.write('projects', data=api.get('templates').json()['iris'])
                writes = []
                def observe(request):
                    if request.method in ('POST', 'PUT', 'DELETE'):
                        writes.append(request.url)
                page.on('request', observe)
                pattern = '**/api/v1/'+endpoint
                def fail(route):
                    route.fulfill(status=503, json={'detail': 'synthetic essential read failure'})
                page.route(pattern, fail)
                page.goto(url)
                expect(page.locator('.loading').get_by_role('button', name='Thử lại')).to_be_visible(timeout=15000)
                expect(page.locator('.demo-card')).to_have_count(0)
                assert writes == [], writes
                assert api.get('projects').json() == [record]
                page.unroute(pattern, fail)
                page.locator('.loading').get_by_role('button', name='Thử lại').click()
                expect(page.locator('.open-project')).to_have_count(1, timeout=15000)
                assert api.get('projects').json() == [record]
                page.remove_listener('request', observe)
                page.goto('about:blank')
        browser.close()
    print('PASS project opens while curriculum is held, learning failure and isolated retry')
    print('PASS projects/workspace identity failures never initialize an empty draft or write; retry restores the real project')


if __name__ == '__main__':
    main()
