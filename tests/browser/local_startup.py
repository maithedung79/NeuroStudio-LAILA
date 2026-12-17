"""Local workspace readiness and recovery while optional resources fail."""

from collections import Counter
from urllib.parse import urlsplit

from playwright.sync_api import expect

from local_api import LocalApi, intercepted
from web_journey import DESKTOP, free_port, nav, studio


def startup_checks(browser, python, folder):
    with (
        studio(python, folder / "startup", free_port(), local=True) as url,
        browser.new_context(viewport=DESKTOP) as ctx,
    ):
        page = ctx.new_page()
        api = LocalApi(page, url)
        template = api.get("templates").json()["iris"]
        api.write("projects", data={**template, "name": "First"})
        second = api.write("projects", data={**template, "name": "Second"})
        api.write("local/state", method="PUT", data={"last_project_id": second["id"]})
        # Hold the initial fallback while the user explicitly opens First.
        history = []
        old_run = "a" * 32
        path = (
            "**/api/v1/runs/history?kind=train&project_id=" + second["id"] + "&limit=1"
        )
        page.route(path, lambda r: history.append(r))
        held = []
        requests = Counter()
        page.on(
            "request", lambda r: requests.update([(r.method, urlsplit(r.url).path)])
        )
        page.route("**/api/v1/curriculum", lambda r: held.append(r))
        page.route(
            "**/api/v1/learning", lambda r: r.fulfill(status=500, body="{}"), times=1
        )
        page.goto(url, wait_until="domcontentloaded")
        route = intercepted(page, held)
        old_history = intercepted(page, history)
        target = page.locator(".open-project").filter(has_text="First")
        expect(target).to_be_enabled(timeout=8000)
        target.click()
        expect(page.locator(".project-trigger")).to_contain_text("First")
        old_history.fulfill(
            json={
                "items": [{"id": old_run}],
                "total": 1,
                "has_more": False,
                "next_cursor": None,
            }
        )
        page.unroute(path)
        route.continue_()
        page.unroute("**/api/v1/curriculum")
        nav(page, "Học cùng LAILA")
        page.get_by_role("button", name="Thử lại tiến độ học").click()
        expect(page.locator(".lesson-card").first).to_be_visible()
        expect(page.locator("#main-content")).to_be_focused()
        assert requests["GET", "/api/v1/runs/" + old_run] == 0
        assert requests["GET", "/api/v1/learning"] == 2
        assert requests["GET", "/api/v1/curriculum"] == 1
        assert requests["GET", "/api/v1/projects"] == 1
        assert requests["POST", "/api/v1/projects"] == 0
        nav(page, "Huấn luyện")
        expect(page.locator(".project-trigger")).to_contain_text("First")
        for endpoint in ("projects", "local/state", "system/status"):
            page.route(
                "**/api/v1/" + endpoint,
                lambda r: r.fulfill(status=500, body="{}"),
                times=1,
            )
            page.reload()
            retry = page.get_by_role("button", name="Thử lại", exact=True)
            expect(retry).to_be_focused()
            expect(page.locator(".demo-card")).to_have_count(0)
            retry.press("Enter")
            expect(page.locator(".open-project")).to_have_count(2)
            expect(page.locator("#main-content")).to_be_focused()
        assert len(api.get("projects").json()) == 2
    print("PASS #133 delayed curriculum, isolated progress retry and project failure")
