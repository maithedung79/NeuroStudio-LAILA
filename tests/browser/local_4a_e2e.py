"""Browser E2E tests for Local 4A (#58 Exploration Studio, #59 Bilingual Learning Studio)."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

from local_api import LocalApi, intercepted
from web_journey import DESKTOP, browser_options, free_port, launch_browser, studio


def open_exploration(page):
    # Use the desktop navigation, not another button with the same translated text.
    link = page.locator(".desktop-nav").get_by_role("button", name="Khám phá dữ liệu", exact=True)
    expect(link).to_be_visible()
    link.click()
    expect(page.get_by_role("heading", name="Khám phá dữ liệu")).to_be_visible()


def test_exploration_studio(page, python: str, root: Path, tmp_dir: Path) -> None:
    with studio(python, root, free_port(), local=True) as url:
        external = []

        def loopback_only(route):
            if route.request.url.startswith(url + "/"):
                route.continue_()
            else:
                external.append(route.request.url)
                route.abort()

        page.route("**/*", loopback_only)
        page.goto(url)
        page.get_by_role("button", name="Học cùng LAILA", exact=True).click()
        page.get_by_role("button", name="Kiểm tra trước khi ngắt mạng").first.click()
        offline = page.locator(".offline-readiness")
        expect(offline.locator("tr").filter(has_text="KMeans / PCA")).to_contain_text("Sẵn sàng", timeout=30000)
        expect(offline.locator("tr").filter(has_text="UMAP")).to_contain_text("Thiếu thành phần")
        open_exploration(page)

        # 1. Select subset of features on Iris (uncheck sepal width), run KMeans + PCA
        page.get_by_label("sepal width (cm)").uncheck()
        page.get_by_role("button", name="Bắt đầu khám phá").click()
        expect(page.locator("[aria-label='Số điểm theo cụm']")).to_be_visible(timeout=45000)
        expect(page.locator(".recharts-scatter-symbol").first).to_be_visible()

        # Verify total cluster count pills match Iris 150 samples
        pills = page.locator("[aria-label='Số điểm theo cụm'] .pill").all_inner_texts()
        total_points = sum(int(text.rsplit(":", 1)[1].strip()) for text in pills)
        assert total_points == 150, pills
        assert not external, external
        page.unroute("**/*", loopback_only)
        print("PASS #88 local-only preflight and real KMeans/PCA")

        # 2. Try UMAP (missing umap-learn in tabular venv) -> quick switch back to PCA
        page.get_by_label("Phép chiếu").select_option("umap")
        page.get_by_label("Số láng giềng").fill("10")
        page.get_by_role("button", name="Bắt đầu khám phá").click()
        banner = page.locator("section .banner.error")
        expect(banner).to_contain_text("UMAP_REQUIRED", timeout=45000)
        expect(page.locator(".banner.error")).to_have_count(1)
        banner.get_by_role("button", name="Chuyển sang PCA").click()
        expect(page.get_by_label("Phép chiếu")).to_have_value("pca")

        # 3. Reload page, open saved KMeans · PCA run, export and download ZIP
        page.reload()
        open_exploration(page)
        saved_btn = page.locator(".task-run").filter(has_text="kmeans · PCA").first
        expect(saved_btn).to_be_visible()
        saved_btn.click()
        expect(page.locator("[aria-label='Số điểm theo cụm']")).to_be_visible()
        page.get_by_role("button", name="Xuất Python độc lập").click()
        dl = page.get_by_role("link", name="Tải ZIP")
        expect(dl).to_be_visible(timeout=30000)
        with page.expect_download() as download:
            dl.click()
        zip_path = download.value.path()

        extract_dir = tmp_dir / "exploration-export-outside"
        with ZipFile(zip_path) as z:
            assert {"inference.py", "runtime.py", "sample.json", "clusters.csv"} <= set(z.namelist())
            z.extractall(extract_dir)
        out = subprocess.check_output(
            [python, "-E", "inference.py", "--input", "sample.json"],
            cwd=extract_dir,
            text=True,
            timeout=60,
        )
        assert len(json.loads(out)) == 2
        page.goto("about:blank")
        print("PASS #58 Exploration Studio: features, cluster counts, UMAP fallback, reload & standalone export")


@contextmanager
def stable_interception(page):
    # Keep interception enabled while one-shot routes are consumed. Disabling the
    # last route can strand the refresh requests triggered by a delayed response.
    def passthrough(route):
        route.continue_()

    page.route("**/*", passthrough)
    try:
        yield
    finally:
        page.unroute("**/*", passthrough)


def reconcile_jobs(page):
    # A poll joins both reads; allow their bodies and UI updates to settle before
    # asking the sequential scheduler for another reconciliation.
    page.bring_to_front()
    page.wait_for_function("document.visibilityState === 'visible'")
    for _ in range(2):
        with (
            page.expect_response(lambda r: r.url.endswith("/api/v1/runs")) as jobs,
            page.expect_response(lambda r: r.url.endswith("/api/v1/system/status")) as status,
        ):
            page.evaluate("() => window.dispatchEvent(new Event('neurostudio-job-submitted'))")
        assert jobs.value.ok and status.value.ok
        assert isinstance(jobs.value.json(), list)
        assert isinstance(status.value.json(), dict)
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")


def switch_explorations(page, python: str, root: Path) -> None:
    with studio(python, root / "exploration-switch", free_port(), local=True) as url, stable_interception(page):
        api = LocalApi(page, url)
        first = api.job("exploration", data={"dataset_id": "iris", "clusters": 2})
        second = api.job("exploration", data={"dataset_id": "diabetes", "clusters": 4})
        page.goto(url)
        open_exploration(page)
        saved = page.locator(".task-run")
        iris = saved.filter(has_text=first["id"][:8])
        diabetes = saved.filter(has_text=second["id"][:8])
        counts = page.locator("[aria-label='Số điểm theo cụm'] .pill")
        export = page.get_by_role("button", name="Xuất Python độc lập")
        download = page.get_by_role("link", name="Tải ZIP")
        iris.click()
        expect(counts).to_have_count(2)
        path = "**/exploration/" + first["id"] + "/export"
        held = []
        page.route(path, lambda route: held.append(route), times=1)
        with page.expect_request(path):
            export.click()
        response = intercepted(page, held).fetch()
        job = api.wait_for_job(response.json())
        assert job["parent_id"] == first["id"]
        diabetes.click()
        expect(counts).to_have_count(4)
        with page.expect_event("requestfinished", predicate=lambda r: r == held[0].request):
            held[0].fulfill(response=response)
        reconcile_jobs(page)
        expect(download).to_have_count(0)
        expect(export).to_be_enabled()

        # Hide previous results and actions while loading a new selection.
        details = "**/runs/" + first["id"]
        held.clear()
        page.route(details, lambda route: held.append(route), times=1)
        with page.expect_request(details):
            iris.click()
        expect(counts).to_have_count(0)
        expect(export).to_have_count(0)
        expect(download).to_have_count(0)
        diabetes.click()
        expect(counts).to_have_count(4)
        with page.expect_event("requestfinished", predicate=lambda r: r == held[0].request):
            held[0].continue_()
        expect(counts).to_have_count(4)
        expect(download).to_have_count(0)
        iris.click()
        expect(counts).to_have_count(2)
        expect(download).to_have_attribute("href", "/api/v1/runs/" + first["id"] + "/download")
        page.goto("about:blank")
    print("PASS #58 delayed export and results stay with the selected exploration")


def exploration_features(page, python: str, root: Path) -> None:
    with studio(python, root / "exploration-features", free_port(), local=True) as url, stable_interception(page):
        api = LocalApi(page, url)
        data = "x,y,z,target\n" + "".join(f"{i},{i * 2},{i % 4},{i % 2}\n" for i in range(50))
        imported = api.job(
            "datasets/import",
            multipart={"file": {"name": "subset.csv", "mimeType": "text/csv", "buffer": data.encode()}},
        )
        dataset_id = imported["result"]["dataset"]["id"]
        page.goto(url)
        open_exploration(page)
        form = page.locator(".task-config")
        datasets = form.get_by_role("combobox", name="Dataset")
        checks = form.get_by_role("group", name="Đặc trưng khám phá")
        path = "**/runs/" + imported["id"]
        held = []
        page.route(path, lambda route: held.append(route))
        with page.expect_request(path):
            datasets.select_option(dataset_id)
        reconcile_jobs(page)
        assert len(held) == 1, "The same column lookup restarted on every job-list refresh"
        expect(form).to_contain_text("Đang đọc danh sách cột")
        expect(checks.get_by_role("checkbox")).to_have_count(0)
        held[0].continue_()
        page.unroute(path)
        expect(checks.get_by_role("checkbox")).to_have_count(3)
        checks.get_by_label("z", exact=True).uncheck()
        form.get_by_label("Cột nhãn cần loại bỏ").fill("x")
        expect(checks.get_by_label("x", exact=True)).to_have_count(0)
        start = form.get_by_role("button", name="Bắt đầu khám phá")
        with page.expect_response("**/api/v1/exploration") as request:
            start.click()
        result = api.wait_for_job(request.value.json())
        assert result["result"]["input_columns"] == ["y"]
        form.get_by_label("Cột nhãn cần loại bỏ").fill("y")
        expect(start).to_be_disabled()
        checks.get_by_label("z", exact=True).check()
        expect(start).to_be_enabled()

        # A delayed manual profile of the CSV must not replace Iris features.
        profile = "**/datasets/" + dataset_id + "/profile"
        held.clear()
        page.route(profile, lambda route: held.append(route), times=1)
        with page.expect_request(profile):
            form.get_by_role("button", name="Đọc danh sách cột").click()
        datasets.select_option("iris")
        expect(checks.get_by_role("checkbox")).to_have_count(4)
        response = intercepted(page, held).fetch()
        complete = api.wait_for_job(response.json())
        assert complete["spec"]["library"]
        with page.expect_event("requestfinished", predicate=lambda r: r == held[0].request):
            held[0].fulfill(response=response)
        reconcile_jobs(page)
        expect(checks.get_by_label("sepal width (cm)")).to_be_checked()
        expect(checks.get_by_label("z", exact=True)).to_have_count(0)
        # A cached CSV profile must stay readable through a broker outage.
        datasets.select_option(dataset_id)
        expect(checks.get_by_label("z", exact=True)).to_be_visible()
        status = "**/api/v1/system/status"

        def disconnected(route):
            response = route.fetch()
            route.fulfill(response=response, json={**response.json(), "worker_mode": "docker-cpu", "engine_ready": False})

        read = form.get_by_role("button", name="Đọc danh sách cột")
        expect(read).to_be_enabled()
        page.route(status, disconnected)
        expect(start).to_be_disabled(timeout=15000)
        expect(read).to_be_disabled()
        page.unroute(status, disconnected)
        expect(read).to_be_enabled(timeout=15000)
        expect(start).to_be_enabled()
        page.goto("about:blank")
    print("PASS #58 feature selection follows the current CSV, target and profile")


def test_learning_studio(page, python: str, tmp_dir: Path) -> None:
    main_dir = tmp_dir / "Học chính"
    with studio(python, main_dir, free_port(), local=True) as url:
        page.goto(url)
        page.get_by_role("button", name="Học cùng LAILA", exact=True).click()
        expect(page.get_by_role("heading", name="Học cùng LAILA")).to_be_visible()

        # Select Lesson 3 (classifiers)
        aside = page.locator(".learning-paths")
        aside.get_by_role("button", name="Chọn thuật toán phân loại").click()
        lesson = page.locator(".lesson-card").filter(has_text="Chọn thuật toán phân loại")
        expect(lesson).to_be_visible()
        expect(lesson).to_contain_text("Thực hành offline")
        expect(lesson).to_contain_text("tài liệu ngoài · cần mạng")

        # Checkbox starts disabled until quiz answered correctly
        checkbox = lesson.get_by_role("checkbox")
        expect(checkbox).to_be_disabled()

        # Answer WRONG: shows retry without revealing full explanation, checkbox remains disabled
        lesson.locator(".quiz-choice").nth(1).click()
        expect(lesson.locator("[role='status']")).to_contain_text("Hãy thử lại.")
        expect(lesson.locator("[role='status']")).not_to_contain_text("lớp phổ biến")
        expect(checkbox).to_be_disabled()

        # Answer RIGHT: shows explanation and enables completion checkbox
        lesson.locator(".quiz-choice").nth(0).click()
        expect(lesson.locator("[role='status']")).to_contain_text("Chính xác.")
        expect(checkbox).to_be_enabled()
        checkbox.check()
        expect(checkbox).to_be_checked()
        expect(aside).to_contain_text("1 / 12 bài đã hoàn thành")

        # Switch VI -> EN -> VI: progress count preserved, zero duplication
        page.get_by_role("button", name="Switch to English").click()
        expect(aside).to_contain_text("1 / 12 lessons completed")
        page.get_by_role("button", name="Đổi sang tiếng Việt").click()
        expect(aside).to_contain_text("1 / 12 bài đã hoàn thành")

        # Go from Lesson -> Practice -> Back to Learning Studio -> exact lesson stays selected
        lesson.get_by_role("button", name="Mở bài thực hành").click()
        expect(page.locator(".studio")).to_be_visible()
        page.get_by_role("button", name="Học cùng LAILA", exact=True).click()
        expect(page.locator(".lesson-card").filter(has_text="Chọn thuật toán phân loại")).to_be_visible()
        expect(page.locator(".lesson-card")).to_have_count(1)
        expect(page.locator(".learning-paths")).to_contain_text("1 / 12 bài đã hoàn thành")

        # Reload preserves lesson & completion
        page.reload()
        page.get_by_role("button", name="Học cùng LAILA", exact=True).click()
        expect(page.locator(".lesson-card").filter(has_text="Chọn thuật toán phân loại")).to_be_visible()
        expect(page.locator(".lesson-card .quiz-choice").first).to_have_attribute("aria-pressed", "true")
        expect(page.locator(".learning-paths")).to_contain_text("1 / 12 bài đã hoàn thành")

        # Backup workspace before restart
        api = LocalApi(page, url)
        backup = api.job("system/backup")
        archive_bytes = api.get("system/backups/" + backup["id"] + "/download").body()
        restore = api.job("system/backups/" + backup["id"] + "/restore")
        restored_dir = Path(restore["result"]["directory"])
        with ZipFile(BytesIO(archive_bytes)) as z:
            assert z.testzip() is None
        page.goto("about:blank")

    # Restart on same data-dir: progress & last lesson survive
    with studio(python, main_dir, free_port(), local=True) as url:
        page.goto(url)
        page.get_by_role("button", name="Học cùng LAILA", exact=True).click()
        expect(page.locator(".lesson-card").filter(has_text="Chọn thuật toán phân loại")).to_be_visible()
        expect(page.locator(".learning-paths")).to_contain_text("1 / 12 bài đã hoàn thành")
        page.goto("about:blank")

    # Launch restored data-dir: progress survives restore
    with studio(python, restored_dir, free_port(), local=True) as url:
        page.goto(url)
        page.get_by_role("button", name="Học cùng LAILA", exact=True).click()
        expect(page.locator(".learning-paths")).to_contain_text("1 / 12 bài đã hoàn thành")
        page.goto("about:blank")

    # Switch to brand-new data-dir: progress is isolated (0 / 12)
    fresh_dir = tmp_dir / "Kho mới sạch"
    with studio(python, fresh_dir, free_port(), local=True) as url:
        page.goto(url)
        page.get_by_role("button", name="Học cùng LAILA", exact=True).click()
        expect(page.locator(".learning-paths")).to_contain_text("0 / 12 bài đã hoàn thành")
        page.goto("about:blank")

    print("PASS #59 Learning Studio: wrong/right quiz, VI/EN persistence, Lesson<->Practice, reload, restart, restore & isolation")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    python = str(args.python.absolute())

    with TemporaryDirectory(prefix="laila-local4a-") as tmp, sync_playwright() as pw:
        tmp_dir = Path(tmp).resolve()
        browser = launch_browser(pw, args)
        context = browser.new_context(viewport=DESKTOP, accept_downloads=True, locale="vi-VN")
        errors = []
        page = context.new_page()
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("response", lambda res: errors.append(res.status) if res.status >= 500 else None)

        test_exploration_studio(page, python, tmp_dir / "Kho 4A Exploration", tmp_dir)
        switch_explorations(page, python, tmp_dir)
        exploration_features(page, python, tmp_dir)
        test_learning_studio(page, python, tmp_dir)

        assert not errors, errors
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
