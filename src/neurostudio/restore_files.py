"""Two-phase local restore. The browser never supplies an absolute server path."""

from dataclasses import dataclass, field
import hashlib
import json
import logging
from pathlib import Path, PureWindowsPath
import re
import secrets
import shutil
import stat
import threading
import time
import zipfile

from fastapi import APIRouter, UploadFile
from pydantic import BaseModel, Field

from .backup import FORMAT, FOLDERS

CHUNK = 8 * 1024**2
RESERVE = 32 * 1024**2
UPLOAD_TTL = 30 * 60
TOKEN = re.compile(r"[0-9a-f]{32}")
logger = logging.getLogger(__name__)


class Begin(BaseModel):
    folder: str = Field(min_length=1, max_length=100)
    size: int = Field(gt=0, strict=True)
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


@dataclass
class Upload:
    archive: Path
    destination: Path
    size: int
    sha256: str
    digest: object = field(default_factory=hashlib.sha256)
    operation_id: str = ""
    received: int = 0
    expanded: int = 0
    updated: float = field(default_factory=time.monotonic)


def check_destination(destination, required):
    if destination.exists() or destination.is_symlink():
        raise ValueError("RESTORE_DESTINATION_EXISTS")
    if required + RESERVE > shutil.disk_usage(destination.parent).free:
        raise ValueError("RESTORE_SPACE")


def inspect_backup(archive):
    try:
        with zipfile.ZipFile(archive) as z:
            manifest = z.getinfo("BACKUP_MANIFEST.json")
            if manifest.file_size > 64 * 1024**2:
                raise ValueError("RESTORE_MANIFEST_SIZE")
            data = json.loads(z.read(manifest))
            if (
                not isinstance(data, dict)
                or data.get("format") != FORMAT
                or not data.get("source_root")
            ):
                raise ValueError("RESTORE_FORMAT")
            files = data.get("files")
            if not isinstance(files, dict) or "studio.db" not in files:
                raise ValueError("RESTORE_FORMAT")
            if len(z.infolist()) != len(files) + 1 or set(z.namelist()) != set(
                files
            ) | {manifest.filename}:
                raise ValueError("RESTORE_FORMAT")
            total = 0
            for name, digest in files.items():
                parts = name.split("/")
                if name not in ("studio.db", "settings.json") and (
                    len(parts) < 2 or parts[0] not in FOLDERS
                ):
                    raise ValueError("RESTORE_FORMAT")
                if any(p in {"", ".", ".."} or "\\" in p or ":" in p for p in parts):
                    raise ValueError("RESTORE_FORMAT")
                if not isinstance(digest, str) or not re.fullmatch(
                    "[0-9a-f]{64}", digest
                ):
                    raise ValueError("RESTORE_FORMAT")
                total += z.getinfo(name).file_size
            if total <= 0:
                raise ValueError("RESTORE_FORMAT")
            return total
    except (
        KeyError,
        zipfile.BadZipFile,
        json.JSONDecodeError,
        RuntimeError,
        UnicodeError,
        OSError,
    ) as exc:
        raise ValueError("RESTORE_FORMAT") from exc


def cleanup_stale_uploads(store, pending=()):
    """Reap expired uploads left by an earlier process, never inputs owned by jobs."""
    inbox = store.root / ".restore-input"
    if inbox.is_symlink() or inbox.is_junction() or not inbox.is_dir():
        return
    cutoff = time.time() - UPLOAD_TTL
    try:
        paths = list(inbox.iterdir())
    except OSError:
        logger.warning("Could not inspect the restore inbox", exc_info=True)
        return
    protected = None
    for path in paths:
        if (
            path.suffix != ".zip"
            or not TOKEN.fullmatch(path.stem)
            or path.stem in pending
        ):
            continue
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_mtime > cutoff:
                continue
            if protected is None:
                # pending_jobs covers the whole queue, including running restores.
                protected = {
                    job["spec"].get("upload_token")
                    for job in store.pending_jobs()
                    if job["kind"] == "restore"
                }
            if path.stem not in protected:
                path.unlink(missing_ok=True)
        except FileNotFoundError:
            continue  # A worker just finished and removed its input.
        except OSError:
            logger.warning("Could not remove an expired restore upload", exc_info=True)


def discard_upload(root, job):
    if job["kind"] != "restore":
        return
    token = job["spec"].get("upload_token")
    inbox = Path(root) / ".restore-input"
    if (
        token
        and TOKEN.fullmatch(token)
        and not inbox.is_symlink()
        and not inbox.is_junction()
    ):
        try:
            (inbox / (token + ".zip")).unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove the restore input", exc_info=True)


def routes(store, enqueue):
    router = APIRouter(prefix="/api/v1/system/restore-file")
    pending = {}
    lock = threading.Lock()

    def forget(token):
        upload = pending.pop(token, None)
        if upload:
            upload.archive.unlink(missing_ok=True)
        return upload is not None

    @router.post("")
    def begin(body: Begin):
        name = body.folder
        if (
            name.startswith(".")
            or name.strip() != name
            or name.endswith(".")
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or PureWindowsPath(name).is_reserved()
        ):
            raise ValueError("RESTORE_FOLDER")
        dest = store.root.resolve().parent / name
        inbox = store.root / ".restore-input"
        if inbox.is_symlink() or inbox.is_junction():
            raise ValueError("RESTORE_FOLDER")
        inbox.mkdir(exist_ok=True, mode=0o700)
        with lock:
            for key, item in list(pending.items()):
                if time.monotonic() - item.updated > UPLOAD_TTL:
                    forget(key)
            cleanup_stale_uploads(store, pending)
            check_destination(dest, body.size)
            token = secrets.token_hex(16)
            path = inbox / (token + ".zip")
            path.touch(mode=0o600, exist_ok=False)
            operation = secrets.token_hex(16)
            pending[token] = Upload(path, dest, body.size, body.sha256.lower(), operation_id=operation)
        return {"token": token, "chunk": CHUNK, "operation_id": operation}

    @router.post("/{token}/chunk")
    def chunk(token: str, offset: int, file: UploadFile):
        with lock:
            item = pending.get(token)
            if not item or offset != item.received or item.expanded:
                raise ValueError("RESTORE_UPLOAD")
            try:
                data = file.file.read(CHUNK + 1)
                if not data or len(data) > CHUNK or offset + len(data) > item.size:
                    raise ValueError("RESTORE_UPLOAD")
                check_destination(item.destination, len(data))
                with item.archive.open("ab") as out:
                    out.write(data)
                item.digest.update(data)
                item.received += len(data)
                item.updated = time.monotonic()
                if item.received < item.size:
                    return {"received": item.received}
                if item.digest.hexdigest() != item.sha256:
                    raise ValueError("BACKUP_CHECKSUM_MISMATCH")
                item.expanded = inspect_backup(item.archive)
                check_destination(item.destination, item.expanded)
                return {
                    "received": item.received,
                    "destination": str(item.destination),
                    "expanded": item.expanded,
                    "sha256": item.sha256,
                }
            except OSError as exc:
                forget(token)
                raise ValueError("RESTORE_SPACE") from exc
            except BaseException:
                forget(token)
                raise

    @router.delete("/{token}")
    def cancel(token: str):
        with lock:
            return {"discarded": forget(token)}

    @router.get("/operations/{operation_id}")
    def operation(operation_id: str):
        from .util import read_json
        if not TOKEN.fullmatch(operation_id):
            raise KeyError("operation")
        job = store.job_by_key("restore-operation-" + operation_id)
        if job["kind"] != "restore":
            raise KeyError("operation")
        destination = Path(job["spec"]["destination"])
        result = read_json(store.root / "runs" / job["id"] / "result.json", {})
        return dict(id=job["id"], state=job["state"], folder=destination.name,
                    restored=job["state"] == "COMPLETED" and result.get("directory") == str(destination) and destination.is_dir())

    @router.post("/{token}/confirm")
    def confirm(token: str, operation_id: str | None = None):
        with lock:
            if operation_id is not None:
                if not TOKEN.fullmatch(operation_id):
                    raise ValueError("RESTORE_OPERATION")
                try:
                    existing = store.job_by_key("restore-operation-" + operation_id)
                except KeyError:
                    pass
                else:
                    if existing["kind"] != "restore" or existing["spec"].get("upload_token") != token:
                        raise ValueError("RESTORE_OPERATION")
                    return existing
            item = pending.get(token)
            if not item or not item.expanded:
                raise ValueError("RESTORE_UPLOAD")
            if operation_id is not None and operation_id != item.operation_id:
                raise ValueError("RESTORE_OPERATION")
            if time.monotonic() - item.updated > UPLOAD_TTL:
                forget(token)
                raise ValueError("RESTORE_UPLOAD_EXPIRED")
            check_destination(item.destination, item.expanded)
            job = enqueue(
                store,
                "restore",
                dict(
                    archive=str(item.archive),
                    destination=str(item.destination),
                    sha256=item.sha256,
                    upload_token=token,
                ),
                key="restore-operation-" + item.operation_id,
            )
            pending.pop(token)
            return job

    return router
