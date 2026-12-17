"""Exercise a real previous installation, upgrade a copy, then roll back (#57)."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from local_api import LocalApi
from local_csv import train_pair
from web_journey import (
    DESKTOP,
    STATIC,
    browser_options,
    free_port,
    launch_browser,
    nav,
    studio,
)


def maintenance(python, *args):
    raw = subprocess.check_output(
        [python, "-I", "-X", "utf8", "-m", "neurostudio.maintenance", *args],
        timeout=90,
    )
    return json.loads(raw)


def upgrade(page, previous, current, tmp):
    # The older launcher must serve its own index. The candidate must match this checkout.
    previous_index = Path(
        subprocess.check_output(
            [
                previous,
                "-I",
                "-X",
                "utf8",
                "-c",
                "from pathlib import Path;import neurostudio;"
                "print(Path(neurostudio.__file__).with_name('static') / 'index.html')",
            ],
            timeout=20,
        )
        .decode()
        .strip()
    )
    source = tmp / "Kho ban đầu"
    archive = tmp / "Trước cập nhật.zip"
    with studio(
        previous, source, free_port(), local=True, expected_index=previous_index
    ) as url:
        api = LocalApi(page, url)
        project, runs = train_pair(api)
        versions = api.get(f"projects/{project['id']}/versions").json()
        assert len(versions) == 2
        api.write("learning/data", "PUT", data={"completed": True, "quiz_answer": 0})
        progress = api.get("learning").json()
        dataset_id = project["project"]["data"]["dataset_id"]
        digest = runs[0]["manifest"]["dataset_hash"]

    info = maintenance(previous, "backup", "--data-dir", source, "--output", archive)
    checksum = sha256(archive.read_bytes()).hexdigest()
    assert checksum == info["sha256"]
    original = {
        p: sha256(p.read_bytes()).digest() for p in source.rglob("*") if p.is_file()
    }
    print(
        "PASS previous release produced two CSV runs, two revisions and a verified backup"
    )

    for label, python, index in [
        ("Nâng cấp", current, STATIC / "index.html"),
        ("Quay lui", previous, previous_index),
    ]:
        target = tmp / label
        maintenance(
            python,
            "restore",
            "--archive",
            archive,
            "--destination",
            target,
            "--sha256",
            checksum,
        )
        with studio(
            python, target, free_port(), local=True, expected_index=index
        ) as url:
            api = LocalApi(page, url)
            assert api.get("projects").json() == [project]
            assert api.get(f"projects/{project['id']}/versions").json() == versions
            assert api.get("learning").json() == progress
            dataset = next(
                d for d in api.get("datasets").json() if d["id"] == dataset_id
            )
            path = Path(dataset["path"]).resolve()
            assert path.is_relative_to(target.resolve())
            assert sha256(path.read_bytes()).hexdigest() == dataset["hash"] == digest
            for run in runs:
                restored = api.get("runs/" + run["id"]).json()
                assert restored["evaluation"] == run["evaluation"]
                assert restored["spec"]["dataset"]["path"] == dataset["path"]
            page.goto(url)
            page.locator(".open-project").click()
            nav(page, "Đánh giá")
            expect(page.get_by_label("Chọn run đánh giá")).to_have_value(runs[-1]["id"])
            if python == current:
                notes = api.get("local/experiments/" + project["id"]).json()
                assert {r["id"] for r in notes["runs"]} == {r["id"] for r in runs}
                assert all(r["note"] == "" for r in notes["runs"])
                assert notes["chosen"] is None
            page.goto("about:blank")
            again = api.train(project)
            assert again["manifest"]["dataset_hash"] == digest
            assert again["evaluation"] == runs[-1]["evaluation"]
        with closing(sqlite3.connect(target / "studio.db")) as db:
            assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
            for table in ("projects", "jobs"):
                assert db.execute(
                    f"SELECT DISTINCT owner_id FROM {table}"
                ).fetchall() == [(None,)]
        assert sha256(archive.read_bytes()).hexdigest() == checksum
        assert {
            p: sha256(p.read_bytes()).digest() for p in source.rglob("*") if p.is_file()
        } == original
        print(
            f"PASS {label} using the matching installation, private ownership, history and retraining"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-python", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        page = browser.new_page(viewport=DESKTOP, locale="vi-VN")
        upgrade(
            page, args.previous_python.absolute(), args.python.absolute(), Path(folder)
        )
        browser.close()


if __name__ == "__main__":
    main()
