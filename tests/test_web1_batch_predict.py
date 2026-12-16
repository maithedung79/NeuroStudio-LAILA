"""Account-mode & Docker CPU batch CSV prediction (#95)."""

import io
import json
import subprocess
import sys
import zipfile

from fastapi.testclient import TestClient
import pytest

from neurostudio import broker_client, docker_worker, isolated, transport
from neurostudio.api import create_app
from neurostudio.core.templates import template
from test_account_workspace import API, account, assert_denied, wait_for_job


CLASSIFICATION_CSV = (
    b"x,nhom,target\n"
    + b"".join(
        f"{i},{'A' if i % 2 == 0 else 'B'},{'Y' if i % 2 == 0 else 'N'}\n".encode()
        for i in range(60)
    )
)

REGRESSION_CSV = (
    b"x,group_name,target\n"
    + b"".join(
        f"{i},{'G1' if i % 2 == 0 else 'G2'},{2.0 * i + (1.0 if i % 2 == 0 else -1.0)}\n".encode()
        for i in range(60)
    )
)


def _train_csv_project(client, name, task_name, csv_bytes, *, handle_unknown=None):
    imported = wait_for_job(
        client,
        client.post(
            API + "/datasets/import",
            files={"file": (f"{task_name}.csv", csv_bytes, "text/csv")},
        ),
    )
    ds = imported["result"]["dataset"]
    tpl = template("regression" if task_name == "regression" else "iris").model_dump()
    tpl["name"] = name
    tpl["data"]["dataset_id"] = ds["id"]
    if task_name == "classification":
        tpl["classes"] = 2
    if handle_unknown is not None:
        for graph in tpl["graphs"]:
            for node in graph["nodes"]:
                if node["type"] == "OneHotEncoder":
                    node["params"]["handle_unknown"] = handle_unknown
    created = client.post(API + "/projects", json=tpl)
    assert created.status_code == 200, created.text
    proj = created.json()
    run = wait_for_job(
        client,
        client.post(API + "/runs", json={"project_id": proj["id"], "revision": 1}),
    )
    return proj, run


def test_account_batch_predict_classification_regression_and_export_parity(tmp_path):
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
                    "password": "batch-test",
                },
            ).status_code
            == 201
        )
        try:
            _, cls_run = _train_csv_project(
                a, "Cls CSV", "classification", CLASSIFICATION_CSV, handle_unknown="error"
            )
            cls_inf = f"{API}/runs/{cls_run['id']}/inference"

            # Cross-account isolation
            assert_denied(b.post(cls_inf, json={"sample": [{"x": 1, "nhom": "A"}], "row_errors": True}))

            # Validation bounds: row_errors > 128 rows, > 512 JSON rows, > 4 MiB, bad row_errors type
            assert a.post(cls_inf, json={"sample": [{"x": 1, "nhom": "A"}] * 129, "row_errors": True}).status_code == 422
            assert a.post(cls_inf, json={"sample": [{"x": 1, "nhom": "A"}] * 513}).status_code == 422
            assert a.post(cls_inf, json={"sample": [{"x": 1, "nhom": "A"}], "row_errors": "yes"}).status_code == 422
            huge = [{"x": 1, "nhom": "A" * 5_000_000}]
            r_huge = a.post(cls_inf, json={"sample": huge, "row_errors": True})
            assert r_huge.status_code == 422 and r_huge.json()["code"] == "INVALID_INPUT"

            # Per-row mixed valid/invalid/unknown category batch inference preserves row order
            mixed_rows = [
                {"x": 4, "nhom": "A"},
                {"x": 5, "nhom": "UNKNOWN_CAT"},
                {"x": "not_num", "nhom": "B"},
                {"x": 7, "nhom": "B"},
            ]
            batch_res = wait_for_job(
                a, a.post(cls_inf, json={"sample": mixed_rows, "row_errors": True})
            )["result"]
            assert len(batch_res) == 4
            assert batch_res[0]["label"] in {"Y", "N"}
            assert batch_res[1] == {"error": "INFERENCE_UNKNOWN_CATEGORY", "column": "nhom"}
            assert "INFERENCE_INVALID_TYPE" in batch_res[2]["error"]
            assert batch_res[3]["label"] in {"Y", "N"}

            # Parity against exported standalone inference.py
            exported = wait_for_job(a, a.post(f"{API}/runs/{cls_run['id']}/export"))
            archive_bytes = a.get(exported["result"]["url"]).content
            cli_dir = tmp_path / "cls_export"
            with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
                zf.extractall(cli_dir)
            valid_json = cli_dir / "valid.json"
            valid_json.write_text(json.dumps([mixed_rows[0], mixed_rows[3]]), encoding="utf-8")
            cli_out = json.loads(
                subprocess.check_output(
                    [sys.executable, "-E", "inference.py", "--input", str(valid_json)],
                    cwd=cli_dir,
                    timeout=60,
                )
            )
            assert [batch_res[0], batch_res[3]] == cli_out

            # Regression batch inference parity
            _, reg_run = _train_csv_project(a, "Reg CSV", "regression", REGRESSION_CSV)
            reg_inf = f"{API}/runs/{reg_run['id']}/inference"
            reg_rows = [{"x": 10, "group_name": "G1"}, {"x": 15, "group_name": "G2"}]
            reg_batch = wait_for_job(
                a, a.post(reg_inf, json={"sample": reg_rows, "row_errors": True})
            )["result"]
            assert len(reg_batch) == 2
            assert reg_batch[0]["value"] == pytest.approx(
                wait_for_job(a, a.post(reg_inf, json={"sample": reg_rows[0]}))["result"][0]["value"]
            )
        finally:
            b.close()


def test_batch_predict_queue_limit_and_broker_wire_contract(tmp_path):
    app = create_app(tmp_path, accounts=True, engine_python=sys.executable)
    with account(app, "alice") as a:
        _, run = _train_csv_project(
            a, "Wire Test", "classification", CLASSIFICATION_CSV, handle_unknown="error"
        )
        store = app.state.store
        owner_id = a.headers["X-Neuro-Account"]
        ws = store.for_owner(owner_id)

        rows = [{"x": 2, "nhom": "A"}, {"x": 3, "nhom": "BAD"}]
        spec = {"run_directory": str(app.state.supervisor.directory(run["id"])), "sample": rows, "row_errors": True}
        docker_worker.validate_task("inference", spec)
        with pytest.raises(ValueError, match="INFERENCE_INPUT"):
            docker_worker.validate_task("inference", {**spec, "sample": rows * 65})

        # Prepare wire task & run directly through isolated.execute to verify Docker broker contract
        batch_job = ws.enqueue("inference", spec, project_id=run["project_id"], parent=run["id"])
        task, files = broker_client.prepare(ws, batch_job)
        assert task["row_errors"] is True and task["sample"] == rows
        pipe_in = io.BytesIO()
        transport.send(pipe_in, task)
        transport.send_files(pipe_in, files)
        pipe_in.seek(0)
        pipe_out = io.BytesIO()
        iso_root = tmp_path / "isolated_work"
        iso_root.mkdir()
        isolated.execute(iso_root, pipe_in, pipe_out, "inference", batch_job["id"])
        pipe_out.seek(0)
        stage = tmp_path / "stage"
        stage.mkdir()
        while True:
            frame = transport.receive(pipe_out, transport.EVENT_BYTES)
            if frame.get("type") != "event":
                received = transport.receive_files(
                    pipe_out, stage, transport.output_files("inference"), first=frame
                )
                break
        assert "result.json" in received
        wire_result = json.loads((stage / "result.json").read_text(encoding="utf-8"))
        assert len(wire_result) == 2
        assert wire_result[0]["label"] in {"Y", "N"}
        assert wire_result[1] == {"error": "INFERENCE_UNKNOWN_CATEGORY", "column": "nhom"}
        ws.cancel_queued(batch_job["id"])

        # Enqueue 3 explain jobs directly to simulate 3 active slots, then confirm 429 JOB_LIMIT_REACHED on batch predict
        app.state.supervisor.close()
        queued = [ws.enqueue("explain", {}) for _ in range(3)]
        denied = a.post(
            f"{API}/runs/{run['id']}/inference",
            json={"sample": rows, "row_errors": True},
        )
        assert denied.status_code == 429 and denied.json()["code"] == "JOB_LIMIT_REACHED"
        for job in queued:
            ws.cancel_queued(job["id"])


def test_long_vietnamese_headers_128_rows_require_byte_chunking_and_preserve_order(tmp_path):
    """Regression for #95 review: 128 long Vietnamese survey headers exceed 4 MiB as one 128-row JSON batch."""
    import csv
    from neurostudio.util import canonical

    headers = [
        f"Câu hỏi khảo sát chi tiết số {c + 1:03d}: Bạn đánh giá mức độ hài lòng về trải nghiệm xây dựng mô hình học máy và hướng dẫn xử lý dữ liệu cùng tài liệu thực hành trực quan trên thang điểm 1-10 như thế nào?"
        for c in range(128)
    ]
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([*headers, "target"])
    for r in range(64):
        cls = "A" if r % 2 == 0 else "B"
        vals = [round((r % 2) * 10 + (c % 3) + (r * 0.01 if c == 0 else 0.0), 2) for c in range(128)]
        writer.writerow([*vals, cls])
    train_csv = buf.getvalue().encode("utf-8")

    app = create_app(tmp_path, accounts=True, engine_python=sys.executable)
    with account(app, "survey_user") as a:
        _, run = _train_csv_project(a, "Survey 128 Cols", "classification", train_csv)
        inf_url = f"{API}/runs/{run['id']}/inference"

        predict_rows = [
            {headers[c]: round((r % 2) * 10 + (c % 3) + (r * 0.01 if c == 0 else 0.0), 2) for c in range(128)}
            for r in range(128)
        ]
        # Confirm 128 rows in one JSON payload exceeds the 4 MiB API cap and gets 422 INFERENCE_BATCH_LIMIT.
        raw_bytes = len(canonical(predict_rows).encode("utf-8"))
        assert raw_bytes > 4 * 1024 * 1024, raw_bytes
        rejected = a.post(inf_url, json={"sample": predict_rows, "row_errors": True})
        assert rejected.status_code == 422
        assert "INFERENCE_BATCH_LIMIT" in rejected.json().get("detail", "")

        # Splitting into byte-bounded chunks (< 3 MiB each) completes cleanly and preserves exact 128-row order.
        chunks: list[list[dict]] = []
        current: list[dict] = []
        current_bytes = 2
        byte_cap = 3 * 1024 * 1024
        for row in predict_rows:
            row_bytes = len(canonical(row).encode("utf-8"))
            added = row_bytes if not current else row_bytes + 1
            if current and (len(current) >= 128 or current_bytes + added > byte_cap):
                chunks.append(current)
                current = [row]
                current_bytes = 2 + row_bytes
            else:
                current.append(row)
                current_bytes += added
        if current:
            chunks.append(current)
        assert len(chunks) >= 2

        all_results = []
        for chunk in chunks:
            res = wait_for_job(a, a.post(inf_url, json={"sample": chunk, "row_errors": True}))
            assert res["state"] == "COMPLETED"
            all_results.extend(res["result"])
        assert len(all_results) == 128
        # Alternating pattern (r % 2) should yield consistent alternating predictions across chunk boundaries.
        labels = [item["label"] for item in all_results]
        assert labels[0] != labels[1]
        for idx, lbl in enumerate(labels):
            assert lbl == (labels[0] if idx % 2 == 0 else labels[1])
