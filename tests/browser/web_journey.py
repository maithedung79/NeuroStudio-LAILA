"""Exercise the installed application in a real browser using a disposable SQLite workspace.

No existing server is contacted. The runner can use a different Python from
the installed wheel, so Playwright is never a runtime dependency.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import URLError
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import Browser, Page, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "neurostudio" / "static"
DESKTOP = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}
SMALL = {"width": 320, "height": 740}
API = "/api/v1/"


def browser_options(parser):
    parser.add_argument(
        "--browser",
        default="chromium",
        choices=["chromium", "firefox", "webkit"],
        help="Playwright engine to run against the local fixture",
    )
    parser.add_argument("--chromium", help="Path to a system Chromium executable")


def launch_browser(pw, args):
    if args.chromium and args.browser != "chromium":
        raise ValueError("Use --chromium only with the Chromium engine.")
    browser = getattr(pw, args.browser).launch(executable_path=args.chromium)
    print(f"{args.browser} {browser.version}")
    return browser


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def studio(
    python: str,
    root: Path,
    port: int,
    *,
    local=False,
    ttl=86400,
    expected_index: Path = STATIC / "index.html",
):
    url = f"http://127.0.0.1:{port}"
    env = {k: v for k, v in os.environ.items() if not k.startswith("NEUROSTUDIO_")}
    env.pop("PYTHONPATH", None)
    env["NEUROSTUDIO_AUTH_TTL_SECONDS"] = str(ttl)
    command = [
        python,
        "-I",
        "-B",
        # Isolated Python ignores PYTHONUTF8. Redirected Windows logs must
        # still accept Vietnamese launcher messages and workspace names.
        "-X",
        "utf8",
        "-m",
        "neurostudio.launcher",
        "--data-dir",
        str(root),
        "--port",
        str(port),
        "--no-browser",
    ]
    if local:
        command.append("--local")
    elif broker := os.environ.get("NEUROSTUDIO_TEST_BROKER"):
        command.extend(["--worker-socket", broker])
    elif image := os.environ.get("NEUROSTUDIO_TEST_WORKER_IMAGE"):
        command.extend(["--worker-image", image])
    with (root.parent / "server.log").open("ab") as log:
        process = subprocess.Popen(
            command, env=env, cwd=root.parent, stdout=log, stderr=log
        )
        try:
            deadline = time.monotonic() + 120
            while True:
                if process.poll() is not None or time.monotonic() > deadline:
                    tail = Path(log.name).read_text(encoding="utf-8", errors="replace")[-800:]
                    raise RuntimeError(f"Studio did not start with {python}\n{tail}")
                try:
                    with urlopen(url, timeout=2) as response:
                        assert (
                            response.read() == expected_index.read_bytes()
                        ), "Stale wheel index"
                    break
                except (URLError, TimeoutError, ConnectionError):
                    time.sleep(0.1)
            yield url
        finally:
            if process.poll() is None:
                if os.name == "nt":
                    process.terminate()
                else:
                    process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def verify_assets(url: str):
    assets = list((STATIC / "assets").glob("*"))
    assert any(p.name.startswith("Workspace-") for p in assets)
    for file in assets:
        with urlopen(url + "/assets/" + file.name, timeout=5) as response:
            assert response.read() == file.read_bytes(), f"Stale asset: {file.name}"
    print(f"PASS installed index and {len(assets)} hashed files match the web build")


def submit(page: Page, path: str, status: int):
    with page.expect_response(
        lambda r: r.url.endswith(API + path) and r.request.method == "POST"
    ) as response:
        page.locator(".auth-form button[type=submit]").click()
    assert response.value.status == status, (path, response.value.status)


def register(page: Page, name: str, password: str, *, duplicate=False):
    page.get_by_role("tab").last.click()
    for field, value in {
        "username": name,
        "email": f"{name}@example.org",
        "display_name": "Minh Anh",
        "password": password,
        "confirmPassword": password,
    }.items():
        page.locator(f'[name="{field}"]').fill(value)
    submit(page, "auth/register", 409 if duplicate else 201)
    if duplicate:
        expect(page.locator(".auth-form [aria-invalid=true]")).to_be_focused()
    else:
        expect(page.locator(".demo-card").first).to_be_visible()


def login(page: Page, name: str, password: str, *, correct=True):
    page.get_by_role("tab").first.click()
    page.locator('[name="identifier"]').fill(name)
    page.locator('[name="password"]').fill(password)
    submit(page, "auth/login", 200 if correct else 401)
    if correct:
        expect(page.locator(".demo-card").first).to_be_visible()
    else:
        expect(page.locator('[name="password"]')).to_be_focused()
        expect(page.locator(".auth-field-error")).to_be_visible()


def nav(page: Page, name: str):
    small = page.viewport_size["width"] <= 900
    if small:
        page.locator(".open-drawer").click()
    root = ".nav-drawer" if small else ".desktop-nav"
    page.locator(root + " .nav").filter(has_text=name).first.click()


def rename(page: Page, name: str, *, conflict=False):
    page.get_by_role("button", name="Đổi tên dự án").click()
    page.locator("#project-name").fill(name)
    with page.expect_response(
        lambda r: API + "projects/" in r.url and r.request.method == "PUT"
    ) as saved:
        page.locator("#project-name").press("Enter")
    assert saved.value.status == (409 if conflict else 200)
    if conflict:
        expect(page.locator(".save-conflict")).to_be_visible()
    else:
        expect(page.locator(".saved")).to_have_text("Đã lưu")


def sign_out(page: Page):
    page.locator(".top-actions .avatar").click()
    page.get_by_role("button", name="Đăng xuất").click()
    expect(page.locator(".auth-form")).to_be_visible()
    expect(page.locator(".app")).to_have_count(0)


def fits(page: Page):
    # Give responsive chart observers a frame after a resize.
    page.evaluate(
        "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
    )
    width = page.viewport_size["width"]
    actual = page.evaluate("document.documentElement.scrollWidth")
    assert actual <= width, (page.locator("h1").first.text_content(), width, actual)


def capture(page: Page, folder: Path | None, name: str):
    fits(page)
    if folder:
        page.mouse.move(1, 1)
        page.evaluate("document.fonts.ready")
        page.screenshot(
            path=folder / f"{name}.png", animations="disabled", caret="hide"
        )


def first_visit(page: Page, url: str, folder: Path | None):
    page.route("**/api/v1/session", lambda route: route.abort(), times=1)
    page.goto(url)
    page.get_by_role("button", name="Thử lại").click()
    expect(page.locator(".auth-form")).to_be_visible()
    capture(page, folder, "login-desktop")
    page.locator(".locale-switch").click()
    expect(page.locator("html")).to_have_attribute("lang", "en")
    page.locator(".appearance-switch button").nth(1).click()
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    expect(page.get_by_role("tab").first).to_have_text("Sign in")
    page.locator(".welcome-pager button").last.click()
    expect(page.locator("h1")).to_have_text("Build a model")
    page.locator(".appearance-switch button").last.click()
    expect(page.locator("html")).to_have_attribute("data-theme", "contrast")
    page.locator(".appearance-switch button").first.click()
    page.locator(".locale-switch").click()
    page.locator(".auth-form button[type=submit]").click()
    expect(page.locator('[name="identifier"]')).to_be_focused()
    page.locator('[name="identifier"]').fill("a" * 255)
    page.locator('[name="password"]').fill("any-invalid-test-value")
    submit(page, "auth/login", 422)
    expect(page.locator('[name="identifier"]')).to_have_attribute(
        "aria-invalid", "true"
    )
    page.get_by_role("tab").first.press("ArrowRight")
    expect(page.get_by_role("tab").last).to_be_focused()
    page.set_viewport_size(SMALL)
    fits(page)
    page.set_viewport_size(PHONE)
    capture(page, folder, "register-mobile")
    page.locator(".auth-form button[type=submit]").click()
    expect(page.locator('[name="username"]')).to_be_focused()
    page.set_viewport_size(DESKTOP)
    print("PASS offline retry, language, theme, keyboard, 422 field focus")


def lab_journey(page: Page, folder: Path | None, *, phone=False):
    suffix = "mobile" if phone else "desktop"
    page.set_viewport_size(PHONE if phone else DESKTOP)
    page.locator(".demo-card").first.click()
    expect(page.locator(".studio")).to_be_visible()
    title = "Hoa của An" if not phone else "Hoa của Bình"
    page.get_by_role("button", name="Đổi tên dự án").click()
    field = page.locator("#project-name")
    expect(field).to_be_focused()
    field.fill(" " * 4)
    expect(page.locator(".project-name-form button[type=submit]")).to_be_disabled()
    field.press("Escape")
    expect(page.locator(".project-name-form")).to_have_count(0)
    rename(page, title)
    nav(page, "Mô hình")
    expect(page.locator(".model-summary")).to_be_visible()
    if phone:
        page.set_viewport_size(SMALL)
        fits(page)
        page.set_viewport_size(PHONE)
    nav(page, "Huấn luyện")
    page.get_by_role("button", name="Bắt đầu huấn luyện").first.click()
    expect(page.locator(".run-status .pill")).to_have_text("Hoàn tất", timeout=90000)
    capture(page, folder if phone else None, "training-" + suffix)
    nav(page, "Đánh giá")
    page.get_by_role("button", name="Đánh giá holdout test").click()
    summary = page.locator("summary").filter(has_text="Kết quả holdout test")
    expect(summary).to_be_visible(timeout=90000)
    capture(page, folder if not phone else None, "evaluation-" + suffix)
    summary.click()
    expect(summary.locator("..")).to_have_attribute("open", "")
    nav(page, "Xuất dự án")
    fits(page)
    with page.expect_download(timeout=90000) as download:
        page.get_by_role("button", name="Tải Python project").click()
    with ZipFile(download.value.path()) as archive:
        assert archive.testzip() is None
        for filename in ["train.py", "evaluate.py", "model.py"]:
            assert any(name.endswith(filename) for name in archive.namelist()), filename
    nav(page, "Học cùng LAILA")
    if phone:
        page.locator(".lesson-selector").select_option(index=1)
    lesson = page.locator(".lesson-card").first
    check = lesson.get_by_role("checkbox")
    expect(check).to_be_disabled()
    lesson.locator(".quiz-choice").first.click()
    with page.expect_response(
        lambda r: API + "learning/" in r.url and r.request.method == "PUT"
    ) as done:
        check.check()
    assert done.value.status == 200
    expect(check).to_be_checked()
    expect(page.locator(".learning-paths p")).to_contain_text("1 /")
    page.evaluate("window.scrollTo(0, 0)")
    capture(page, folder if phone else None, "learning-" + suffix)
    nav(page, "Dự án của tôi")
    expect(page.locator(".open-project")).to_contain_text(title)
    if phone:
        page.set_viewport_size({"width": 768, "height": 1024})
        fits(page)
        page.set_viewport_size(PHONE)
    capture(page, folder if not phone else None, "projects-" + suffix)
    search = page.get_by_role("searchbox")
    search.fill("Zzz")
    expect(page.locator(".library-empty")).to_be_visible()
    search.fill("hoa cua")
    expect(page.locator(".open-project")).to_have_count(1)
    page.locator(".library-actions button").first.click()
    expect(page.locator(".studio")).to_be_visible()
    nav(page, "Dự án của tôi")
    expect(page.locator(".open-project")).to_have_count(2)
    expect(page.locator(".open-project").first).to_contain_text("bản sao")
    page.locator(".library-actions .danger").first.click()
    page.locator(".destructive").click()
    expect(page.locator(".open-project")).to_have_count(1)
    expect(page.locator(".library-buttons button").last).to_contain_text("1")
    page.locator(".library-buttons button").last.click()
    expect(page.locator(".trashed-project")).to_contain_text("bản sao")
    fits(page)
    page.locator(".trashed-project button").click()
    expect(page.locator(".open-project")).to_have_count(2)
    print(
        f"PASS {suffix} project, real Iris training, holdout, Python download, lesson, search, clone, trash and restore"
    )


def history_journey(page: Page, peer: Page, folder: Path | None):
    # An editor in a second tab saves after we have inspected a historical version.
    page.locator(".library-row").last.locator(".library-actions button").nth(1).click()
    choices = page.locator(".version-list button")
    expect(choices).to_have_count(2)
    choices.last.click()
    restore = page.locator(".dialog-buttons .primary")
    expect(restore).to_be_enabled()
    capture(page, folder, "versions-desktop")
    with page.expect_download() as download:
        page.locator(".version-info button").click()
    assert "Iris" in json.loads(download.value.path().read_bytes())["name"]
    peer.goto(page.url)
    peer.locator(".open-project").last.click()
    rename(peer, "Giữ bản sửa mới")
    with page.expect_response(lambda r: r.url.endswith("/restore")) as conflict:
        restore.click()
    assert conflict.value.status == 409
    expect(page.locator(".version-conflict")).to_be_visible()
    page.locator(".version-conflict button").click()
    expect(choices).to_have_count(3)
    expect(choices.first).to_contain_text("Giữ bản sửa mới")
    choices.nth(1).click()
    restore.click()
    expect(page.locator(".notice")).to_contain_text("v4")
    expect(page.locator(".project-switcher")).to_contain_text("Hoa của An")
    rename(peer, "Bản nháp mới", conflict=True)
    peer.get_by_role("button", name="Lưu thành bản sao").click()
    expect(peer.locator(".project-switcher")).to_contain_text("Bản nháp mới (bản sao)")
    expect(peer.locator(".save-conflict")).to_have_count(0)
    page.reload()
    expect(page.locator(".open-project")).to_have_count(3)
    expect(page.locator(".open-project").nth(1)).to_contain_text("v4")
    print(
        "PASS two tabs, historical JSON, stale restore 409, new revision, stale draft saved as a copy"
    )


def account_journey(page: Page, peer: Page, password: str, folder: Path | None) -> str:
    peer.locator(".top-actions .avatar").click()
    page.locator(".top-actions .avatar").click()
    name = page.locator("#display_name")
    name.fill("Minh An")
    page.get_by_role("button", name="Lưu tên").click()
    expect(page.get_by_text("Đã lưu tên hiển thị.")).to_be_visible()
    expect(peer.locator("#display_name")).to_have_value("Minh An")
    page.set_viewport_size(PHONE)
    capture(page, folder, "account-mobile")
    with page.expect_download() as download:
        page.get_by_role("button", name="Tải tệp ZIP").click()
    with ZipFile(download.value.path()) as archive:
        projects = [n for n in archive.namelist() if n.startswith("projects/")]
        assert len(projects) == 3
        assert set(archive.namelist()) == set(
            projects + ["README.txt", "manifest.json", "progress.json"]
        )
        assert len(json.loads(archive.read("progress.json"))) == 1
        assert any(
            json.loads(archive.read(n))["name"] == "Hoa của An" for n in projects
        )
    page.locator(".account-settings input[type=file]").set_input_files(
        {
            "name": "NeuroStudio-projects.zip",
            "mimeType": "application/zip",
            "buffer": download.value.path().read_bytes(),
        }
    )
    page.get_by_role("button", name="Xác nhận nhập").click()
    expect(page.locator(".account-settings")).to_contain_text("Số dự án đã nhập · 3")
    next_password = secrets.token_urlsafe(18)
    page.locator("#current_password").fill("incorrect-password")
    page.locator("#new_password").fill(next_password)
    page.locator("#confirmation").fill(next_password)
    update = page.get_by_role("button", name="Đổi mật khẩu", exact=True)
    update.click()
    expect(page.locator("#current_password")).to_have_attribute("aria-invalid", "true")
    page.locator("#current_password").fill(password)
    update.click()
    expect(page.locator(".welcome-notice")).to_contain_text("Đã đổi mật khẩu")
    expect(peer.locator(".auth-form")).to_be_visible()
    print(
        "PASS profile sync, scoped ZIP round trip, password validation and cross-tab sign-out"
    )
    return next_password


def run(browser: Browser, python: str, root: Path, folder: Path | None):
    context = browser.new_context(viewport=DESKTOP, accept_downloads=True)
    context.set_default_timeout(12000)
    errors = []

    def observe(page: Page):
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "response",
            lambda response: errors.append(str(response.status) + " " + response.url)
            if response.status >= 500
            else None,
        )

    context.on("page", observe)
    page = context.new_page()
    peer = context.new_page()
    port = free_port()
    password = secrets.token_urlsafe(18)
    with studio(python, root, port) as url:
        verify_assets(url)
        first_visit(page, url, folder)
        register(page, "minh.anh", password)
        page.locator(".language-toggle").click()
        expect(page.locator(".home h1")).to_have_text("Your machine learning projects")
        if os.environ.get("NEUROSTUDIO_TEST_WORKER_IMAGE"):
            expect(page.get_by_text("View all 6", exact=True)).to_be_visible()
        page.locator(".top-actions .avatar").click()
        expect(page.locator(".account-settings h1")).to_have_text("My account")
        nav(page, "Task manager")
        expect(page.get_by_text("Available slots: 3", exact=True)).to_be_visible()
        page.set_viewport_size(PHONE)
        fits(page)
        page.set_viewport_size(DESKTOP)
        nav(page, "User guide")
        expect(page.locator(".content")).to_contain_text("Move to another computer")
        page.locator(".language-toggle").click()
        nav(page, "Dự án của tôi")
        lab_journey(page, folder)
        history_journey(page, peer, folder)
        updated = account_journey(page, peer, password, folder)
        register(page, "minh.anh", password, duplicate=True)
        login(page, "minh.anh", password, correct=False)
        page.route("**/api/v1/auth/login", lambda route: route.abort(), times=1)
        page.locator('[name="password"]').fill(updated)
        page.locator(".auth-form button[type=submit]").click()
        expect(page.locator(".auth-banner-error")).to_contain_text("kết nối")
        login(page, "minh.anh@example.org", updated)
        expect(peer.locator(".open-project")).to_have_count(5)
        expect(page.locator(".project-search small")).to_have_text("6 / 6")
        page.get_by_role("button", name="Xem thêm dự án").click()
        expect(page.locator(".open-project")).to_have_count(6)
        sign_out(page)
        expect(peer.locator(".auth-form")).to_be_visible()
        register(page, "binh.le", password)
        expect(peer.locator(".app")).to_be_visible()
        for tab in [page, peer]:
            expect(tab.locator(".open-project")).to_have_count(0)
            expect(tab.locator("body")).not_to_contain_text("Hoa của An")
        nav(page, "Học cùng LAILA")
        expect(page.locator(".learning-paths p")).to_contain_text("0 /")
        nav(page, "Dự án của tôi")
        print(
            "PASS duplicate 409, login 401, network retry, account isolation and tab reset"
        )
        lab_journey(page, folder, phone=True)
        page.reload()
        expect(page.locator(".open-project")).to_have_count(2)
        peer.close()
        page.goto("about:blank")

    with studio(python, root, port) as url:
        page.goto(url)
        expect(page.locator(".open-project")).to_have_count(2)
        expect(page.locator("body")).not_to_contain_text("Hoa của An")
        page.locator(".open-project").last.click()
        nav(page, "Đánh giá")
        expect(
            page.locator("summary").filter(has_text="Kết quả holdout test")
        ).to_be_visible()
        nav(page, "Học cùng LAILA")
        expect(page.locator(".learning-paths p")).to_contain_text("1 /")
        sign_out(page)
        page.goto("about:blank")
        print("PASS signed-in page reload, restart, trained model and saved lesson")

    with studio(python, root, port, ttl=4) as url:
        page.goto(url)
        login(page, "binh.le", password)
        expect(page.locator(".open-project")).to_have_count(2)
        expect(page.locator(".welcome-notice")).to_contain_text(
            "Phiên đã hết hạn", timeout=15000
        )
        expect(page.locator(".app")).to_have_count(0)
        page.goto("about:blank")
        print("PASS session expiry without reloading")
    with studio(python, root, port, local=True) as url:
        page.goto(url)
        expect(page.locator(".demo-card").first).to_be_visible()
        expect(page.locator(".open-project")).to_have_count(0)
        expect(page.locator(".avatar")).to_have_count(0)
        page.locator(".demo-card").first.click()
        expect(page.locator(".studio")).to_be_visible()
        page.goto("about:blank")
        print("PASS --local uses a separate legacy workspace")
    context.close()
    assert not errors, errors
    print("PASS no uncaught browser errors or HTTP 5xx")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python with neurostudio[engine] installed",
    )
    browser_options(parser)
    parser.add_argument(
        "--screenshots",
        type=Path,
        help="Optional directory for screenshots of synthetic data",
    )
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with (
        TemporaryDirectory(prefix="neurostudio-web-") as directory,
        sync_playwright() as pw,
    ):
        browser = launch_browser(pw, args)
        try:
            run(
                browser,
                os.path.abspath(args.python),
                Path(directory) / "data",
                args.screenshots,
            )
        finally:
            browser.close()


if __name__ == "__main__":
    main()
