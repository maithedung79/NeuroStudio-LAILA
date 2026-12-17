"""Train two CSV revisions, compare them in the UI, export and restore locally."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

from playwright.sync_api import expect

from local_api import LocalApi
from web_journey import DESKTOP, free_port, nav, studio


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


def prediction_switch(page, runs):
    picker = page.get_by_label("Chọn run đánh giá")
    card = page.locator(".tabular-predict")
    submit = card.locator("button[type=submit]")
    a, b = [run["id"] for run in runs]
    for outcome in ("COMPLETED", "FAILED"):
        job = {"id": "pending-test", "parent_id": b, "state": "QUEUED"}
        # Keep the network stack intact while switching runs. Removing global
        # Playwright routes in WebKit can also abort unrelated /events requests.
        page.evaluate(
            """job => {
                const original = window.fetch;
                const gate = window.predictionGate = {};
                const pending = new Promise(resolve => { gate.release = resolve; });
                window.fetch = async function(input, init) {
                    const request = new Request(input, init);
                    const path = new URL(request.url).pathname;
                    if (path === '/api/v1/runs/' + job.parent_id + '/inference' && request.method === 'POST')
                        return Response.json(job);
                    if (path === '/api/v1/runs/' + job.id && request.method === 'GET') {
                        gate.waiting = true;
                        window.fetch = original;
                        return Response.json(await pending);
                    }
                    return original.call(window, input, init);
                };
            }""",
            job,
        )
        submit.click()
        expect(card).to_contain_text("Đang chờ trong hàng đợi")
        page.wait_for_function("() => window.predictionGate.waiting")
        picker.select_option(a)
        expect(card).to_have_attribute("data-run", a)
        expect(submit).to_be_enabled()
        picker.select_option(b)
        expect(card).to_have_attribute("data-run", b)
        page.evaluate(
            "result => window.predictionGate.release(result)",
            {
                **job,
                "state": outcome,
                "error": "stale error",
                "result": [{"label": "stale label", "scores": [0, 1]}],
            },
        )
        expect(card).not_to_contain_text("stale")
        expect(submit).to_be_enabled()
    submit.click()
    expect(card.locator(".predicted-label")).to_be_visible(timeout=30000)
    expect(card).not_to_contain_text("stale")
    print("PASS #80 delayed success and failure after switching away and back")


def json_predictions(page, api, run):
    card = page.locator(".tabular-predict")
    card.get_by_role("button", name="JSON", exact=True).click()
    editor = card.locator("textarea")
    submit = card.locator("[type=submit]")
    sample = {"x": 1, "y": 2}
    before = len(api.get("runs").json())
    path = "runs/" + run["id"] + "/inference"
    for invalid in [None, [], "x", 3, False, [sample, None], [sample, {"x": 2}]]:
        text = json.dumps(invalid)
        editor.fill(text)
        submit.click()
        expect(card.get_by_role("alert")).to_be_visible()
        expect(card.locator(".prediction-row")).to_have_count(0)
        expect(editor).to_have_value(text)
        response = api.http.post(
            api.base + path, headers=api.headers, data={"sample": invalid}
        )
        assert response.status in (400, 422), response.text()
    expect(card.get_by_role("alert")).to_contain_text("#2")
    expect(card.get_by_role("alert")).to_contain_text("y")
    assert len(api.get("runs").json()) == before
    for payload, count in [(sample, 1), ([sample, {"x": 101, "y": 4}], 2)]:
        editor.fill(json.dumps(payload))
        with page.expect_response(lambda r: r.url.endswith(path)) as sent:
            submit.click()
        rows = card.locator(".prediction-row")
        expect(rows).to_have_count(count, timeout=30000)
        result = api.get("runs/" + sent.value.json()["id"]).json()["result"]
        assert len(result) == count
        for i, prediction in enumerate(result):
            expect(rows.nth(i)).to_contain_text(f"Mẫu #{i + 1}")
            expect(rows.nth(i).locator(".predicted-label")).to_have_text(
                str(prediction["label"])
            )
            for score in prediction["scores"]:
                expect(rows.nth(i)).to_contain_text(f"{score:.6f}")
    print("PASS #84 invalid requests never queued and all predictions match in order")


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
        event_reads = []

        def record_events(request):
            if request.url.split("?")[0].endswith("/events"):
                event_reads.append(request.url)

        page.on("request", record_events)
        compare(page, runs)
        prediction_switch(page, runs)
        page.remove_listener("request", record_events)
        assert not event_reads, "Switching evaluation runs requested hidden logs"
        nav(page, "Huấn luyện")
        expect(page.locator(".run-status h2")).to_have_text("Run " + runs[-1]["id"][:8])
        expect(page.locator(".training-main details pre").first).to_contain_text(
            '"state":"COMPLETED"', timeout=15000
        )
        nav(page, "Đánh giá")
        print("PASS #103 event history only loads when training is visible")
        json_predictions(page, api, runs[-1])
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
