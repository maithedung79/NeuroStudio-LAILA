"""Browser cross-engine A11y, responsive 1440px/320px, theme, VI/EN, and help/diagnostics checks (#66, #67)."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from web_journey import DESKTOP, browser_options, free_port, launch_browser, studio


def check_upgrade_guide(page, url: str, output: Path) -> None:
    """Receipt parsing never sends a file or invokes a maintenance API (#141)."""
    output.mkdir(parents=True, exist_ok=True)
    _open_nav(page, "System & setup")
    guide = page.locator(".upgrade-guide")
    expect(guide.get_by_role("heading", name="Update the application safely")).to_be_visible(timeout=30000)
    status = page.request.get(url + "/api/v1/system/status").json()
    page.wait_for_load_state("networkidle")  # Exclude setup's initial diagnostics request.
    changes = []
    page.on("request", lambda request: changes.append(request.method + " " + request.url.split("/api/v1/")[-1])
            if request.url.startswith(url + "/api/") and request.method not in {"GET", "HEAD"} else None)
    picker = guide.locator("input[type=file]")
    receipt = dict(schema_version=1, operation_id="a" * 32, status="verified",
                   previous_build_id="0.0.1b1+aaaaaaaaaaaa", build_id=status["build"]["build_id"],
                   profile=status.get("installation_profile") or "tabular", engine_ready=True,
                   workspace_digest=hashlib.sha256(status["data_directory"].encode()).hexdigest(),
                   backup_sha256="b" * 64, release_sequence=2)

    def choose(value):
        picker.set_input_files(dict(name="receipt.json", mimeType="application/json",
                                    buffer=json.dumps(value).encode()))

    choose({**receipt, "build_id": "0.0.1b1+ffffffffffff"})
    expect(guide.locator(".upgrade-comparison")).to_contain_text("Build ID: Different")
    guide.screenshot(path=str(output / "upgrade-receipt-different.png"))
    choose(receipt)
    expect(guide.locator(".upgrade-comparison")).to_contain_text("Build ID: Matches")
    expect(guide.locator(".upgrade-comparison")).to_contain_text("Copied workspace location: Matches")
    guide.screenshot(path=str(output / "upgrade-receipt-match.png"))
    page.evaluate("""() => {
        window.originalFileText = File.prototype.text;
        File.prototype.text = function() {
            return this.name === 'stale.json' ? new Promise(resolve => { window.finishStaleReceipt = resolve; })
                : window.originalFileText.call(this);
        };
    }""")
    picker.set_input_files(dict(name="stale.json", mimeType="application/json", buffer=b"{}"))
    choose(receipt)
    expect(guide.locator(".upgrade-comparison")).to_contain_text("Build ID: Matches")
    page.evaluate("text => window.finishStaleReceipt(text)", json.dumps({**receipt, "build_id": "0.0.1b1+ffffffffffff"}))
    expect(guide.locator(".upgrade-comparison")).to_contain_text("Build ID: Matches")
    page.evaluate("() => { File.prototype.text = window.originalFileText; }")
    choose({**receipt, "workspace_digest": "f" * 64, "profile": "cpu"})
    expect(guide.locator(".upgrade-comparison")).to_contain_text("Copied workspace location: Different")
    for bad in ({**receipt, "schema_version": 9}, {**receipt, "build_id": "<img src=x onerror=alert(1)>"}):
        choose(bad)
        expect(guide.get_by_role("alert")).to_contain_text("unsupported format")
        expect(guide.locator(".upgrade-comparison")).to_have_count(0)
    picker.set_input_files(dict(name="large.json", mimeType="application/json", buffer=b" " * 65537))
    expect(guide.get_by_role("alert")).to_be_visible()
    picker.set_input_files([])
    expect(guide).to_contain_text("No receipt loaded")
    expect(guide.get_by_role("alert")).to_have_count(0)

    guide.get_by_text("Before closing: checklist and offline commands", exact=True).press("Enter")
    textarea = guide.locator("textarea")
    expect(textarea).to_be_visible()
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: undefined})")
    guide.get_by_role("button", name="Copy guide", exact=True).click()
    expect(guide).to_contain_text("Clipboard blocked")
    expect(textarea).to_be_focused()
    assert textarea.evaluate("element => element.selectionEnd - element.selectionStart") > 100
    with page.expect_download() as event:
        guide.get_by_role("button", name="Save offline guide").click()
    text = event.value.path().read_text(encoding="utf-8")
    assert "CAN_DIEN" in text and "OLD APP + OLD WORKSPACE" in text
    assert status["data_directory"] not in text
    assert str(Path.home()) not in text
    static_text = page.request.get(url + "/upgrade-guide.txt").text()
    assert "ỨNG DỤNG CŨ + KHO CŨ" in static_text and "OLD APP + OLD WORKSPACE" in static_text
    for width in (1440, 320):
        page.set_viewport_size({"width": width, "height": 900})
        for index in range(3):
            page.locator(".appearance-switch button").nth(index).click()
            _assert_no_horizontal_overflow(page, f"upgrade-{width}-theme-{index}")
        guide.screenshot(path=str(output / f"upgrade-{width}-en.png"))
    # Language changes retain the selected context and keep the guide readable.
    page.locator("button.language-toggle").click()
    expect(guide).to_contain_text("Nâng cấp ứng dụng an toàn")
    expect(textarea).to_have_value(__import__("re").compile("NÂNG CẤP ỨNG DỤNG"))
    guide.screenshot(path=str(output / "upgrade-320-vi.png"))
    assert not changes, f"Guide created mutations: {changes}"
    page.locator("button.language-toggle").click()
    _open_nav(page, "About LAILA")
    _open_nav(page, "System & setup")
    expect(page.locator(".upgrade-guide")).to_contain_text("No receipt loaded")


def check_upgrade_status_states(page, url: str) -> None:
    """Component contract: local task count and package profile are independent of engine/queue."""
    scenario = dict(local_active_jobs=1, installation_profile="tabular", engine_profile=None, queue=None)
    def status_route(route):
        response = route.fetch()
        value = response.json()
        value.update(scenario)
        route.fulfill(response=response, json=value)
    page.route("**/api/v1/system/status", status_route)
    actual = page.request.get(url + "/api/v1/system/status").json()
    receipt = dict(schema_version=1, operation_id="e" * 32, status="verified",
                   previous_build_id="0.0.1b1+aaaaaaaaaaaa", build_id=actual["build"]["build_id"],
                   profile="tabular", engine_ready=True, backup_sha256="b" * 64, release_sequence=2,
                   workspace_digest=hashlib.sha256(actual["data_directory"].encode()).hexdigest())
    for active in (1, 0):
        scenario.update(local_active_jobs=active, engine_profile=None if active else "cpu")
        page.reload()
        _open_nav(page, "System & setup")
        guide = page.locator(".upgrade-guide")
        expect(guide).to_contain_text("1 active — wait before stopping" if active else "No active tasks reported")
        guide.locator("input[type=file]").set_input_files(dict(name="receipt.json", mimeType="application/json", buffer=json.dumps(receipt).encode()))
        expect(guide.locator(".upgrade-comparison")).to_contain_text("Installation profile: Matches")
        if not active:
            expect(guide.locator("dl")).to_contain_text("cpu")
    page.unroute("**/api/v1/system/status", status_route)


def _assert_no_horizontal_overflow(page, label: str) -> None:
    metrics = page.evaluate(
        "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
    )
    assert metrics["sw"] <= metrics["cw"] + 2, f"Horizontal overflow on {label}: {metrics}"


def _open_nav(page, name: str) -> None:
    nav_btn = page.get_by_role("navigation").get_by_role("button", name=name)
    if nav_btn.count() > 0 and nav_btn.first.is_visible():
        nav_btn.first.click()
        return
    # Narrow viewport uses the accessible navigation drawer
    page.locator("button.open-drawer").click()
    drawer = page.locator("dialog.nav-drawer")
    expect(drawer).to_be_visible()
    drawer.get_by_role("button", name=name).first.click()
    expect(drawer).to_be_hidden()


def run_a11y_suite(page, url: str, tmp_dir: Path) -> None:
    errors: list[str] = []
    auth_calls: list[str] = []
    page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
    page.on(
        "request",
        lambda req: auth_calls.append(req.url) if "/api/v1/auth/" in req.url else None,
    )

    page.set_viewport_size(DESKTOP)
    page.goto(url)
    expect(page.get_by_role("heading", name="Dự án học máy của bạn")).to_be_visible(timeout=30000)

    # 1. Keyboard skip link -> #main-content
    skip = page.locator("a.skip-link")
    skip.focus()
    expect(skip).to_be_visible()
    page.keyboard.press("Enter")
    focused_id = page.evaluate("() => document.activeElement?.id || ''")
    assert focused_id == "main-content", f"Expected focus on #main-content, got {focused_id!r}"

    # 2. Create Iris demo so Studio screen is active and visit all 9 local screens in VI at 1440px
    page.locator(".demo-card").first.click()
    expect(page.locator(".project-bar")).to_be_visible(timeout=20000)
    _assert_no_horizontal_overflow(page, "studio-1440-vi")

    vi_screens = [
        ("Bài toán chuyên sâu", "Task Studio"),
        ("Khám phá dữ liệu", "Khám phá dữ liệu"),
        ("Học cùng LAILA", "Học cùng LAILA"),
        ("Quản lý tác vụ", "Quản lý tác vụ"),
        ("Máy & cài đặt", "Cài đặt cục bộ"),
        ("Hướng dẫn", "Hướng dẫn"),
        ("Về LAILA", "Về LAILA"),
        ("Dự án của tôi", "Dự án học máy của bạn"),
    ]
    for btn_name, expected_text in vi_screens:
        _open_nav(page, btn_name)
        expect(page.locator("main")).to_contain_text(expected_text, timeout=15000)
        _assert_no_horizontal_overflow(page, f"{btn_name}-1440-vi")

    # Verify breadcrumb on setup in VI local mode says "Cài đặt cục bộ" and check Local 8 setup panels
    _open_nav(page, "Máy & cài đặt")
    expect(page.locator(".breadcrumb")).to_contain_text("Cài đặt cục bộ")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Xuất chẩn đoán (không có dataset)", exact=True).press("Enter")
    report = downloaded.value
    assert report.suggested_filename == "neurostudio-diagnostics.json"
    contents = json.loads(report.path().read_text(encoding="utf-8"))
    assert contents["redacted"] is True
    assert str(tmp_dir) not in json.dumps(contents, ensure_ascii=False)

    readiness = page.locator(".offline-readiness")
    expect(readiness).to_be_visible()
    expect(readiness).to_contain_text("Dùng khi ngắt mạng")
    readiness.get_by_role("button", name="Kiểm tra ngoại tuyến").click()
    expect(readiness.locator("table")).to_be_visible(timeout=20000)
    restore = page.locator(".restore-file")
    expect(restore).to_be_visible()
    expect(restore).to_contain_text("Khôi phục từ tệp")
    _assert_no_horizontal_overflow(page, "setup-panels-1440-vi")

    # Verify Local 7 dataset library panel on Home in VI at 1440px
    _open_nav(page, "Dự án của tôi")
    dataset_lib = page.locator("details.dataset-library")
    expect(dataset_lib).to_be_visible()
    dataset_lib.locator("summary").click()
    expect(dataset_lib).to_contain_text("Tìm bộ dữ liệu")
    _assert_no_horizontal_overflow(page, "dataset-library-1440-vi")
    dataset_lib.locator("summary").click()
    _open_nav(page, "Máy & cài đặt")

    # 3. Switch language to EN and verify localized headings + About LAILA + User Guide
    page.locator("button.language-toggle").click()
    expect(page.locator(".breadcrumb")).to_contain_text("Local setup")

    for btn_name, heading in [
        ("About LAILA", "About LAILA"),
        ("User guide", "User guide"),
        ("My projects", "Your machine learning projects"),
    ]:
        _open_nav(page, btn_name)
        expect(page.get_by_role("heading", name=heading).first).to_be_visible(timeout=15000)

    _open_nav(page, "About LAILA")
    build_id = page.get_by_test_id("build-id").inner_text()
    assert "+" in build_id
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: undefined})")
    copy_button = page.get_by_role("button", name="Copy Build ID", exact=True)
    copy_button.click()
    expect(page.locator("main")).to_contain_text("Select and copy the Build ID manually")
    page.evaluate("""Object.defineProperty(navigator, 'clipboard', {
        configurable: true, value: {writeText: async text => { window.copiedBuildId = text; }}
    })""")
    copy_button.click()
    expect(page.get_by_role("button", name="Copied", exact=True)).to_be_visible()
    assert page.evaluate("window.copiedBuildId") == build_id
    page.evaluate("delete navigator.clipboard")
    _open_nav(page, "My projects")

    # 4. Cycle Light / Dark / High-Contrast themes and verify dataset.theme + contrast border rule
    theme_buttons = page.locator(".appearance-switch button")
    assert theme_buttons.count() == 3
    for idx, expected_theme in enumerate(["light", "dark", "contrast"]):
        theme_buttons.nth(idx).click()
        actual_theme = page.evaluate("() => document.documentElement.dataset.theme")
        assert actual_theme == expected_theme, f"Expected theme {expected_theme}, got {actual_theme}"
        _assert_no_horizontal_overflow(page, f"home-1440-{expected_theme}")

    # 5. Safe bug reporting diagnostics download on User guide (verify redaction + zero home path/CSV data)
    secret_csv = tmp_dir / "private_sample.csv"
    secret_csv.write_text(
        "x1,x2,target\n"
        + "\n".join(
            f"{i * 0.5:.2f},{i * 1.1:.2f},{'SECRET_LABEL_XYZ' if i % 2 == 0 else 'OTHER_LABEL'}"
            for i in range(20)
        )
        + "\n",
        encoding="utf-8",
    )
    _open_nav(page, "My projects")
    with page.expect_file_chooser() as fc:
        page.get_by_role("button", name="Import CSV").click()
    fc.value.set_files(str(secret_csv))
    expect(page.locator(".project-bar")).to_be_visible(timeout=20000)

    _open_nav(page, "User guide")
    diag_link = page.locator("a[href='/api/v1/system/diagnostics']")
    expect(diag_link).to_be_visible()
    resp = page.request.get(url.rstrip("/") + "/api/v1/system/diagnostics")
    assert resp.status == 200
    diag = resp.json()
    assert diag.get("redacted") is True
    assert diag["build"]["build_id"] == build_id
    diag_text = json.dumps(diag, ensure_ascii=False)
    assert str(Path.home()) not in diag_text
    assert "SECRET_LABEL_XYZ" not in diag_text
    assert "private_sample.csv" not in diag_text

    # 6. Narrow mobile viewport 320x568: drawer Escape focus restore + overflow check across screens
    page.set_viewport_size({"width": 320, "height": 568})
    menu_btn = page.locator("button.open-drawer")
    expect(menu_btn).to_be_visible()
    menu_btn.press("Enter")
    drawer = page.locator("dialog.nav-drawer")
    expect(drawer).to_be_visible()
    expect(drawer.locator(".close-drawer")).to_be_focused()
    page.keyboard.press("Tab")
    navigation = drawer.get_by_role("navigation")
    # Firefox includes the scrollable navigation region in the Tab order.
    if navigation.evaluate("element => element === document.activeElement"):
        page.keyboard.press("Tab")
    expect(navigation.get_by_role("button").first).to_be_focused()
    page.keyboard.press("Escape")
    expect(drawer).to_be_hidden()
    focused_cls = page.evaluate("() => document.activeElement?.className || ''")
    assert "open-drawer" in focused_cls, f"Expected focus restored to open-drawer, got {focused_cls!r}"

    for btn_name in ["My projects", "Task Studio", "User guide", "About LAILA", "System & setup"]:
        _open_nav(page, btn_name)
        _assert_no_horizontal_overflow(page, f"{btn_name}-320-contrast")
        if btn_name == "My projects":
            dataset_lib = page.locator("details.dataset-library")
            expect(dataset_lib).to_be_visible()
            dataset_lib.locator("summary").click()
            expect(dataset_lib).to_contain_text("Find a dataset")
            _assert_no_horizontal_overflow(page, "dataset-library-320-contrast")
            dataset_lib.locator("summary").click()
        elif btn_name == "System & setup":
            readiness = page.locator(".offline-readiness")
            expect(readiness).to_contain_text("Offline readiness")
            readiness.get_by_role("button", name="Check offline readiness").click()
            expect(readiness.locator("table")).to_be_visible(timeout=20000)
            restore = page.locator(".restore-file")
            expect(restore).to_contain_text("Restore from file")
            _assert_no_horizontal_overflow(page, "setup-panels-320-contrast")

    assert not auth_calls, f"Unexpected auth calls in local mode: {auth_calls}"
    assert not errors, f"Uncaught page errors: {errors}"
    check_upgrade_guide(page, url, tmp_dir / "upgrade-guide")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()

    with TemporaryDirectory(prefix="laila-a11y-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        with studio(str(args.python.absolute()), tmp / "ws", free_port(), local=True) as url:
            with sync_playwright() as pw:
                browser = launch_browser(pw, args)
                try:
                    context = browser.new_context(viewport=DESKTOP, accept_downloads=True)
                    page = context.new_page()
                    run_a11y_suite(page, url, tmp)
                    print(f"PASS #66/#67 local_a11y_and_help ({args.browser}): all screens, VI/EN, 3 themes, 1440px/320px, keyboard, diagnostics")
                finally:
                    browser.close()


if __name__ == "__main__":
    main()
