"""Train two CSV revisions, compare them in the UI, export and restore locally."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import time
from zipfile import ZipFile

from playwright.sync_api import expect

from web_journey import API, DESKTOP, free_port, nav, studio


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
        job = self.write(path, **kwargs)
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            detail = self.get("runs/" + job["id"]).json()
            if detail["state"] == "COMPLETED":
                return detail
            assert detail["state"] not in {"FAILED", "INTERRUPTED", "CANCELLED"}, (
                path,
                detail["state"],
                detail.get("error"),
            )
            time.sleep(0.3)
        raise TimeoutError(f"{path} did not finish")

    def train(self, project):
        return self.job(
            "runs", data={"project_id": project["id"], "revision": project["revision"]}
        )


def train_pair(api):
    rows = "x,y,target\n" + "".join(f"{i},{i % 7},{i % 2}\n" for i in range(120))
    imported = api.job(
        "datasets/import",
        multipart={
            "file": {
                "name": "demo.csv",
                "mimeType": "text/csv",
                "buffer": rows.encode(),
            }
        },
    )
    config = api.get("templates").json()["iris"]
    config["data"]["dataset_id"] = imported["result"]["dataset"]["id"]
    config["classes"] = 2
    config["name"] = "Kiểm tra dữ liệu CSV"
    project = api.write("projects", data=config)
    first = api.train(project)
    model = next(graph for graph in config["graphs"] if graph["kind"] == "model")
    estimator = next(
        node for node in model["nodes"] if node["type"] == "LogisticRegression"
    )
    assert estimator["params"]["C"] != 0.25
    estimator["params"]["C"] = 0.25
    project = api.write(
        "projects/" + project["id"],
        "PUT",
        data={"revision": project["revision"], "project": config},
    )
    second = api.train(project)
    assert first["id"] != second["id"]
    for key in ("dataset_hash", "split_hash"):
        assert first["manifest"][key] == second["manifest"][key]
    return project, (first, second)


def compare(page, runs):
    page.locator(".open-project").click()
    nav(page, "Đánh giá")
    card = page.locator("section.card").filter(
        has=page.get_by_role("heading", name="So sánh lần chạy")
    )
    card.locator("select").select_option(value=runs[0]["id"])
    expect(card).to_contain_text("Dataset/split trùng nhau.")
    expect(card.locator("tbody tr")).to_have_count(2)
    for run in runs:
        assert run["evaluation"]["split"] == "validation"
        row = card.locator("tbody tr").filter(has_text=run["id"][:8])
        expect(row).to_contain_text(f"{run['evaluation']['accuracy']:.4f}")
    print("PASS two CSV configurations compared on the same validation split")


def check_export(api, run, python, directory):
    path = "runs/" + run["id"]
    api.job(path + "/export")
    with ZipFile(BytesIO(api.get(path + "/download").body())) as archive:
        assert {"train.py", "evaluate.py", "inference.py"} <= set(archive.namelist())
        assert not any(name.endswith(".csv") for name in archive.namelist())
        archive.extractall(directory)
    # Run the standalone sample from this test's own export, outside the source tree.
    output = subprocess.check_output(
        [python, "-E", "inference.py"], cwd=directory, timeout=60
    )
    scores = json.loads(output)[0]["scores"]
    assert len(scores) == 2 and abs(sum(scores) - 1) < 1e-5
    print("PASS exported Python inference with the saved CSV pipeline")


def csv_roundtrip(page, python, directory):
    page.set_viewport_size(DESKTOP)
    original = directory / "CSV gốc"
    with studio(python, original, free_port(), local=True) as url:
        api = LocalApi(page, url)
        project, runs = train_pair(api)
        page.goto(url)
        compare(page, runs)
        check_export(api, runs[-1], python, directory / "Python export")
        backup = api.job("system/backup")
        path = "system/backups/" + backup["id"]
        archive = api.get(path + "/download").body()
        assert sha256(archive).hexdigest() == backup["result"]["sha256"]
        with ZipFile(BytesIO(archive)) as snapshot:
            assert snapshot.testzip() is None
        restore = api.job(path + "/restore")
        target = Path(restore["result"]["directory"])
        assert target.parent == directory and target != original
        assert api.get("projects").json() == [project]
        page.goto("about:blank")

    with studio(python, target, free_port(), local=True) as url:
        api = LocalApi(page, url)
        assert api.get("projects").json() == [project]
        for run in runs:
            restored = api.get("runs/" + run["id"]).json()
            assert restored["state"] == "COMPLETED"
            assert restored["evaluation"] == run["evaluation"]
        trained = api.train(project)
        assert trained["evaluation"]["split"] == "validation"
        for key in ("dataset_hash", "split_hash"):
            assert trained["manifest"][key] == runs[-1]["manifest"][key]
    print(
        "PASS backup SHA-256, both restored results and retraining from the restored CSV"
    )
