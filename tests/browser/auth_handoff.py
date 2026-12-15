"""Check #24 and #30 at the browser boundary on an installed wheel."""

import argparse
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from web_journey import browser_options, launch_browser
from web_journey import (
    DESKTOP,
    PHONE,
    capture,
    free_port,
    studio,
    submit,
    verify_assets,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True, type=Path)
    browser_options(parser)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with (
        TemporaryDirectory() as folder,
        studio(str(args.python.absolute()), Path(folder) / "data", free_port()) as url,
        sync_playwright() as pw,
    ):
        verify_assets(url)
        browser = launch_browser(pw, args)
        page = browser.new_page(viewport=DESKTOP)
        # Simulate a slow client that ignores abort. Hold the real confirmation
        # separately so a successful registration cannot bypass /me.
        page.add_init_script("""(() => {
            const send = window.fetch.bind(window);
            const state = window.testFlow = {writes: 0, reads: 0};
            window.fetch = async (url, options) => {
              if (url.endsWith('/auth/login')) {
                state.writes++;
                state.signal = options.signal;
                await new Promise(resolve => state.finish = resolve);
                return Response.json({
                  user:{id:'stale',username:'old',display_name:'Old',email:'old@example.org',created_at:1},
                  access_token:'mock', token_type:'bearer', expires_at:2000000000
                });
              }
              if (url.endsWith('/auth/me')) {
                state.reads++;
                await new Promise(resolve => state.confirm = resolve);
              }
              return send(url, options);
            };
        })()""")
        page.goto(url)
        expect(page.locator('[name="identifier"]')).to_be_visible()
        capture(page, args.screenshots, "login-desktop")
        page.locator('[name="identifier"]').fill("old")
        password = secrets.token_urlsafe(20)
        page.locator('[name="password"]').fill(password)
        page.locator(".auth-form").evaluate(
            "(form) => {form.requestSubmit(); form.requestSubmit()}"
        )
        expect(page.locator(".auth-submit")).to_be_disabled()
        assert page.evaluate("testFlow.writes") == 1
        page.get_by_role("tab").last.click()
        assert page.evaluate("testFlow.signal.aborted")
        page.evaluate("testFlow.finish()")
        page.set_viewport_size(PHONE)
        capture(page, args.screenshots, "register-mobile")
        assert page.evaluate("testFlow.reads") == 0
        for key, value in dict(
            username="new.user",
            email="new@example.org",
            display_name="Minh Anh",
            password=password,
            confirmPassword=password,
        ).items():
            page.locator(f'[name="{key}"]').fill(value)
        submit(page, "auth/register", 201)
        page.wait_for_function("typeof testFlow.confirm === 'function'")
        expect(page.locator(".app")).to_have_count(0)
        expect(page.get_by_role("tab").first).to_be_disabled()
        page.evaluate("testFlow.confirm()")
        expect(page.locator(".home")).to_be_visible()
        assert page.evaluate("testFlow.reads") == 1
        browser.close()
        print("PASS duplicate submit, stale login, real registration and /me gate")


if __name__ == "__main__":
    main()
