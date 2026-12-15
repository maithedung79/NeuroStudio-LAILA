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


def notebook(page, python, root):
    from local_csv import train_pair, compare

    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        project, runs = train_pair(api)
        page.goto(url)
        compare(page, runs)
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
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
