"""Stopped-workspace, offline, side-by-side application upgrades (#140).

The journal is private operator state, not an instruction received from a browser.
No cleanup command deletes an installation or workspace. Incomplete destinations
remain available for inspection; retry uses new destinations after a crash.
"""

from contextlib import closing
from http.cookiejar import CookieJar
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import time
import uuid
import zipfile
from urllib.error import URLError
from urllib.request import HTTPCookieProcessor, ProxyHandler, build_opener

from .backup import restore_workspace
from .build_info import get_build_info
from .maintenance import snapshot_locked
from .update_verify import read_metadata, safe_members, stream_hash, verify_update
from .util import atomic_json, file_hash
from .workspace_lock import workspace_lock


class UpgradeError(ValueError):
    pass


def checked_path(value):
    path = Path(os.path.abspath(value))
    for part in (path, *path.parents):
        if part.is_symlink() or part.is_junction():
            raise UpgradeError("UPGRADE_PATH_LINK")
    return path


def workspace_digest(root):
    """Change detection only; never place names or contents in the receipt."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.name in {"workspace.lock", ".laila-backup.lock"}:
            continue
        # A read-only SQLite backup may create shared-memory bookkeeping.
        # Non-empty WAL contents still participate in change detection.
        if path == root / "studio.db-shm" or (
            path == root / "studio.db-wal" and path.stat().st_size == 0
        ):
            continue
        if path.is_symlink() or path.is_junction():
            raise UpgradeError("UPGRADE_WORKSPACE_LINK")
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(file_hash(path).encode())
    return digest.hexdigest()


def inventory(root):
    wal = root / "studio.db-wal"
    if wal.exists() and wal.stat().st_size:
        raise UpgradeError(
            "UPGRADE_RECOVERY_REQUIRED: Open and cleanly stop the old application first."
        )
    with closing(
        sqlite3.connect(
            (root / "studio.db").as_uri() + "?mode=ro&immutable=1", uri=True
        )
    ) as db:
        names = {
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        keys = {
            "projects": ("id", "revision"),
            "versions": ("project_id", "revision"),
            "jobs": ("id",),
            "datasets": ("id",),
            "progress": ("id",),
        }
        counts, identities = {}, {}
        for name, columns in keys.items():
            # Fixed identifiers only. Empty tables added by a migration have the
            # same inventory as an absent table in an older workspace.
            fields = ",".join('"' + column + '"' for column in columns)
            rows = (
                db.execute(
                    f'SELECT {fields} FROM "{name}" ORDER BY {fields}'
                ).fetchall()
                if name in names
                else []
            )
            counts[name] = len(rows)
            identities[name] = hashlib.sha256(
                json.dumps(rows, separators=(",", ":")).encode()
            ).hexdigest()
        schema = db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
    return dict(
        counts=counts, identities=identities, schema=schema[0] if schema else None
    )


def check_inventory(expected, observed):
    if any(expected[key] != observed[key] for key in ("counts", "identities")):
        raise UpgradeError("UPGRADE_HISTORY_MISMATCH")


def plan(
    *,
    data_dir,
    installation,
    destination,
    backup,
    operation,
    bundle,
    release,
    signature,
    trust,
    profile,
    current_sequence,
):
    paths = {
        name: checked_path(value)
        for name, value in dict(
            source=data_dir,
            installation=installation,
            destination=destination,
            backup=backup,
            operation=operation,
        ).items()
    }
    source = paths["source"]
    if not (source / "studio.db").is_file():
        raise UpgradeError("WORKSPACE_NOT_FOUND")
    checksum = checked_path(str(paths["backup"]) + ".sha256")
    all_paths = [*paths.values(), checksum]
    for index, left in enumerate(all_paths):
        if any(
            left.is_relative_to(right) or right.is_relative_to(left)
            for right in all_paths[index + 1 :]
        ):
            raise UpgradeError("UPGRADE_PATH_OVERLAP")
    for name, path in paths.items():
        if name == "source":
            continue
        if path.exists():
            raise UpgradeError("UPGRADE_DESTINATION_EXISTS")
        if not path.parent.is_dir() or not os.access(path.parent, os.W_OK):
            raise UpgradeError("UPGRADE_PARENT_NOT_WRITABLE")
    if checksum.exists():
        raise UpgradeError("BACKUP_CHECKSUM_EXISTS")
    inputs = [checked_path(value) for value in (bundle, release, signature, trust)]
    for item in inputs:
        if not item.is_file() or any(
            item.is_relative_to(target) for target in all_paths
        ):
            raise UpgradeError("UPGRADE_INPUT_PATH")
    verified = verify_update(
        *inputs, profile=profile, current_sequence=current_sequence
    )
    with zipfile.ZipFile(inputs[0]) as archive:
        expanded = sum(item.file_size for item in safe_members(archive))
    source_bytes = sum(
        path.stat().st_size for path in source.rglob("*") if path.is_file()
    )
    # Aggregate reservations by filesystem: staged ZIP + extraction + venv/cache,
    # snapshot + SQLite staging, and restored workspace + restore staging.
    reserve = 512 * 1024**2
    needs = [
        (paths["operation"].parent, verified["bytes"] + reserve),
        (paths["installation"].parent, expanded * 4 + reserve),
        (paths["backup"].parent, source_bytes * 3 + reserve),
        (paths["destination"].parent, source_bytes * 2 + reserve),
    ]
    volumes = {}
    for parent, needed in needs:
        device = parent.stat().st_dev
        entry = volumes.setdefault(
            device,
            dict(
                directory=str(parent),
                required_bytes=0,
                free_bytes=shutil.disk_usage(parent).free,
            ),
        )
        entry["required_bytes"] += needed
    if any(item["free_bytes"] < item["required_bytes"] for item in volumes.values()):
        raise UpgradeError("UPGRADE_DISK_SPACE")
    # No lock files, temporary directories, or probe writes during preview.
    return dict(
        schema_version=1,
        status="planned",
        current_build=get_build_info(),
        target_build_id=verified["target_build_id"],
        profile=profile,
        paths={
            key: str(value)
            for key, value in dict(paths, backup_checksum=checksum).items()
        },
        volumes=list(volumes.values()),
        source=inventory(source),
        inputs={
            key: str(value)
            for key, value in zip(("bundle", "release", "signature", "trust"), inputs)
        },
        current_sequence=current_sequence,
        input_hashes={
            key: file_hash(value)
            for key, value in zip(("bundle", "release", "signature", "trust"), inputs)
        },
    )


def extract_package(bundle, destination):
    destination.mkdir(mode=0o700)
    with zipfile.ZipFile(bundle) as archive:
        for member in safe_members(archive):
            target = destination / member.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
            if os.name != "nt" and member.filename.startswith("tools/"):
                target.chmod(0o700)


def stop_process(process):
    import psutil

    try:
        children = psutil.Process(process.pid).children(recursive=True)
    except psutil.NoSuchProcess:
        children = []
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    for child in children:
        try:
            child.kill()
        except psutil.NoSuchProcess:
            pass
    psutil.wait_procs(children, timeout=5)


def bundled_python(installation):
    """Select the runtime, excluding Python's bundled venv executable templates."""
    name = "python.exe" if os.name == "nt" else "python3.12"
    runtime = installation / "tools" / "python"
    pythons = sorted(
        path
        for path in runtime.rglob(name)
        if (
            path.parent.parent == runtime
            if os.name == "nt"
            else path.parent.name == "bin" and path.parent.parent.parent == runtime
        )
    )
    if len(pythons) != 1 or not (installation / "offline_bootstrap.py").is_file():
        raise UpgradeError("UPGRADE_RUNTIME_MISSING")
    return pythons[0]


def probe(installation, destination, expected_build, profile, *, timeout=300):
    """Build only a fresh bundled environment; start on loopback, never a browser."""
    python = bundled_python(installation)
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        port = server.getsockname()[1]
    env = dict(os.environ)
    for key in list(env):
        if key.startswith(("NEUROSTUDIO_", "PYTHON", "UV_")):
            env.pop(key)
    env.update(
        PYTHONUTF8="1",
        UV_OFFLINE="1",
        UV_PYTHON_DOWNLOADS="never",
        UV_NO_INDEX="1",
        UV_CACHE_DIR=str(installation / ".cache"),
    )
    command = [
        str(python),
        str(installation / "offline_bootstrap.py"),
        "--local",
        "--no-browser",
        "--port",
        str(port),
        "--data-dir",
        str(destination),
    ]
    # Logs can contain paths; keep them private alongside the operator journal.
    with (installation / "upgrade-probe.log").open("wb") as log:
        process = subprocess.Popen(
            command,
            cwd=installation,
            env=env,
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            deadline = time.monotonic() + timeout
            client = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise UpgradeError("UPGRADE_LAUNCH_FAILED")
                try:
                    with client.open(
                        f"http://127.0.0.1:{port}/api/v1/session", timeout=2
                    ) as response:
                        session = json.load(response)
                    if session.get("accounts") is not False:
                        raise UpgradeError("UPGRADE_PROBE_MODE")
                    with client.open(
                        f"http://127.0.0.1:{port}/api/v1/system/status", timeout=2
                    ) as response:
                        status = json.load(response)
                except (URLError, OSError):
                    time.sleep(0.2)
                    continue
                if (
                    status.get("build", {}).get("build_id") != expected_build
                    or checked_path(status.get("data_directory") or "/") != destination
                    or not status.get("engine_ready")
                ):
                    raise UpgradeError("UPGRADE_PROBE_MISMATCH")
                # Offline bootstrap chooses an engine interpreter, so profile is
                # taken from the verified manifest rather than inferred engine.json.
                return dict(build_id=expected_build, profile=profile, engine_ready=True)
            raise UpgradeError("UPGRADE_LAUNCH_TIMEOUT")
        finally:
            if process.poll() is None:
                stop_process(process)


def apply_upgrade(*, confirm=False, checkpoint=lambda stage: None, **kwargs):
    if not confirm:
        raise UpgradeError("UPGRADE_CONFIRM_REQUIRED")
    preview = plan(**kwargs)  # Revalidate destinations and all signed inputs now.
    paths = {name: Path(value) for name, value in preview["paths"].items()}
    operation = paths["operation"]
    # Atomic mkdir reserves this operation across competing processes.
    operation.mkdir(mode=0o700)
    journal = dict(
        schema_version=1,
        operation_id=uuid.uuid4().hex,
        stage="reserved",
        plan=preview,
        created_paths=[str(operation)],
    )
    atomic_json(operation / "journal.json", journal)

    def save(stage):
        journal["stage"] = stage
        atomic_json(operation / "journal.json", journal)
        checkpoint(stage)

    with workspace_lock(operation), workspace_lock(paths["source"]):
        save("reserved")
        # Copy all inputs into operator-owned storage and reverify those bytes.
        staged = {}
        for key, value in preview["inputs"].items():
            target = operation / key
            with Path(value).open("rb") as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
            if file_hash(target) != preview["input_hashes"][key]:
                raise UpgradeError("UPGRADE_PACKAGE_CHANGED")
            staged[key] = target
        verification = verify_update(
            *(staged[key] for key in ("bundle", "release", "signature", "trust")),
            profile=preview["profile"],
            current_sequence=preview["current_sequence"],
        )
        if verification["target_build_id"] != preview["target_build_id"]:
            raise UpgradeError("UPGRADE_PACKAGE_CHANGED")
        journal["source_digest"] = workspace_digest(paths["source"])
        journal["source_inventory"] = inventory(paths["source"])
        save("verified_package")
        snapshot = snapshot_locked(paths["source"], paths["backup"], write_sha256=True)
        with paths["backup"].open("rb") as stream:
            digest = stream_hash(stream)
        if (
            digest != snapshot["sha256"]
            or Path(str(paths["backup"]) + ".sha256")
            .read_text(encoding="utf-8")
            .split()[0]
            != digest
        ):
            raise UpgradeError("UPGRADE_BACKUP_CHECKSUM")
        journal["backup_sha256"] = digest
        journal["created_paths"] += [
            str(paths["backup"]),
            str(paths["backup"]) + ".sha256",
        ]
        save("backed_up")
        extract_package(staged["bundle"], paths["installation"])
        journal["created_paths"].append(str(paths["installation"]))
        save("installed")
        restore_workspace(paths["backup"], paths["destination"], digest)
        journal["created_paths"].append(str(paths["destination"]))
        save("restored")
        before = inventory(paths["destination"])
        check_inventory(journal["source_inventory"], before)
        result = probe(
            paths["installation"],
            paths["destination"],
            preview["target_build_id"],
            preview["profile"],
        )
        after = inventory(paths["destination"])
        check_inventory(journal["source_inventory"], after)
        if workspace_digest(paths["source"]) != journal["source_digest"]:
            raise UpgradeError("UPGRADE_HISTORY_MISMATCH")
        journal["target_inventory"] = after
        receipt = dict(
            schema_version=1,
            operation_id=journal["operation_id"],
            status="verified",
            previous_build_id=preview["current_build"]["build_id"],
            **result,
            workspace_digest=hashlib.sha256(
                str(paths["destination"]).encode()
            ).hexdigest(),
            backup_sha256=digest,
            release_sequence=verification["release_sequence"],
        )
        atomic_json(operation / "receipt.json", receipt)
        save("ready")
    return receipt


def status(operation):
    operation = checked_path(operation)
    journal = json.loads(read_metadata(operation / "journal.json"))
    if journal.get("schema_version") != 1:
        raise UpgradeError("UPGRADE_JOURNAL_SCHEMA")
    paths = {
        name: checked_path(value) for name, value in journal["plan"]["paths"].items()
    }
    if paths["operation"] != operation:
        raise UpgradeError("UPGRADE_JOURNAL_OWNER")
    changed = None
    with workspace_lock(operation):
        if journal.get("backup_sha256") and journal.get("source_digest"):
            with workspace_lock(paths["source"]):
                changed = workspace_digest(paths["source"]) != journal["source_digest"]
    return dict(
        schema_version=1,
        stage=journal["stage"],
        source_changed_since_snapshot=changed,
        next_step="Open the new installation explicitly with its copied workspace."
        if journal["stage"] == "ready"
        else "Keep all existing files. Inspect the private journal and log; retry with NEW destinations.",
        rollback="Stop the new launcher. Open the OLD application with the OLD workspace. New work remains in the copy; it is not synchronized.",
        resume="Never rerun into partial directories or move an initialized Python environment.",
    )
