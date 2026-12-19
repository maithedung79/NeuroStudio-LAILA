"""Preserve the old installation across failures at each upgrade boundary."""

import json
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

from neurostudio import upgrade
from neurostudio.core.templates import template
from neurostudio.storage import Store
from neurostudio.workspace_lock import WorkspaceBusy, workspace_lock
from test_update_verify import package


@pytest.fixture
def inputs(tmp_path):
    source = tmp_path / "Kho cũ có dấu"
    store = Store(source)
    project = store.create(template("iris").model_dump())
    store.update(project["id"], project["revision"], project["project"])
    item = package(tmp_path / "signed", platform=sys.platform)
    return dict(
        data_dir=source,
        installation=tmp_path / "Bản cài mới",
        destination=tmp_path / "Kho sao chép",
        backup=tmp_path / "Trước cập nhật.zip",
        operation=tmp_path / "Biên nhận",
        bundle=item[0],
        release=item[1],
        signature=item[2],
        trust=item[3],
        profile="tabular",
        current_sequence=1,
    )


def files(root):
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file()
        and p.name not in {"workspace.lock", "studio.db-shm"}
        and not (p.name == "studio.db-wal" and p.stat().st_size == 0)
    }


def fake_probe(installation, destination, build, profile):
    assert (destination / "studio.db").is_file()
    assert not (installation / ".venv").exists()
    return dict(build_id=build, profile=profile, engine_ready=True)


def test_preview_twice_is_read_only_and_reservations_are_aggregated(inputs):
    before = files(inputs["data_dir"].parent)
    first = upgrade.plan(**inputs)
    second = upgrade.plan(**inputs)
    for item in (first, second):
        for volume in item["volumes"]:
            volume.pop("free_bytes")
    assert second == first
    assert files(inputs["data_dir"].parent) == before
    assert len(first["volumes"]) == 1
    assert first["volumes"][0]["required_bytes"] >= 4 * 512 * 1024**2


def test_ready_preserves_source_and_revisions_and_receipt_has_no_paths(
    inputs, monkeypatch
):
    before = files(inputs["data_dir"])
    monkeypatch.setattr(upgrade, "probe", fake_probe)
    receipt = upgrade.apply_upgrade(confirm=True, **inputs)
    assert receipt["status"] == "verified"
    assert files(inputs["data_dir"]) == before
    assert upgrade.inventory(inputs["destination"]) == upgrade.inventory(
        inputs["data_dir"]
    )
    assert str(inputs["data_dir"].parent) not in json.dumps(receipt)
    assert upgrade.status(inputs["operation"])["source_changed_since_snapshot"] is False
    (inputs["data_dir"] / "later.txt").write_text("old workspace changed")
    assert upgrade.status(inputs["operation"])["source_changed_since_snapshot"] is True
    (inputs["destination"] / "new work.txt").write_text("keep me")
    assert "OLD" in upgrade.status(inputs["operation"])["rollback"]
    assert (inputs["destination"] / "new work.txt").read_text() == "keep me"


@pytest.mark.parametrize(
    "stage",
    ["reserved", "verified_package", "backed_up", "installed", "restored", "ready"],
)
def test_interruption_at_each_checkpoint_never_reuses_or_deletes_destinations(
    inputs, monkeypatch, stage
):
    monkeypatch.setattr(upgrade, "probe", fake_probe)
    before = files(inputs["data_dir"])

    def interrupt(current):
        if current == stage:
            raise InterruptedError(stage)

    with pytest.raises(InterruptedError):
        upgrade.apply_upgrade(confirm=True, checkpoint=interrupt, **inputs)
    assert files(inputs["data_dir"]) == before
    remaining = files(inputs["data_dir"].parent)
    with pytest.raises(upgrade.UpgradeError, match="DESTINATION_EXISTS"):
        upgrade.apply_upgrade(confirm=True, **inputs)
    assert files(inputs["data_dir"].parent) == remaining
    observed = upgrade.status(inputs["operation"])
    assert observed["stage"] == stage
    assert observed["source_changed_since_snapshot"] is (
        None if stage in {"reserved", "verified_package"} else False
    )


@pytest.mark.parametrize("target", ["installation", "destination", "operation"])
@pytest.mark.parametrize("nested", [False, True])
def test_checksum_path_is_reserved_before_any_write(inputs, target, nested):
    checksum = Path(str(inputs["backup"]) + ".sha256")
    inputs[target] = checksum / "nested" if nested else checksum
    before = files(inputs["data_dir"].parent)
    with pytest.raises(upgrade.UpgradeError, match="PATH_OVERLAP"):
        upgrade.plan(**inputs)
    assert files(inputs["data_dir"].parent) == before
    assert not inputs["backup"].exists()
    assert not checksum.exists()


@pytest.mark.parametrize("mutation", ["missing_revision", "different_revision"])
@pytest.mark.parametrize("when", ["restored", "probe"])
def test_source_history_is_checked_before_and_after_probe(
    inputs, monkeypatch, mutation, when
):
    calls = []

    def corrupt():
        with closing(sqlite3.connect(inputs["destination"] / "studio.db")) as db, db:
            sql = (
                "DELETE FROM versions WHERE revision=(SELECT min(revision) FROM versions)"
                if mutation == "missing_revision"
                else "UPDATE versions SET revision=99 WHERE revision=(SELECT min(revision) FROM versions)"
            )
            db.execute(sql)

    def checkpoint(stage):
        if stage == "restored" and when == "restored":
            corrupt()

    def probe(*args):
        calls.append(True)
        if when == "probe":
            corrupt()
        return fake_probe(*args)

    monkeypatch.setattr(upgrade, "probe", probe)
    before = files(inputs["data_dir"])
    with pytest.raises(upgrade.UpgradeError, match="UPGRADE_HISTORY_MISMATCH"):
        upgrade.apply_upgrade(confirm=True, checkpoint=checkpoint, **inputs)
    assert bool(calls) is (when == "probe")
    assert files(inputs["data_dir"]) == before
    assert not (inputs["operation"] / "receipt.json").exists()
    assert upgrade.status(inputs["operation"])["stage"] == "restored"


def test_confirmation_busy_workspace_existing_sidecar_and_low_space_stop_before_install(
    inputs, monkeypatch
):
    with pytest.raises(upgrade.UpgradeError, match="CONFIRM"):
        upgrade.apply_upgrade(**inputs)
    with workspace_lock(inputs["data_dir"]), pytest.raises(WorkspaceBusy):
        upgrade.apply_upgrade(confirm=True, **inputs)
    assert not inputs["backup"].exists()
    assert not inputs["installation"].exists()
    # The reserved operation remains for inspection; a retry chooses a NEW name.
    inputs["operation"] = inputs["operation"].with_name("retry")
    sidecar = Path(str(inputs["backup"]) + ".sha256")
    sidecar.write_text("canary")
    with pytest.raises(upgrade.UpgradeError, match="CHECKSUM_EXISTS"):
        upgrade.plan(**inputs)
    assert sidecar.read_text() == "canary"
    sidecar.unlink()
    usage = shutil.disk_usage(inputs["data_dir"])
    monkeypatch.setattr(shutil, "disk_usage", lambda path: usage._replace(free=1))
    with pytest.raises(upgrade.UpgradeError, match="DISK_SPACE"):
        upgrade.plan(**inputs)


def test_overlap_and_existing_canary_rejected(inputs):
    inputs["destination"] = inputs["data_dir"] / "nested"
    with pytest.raises(upgrade.UpgradeError, match="OVERLAP"):
        upgrade.plan(**inputs)
    inputs["destination"] = inputs["installation"]
    with pytest.raises(upgrade.UpgradeError, match="OVERLAP"):
        upgrade.plan(**inputs)
    inputs["destination"] = inputs["installation"].with_name("existing")
    inputs["destination"].write_text("canary")
    with pytest.raises(upgrade.UpgradeError, match="DESTINATION_EXISTS"):
        upgrade.plan(**inputs)
    assert inputs["destination"].read_text() == "canary"


def test_package_swapped_after_preview_is_not_executed(inputs, monkeypatch):
    real_plan = upgrade.plan

    def swapped(**kwargs):
        result = real_plan(**kwargs)
        inputs["bundle"].write_bytes(b"tampered")
        return result

    monkeypatch.setattr(upgrade, "plan", swapped)
    with pytest.raises(ValueError, match="UPGRADE_PACKAGE_CHANGED"):
        upgrade.apply_upgrade(confirm=True, **inputs)
    assert not inputs["backup"].exists()
    assert not inputs["installation"].exists()


def test_cli_preview_and_confirmation_are_wired_to_operation_directory(inputs):
    command = [sys.executable, "-m", "neurostudio.maintenance", "upgrade", "plan"]
    for key, value in inputs.items():
        command += ["--" + key.replace("_", "-"), str(value)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "planned"
    command[4] = "apply"
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode != 0
    assert "UPGRADE_CONFIRM_REQUIRED" in result.stderr
    assert not inputs["operation"].exists()


@pytest.mark.parametrize("failure", ["backup", "install", "restore", "probe"])
def test_failure_keeps_old_workspace_and_verified_backup(inputs, monkeypatch, failure):
    before = files(inputs["data_dir"])

    def fail(*args, **kwargs):
        raise OSError("injected disk full / launcher failure")

    monkeypatch.setattr(
        upgrade,
        {
            "backup": "snapshot_locked",
            "install": "extract_package",
            "restore": "restore_workspace",
            "probe": "probe",
        }[failure],
        fail,
    )
    with pytest.raises(OSError):
        upgrade.apply_upgrade(confirm=True, **inputs)
    assert files(inputs["data_dir"]) == before
    if failure != "backup":
        assert inputs["backup"].is_file()
        assert Path(str(inputs["backup"]) + ".sha256").is_file()
