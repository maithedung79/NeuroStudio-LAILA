"""Browser regression checks for modularized Task Studio across all 8 tasks (#104)."""

from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from web_journey import DESKTOP, SMALL, browser_options, free_port, launch_browser, nav, studio


def _assert_no_horizontal_overflow(page, label: str) -> None:
    metrics = page.evaluate(
        "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
    )
    assert metrics["sw"] <= metrics["cw"] + 2, f"Horizontal overflow on {label}: {metrics}"


def run_task_studio_ui(page, url: str) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    page.set_viewport_size(DESKTOP)
    page.goto(url)
    expect(page.get_by_role("heading", name="Dự án học máy của bạn")).to_be_visible(timeout=30000)

    # Open Task Studio via navigation and verify keyboard focus moves through controls.
    nav(page, "Bài toán chuyên sâu")
    studio_root = page.locator(".task-studio")
    expect(studio_root).to_be_visible(timeout=20000)
    expect(studio_root.get_by_role("heading", name="Huấn luyện theo bài toán")).to_be_visible()

    task_select = studio_root.get_by_label("Bài toán", exact=True)
    model_select = studio_root.get_by_label("Mô hình", exact=True)
    dataset_select = studio_root.get_by_label("Dataset", exact=True)
    expect(task_select).to_be_visible()
    expect(model_select).to_be_visible()
    expect(dataset_select).to_be_visible()

    # Verify keyboard Tab moves focus predictably from task select -> model select -> dataset select.
    task_select.focus()
    assert page.evaluate("() => document.activeElement?.getAttribute('aria-label')") == "Bài toán"
    page.keyboard.press("Tab")
    assert page.evaluate("() => document.activeElement?.getAttribute('aria-label')") == "Mô hình"
    page.keyboard.press("Tab")
    assert page.evaluate("() => document.activeElement?.getAttribute('aria-label')") == "Dataset"

    # Switch across all 8 advanced tasks and verify task-specific controls & upload affordances.
    task_checks = [
        ("segmentation", "Kiểu mask", "Nhập dataset ZIP"),
        ("image_classification", "Kích thước ảnh", "Nhập dataset ZIP"),
        ("detection", "Kích thước ảnh", "Nhập dataset ZIP"),
        ("image_reconstruction", "Latent size", "Nhập dataset ZIP"),
        ("text_classification", "Số token tối đa", "Nhập CSV hoặc ZIP"),
        ("text_generation", "Số token tối đa", "Nhập dataset ZIP"),
        ("audio_classification", "Thiết bị huấn luyện", "Nhập dataset ZIP"),
        ("time_series", "Time-series CSV", None),
    ]
    for task_id, expected_label, expected_upload_btn in task_checks:
        task_select.select_option(task_id)
        expect(task_select).to_have_value(task_id)
        expect(studio_root.get_by_label(expected_label)).to_be_visible()
        if expected_upload_btn is not None:
            expect(studio_root.get_by_role("button", name=expected_upload_btn)).to_be_visible()
        else:
            expect(studio_root.get_by_role("button", name="Nhập dataset ZIP")).to_have_count(0)
        _assert_no_horizontal_overflow(page, f"task-{task_id}-1440-vi")

    # Verify missing-PyTorch warning banner (when PyTorch isn't installed) navigates to local setup.
    warning = studio_root.locator(".banner.warning")
    if warning.count() > 0:
        expect(warning.first).to_be_visible()
        warning.first.get_by_role("button", name="Mở cài đặt môi trường").click()
        expect(page.locator(".breadcrumb")).to_contain_text("Cài đặt cục bộ", timeout=15000)
        nav(page, "Bài toán chuyên sâu")
        expect(studio_root).to_be_visible(timeout=15000)

    # Check EN localization and 320px narrow viewport layout without horizontal overflow.
    page.locator("button.language-toggle").click()
    expect(studio_root.get_by_role("heading", name="Train by task")).to_be_visible()
    page.set_viewport_size(SMALL)
    _assert_no_horizontal_overflow(page, "task-studio-320-en")

    page.goto("about:blank")
    assert not errors, f"Uncaught page errors: {errors}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()

    with TemporaryDirectory(prefix="laila-task-studio-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        with studio(str(args.python.absolute()), tmp / "ws", free_port(), local=True) as url:
            with sync_playwright() as pw:
                browser = launch_browser(pw, args)
                try:
                    page = browser.new_page(viewport=DESKTOP, locale="vi-VN")
                    run_task_studio_ui(page, url)
                    print(f"PASS #104 local_task_studio_ui ({args.browser}): 8 tasks, keyboard, setup banner, VI/EN, 1440px/320px")
                finally:
                    browser.close()


if __name__ == "__main__":
    main()
