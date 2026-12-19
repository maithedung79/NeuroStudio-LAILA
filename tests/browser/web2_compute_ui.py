"""Browser check for TaskManager compute quota, queue turn position, and AccountSettings compute meter (#97)."""

from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from local_api import reconcile_jobs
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
        env["NEUROSTUDIO_CPU_SECONDS_DAILY"] = "120"
        env["NEUROSTUDIO_CPU_WINDOW_SECONDS"] = "3600"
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
            env=env,
        )
        try:
            deadline = time.monotonic() + 40
            while True:
                if server.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Could not start compute UI test server")
                try:
                    with urlopen(url, timeout=2):
                        break
                except URLError:
                    time.sleep(0.1)

            browser = launch_browser(pw, args)
            page = browser.new_page(viewport=DESKTOP)
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(url)
            register(page, "computeu", secrets.token_urlsafe(18))

            nav(page, "Quản lý tác vụ")
            compute_card = page.locator(".task-manager .compute-summary")
            expect(compute_card).to_be_visible(timeout=10000)
            expect(compute_card).to_contain_text("Hạn mức CPU")
            expect(compute_card).to_contain_text("2 phút")

            status = page.evaluate(
                """async () => {
                  const api = '/api/v1/';
                  const {token} = await (await fetch(api + 'session')).json();
                  const {user} = await (await fetch(api + 'auth/me')).json();
                  const res = await fetch(api + 'explain', {
                    method: 'POST',
                    headers: {'X-NeuroStudio': token, 'X-Neuro-Account': user.id},
                  });
                  return res.status;
                }"""
            )
            assert status == 200
            # This raw fetch bypasses StudioApi's job-submitted event. The idle
            # poll is 10s, exactly the assertion's timeout; explicitly reconcile
            # both reads just as the application does after its own mutations.
            queued = reconcile_jobs(page)
            assert len(queued) == 1 and queued[0]["state"] == "QUEUED", queued
            expect(page.locator(".task-manager .queue-turn")).to_have_text(
                "Vị trí lượt chờ: #1", timeout=10000
            )
            expect(page.locator(".task-manager .queue-summary")).to_contain_text("1 / 3")
            fits(page)

            page.locator("header button.avatar").click()
            storage_compute = page.locator(".storage-panel .compute-quota-block")
            expect(storage_compute).to_be_visible(timeout=10000)
            expect(storage_compute).to_contain_text("Thời gian CPU chu kỳ")
            fits(page)

            # Switch to English & narrow 320px viewport.
            page.locator(".language-toggle").click()
            expect(storage_compute).to_contain_text("CPU compute time")
            page.set_viewport_size(SMALL)
            fits(page)

            nav(page, "Task manager")
            expect(compute_card).to_contain_text("CPU quota")
            expect(compute_card).to_contain_text("2 min")
            expect(page.locator(".task-manager .queue-turn")).to_have_text(
                "Queue turn: #1", timeout=10000
            )
            fits(page)

            assert not errors, f"Unexpected page errors: {errors}"
            browser.close()
            print("PASS #97 browser UI (TaskManager queue turn & compute quota, AccountSettings meter, VI/EN, 1440px/320px)")
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
