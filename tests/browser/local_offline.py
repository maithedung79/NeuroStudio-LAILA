"""Download the tabular installer from the personal workspace on the current OS."""

import hashlib
import json
import shutil
import sys
from pathlib import Path
from zipfile import ZipFile

from playwright.sync_api import expect

from local_api import LocalApi
from web_journey import API, DESKTOP, SMALL, fits, nav


def offline_bundle(page, url, destination):
    page.set_viewport_size(DESKTOP)
    nav(page, "Máy & cài đặt")
    card = page.locator("section.card").filter(
        has=page.get_by_role("heading", name="Cài đặt offline và cập nhật")
    )
    profile = card.locator("select")
    expect(profile).to_have_value("tabular")
    with page.expect_response(
        lambda r: r.url.endswith(API + "system/offline-bundle")
    ) as response:
        card.get_by_role("button", name="Tạo bộ cài offline").click()
    assert response.value.status == 200
    job = response.value.json()
    assert job["kind"] == "offline_bundle" and job["spec"]["profile"] == "tabular"

    # Choosing the next bundle must not relabel an in-progress or completed ZIP.
    profile.select_option("cpu")
    row = card.locator(".column-stat")
    expect(row).to_contain_text("ML - CSV / Iris")
    detail = LocalApi(page, url).wait_for_job(job, timeout=300)
    profile.select_option("analysis")
    page.set_viewport_size(SMALL)
    expect(row).to_contain_text("ML - CSV / Iris · Hoàn tất", timeout=15000)
    link = row.get_by_role("link", name="Tải ZIP ML - CSV / Iris")
    expect(link).to_have_attribute("href", API + "runs/" + job["id"] + "/download")
    fits(page)
    with page.expect_download() as download:
        link.click()
    file = download.value.path()
    with file.open("rb") as data:
        checksum = hashlib.file_digest(data, "sha256").hexdigest()
    result = detail["result"]
    assert checksum == result["sha256"]
    assert file.stat().st_size == result["bytes"]
    with ZipFile(file) as archive:
        manifest = json.loads(archive.read("OFFLINE_MANIFEST.json"))
        assert manifest["profile"] == "tabular" and manifest["platform"] == sys.platform
        for key in ("platform", "architecture", "profile", "build"):
            assert manifest[key] == result[key], key
        assert manifest["build"]["build_id"]
        assert {"Start Local.cmd", "Start Local.sh"} <= set(archive.namelist())
        assert not any(
            name.endswith("studio.db") or name.startswith(("datasets/", "runs/"))
            for name in archive.namelist()
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with file.open("rb") as source, destination.open("xb") as target:
        shutil.copyfileobj(source, target)
    with Path(str(destination) + ".sha256").open("x", encoding="ascii") as sidecar:
        sidecar.write(result["sha256"] + "\n")
    print(
        f"PASS tabular ZIP from the UI at 320px on {sys.platform}, SHA-256 {checksum}"
    )
