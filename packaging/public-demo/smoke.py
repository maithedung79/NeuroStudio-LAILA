"""Exercise a disposable pair of accounts against the actual demo HTTP server."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import re
import secrets
import time

import httpx


class LocalProxy(httpx.BaseTransport):
    def __init__(self, target):
        url = httpx.URL(target)
        if url.scheme != "http" or url.host not in {"127.0.0.1", "localhost"}:
            raise ValueError("A proxy simulation target must be HTTP loopback.")
        self.target = url
        self.inner = httpx.HTTPTransport()

    def handle_request(self, request):
        url = request.url.copy_with(scheme="http", host=self.target.host, port=self.target.port)
        return self.inner.handle_request(httpx.Request(
            request.method, url, headers=request.headers, content=request.read(),
        ))

    def close(self):
        self.inner.close()


def exercise(origin, target=None):
    checks = []

    def passed(name):
        checks.append(name)
        print("PASS", name, flush=True)

    def call(client, method, path, **kwargs):
        response = client.request(method, "/api/v1" + path, **kwargs)
        if not response.is_success:
            try:
                error = response.json()
            except ValueError:
                error = {}
            raise AssertionError((path, response.status_code, error.get("code"), error.get("detail")))
        return response.json()

    def wait(client, job):
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            detail = call(client, "GET", "/runs/" + job["id"])
            if detail["state"] in {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}:
                assert detail["state"] == "COMPLETED", (detail["state"], detail.get("error"))
                return detail
            time.sleep(0.5)
        raise AssertionError("Job readiness timed out")

    with ExitStack() as stack:
        clients = [stack.enter_context(httpx.Client(
            base_url=origin, headers={"Origin": origin}, timeout=30,
            transport=LocalProxy(target) if target else None,
        )) for _ in range(2)]
        deadline = time.monotonic() + 180
        while True:
            try:
                response = clients[0].get("/api/v1/session")
                if response.status_code == 200:
                    break
            except httpx.TransportError:
                pass
            assert time.monotonic() < deadline, "Server readiness timed out"
            time.sleep(1)
        html = clients[0].get("/").raise_for_status().text
        assets = re.findall(r'(?:src|href)="(/assets/[^\"]+)"', html)
        assert assets
        for asset in assets:
            clients[0].get(asset).raise_for_status()
        passed("index and built assets")
        created = []
        try:
            for c in clients:
                session = call(c, "GET", "/session")
                assert session["accounts"] and not session["email_enabled"]
                c.headers["X-NeuroStudio"] = session["token"]
                assert c.get("/api/v1/projects").status_code == 401
                username = "demo_" + secrets.token_hex(5)
                password = secrets.token_urlsafe(24)
                call(c, "POST", "/auth/register", json={"username": username,
                     "email": username + "@example.org", "password": password})
                created.append((c, username, password))
                assert all(x.secure and x.has_nonstandard_attr("HttpOnly") for x in c.cookies.jar)
            passed("two registrations, secure cookies and anonymous denial")
            a, b = clients
            templates = call(a, "GET", "/templates")
            project = call(a, "POST", "/projects", json=templates["iris"])
            assert b.get("/api/v1/projects/" + project["id"]).status_code in {401, 403, 404}
            assert call(b, "GET", "/projects") == []
            passed("account workspaces separated")
            job = call(a, "POST", "/runs", json={"project_id": project["id"], "revision": project["revision"]})
            trained = wait(a, job)
            assert trained["evaluation"]["split"] == "validation"
            passed("actual Iris CPU training and validation")
            wait(a, call(a, "POST", "/runs/" + job["id"] + "/inference", json={}))
            passed("actual Iris prediction")
            csv = "dài_cm,nhãn_loài,rộng_cm\n" + "".join(
                f"{1+i*0.1:.2f},{'nhóm_a' if i%2 else 'nhóm_b'},{i%5+0.5}\n" for i in range(60)
            )
            imported = wait(b, call(b, "POST", "/datasets/import", files={
                "file": ("du_lieu.csv", csv.encode("utf-8-sig"), "text/csv"),
            }))
            config = templates["iris"]
            config["data"].update(dataset_id=imported["result"]["dataset"]["id"], target="nhãn_loài", features=[])
            config["classes"] = 2
            csv_project = call(b, "POST", "/projects", json=config)
            wait(b, call(b, "POST", "/runs", json={"project_id": csv_project["id"], "revision": csv_project["revision"]}))
            passed("Vietnamese CSV import and training")
            assert a.get("/api/v1/session", headers={"Host": "invalid.example"}).status_code == 403
            assert a.get("/api/v1/session", headers={"Origin": "https://invalid.example"}).status_code == 403
            assert a.post("/api/v1/projects", json=config, headers={"X-NeuroStudio": ""}).status_code == 403
            passed("Host, Origin and CSRF guards")
            large = b"x" * (2 * 1024**2 + 1)
            assert a.post("/api/v1/projects", content=large).status_code == 413
            passed("2 MiB HTTP request ceiling")
        finally:
            for c, username, password in created:
                result = call(c, "POST", "/auth/close-account", json={"username": username, "password": password})
                assert result["closed"] and result["pending_files"] == 0
        passed("only disposable accounts and their files removed")
    return {"status": "PASSED", "checks": checks, "route": "local proxy simulation" if target else "public HTTPS"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", required=True)
    parser.add_argument("--target")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = exercise(args.origin.rstrip("/"), args.target)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
