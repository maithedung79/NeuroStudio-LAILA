"""Deployment checks for an HTTPS web service separated from its CPU broker."""

from __future__ import annotations

from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import sys

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .auth.bootstrap import parse_origin
from .auth.mailer import Mailer

MINIMUM_FREE = 250 * 1024**2
router = APIRouter(include_in_schema=False)


class WorkerUnavailable(Exception):
    """The isolated worker cannot currently accept work."""


def docker_access() -> bool:
    """Reject common direct Docker grants. The OS service boundary remains essential."""
    if any(os.environ.get(key) for key in ("DOCKER_HOST", "DOCKER_CONTEXT")):
        return True
    paths = [Path("/var/run/docker.sock"), Path("/run/docker.sock")]
    if runtime := os.getenv("XDG_RUNTIME_DIR"):
        paths.append(Path(runtime) / "docker.sock")
    return any(os.access(path, os.W_OK) for path in paths)


def deployment_mailer(
    *, accounts, start_worker, worker_image, worker_socket, trusted_origin, root
):
    """Validate the deployment contract before opening or upgrading SQLite."""
    if sys.platform != "linux" or not accounts or not start_worker:
        raise ValueError(
            "--production requires a Linux account server and a running supervisor."
        )
    if not parse_origin(trusted_origin):
        raise ValueError("--production requires an explicit HTTPS --trusted-origin.")
    if (
        worker_image is not None
        or not worker_socket
        or not Path(worker_socket).is_absolute()
    ):
        raise ValueError(
            "--production requires an absolute --worker-socket, not an image."
        )
    if Path(worker_socket).resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("Place the broker socket outside the data directory.")
    if os.geteuid() == 0 or docker_access():
        raise ValueError(
            "Run the production web service as a non-root user without Docker access."
        )
    mailer = Mailer.configured()
    if not mailer:
        raise ValueError("--production requires verified email through SMTP with TLS.")
    return mailer


def ready(state) -> bool:
    """Test the real dependencies without creating accounts, jobs, cookies or mail."""
    supervisor = state.supervisor
    if (
        supervisor.halt.is_set()
        or not supervisor.thread
        or not supervisor.thread.is_alive()
    ):
        return False
    root = state.store.root
    try:
        if not (Path(__file__).parent / "static" / "index.html").is_file():
            return False
        if shutil.disk_usage(root).free < MINIMUM_FREE or not os.access(root, os.W_OK):
            return False
        # A read-only connection must never recreate a missing database.
        uri = (root / "studio.db").resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.3)) as db:
            if db.execute("SELECT value FROM meta WHERE key='schema'").fetchone() != (
                "2",
            ):
                return False
            db.execute("SELECT owner_id FROM jobs LIMIT 1").fetchone()
        if supervisor.worker_socket and not supervisor.worker_available():
            return False
    except (OSError, sqlite3.Error):
        return False
    return True


def health_response(ok: bool):
    return JSONResponse(
        {"status": "ok" if ok else "unavailable"},
        status_code=200 if ok else 503,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/health/live")
async def liveness():
    return health_response(True)


@router.get("/health/ready")
def readiness(request: Request):
    return health_response(ready(request.app.state))
