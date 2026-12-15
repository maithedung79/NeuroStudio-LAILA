"""Installed LAILA web application with TLS, a loopback SMTP inbox and real SQLite."""

import argparse
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from https_studio import broker_offline, https_studio
from web_journey import browser_options, launch_browser
from web_journey import DESKTOP, PHONE, SMALL, capture, fits, login, nav, submit


def visit_link(page, inbox, origin, purpose, recipient):
    page.goto(inbox.link(origin, purpose, recipient))
    expect(page.locator(".email-flow")).to_be_visible()
    expect(page).to_have_url(origin + "/")
    assert page.evaluate("!location.hash && !location.search")


def exercise(page, origin, inbox, screenshots, production_folder=None):
    name, email = "minh.anh", "minh.anh@example.org"
    original = secrets.token_urlsafe(18)
    password = secrets.token_urlsafe(18)
    page.goto(origin)
    expect(page.locator(".forgot-link")).to_be_visible()
    capture(page, screenshots, "login-email-desktop")
    page.set_viewport_size(PHONE)
    page.locator(".appearance-switch button").nth(1).click()
    capture(page, screenshots, "login-email-mobile")
    page.locator(".appearance-switch button").first.click()
    page.get_by_role("tab").last.click()
    for field, value in {
        "username": name,
        "email": email,
        "display_name": "Minh Anh",
        "password": original,
        "confirmPassword": original,
    }.items():
        page.locator(f'[name="{field}"]').fill(value)
    submit(page, "auth/register", 201)
    expect(page.locator(".email-flow")).to_contain_text(email)
    expect(page.locator(".app")).to_have_count(0)
    capture(page, screenshots, "verification-mobile")
    visit_link(page, inbox, origin, "verify", email)
    page.locator("#recovery_current").fill(original)
    submit(page, "auth/verify-email", 200)
    expect(page.locator(".welcome-notice")).to_contain_text("Đã xác minh")
    print("PASS registration, encrypted mail and explicit email verification")

    page.locator(".forgot-link").click()
    page.locator("#recovery_email").fill(email)
    submit(page, "auth/forgot-password", 202)
    expect(page.locator(".email-flow [role=status]")).to_be_visible()
    visit_link(page, inbox, origin, "reset", email)
    page.set_viewport_size(SMALL)
    fits(page)
    page.set_viewport_size(DESKTOP)
    capture(page, screenshots, "reset-desktop")
    page.locator("#recovery_new").fill(password)
    page.locator("#recovery_repeat").fill("different")
    page.locator(".auth-submit").click()
    expect(page.locator("#recovery_repeat")).to_be_focused()
    page.locator("#recovery_repeat").fill(password)
    submit(page, "auth/reset-password", 200)
    expect(page.locator(".welcome-notice")).to_contain_text("Đã đổi mật khẩu")
    login(page, email, password)
    cookies = [
        c
        for c in page.context.cookies()
        if c["name"] in {"neuro_session", "neuro_auth"}
    ]
    assert len(cookies) == 2 and all(
        c["secure"] and c["httpOnly"] and c["sameSite"] == "Strict" for c in cookies
    )
    print("PASS reset, confirmation validation, session cookies and new password")
    page.locator(".demo-card").first.click()
    expect(page.locator(".studio")).to_be_visible()
    nav(page, "Huấn luyện")
    start = page.get_by_role("button", name="Bắt đầu huấn luyện").first
    if production_folder:
        with broker_offline(production_folder):
            notice = page.locator(".worker-offline")
            expect(notice).to_contain_text("Dịch vụ CPU tạm dừng")
            expect(start).to_be_disabled()
            page.locator(".language-toggle").click()
            expect(notice).to_contain_text("CPU service offline")
            page.set_viewport_size(SMALL)
            fits(page)
            page.set_viewport_size(PHONE)
            capture(page, screenshots, "cpu-offline-mobile")
            page.locator(".language-toggle").click()
            page.set_viewport_size(DESKTOP)
        expect(notice).to_have_count(0)
        expect(start).to_be_enabled()
        print("PASS broker disconnect, VI/EN at 320/390px and automatic recovery")
    start.click()
    expect(page.locator(".run-status .pill")).to_have_text("Hoàn tất", timeout=90000)
    nav(page, "Dự án của tôi")
    page.locator(".library-actions button").first.click()
    expect(page.locator(".studio")).to_be_visible()
    nav(page, "Dự án của tôi")
    page.locator(".library-actions .danger").first.click()
    page.locator(".destructive").click()
    expect(page.locator(".open-project")).to_have_count(1)
    page.locator(".top-actions .avatar").click()
    expect(page.locator(".verified-email")).to_be_visible()
    storage = page.locator(".storage-panel")
    expect(storage.locator("progress")).to_be_visible()
    assert float(storage.locator("progress").get_attribute("value")) > 0
    capture(page, screenshots, "account-desktop")
    page.set_viewport_size(SMALL)
    fits(page)
    page.set_viewport_size(PHONE)
    storage.scroll_into_view_if_needed()
    capture(page, screenshots, "storage-mobile")
    for text in ["Dọn thùng rác", "Xóa lịch sử chạy"]:
        button = storage.locator(".cleanup-button").filter(has_text=text)
        expect(button).to_be_enabled()
        button.click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        fits(page)
        dialog.get_by_role("button", name="Hủy").click()
        expect(button).to_be_enabled()
        button.click()
        dialog.locator(".destructive").click()
        expect(button).to_be_disabled()
        expect(storage.locator("[role=status]")).to_contain_text("Đã dọn")
    nav(page, "Dự án của tôi")
    expect(page.locator(".open-project")).to_have_count(1)
    print(
        "PASS real Iris training, usage meter, cleanup confirmation, preserved copy at phone width"
    )

    settings = page.locator(".session-controls")
    page.locator(".top-actions .avatar").click()
    settings.get_by_role("button", name="Đổi email").click()
    updated = "minh.anh.new@example.org"
    dialog = page.get_by_role("dialog")
    dialog.locator("#next_email").fill(updated)
    dialog.locator("#account_current").fill(password)
    dialog.locator("[type=submit]").click()
    expect(settings.locator("[role=status]")).to_contain_text(updated)
    expect(page.locator(".identity")).to_contain_text(email)
    visit_link(page, inbox, origin, "change", updated)
    submit(page, "auth/confirm-email", 200)
    expect(page.locator(".welcome-notice")).to_contain_text("Đã xác minh")
    login(page, updated, password)
    expect(page.locator(".open-project")).to_have_count(1)
    page.locator(".top-actions .avatar").click()
    settings.get_by_role("button", name="Kết thúc mọi phiên").click()
    dialog.locator("#account_current").fill(password)
    dialog.locator("[type=submit]").click()
    expect(page.locator(".welcome-notice")).to_contain_text("mọi thiết bị")
    login(page, updated, password)
    page.locator(".top-actions .avatar").click()
    settings.locator(".close-account").click()
    fits(page)
    dialog.locator("#account_current").fill(password)
    dialog.locator("#close_username").fill("wrong")
    dialog.locator("[type=submit]").click()
    expect(dialog.locator("[role=alert]")).to_be_visible()
    dialog.locator("#close_username").fill(name)
    dialog.locator("[type=submit]").click()
    expect(page.locator(".welcome-notice")).to_contain_text("Đã đóng")
    expect(page.locator(".app")).to_have_count(0)
    print(
        "PASS verified address change, all-device logout and deliberate account closure"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True)
    parser.add_argument("--nginx", default="nginx")
    browser_options(parser)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--smtp", default="starttls", choices=["starttls", "ssl"])
    parser.add_argument("--production", action="store_true")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    errors = []
    with TemporaryDirectory(prefix="laila-mail-") as temp, sync_playwright() as pw:
        with https_studio(
            Path(temp),
            args.python,
            args.nginx,
            mode=args.smtp,
            worker_socket=os.environ.get("NEUROSTUDIO_TEST_BROKER"),
            production=args.production,
        ) as (origin, inbox, _):
            browser = launch_browser(pw, args)
            try:
                page = browser.new_page(ignore_https_errors=True, viewport=DESKTOP)
                page.set_default_timeout(12000)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on(
                    "response",
                    lambda r: errors.append((r.status, r.url.split("?")[0]))
                    if r.status >= 500
                    else None,
                )
                exercise(
                    page,
                    origin,
                    inbox,
                    args.screenshots,
                    Path(temp) if args.production else None,
                )
                assert not errors, errors
                assert not any(
                    code in (Path(temp) / "web.log").read_text()
                    for code in ["#reset=", "#verify=", "#change="]
                )
                print(
                    "PASS no uncaught browser errors, HTTP 5xx or logged link fragments"
                )
            except Exception:
                if args.screenshots:
                    page.screenshot(path=args.screenshots / "lifecycle-debug.png")
                print("Application errors", errors)
                raise
            finally:
                browser.close()


if __name__ == "__main__":
    main()
