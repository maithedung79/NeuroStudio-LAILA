"""The launcher must reject changes before interpreting the archive (#125)."""
import hashlib
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest


@pytest.mark.parametrize("empty", [False, True])
def test_modified_download_fails_before_reading_manifest(tmp_path, empty):
    bundle = tmp_path / "bundle.zip"
    with ZipFile(bundle, "w") as archive:
        archive.writestr("OFFLINE_MANIFEST.json", "{}")
    original = bundle.read_bytes()
    expected = hashlib.sha256(original).hexdigest()
    bundle.write_bytes(bytes([original[0] ^ 1]) + original[1:])
    script = Path(__file__).parent / "ops" / "local_launch.py"
    result = subprocess.run(
        [sys.executable, str(script), "--bundle", str(bundle), "--sha256", "" if empty else expected],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0
    assert "Offline ZIP SHA-256 mismatch" in result.stderr
