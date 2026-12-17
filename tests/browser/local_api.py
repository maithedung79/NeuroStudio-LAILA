"""Small HTTP client for the local browser tests."""

import time

from web_journey import API


def intercepted(page, routes):
    """The request event can precede the route callback, especially on Firefox."""
    deadline = time.monotonic() + 10
    while not routes:
        if time.monotonic() >= deadline:
            raise AssertionError("No intercepted request reached the route handler")
        # Keep dispatching Playwright events while the response is withheld.
        page.wait_for_timeout(20)
    return routes[0]


class LocalApi:
    def __init__(self, page, origin):
        self.http = page.request
        self.base = origin + API
        session = self.http.get(self.base + "session", fail_on_status_code=True).json()
        assert session["accounts"] is False
        self.headers = {"X-NeuroStudio": session["token"]}

    def get(self, path):
        return self.http.get(self.base + path, fail_on_status_code=True)

    def write(self, path, method="POST", **kwargs):
        return self.http.fetch(
            self.base + path,
            method=method,
            headers=self.headers,
            fail_on_status_code=True,
            **kwargs,
        ).json()

    def job(self, path, **kwargs):
        return self.wait_for_job(self.write(path, **kwargs))

    def wait_for_job(self, job, timeout=90):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            detail = self.get("runs/" + job["id"]).json()
            if detail["state"] == "COMPLETED":
                return detail
            assert detail["state"] not in {"FAILED", "INTERRUPTED", "CANCELLED"}, (
                job["kind"],
                detail["state"],
                detail.get("error"),
            )
            time.sleep(0.3)
        raise TimeoutError(f"{job['kind']} did not finish")

    def train(self, project):
        return self.job(
            "runs", data={"project_id": project["id"], "revision": project["revision"]}
        )
