"""Build distinct Client offline and Server Linux deployment downloads."""

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from neurostudio.build_info import get_build_info
from neurostudio.offline import build_offline

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build_server(output, wheel, *, wheelhouse=False):
    build = get_build_info()
    with zipfile.ZipFile(wheel) as archive:
        metadata = json.loads(archive.read("neurostudio/_build_meta.json"))
    if metadata.get("content_sha256") != build["content_sha256"]:
        raise ValueError("Server wheel differs from this source build; rebuild the wheel first")
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".laila-server-") as tmp:
        stage = Path(tmp) / "release"
        shutil.copytree(ROOT / "packaging/server", stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        # A Server ZIP built on Windows must still contain executable Linux text.
        for script in stage.glob("*.sh"):
            script.write_text(script.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        (stage / "wheels").mkdir()
        shutil.copy2(wheel, stage / "wheels" / wheel.name)
        locks = [ROOT / "src/neurostudio" / name for name in ("core-runtime.lock", "engine-base.lock", "gpu-broker.lock")]
        (stage / "requirements.lock").write_text(
            "\n".join(path.read_text(encoding="utf-8") for path in locks), encoding="utf-8"
        )
        shutil.copy2(ROOT / "packaging/worker/Dockerfile", stage / "worker.Dockerfile")
        # Documentation is selected from Git, never from a live workspace/cache.
        tracked = subprocess.check_output(["git", "ls-files", "docs"], cwd=ROOT, text=True).splitlines()
        for name in [*tracked, "LICENSE", "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_WEB_LICENSES.txt"]:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)
        if wheelhouse:
            if sys.platform != "linux" or platform.machine().lower() not in ("amd64", "x86_64") or sys.version_info[:2] != (3, 12):
                raise ValueError("Build the Server wheelhouse on Linux x86-64 with Python 3.12")
            subprocess.run([
                sys.executable, "-m", "pip", "--isolated", "download", "--only-binary=:all:",
                "--require-hashes", "-r", str(stage / "requirements.lock"),
                "-d", str(stage / "wheelhouse"),
            ], check=True)
        manifest = {
            "edition": "server", "platform": "linux", "architecture": "x86_64",
            "build": build, "wheel": "wheels/" + wheel.name,
            "offline_dependencies": wheelhouse,
            "files": {p.relative_to(stage).as_posix(): digest(p) for p in sorted(stage.rglob("*")) if p.is_file()},
        }
        (stage / "SERVER_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        pending = Path(tmp) / "release.zip"
        with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(stage).as_posix())
        if os.name == "nt":
            pending.rename(output)
        else:
            os.link(pending, output)
    return {"path": str(output), "sha256": digest(output), "bytes": output.stat().st_size, "build": build}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", choices=("client", "server"))
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist/distributions")
    parser.add_argument("--wheel", type=Path, help="Built application wheel (Server)")
    parser.add_argument("--wheelhouse", action="store_true", help="Bundle Linux dependency wheels (Server)")
    args = parser.parse_args()
    info = get_build_info()
    stamp = info["content_sha256"][:12]
    if args.edition == "client":
        if args.wheel or args.wheelhouse:
            parser.error("--wheel and --wheelhouse apply to Server only")
        platform_name = "windows" if sys.platform == "win32" else sys.platform
        result = build_offline(
            args.output_dir / f"LAILA-Client-{platform_name}-x64-{stamp}", edition="client",
            license_files=[ROOT / name for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_WEB_LICENSES.txt")],
        )
    else:
        if not args.wheel or not args.wheel.is_file():
            parser.error("Server requires --wheel pointing to a built application wheel")
        result = build_server(
            args.output_dir / f"LAILA-Server-linux-x64-{stamp}.zip", args.wheel.resolve(),
            wheelhouse=args.wheelhouse,
        )
    path = Path(result["path"])
    path.with_suffix(path.suffix + ".sha256").write_text(result["sha256"] + "\n", encoding="ascii")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
