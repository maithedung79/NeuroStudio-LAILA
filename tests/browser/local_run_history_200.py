"""Browser E2E test for paginated run history beyond 200 newer jobs (#105)."""

from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

from web_journey import DESKTOP, browser_options, free_port, launch_browser, studio


def _inject_inference_jobs(data_dir: Path, count: int, base_created: float) -> None:
    db_path = data_dir / "studio.db"
    spec_json = json.dumps({"dataset": {"id": "iris"}})
    with sqlite3.connect(db_path) as db:
        for idx in range(count):
            jid = f"{idx:08x}" + "f" * 24
            db.execute(
                "INSERT INTO jobs(id,owner_id,kind,state,project_id,parent_id,spec,created,error) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    jid,
                    None,
                    "inference",
                    "COMPLETED",
                    None,
                    None,
                    spec_json,
                    base_created + 100.0 + idx,
                    None,
                ),
            )
        db.commit()


def run_history_e2e(args: argparse.Namespace) -> None:
    python = args.python
    with TemporaryDirectory(prefix="laila-history-200-", ignore_cleanup_errors=True) as tmp:
        data_dir = Path(tmp) / "workspace"
        data_dir.mkdir(parents=True, exist_ok=True)
        old_exp_id = ""
        old_train_id = ""

        # Phase 1: create and run both an exploration run (with export) and a training run.
        with sync_playwright() as p:
            browser = launch_browser(p, args)
            context = browser.new_context(viewport=DESKTOP, accept_downloads=True)
            page = context.new_page()
            try:
                with studio(python, data_dir, free_port(), local=True) as url:
                    page.goto(url)
                    # Run default Iris classification training project first.
                    page.locator(".demo-card").first.click()
                    expect(page.locator(".studio")).to_be_visible()
                    page.get_by_role("button", name="Huấn luyện").first.click()
                    page.get_by_role("button", name="Bắt đầu huấn luyện").click()
                    expect(page.locator(".run-status")).to_contain_text("Hoàn tất", timeout=60000)
                    old_train_code = page.locator(".run-status h2").inner_text().replace("Run ", "").strip()
                    assert len(old_train_code) == 8, old_train_code

                    # Run Iris KMeans (clusters=2) + PCA exploration and export its standalone ZIP.
                    page.get_by_role("button", name="Khám phá dữ liệu", exact=True).click()
                    page.get_by_label("Số cụm").fill("2")
                    page.get_by_role("button", name="Bắt đầu khám phá").click()
                    expect(page.locator("[aria-label='Số điểm theo cụm']")).to_be_visible(timeout=45000)
                    pills = page.locator("[aria-label='Số điểm theo cụm'] .pill").all_inner_texts()
                    assert len(pills) == 2 and sum(int(x.rsplit(":", 1)[1].strip()) for x in pills) == 150, pills
                    saved_first = page.locator(".task-run").filter(has_text="kmeans · PCA").first
                    old_exp_id = saved_first.locator("code").inner_text().strip()
                    assert len(old_exp_id) == 8, old_exp_id
                    page.get_by_role("button", name="Xuất Python độc lập").click()
                    expect(page.get_by_role("link", name="Tải ZIP")).to_be_visible(timeout=30000)

                    # Read full IDs from /api/v1/runs before closing.
                    runs = page.evaluate(
                        "() => fetch('/api/v1/runs').then(r => r.json())"
                    )
                    old_train_id = next(r["id"] for r in runs if r["kind"] == "train")
                    max_created = max(float(r["created"]) for r in runs)
            finally:
                browser.close()

        # Inject 210 newer COMPLETED inference jobs so legacy GET /runs (cap 200) hides both Iris runs.
        _inject_inference_jobs(data_dir, 210, max_created)

        # Phase 2: restart server cleanly and verify history remains accessible beyond 200 jobs.
        with sync_playwright() as p:
            browser = launch_browser(p, args)
            context = browser.new_context(viewport=DESKTOP, accept_downloads=True)
            page = context.new_page()
            history_requests: list[str] = []
            page.on(
                "request",
                lambda req: history_requests.append(req.url) if "/api/v1/runs/history" in req.url else None,
            )
            page_errors: list[str] = []
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            try:
                with studio(python, data_dir, free_port(), local=True) as url:
                    page.goto(url)
                    # Wait for the workspace session bootstrap to finish before querying /api/v1/runs.
                    expect(page.get_by_role("button", name="Huấn luyện").first).to_be_visible(timeout=20000)
                    # Confirm legacy /api/v1/runs (200 cap) dropped the older runs.
                    legacy_ids = page.evaluate(
                        "() => fetch('/api/v1/runs').then(r => r.json()).then(xs => xs.map(x => x.id))"
                    )
                    assert len(legacy_ids) == 200, len(legacy_ids)
                    assert old_train_id not in legacy_ids, "Expected legacy cap=200 to exclude old train run"

                    # Open Training Lab and confirm old training run still opened via /runs/history fallback and RunList.
                    page.get_by_role("button", name="Huấn luyện").first.click()
                    expect(page.locator(".run-status")).to_contain_text(old_train_code, timeout=15000)
                    expect(page.locator("table")).to_contain_text(old_train_code)

                    # Open Exploration Studio and confirm old Iris run is listed, opens 150 points, and ZIP downloads.
                    page.get_by_role("button", name="Khám phá dữ liệu", exact=True).click()
                    exp_btn = page.locator(".task-run").filter(has_text=old_exp_id).first
                    expect(exp_btn).to_be_visible(timeout=15000)
                    exp_btn.click()
                    expect(page.locator("[aria-label='Số điểm theo cụm'] .pill")).to_have_count(2, timeout=15000)
                    expect(page.locator(".recharts-scatter-symbol").first).to_be_visible()
                    dl = page.get_by_role("link", name="Tải ZIP")
                    expect(dl).to_be_visible()
                    with page.expect_download() as download:
                        dl.click()
                    zip_bytes = Path(download.value.path()).read_bytes()
                    with ZipFile(BytesIO(zip_bytes)) as archive:
                        assert "inference.py" in archive.namelist()

                    # Verify /runs/history is NOT spammed during the 1.5s background poll loop.
                    before_poll = len(history_requests)
                    page.wait_for_timeout(3200)
                    assert len(history_requests) == before_poll, (
                        before_poll,
                        len(history_requests),
                        history_requests,
                    )
                    # A restored page must resume history queries after pagehide.
                    with page.expect_response("**/runs/history?*") as resumed:
                        page.evaluate("""() => {
                          for (const name of ['pagehide', 'pageshow']) {
                            window.dispatchEvent(new PageTransitionEvent(name, {persisted: true}));
                          }
                        }""")
                    assert resumed.value.ok
                    # SessionGate rechecks identity and opens the home screen on restore.
                    page.locator(".open-project").first.click()
                    expect(page.locator(".run-status")).to_contain_text(old_train_code, timeout=15000)
                    page.get_by_role("button", name="Khám phá dữ liệu", exact=True).click()
                    expect(exp_btn).to_be_visible()
                    assert not page_errors, page_errors
            finally:
                browser.close()

    print(f"PASS #105 run history past 200 jobs ({args.browser})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", required=True)
    browser_options(parser)
    run_history_e2e(parser.parse_args())
