"""Check Task Studio against two real CPU forecasts. Requires the PyTorch engine."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from local_api import LocalApi
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def forecast(api, window):
    values = "value\n" + "".join(f"{i % 11}\n" for i in range(100))
    job = api.job(
        "tasks/series/import",
        multipart={
            "window": str(window),
            "file": {"name": "series.csv", "mimeType": "text/csv", "buffer": values.encode()},
        },
    )
    return api.job(
        "tasks/train",
        data=dict(
            task="time_series", model="linear_forecaster", device="cpu",
            dataset_id=job["result"]["dataset"]["id"], name=f"Series {window}",
            epochs=1, batch_size=8,
        ),
    )


def switch_forecasts(page, python, root):
    with studio(python, root / "forecasts", free_port(), local=True) as url:
        api = LocalApi(page, url)
        first, second = forecast(api, 5), forecast(api, 9)
        page.goto(url)
        nav(page, "Bài toán chuyên sâu")
        results = page.locator(".task-results")
        saved = results.locator(".task-run")
        saved.filter(has_text="Series 5").click()
        input_box = results.locator("textarea")
        input_box.fill(json.dumps(list(range(5))))
        predict = results.get_by_role("button", name="Dự báo giá trị tiếp theo")
        path = "**/tasks/" + first["id"] + "/predict"
        held = []
        page.route(path, lambda route: held.append(route), times=1)
        with page.expect_request(path):
            predict.click()
        response = held[0].fetch()
        stale = api.wait_for_job(response.json())
        assert stale["result"]["window"] == 5
        saved.filter(has_text="Series 9").click()
        expect(results.locator(".section-head")).to_contain_text("Series 9")
        with page.expect_event("requestfinished", predicate=lambda r: r == held[0].request):
            held[0].fulfill(response=response)
        # Allow both the job list and the completed job details to arrive.
        for _ in range(2):
            page.wait_for_event("response", predicate=lambda r: r.url.endswith("/api/v1/runs"))
        expect(results.locator(".prediction-result")).to_have_count(0)
        expect(input_box).to_have_accessible_name("Cửa sổ đầu vào (mảng JSON gồm 9 số)")
        input_box.fill(json.dumps(list(range(9))))
        with page.expect_response("**/tasks/" + second["id"] + "/predict") as sent:
            predict.click()
        current = api.wait_for_job(sent.value.json())
        assert current["parent_id"] == second["id"] and current["result"]["window"] == 9
        expect(results.locator(".prediction-result")).to_contain_text("window=9", timeout=30000)
        results.get_by_role("button", name="Đánh giá trên test").click()
        expect(results.get_by_role("heading", name="Tập test độc lập")).to_be_visible(timeout=30000)
        assert api.get("runs/" + second["id"]).json()["test_evaluation"]
        assert not api.get("runs/" + first["id"]).json()["test_evaluation"]
        # Report invalid samples only in the run that submitted them.
        saved.filter(has_text="Series 5").click()
        input_box.fill("[]")
        held.clear()
        page.route(path, lambda route: held.append(route), times=1)
        with page.expect_request(path):
            predict.click()
        saved.filter(has_text="Series 9").click()
        expect(results.locator(".section-head")).to_contain_text("Series 9")
        response = held[0].fetch()
        failed_id = response.json()["id"]
        held[0].fulfill(response=response)
        for _ in range(20):
            jobs = page.wait_for_event("response", predicate=lambda r: r.url.endswith("/api/v1/runs"))
            if any(j["id"] == failed_id and j["state"] == "FAILED" for j in jobs.json()):
                break
        else:
            raise AssertionError("Expected the invalid sample to fail")
        page.wait_for_event("response", predicate=lambda r: r.url.endswith("/api/v1/runs"))
        expect(page.locator(".banner.error")).to_have_count(0)
        expect(results).not_to_contain_text("SERIES_INPUT")
        input_box.fill("[]")
        predict.click()
        expect(results).to_contain_text("SERIES_INPUT", timeout=30000)
        expect(predict).to_be_enabled()
        expect(page.locator(".banner.error")).to_have_count(0)
        page.goto("about:blank")
    print("PASS #65 #80 saved forecast window, delayed success/failure and holdout refresh")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        page = browser.new_page(viewport=DESKTOP, locale="vi-VN")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        switch_forecasts(page, str(args.python.absolute()), Path(temp))
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
