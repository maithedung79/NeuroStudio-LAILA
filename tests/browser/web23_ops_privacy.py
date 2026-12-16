"""Browser verification for Privacy Policy, anonymous account diagnostics (#100), and compute meters (#97) at 1440px and 320px."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from web_journey import DESKTOP, SMALL, browser_options, fits, free_port, launch_browser, nav, register


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable)
    browser_options(parser)
    args = parser.parse_args()
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    with TemporaryDirectory() as root, sync_playwright() as pw:
        env = {k: v for k, v in os.environ.items() if not k.startswith("NEUROSTUDIO_")}
        env["NEUROSTUDIO_CPU_SECONDS_DAILY"] = "600"
        server = subprocess.Popen(
            [
                os.path.abspath(args.python),
                "-I",
                "-c",
                "import sys, uvicorn; from neurostudio.api import create_app; "
                "uvicorn.run(create_app(sys.argv[1], accounts=True, engine_python=sys.executable), "
                "host='127.0.0.1', port=int(sys.argv[2]), log_level='warning')",
                root,
                str(port),
            ],
            cwd=root,
            env=env,
        )
        try:
            deadline = time.monotonic() + 40
            while True:
                if server.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Could not start privacy test server")
                try:
                    with urlopen(f"{url}/api/v1/session", timeout=2) as resp:
                        resp.read()
                        break
                except URLError:
                    time.sleep(0.1)

            browser = launch_browser(pw, args)
            context = browser.new_context(viewport=DESKTOP, accept_downloads=True)
            page = context.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(url)

            # 1. Pre-login Welcome screen: Privacy dialog at 1440px (VI + contrast theme) and 320px (EN), Escape focus restore.
            trigger = page.locator("button.welcome-privacy-link")
            expect(trigger).to_be_visible(timeout=15000)
            trigger.click()
            dialog = page.locator("dialog.welcome-privacy-dialog")
            expect(dialog).to_be_visible()
            expect(dialog).to_contain_text("pending_removals")
            fits(page)
            page.keyboard.press("Escape")
            expect(dialog).to_be_hidden()
            focused_cls = page.evaluate("() => document.activeElement?.className || ''")
            assert "welcome-privacy-link" in focused_cls, focused_cls

            # Test EN + high-contrast + 320px narrow mobile on Welcome.
            page.locator("button.locale-switch").click()
            expect(trigger).to_have_text("Privacy & data policy")
            page.set_viewport_size(SMALL)
            trigger.click()
            expect(dialog).to_be_visible()
            expect(dialog).to_contain_text("Privacy & data policy")
            expect(dialog).to_contain_text("free enough space before saving a new project version")
            fits(page)
            dialog.get_by_role("button", name="Close", exact=True).click()
            expect(dialog).to_be_hidden()
            page.locator(".appearance-switch button").nth(2).click()
            assert page.evaluate("() => document.documentElement.dataset.theme") == "contrast"
            fits(page)

            # Switch back to VI + desktop and register.
            page.set_viewport_size(DESKTOP)
            page.locator("button.locale-switch").click()
            register(page, "privuser", secrets.token_urlsafe(18))

            # 2. Signed-in Privacy & data policy page via sidebar, plus UserGuide safe bug report card.
            nav(page, "Quyền riêng tư")
            expect(page.get_by_role("heading", name="Quyền riêng tư & Chính sách dữ liệu")).to_be_visible()
            expect(page.locator(".privacy-policy")).to_contain_text("close-account")
            expect(page.locator(".privacy-policy")).to_contain_text("cần giải phóng đủ chỗ trước khi lưu phiên bản mới")
            fits(page)

            page.get_by_role("button", name="Mở Tài khoản của tôi").click()
            expect(page.locator(".privacy-diagnostics")).to_be_visible(timeout=10000)
            expect(page.locator(".storage-panel .compute-quota-block")).to_be_visible()
            fits(page)

            # Download anonymous diagnostics JSON via AccountSettings button and verify redaction.
            with page.expect_download() as dl:
                page.locator(".privacy-diagnostics").get_by_role(
                    "button", name="Tải JSON chẩn đoán ẩn danh"
                ).click()
            expect(page.locator(".privacy-diagnostics [role='status']")).to_contain_text("Đã tải tệp JSON")
            diag_path = dl.value.path()
            with open(diag_path, encoding="utf-8") as fh:
                diag = json.load(fh)
            assert diag["schema"] == "neurostudio-account-diagnostics-v1"
            assert diag["redacted"] is True
            diag_text = json.dumps(diag, ensure_ascii=False)
            assert "privuser" not in diag_text
            assert root not in diag_text

            # 3. Mobile 320px + EN across AccountSettings, PrivacyPage, TaskManager, and UserGuide.
            page.locator(".language-toggle").click()
            page.set_viewport_size(SMALL)
            fits(page)
            nav(page, "Task manager")
            expect(page.locator(".task-manager .compute-summary")).to_be_visible()
            fits(page)
            nav(page, "User guide")
            expect(page.get_by_role("button", name="Download anonymous diagnostics JSON")).to_be_visible()
            fits(page)
            nav(page, "Privacy & data")
            expect(page.get_by_role("heading", name="Privacy & data policy")).to_be_visible()
            fits(page)

            assert not errors, f"Uncaught page errors: {errors}"
            context.close()
            browser.close()
            print("PASS #100/#97 browser E2E (Welcome Privacy dialog, AccountSettings diagnostics download, TaskManager compute, VI/EN, contrast, 1440px/320px)")
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
