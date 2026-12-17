"""Browser E2E check for #102: PyTorch tabular & 1D sequence ModelGraph templates, UI and export."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def check_run_history(page, events_url, scenario):
    expect(page.locator(".run-status .pill")).to_have_text("Hoàn tất", timeout=120000)
    log = page.locator(".training-main details pre").first
    expect(log).to_contain_text("COMPLETED", timeout=15000)
    recorded = page.evaluate("async url => (await fetch(url)).json()", events_url)
    displayed = [json.loads(line) for line in log.text_content().splitlines()]
    assert [event["seq"] for event in displayed] == [event["seq"] for event in recorded]
    points = [event["data"]["epoch"] for event in recorded if event["type"] == "metric"]
    assert points and points == [event["data"]["epoch"] for event in displayed if event["type"] == "metric"]
    expect(page.locator(".training-main .chart-caption")).to_have_count(0)
    print(f"PASS #103 kept all {len(recorded)} events including {len(points)} metrics after {scenario}")


def run_phase2_modelgraph_ui(page, url: str, tmp: Path) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    page.set_viewport_size(DESKTOP)
    page.goto(url)
    expect(page.get_by_role("heading", name="Dự án học máy của bạn")).to_be_visible(timeout=30000)

    # Expand demo gallery to verify PyTorch tabular/sequence/regression/skip templates
    page.get_by_role("button", name=re.compile(r"Xem cả \d+ mẫu")).click()
    mlp_card = page.locator(".demo-card").filter(has_text="Iris · PyTorch MLP")
    seq_card = page.locator(".demo-card").filter(has_text="Iris · Conv1D + GRU")
    reg_card = page.locator(".demo-card").filter(has_text="Diabetes · PyTorch Hồi quy")
    res_card = page.locator(".demo-card").filter(has_text="Iris · Residual Skip (Add)")
    expect(mlp_card).to_be_visible()
    expect(seq_card).to_be_visible()
    expect(reg_card).to_be_visible()
    expect(res_card).to_be_visible()

    # 1. Create Iris · PyTorch MLP
    mlp_card.click()
    expect(page.locator(".project-bar")).to_be_visible(timeout=20000)
    expect(page.locator(".dataset-card .pill")).to_have_text("TORCH · 1D/TABULAR")
    mode_select = page.get_by_label("Dạng đầu vào dữ liệu")
    expect(mode_select).to_have_value("tabular")

    # Test switching input_mode temporarily to sequence_lf and back to tabular
    mode_select.select_option("sequence_lf")
    expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)
    mode_select.select_option("tabular")
    expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)

    # 2. Check Model Lab inferred shapes
    nav(page, "Mô hình")
    expect(page.locator(".model-summary")).to_contain_text("Graph hợp lệ", timeout=15000)
    expect(page.locator(".content.studio")).to_contain_text('["B",4]')
    expect(page.locator(".content.studio")).to_contain_text('["B",3]')

    # 3. Train on PyTorch CPU -> Hoàn tất
    nav(page, "Huấn luyện")
    train_btn = page.get_by_role("button", name="Bắt đầu huấn luyện")
    expect(train_btn).to_be_enabled(timeout=15000)
    with page.expect_request("**/events?stream=true&after_seq=*") as stream:
        train_btn.click()
    events_url = stream.value.url.split("?")[0]
    # Leave the draft unsaved so Chromium asks before navigating away.
    nav(page, "Dữ liệu")
    page.get_by_label("train %", exact=True).fill("65")
    expect(page.locator(".diagnostics")).to_contain_text("95%")
    page.once("dialog", lambda dialog: dialog.dismiss())
    with page.expect_event("dialog") as prompt:
        page.evaluate("location.reload()")
    assert prompt.value.type == "beforeunload"
    page.get_by_label("validation %", exact=True).fill("20")
    expect(page.locator(".saved")).to_have_text("Đã lưu", timeout=15000)
    nav(page, "Huấn luyện")
    check_run_history(page, events_url, "cancelled unload")

    # 4. Evaluation Lab + TabularPredict single sample prediction
    nav(page, "Đánh giá")
    pred_box = page.locator(".tabular-predict")
    expect(pred_box).to_be_visible(timeout=15000)
    pred_box.get_by_label("sepal length (cm)").fill("5.1")
    pred_box.get_by_label("sepal width (cm)").fill("3.5")
    pred_box.get_by_label("petal length (cm)").fill("1.4")
    pred_box.get_by_label("petal width (cm)").fill("0.2")
    pred_box.get_by_role("button", name="Dự đoán mẫu").click()
    expect(pred_box.locator(".predicted-label")).to_be_visible(timeout=30000)

    # A finite CSV value beyond float32 range must not discard the other predictions.
    batch = page.locator("details.batch-predict")
    batch.locator("summary").click()
    batch.get_by_label("Tệp dự đoán").set_input_files({
        "name": "iris.csv",
        "mimeType": "text/csv",
        "buffer": (
            b"sepal length (cm),sepal width (cm),petal length (cm),petal width (cm)\n"
            b"5.1,3.5,1.4,0.2\n1e150,3.5,1.4,0.2\n6.7,3.0,5.2,2.3\n"
        ),
    })
    batch.get_by_role("button", name="Dự đoán theo lô").click()
    expect(batch).to_contain_text("Hoàn tất · 3/3", timeout=30000)
    with page.expect_download() as download:
        batch.get_by_role("button", name="Tải kết quả CSV").click()
    with download.value.path().open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["status"] for row in rows] == ["ok", "error", "ok"]
    assert rows[0]["label"] and rows[2]["label"]
    assert rows[1]["error"] == "Giá trị vượt giới hạn số của mô hình"

    # 5. Export Lab ZIP & inspect artifacts
    nav(page, "Xuất dự án")
    with page.expect_download() as download:
        page.get_by_role("button", name="Tải Python project").click()
    zip_path = tmp / "mlp-export.zip"
    download.value.save_as(zip_path)
    with ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        assert "artifacts/preprocessor.joblib" in names, names
        assert "artifacts/model.safetensors" in names, names
        assert "artifacts/sample.json" in names, names
        assert "artifacts/sample.npy" not in names, names

    # 6. Create Iris · Conv1D + GRU and train end-to-end
    nav(page, "Dự án của tôi")
    page.get_by_role("button", name=re.compile(r"Xem cả \d+ mẫu")).click()
    page.locator(".demo-card").filter(has_text="Iris · Conv1D + GRU").click()
    expect(page.locator(".project-bar")).to_be_visible(timeout=20000)
    nav(page, "Mô hình")
    expect(page.locator(".model-summary")).to_contain_text("Graph hợp lệ", timeout=15000)
    expect(page.locator(".content.studio")).to_contain_text('["B",1,4]')
    expect(page.locator(".content.studio")).to_contain_text('["B",8,4]')
    nav(page, "Huấn luyện")
    expect(page.get_by_role("button", name="Bắt đầu huấn luyện")).to_be_enabled(timeout=15000)
    stream_pattern = "**/events?stream=true&after_seq=*"
    page.route(stream_pattern, lambda route: route.abort("connectionreset"), times=1)
    with page.expect_request(stream_pattern) as interrupted:
        page.get_by_role("button", name="Bắt đầu huấn luyện").click()
    check_run_history(page, interrupted.value.url.split("?")[0], "SSE connection reset")

    # 7. Create Diabetes · PyTorch Hồi quy, break & one-click auto-fix shape, and train (#112)
    nav(page, "Dự án của tôi")
    page.get_by_role("button", name=re.compile(r"Xem cả \d+ mẫu")).click()
    page.locator(".demo-card").filter(has_text="Diabetes · PyTorch Hồi quy").click()
    expect(page.locator(".project-bar")).to_be_visible(timeout=20000)
    nav(page, "Mô hình")
    expect(page.locator(".model-summary")).to_contain_text("Graph hợp lệ", timeout=15000)
    expect(page.locator(".content.studio")).to_contain_text('["B",10]')
    expect(page.locator(".content.studio")).to_contain_text('["B",1]')
    # Select first Linear layer, intentionally corrupt in_features, and repair via Auto-fix shapes.
    page.locator(".react-flow__node").filter(has_text="Linear").first.click()
    in_feat = page.locator(".inspector").get_by_label("in_features")
    in_feat.fill("99")
    autofix_btn = page.get_by_role("button", name=re.compile(r"Tự động khớp shape"))
    expect(autofix_btn).to_be_visible(timeout=15000)
    autofix_btn.click()
    expect(page.locator(".model-summary")).to_contain_text("Graph hợp lệ", timeout=15000)
    nav(page, "Huấn luyện")
    expect(page.get_by_role("button", name="Bắt đầu huấn luyện")).to_be_enabled(timeout=15000)
    page.get_by_role("button", name="Bắt đầu huấn luyện").click()
    expect(page.locator(".run-status .pill")).to_have_text("Hoàn tất", timeout=120000)
    nav(page, "Đánh giá")
    expect(page.locator(".content.studio")).to_contain_text("RMSE", timeout=15000)

    assert not errors, f"Uncaught page errors: {errors}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()

    with TemporaryDirectory(prefix="laila-102-ui-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        with studio(str(args.python.absolute()), tmp / "ws", free_port(), local=True) as url:
            with sync_playwright() as pw:
                browser = launch_browser(pw, args)
                try:
                    page = browser.new_page(viewport=DESKTOP, locale="vi-VN", accept_downloads=True)
                    run_phase2_modelgraph_ui(page, url, tmp)
                    print(f"PASS #102 phase2_modelgraph_ui ({args.browser})")
                finally:
                    browser.close()


if __name__ == "__main__":
    main()
