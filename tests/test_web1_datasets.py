"""Account dataset library isolation and guided CSV reconnect (#94)."""

import io
import json
import sys
from zipfile import ZipFile

from fastapi.testclient import TestClient

from neurostudio.api import create_app
from neurostudio.core.templates import template
from neurostudio.storage import Store
from test_account_workspace import API, account, assert_denied, wait_for_job


CSV_DATA = (
    b"f1,f2,f3,label_col\n"
    + b"".join(
        f"{i},{i * 2},{i % 5},{'A' if i % 2 == 0 else 'B'}\n".encode()
        for i in range(40)
    )
)


def test_account_dataset_library_isolation_and_csv_reconnect(tmp_path):
    # Populate a local (NULL-owner) CSV dataset and project before starting account mode.
    local = Store(tmp_path)
    local_dir = tmp_path / "datasets" / ("a" * 32)
    local_dir.mkdir(parents=True)
    local_csv = local_dir / "source.csv"
    local_csv.write_bytes(CSV_DATA)
    local.save_dataset(
        "a" * 32,
        {"id": "a" * 32, "kind": "csv", "name": "LocalOnly.csv", "path": str(local_csv)},
    )
    local_project = template("iris_rf").model_dump()
    local_project["name"] = "Local Custom RF"
    local_project["classes"] = 2
    local_project["data"]["dataset_id"] = "a" * 32
    local_project["data"]["target"] = "label_col"
    local_project["data"]["features"] = ["f1", "f3"]
    local.create(local_project)

    app = create_app(tmp_path, accounts=True, engine_python=sys.executable)
    with account(app, "alice") as a:
        b = TestClient(app, base_url="http://localhost")
        b.headers["X-NeuroStudio"] = b.get(API + "/session").json()["token"]
        assert (
            b.post(
                API + "/auth/register",
                json={
                    "username": "bob",
                    "email": "bob@example.org",
                    "password": "reconnect-test",
                },
            ).status_code
            == 201
        )
        try:
            # Neither account sees local NULL datasets before importing their own
            assert {d["id"] for d in a.get(API + "/datasets").json()} == {
                "iris",
                "diabetes",
            }
            assert {d["id"] for d in b.get(API + "/datasets").json()} == {
                "iris",
                "diabetes",
            }
            assert_denied(a.get(f"{API}/datasets/{'a' * 32}/verify"))

            # Import Project JSON referencing missing local CSV -> stored as unavailable while keeping target/features/model
            imported_cfg = json.loads(json.dumps(local_project))
            imported_cfg["data"]["dataset_id"] = "unavailable"
            created = a.post(API + "/projects", json=imported_cfg)
            assert created.status_code == 200, created.text
            proj = created.json()
            assert proj["project"]["data"]["dataset_id"] == "unavailable"
            assert proj["project"]["data"]["target"] == "label_col"
            assert proj["project"]["data"]["features"] == ["f1", "f3"]
            model_graph = next(
                g for g in proj["project"]["graphs"] if g["kind"] == "model"
            )
            assert model_graph["nodes"][0]["type"] == "RandomForest"

            # Training fails until reconnected; cannot attach local/other dataset
            assert a.post(API + "/runs", json={"project_id": proj["id"], "revision": 1}).status_code == 404

            # Also verify Account ZIP import marks missing dataset_id as unavailable & increments reconnect
            buf = io.BytesIO()
            with ZipFile(buf, "w") as z:
                z.writestr("README.txt", "test")
                z.writestr(
                    "manifest.json",
                    json.dumps({"format": "neurostudio-account-v1", "projects": 1}),
                )
                z.writestr("progress.json", "{}")
                z.writestr("projects/p1.json", json.dumps(local_project))
            buf.seek(0)
            zip_import = a.post(
                API + "/account/import",
                files={"file": ("migrate.zip", buf.getvalue(), "application/zip")},
            )
            assert zip_import.status_code == 200
            assert zip_import.json() == {"created": 1, "reconnect": 1}
            migrated = next(
                p for p in a.get(API + "/projects").json() if p["id"] != proj["id"]
            )
            assert migrated["project"]["data"]["dataset_id"] == "unavailable"
            assert migrated["project"]["data"]["target"] == "label_col"
            assert migrated["project"]["data"]["features"] == ["f1", "f3"]

            # Alice uploads matching CSV -> isolated to Alice, verified, profiled, reconnected and trained
            imp_job = wait_for_job(
                a,
                a.post(
                    API + "/datasets/import",
                    files={"file": ("scores.csv", CSV_DATA, "text/csv")},
                ),
            )
            ds = imp_job["result"]["dataset"]
            assert ds["name"] == "scores.csv"
            assert ds["id"] in {d["id"] for d in a.get(API + "/datasets").json()}
            assert ds["id"] not in {d["id"] for d in b.get(API + "/datasets").json()}
            assert_denied(b.get(f"{API}/datasets/{ds['id']}/verify"))
            assert a.get(f"{API}/datasets/{ds['id']}/verify").json()["hash"] == ds["hash"]

            profiled = wait_for_job(
                a,
                a.post(
                    f"{API}/datasets/{ds['id']}/profile",
                    json={"target": "label_col", "library": True},
                ),
            )
            cols = [c["name"] for c in profiled["result"]["columns"]]
            assert {"f1", "f3", "label_col"} <= set(cols)

            updated_cfg = dict(proj["project"])
            updated_cfg["data"] = dict(
                updated_cfg["data"], dataset_id=ds["id"], target="label_col", features=["f1", "f3"]
            )
            saved = a.put(
                f"{API}/projects/{proj['id']}",
                json={"revision": proj["revision"], "project": updated_cfg},
            )
            assert saved.status_code == 200, saved.text
            rev = saved.json()["revision"]

            run = wait_for_job(
                a, a.post(API + "/runs", json={"project_id": proj["id"], "revision": rev})
            )
            assert run["manifest"]["dataset_hash"] == ds["hash"]
            assert run["manifest"]["features"] == ["f1", "f3"]
        finally:
            b.close()
