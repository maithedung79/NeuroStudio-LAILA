"""CPU AutoML with real folds, lost acknowledgements and an untrained configuration copy."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from local_api import LocalApi
from local_tabular_e2e import _start_and_wait_run
from web_journey import DESKTOP, SMALL, browser_options, fits, free_port, launch_browser, nav, studio


def check(page, python, root, regression, csv=False, screenshots=None):
    with studio(python, root, free_port(), local=True) as url:
        page.goto(url)
        if csv:
            setup_api=LocalApi(page,url)
            imported=setup_api.job('datasets/import',multipart={'file':{'name':'sample.csv','mimeType':'text/csv','buffer':(Path(__file__).resolve().parents[2]/'docs/fixtures/diem_thi_mau.csv').read_bytes()}})
            config=setup_api.get('templates').json()['iris']
            config['data'].update(dataset_id=imported['result']['dataset']['id'],target='kết_quả',features=['phút_ôn','bài_tập','buổi'])
            config['classes']=2
            setup_api.write('projects',data=config)
            page.reload()
            page.locator('.open-project').first.click()
        else:
            page.locator('.demo-card').nth(1 if regression else 0).click()
        nav(page, 'Huấn luyện')
        _start_and_wait_run(page)
        panel=page.locator('.automl-panel')
        expect(panel).to_be_visible()
        api=LocalApi(page,url)
        projects=api.get('projects').json()
        before=api.get('runs').json()
        panel.get_by_label('Ứng viên tối đa').fill('2')
        panel.get_by_role('button',name='Xem trước AutoML').click()
        expect(panel).to_contain_text('Tối đa 6 fit',timeout=15000)
        if screenshots and not regression and not csv:
            panel.screenshot(path=screenshots/'automl-preview.png')
        assert len(api.get('runs').json())==len(before)
        submitted=[]
        def lost_job_ack(route):
            response=route.fetch()
            assert response.ok
            submitted.append(response.json()['id'])
            route.abort()
        page.route('**/api/v1/local/automl/jobs',lost_job_ack,times=1)
        panel.get_by_role('button',name='Xác nhận chạy AutoML').click()
        expect(panel.get_by_role('alert')).to_be_visible()
        panel.get_by_role('button',name='Xác nhận chạy AutoML').click()
        detail = api.wait_for_job({"id": submitted[0], "kind": "automl"}, timeout=30)
        print("AutoML terminal", detail["state"], (detail.get("result") or {}).get("reason"))
        expect(panel.get_by_role('button',name='Thử trong dự án mới')).to_have_count(2,timeout=30000)
        if screenshots and not regression and not csv:
            panel.screenshot(path=screenshots/'automl-ranking.png')
        jobs=api.get('runs').json()
        assert [job['id'] for job in jobs if job['kind']=='automl']==submitted
        page.set_viewport_size(SMALL)
        fits(page)
        with page.expect_download() as download:
            panel.get_by_role('button',name='Tải tóm tắt AutoML').click()
        report=json.loads(download.value.path().read_text(encoding='utf-8'))
        assert report['schema_version']==1 and len(report['candidates'])==2
        assert 'source_spec' not in report and 'source_directory' not in report
        folds=[candidate['folds'] for candidate in report['candidates']]
        assert [fold['validation_hash'] for fold in folds[0]]==[fold['validation_hash'] for fold in folds[1]]
        panel.get_by_role('button',name='Thử trong dự án mới').first.click()
        dialog=page.get_by_role('dialog',name='Thử cấu hình trong bản sao')
        if screenshots and not regression and not csv:
            dialog.screenshot(path=screenshots/'automl-copy.png')
        def lost_copy_ack(route):
            response=route.fetch()
            assert response.ok
            route.abort()
        page.route('**/api/v1/local/automl/jobs/*/copy',lost_copy_ack,times=1)
        dialog.get_by_role('button',name='Tạo bản sao cấu hình').click()
        expect(panel.get_by_role('alert')).to_be_visible()
        dialog.get_by_role('button',name='Tạo bản sao cấu hình').click()
        expect(dialog).to_have_count(0)
        expect(panel).to_contain_text('Đã tạo dự án, chưa huấn luyện.')
        after=api.get('projects').json()
        assert len(after)==len(projects)+1
        assert next(project for project in after if project['id']==projects[0]['id'])==projects[0]
        assert len([job for job in api.get('runs').json() if job['kind']=='train'])==1
        # A fresh confirmation after acknowledgement must not reuse the retry key.
        if not regression and not csv:
            panel.get_by_role('button',name='Xem trước AutoML').click()
            with page.expect_response('**/api/v1/local/automl/jobs') as again:
                panel.get_by_role('button',name='Xác nhận chạy AutoML').click()
            assert again.value.ok
            second = again.value.json()['id']
            assert second != submitted[0]
            api.wait_for_job({"id": second, "kind": "automl"}, timeout=30)
        panel.get_by_role('button',name='Mở dự án mới').click()
        expect(page.get_by_role('combobox',name='Chọn dự án')).to_contain_text('AutoML')
        page.set_viewport_size(DESKTOP)
        page.goto('about:blank')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python',type=Path,required=True)
    parser.add_argument('--screenshots',type=Path)
    browser_options(parser)
    args=parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='laila-automl-') as temp,sync_playwright() as pw:
        browser=launch_browser(pw,args)
        page=browser.new_page(viewport=DESKTOP,accept_downloads=True)
        for label,regression,csv in [('Iris',False,False),('Diabetes',True,False),('CSV',False,True)]:
            check(page,str(args.python.absolute()),Path(temp)/label,regression,csv,args.screenshots)
            print('PASS AutoML', label, 'folds, lost job/copy reply, source preserved, no automatic train')
        browser.close()


if __name__=='__main__':
    main()
