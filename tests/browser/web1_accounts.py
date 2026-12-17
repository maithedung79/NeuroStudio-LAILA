"""Real browser E2E checks for Web 1 flows (#93, #94, #95, #96)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from web_journey import (
    DESKTOP,
    SMALL,
    browser_options,
    fits,
    free_port,
    launch_browser,
    login,
    nav,
    register,
    sign_out,
    studio,
)


def _train_csv(rows=50) -> bytes:
    lines = ["f1,f2,f3,label_col"]
    for i in range(rows):
        lines.append(f"{i},{i * 2},{i % 5},{'A' if i % 2 == 0 else 'B'}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _batch_csv() -> bytes:
    return (
        "f1,f2,f3\n"
        "2,4,2\n"
        "bad_number,6,1\n"
        "7,14,2\n"
    ).encode("utf-8")


def _check_account_report(page, report, browser, note):
    offline = browser.new_context(offline=True)
    viewer = offline.new_page()
    errors = []
    viewer.on("pageerror", lambda error: errors.append(str(error)))
    viewer.on("request", lambda request: errors.append(request.url))
    try:
        for lang, button, heading in (
            ("vi", "Tải báo cáo HTML", "Báo cáo thí nghiệm"),
            ("en", "Download HTML", "Experiment report"),
        ):
            if lang == "en":
                report.get_by_role("checkbox").check()
                page.locator("button.language-toggle").click()
            with page.expect_download() as download:
                report.get_by_role("button", name=button).click()
            html = download.value.path().read_text(encoding="utf-8")
            assert "@page{size:A4" in html
            viewer.set_content(html)
            expect(viewer.locator("html")).to_have_attribute("lang", lang)
            expect(viewer.locator("h1")).to_have_text(heading)
            expect(viewer.locator("article")).to_contain_text("Accuracy")
            expect(viewer.locator("script, img, link")).to_have_count(0)
            assert (note in viewer.locator("body").inner_text()) == (lang == "en")
        page.get_by_role("button", name="Đổi sang tiếng Việt").press("Enter")
        expect(page.locator("html")).to_have_attribute("lang", "vi")
        assert not errors, errors
    finally:
        offline.close()


def _seed_local_workspace(python: str, root: Path) -> Path:
    json_path = root.parent / "local_custom_rf.json"
    local_dir = root / "datasets" / ("a" * 32)
    local_dir.mkdir(parents=True)
    local_csv = local_dir / "source.csv"
    local_csv.write_bytes(_train_csv())
    seed_code = """
import json, sys
from pathlib import Path
from neurostudio.core.templates import template
from neurostudio.storage import Store

root, json_out, ds_id, csv_path = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
local = Store(root)
local.save_dataset(ds_id, {"id": ds_id, "kind": "csv", "name": "LocalOnly.csv", "path": csv_path})
proj = template("iris_rf").model_dump()
proj["name"] = "Local Custom RF"
proj["classes"] = 2
proj["data"]["dataset_id"] = ds_id
proj["data"]["target"] = "label_col"
proj["data"]["features"] = ["f1", "f3"]
local.create(proj)
json_out.write_text(json.dumps(proj), encoding="utf-8")
"""
    subprocess.run(
        [
            python,
            "-I",
            "-X",
            "utf8",
            "-c",
            seed_code,
            str(root),
            str(json_path),
            "a" * 32,
            str(local_csv),
        ],
        check=True,
    )
    return json_path


def _account_drafts(page):
    return page.evaluate(
        "() => Object.keys(sessionStorage).filter(k => k.startsWith('laila:account-draft:'))"
    )


def _unsaved_project(page):
    page.locator(".demo-card").first.click()
    page.get_by_label("train %", exact=True).fill("51")  # Invalid split prevents autosave.
    expect(page.locator(".project-bar .saved")).to_have_text("Chưa lưu")
    assert len(_account_drafts(page)) == 1


def _session_boundaries(browser, python: str, root: Path, scenario: str):
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    try:
        with studio(python, root, free_port(), ttl=5 if scenario == "expiry" else 86400) as url:
            page.goto(url)
            register(page, "draft.user", "web1-draft-pass")
            _unsaved_project(page)
            page.evaluate("sessionStorage.setItem('laila:personal-draft:v1:test', 'local')")
            if scenario == "login":
                # The original tab is away and receives no storage events.
                page.goto("about:blank")
                peer = context.new_page()
                peer.goto(url)
                sign_out(peer)
                login(peer, "draft.user", "web1-draft-pass")
                peer.close()
                page.goto(url)
                expect(page.locator(".app")).to_be_visible()
                expect(page.get_by_role("dialog", name="Khôi phục bản nháp")).to_have_count(0)
            else:
                # Even the session refresh cannot reach the server.
                page.route("**/api/v1/session", lambda route: route.abort())
                if scenario == "unauthorized":
                    context.clear_cookies(name="neuro_auth")
                    page.get_by_label("train %", exact=True).fill("70")
                    page.get_by_label("Seed chia dữ liệu").fill("123")
                expect(page.locator(".welcome-state")).to_contain_text(
                    "Chưa thể kết nối", timeout=15000
                )
            assert not _account_drafts(page), scenario
            assert page.evaluate("sessionStorage.getItem('laila:personal-draft:v1:test')") == "local"
            print("PASS #96 account draft boundary", scenario)
    finally:
        context.close()


def run_suite(browser, python: str, root: Path) -> None:
    exported_json = _seed_local_workspace(python, root)
    errors: list[str] = []
    context = browser.new_context(viewport=DESKTOP)
    page = context.new_page()
    allow_mock_503 = False
    page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
    page.on(
        "response",
        lambda res: errors.append(f"http5xx: {res.status} {res.url}")
        if res.status >= 500
        and not (allow_mock_503 and res.status == 503 and "/api/v1/projects/" in res.url)
        else None,
    )

    with studio(python, root, free_port()) as url:
        # 1. Welcome 5-step workflow & local->account guide at 1440px and 320px (#96)
        page.goto(url)
        expect(page.locator(".welcome-steps li")).to_have_count(5)
        guide = page.locator("details.welcome-guide")
        expect(guide).to_be_visible()
        guide.locator("summary").click()
        expect(guide).to_contain_text("--local")
        fits(page)
        page.locator(".locale-switch").click()
        expect(guide).to_contain_text("Reconnect source dataset")
        page.locator(".locale-switch").click()
        page.set_viewport_size(SMALL)
        fits(page)
        guide.locator("summary").click()
        page.set_viewport_size(DESKTOP)

        # 2. Register Account A -> verify DatasetLibrary isolation (#94)
        register(page, "alice.web1", "web1-pass-1")
        library = page.locator("details.dataset-library")
        expect(library).to_contain_text("Thư viện dữ liệu của bạn")
        library.locator("summary").click()
        expect(library).not_to_contain_text("LocalOnly")
        library.locator("summary").click()

        # 3. Upload CSV from home, train, use Experiment Notebook + A4 Report (#93) + BatchPredict (#95)
        with page.expect_file_chooser() as fc:
            page.locator(".custom-import").get_by_role("button", name="Nhập CSV").click()
        fc.value.set_files(
            {
                "name": "scores_a.csv",
                "mimeType": "text/csv",
                "buffer": _train_csv(),
            }
        )
        expect(page.locator(".studio")).to_be_visible(timeout=20000)
        expect(page.get_by_label("Cột nhãn (target)")).to_have_value("label_col")
        expect(page.get_by_label("Số lớp")).to_have_value("2", timeout=20000)
        expect(page.locator(".project-bar .saved")).to_have_text("Đã lưu", timeout=15000)
        nav(page, "Huấn luyện")
        page.get_by_role("button", name="Bắt đầu huấn luyện").click()
        expect(page.locator(".run-status .pill")).to_have_text(
            "Hoàn tất", timeout=30000
        )

        nav(page, "Đánh giá")
        exp = page.locator(".experiments")
        expect(exp).to_be_visible()
        exp.get_by_label("Tên lượt chạy").fill("Lượt A đầu")
        note = "Kiểm tra tài khoản Web 1 <img src=x> & ghi chú."
        exp.get_by_label("Ghi chú").fill(note)
        exp.get_by_role("button", name="Lưu ghi chú").click()
        expect(exp).to_contain_text("Đã lưu ghi chú", timeout=15000)
        exp.get_by_role("button", name="Chọn làm lượt tốt nhất").click()
        expect(exp.get_by_role("button", name="Bỏ chọn lượt tốt nhất")).to_be_visible(
            timeout=15000
        )
        report = exp.locator("details.experiment-report")
        report.locator("summary").click()
        expect(report.locator("iframe")).to_be_visible()
        _check_account_report(page, report, browser, note)

        batch = page.locator("details.batch-predict")
        expect(batch).to_be_visible()
        batch.locator("summary").click()
        batch.get_by_label("Tệp dự đoán").set_input_files(
            {
                "name": "batch_input.csv",
                "mimeType": "text/csv",
                "buffer": _batch_csv(),
            }
        )
        batch.get_by_role("button", name="Dự đoán theo lô").click()
        expect(batch).to_contain_text("Hoàn tất · 3/3", timeout=20000)
        expect(batch.get_by_role("button", name="Tải kết quả CSV")).to_be_enabled()

        # 4. Import local Project JSON -> verify DatasetReconnect upload preview/confirm & target/classes integrity (#94)
        nav(page, "Dự án của tôi")
        with page.expect_file_chooser() as fc_json:
            page.get_by_role("button", name="Nhập JSON").click()
        fc_json.value.set_files(str(exported_json))
        reconnect = page.locator("section.dataset-reconnect")
        expect(reconnect).to_be_visible(timeout=15000)
        expect(reconnect).to_contain_text("label_col")

        def _custom_rf_project():
            items = page.evaluate("async () => (await fetch('/api/v1/projects')).json()")
            return next(p for p in items if p["project"]["name"] == "Local Custom RF")

        # 4a. Upload new CSV missing `label_col` (has `target`) -> must NOT auto-switch target or save.
        missing_target_csv = (
            "f1,f2,f3,another,target\n"
            + "\n".join(f"{i},{i * 2},{i % 5},{'X' if i % 2 == 0 else 'Y'},{'C0' if i % 3 == 0 else 'C1' if i % 3 == 1 else 'C2'}" for i in range(40))
            + "\n"
        ).encode("utf-8")
        for entry in (
            page.locator(".dataset-card").get_by_role("button", name="Nhập CSV", exact=True),
            reconnect.get_by_role("button", name="Tải tệp CSV nguồn mới"),
        ):
            with page.expect_file_chooser() as fc_bad:
                entry.click()
            fc_bad.value.set_files({"name": "missing_label.csv", "mimeType": "text/csv", "buffer": missing_target_csv})
            expect(reconnect.locator(".reconnect-preview")).to_be_visible(timeout=20000)
            expect(reconnect.locator(".reconnect-preview")).to_contain_text('Tệp này chưa có cột nhãn "label_col"')
            expect(reconnect.get_by_role("button", name="Xác nhận gắn vào dự án")).to_be_disabled()
            reconnect.get_by_role("button", name="Hủy").click()
            expect(reconnect.locator(".reconnect-preview")).to_have_count(0)
            unchanged = _custom_rf_project()
            assert unchanged["revision"] == 1, unchanged
            assert unchanged["project"]["data"]["dataset_id"] == "unavailable"
            assert unchanged["project"]["data"]["target"] == "label_col"
            assert unchanged["project"]["classes"] == 2
            assert unchanged["project"]["data"]["features"] == ["f1", "f3"]

        # Choosing that uploaded CSV in the general dataset selector also needs confirmation.
        candidate = reconnect.get_by_role("combobox", name="Chọn bộ dữ liệu để gắn lại").input_value()
        source_selector = page.locator('.dataset-card select[aria-label="Dataset"]')
        source_selector.select_option(candidate)
        expect(reconnect.locator(".reconnect-preview")).to_contain_text('Tệp này chưa có cột nhãn "label_col"', timeout=20000)
        reconnect.get_by_role("button", name="Hủy").click()
        assert _custom_rf_project() == unchanged

        # 4b. Upload CSV with BOTH `label_col` (2 classes) and `target` (3 classes) -> preview first, cancel keeps rev 1, confirm saves classes=2!
        two_vs_three_csv = (
            "f1,f2,f3,label_col,target\n"
            + "\n".join(f"{i},{i * 2},{i % 5},{'A' if i % 2 == 0 else 'B'},{'C0' if i % 3 == 0 else 'C1' if i % 3 == 1 else 'C2'}" for i in range(42))
            + "\n"
        ).encode("utf-8")
        with page.expect_file_chooser() as fc_ok:
            reconnect.get_by_role("button", name="Tải tệp CSV nguồn mới").click()
        fc_ok.value.set_files({"name": "two_class_label_col.csv", "mimeType": "text/csv", "buffer": two_vs_three_csv})
        expect(reconnect.locator(".reconnect-preview")).to_be_visible(timeout=20000)
        expect(reconnect.locator(".reconnect-preview")).to_contain_text("2 lớp")
        expect(reconnect.get_by_role("button", name="Xác nhận gắn vào dự án")).to_be_enabled(timeout=20000)
        # Cancel must leave the project completely untouched (still revision 1).
        reconnect.get_by_role("button", name="Hủy").click()
        expect(reconnect.locator(".reconnect-preview")).to_have_count(0)
        still_unchanged = _custom_rf_project()
        assert still_unchanged["revision"] == 1, still_unchanged
        assert still_unchanged["project"]["data"]["dataset_id"] == "unavailable"

        # Now inspect & confirm -> saves revision 2 with target="label_col", classes=2 (NOT 3), features=["f1", "f3"].
        reconnect.get_by_role("button", name="Kiểm tra & gắn dữ liệu").click()
        expect(
            reconnect.get_by_role("button", name="Xác nhận gắn vào dự án")
        ).to_be_enabled(timeout=20000)
        reconnect.get_by_role("button", name="Xác nhận gắn vào dự án").click()
        expect(reconnect).to_be_hidden()
        expect(page.locator(".project-bar .saved")).to_contain_text(
            "Đã lưu", timeout=15000
        )
        attached = _custom_rf_project()
        assert attached["revision"] == 2, attached
        assert attached["project"]["data"]["target"] == "label_col", attached
        assert attached["project"]["classes"] == 2, attached
        assert attached["project"]["data"]["features"] == ["f1", "f3"], attached

        # 5. Account draft recovery on transient save failure & reload (#96)
        allow_mock_503 = True
        blocked = True

        def fail_save(route):
            if blocked and route.request.method == "PUT":
                route.fulfill(
                    status=503,
                    content_type="application/json",
                    body=json.dumps({"code": "OFFLINE_TEST", "detail": "Temporary error"}),
                )
            else:
                route.continue_()

        page.route("**/api/v1/projects/*", fail_save)
        page.get_by_role("button", name="Đổi tên dự án").click()
        page.locator("#project-name").fill("Draft Recovered RF")
        page.locator("#project-name").press("Enter")
        expect(page.locator(".save-conflict.local-draft")).to_be_visible(timeout=15000)
        blocked = False
        page.unroute("**/api/v1/projects/*")
        allow_mock_503 = False
        page.reload()
        recovery = page.get_by_role("dialog", name="Khôi phục bản nháp")
        expect(recovery).to_be_visible(timeout=15000)
        expect(recovery).to_contain_text("Draft Recovered RF")
        recovery.get_by_role("button", name="Lưu vào dự án").click()
        expect(recovery).to_be_hidden(timeout=15000)
        expect(page.locator(".project-bar")).to_contain_text("Draft Recovered RF")

        # 6. Edit another unsaved draft then sign out -> Account B must NEVER see A's draft or data (#96)
        page.get_by_label("Seed chia dữ liệu").fill("123")
        expect(page.locator(".project-bar .saved")).to_contain_text("Chưa lưu")
        assert len(_account_drafts(page)) == 1
        sign_out(page)
        assert not _account_drafts(page)
        register(page, "bob.web1", "web1-pass-2")
        expect(page.get_by_role("dialog", name="Khôi phục bản nháp")).to_have_count(0)
        expect(page.locator("body")).not_to_contain_text("Draft Recovered RF")
        expect(page.locator("body")).not_to_contain_text("scores_a")
        expect(page.locator("body")).not_to_contain_text("Local Custom RF")
        bob_lib = page.locator("details.dataset-library")
        bob_lib.locator("summary").click()
        expect(bob_lib).not_to_contain_text("scores_a")
        expect(bob_lib).not_to_contain_text("LocalOnly")
        page.goto("about:blank")

    context.close()
    assert not errors, errors
    print("PASS #93-#96 browser E2E (Welcome guide, DatasetLibrary, DatasetReconnect, Experiments, A4 report, BatchPredict, isolated account drafts)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python",
        default=os.path.abspath(
            Path(__file__).resolve().parents[2] / ".venv" / "Scripts" / "python.exe"
        )
        if os.name == "nt"
        else os.path.abspath(
            Path(__file__).resolve().parents[2] / ".venv" / "bin" / "python"
        ),
        help="Python with neurostudio[engine] installed",
    )
    browser_options(parser)
    args = parser.parse_args()
    with (
        TemporaryDirectory(prefix="neurostudio-web1-") as directory,
        sync_playwright() as pw,
    ):
        browser = launch_browser(pw, args)
        try:
            run_suite(browser, os.path.abspath(args.python), Path(directory) / "data")
            for scenario in ("expiry", "unauthorized", "login"):
                _session_boundaries(browser, os.path.abspath(args.python), Path(directory) / scenario, scenario)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
