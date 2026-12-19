"""Exercise full and empty queue states with the real worker deliberately paused."""

import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from local_api import reconcile_jobs
from web_journey import browser_options, launch_browser
from web_journey import (
    DESKTOP,
    SMALL,
    PHONE,
    capture,
    fits,
    free_port,
    nav,
    register,
    verify_assets,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable)
    browser_options(parser)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=True, parents=True)
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    with TemporaryDirectory() as root, sync_playwright() as pw:
        server = subprocess.Popen(
            [
                os.path.abspath(args.python),
                "-I",
                "-c",
                "import sys, uvicorn; from neurostudio.api import create_app; "
                "uvicorn.run(create_app(sys.argv[1], accounts=True, start_worker=False), "
                "host='127.0.0.1', port=int(sys.argv[2]), log_level='warning')",
                root,
                str(port),
            ],
            cwd=root,
            env={
                k: v for k, v in os.environ.items() if not k.startswith("NEUROSTUDIO_")
            },
        )
        try:
            deadline = time.monotonic() + 40
            while True:
                if server.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Could not start the queue test server")
                try:
                    with urlopen(url, timeout=2):
                        break
                except URLError:
                    time.sleep(0.1)
            verify_assets(url)
            browser = launch_browser(pw, args)
            page = browser.new_page(viewport=DESKTOP)
            page.goto(url)
            register(page, "userdemo", secrets.token_urlsafe(18))
            nav(page, "Quản lý tác vụ")
            codes = page.evaluate("""async () => {
              const api = '/api/v1/';
              const {token} = await (await fetch(api+'session')).json();
              const {user} = await (await fetch(api+'auth/me')).json();
              const headers = {'X-NeuroStudio':token,'X-Neuro-Account':user.id};
              return Promise.all([1,2,3,4].map(async () =>
                (await fetch(api+'explain',{method:'POST',headers})).status));
            }""")
            assert sorted(codes) == [200, 200, 200, 429]
            # Raw fetch bypasses StudioApi's mutation notification. Reconcile
            # explicitly instead of racing the 10s idle poll with a 10s timeout.
            queued = reconcile_jobs(page)
            assert len(queued) == 3 and all(job["state"] == "QUEUED" for job in queued), queued
            expect(page.get_by_text("Đã đầy.")).to_be_visible(timeout=10000)
            expect(page.locator(".job-toast")).to_have_count(0)
            capture(page, args.screenshots, "queue-desktop")
            page.locator(".language-toggle").click()
            expect(page.get_by_text("Queue full.")).to_be_visible()
            for size in (SMALL, PHONE):
                page.set_viewport_size(size)
                fits(page)
                button = page.get_by_role("button", name="Cancel", exact=True).first
                expect(button).to_be_in_viewport()
                box = button.bounding_box()
                assert box and box["x"] + box["width"] <= size["width"]
            capture(page, args.screenshots, "queue-mobile")
            for free in (1, 2, 3):
                page.get_by_role("button", name="Cancel", exact=True).first.click()
                expect(
                    page.get_by_text(f"Available slots: {free}", exact=True)
                ).to_be_visible(timeout=10000)
            expect(page.get_by_text("No queued or running jobs.")).to_be_visible()
            page.get_by_label("Job filter").select_option("all")
            expect(page.locator(".task-manager tbody tr")).to_have_count(3)
            browser.close()
            print(
                "PASS account queue limit, VI/EN, 320/390px, cancellation, slot release and filters"
            )
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
