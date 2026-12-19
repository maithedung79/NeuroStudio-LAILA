"""Verify local drafts, CSV training and recovery on an installed wheel."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, expect, sync_playwright

from local_api import LocalApi, stable_interception
from local_csv import csv_roundtrip
from local_import import csv_import_checks
from local_offline import offline_bundle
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


def lose_write(page, name, handler=reject_save):
    page.route("**/api/v1/projects/*", handler)
    page.get_by_role("button", name="Đổi tên dự án").click()
    page.locator("#project-name").fill(name)
    page.locator("#project-name").press("Enter")
    expect(page.locator(".local-draft")).to_be_visible()
    page.unroute("**/api/v1/projects/*", handler)


def download_draft(page, container):
    with page.expect_download() as download:
        container.get_by_role("button", name="Tải JSON").press("Enter")
    return json.loads(download.value.path().read_text(encoding="utf-8"))


def drafts(page, url):
    page.locator(".demo-card").first.click()
    expect(page.locator(".studio")).to_be_visible()
    lose_write(page, "Gặp lỗi mạng")
    assert download_draft(page, page.locator(".local-draft"))["name"] == "Gặp lỗi mạng"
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


def switch_with_draft(page, url):
    trigger = page.get_by_role("combobox", name="Chọn dự án")
    original = next(
        p for p in projects(page) if p["project"]["name"] == trigger.inner_text()
    )
    other = next(p for p in projects(page) if p["id"] != original["id"])

    def switch():
        trigger.press("ArrowDown")
        page.get_by_role("option", name=other["project"]["name"]).click()

    peer = page.context.new_page()
    peer.goto(url)
    peer.locator(".open-project").filter(has_text=other["project"]["name"]).click()
    expect(peer.locator(".studio")).to_be_visible()
    nav(peer, "Huấn luyện")
    peer.get_by_role("button", name="Bắt đầu huấn luyện").click()
    expect(peer.locator(".run-status .pill")).to_have_text("Hoàn tất", timeout=60000)
    expect(peer.locator(".training-main details pre").first).to_contain_text(
        '"state":"COMPLETED"', timeout=15000
    )
    trained_run = peer.locator(".run-status h2").inner_text()
    nav(peer, "Dự án của tôi")
    peer.locator(".open-project").filter(has_text=original["project"]["name"]).click()
    rename(peer, "Phiên bản tab hai")
    peer.close()
    rename(page, "Cần giữ tab một", conflict=True)
    before = {p["id"]: p for p in projects(page)}
    assert before[original["id"]]["revision"] == original["revision"] + 1
    assert before[original["id"]]["project"]["name"] == "Phiên bản tab hai"
    assert before[other["id"]] == other
    switch()
    expect(page.locator(".saved")).to_have_text("Xung đột")
    nav(page, "Dự án của tôi")
    page.locator(".open-project").filter(has_text=other["project"]["name"]).click()
    expect(page.locator(".saved")).to_have_text("Xung đột")
    nav(page, "Quản lý tác vụ")
    page.get_by_label("Lọc tác vụ").select_option("all")
    page.locator(".task-manager").get_by_role("button", name="Mở", exact=True).click()
    expect(page.locator(".saved")).to_have_text("Xung đột")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.get_by_role("button", name="Tải lại bản mới").click()
    assert (
        download_draft(page, page.locator(".save-conflict"))["name"]
        == "Cần giữ tab một"
    )
    page.reload()
    recovery = page.get_by_role("dialog", name="Khôi phục bản nháp")
    expect(recovery).to_contain_text("Cần giữ tab một")
    recovery.get_by_role("button", name="Lưu thành bản sao").click()
    expect(recovery).to_have_count(0)
    copy_name = "Cần giữ tab một (bản sao)"
    expect(trigger).to_have_text(copy_name)
    saved = {p["id"]: p for p in projects(page)}
    assert all(saved[key] == value for key, value in before.items())
    (copy_id,) = saved.keys() - before.keys()
    assert saved[copy_id]["project"]["name"] == copy_name

    train = page.get_by_label("train %", exact=True)
    initial = train.input_value()

    # A delayed project read must not discard an edit made after selecting B.
    def edit_during_read(route):
        train.fill("51")
        route.continue_()

    page.route("**/api/v1/projects/" + other["id"], edit_during_read, times=1)
    switch()
    expect(page.get_by_text("Bản nháp vừa thay đổi.", exact=False)).to_be_visible()
    switch()
    expect(train).to_have_value("51")
    expect(trigger).to_have_text(copy_name)
    expect(page.locator(".saved")).to_have_text("Chưa lưu")
    # An invalid split used to leave only two failed save actions after refresh.
    page.reload()
    expect(recovery).to_contain_text(copy_name)
    restore = recovery.get_by_role("button", name="Lưu vào dự án")
    expect(restore).to_be_disabled()
    expect(recovery.get_by_role("button", name="Lưu thành bản sao")).to_be_disabled()
    repair = recovery.get_by_label("train %", exact=True)
    expect(repair).to_have_value("51")
    assert download_draft(page, recovery)["data"]["train"] == 0.51
    repair.fill(initial)
    restore.click()
    expect(recovery).to_have_count(0)
    expect(trigger).to_have_text(copy_name)
    repaired = {p["id"]: p for p in projects(page)}
    assert repaired[copy_id]["project"] == saved[copy_id]["project"]
    assert all(repaired[key] == value for key, value in before.items())
    saved = repaired
    switch()
    expect(trigger).to_have_text(other["project"]["name"])
    # The project name changes before the remembered Training lab restores
    # the peer's run. Verify its history before reloading the document.
    expect(page.locator(".run-status h2")).to_have_text(trained_run, timeout=15000)
    expect(page.locator(".training-main details pre").first).to_contain_text(
        '"state":"COMPLETED"', timeout=15000
    )
    page.reload()
    expect(page.locator(".open-project")).to_have_count(len(saved))
    assert {p["id"]: p for p in projects(page)} == saved
    page.locator(".open-project").filter(has_text=copy_name).click()
    expect(trigger).to_have_text(copy_name)
    print("PASS project switching preserves conflicting and invalid drafts")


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


def delay_project_ack(page, path):
    """Hold only the matching POST response after the real server has committed it.

    WebKit may release intercepted routes on unroute, including simultaneous GETs.
    Delay delivery to the UI instead, leaving all browser network requests intact.
    """
    page.evaluate("""path => {
        const original = window.fetch;
        const gate = {};
        window.projectAck = gate;
        const ready = new Promise(resolve => { gate.release = resolve; });
        window.fetch = async function(input, options) {
            const request = new Request(input, options);
            if (request.method !== 'POST' || new URL(request.url).pathname !== path)
                return original.call(window, input, options);
            window.fetch = original;
            const response = await original.call(window, input, options);
            gate.status = response.status;
            gate.body = await response.clone().json();
            await ready;
            return response;
        };
    }""", path)


def committed_project(page):
    page.wait_for_function("() => window.projectAck.body !== undefined")
    assert page.evaluate("window.projectAck.status") == 200
    return page.evaluate("window.projectAck.body")


def edit_during_duplicate(page, python, root):
    """A clone acknowledged after returning to Data must not clear the new draft."""
    with studio(python, root / "duplicate", free_port(), local=True) as url:
        api = LocalApi(page, url)
        original = api.write("projects", data=api.get("templates").json()["iris"])
        page.goto(url)
        page.locator(".open-project").click()
        nav(page, "Xuất dự án")
        delay_project_ack(page, "/api/v1/projects/" + original["id"] + "/clone")
        page.get_by_role("button", name="Nhân bản dự án", exact=True).click()
        copied = committed_project(page)
        for _ in range(4):
            page.locator(".bottom-nav").get_by_role("button", name="Quay lại").click()
        train = page.get_by_label("train %", exact=True)
        train.fill("51")  # Invalid split stays local until the user finishes editing.
        expect(page.locator(".saved")).to_have_text("Chưa lưu")
        page.evaluate("window.projectAck.release()")
        expect(page.get_by_role("combobox", name="Chọn dự án")).to_be_enabled()
        expect(train).to_have_value("51")
        saved = {p["id"]: p for p in projects(page)}
        assert saved == {original["id"]: original, copied["id"]: copied}
        page.reload()
        recovery = page.get_by_role("dialog", name="Khôi phục bản nháp")
        draft = download_draft(page, recovery)
        assert draft["name"] == original["project"]["name"]
        assert draft["data"]["train"] == 0.51
        page.goto("about:blank")
    print("PASS #77 editing during ordinary duplication keeps the original draft")


def edit_during_recovery(page, python, root):
    for deleted in (False, True):
        with studio(python, root / ("trash" if deleted else "changed"), free_port(), local=True) as url:
            api = LocalApi(page, url)
            project = api.get("templates").json()["iris"]
            original = api.write("projects", data=project)
            path = "projects/" + original["id"]
            page.goto(url)
            page.locator(".open-project").click()
            expect(page.locator(".studio")).to_be_visible()
            if deleted:
                api.write(path, method="DELETE", data={"revision": 1})
            else:
                api.write(path, method="PUT", data={"revision": 1, "project": {**project, "name": "Tab 2"}})
            train = page.get_by_label("train %", exact=True)
            validation = page.get_by_label("validation %", exact=True)
            # Downloads/peer tabs can leave WebKit's autosave timer in the background.
            page.bring_to_front()
            page.wait_for_function("document.visibilityState === 'visible'")
            try:
                with page.expect_response(lambda r: r.url.endswith(path) and r.request.method == "PUT") as saved:
                    train.fill("65")
                    validation.fill("20")
                    expect(page.locator('.split-inputs + p')).to_contain_text('100%')
            except PlaywrightTimeoutError as error:
                state = page.evaluate("""() => ({visibility: document.visibilityState,
                    splits: [...document.querySelectorAll('.split-inputs input')].map(input => ({
                        label: input.getAttribute('aria-label'), value: input.value, disabled: input.disabled})),
                    saved: document.querySelector('.saved')?.textContent,
                    splitState: document.querySelector('.split-inputs + p')?.textContent})""")
                raise AssertionError(f"Recovery autosave response missing: {state}") from error
            assert saved.value.status == (404 if deleted else 409)
            warning = page.locator(".save-conflict")
            delay_project_ack(page, "/api/v1/projects")
            warning.get_by_role("button", name="Lưu thành bản sao").click()
            copied = committed_project(page)
            assert copied["project"]["data"]["train"] == 0.65
            train.fill("60")
            validation.fill("25")
            page.evaluate("window.projectAck.release()")
            expect(page.locator(".banner.notice")).to_contain_text("Đã tạo bản sao")
            expect(page.locator(".saved")).to_have_text("Xung đột")
            assert download_draft(page, warning)["data"]["train"] == 0.60
            page.reload()
            recovery = page.get_by_role("dialog", name="Khôi phục bản nháp")
            draft = download_draft(page, recovery)
            assert draft["data"]["train"] == 0.60 and draft["data"]["validation"] == 0.25
            copies = [p for p in projects(page) if p["id"] != original["id"]]
            assert len(copies) == 1 and copies[0]["project"]["data"]["train"] == 0.65
            page.goto("about:blank")
    print("PASS #77 edits survive delayed copy acknowledgement after conflict and trash")


def interrupted_recovery(page, url):
    def lose_response(route):
        if route.request.method == "PUT":
            assert route.fetch().status == 200
            route.abort()
        else:
            route.continue_()

    page.locator(".demo-card").first.click()
    expect(page.locator(".studio")).to_be_visible()
    lose_write(page, "Đã ghi nhưng mất phản hồi", lose_response)
    page.reload()
    original = page.locator(".open-project").filter(
        has_text="Đã ghi nhưng mất phản hồi"
    )
    expect(original).to_be_visible()
    recovery = page.get_by_role("dialog", name="Khôi phục bản nháp")
    expect(recovery).to_have_count(0)
    original.click()
    lose_write(page, "Bản đang khôi phục")
    page.reload()
    save = recovery.get_by_role("button", name="Lưu vào dự án")
    expect(save).to_be_visible()

    # The original changes after the dialog checked its revision.
    peer = page.context.new_page()
    peer.goto(url)
    peer.locator(".open-project").filter(has_text="Đã ghi nhưng mất phản hồi").click()
    rename(peer, "Đã lưu ở tab thứ hai")
    with page.expect_response(lambda r: r.request.method == "PUT") as response:
        save.click()
    assert response.value.status == 409
    expect(save).to_have_count(0)
    assert download_draft(page, recovery)["name"] == "Bản đang khôi phục"
    recovery.get_by_role("button", name="Lưu thành bản sao").click()
    expect(recovery).to_have_count(0)
    expect(page.locator(".studio")).to_be_visible()
    names = {p["project"]["name"] for p in projects(page)}
    assert {"Đã lưu ở tab thứ hai", "Bản đang khôi phục (bản sao)"} <= names
    peer.close()
    print("PASS lost acknowledgement and revision change during recovery")


def storage_conflict(page, url):
    page.reload()
    peer = page.context.new_page()
    peer.goto(url)
    for tab in (page, peer):
        tab.locator(".open-project").filter(has_text="Đã lưu ở tab thứ hai").click()
        expect(tab.locator(".studio")).to_be_visible()
    rename(peer, "Giữ nguyên bản này")
    peer.close()
    before = projects(page)
    page.set_viewport_size(SMALL)
    page.evaluate("""() => {
        const setItem = Storage.prototype.setItem;
        Storage.prototype.setItem = function(key, value) {
            if (this === sessionStorage) throw new DOMException('Full', 'QuotaExceededError');
            return setItem.call(this, key, value);
        };
    }""")
    rename(page, "Bản nháp khi hết chỗ", conflict=True)
    page.get_by_role("combobox", name="Chọn dự án").click()
    page.locator('#project-options [aria-selected="false"]').first.click()
    expect(page.locator(".saved")).to_have_text("Xung đột")
    warning = page.locator(".save-conflict")
    expect(warning).to_contain_text("Trình duyệt không giữ được bản nháp")
    fits(page)
    expect(warning.get_by_role("button", name="Tải JSON")).to_be_in_viewport()
    draft = download_draft(page, warning)
    source = next(
        p["project"] for p in before if p["project"]["name"] == "Giữ nguyên bản này"
    )
    assert draft == {**source, "name": "Bản nháp khi hết chỗ"}
    assert projects(page) == before
    warning.get_by_role("button", name="Lưu thành bản sao").click()
    expect(warning).to_have_count(0)
    page.reload()
    saved = [p["project"] for p in projects(page)]
    assert source in saved and {**draft, "name": draft["name"] + " (bản sao)"} in saved
    print("PASS 320px JSON download and copy during a conflict with full tab storage")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument(
        "--offline-zip",
        type=Path,
        help="Build and download a new tabular ZIP through the UI (requires internet)",
    )
    browser_options(parser)
    args = parser.parse_args()
    if args.offline_zip and any(
        path.exists() or path.is_symlink()
        for path in (args.offline_zip, Path(str(args.offline_zip) + ".sha256"))
    ):
        parser.error("Choose a new path for --offline-zip")
    python = str(args.python.absolute())
    with TemporaryDirectory(prefix="laila-personal-") as temp, sync_playwright() as pw:
        root = Path(temp) / "Kho cá nhân"
        browser = launch_browser(pw, args)
        context = browser.new_context(
            viewport=DESKTOP, accept_downloads=True, locale="vi-VN"
        )
        errors = []
        stage = "startup"

        def observe(tab):
            tab.on("pageerror", lambda error: errors.append((stage, str(error))))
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
        # Keep the network interceptor alive across one-shot handlers and navigation.
        # In particular, unroute must not release an unrelated in-flight WebKit save.
        with stable_interception(page):
            with studio(python, root, free_port(), local=True) as url:
                verify_assets(url)
                page.goto(url)
                stage = "drafts"
                drafts(page, url)
                stage = "switch_with_draft"
                switch_with_draft(page, url)
                stage = "duplicate_after_failed_save"
                duplicate_after_failed_save(page)
                stage = "interrupted_recovery"
                interrupted_recovery(page, url)
                stage = "storage_conflict"
                storage_conflict(page, url)
                if args.offline_zip:
                    stage = "offline_bundle"
                    offline_bundle(page, url, args.offline_zip)
                page.goto("about:blank")
            stage = "edit_during_duplicate"
            edit_during_duplicate(page, python, Path(temp).resolve())
            stage = "edit_during_recovery"
            edit_during_recovery(page, python, Path(temp).resolve())
            stage = "csv_import_checks"
            csv_import_checks(page, python, Path(temp).resolve())
            stage = "csv_roundtrip"
            csv_roundtrip(page, python, Path(temp).resolve())
        assert not errors, errors
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
