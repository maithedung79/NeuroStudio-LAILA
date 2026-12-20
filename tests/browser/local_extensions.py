"""Real CPU journeys for the local data library and experiments."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import Error, expect, sync_playwright

from local_api import LocalApi, intercepted
from local_import import VALID_CSV, SECOND_CSV
from web_journey import DESKTOP, browser_options, free_port, launch_browser, nav, studio


def dataset_library(page, python, root):
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        files = []
        for content in [VALID_CSV, SECOND_CSV]:
            result = api.job(
                "datasets/import",
                multipart={
                    "file": {
                        "name": "Điểm lớp.csv",
                        "mimeType": "text/csv",
                        "buffer": content.encode(),
                    }
                },
            )
            files.append(result["result"]["dataset"])
        page.goto(url)
        panel = page.locator(".dataset-library")
        panel.locator("summary").click()
        panel.locator("input").fill("diem lop")
        expect(panel.locator("button")).to_have_count(2)
        first, second = files
        panel.get_by_text(first["hash"][:12], exact=False).click()
        expect(panel.locator("tbody tr")).to_have_count(5, timeout=15000)
        panel.get_by_role("button", name="Hủy").click()
        assert not api.get("projects").json()
        panel.get_by_text(second["hash"][:12], exact=False).click()
        panel.get_by_role("button", name="Khám phá dữ liệu").click(timeout=15000)
        expect(page.get_by_role("combobox", name="Dataset", exact=True)).to_have_value(
            second["id"]
        )
        nav(page, "Dự án của tôi")
        panel.locator("summary").click()
        panel.get_by_text(second["hash"][:12], exact=False).click()
        panel.get_by_role("button", name="Tạo dự án từ dữ liệu").click(timeout=15000)
        expect(page.locator(".studio")).to_be_visible()
        (project,) = api.get("projects").json()
        assert project["project"]["data"]["dataset_id"] == second["id"]
        run = api.train(project)
        assert run["manifest"]["dataset_hash"] == second["hash"]
        assert len([d for d in api.get("datasets").json() if d["kind"] == "csv"]) == 2
        page.goto("about:blank")
    with studio(python, root.parent / "empty", free_port(), local=True) as url:
        page.goto(url)
        panel.locator("summary").click()
        expect(panel).not_to_contain_text("Điểm lớp")
        page.goto("about:blank")
    print("PASS #85 duplicate names, cancel, explore, reuse, hash and folder isolation")


def run_selection(page, python, root):
    """Hold real responses until a different run is already on screen."""
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        spec = api.get("templates").json()["iris"]
        spec["classes"] = 2
        project = None
        runs = []
        for prefix in "AB":
            rows = "x,y,target\n" + "".join(
                f"{i},{i % 7},{prefix}{i % 2}\n" for i in range(120)
            )
            uploaded = api.job(
                "datasets/import",
                multipart={
                    "file": {
                        "name": f"{prefix}.csv",
                        "mimeType": "text/csv",
                        "buffer": rows.encode(),
                    }
                },
            )
            spec["data"]["dataset_id"] = uploaded["result"]["dataset"]["id"]
            if project:
                project = api.write(
                    "projects/" + project["id"],
                    "PUT",
                    data={"revision": project["revision"], "project": spec},
                )
            else:
                project = api.write("projects", data=spec)
            run = api.train(project)
            assert run["manifest"]["labels"] == [prefix + "0", prefix + "1"]
            runs.append(run)
        a, b = runs
        page.goto(url)
        page.locator(".open-project").click()
        nav(page, "Đánh giá")
        picker = page.get_by_label("Chọn run đánh giá")
        card = page.locator(".tabular-predict")
        submit = card.locator("button[type=submit]")
        expect(card).to_have_attribute("data-run", b["id"])

        # The old inference finishes on the server while A is displayed.
        held = []
        path = "**/runs/" + b["id"] + "/inference"
        page.route(path, lambda route: held.append(route), times=1)
        with page.expect_request(path):
            submit.click()
        pending = intercepted(page, held).fetch()
        picker.select_option(a["id"])
        expect(card).to_have_attribute("data-run", a["id"])
        previous = api.wait_for_job(pending.json())
        assert previous["parent_id"] == b["id"]
        assert previous["result"][0]["label"] in b["manifest"]["labels"]
        with page.expect_event(
            "requestfinished", predicate=lambda r: r == held[0].request
        ):
            held[0].fulfill(response=pending)
        expect(submit).to_be_enabled()
        expect(card.locator(".prediction-row")).to_have_count(0)
        card.get_by_label("x", exact=True).fill("17")
        with page.expect_response("**/runs/" + a["id"] + "/inference") as sent:
            submit.click()
        current = api.wait_for_job(sent.value.json())
        assert current["parent_id"] == a["id"]
        prediction = current["result"][0]
        expect(card.locator(".predicted-label")).to_have_text(
            prediction["label"], timeout=30000
        )
        for i, label in enumerate(a["manifest"]["labels"]):
            expect(card.locator("tbody tr").nth(i).locator("td")).to_have_text(
                [label, f"{prediction['scores'][i]:.6f}"]
            )
        print("PASS #80 disjoint CSV labels, delayed response, parent IDs and scores")

        # A different validation split gives us a third entry in both pickers.
        spec["training"]["seed"] += 1
        project = api.write(
            "projects/" + project["id"],
            "PUT",
            data={"revision": project["revision"], "project": spec},
        )
        c = api.train(project)
        assert c["manifest"]["split_hash"] != b["manifest"]["split_hash"]
        picker.select_option(c["id"])
        expect(card).to_have_attribute("data-run", c["id"])

        def switch_before_response(select):
            path = "**/runs/" + a["id"]
            held = []
            page.route(path, lambda route: held.append(route), times=1)
            with page.expect_request(path):
                select.select_option(a["id"])
            select.select_option(b["id"])
            expect(select).to_have_value(b["id"])
            with page.expect_event(
                "requestfinished", predicate=lambda r: r == held[0].request
            ):
                held[0].fulfill(json=a)
            # Let React render the late response before reading the final choice.
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
            )
            expect(select).to_have_value(b["id"])

        switch_before_response(page.get_by_label("Chọn run để so sánh"))
        diff = page.locator(".experiment-diff")
        expect(diff).to_contain_text(b["id"][:8])
        expect(diff).to_contain_text("Seed")
        expect(diff.get_by_role("alert")).to_be_visible()
        nav(page, "Xuất dự án")
        switch_before_response(page.get_by_label("Run để xuất"))
        nav(page, "Đánh giá")
        expect(card).to_have_attribute("data-run", b["id"])
        expect(page.get_by_label("Chọn run để so sánh")).to_have_value("")
        expect(diff).to_have_count(0)
        page.goto("about:blank")
    print("PASS #54 #86 late comparison and export loads respect the latest selection")


def batch_csv(page, api, run, python, directory):
    import csv
    import json
    import subprocess
    from local_csv import check_export

    panel = page.locator(".batch-predict")
    panel.locator("summary").click()
    picker = panel.locator("input[type=file]")

    def load(content):
        picker.set_input_files(
            {
                "name": "Dự đoán.csv",
                "mimeType": "text/csv",
                "buffer": content.encode("utf-8"),
            }
        )

    load("x,x,y\n1,2,3")
    expect(panel.get_by_role("alert")).to_contain_text("trùng")
    load("x,y\n" + "1,2\n" * 2001)
    expect(panel.get_by_role("alert")).to_contain_text("2.000")
    load("x,y\n" + "1,2\n" * 400)
    start = panel.get_by_role("button", name="Dự đoán theo lô")
    start.click()
    panel.get_by_role("button", name="Hủy dự đoán").click()
    expect(panel).to_contain_text("Chưa hoàn tất")
    data = [{"x": i, "y": i % 7} for i in range(100)]
    data[40]["x"] = "lỗi"
    load(
        "\ufeffy,Tên,cột khác,label,source_label,status,error,run_id,line,probability_0,=x,'=x\r\n"
        + "".join(
            f'{row["y"]},"Lớp, A",{row["x"]},old,kept,stale,bad,other,0,99,=x,raw\r\n'
            for row in data
        )
    )
    expect(panel.get_by_role("alert")).to_contain_text("Thiếu cột")
    panel.locator("select").first.select_option(label="cột khác")
    start.click()
    expect(panel).to_contain_text("Hoàn tất · 100/100", timeout=30000)
    with page.expect_download() as download:
        panel.get_by_role("button", name="Tải kết quả CSV").click()
    with download.value.path().open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 100 and "Tên" not in rows[0]
    assert (
        rows[40]["status"] == "error" and rows[40]["line"] == "42" and rows[40]["error"]
    )
    assert all(row["run_id"] == run["id"] for row in rows)
    panel.get_by_role("checkbox", name="Kèm cột gốc").check()
    with page.expect_download() as download:
        panel.get_by_role("button", name="Tải kết quả CSV").click()
    with download.value.path().open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        assert len(reader.fieldnames) == len(set(reader.fieldnames)), reader.fieldnames
        original = list(reader)
    assert len(original) == len(rows)
    for combined, prediction in zip(original, rows, strict=True):
        assert all(combined[key] == value for key, value in prediction.items())
        assert combined["Tên"] == "Lớp, A"
        assert combined["source_label"] == "kept" and combined["source_2_label"] == "old"
        assert combined["source_status"] == "stale" and combined["source_error"] == "bad"
        assert combined["source_run_id"] == "other" and combined["source_line"] == "0"
        assert combined["source_probability_0"] == "99"
        assert combined["'=x"] == "'=x" and combined["source_'=x"] == "raw"
    check_export(api, run, python, directory)
    (directory / "input.json").write_text(
        json.dumps(data[:40] + data[41:]), encoding="utf-8"
    )
    predictions = json.loads(
        subprocess.check_output(
            [python, "-E", "inference.py", "--input", "input.json"],
            cwd=directory,
            timeout=60,
        )
    )
    for row, pred in zip(rows[:40] + rows[41:], predictions, strict=True):
        assert row["label"] == str(pred["label"])
        for label, score in zip(run["manifest"]["labels"], pred["scores"], strict=True):
            assert abs(float(row["probability_" + str(label)]) - score) < 1e-5
    print("PASS #87 BOM, mapping, cancellation, distinct source fields and CLI parity on 99 valid rows")


def strict_batch_csv(page, python, root):
    """Keep CSV line numbers across client errors, encoder errors and chunk boundaries."""
    import csv

    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        source = "x,nhóm,member,target\n" + "".join(
            f"{i},{'ABC'[i % 3]},{bool(i % 2)},{i % 2}\n" for i in range(120)
        )
        uploaded = api.job(
            "datasets/import",
            multipart={
                "file": {
                    "name": "train.csv",
                    "mimeType": "text/csv",
                    "buffer": source.encode(),
                }
            },
        )
        config = api.get("templates").json()["iris"]
        config["classes"] = 2
        config["data"]["dataset_id"] = uploaded["result"]["dataset"]["id"]
        encoder = next(
            node
            for graph in config["graphs"]
            for node in graph["nodes"]
            if node["type"] == "OneHotEncoder"
        )
        encoder["params"]["handle_unknown"] = "error"
        run = api.train(api.write("projects", data=config))
        path = f"runs/{run['id']}/inference"
        assert api.job(path, data={})["result"][0]["label"] in run["manifest"]["labels"]
        samples = [
            {"x": i, "nhóm": "ABC"[i % 3], "member": bool(i % 2)} for i in range(130)
        ]
        samples[1]["nhóm"] = "Z"
        samples[2]["x"] = "lỗi"
        samples[127]["nhóm"] = "Z"
        samples[3]["member"] = "invalid"
        valid = [row for i, row in enumerate(samples) if i not in {1, 2, 3, 127}]
        expected = api.job(path, data={"sample": valid})["result"]
        page.goto(url)
        page.locator(".open-project").click()
        nav(page, "Đánh giá")
        panel = page.locator(".batch-predict")
        panel.locator("summary").click()
        content = "nhóm,x,member\n" + "".join(
            f"{r['nhóm']},{r['x']},{r['member']}\n" for r in samples
        )
        panel.locator("input[type=file]").set_input_files(
            {"name": "strict.csv", "mimeType": "text/csv", "buffer": content.encode()}
        )
        panel.get_by_role("button", name="Dự đoán theo lô").click()
        expect(panel).to_contain_text("Hoàn tất · 130/130", timeout=45000)
        with page.expect_download() as download:
            panel.get_by_role("button", name="Tải kết quả CSV").click()
        with download.value.path().open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        assert [int(r["line"]) for r in rows] == list(range(2, 132))
        assert [r["line"] for r in rows if r["status"] == "error"] == ["3", "4", "5", "129"]
        assert "nhóm" in rows[1]["error"] and "nhóm" in rows[127]["error"]
        assert "x" in rows[2]["error"]
        assert "member" in rows[3]["error"]
        for row, prediction in zip(
            (r for r in rows if r["status"] == "ok"), expected, strict=True
        ):
            assert row["label"] == prediction["label"]
            for label, score in zip(
                run["manifest"]["labels"], prediction["scores"], strict=True
            ):
                assert abs(float(row["probability_" + label]) - score) < 1e-5
        page.goto("about:blank")
    print(
        "PASS #87 strict encoder, mixed errors and second batch preserve all 130 lines"
    )


def legacy_boolean_csv(page, python, root):
    """Older manifests used 'numeric' for bool, even with a categorical encoder."""
    import csv
    import json

    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        source = "n,member,group,target\n" + "".join(
            f"{i},{bool(i % 2)},{'abc'[i % 3]},{i % 2}\n" for i in range(120)
        )
        uploaded = api.job(
            "datasets/import",
            multipart={"file": {"name": "old.csv", "mimeType": "text/csv", "buffer": source.encode()}},
        )
        config = api.get("templates").json()["iris"]
        config["classes"] = 2
        config["data"]["dataset_id"] = uploaded["result"]["dataset"]["id"]
        run = api.train(api.write("projects", data=config))
        run_id = run["id"]
        path = f"runs/{run_id}/inference"
        samples = [{"n": 3, "member": flag, "group": "a"} for flag in (True, False)]
        expected = api.job(path, data={"sample": samples})["result"]

        # Recreate the unversioned schema and synthetic sample in this temporary workspace.
        folder = root / "runs" / run_id
        manifest = run["manifest"]
        manifest.pop("feature_dtypes_version")
        manifest["feature_dtypes"]["member"] = "numeric"
        original = json.dumps(manifest).encode()
        (folder / "manifest.json").write_bytes(original)
        (folder / "sample.json").write_bytes(b'[{"n":0.125,"member":0.125,"group":"example"}]')
        assert api.job(path, data={"sample": samples})["result"] == expected
        page.goto(url)
        page.locator(".open-project").click()
        nav(page, "Đánh giá")
        card = page.locator(".tabular-predict")
        expect(card.get_by_label("member", exact=True)).to_have_value("false")
        card.get_by_label("member", exact=True).fill("true")
        card.get_by_label("n", exact=True).fill("3")
        card.get_by_label("group", exact=True).fill("a")
        card.locator("button[type=submit]").click()
        expect(card.locator(".predicted-label")).to_have_text(expected[0]["label"], timeout=30000)
        batch = page.locator(".batch-predict")
        batch.locator("summary").click()
        batch.locator("input[type=file]").set_input_files({
            "name": "legacy.csv", "mimeType": "text/csv",
            "buffer": b"n,member,group\n3,True,a\n3,False,a\n3,bad,a\n",
        })
        batch.get_by_role("button", name="Dự đoán theo lô").click()
        expect(batch).to_contain_text("Hoàn tất · 3/3", timeout=30000)
        with page.expect_download() as download:
            batch.get_by_role("button", name="Tải kết quả CSV").click()
        with download.value.path().open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        assert [row["label"] for row in rows[:2]] == [item["label"] for item in expected]
        assert rows[2]["status"] == "error" and "member" in rows[2]["error"]
        assert (folder / "manifest.json").read_bytes() == original
        page.goto("about:blank")
    print("PASS #82 #87 old boolean schema works in API, fields and CSV without rewriting the run")


def numeric_batch_csv(page, python, root):
    import csv

    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        config = api.get("templates").json()["iris_rf"]
        run = api.train(api.write("projects", data=config))
        features = run["manifest"]["features"]
        sample = dict(zip(features, [5.1, 3.5, 1.4, 0.2], strict=True))
        expected = api.job("runs/" + run["id"] + "/inference", data={"sample": sample})["result"][0]
        page.goto(url)
        page.locator(".open-project").click()
        nav(page, "Đánh giá")
        panel = page.locator(".batch-predict")
        panel.locator("summary").click()
        data = ["5.1,3.5,1.4,0.2"] * 129
        data[1] = "1e50,3.5,1.4,0.2"
        content = ",".join(features) + "\n" + "\n".join(data)
        panel.locator("input[type=file]").set_input_files(
            {"name": "range.csv", "mimeType": "text/csv", "buffer": content.encode()}
        )
        panel.get_by_role("button", name="Dự đoán theo lô").click()
        expect(panel).to_contain_text("Hoàn tất · 129/129", timeout=45000)
        with page.expect_download() as download:
            panel.get_by_role("button", name="Tải kết quả CSV").click()
        with download.value.path().open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        assert [int(r["line"]) for r in rows] == list(range(2, 131))
        assert rows[1]["status"] == "error" and "giới hạn số" in rows[1]["error"]
        for row in rows[:1] + rows[2:]:
            assert row["status"] == "ok" and row["label"] == expected["label"]
            for label, score in zip(run["manifest"]["labels"], expected["scores"], strict=True):
                assert abs(float(row["probability_" + label]) - score) < 1e-5
        page.goto("about:blank")
    print("PASS #87 float32 overflow on CSV line 3 preserves 128 predictions across two batches")


def notebook(page, python, root):
    from local_csv import train_pair, compare

    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        project, runs = train_pair(api)
        page.goto(url)
        compare(page, runs)
        batch_csv(page, api, runs[-1], python, root.parent / "export")
        card = page.locator(".experiments")
        expect(card.locator(".experiment-diff")).to_contain_text("0.25")
        history = card.get_by_label("Lịch sử thí nghiệm")
        history.select_option(runs[0]["id"])
        expect(page.get_by_label("Chọn run đánh giá")).to_have_value(runs[0]["id"])
        card.get_by_label("Tên lượt chạy").fill("Mốc ban đầu")
        card.locator("textarea").fill("Giữ cấu hình ban đầu.")
        history.select_option(runs[1]["id"])
        card.locator("textarea").fill("Ghi chú thứ hai")
        nav(page, "Huấn luyện")
        expect(card).to_have_count(0)
        nav(page, "Đánh giá")
        expect(card.locator("textarea")).to_have_value("Ghi chú thứ hai")
        history.select_option(runs[0]["id"])
        expect(card.get_by_label("Tên lượt chạy")).to_have_value("Mốc ban đầu")
        expect(card.locator("textarea")).to_have_value("Giữ cấu hình ban đầu.")

        peer = page.context.new_page()
        peer.goto(url)
        peer.locator(".open-project").click()
        nav(peer, "Đánh giá")
        other = peer.locator(".experiments")
        other.get_by_label("Lịch sử thí nghiệm").select_option(runs[0]["id"])
        other.locator("textarea").fill("Chưa lưu ở tab kia")
        card.get_by_role("button", name="Lưu ghi chú").click()
        expect(card).to_contain_text("Đã lưu ghi chú")
        card.get_by_role("button", name="Chọn làm lượt tốt nhất").click()
        expect(card.get_by_role("button", name="Bỏ chọn lượt tốt nhất")).to_be_visible()
        other.get_by_role("button", name="Lưu ghi chú").click()
        expect(other.get_by_role("alert")).to_contain_text("tab khác")
        expect(other.locator("textarea")).to_have_value("Chưa lưu ở tab kia")
        peer.once("dialog", lambda dialog: dialog.dismiss())
        other.get_by_role("button", name="Đọc lại sổ").click()
        expect(other.locator("textarea")).to_have_value("Chưa lưu ở tab kia")
        peer.once("dialog", lambda dialog: dialog.accept())
        other.get_by_role("button", name="Đọc lại sổ").click()
        expect(other.locator("textarea")).to_have_value("Giữ cấu hình ban đầu.")
        expect(
            other.get_by_role("button", name="Bỏ chọn lượt tốt nhất")
        ).to_be_visible()
        peer.close()
        history.select_option(runs[1]["id"])
        expect(card.locator("textarea")).to_have_value("Ghi chú thứ hai")
        expect(card).not_to_contain_text("Đã lưu ghi chú")
        # Returning to the notebook during a save must not create a second
        # editable copy or lose the acknowledged revision.
        save_path = "**/notes/" + runs[1]["id"]
        held = []
        page.route(save_path, lambda route: held.append(route), times=1)
        with page.expect_request(save_path):
            card.get_by_role("button", name="Lưu ghi chú").click()
        nav(page, "Huấn luyện")
        nav(page, "Đánh giá")
        expect(card.locator("textarea")).to_be_disabled()
        expect(card.locator("textarea")).to_have_value("Ghi chú thứ hai")
        with page.expect_response(save_path) as saved:
            held[0].continue_()
        assert saved.value.ok
        expect(card.locator("textarea")).to_be_enabled()
        expect(card.locator("textarea")).to_have_value("Ghi chú thứ hai")
        expect(card).not_to_contain_text("Ghi chú chưa lưu")
        page.goto("about:blank")
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        page.goto(url)
        page.locator(".open-project").click()
        nav(page, "Đánh giá")
        expect(card.locator("textarea")).to_have_value("Ghi chú thứ hai")
        card.get_by_label("Lịch sử thí nghiệm").select_option(runs[0]["id"])
        expect(card.locator("textarea")).to_have_value("Giữ cấu hình ban đầu.")
        expect(card.get_by_role("button", name="Bỏ chọn lượt tốt nhất")).to_be_visible()
        card.get_by_role("button", name="Tạo dự án từ lượt này").click()
        expect(page.get_by_label("Dataset", exact=True)).to_be_visible()
        saved = api.get("projects").json()
        assert len(saved) == 2 and project in saved
        created = next(p for p in saved if p["id"] != project["id"])
        old = api.get(f"projects/{project['id']}/versions/1").json()
        assert created["project"] == {
            **old["project"],
            "name": old["project"]["name"] + " (bản sao)",
        }
        assert not [r for r in api.get("runs").json() if r["kind"] == "evaluate"]
        assert (
            api.get("runs/" + runs[0]["id"]).json()["evaluation"]
            == runs[0]["evaluation"]
        )
        page.goto("about:blank")
    print("PASS #86 note drafts across steps, comparison and saved choice after restart, historical copy")


def legacy_scores(page, api, url):
    rows = "x,target\n" + "".join(
        f"{i},{'accuracy' if i % 2 else 'macro avg'}\n" for i in range(120)
    )
    imported = api.job(
        "datasets/import",
        multipart={
            "file": {
                "name": "labels.csv",
                "mimeType": "text/csv",
                "buffer": rows.encode(),
            }
        },
    )
    spec = api.get("templates").json()["iris"]
    spec["name"] = "Nhãn trùng tên chỉ số"
    spec["classes"] = 2
    spec["data"]["dataset_id"] = imported["result"]["dataset"]["id"]
    run = api.train(api.write("projects", data=spec))
    result = run["evaluation"]
    expected = result["report"]
    # Simulate a legacy response. Do not modify the saved run or artifacts.
    result["report"] = {"accuracy": result["accuracy"], "macro avg": {"support": 120}}
    path = "**/runs/" + run["id"]
    page.route(path, lambda route: route.fulfill(json=run))
    page.goto(url)
    page.locator(".open-project").filter(has_text=spec["name"]).click()
    nav(page, "Đánh giá")
    panel = page.locator(".experiment-report")
    panel.locator("summary").click()
    report = panel.frame_locator("iframe")
    for label in result["labels"]:
        score = expected[label]
        row = (
            page.locator("section.card")
            .filter(has=page.get_by_role("heading", name="Per-class report"))
            .locator("tbody tr")
            .filter(has_text=label)
        )
        values = [score[key] for key in ("precision", "recall", "f1-score")]
        expect(row.locator("td")).to_have_text([label, *(f"{v:.3f}" for v in values)])
        cells = (
            report.locator("table")
            .nth(2)
            .locator("tbody tr")
            .filter(has_text=label)
            .locator("td")
        )
        expect(cells).to_have_count(5)
        assert list(map(float, cells.all_text_contents()[1:])) == [
            *values,
            score["support"],
        ]
    page.unroute(path)
    page.goto("about:blank")
    print("PASS #89 legacy class scores recovered from the saved confusion matrix")


def offline_reports(page, python, root):
    reports = []
    note = "Nhận xét <img src=x> & kết quả"
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        for template in ["iris", "regression", "csv"]:
            spec = api.get("templates").json()['iris' if template == 'csv' else template]
            if template == 'csv':
                imported = api.job('datasets/import', multipart={'file': {'name': 'report.csv', 'mimeType': 'text/csv', 'buffer': VALID_CSV.encode()}})
                spec['data']['dataset_id'] = imported['result']['dataset']['id']
                spec['classes'] = 2
            spec["name"] = "Thử <img src=x> & kết quả " + template + " dài" * 12
            project = api.write("projects", data=spec)
            run = api.train(project)
            other = api.train(project) if template == "iris" else None
            if other:
                api.job("runs/" + other["id"] + "/evaluate-test", data={})
                other = api.get("runs/" + other["id"]).json()
                assert other["test_evaluation"]["split"] == "test"
            new_name = "New name " + template
            api.write(
                "projects/" + project["id"],
                "PUT",
                data={
                    "project": {**spec, "name": new_name},
                    "revision": project["revision"],
                },
            )
            page.goto(url)
            page.locator(".open-project").filter(has_text=new_name).click()
            nav(page, "Đánh giá")
            page.get_by_label("Chọn run đánh giá").select_option(run["id"])
            if other:
                page.get_by_label("Chọn run để so sánh").select_option(other["id"])
                expect(page.locator(".experiment-diff")).to_be_visible()
            page.locator(".experiments textarea").fill(note)
            panel = page.locator(".experiment-report")
            panel.locator("summary").click()
            preview = panel.frame_locator("iframe")
            expect(preview.locator("h2").first).to_have_text(spec["name"])
            content_hash = api.get('runs/'+run['id']+'/model-card.json').json()['dataset']['sha256']
            assert content_hash == (run['manifest'].get('dataset_sha256') or run['manifest']['dataset_hash'])
            hash_row = preview.locator('tr').filter(has_text='Mã băm dữ liệu / chia tập').first
            expect(hash_row).to_contain_text(content_hash[:12])
            expect(preview.locator("aside")).to_have_count(0)
            if other:
                panel.get_by_role("checkbox").check()
                expect(preview.locator("aside")).to_have_text(note)
            else:
                page.locator("button.language-toggle").click()
                expect(preview.locator("h1")).to_have_text("Experiment report")
            with page.expect_download() as downloaded:
                panel.get_by_role(
                    "button", name="Tải báo cáo HTML" if other else "Download HTML"
                ).click()
            path = root.parent / (template + ".html")
            downloaded.value.save_as(path)
            reports.append((run, path, other))
            if not other:
                page.get_by_role("button", name="Đổi sang tiếng Việt").press("Enter")
                expect(page.locator("html")).to_have_attribute("lang", "vi")
            page.goto("about:blank")
        evaluations = [j for j in api.get("runs").json() if j["kind"] == "evaluate"]
        assert (
            len(evaluations) == 1 and evaluations[0]["parent_id"] == reports[0][2]["id"]
        )
        legacy_scores(page, api, url)
    viewer = page.context.new_page()
    file_access = True
    page.context.set_offline(True)
    try:
        for run, path, other in reports:
            if file_access:
                try:
                    viewer.goto(path.as_uri())
                except Error as exc:
                    if "ERR_BLOCKED_BY_ADMINISTRATOR" not in str(exc):
                        raise
                    # Managed Chromium can disable file URLs. Render the exact saved bytes offline.
                    print("Managed browser blocks file URLs, checking saved HTML bytes")
                    file_access = False
                    viewer.close()
                    viewer = page.context.new_page()
            if not file_access:
                viewer.set_content(path.read_text(encoding="utf-8"))
            articles = viewer.locator("article")
            expect(articles).to_have_count(2 if other else 1)
            expect(viewer.locator("img,script,link")).to_have_count(0)
            body = viewer.locator("body").inner_text()
            assert ("Chưa đánh giá test" if other else "Test not evaluated") in body
            assert (note in body) == bool(other)
            assert (
                str(root) not in body
                # English prose describes confusion-matrix predictions; the
                # private raw JSON field must still never be embedded.
                and '"predictions"' not in path.read_text(encoding='utf-8')
                and "New name" not in body
            ), dict(file=path.name, root_present=str(root) in body,
                    predictions_present='predictions' in body, renamed='New name' in body)
            for index, current in enumerate([run, other] if other else [run]):
                article = articles.nth(index)
                expect(article).to_contain_text(current["id"])
                expected_hash = current['manifest'].get('dataset_sha256') or current['manifest']['dataset_hash']
                expect(article.locator('tr').filter(has_text='Mã băm dữ liệu / chia tập' if other else 'Data / split hashes')).to_contain_text(expected_hash[:12])
                for key, heading in [
                    ("evaluation", "Validation"),
                    ("test_evaluation", "Test"),
                ]:
                    result = current.get(key)
                    if not result:
                        continue
                    table = article.get_by_role(
                        "heading", name=heading, exact=True
                    ).locator("xpath=following-sibling::table[1]")
                    numbers = table.locator("tbody td:nth-child(2)").all_text_contents()
                    assert list(map(float, numbers)) == [
                        result[k]
                        for k in ("accuracy", "macro_f1", "mae", "rmse", "r2")
                        if k in result
                    ]
            if viewer.context.browser.browser_type.name == "chromium":
                viewer.emulate_media(media="print")
                assert viewer.locator("table").evaluate_all(
                    "(tables) => tables.every(t => t.scrollWidth <= t.clientWidth + 1)"
                )
                assert viewer.pdf(format="A4").startswith(b"%PDF")
                viewer.emulate_media(media="screen")
    finally:
        viewer.close()
        page.context.set_offline(False)
    print(
        "PASS #89 VI/EN offline A4, opt-in notes, validation and explicit test, no extra jobs"
    )


def file_restore(page, python, root, *, lost_ack=False, folder_name="Kho khôi phục"):
    from local_csv import train_pair
    from hashlib import sha256

    archive = root.parent / "Chuyển máy.zip"
    with studio(python, root, free_port(), local=True) as url:
        api = LocalApi(page, url)
        project, runs = train_pair(api)
        api.write("learning/data", "PUT", data={"completed": True, "quiz_answer": 0})
        progress = api.get("learning").json()
        saved = api.job("system/backup")
        archive.write_bytes(
            api.get("system/backups/" + saved["id"] + "/download").body()
        )
        digest = sha256(archive.read_bytes()).hexdigest()
        assert saved["result"]["sha256"] == digest
    destination = root.parent / folder_name
    with studio(python, root.parent / "empty-B", free_port(), local=True) as url:
        page.goto(url)
        api = LocalApi(page, url)
        nav(page, "Máy & cài đặt")
        card = page.locator(".restore-file")
        card.locator("input[type=file]").set_input_files(archive)
        card.get_by_label("SHA-256").fill("0" * 64)
        card.get_by_label("Tên thư mục mới", exact=False).fill(destination.name)
        check = card.get_by_role("button", name="Kiểm tra ZIP")
        check.click()
        expect(card.get_by_role("alert")).to_contain_text("không khớp")
        card.get_by_label("SHA-256").fill(digest)
        check.click()
        expect(card).to_contain_text(str(destination))
        assert not destination.exists()
        card.get_by_role("button", name="Hủy", exact=True).click()
        check.click()
        restores = []
        uploads = []
        if lost_ack:
            def lose_confirm(route):
                uploads.clear()
                response = route.fetch()
                assert response.ok
                restores.append(response.json()["id"])
                route.abort()
            def watch_upload(request):
                if "/restore-file/" in request.url and "/chunk" in request.url:
                    uploads.append(request.url)
            page.on("request", watch_upload)
            page.route("**/api/v1/system/restore-file/*/confirm?*", lose_confirm, times=1)
            page.route("**/api/v1/system/restore-file/operations/*", lambda route: route.abort(), times=1)
        card.get_by_role("button", name="Xác nhận khôi phục").click()
        if lost_ack:
            expect(card.get_by_role("button", name="Tra cứu kết quả")).to_be_visible()
            assert len(restores) == 1
            # Only a lookup marker survives. No upload token or path is stored.
            markers = page.evaluate("() => Object.entries(localStorage).filter(([key]) => key.startsWith('neurostudio-restore-')).map(([,value])=>JSON.parse(value))")
            assert len(markers) == 1 and set(markers[0]) == {"id", "expires"}
            saved_entries = page.evaluate("() => Object.entries(localStorage).filter(([key]) => key.startsWith('neurostudio-restore-'))")
            # Discard an in-flight read without letting its late reply lock the form.
            held = []
            page.route("**/api/v1/system/restore-file/operations/*", lambda route: held.append(route), times=1)
            with page.expect_request("**/api/v1/system/restore-file/operations/*"):
                card.get_by_role("button", name="Tra cứu kết quả").click()
            card.get_by_role("button", name="Bỏ theo dõi trên trình duyệt").click()
            with page.expect_response("**/api/v1/system/restore-file/operations/*"):
                intercepted(page, held).fulfill(json={"id": restores[0], "state": "RUNNING", "folder": "late", "restored": False})
            page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            expect(check).to_be_visible()
            page.evaluate("entries => entries.forEach(([k,v]) => localStorage.setItem(k,v))", saved_entries)
            page.reload()
            nav(page, "Máy & cài đặt")
            # Automatic lookup can finish between an is_visible() check and a
            # click. If it has already completed, no manual lookup is needed.
            card.get_by_role("button", name="Tra cứu kết quả").evaluate_all('(buttons) => buttons[0]?.click()')
            assert not uploads
            jobs = api.get("runs").json()
            assert [job["id"] for job in jobs if job["kind"] == "restore"] == restores
        expect(card).to_contain_text("Đã khôi phục vào kho mới.", timeout=35000)
        for key, directory in [('new', destination), ('original', root.parent / 'empty-B')]:
            workspace = card.locator(f'[data-restore-workspace="{key}"]')
            expect(workspace.locator('[data-restore-path]')).to_have_text(str(directory))
            # Read the argument actually offered to the user and let a real shell
            # parse it; matching displayed text alone missed Bash expanding $$.
            # Exercise the OS-native shell. A Windows bash.exe may be the WSL
            # launcher without any installed distribution; PS7/Git are not kit requirements.
            shells = ([('powershell', str(Path(os.environ.get('SystemRoot', r'C:\Windows')) /
                       'System32/WindowsPowerShell/v1.0/powershell.exe'))]
                      if sys.platform == 'win32' else [('bash', 'bash')])
            for shell, executable in shells:
                argument = workspace.locator(f'[data-restore-shell="{shell}"]').inner_text()
                script = (
                    f'set -- {argument}; printf \'%s\\0\' "$@"'
                    if shell == 'bash' else
                    '[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); '
                    'function Receive-Arguments { ConvertTo-Json -Compress -InputObject @($args) }; Receive-Arguments ' + argument
                )
                command = ([executable, '--noprofile', '--norc', '-c', script] if shell == 'bash' else
                           [executable, '-NoProfile', '-NonInteractive', '-Command', script])
                result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', check=True)
                received = result.stdout.split('\0')[:-1] if shell == 'bash' else json.loads(result.stdout)
                assert received == ['--data-dir', str(directory)], (shell, argument, received)
        if not lost_ack:
            expect(card.locator('code').first).to_have_text(str(destination))
        assert len([job for job in api.get('runs').json() if job['kind'] == 'restore']) == 1
        assert not api.get("projects").json()
        assert not [d for d in api.get("datasets").json() if d["kind"] == "csv"]
        page.goto("about:blank")
    with studio(python, destination, free_port(), local=True) as url:
        restored = LocalApi(page, url)
        assert restored.get("projects").json() == [project]
        assert len(restored.get("projects/" + project["id"] + "/versions").json()) == 2
        assert restored.get("learning").json() == progress
        for run in runs:
            assert (
                restored.get("runs/" + run["id"]).json()["evaluation"]
                == run["evaluation"]
            )
        assert (
            restored.train(project)["manifest"]["dataset_hash"]
            == runs[0]["manifest"]["dataset_hash"]
        )
    assert sha256(archive.read_bytes()).hexdigest() == digest
    print(
        "PASS #90 file restore A via empty B to C, hashes, versions, lessons and retraining"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    python = str(args.python.absolute())
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        context = browser.new_context(viewport=DESKTOP, locale="vi-VN")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        dataset_library(page, python, Path(folder) / "Kho dữ liệu")
        run_selection(page, python, Path(folder) / "run selection")
        strict_batch_csv(page, python, Path(folder) / "strict")
        legacy_boolean_csv(page, python, Path(folder) / "legacy-boolean")
        numeric_batch_csv(page, python, Path(folder) / "range")
        notebook(page, python, Path(folder) / "notebook")
        offline_reports(page, python, Path(folder) / "reports")
        file_restore(page, python, Path(folder) / "A")
        assert not errors, errors
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
