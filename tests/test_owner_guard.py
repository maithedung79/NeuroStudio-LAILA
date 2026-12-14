"""Exercise the injected ownership guard independently of HTTP route logic."""

from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient

from neurostudio.api import create_app
from neurostudio.auth.permissions import ownership_repository, require_resource_owner


class FakeOwners:
    def __init__(self, owner):
        self.owner = owner

    def get_owner_id(self, resource_type, resource_id):
        if resource_id == resource_type:
            return self.owner
        if resource_id == "foreign":
            return "B"
        return None

    def exists(self, resource_type, resource_id):
        return resource_id != "missing"


def test_guard_matrix_for_both_kinds(tmp_path):
    app = create_app(tmp_path, accounts=True, start_worker=False)
    # Supply a test route ahead of the frontend mount.
    examples = APIRouter(dependency_overrides_provider=app)
    for kind in ("project", "run"):

        @examples.get(
            "/api/v1/example/" + kind + "/{id}",
            dependencies=[Depends(require_resource_owner(kind))],
        )
        def example(id: str):
            return id

    app.router.routes[:0] = examples.routes

    with TestClient(app, base_url="http://localhost") as client:
        base = "/api/v1/example/"
        client.headers["X-NeuroStudio"] = client.get("/api/v1/session").json()["token"]
        assert client.get(base + "project/project").status_code == 401
        assert client.get(base + "run/run").status_code == 401
        user = client.post(
            "/api/v1/auth/register",
            json={
                "username": "alice",
                "email": "alice@example.org",
                "password": "only-for-tests",
            },
        ).json()["user"]
        app.dependency_overrides[ownership_repository] = lambda: FakeOwners(user["id"])
        for kind in ("project", "run"):
            path = base + kind + "/"
            assert client.get(path + kind).status_code == 200
            assert client.get(path + "foreign").status_code == 403
            assert client.get(path + "legacy").status_code == 403
            assert client.get(path + "missing").status_code == 404
