"""Run #141 against an installed wheel; receipt contents never leave the browser."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from local_a11y_and_help import check_upgrade_guide, check_upgrade_status_states
from web_journey import DESKTOP, browser_options, free_port, launch_browser, studio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--receipt", type=Path, help="Optional genuine CLI receipt from the same acceptance run")
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="laila-guide-", ignore_cleanup_errors=True) as folder:
        tmp = Path(folder)
        with studio(str(args.python.absolute()), tmp / "Kho mẫu", free_port(), local=True) as url:
            with sync_playwright() as pw:
                browser = launch_browser(pw, args)
                try:
                    context = browser.new_context(viewport=DESKTOP, accept_downloads=True)
                    # Isolate this browser context, without changing the machine's
                    # network or antivirus. Some Windows AVs inject their own calls.
                    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url + "/") else route.abort())
                    context.add_init_script("localStorage.setItem('neurostudio-language', 'en')")
                    page = context.new_page()
                    errors = []
                    external = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.on("request", lambda request: external.append(request.url) if not request.url.startswith(url) else None)
                    page.goto(url)
                    expect(page.get_by_role("heading", name="Your machine learning projects")).to_be_visible(timeout=30000)
                    try:
                        check_upgrade_guide(page, url, args.screenshots or tmp / "screenshots")
                        check_upgrade_status_states(page, url)
                        if args.receipt:
                            receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
                            assert receipt["status"] == "verified"
                            guide = page.locator(".upgrade-guide")
                            guide.locator("input[type=file]").set_input_files(str(args.receipt))
                            expect(guide.locator(".upgrade-comparison")).to_contain_text("Build ID: Matches")
                            # The guide fixture deliberately uses a different workspace from CLI apply.
                            expect(guide.locator(".upgrade-comparison")).to_contain_text("Copied workspace location: Different")
                            print("PASS genuine CLI receipt: same build, different workspace explicitly detected")
                    except Exception:
                        print("Headings:", page.locator("h1,h2").all_text_contents(), "Errors:", errors)
                        raise
                    assert not errors, errors
                    unexpected = [value for value in external if not (urlsplit(value).hostname or "").endswith(".kaspersky-labs.com")]
                    assert not unexpected, unexpected
                    print(f"PASS #141 {args.browser}: VI/EN, 1440/320px, 3 themes, receipts, clipboard fallback, offline text, no API mutations; external requests blocked")
                    print(f"Environment-injected antivirus requests blocked: {len(external)}")
                finally:
                    browser.close()


if __name__ == "__main__":
    main()
