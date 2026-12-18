"""Regression checks for issue #50: importing CSV/ZIP/splits via UI buttons."""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

from local_api import LocalApi
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, register, studio


BROKEN_CSV = 'x,y,target\n1,2,"3\n4,5,6\n'
VALID_CSV = "x,y,target\n" + "".join(f"{i},{i % 7},{i % 2}\n" for i in range(120))
SECOND_CSV = "x,y,target\n" + "".join(f"{i + 5},{i % 5},{i % 2}\n" for i in range(90))


def _upload_via_button(page, button_name: str, file_path: Path):
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name=button_name, exact=True).click()
    chooser.value.set_files(str(file_path))


def _projects(page):
    return page.evaluate("async () => (await fetch('/api/v1/projects')).json()")


def _datasets(page):
    return page.evaluate("async () => (await fetch('/api/v1/datasets')).json()")


def _runs(page):
    return page.evaluate("async () => (await fetch('/api/v1/runs')).json()")


def _wait_job_terminal(page, job_id: str, timeout: float = 45.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        detail = page.evaluate(
            "async (id) => (await fetch('/api/v1/runs/' + id)).json()", job_id
        )
        if detail["state"] in {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}:
            return detail
        time.sleep(0.2)
    raise TimeoutError(f"Job {job_id} did not finish")


def test_empty_and_broken_csv_leave_no_iris_project(page, python: str, work: Path):
    empty_file = work / "empty.csv"
    empty_file.write_bytes(b"")
    broken_file = work / "broken.csv"
    broken_file.write_text(BROKEN_CSV, encoding="utf-8")
    fixed_file = work / "valid_retry.csv"
    fixed_file.write_text(VALID_CSV, encoding="utf-8")
    expected_hash = sha256(fixed_file.read_bytes()).hexdigest()

    # Case 1: Empty 0-byte CSV from empty workspace via "Nhập CSV" button.
    with studio(python, work / "empty_case", free_port(), local=True) as url:
        page.goto(url)
        expect(page.get_by_role("button", name="Nhập CSV")).to_be_visible()
        trigger = page.get_by_role("button", name="Nhập CSV", exact=True)
        expect(trigger).to_be_enabled()
        with page.expect_file_chooser() as chooser:
            trigger.focus()
            expect(trigger).to_be_focused()
            page.keyboard.press("Space")
        chooser.value.set_files(str(empty_file))
        expect(page.locator(".banner.error")).to_be_visible()
        expect(page.locator(".banner.error")).to_contain_text("EMPTY_DATASET")
        expect(page.locator(".banner.notice")).to_have_count(0)
        alert = page.locator(".banner.error")
        expect(alert).to_be_focused()
        page.keyboard.press("Tab")
        expect(alert.get_by_role("button")).to_be_focused()
        page.keyboard.press("Enter")
        expect(trigger).to_be_focused()
        expect(alert).to_have_count(0)
        page.reload()
        assert _projects(page) == [], f"Unexpected projects after empty CSV: {_projects(page)}"
        # Check English retry guidance as well.
        page.locator(".language-toggle").click()
        _upload_via_button(page, "Import CSV", empty_file)
        expect(page.locator(".banner.error")).to_be_visible()
        expect(page.locator(".banner.error")).to_contain_text("try importing again")
        expect(page.locator(".banner.notice")).to_have_count(0)
        page.locator(".language-toggle").click()
        page.goto("about:blank")
    print("PASS empty CSV creates no Iris project (VI + EN)")

    # Case 2: Malformed CSV -> ParserError -> fix file & retry -> train hash match.
    with studio(python, work / "broken_then_fixed", free_port(), local=True) as url:
        page.goto(url)
        _upload_via_button(page, "Nhập CSV", broken_file)
        expect(page.locator(".banner.error")).to_be_visible(timeout=20000)
        expect(page.locator(".banner.error")).to_contain_text("ParserError")
        expect(page.locator(".banner.notice")).to_have_count(0)
        page.reload()
        assert _projects(page) == [], f"Unexpected projects after broken CSV: {_projects(page)}"

        # Fix file and retry via "Nhập CSV" button -> exactly one project with imported dataset.
        _upload_via_button(page, "Nhập CSV", fixed_file)
        expect(page.locator(".studio")).to_be_visible(timeout=30000)
        expect(page.locator(".banner.error")).to_have_count(0)
        # Wait for project save to settle.
        expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)
        page.reload()
        saved = _projects(page)
        assert len(saved) == 1, f"Expected 1 project after fix+retry, got {len(saved)}"
        project = saved[0]
        assert project["project"]["data"]["dataset_id"] != "iris", project["project"]["data"]

        # Train first run via UI and verify dataset_hash matches uploaded CSV bytes.
        page.locator(".open-project").first.click()
        expect(page.locator(".studio")).to_be_visible()
        nav(page, "Huấn luyện")
        start_btn = page.get_by_role("button", name="Bắt đầu huấn luyện")
        expect(start_btn).to_be_enabled(timeout=15000)
        with page.expect_response(
            lambda r: r.url.endswith("/api/v1/runs") and r.request.method == "POST"
        ) as run_res:
            start_btn.click()
            dialog = page.get_by_role("dialog", name="Kiểm tra CSV trước khi huấn luyện")
            expect(dialog).to_be_visible()
            confirm = dialog.get_by_role("button", name="Xác nhận và huấn luyện")
            expect(confirm).to_be_enabled(timeout=30000)
            confirm.click()
        run_id = run_res.value.json()["id"]
        finished = _wait_job_terminal(page, run_id, timeout=60)
        assert finished["state"] == "COMPLETED", finished
        # The API can finish before the browser receives the final status event.
        # Check both UI state and the event log before tearing down the server.
        expect(page.locator(".run-status h2")).to_have_text(f"Run {run_id[:8]}")
        expect(page.locator(".run-status .pill")).to_have_text("Hoàn tất", timeout=15000)
        expect(page.locator(".training-main details pre").first).to_contain_text(
            '"state":"COMPLETED"', timeout=15000
        )
        assert finished["manifest"]["dataset_hash"] == expected_hash, (
            finished["manifest"]["dataset_hash"],
            expected_hash,
        )
        page.goto("about:blank")
    print("PASS broken CSV clears importing notice, retry creates 1 project, first train matches SHA-256")


def test_cancelled_import_and_existing_project_protection(page, python: str, work: Path):
    broken_file = work / "broken2.csv"
    broken_file.write_text(BROKEN_CSV, encoding="utf-8")
    valid_file = work / "valid2.csv"
    valid_file.write_text(VALID_CSV, encoding="utf-8")
    second_file = work / "second.csv"
    second_file.write_text(SECOND_CSV, encoding="utf-8")
    bad_zip = work / "bad_images.zip"
    with ZipFile(bad_zip, "w") as zf:
        zf.writestr("readme.txt", "not an image dataset")

    with studio(python, work / "cancel_and_switch", free_port(), local=True) as url:
        api = LocalApi(page, url)
        page.goto(url)

        # Case 3a: Bad image ZIP and bad image folder from Home create no CIFAR-10 project.
        _upload_via_button(page, "Nhập ZIP ảnh", bad_zip)
        expect(page.locator(".banner.error")).to_be_visible(timeout=20000)
        expect(page.locator(".banner.notice")).to_have_count(0)
        page.reload()
        assert _projects(page) == [], f"Unexpected project after bad image ZIP: {_projects(page)}"

        bad_folder = work / "bad_folder"
        bad_folder.mkdir(exist_ok=True)
        (bad_folder / "lonely.txt").write_text("bad layout", encoding="utf-8")
        page.locator("input[webkitdirectory]").set_input_files(str(bad_folder))
        expect(page.locator(".banner.error")).to_be_visible(timeout=20000)
        expect(page.locator(".banner.notice")).to_have_count(0)
        assert _projects(page) == [], f"Unexpected project after bad image folder: {_projects(page)}"

        # Case 3b: Bad SplitImport from Home creates no project; valid double-click creates 1 project.
        page.locator("details.split-import summary").click()
        form = page.locator("details.split-import form")
        form.locator("select[aria-label='Split mode']").select_option("auto")
        form.locator("input[aria-label='Upload train']").set_input_files(str(broken_file))
        form.get_by_role("button", name="Nhập dataset").click()
        expect(page.locator(".banner.error")).to_be_visible(timeout=20000)
        expect(page.locator(".banner.notice")).to_have_count(0)
        assert _projects(page) == [], f"Unexpected project after broken SplitImport: {_projects(page)}"

        # Double-submit valid SplitImport creates exactly one project.
        form.locator("input[aria-label='Upload train']").set_input_files(str(valid_file))
        submit_btn = form.get_by_role("button", name="Nhập dataset")
        submit_btn.dblclick()
        expect(page.locator(".studio")).to_be_visible(timeout=30000)
        expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)
        after_split = _projects(page)
        assert len(after_split) == 1, f"Double-submit created {len(after_split)} projects"
        assert after_split[0]["project"]["data"]["dataset_id"] != "iris"

        # Case 3c: Failed import inside existing Studio project preserves config, dataset & revision.
        before_existing = _projects(page)[0]
        _upload_via_button(page, "Nhập CSV", broken_file)
        expect(page.locator(".banner.error")).to_be_visible(timeout=20000)
        expect(page.locator(".banner.notice")).to_have_count(0)
        after_existing = _projects(page)[0]
        assert after_existing["revision"] == before_existing["revision"]
        assert after_existing["project"] == before_existing["project"]

        # Case 3d: Switch to existing project while Home import is running (Case 4).
        nav(page, "Dự án của tôi")
        count_before_switch = len(_projects(page))
        with page.expect_response(
            lambda r: r.url.endswith("/api/v1/datasets/import") and r.request.method == "POST"
        ) as import_res:
            _upload_via_button(page, "Nhập CSV", second_file)
        assert import_res.value.status == 200
        job_id = import_res.value.json()["id"]
        # Switch immediately to existing project while import runs.
        page.locator(".open-project").first.click()
        expect(page.locator(".studio")).to_be_visible()
        finished = _wait_job_terminal(page, job_id, timeout=30)
        assert finished["state"] == "COMPLETED", finished
        page.wait_for_timeout(2000)
        # Existing project MUST keep its original dataset_id (never overwritten by background Home import!).
        after_switch = _projects(page)
        assert len(after_switch) == count_before_switch, after_switch
        assert after_switch[0]["project"]["data"]["dataset_id"] == before_existing["project"]["data"]["dataset_id"]
        # Imported dataset MUST be findable in datasets list!
        imported_id = finished["result"]["dataset"]["id"]
        assert any(d["id"] == imported_id for d in _datasets(page))

        # Case 3e: Reload page while Home import is in progress -> no wrong attach, dataset/error discoverable.
        nav(page, "Dự án của tôi")
        count_before_reload = len(_projects(page))
        with page.expect_response(
            lambda r: r.url.endswith("/api/v1/datasets/import") and r.request.method == "POST"
        ) as reload_import_res:
            _upload_via_button(page, "Nhập CSV", second_file)
        assert reload_import_res.value.status == 200
        reload_job_id = reload_import_res.value.json()["id"]
        page.reload()
        reload_finished = _wait_job_terminal(page, reload_job_id, timeout=30)
        assert reload_finished["state"] == "COMPLETED", reload_finished
        assert len(_projects(page)) == count_before_reload
        assert any(d["id"] == reload_finished["result"]["dataset"]["id"] for d in _datasets(page))

        # Case 3f: Cancelled import from Home creates no project and clears importing notice.
        iris_proj = api.write("projects", data=api.get("templates").json()["iris"])
        blocker = api.write("runs", data={"project_id": iris_proj["id"], "revision": iris_proj["revision"]})
        page.reload()
        projects_before_cancel = _projects(page)
        with page.expect_response(
            lambda r: r.url.endswith("/api/v1/datasets/import") and r.request.method == "POST"
        ) as cancel_import_res:
            _upload_via_button(page, "Nhập CSV", valid_file)
        assert cancel_import_res.value.status == 200
        cancel_id = cancel_import_res.value.json()["id"]
        cancel_res = api.write(f"runs/{cancel_id}/cancel", data={})
        if cancel_res["state"] in {"CANCELLED", "CANCEL_REQUESTED"}:
            term = _wait_job_terminal(page, cancel_id, timeout=20)
            if term["state"] == "CANCELLED":
                expect(page.locator(".banner.notice")).to_contain_text("Đã hủy nhập dữ liệu", timeout=10000)
                page.reload()
                assert len(_projects(page)) == len(projects_before_cancel)
        _wait_job_terminal(page, blocker["id"], timeout=60)
        page.goto("about:blank")
    print("PASS bad ZIP, bad/double SplitImport, switch/reload during import, and cancelled import")


def test_account_mode_csv_import(page, python: str, work: Path):
    empty_file = work / "acct_empty.csv"
    empty_file.write_bytes(b"")
    valid_file = work / "acct_valid.csv"
    valid_file.write_text(VALID_CSV, encoding="utf-8")
    with studio(python, work / "account_csv_case", free_port(), local=False) as url:
        page.goto(url)
        register(page, "csvtester", "csv-pass-12345")
        expect(page.get_by_role("button", name="Nhập CSV")).to_be_visible(timeout=20000)
        _upload_via_button(page, "Nhập CSV", empty_file)
        expect(page.locator(".banner.error")).to_contain_text("EMPTY_DATASET", timeout=15000)
        expect(page.locator(".banner.notice")).to_have_count(0)
        assert _projects(page) == []
        _upload_via_button(page, "Nhập CSV", valid_file)
        expect(page.locator(".studio")).to_be_visible(timeout=30000)
        expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)
        saved = _projects(page)
        assert len(saved) == 1 and saved[0]["project"]["data"]["dataset_id"] != "iris"
        page.goto("about:blank")
    print("PASS account mode CSV import rejects empty CSV without Iris and creates 1 valid project")


def test_import_response_recovery(page, python, work):
    with studio(python, work / "read-retry", free_port(), local=True) as url:
        page.goto(url)
        expect(page.get_by_role("button", name="Nhập CSV", exact=True)).to_be_visible()
        source = work / "recover.csv"
        source.write_text(VALID_CSV, encoding="utf-8")
        writes = []
        created = []

        def lost_ack(route):
            if route.request.method == "POST":
                writes.append(route.request.post_data_json)
                response = route.fetch()
                assert response.ok
                created.append(response.json())
                # A separate tab creates another project with the same dataset.
                other = route.fetch(
                    url=url + "/api/v1/projects",
                    post_data={**writes[0], "name": "Other project"},
                )
                assert other.ok and other.json()["id"] != created[0]["id"]
                route.abort()
            else:
                route.continue_()

        page.route("**/api/v1/runs/*", lambda route: route.abort(), times=1)
        page.route("**/api/v1/datasets", lambda route: route.abort(), times=2)
        page.route("**/api/v1/projects*", lost_ack)
        _upload_via_button(page, "Nhập CSV", source)
        retry = page.get_by_role("button", name="Lấy lại kết quả")
        expect(retry).to_be_visible(timeout=25000)
        expect(page.get_by_role("button", name="Nhập CSV", exact=True)).to_be_enabled()
        with page.expect_request("**/api/v1/runs", timeout=5000):
            retry.click()
        expect(page.locator(".studio")).to_be_visible(timeout=15000)
        page.unroute("**/api/v1/projects*")
        saved = _projects(page)
        assert len(saved) == 2 and len(writes) == 1
        page.get_by_role("button", name="Đổi tên dự án").click()
        expect(page.locator("#project-name")).to_have_value(created[0]["project"]["name"])
        page.locator("#project-name").press("Escape")
        job = next(j for j in _runs(page) if j["kind"] == "import")
        assert job["project_id"] == created[0]["id"]
        duplicate = LocalApi(page, url).write("projects?import_job=" + job["id"], data=writes[0])
        assert duplicate["id"] == created[0]["id"]
        assert len(_projects(page)) == 2
        dataset = saved[0]["project"]["data"]["dataset_id"]
        assert dataset != "iris" and dataset == writes[0]["data"]["dataset_id"]
        assert len([j for j in _runs(page) if j["kind"] == "import"]) == 1
        page.goto("about:blank")
    print("PASS #81 bounded read retries, manual retrieval and lost project acknowledgement")


def csv_import_checks(page, python: str, directory: Path, *, include_account: bool = False):
    page.set_viewport_size(DESKTOP)
    work = directory / "local-import-checks"
    work.mkdir(parents=True, exist_ok=True)
    test_import_response_recovery(page, python, work)
    test_empty_and_broken_csv_leave_no_iris_project(page, python, work)
    test_cancelled_import_and_existing_project_protection(page, python, work)
    if include_account:
        test_account_mode_csv_import(page, python, work)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="laila-import-") as temp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        context = browser.new_context(viewport=DESKTOP, accept_downloads=True, locale="vi-VN")
        page = context.new_page()
        csv_import_checks(page, str(args.python.absolute()), Path(temp).resolve(), include_account=True)
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
