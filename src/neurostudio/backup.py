"""Checksummed workspace snapshots. Never replace an archive or a workspace."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import stat
import tempfile
import time
import zipfile

from .util import atomic_json, file_hash, safe_child
from .workspace_lock import WorkspaceBusy, workspace_lock

FOLDERS = ("datasets", "runs", "exports", "uploads")
FORMAT = "neurostudio-workspace-v1"


def validate_snapshot_name(name):
    if not isinstance(name, str):
        raise ValueError("BACKUP_UNKNOWN_FILE")
    parts = name.split("/")
    if name not in ("studio.db", "settings.json") and (
        parts[0] not in FOLDERS
        or len(parts) < 2
        or any(part in {"", ".", ".."} for part in parts)
        or "\\" in name
    ):
        raise ValueError(f"BACKUP_UNKNOWN_FILE: {name}")


def validate_snapshot_manifest(manifest):
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise ValueError("BACKUP_VERSION_UNSUPPORTED")
    files = manifest.get("files")
    if not isinstance(files, dict) or "studio.db" not in files:
        raise ValueError("BACKUP_DATABASE_MISSING")
    if not isinstance(manifest.get("source_root"), str) or not manifest["source_root"]:
        raise ValueError("BACKUP_SOURCE_MISSING")
    for name in files:
        validate_snapshot_name(name)
    return files


def _rmtree_retry(path: Path) -> None:
    """Clean temporary directories reliably on Windows where handles linger briefly."""
    for attempt in range(8):
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == 7:
                shutil.rmtree(path, ignore_errors=True)
                return
            time.sleep(0.05 * (attempt + 1))


def _publish_exclusive(pending: Path, destination: Path) -> None:
    """Publish a finished archive without ever overwriting destination, even on FAT32/exFAT."""
    try:
        os.link(pending, destination)
        return
    except FileExistsError:
        raise
    except OSError:
        pass
    created = False
    try:
        with pending.open("rb") as src, destination.open("xb") as out:
            created = True
            shutil.copyfileobj(src, out, length=1024**2)
            out.flush()
            os.fsync(out.fileno())
        destination.chmod(0o600)
    except BaseException:
        if created:
            destination.unlink(missing_ok=True)
        raise


def check_database(db):
    if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("WORKSPACE_DATABASE_CORRUPT")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("WORKSPACE_BROKEN_REFERENCE")
    if db.execute("SELECT value FROM meta WHERE key='schema'").fetchone() not in (
        ("1",),
        ("2",),
    ):
        raise ValueError("DATABASE_VERSION_UNSUPPORTED")


def copy_checked(source, target, control):
    digest = hashlib.sha256()
    while block := source.read(1024**2):
        control()
        target.write(block)
        digest.update(block)
    return digest.hexdigest()


def snapshot_files(root, database):
    yield database, "studio.db"
    # glob silently skips unreadable subdirectories. Only optional top-level
    # entries may be absent. Propagate scan/stat errors before publishing a ZIP.
    pending = []
    for name in (*FOLDERS, "settings.json"):
        path = root / name
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(mode) or path.is_junction():
            continue
        if name == "settings.json":
            if stat.S_ISREG(mode):
                yield path, name
        elif stat.S_ISDIR(mode):
            pending.append(path)
        else:
            raise NotADirectoryError(str(path))

    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                path = Path(entry.path)
                mode = entry.stat(follow_symlinks=False).st_mode
                if stat.S_ISDIR(mode) and not entry.is_junction():
                    pending.append(path)
                elif stat.S_ISREG(mode) and root in path.resolve(strict=True).parents:
                    yield path, path.relative_to(root).as_posix()


@contextmanager
def backup_lock(directory: Path):
    """Serialize snapshot publication and retention for cooperating writers."""
    if os.name == "nt":
        # Windows cannot flock directory descriptors. Keep the lock file stable.
        with workspace_lock(directory, filename=".laila-backup.lock"):
            yield
        return
    import fcntl

    fd = os.open(directory, os.O_DIRECTORY | os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise WorkspaceBusy("BACKUP_BUSY: Retry after backup maintenance.") from exc
        yield
    finally:
        os.close(fd)


def backup_workspace(root, destination, control=lambda: None, *, write_sha256=False):
    root, destination = Path(root).resolve(), Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError("BACKUP_DESTINATION_EXISTS")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=destination.parent))
    try:
        database = tmp / "studio.db"
        source_uri = (root / "studio.db").as_uri() + "?mode=ro"
        with (
            closing(sqlite3.connect(source_uri, uri=True)) as source,
            closing(sqlite3.connect(database)) as dest,
        ):
            source.backup(dest)
            check_database(dest)
        hashes = {}
        pending = tmp / "snapshot.zip"
        with zipfile.ZipFile(pending, "x", zipfile.ZIP_DEFLATED) as archive:
            for path, name in snapshot_files(root, database):
                control()
                validate_snapshot_name(name)
                with (
                    path.open("rb") as src,
                    archive.open(name, "w", force_zip64=True) as out,
                ):
                    hashes[name] = copy_checked(src, out, control)
            created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            archive.writestr(
                "BACKUP_MANIFEST.json",
                json.dumps(
                    {
                        "format": FORMAT,
                        "created_at": created_at,
                        "source_root": str(root),
                        "files": hashes,
                    }
                ),
            )
        pending.chmod(0o600)
        digest = file_hash(pending)
        # Publish only a complete archive. link/open("xb") fails if another operator won the race.
        try:
            with backup_lock(destination.parent):
                sidecar = Path(str(destination) + ".sha256")
                if write_sha256 and (sidecar.exists() or sidecar.is_symlink()):
                    raise ValueError(f"BACKUP_CHECKSUM_EXISTS: {sidecar.name}")
                _publish_exclusive(pending, destination)
                if write_sha256:
                    with sidecar.open("x", encoding="utf-8") as checksum:
                        checksum.write(f"{digest}  {destination.name}\n")
        except FileExistsError as exc:
            raise ValueError("BACKUP_DESTINATION_EXISTS") from exc
    finally:
        _rmtree_retry(tmp)
    return dict(path=str(destination), bytes=destination.stat().st_size, sha256=digest)


def extract_snapshot(archive, destination, control):
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read("BACKUP_MANIFEST.json"))
        files = validate_snapshot_manifest(manifest)
        for name, expected in files.items():
            control()
            target = safe_child(destination, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, target.open("xb") as out:
                if copy_checked(src, out, control) != expected:
                    raise ValueError("BACKUP_FILE_CHECKSUM_MISMATCH")
        return manifest["source_root"]


def invalidate_sessions(db):
    # A restored DB may be older than the latest logout. Do not reuse old
    # versions, even on installations with a fixed external signing secret.
    columns = {row[1] for row in db.execute("PRAGMA table_info(users)")}
    if columns:
        if "session_version" not in columns:
            db.execute(
                "ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0"
            )
        db.execute("UPDATE users SET session_version=?", (1 + secrets.randbits(52),))
    if db.execute("PRAGMA table_info(email_actions)").fetchone():
        db.execute("DELETE FROM email_actions")


def remap_snapshot(destination, old, target_root=None):
    new = str(Path(target_root or destination).resolve())

    def remap(value):
        if isinstance(value, dict):
            return {k: remap(v) for k, v in value.items()}
        if isinstance(value, list):
            return [remap(v) for v in value]
        if isinstance(value, str) and (
            value == old or value.startswith((old + "/", old + "\\"))
        ):
            return new + value[len(old) :].replace("\\", os.sep).replace("/", os.sep)
        return value

    with closing(sqlite3.connect(destination / "studio.db")) as db, db:
        check_database(db)
        for key, body in db.execute("SELECT id,body FROM datasets").fetchall():
            db.execute(
                "UPDATE datasets SET body=? WHERE id=?",
                (json.dumps(remap(json.loads(body))), key),
            )
        for key, body in db.execute("SELECT id,spec FROM jobs").fetchall():
            db.execute(
                "UPDATE jobs SET spec=? WHERE id=?",
                (json.dumps(remap(json.loads(body))), key),
            )
        db.execute(
            "UPDATE jobs SET state='FAILED',error='Backup archives are not nested in workspace backups. Create a new backup.' WHERE kind='backup' AND state='COMPLETED'"
        )
        db.execute(
            "UPDATE jobs SET state='INTERRUPTED',error='Restored from workspace backup' WHERE state NOT IN ('COMPLETED','FAILED','CANCELLED','INTERRUPTED')"
        )
        invalidate_sessions(db)
        check_database(db)
    for name in ("task.json", "result.json"):
        for task in (destination / "runs").glob("*/" + name):
            atomic_json(task, remap(json.loads(task.read_text(encoding="utf-8"))))


def _replace_retry(src: Path, dst: Path) -> None:
    """Retry directory/file replace briefly on transient Windows locks."""
    for attempt in range(20):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def restore_workspace(archive, destination, expected_hash, control=lambda: None):
    archive, destination = Path(archive), Path(destination)
    if not archive.is_file():
        raise ValueError("BACKUP_ARCHIVE_MISSING: Không tìm thấy tệp ZIP sao lưu.")
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        while block := stream.read(1024**2):
            control()
            digest.update(block)
    if digest.hexdigest() != expected_hash:
        raise ValueError("BACKUP_CHECKSUM_MISMATCH")
    if destination.exists() or destination.is_symlink():
        raise ValueError("RESTORE_DESTINATION_EXISTS: Không ghi đè workspace đang có.")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    stage = Path(
        tempfile.mkdtemp(dir=destination.parent, prefix=".restore-staging-")
    )
    created_destination = False
    try:
        old = extract_snapshot(archive, stage, control)
        remap_snapshot(stage, old, target_root=destination.resolve())
        control()
        destination.mkdir(mode=0o700)
        created_destination = True
        with workspace_lock(destination):
            # Publish assets/runs first and studio.db last so a crash cannot leave
            # destination with studio.db before its supporting directories exist.
            for entry in sorted(stage.iterdir(), key=lambda p: p.name == "studio.db"):
                control()
                _replace_retry(entry, destination / entry.name)
        return dict(
            directory=str(destination.resolve()),
            message="Đã khôi phục vào thư mục mới. Khởi động lại với --data-dir trỏ tới thư mục này (chế độ tài khoản cần đăng nhập lại).",
        )
    except WorkspaceBusy:
        # Another launcher acquired the new directory before we could lock it.
        raise
    except BaseException:
        # Only remove the new directory successfully created above.
        if created_destination:
            _rmtree_retry(destination)
        raise
    finally:
        _rmtree_retry(stage)
