"""Runs under uv's managed Python. No system Python or Node.js is required."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
if not (root / "src/neurostudio/static/index.html").exists():
    raise SystemExit(
        "Web assets chưa có. Dùng release ZIP hoặc chạy npm ci && npm run build trong apps/web cho developer."
    )
uv = os.environ.get("NEUROSTUDIO_UV", "uv")
venv = root / ".venv"
python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if not python.exists():
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".laila-write-") as probe:
            probe.write(b"ok")
    except OSError as exc:
        raise SystemExit(
            f"WRITE_PERMISSION_DENIED: Không có quyền ghi vào '{root}'. Hãy giải nén LAILA sang thư mục người dùng có quyền ghi rồi thử lại. ({exc})"
        )
    if shutil.disk_usage(root).free < 512 * 1024**2:
        raise SystemExit(
            "DISK_FULL: Cần tối thiểu 512 MB trống để tạo môi trường cài đặt LAILA. Giải phóng dung lượng đĩa rồi thử lại."
        )
    subprocess.run([uv, "venv", str(venv), "--python", sys.executable], check=True)
marker = venv / "neurostudio-installed"
lock = root / "packaging/core.lock"
key = hashlib.sha256(
    lock.read_bytes() + (root / "pyproject.toml").read_bytes()
).hexdigest()
if not marker.exists() or marker.read_text(encoding="utf-8") != key:
    subprocess.run(
        [
            uv,
            "pip",
            "install",
            "--python",
            str(python),
            "-r",
            str(lock),
            "--require-hashes",
        ],
        check=True,
    )
    subprocess.run(
        [uv, "pip", "install", "--python", str(python), "--no-deps", "-e", str(root)],
        check=True,
    )
    marker.write_text(key, encoding="utf-8")
# Personal launchers include the CPU engine. Keep its marker independent:
# running the account launcher must neither remove nor reinstall these packages.
if "--local" in sys.argv[1:] and not {"-h", "--help"}.intersection(sys.argv[1:]):
    engine = root / "src/neurostudio/engine-base.lock"
    engine_key = hashlib.sha256(engine.read_bytes() + key.encode()).hexdigest()
    engine_marker = venv / "neurostudio-tabular"
    if (
        not engine_marker.exists()
        or engine_marker.read_text(encoding="utf-8") != engine_key
    ):
        print("LAILA Local · Cài môi trường CPU cho Iris và CSV…", flush=True)
        subprocess.run(
            [
                uv,
                "pip",
                "install",
                "--python",
                str(python),
                "--require-hashes",
                "-r",
                str(lock),
                "-r",
                str(engine),
            ],
            check=True,
        )
        engine_marker.write_text(engine_key, encoding="utf-8")

raise SystemExit(
    subprocess.call([str(python), "-m", "neurostudio.launcher", *sys.argv[1:]])
)
