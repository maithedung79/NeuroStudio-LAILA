"""Real CPU journeys for the local data library and experiments."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from local_api import LocalApi
from local_import import VALID_CSV, SECOND_CSV
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def dataset_library(page, python, root):
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        files = []
        for content in [VALID_CSV, SECOND_CSV]:
            result = api.job(
                "datasets/import",
                multipart={
                    "file": {
                        "name": "Điểm lớp.csv",
                        "mimeType": "text/csv",
                        "buffer": content.encode(),
                    }
                },
            )
            files.append(result["result"]["dataset"])
        page.goto(url)
        panel = page.locator(".dataset-library")
        panel.locator("summary").click()
        panel.locator("input").fill("diem lop")
        expect(panel.locator("button")).to_have_count(2)
        first, second = files
        panel.get_by_text(first["hash"][:12], exact=False).click()
        expect(panel.locator("tbody tr")).to_have_count(5, timeout=15000)
        panel.get_by_role("button", name="Hủy").click()
        assert not api.get("projects").json()
        panel.get_by_text(second["hash"][:12], exact=False).click()
        panel.get_by_role("button", name="Khám phá dữ liệu").click(timeout=15000)
        expect(page.get_by_role("combobox", name="Dataset", exact=True)).to_have_value(
            second["id"]
        )
        nav(page, "Dự án của tôi")
        panel.locator("summary").click()
        panel.get_by_text(second["hash"][:12], exact=False).click()
        panel.get_by_role("button", name="Tạo dự án từ dữ liệu").click(timeout=15000)
        expect(page.locator(".studio")).to_be_visible()
        (project,) = api.get("projects").json()
        assert project["project"]["data"]["dataset_id"] == second["id"]
        run = api.train(project)
        assert run["manifest"]["dataset_hash"] == second["hash"]
        assert len([d for d in api.get("datasets").json() if d["kind"] == "csv"]) == 2
        page.goto("about:blank")
    with studio(python, root.parent / "empty", free_port(), local=True) as url:
        page.goto(url)
        panel.locator("summary").click()
        expect(panel).not_to_contain_text("Điểm lớp")
        page.goto("about:blank")
    print("PASS #85 duplicate names, cancel, explore, reuse, hash and folder isolation")


def batch_csv(page, api, run, python, directory):
    import csv
    import json
    import subprocess
    from local_csv import check_export

    panel = page.locator(".batch-predict")
    panel.locator("summary").click()
    picker = panel.locator("input[type=file]")

    def load(content):
        picker.set_input_files(
            {
                "name": "Dự đoán.csv",
                "mimeType": "text/csv",
                "buffer": content.encode("utf-8"),
            }
        )

    load("x,x,y\n1,2,3")
    expect(panel.get_by_role("alert")).to_contain_text("trùng")
    load("x,y\n" + "1,2\n" * 2001)
    expect(panel.get_by_role("alert")).to_contain_text("2.000")
    load("x,y\n" + "1,2\n" * 400)
    start = panel.get_by_role("button", name="Dự đoán theo lô")
    start.click()
    panel.get_by_role("button", name="Hủy dự đoán").click()
    expect(panel).to_contain_text("Chưa hoàn tất")
    data = [{"x": i, "y": i % 7} for i in range(100)]
    data[40]["x"] = "lỗi"
    load(
        "\ufeffy,Tên,cột khác\r\n"
        + "".join(f'{row["y"]},"Lớp, A",{row["x"]}\r\n' for row in data)
    )
    expect(panel.get_by_role("alert")).to_contain_text("Thiếu cột")
    panel.locator("select").first.select_option(label="cột khác")
    start.click()
    expect(panel).to_contain_text("Hoàn tất · 100/100", timeout=30000)
    with page.expect_download() as download:
        panel.get_by_role("button", name="Tải kết quả CSV").click()
    with download.value.path().open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 100 and "Tên" not in rows[0]
    assert (
        rows[40]["status"] == "error" and rows[40]["line"] == "42" and rows[40]["error"]
    )
    assert all(row["run_id"] == run["id"] for row in rows)
    check_export(api, run, python, directory)
    (directory / "input.json").write_text(
        json.dumps(data[:40] + data[41:]), encoding="utf-8"
    )
    predictions = json.loads(
        subprocess.check_output(
            [python, "-E", "inference.py", "--input", "input.json"],
            cwd=directory,
            timeout=60,
        )
    )
    for row, pred in zip(rows[:40] + rows[41:], predictions, strict=True):
        assert row["label"] == str(pred["label"])
        for label, score in zip(run["manifest"]["labels"], pred["scores"], strict=True):
            assert abs(float(row["probability_" + str(label)]) - score) < 1e-5
    print("PASS #87 BOM, mapping, cancellation, limits and CLI parity on 99 valid rows")


def notebook(page, python, root):
    from local_csv import train_pair, compare

    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        project, runs = train_pair(api)
        page.goto(url)
        compare(page, runs)
        batch_csv(page, api, runs[-1], python, root.parent / "export")
        card = page.locator(".experiments")
        expect(card.locator(".experiment-diff")).to_contain_text("0.25")
        card.get_by_label("Lịch sử thí nghiệm").select_option(runs[0]["id"])
        expect(page.get_by_label("Chọn run đánh giá")).to_have_value(runs[0]["id"])
        card.get_by_label("Tên lượt chạy").fill("Mốc ban đầu")
        card.locator("textarea").fill("Giữ cấu hình ban đầu.")
        card.get_by_role("button", name="Lưu ghi chú").click()
        expect(card).to_contain_text("Đã lưu ghi chú")
        card.get_by_role("button", name="Chọn làm lượt tốt nhất").click()
        expect(card.get_by_role("button", name="Bỏ chọn lượt tốt nhất")).to_be_visible()
        page.goto("about:blank")
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        page.goto(url)
        page.locator(".open-project").click()
        nav(page, "Đánh giá")
        card.get_by_label("Lịch sử thí nghiệm").select_option(runs[0]["id"])
        expect(card.locator("textarea")).to_have_value("Giữ cấu hình ban đầu.")
        expect(card.get_by_role("button", name="Bỏ chọn lượt tốt nhất")).to_be_visible()
        card.get_by_role("button", name="Tạo dự án từ lượt này").click()
        expect(page.get_by_label("Dataset", exact=True)).to_be_visible()
        saved = api.get("projects").json()
        assert len(saved) == 2 and project in saved
        created = next(p for p in saved if p["id"] != project["id"])
        old = api.get(f"projects/{project['id']}/versions/1").json()
        assert created["project"] == {
            **old["project"],
            "name": old["project"]["name"] + " (bản sao)",
        }
        assert not [r for r in api.get("runs").json() if r["kind"] == "evaluate"]
        assert (
            api.get("runs/" + runs[0]["id"]).json()["evaluation"]
            == runs[0]["evaluation"]
        )
        page.goto("about:blank")
    print("PASS #86 notes, comparison and saved choice after restart, historical copy")


def offline_reports(page, python, root):
    reports = []
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        for template in ["iris", "regression"]:
            spec = api.get("templates").json()[template]
            spec["name"] = "Thử <img src=x> & kết quả " + template + " dài" * 12
            project = api.write("projects", data=spec)
            run = api.train(project)
            other = api.train(project) if template == "iris" else None
            api.write(
                "projects/" + project["id"],
                "PUT",
                data={
                    "project": {**spec, "name": "New name"},
                    "revision": project["revision"],
                },
            )
            page.goto(url)
            page.locator(".open-project").filter(has_text="New name").first.click()
            nav(page, "Đánh giá")
            page.get_by_label("Chọn run đánh giá").select_option(run["id"])
            if other:
                page.get_by_label("Chọn run để so sánh").select_option(other["id"])
                expect(page.locator(".experiment-diff")).to_be_visible()
            panel = page.locator(".experiment-report")
            panel.locator("summary").click()
            expect(panel.frame_locator("iframe").locator("h2").first).to_have_text(
                spec["name"]
            )
            with page.expect_download() as downloaded:
                panel.get_by_role("button", name="Tải báo cáo HTML").click()
            path = root.parent / (template + ".html")
            downloaded.value.save_as(path)
            reports.append((run, path, other))
            assert not [j for j in api.get("runs").json() if j["kind"] == "evaluate"]
            page.goto("about:blank")
    page.context.set_offline(True)
    try:
        for run, path, other in reports:
            if page.context.browser.browser_type.name == "chromium":
                # Managed Chromium can disable file URLs. Render the exact saved bytes offline.
                page.set_content(path.read_text(encoding="utf-8"))
            else:
                page.goto(path.as_uri())
            expect(page.locator("article")).to_have_count(2 if other else 1)
            expect(page.locator("img,script,link")).to_have_count(0)
            body = page.locator("body").inner_text()
            assert "Chưa đánh giá test" in body and str(root) not in body
            assert "predictions" not in body and "New name" not in body
            for current in [run, other] if other else [run]:
                assert current["id"] in body
                for metric in ["accuracy", "macro_f1", "mae", "rmse", "r2"]:
                    if metric in current["evaluation"]:
                        assert str(current["evaluation"][metric]) in body
            if page.context.browser.browser_type.name == "chromium":
                assert page.pdf(format="A4").startswith(b"%PDF")
    finally:
        page.context.set_offline(False)
        page.goto("about:blank")
    print(
        "PASS #89 offline A4 classification and regression reports, escaped snapshot names"
    )


def file_restore(page, python, root):
    from local_csv import train_pair
    from hashlib import sha256

    archive = root.parent / "Chuyển máy.zip"
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        project, runs = train_pair(api)
        api.write("learning/data", "PUT", data={"completed": True, "quiz_answer": 0})
        progress = api.get("learning").json()
        saved = api.job("system/backup")
        archive.write_bytes(
            api.get("system/backups/" + saved["id"] + "/download").body()
        )
        digest = sha256(archive.read_bytes()).hexdigest()
        assert saved["result"]["sha256"] == digest
    destination = root.parent / "Kho khôi phục"
    with studio(python, root.parent / "empty-B", free_port(), local=True) as url:
        page.goto(url)
        api = LocalApi(page, url)
        nav(page, "Máy & cài đặt")
        card = page.locator(".restore-file")
        card.locator("input[type=file]").set_input_files(archive)
        card.get_by_label("SHA-256").fill("0" * 64)
        card.get_by_label("Tên thư mục mới", exact=False).fill(destination.name)
        check = card.get_by_role("button", name="Kiểm tra ZIP")
        check.click()
        expect(card.get_by_role("alert")).to_contain_text("không khớp")
        card.get_by_label("SHA-256").fill(digest)
        check.click()
        expect(card).to_contain_text(str(destination))
        assert not destination.exists()
        card.get_by_role("button", name="Hủy", exact=True).click()
        check.click()
        card.get_by_role("button", name="Xác nhận khôi phục").click()
        expect(card).to_contain_text("Đã khôi phục vào kho mới.", timeout=35000)
        assert not api.get("projects").json()
        assert not [d for d in api.get("datasets").json() if d["kind"] == "csv"]
        page.goto("about:blank")
    with studio(python, destination, free_port(), local=True) as url:
        restored = LocalApi(page, url)
        assert restored.get("projects").json() == [project]
        assert len(restored.get("projects/" + project["id"] + "/versions").json()) == 2
        assert restored.get("learning").json() == progress
        for run in runs:
            assert (
                restored.get("runs/" + run["id"]).json()["evaluation"]
                == run["evaluation"]
            )
        assert (
            restored.train(project)["manifest"]["dataset_hash"]
            == runs[0]["manifest"]["dataset_hash"]
        )
    assert sha256(archive.read_bytes()).hexdigest() == digest
    print(
        "PASS #90 file restore A via empty B to C, hashes, versions, lessons and retraining"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    python = str(args.python.absolute())
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        page = browser.new_page(viewport=DESKTOP, locale="vi-VN")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        dataset_library(page, python, Path(folder) / "Kho dữ liệu")
        notebook(page, python, Path(folder) / "notebook")
        offline_reports(page, python, Path(folder) / "reports")
        file_restore(page, python, Path(folder) / "A")
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
