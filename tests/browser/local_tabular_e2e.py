"""End-to-end Chromium verification for Local 2 (#51-#55) in --local mode."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, rename, studio


def _projects(page):
    return page.evaluate("async () => (await fetch('/api/v1/projects')).json()")


def test_cancelled_reload_rechecks_graph(page, python: str, work: Path):
    with studio(python, work / "cancel-reload", free_port(), local=True) as url:
        page.goto(url)
        page.locator(".demo-card").first.click()
        train = page.get_by_label("train %", exact=True)
        validation = page.get_by_label("validation %", exact=True)
        for pending, ratio in ((False, 65), (True, 60)):
            train.fill(str(ratio))
            expect(page.locator(".diagnostics")).to_contain_text("95%")
            if pending:
                # Hold only the first validation until SessionGate aborts it.
                held = []
                page.route("**/api/v1/graphs/validate", lambda route: held.append(route), times=1)
                with page.expect_request("**/api/v1/graphs/validate"):
                    validation.fill(str(85 - ratio))
            else:
                validation.fill(str(85 - ratio))
            page.once("dialog", lambda dialog: dialog.dismiss())
            with page.expect_event("dialog") as prompt:
                page.evaluate("location.reload()")
            assert prompt.value.type == "beforeunload"
            if pending:
                held[0].continue_()
            expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)
            saved = _projects(page)[0]["project"]["data"]
            assert (saved["train"], saved["validation"], saved["test"]) == (ratio / 100, (85 - ratio) / 100, 0.15)
            expect(page.locator(".diagnostics")).to_have_count(0, timeout=8000)
            nav(page, "Huấn luyện")
            expect(page.get_by_role("button", name="Bắt đầu huấn luyện")).to_be_enabled()
            nav(page, "Dữ liệu")
        page.goto("about:blank")
    print("PASS #103 dismiss reload during pending and in-flight graph validation")


def test_51_onboarding_search_history_trash_and_restart(page, python: str, work: Path):
    ws = work / "local51"
    with studio(python, ws, free_port(), local=True) as url:
        page.goto(url)
        # Empty workspace shows onboarding guide, Iris & Diabetes templates, and CSV import.
        expect(page.locator(".onboarding-guide")).to_be_visible()
        expect(page.locator(".demo-card")).to_have_count(3)
        expect(page.get_by_role("button", name="Nhập CSV")).to_be_visible()

        # Open Diabetes (regression) template and rename it.
        page.locator(".demo-card").nth(1).click()
        expect(page.locator(".studio")).to_be_visible()
        rename(page, "Hồi quy Tiểu đường")

        # Edit a real config parameter (alpha) -> verify saved -> duplicate after config change.
        nav(page, "Mô hình")
        alpha_input = page.locator("input[aria-label='alpha']")
        alpha_input.fill("2.5")
        expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)
        nav(page, "Xuất dự án")
        with page.expect_response(lambda r: r.url.endswith("/clone")) as clone_res:
            page.get_by_role("button", name="Nhân bản dự án", exact=True).click()
        assert clone_res.value.status == 200

        # Train one run on the cloned project and leave it on Evaluation step (lab=3).
        nav(page, "Huấn luyện")
        page.get_by_role("button", name="Bắt đầu huấn luyện").click()
        expect(page.locator(".run-status .pill")).to_have_text("Hoàn tất", timeout=60000)
        panel = page.locator(".study-panel")
        metric = panel.get_by_label("Tiêu chí")
        expect(metric).to_have_value("r2_mean")
        expect(metric.locator("option")).to_have_count(2)
        metric.select_option("neg_rmse_mean")
        expect(panel).to_contain_text("−RMSE càng gần 0 càng tốt.")
        page.locator(".language-toggle").click()
        expect(panel).to_contain_text("A −RMSE closer to zero is better.")
        page.locator(".language-toggle").click()
        panel.get_by_label("Phương pháp").select_option("search")
        panel.get_by_label("Search space").fill('{"alpha":[0.1,10]}')
        with page.expect_response(lambda r: r.url.endswith("/study")) as study:
            panel.get_by_role("button", name="Chạy kiểm tra", exact=True).click()
        assert study.value.ok, study.value.text()
        assert study.value.request.post_data_json["metric"] == "neg_rmse_mean"
        expect(panel.locator("tbody tr")).to_have_count(2, timeout=45000)
        expect(metric).to_have_value("neg_rmse_mean")
        print("PASS #124 regression search sends negative RMSE in a 3-fold study")
        nav(page, "Đánh giá")
        expect(page.locator(".tabular-predict")).to_be_visible(timeout=15000)
        card = page.locator(".tabular-predict")
        card.get_by_role("button", name="JSON", exact=True).click()
        sample = json.loads(card.locator("textarea").input_value())[0]
        card.locator("textarea").fill(json.dumps([sample, dict(sample, bmi=0.25)]))
        with page.expect_response(lambda r: r.url.endswith("/inference")) as submitted:
            card.locator("[type=submit]").click()
        values = card.locator(".predicted-value")
        expect(values).to_have_count(2, timeout=30000)
        result = page.request.get(url + "/api/v1/runs/" + submitted.value.json()["id"]).json()["result"]
        assert values.all_text_contents() == [f"{row['value']:.6f}" for row in result]


        # Go Home: test Vietnamese diacritic-insensitive search, trash & restore, and version history restore.
        nav(page, "Dự án của tôi")
        search = page.get_by_role("searchbox")
        search.fill("hoi quy tieu duong")
        expect(page.locator(".open-project")).to_have_count(2)
        search.fill("")

        # Move first (copy) to trash, reload, then restore from trash & verify surviving data/history.
        page.locator(".library-actions .danger").first.click()
        page.locator(".destructive").click()
        expect(page.locator(".open-project")).to_have_count(1)
        page.reload()
        expect(page.locator(".open-project")).to_have_count(1)
        page.locator(".library-buttons button").last.click()
        expect(page.locator(".trashed-project")).to_contain_text("bản sao")
        page.locator(".trashed-project button").click()
        expect(page.locator(".open-project")).to_have_count(2)

        # Restore older version v1 on original project via VersionHistory dialog.
        page.locator(".library-row").last.locator(".library-actions button").nth(1).click()
        choices = page.locator(".version-list button")
        expect(choices.first).to_be_visible()
        choices.last.click()
        page.locator(".dialog-buttons .primary").click()
        expect(page.locator(".banner.notice")).to_contain_text("v", timeout=15000)
        page.goto("about:blank")

    # Full server restart on same --data-dir -> verify projects, step & saved run survive!
    with studio(python, ws, free_port(), local=True) as url:
        page.goto(url)
        expect(page.locator(".open-project")).to_have_count(2)
        # Open the cloned project (whose last saved step was Evaluation lab=3).
        page.locator(".open-project").filter(has_text="bản sao").first.click()
        expect(page.locator(".studio")).to_be_visible()
        expect(page.locator(".tabular-predict")).to_be_visible(timeout=15000)
        nav(page, "Huấn luyện")
        expect(page.locator(".study-panel").get_by_label("Tiêu chí")).to_have_value("neg_rmse_mean")
        page.goto("about:blank")
    print("PASS #51 onboarding, search, config clone, history/trash restore, and full restart")


def _start_and_wait_run(page) -> None:
    with page.expect_response(
        lambda r: r.url.endswith("/api/v1/runs") and r.request.method == "POST",
        timeout=20000,
    ) as resp_info:
        page.get_by_role("button", name="Bắt đầu huấn luyện").click()
        dialog = page.get_by_role("dialog", name="Kiểm tra CSV trước khi huấn luyện")
        if dialog.is_visible():
            confirm = dialog.get_by_role("button", name="Xác nhận và huấn luyện")
            expect(confirm).to_be_enabled(timeout=30000)
            confirm.click()
    assert resp_info.value.ok, resp_info.value.text()
    run_id = resp_info.value.json()["id"]
    expect(page.locator(".run-status")).to_contain_text(f"Run {run_id[:8]}", timeout=15000)
    expect(page.locator(".run-status .pill")).to_have_text("Hoàn tất", timeout=60000)


def test_52_to_55_data_graph_compare_predict_and_export_parity(page, python: str, work: Path):
    ws = work / "local52_55"
    vn_csv = work / "vn_flowers.csv"
    rows = ["độ_dài,nhãn_loài,độ_rộng"]
    for i in range(90):
        lbl = "hoa_đỏ" if i % 2 == 0 else "hoa_xanh"
        rows.append(f"{(i % 15) + (10 if i % 2 == 0 else 0):.2f},{lbl},{(i % 9) + 1.5:.2f}")
    vn_csv.write_bytes(("\ufeff" + "\n".join(rows) + "\n").encode("utf-8"))

    with studio(python, ws, free_port(), local=True) as url:
        page.goto(url)
        # #52: Import Vietnamese CSV with middle target column via UI.
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="Nhập CSV", exact=True).click()
        chooser.value.set_files(str(vn_csv))
        expect(page.locator(".studio")).to_be_visible(timeout=30000)

        # Select middle target column "nhãn_loài" -> triggers automatic re-profile!
        target_select = page.locator("select[aria-label='Cột nhãn (target)']")
        expect(target_select).to_be_visible(timeout=20000)
        target_select.select_option("nhãn_loài")
        expect(page.locator(".stats")).to_contain_text("90", timeout=20000)
        expect(page.locator("input[type='number'][min='2']").first).to_have_value("2", timeout=15000)

        # #53: Enter invalid parameter C = -2 -> verify invalid-node highlight & disabled Start Training.
        nav(page, "Mô hình")
        c_input = page.locator("input[aria-label='C']")
        c_input.fill("-2")
        expect(page.locator(".diagnostics")).to_be_visible(timeout=15000)
        expect(page.locator(".diagnostics")).to_contain_text("LogisticRegression (n0)")
        expect(page.locator(".invalid-node")).to_have_count(1)
        nav(page, "Huấn luyện")
        expect(page.get_by_role("button", name="Bắt đầu huấn luyện")).to_be_disabled()

        # Fix parameter C = 1.0 -> valid graph -> train Run 1.
        nav(page, "Mô hình")
        page.locator("input[aria-label='C']").fill("1")
        expect(page.locator(".model-summary")).to_contain_text("Graph hợp lệ", timeout=15000)
        nav(page, "Huấn luyện")
        _start_and_wait_run(page)

        scoring = page.locator(".study-panel").get_by_label("Tiêu chí")
        expect(scoring).to_have_value("accuracy_mean")
        expect(scoring.locator("option")).to_have_count(2)
        scoring.select_option("macro_f1_mean")
        expect(scoring).to_have_value("macro_f1_mean")

        # #54: Train Run 2 (different C = 0.2, same split) -> compare on validation!
        nav(page, "Mô hình")
        page.locator("input[aria-label='C']").fill("0.2")
        expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)
        nav(page, "Huấn luyện")
        _start_and_wait_run(page)

        # Change seed & train Run 3 -> verify mismatch warning in Compare table!
        nav(page, "Dữ liệu")
        page.locator(".split-card input[type='number']").last.fill("99")
        expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)
        nav(page, "Huấn luyện")
        _start_and_wait_run(page)

        nav(page, "Đánh giá")
        cmp_select = page.locator("select[aria-label='Chọn run để so sánh']")
        options = cmp_select.locator("option")
        expect(options).to_have_count(3)
        # Comparing Run 3 (seed 99) with Run 2 (seed 42) must show prominent warning alert!
        first_other_val = options.nth(1).get_attribute("value")
        cmp_select.select_option(first_other_val)
        expect(page.locator("section.card .banner.warning")).to_contain_text("Dataset/split khác nhau")

        # #55: TabularPredict invalid input -> field error -> valid input -> match exported inference.py!
        predict_card = page.locator(".tabular-predict")
        predict_card.locator("input[name='độ_dài']").fill("abc")
        predict_card.locator("input[name='độ_rộng']").fill("3.5")
        predict_card.get_by_role("button", name="Dự đoán mẫu").click()
        expect(predict_card.locator(".banner.error")).to_contain_text("độ_dài")

        predict_card.locator("input[name='độ_dài']").fill("14.5")
        predict_card.locator("input[name='độ_rộng']").fill("3.5")
        predict_card.get_by_role("button", name="Dự đoán mẫu").click()
        expect(predict_card.locator(".predicted-label")).to_be_visible(timeout=20000)
        ui_label = predict_card.locator(".predicted-label").text_content().strip()
        ui_probs = [
            float(row.locator("td").nth(1).text_content().strip())
            for row in predict_card.locator("tbody tr").all()
        ]

        # Download standalone Python export from Export Lab & verify exact prediction parity!
        nav(page, "Xuất dự án")
        expect(page.locator(".artifact-guide")).to_be_visible()
        with page.expect_download(timeout=60000) as dl:
            page.get_by_role("button", name="Tải Python project").click()
        export_dir = work / "exported_vn"
        with ZipFile(dl.value.path()) as zf:
            assert not any(name.endswith(".csv") for name in zf.namelist())
            zf.extractall(export_dir)
        sample_json = work / "ui_sample.json"
        sample_json.write_text(
            json.dumps([{"độ_dài": 14.5, "độ_rộng": 3.5}], ensure_ascii=False),
            encoding="utf-8",
        )
        cli_out = subprocess.check_output(
            [python, "-E", "inference.py", "--input", str(sample_json)],
            cwd=export_dir,
            timeout=60,
        )
        cli_pred = json.loads(cli_out.decode("utf-8"))[0]
        assert cli_pred["label"] == ui_label, (cli_pred["label"], ui_label)
        assert all(abs(a - b) < 1e-5 for a, b in zip(cli_pred["scores"], ui_probs)), (
            cli_pred["scores"],
            ui_probs,
        )
        page.goto("about:blank")
    print("PASS #52-#55 VN middle-target CSV, graph invalid-node fix, split mismatch alert, and UI==CLI export prediction parity")


def test_retry_target(page, python, work):
    from local_api import LocalApi

    with studio(python, work / "retry", free_port(), local=True) as url:
        api = LocalApi(page, url)
        templates = api.get("templates").json()
        a = api.write("projects", data=templates["iris"])
        b = api.write("projects", data=templates["regression"])
        job = api.write("runs", data={"project_id": a["id"], "revision": a["revision"]})
        api.write(f"runs/{job['id']}/cancel", data={})
        page.goto(url)
        page.locator(".open-project").filter(has_text=b["project"]["name"]).click()
        expect(page.locator(".studio")).to_be_visible()
        nav(page, "Quản lý tác vụ")
        page.get_by_label("Lọc tác vụ").select_option("all")
        retry = page.get_by_role("button", name="Chạy lại", exact=True)
        expect(retry).to_be_visible(timeout=30000)
        path = "projects/" + a["id"]
        api.write(path, method="DELETE", data={"revision": a["revision"]})
        retry.click()
        expect(page.get_by_text("Không tìm thấy dự án gốc.", exact=False)).to_be_visible()
        api.write("project-trash/" + a["id"] + "/restore", data={})
        page.route("**/api/v1/" + path, lambda route: route.abort(), times=1)
        retry.click()
        expect(page.get_by_text("Chưa đọc được dự án gốc.", exact=False)).to_be_visible()
        updated = api.write(path, method="PUT", data={
            "project": templates["iris_rf"], "revision": a["revision"],
        })
        # The confirmation follows an asynchronous GET. Wait for the actual dialog
        # before installing another handler or inspecting the submitted jobs.
        with page.expect_event("dialog") as prompt:
            page.once("dialog", lambda dialog: dialog.dismiss())
            retry.click()
        assert "LogisticRegression" in prompt.value.message
        assert "RandomForest" in prompt.value.message
        assert len(api.get("runs").json()) == 1

        # Leaving and re-entering Task manager while the project is loading
        # invalidates the original click, even if the draft is unchanged.
        held = []
        page.route("**/api/v1/" + path, lambda route: held.append(route), times=1)
        with page.expect_request("**/api/v1/" + path):
            retry.click()
        nav(page, "Dự án của tôi")
        nav(page, "Quản lý tác vụ")
        page.get_by_label("Lọc tác vụ").select_option("all")
        prompts = []

        def stale_dialog(dialog):
            prompts.append(dialog.message)
            dialog.dismiss()

        page.on("dialog", stale_dialog)
        held[0].continue_()
        expect(page.get_by_role("button", name="Dữ liệu 01", exact=True)).to_be_enabled()
        page.remove_listener("dialog", stale_dialog)
        assert not prompts and len(api.get("runs").json()) == 1

        posts = []

        def lose_ack(route):
            posts.append(route.request.post_data_json)
            assert route.fetch().ok
            route.abort()

        page.route("**/api/v1/runs", lambda route: lose_ack(route)
                   if route.request.method == "POST" else route.continue_())
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_event("requestfailed", lambda req: req.method == "POST" and req.url.endswith("/runs")):
            retry.dblclick()
        expect(page.locator(".banner.error")).to_be_visible()
        assert len(posts) == 1
        assert posts[0]["project_id"] == a["id"]
        assert posts[0]["revision"] == updated["revision"]
        page.unroute("**/api/v1/runs")
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_request(lambda req: req.method == "POST" and req.url.endswith("/runs")) as resent:
            retry.click()
        assert resent.value.post_data_json == posts[0]
        expect(page.locator(".run-status .pill")).to_have_text("Hoàn tất", timeout=60000)
        jobs = api.get("runs").json()
        assert len(jobs) == 2
        new = next(j for j in jobs if j["id"] != job["id"])
        detail = api.get("runs/" + new["id"]).json()
        assert detail["project_id"] == a["id"]
        assert detail["spec"]["project_revision"] == updated["revision"]
        assert detail["spec"]["dataset"]["id"] == "iris"
        assert api.get("projects/" + b["id"]).json() == b
    print("PASS #78 missing, transient, changed revision, duplicate and lost response")


def test_studio_retry_revision(page, python, work):
    from local_api import LocalApi
    from local_import import _wait_job_terminal

    with studio(python, work / "retry-studio", free_port(), local=True) as url:
        api = LocalApi(page, url)
        templates = api.get("templates").json()
        project = api.write("projects", data=templates["iris"])
        path = "projects/" + project["id"]
        job = api.write("runs", data={"project_id": project["id"], "revision": 1})
        api.write("runs/" + job["id"] + "/cancel", data={})
        page.goto(url)
        assert _wait_job_terminal(page, job["id"])["state"] == "CANCELLED"
        api.write(path, "PUT", data={"revision": 1, "project": templates["regression"]})
        page.reload()
        page.locator(".open-project").click()
        nav(page, "Huấn luyện")
        retry = page.get_by_role("button", name="Chạy lại", exact=True)
        expect(retry).to_be_enabled()
        posts = []

        def record_post(request):
            if request.method == "POST" and request.url.endswith("/runs"):
                posts.append(request.post_data_json)

        page.on("request", record_post)
        with page.expect_event("dialog") as prompt:
            page.once("dialog", lambda d: d.dismiss())
            retry.click()
        assert "v1 · iris · LogisticRegression" in prompt.value.message
        assert "v2 · diabetes · Ridge" in prompt.value.message
        expect(retry).to_be_enabled()
        assert not posts and len(api.get("runs").json()) == 1

        # A response from the training lab must not submit after leaving it.
        held = []
        page.route("**/api/v1/" + path, lambda route: held.append(route), times=1)
        with page.expect_request("**/api/v1/" + path):
            retry.click()
        page.locator(".bottom-nav").get_by_role("button", name="Tiếp theo").click()
        expect(page.locator(".run-picker")).to_be_visible()
        dialogs = []

        def unexpected(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        page.on("dialog", unexpected)
        held[0].continue_()
        expect(page.get_by_role("button", name="Dữ liệu 01", exact=True)).to_be_enabled()
        page.remove_listener("dialog", unexpected)
        assert not dialogs and not posts

        nav(page, "Huấn luyện")
        page.once("dialog", lambda d: d.accept())
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/runs")) as submitted:
            retry.dblclick()
        result = api.wait_for_job(submitted.value.json())
        assert len(posts) == 1 and posts[0]["idempotency_key"]
        assert result["project_id"] == project["id"]
        assert result["spec"]["project_revision"] == posts[0]["revision"] == 2
        assert result["spec"]["dataset"]["id"] == "diabetes"
        assert len(api.get("runs").json()) == 2
        page.remove_listener("request", record_post)
        page.goto("about:blank")
    print("PASS #78 studio retry checks the old run, revision, cancellation and navigation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="laila-local2-", ignore_cleanup_errors=True) as temp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        context = browser.new_context(viewport=DESKTOP, accept_downloads=True, locale="vi-VN")
        page = context.new_page()
        work = Path(temp).resolve()
        test_cancelled_reload_rechecks_graph(page, str(args.python.absolute()), work)
        test_retry_target(page, str(args.python.absolute()), work)
        test_studio_retry_revision(page, str(args.python.absolute()), work)
        test_51_onboarding_search_history_trash_and_restart(page, str(args.python.absolute()), work)
        test_52_to_55_data_graph_compare_predict_and_export_parity(page, str(args.python.absolute()), work)
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
