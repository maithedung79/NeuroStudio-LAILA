"""Install the Linux server wheel into this release's own virtual environment."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys


def verify(root):
    manifest = json.loads((root / "SERVER_MANIFEST.json").read_text(encoding="utf-8"))
    for name, expected in manifest["files"].items():
        path = root / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise SystemExit(f"SERVER_CHECKSUM: {name}. Extract the original ZIP again.")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Use only bundled wheelhouse")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    manifest = verify(root)
    if args.verify_only:
        print("Verified", manifest["build"]["build_id"])
        return
    if sys.platform != "linux" or platform.machine().lower() not in ("x86_64", "amd64"):
        raise SystemExit("LAILA Server requires Linux x86-64. Use LAILA Client on Windows.")
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Run this installer with Python 3.12 (including venv/pip support).")
    if args.offline and not (root / "wheelhouse").is_dir():
        raise SystemExit("SERVER_WHEELS_MISSING: This package needs internet for first setup.")
    identity = hashlib.sha256((root / "SERVER_MANIFEST.json").read_bytes()).hexdigest()
    venv = root / "venv"
    marker = venv / "laila-server-ready"
    if marker.exists() and (venv / "bin/python").is_file() and marker.read_text(encoding="utf-8") == identity:
        print("LAILA Server is already installed. Run bash start-server.sh")
        return
    if venv.exists():
        raise SystemExit("SERVER_ENV_EXISTS: Extract into a new directory before installing/retrying.")
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    python = venv / "bin/python"
    pip = [str(python), "-m", "pip", "--isolated", "install", "--disable-pip-version-check"]
    source = ["--no-index", "--find-links", str(root / "wheelhouse")] if args.offline else []
    subprocess.run([*pip, *source, "--require-hashes", "-r", str(root / "requirements.lock")], check=True)
    subprocess.run([*pip, "--no-deps", "--no-index", str(root / manifest["wheel"])], check=True)
    subprocess.run([str(python), "-m", "pip", "--isolated", "check"], check=True)
    marker.write_text(identity, encoding="utf-8")
    print("Installed LAILA Server. Run bash start-server.sh (loopback only).")


if __name__ == "__main__":
    main()
