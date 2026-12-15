"""Exercise real ENOSPC with a disposable Linux tmpfs. See docs/PRODUCTION.md."""

import errno
import os
from pathlib import Path
import shutil
import tempfile

from neurostudio.backup import restore_workspace
from neurostudio.maintenance import snapshot
from neurostudio.storage import Store
from neurostudio.util import file_hash

MIB = 1024**2


def exercise(base: Path, small: Path):
    source = base / "source"
    Store(source)
    sample = source / "datasets" / "sample.bin"
    sample.parent.mkdir(exist_ok=True)
    sample.write_bytes(os.urandom(2 * MIB))
    expected = file_hash(sample)

    archive = base / "snapshot.zip"
    digest = snapshot(source, archive)["sha256"]
    for name, operation in (
        ("backup", lambda: snapshot(source, small / "partial.zip")),
        ("restore", lambda: restore_workspace(archive, small / "partial", digest)),
    ):
        try:
            operation()
        except OSError as error:
            if error.errno != errno.ENOSPC:
                raise
        else:
            raise AssertionError(f"{name} should have failed with ENOSPC")
        assert not list(small.iterdir()), f"{name} left partial output"
        assert file_hash(sample) == expected and file_hash(archive) == digest
        print(f"PASS {name}: ENOSPC, clean destination, intact inputs")

    retry = base / "retry.zip"
    restored = base / "restored"
    retry_digest = snapshot(source, retry)["sha256"]
    restore_workspace(retry, restored, retry_digest)
    assert file_hash(restored / sample.relative_to(source)) == expected
    print("PASS retry: restored bytes match the source")


if __name__ == "__main__":
    root = Path("/mnt")
    limited = root / "small"
    if (
        not __debug__
        or not limited.is_mount()
        or shutil.disk_usage(limited).total != MIB
        or shutil.disk_usage(root).total != 16 * MIB
    ):
        raise SystemExit("Run inside the two temporary mounts in docs/PRODUCTION.md")
    with (
        tempfile.TemporaryDirectory(dir=root) as base,
        tempfile.TemporaryDirectory(dir=limited) as small,
    ):
        exercise(Path(base), Path(small))
