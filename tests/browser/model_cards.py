"""Compare real Iris runs, download both Model Card formats and print an A4 report."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from local_tabular_e2e import _start_and_wait_run
from web_journey import (
    DESKTOP,
    SMALL,
    browser_options,
    fits,
    free_port,
    launch_browser,
    nav,
    register,
    studio,
)


def check(browser, python, root, local):
    with studio(python, root, free_port(), local=local) as url:
        context = browser.new_context(viewport=DESKTOP, accept_downloads=True)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        try:
            page.goto(url)
            if not local:
                register(page, "card.user", "example-card-pass")
            page.locator(".demo-card").first.click()
            nav(page, "Huấn luyện")
            for _ in range(2):
                _start_and_wait_run(page)
            nav(page, "Đánh giá")
            panel = page.locator(".multi-run")
            panel.locator("summary").click()
            checks = panel.get_by_role("checkbox")
            expect(checks).to_have_count(2)
            panel.get_by_label("Trạng thái lượt").select_option("COMPLETED")
            panel.get_by_label("Lọc theo chỉ số").select_option("accuracy")
            for size in (DESKTOP, SMALL):
                page.set_viewport_size(size)
                checks.first.check()
                checks.last.check()
                panel.get_by_role("button", name="Đối chiếu").click()
                expect(panel.locator("tbody")).to_contain_text(
                    "Accuracy", timeout=15000
                )
                expect(panel.locator(".recharts-line")).to_have_count(2)
                fits(page)
                with page.expect_download() as report:
                    panel.get_by_role("button", name="Tải báo cáo so sánh A4").click()
                html = report.value.path().read_text(encoding="utf-8")
                assert "@page{size:A4" in html and html.count("<article>") == 2
                for label, ext in (("Markdown", "md"), ("JSON", "json")):
                    with page.expect_download() as download:
                        page.get_by_role("link", name="Model Card · " + label).click()
                    assert download.value.suggested_filename == "model-card." + ext
                    value = download.value.path().read_text(encoding="utf-8")
                    if ext == "json":
                        card = json.loads(value)
                        assert (
                            len(card["dataset"]["sha256"]) == 64
                            and card["split"]["hash_matches"]
                        )
                    else:
                        assert "Giới hạn" in value and "SHA-256" in value
                panel.get_by_role("button", name="Bỏ chọn tất cả").click()
            assert not errors, errors
        finally:
            context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        try:
            for mode in ("local", "account"):
                check(browser, args.python, Path(tmp) / mode, mode == "local")
                print("PASS #114", mode, "1440px / 320px")
        finally:
            browser.close()
