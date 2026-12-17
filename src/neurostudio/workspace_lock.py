"""The launcher and offline operator tools must never share a live workspace."""

from contextlib import contextmanager
import os
from pathlib import Path


class WorkspaceBusy(RuntimeError):
    pass


@contextmanager
def workspace_lock(root: Path, *, filename="workspace.lock"):
    path = root / filename
    if path.is_symlink() or path.is_junction():
        raise WorkspaceBusy("WORKSPACE_BUSY: Invalid lock file.")
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0, os.SEEK_END)
                if lock.tell() == 0:
                    lock.write(b"0")
                    lock.flush()
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise WorkspaceBusy(
                "WORKSPACE_BUSY: Stop Neuro Studio before maintenance."
            ) from exc
        yield
