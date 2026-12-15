"""Verify personal-mode recovery using a wheel, disposable data and a real browser."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from web_journey import (
    API,
    DESKTOP,
    SMALL,
    browser_options,
    fits,
    free_port,
    launch_browser,
    nav,
    rename,
    studio,
    verify_assets,
)


def projects(page):
    return page.evaluate("async () => (await fetch('/api/v1/projects')).json()")


def reject_save(route):
    if route.request.method == "PUT":
        route.abort()
    else:
        route.continue_()


def lose_write(page, name):
    page.route("**/api/v1/projects/*", reject_save)
    page.get_by_role("button", name="Đổi tên dự án").click()
    page.locator("#project-name").fill(name)
    page.locator("#project-name").press("Enter")
    expect(page.locator(".local-draft")).to_be_visible()
    page.unroute("**/api/v1/projects/*", reject_save)


def drafts(page, url):
    page.locator(".demo-card").first.click()
    expect(page.locator(".studio")).to_be_visible()
    lose_write(page, "Gặp lỗi mạng")
    with page.expect_download() as download:
        page.locator(".local-draft").get_by_role("button", name="Tải JSON").click()
    assert (
        json.loads(download.value.path().read_text(encoding="utf-8"))["name"]
        == "Gặp lỗi mạng"
    )
    page.get_by_role("button", name="Thử lưu lại").click()
    expect(page.locator(".saved")).to_have_text("Đã lưu")
    expect(page.locator(".local-draft")).to_have_count(0)
    assert projects(page)[0]["project"]["name"] == "Gặp lỗi mạng"
    lose_write(page, "Sau tải lại")
    page.reload()
    recovery = page.get_by_role("dialog", name="Khôi phục bản nháp")
    expect(recovery).to_contain_text("Sau tải lại")
    recovery.get_by_role("button", name="Lưu vào dự án").click()
    expect(recovery).to_have_count(0)
    expect(page.locator(".studio")).to_be_visible()
    assert projects(page)[0]["project"]["name"] == "Sau tải lại"
    peer = page.context.new_page()
    peer.goto(url)
    peer.locator(".open-project").first.click()
    expect(peer.locator(".studio")).to_be_visible()
    lose_write(page, "Bản mất kết nối")
    rename(peer, "Đã sửa ở tab khác")
    peer.close()
    page.set_viewport_size(SMALL)
    page.reload()
    expect(recovery).to_be_visible()
    expect(recovery.get_by_role("button", name="Lưu vào dự án")).to_have_count(0)
    fits(page)
    recovery.get_by_role("button", name="Lưu thành bản sao").click()
    expect(recovery).to_have_count(0)
    expect(page.locator(".studio")).to_be_visible()
    names = {entry["project"]["name"] for entry in projects(page)}
    assert names == {"Đã sửa ở tab khác", "Bản mất kết nối (bản sao)"}, names
    page.set_viewport_size(DESKTOP)
    page.reload()
    expect(page.locator(".open-project")).to_have_count(2)
    expect(recovery).to_have_count(0)
    page.locator(".open-project").first.click()
    expect(page.locator(".studio")).to_be_visible()
    print("PASS draft download, retry, refresh, competing tabs and copy at 320px")


def duplicate_after_failed_save(page):
    before = projects(page)
    name = "Cấu hình mới chưa đồng bộ"
    lose_write(page, name)
    nav(page, "Xuất dự án")
    duplicate = page.get_by_role("button", name="Nhân bản dự án", exact=True)

    # A second failed save must leave the draft open and create no stale clone.
    page.route("**/api/v1/projects/*", reject_save)
    with page.expect_request(
        lambda req: API + "projects/" in req.url and req.method in {"PUT", "POST"}
    ) as first:
        duplicate.click()
    assert first.value.method == "PUT", "Must save edits before cloning"
    expect(duplicate).to_be_enabled()
    expect(page.locator(".local-draft")).to_be_visible()
    assert projects(page) == before
    page.unroute("**/api/v1/projects/*", reject_save)

    with page.expect_response(lambda r: r.url.endswith("/clone")) as cloned:
        duplicate.click()
    assert cloned.value.status == 200
    copy_id = cloned.value.json()["id"]
    expect(page.locator(".local-draft")).to_have_count(0)
    expect(page.locator(".saved")).to_have_text("Đã lưu")
    page.reload()
    expect(page.locator(".open-project")).to_have_count(len(before) + 1)
    expect(page.get_by_role("dialog", name="Khôi phục bản nháp")).to_have_count(0)
    saved = {p["id"]: p for p in projects(page)}
    source_id = first.value.url.rsplit("/", 1)[-1]
    source = saved[source_id]
    original = next(p for p in before if p["id"] == source_id)
    assert source["revision"] == original["revision"] + 1
    assert source["project"]["name"] == name
    assert saved[copy_id]["project"] == {
        **source["project"],
        "name": name + " (bản sao)",
    }
    print("PASS export waits for save and duplicates the latest project")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    python = str(args.python.absolute())
    with TemporaryDirectory(prefix="laila-personal-") as temp, sync_playwright() as pw:
        root = Path(temp) / "Kho cá nhân"
        browser = launch_browser(pw, args)
        context = browser.new_context(
            viewport=DESKTOP, accept_downloads=True, locale="vi-VN"
        )
        errors = []

        def observe(tab):
            tab.on("pageerror", lambda error: errors.append(str(error)))
            tab.on(
                "response",
                lambda res: errors.append(res.status) if res.status >= 500 else None,
            )
            tab.on(
                "request",
                lambda req: errors.append("account request")
                if API + "auth/" in req.url
                else None,
            )

        context.on("page", observe)
        page = context.new_page()
        with studio(python, root, free_port(), local=True) as url:
            verify_assets(url)
            page.goto(url)
            drafts(page, url)
            duplicate_after_failed_save(page)
            page.goto("about:blank")
        assert not errors, errors
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
