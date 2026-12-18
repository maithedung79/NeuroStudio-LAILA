"""Measure the installed local wheel against fresh, disposable workspaces (#132)."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

from playwright.sync_api import expect, sync_playwright
from local_api import LocalApi, intercepted
from local_import import VALID_CSV, _upload_via_button
from local_run_history_200 import _inject_inference_jobs
from performance_stats import Traffic, summary
from web_journey import DESKTOP, browser_options, free_port, nav, studio


def elapsed(start):
    return round((time.perf_counter() - start) * 1000, 2)


@contextmanager
def session(browser, python, root):
    port = free_port()
    with browser.new_context(viewport=DESKTOP, locale="vi-VN") as context:
        page = context.new_page()
        page.set_default_timeout(20000)
        start = time.perf_counter()
        with studio(python, root, port, local=True) as url:
            api = LocalApi(page, url)
            ready = elapsed(start)
            errors = []
            page.on("pageerror", lambda _: errors.append(True))
            try:
                yield page, url, api, ready
                assert not errors, "browser error"
            finally:
                page.close()


def prepare(browser, python, root):
    with session(browser, python, root) as (_, _, api, _):
        template = api.get("templates").json()["iris"]
        for i in range(50):
            project = api.write(
                "projects", data={**template, "name": f"Benchmark {i:02}"}
            )
        runs = [api.train(project) for _ in range(6)]
        assert len({r["manifest"]["split_hash"] for r in runs}) == 1
        assert len({r["manifest"]["dataset_hash"] for r in runs}) == 1
        created = max(r["created"] for r in runs)
    assert template["training"]["seed"] == 42
    _inject_inference_jobs(root, 494, created)
    return runs[-1]["id"]


def compare(page, count, times):
    panel = page.locator(".multi-run")
    checks = panel.get_by_role("checkbox")
    expect(checks).to_have_count(6, timeout=15000)
    for i in range(count):
        checks.nth(i).check()
    start = time.perf_counter()
    panel.get_by_role("button", name="Đối chiếu").click()
    expect(panel.locator("tbody")).to_contain_text("Accuracy", timeout=15000)
    times[f"table_{count}"] = elapsed(start)
    expect(panel.locator(".recharts-line")).to_have_count(count)
    times[f"chart_{count}"] = elapsed(start)
    panel.get_by_role("button", name="Bỏ chọn tất cả").click()


def window(page, seconds):
    counter = Traffic()
    events = {
        "request": counter.start,
        "requestfinished": counter.finish,
        "requestfailed": counter.finish,
    }
    for event, handler in events.items():
        page.on(event, handler)
    try:
        page.wait_for_timeout(seconds * 1000)
        return counter.result()
    finally:
        for event, handler in events.items():
            page.remove_listener(event, handler)


def idle(page, seconds):
    assert not page.evaluate("document.hidden")
    page.wait_for_timeout(2000)
    data = {"seconds": seconds, "visible": window(page, seconds)}
    other = page.context.new_page()
    other.bring_to_front()
    page.wait_for_timeout(300)
    if page.evaluate("document.hidden"):
        data["hidden"] = window(page, seconds)
        assert page.evaluate("document.hidden")
    else:
        data["hidden"] = None
    page.bring_to_front()
    assert not page.evaluate("document.hidden")
    data["return"] = window(page, 3)
    other.close()
    return data


def native_idle(pw, args, url, home, run):
    # Playwright forces tabs into focus. Use a disposable Chromium default
    # context without emulation so timers see a real visibility transition.
    profile = home / "browser"
    command = [
        args.chromium or pw.chromium.executable_path,
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--remote-debugging-address=127.0.0.1",
        "--remote-debugging-port=0",
    ]
    if not args.headed:
        command.append("--headless")
    process = subprocess.Popen([*command, "about:blank"], stderr=subprocess.DEVNULL)
    try:
        active = profile / "DevToolsActivePort"
        deadline = time.monotonic() + 15
        while not active.exists() or not active.stat().st_size:
            if process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("Disposable Chromium did not start")
            time.sleep(0.05)
        port = int(active.read_text().splitlines()[0])
        browser = pw.chromium.connect_over_cdp(
            f"http://127.0.0.1:{port}", no_defaults=True, timeout=15000
        )
        page = browser.contexts[0].new_page()
        page.set_viewport_size(DESKTOP)
        page.goto(url)
        page.locator(".open-project").filter(has_text="Benchmark 49").click()
        nav(page, "Huấn luyện")
        expect(page.locator(".run-status")).to_contain_text(run[:8], timeout=15000)
        result = idle(page, args.idle_seconds)
        assert result["hidden"] is not None, "Browser did not hide the measured tab"
        browser.close()
        return result
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def faults(page, url, run):
    held = []
    page.route("**/api/v1/curriculum", lambda r: held.append(r))
    details = []
    page.route("**/api/v1/runs/" + run, lambda r: details.append(r), times=1)
    page.goto(url, wait_until="domcontentloaded")
    route = intercepted(page, held)
    page.wait_for_timeout(3000)
    before = page.locator(".open-project").first.is_visible()
    route.continue_()
    detail = intercepted(page, details)
    page.wait_for_timeout(1700)
    detail.continue_()
    page.locator(".open-project").first.click()
    nav(page, "Đánh giá")
    panel = page.locator(".multi-run")
    panel.locator("summary").click()
    checks = panel.get_by_role("checkbox")
    expect(checks).to_have_count(6)
    for i in range(6):
        checks.nth(i).check()
    page.route(
        "**/api/v1/runs/*/events", lambda r: r.fulfill(status=500, body="{}"), times=1
    )
    with page.expect_response(lambda r: r.status == 500 and r.url.endswith("/events")):
        panel.get_by_role("button", name="Đối chiếu").click()
    failure = panel.locator(".comparison-status").get_by_role("button", name="Thử lại")
    expect(failure.or_(panel.get_by_role("alert")).first).to_be_visible()
    return {
        "projects_before_curriculum": before,
        "events_500_detected": True,
        "delayed_detail_ms": 1700,
    }


def sample(page, url, api, ready, run, csv):
    projects = api.get("projects").json()
    total = api.get("runs/history?limit=1").json()["total"]
    assert (len(projects), total) == ((50, 500) if run else (0, 0))
    if run:
        assert run not in {r["id"] for r in api.get("runs").json()}
    traffic = Traffic()
    page.on("request", traffic.start)
    page.on("requestfinished", traffic.finish)
    page.on("requestfailed", traffic.finish)
    times = {"launcher": ready}
    start = time.perf_counter()
    page.goto(url, wait_until="domcontentloaded")
    button = (
        page.locator(".open-project").first if run else page.locator(".demo-card").first
    )
    button.click(trial=True)
    times["home"] = elapsed(start)
    if run:
        page.locator(".project-search input").fill("Benchmark 48")
        page.locator(".open-project").filter(has_text="Benchmark 48").click()
        expect(page.locator(".project-trigger")).to_contain_text("Benchmark 48")
        nav(page, "Dự án của tôi")
        page.locator(".project-search input").fill("Benchmark 49")
        start = time.perf_counter()
        page.locator(".open-project").filter(has_text="Benchmark 49").click()
        nav(page, "Huấn luyện")
        expect(page.locator(".project-trigger")).to_contain_text("Benchmark 49")
        expect(page.locator(".run-status")).to_contain_text(run[:8], timeout=15000)
        times["switch"] = elapsed(start)
        nav(page, "Đánh giá")
        page.locator(".multi-run summary").click()
        for n in (2, 6):
            compare(page, n, times)
    else:
        start = time.perf_counter()
        _upload_via_button(page, "Nhập CSV", csv)
        expect(page.get_by_label("Cột nhãn (target)", exact=True)).to_have_value(
            "target", timeout=30000
        )
        expect(page.locator(".stats").first).to_contain_text("120")
        times["csv"] = elapsed(start)
        nav(page, "Huấn luyện")
        start = time.perf_counter()
        page.get_by_role("button", name="Bắt đầu huấn luyện").click()
        confirm = page.get_by_role("button", name="Xác nhận và huấn luyện")
        score = page.locator(".stat").filter(has_text="VAL ACCURACY").locator("strong")
        expect(confirm.or_(score.filter(has_text=re.compile(r"\d+.*%"))).first).to_be_visible(timeout=60000)
        if confirm.is_visible():
            confirm.click(timeout=60000)
        expect(score).to_have_text(re.compile(r"\d+.*%"), timeout=60000)
        times["metric"] = elapsed(start)
        expect(page.locator(".run-status .pill")).to_have_text("Hoàn tất")
    return dict(ms=times, traffic=traffic.result(), projects=len(projects), jobs=total)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--scenario", choices=["empty", "large", "all"], default="all")
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--idle-seconds", type=int, default=30)
    parser.add_argument("--headed", action="store_true")
    browser_options(parser)
    args = parser.parse_args()
    if min(args.repeat, args.idle_seconds) < 1 or args.report.exists():
        parser.error("Use positive counts and a new report path")
    python = str(args.python.absolute())
    report = dict(
        sha=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        os=platform.system(),
        architecture=platform.machine(),
        cores=os.cpu_count(),
        ram_bytes=int(
            subprocess.check_output(
                [
                    python,
                    "-I",
                    "-c",
                    "import psutil; print(psutil.virtual_memory().total)",
                ]
            )
        ),
        seed=42,
        browser=args.browser,
    )
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        home = Path(tmp)
        csv = home / "sample.csv"
        csv.write_text(VALID_CSV, encoding="utf-8")
        browser = getattr(pw, args.browser).launch(
            executable_path=args.chromium, headless=not args.headed
        )
        report["browser_version"] = browser.version
        for name in ("empty", "large"):
            if args.scenario not in ("all", name):
                continue
            source = home / "source"
            run = prepare(browser, python, source) if name == "large" else None
            samples = []
            for index in range(args.repeat + 1):
                root = home / f"{name}-{index}"
                if run:
                    shutil.copytree(source, root)
                with session(browser, python, root) as (page, url, api, ready):
                    status = api.get("system/status").json()
                    report.update(
                        build=status["build"]["build_id"],
                        profile=status["engine_profile"] or "wheel",
                    )
                    samples.append(sample(page, url, api, ready, run, csv))
                    print(name, index, samples[-1]["ms"], flush=True)
                    if index == args.repeat and run and args.browser != "chromium":
                        report["idle"] = idle(page, args.idle_seconds)
            warmup = samples.pop(0)
            report[name] = dict(
                first=warmup,
                samples=samples,
                summary_ms={
                    k: summary([s["ms"][k] for s in samples]) for k in warmup["ms"]
                },
            )
            if run:
                with session(browser, python, source) as (page, url, api, _):
                    if args.browser == "chromium":
                        report["idle"] = native_idle(pw, args, url, home, run)
                    report["faults"] = faults(page, url, run)
        browser.close()
    with args.report.open("x", encoding="utf-8") as out:
        json.dump(report, out, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
