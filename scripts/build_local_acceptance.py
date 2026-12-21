"""Build a native, self-contained Local acceptance kit (no software installed globally)."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "packaging/local-acceptance"
spec = importlib.util.spec_from_file_location("gpu_bundle_common", ROOT / "scripts/build_windows_gpu_test.py")
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)


def build(output, cache, previous, *, wheel=None, allow_dirty=False):
    status = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True)
    if status.strip() and not allow_dirty:
        raise ValueError("Commit changes before building acceptance kits")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    baseline = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=previous, text=True).strip()
    if wheel is None:
        raise ValueError("Build the current wheel first and pass --wheel")
    identity = common.wheel_build_info(wheel)
    if not allow_dirty and (not identity["git_clean"] or identity["git_sha"] != commit[:12]):
        raise ValueError("Wheel must come from this clean commit")
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=previous, text=True).strip():
        raise ValueError("Previous source must be a clean checkout")
    system = "win32" if os.name == "nt" else "linux"
    label = "Windows" if os.name == "nt" else "Ubuntu"
    runtime_dir = "windows-gpu-test" if os.name == "nt" else "linux-gpu-test"
    runtime = json.loads((ROOT / "packaging" / runtime_dir / "runtime.json").read_text())
    cache.mkdir(parents=True, exist_ok=True)
    python = common.download(runtime["python"], cache)
    output.mkdir(parents=True, exist_ok=True)
    target = output / f"LAILA-Local-Acceptance-{label}-x64.zip"
    with tempfile.TemporaryDirectory(prefix="local-kit-", dir=cache.parent) as temporary:
        stage = Path(temporary)
        common.extract_python(python, stage, system=system)
        if os.name == "nt":
            tools = stage / "tools"
            tools.mkdir()
            shutil.copyfile(common.download(runtime["visual_cpp"], cache), tools / "vc_redist.x64.exe")
            shutil.copyfile(ROOT / "packaging/windows-gpu-test/repair-vc.ps1", stage / "repair-vc.ps1")
        for path in stage.rglob("*"):
            if path.is_symlink():
                if not path.is_file():
                    raise ValueError("Unexpected portable runtime directory alias")
                resolved = path.resolve()
                path.unlink()
                shutil.copyfile(resolved, path)
        payloads = stage / "payloads"
        payloads.mkdir()
        bundles = {}
        for name, source, profile, edition in [
            ("tabular", ROOT, "tabular", "client"), ("analysis", ROOT, "analysis", "client"),
            ("cpu", ROOT, "cpu", "client"), ("previous", previous, "tabular", "client"),
            ("cli", ROOT, "tabular", None),
        ]:
            dest = payloads / name
            # Use each checkout's real builder and source; never relabel the new app as old.
            code = (
                "import sys;from pathlib import Path;"
                "sys.path.insert(0,sys.argv[1]);from neurostudio.offline import build_offline;"
                "build_offline(Path(sys.argv[2]),profile=sys.argv[3],edition=sys.argv[4] or None)"
            )
            subprocess.run([sys.executable, "-B", "-c", code, str(source / "src"), str(dest), profile, edition or ""],
                           cwd=source, check=True)
            archive = dest.with_suffix(".zip")
            with zipfile.ZipFile(archive) as bundle:
                manifest = json.loads(bundle.read("OFFLINE_MANIFEST.json"))
            bundles[name] = {"path": f"payloads/{name}.zip", "sha256": common.digest(archive),
                             "bytes": archive.stat().st_size, "build": manifest["build"],
                             "profile": profile, "edition": edition or "generic"}
            # build_offline publishes only the ZIP and removes its private staging directory.
            if dest.exists():
                shutil.rmtree(dest)
        if bundles["previous"]["build"]["build_id"] == bundles["tabular"]["build"]["build_id"]:
            raise ValueError("Upgrade acceptance requires two different real Build IDs")
        if bundles["cli"]["build"]["build_id"] != bundles["tabular"]["build"]["build_id"]:
            raise ValueError("Generic and Client candidate must contain the same real application")
        tools = stage / "tools"
        tools.mkdir(exist_ok=True)
        uv_name = "uv.exe" if os.name == "nt" else "uv"
        with zipfile.ZipFile(payloads / "tabular.zip") as bundle:
            (tools / uv_name).write_bytes(bundle.read("tools/" + uv_name))
        (stage / "wheel").mkdir()
        shutil.copyfile(wheel, stage / "wheel" / wheel.name)
        suite = stage / "suite"
        # Only committed public source, never local caches, reports or user WIP.
        tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode("utf-8").split("\0")
        for name in filter(None, tracked):
            source = ROOT / name
            if source.is_file():
                target_file = suite / name
                target_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target_file)
        uv = shutil.which("uv")
        if not uv:
            raise ValueError("uv is required for the builder")
        tool_lock = stage / "tool-requirements.lock"
        subprocess.run([uv, "pip", "compile", "--python", "3.12", "--generate-hashes",
                        str(ROOT / "packaging/core.lock"), str(ROOT / "src/neurostudio/engine-base.lock"),
                        str(TEMPLATES / "tools.in"), "-o", str(tool_lock)], cwd=ROOT, check=True)
        tool_wheels = stage / "tool-wheels"
        tool_wheels.mkdir()
        subprocess.run([uv, "run", "--no-project", "--python", "3.12", "--with", "pip==25.1.1", "python", "-m", "pip",
                        "download", "--only-binary=:all:", "--require-hashes", "-r", str(tool_lock), "--dest", str(tool_wheels)], check=True)
        browser_env = dict(os.environ, PLAYWRIGHT_BROWSERS_PATH=str(stage / "browser"))
        subprocess.run([uv, "run", "--no-project", "--python", "3.12", "--with", "playwright==1.62.0", "python", "-m",
                        "playwright", "install", "--only-shell", "chromium"], env=browser_env, check=True)
        for path in stage.rglob("*"):
            if path.is_symlink():
                if not path.is_file():
                    raise ValueError("Unexpected directory alias in final kit")
                resolved = path.resolve()
                path.unlink()
                shutil.copyfile(resolved, path)
        for name in ("bootstrap.py", "cases.py", "closure.py", "network.py", "novice.py", "novice.html", "cleanup.py", "manual.html", "README-VI.txt"):
            shutil.copyfile(TEMPLATES / name, stage / name)
        for name in ("LOCAL.md", "NOVICE_USABILITY_SCRIPT.md"):
            shutil.copyfile(ROOT / "docs" / name, stage / name)
        shutil.copyfile(ROOT / "docs/fixtures/diem_thi_mau.csv", stage / "diem_thi_mau.csv")
        shutil.copyfile(ROOT / "src/neurostudio/winjob.py", stage / "winjob.py")
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_WEB_LICENSES.txt"):
            shutil.copyfile(ROOT / name, stage / name)
        launchers = ("Run-Local-Acceptance.bat", "Run-Local-Acceptance.cmd", "Run-Local-Acceptance.ps1") if os.name == "nt" else ("Run-Local-Acceptance.sh",)
        for name in launchers:
            data = (TEMPLATES / name).read_bytes().replace(b"\r\n", b"\n")
            if name.endswith((".bat", ".cmd")):
                data = data.replace(b"\n", b"\r\n")
            (stage / name).write_bytes(data)
        manifest = {"schema": 1, "scope": "local-acceptance", "platform": system,
                    "commit": commit, "previous_commit": baseline, "source_dirty": bool(status.strip()),
                    "bundles": bundles, "runtime": runtime,
                    "closure": {"schema": 1, "wheel": "wheel/" + wheel.name, "suite": "suite",
                                "tools_lock": "tool-requirements.lock", "tool_wheels": "tool-wheels", "browser": "browser"},
                    "files": {p.relative_to(stage).as_posix(): common.digest(p)
                              for p in sorted(stage.rglob("*")) if p.is_file()}}
        (stage / "bundle.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        (stage / "SHA256SUMS").write_text("".join(
            common.digest(p) + "  " + p.relative_to(stage).as_posix() + "\n"
            for p in sorted(stage.rglob("*")) if p.is_file()), encoding="utf-8")
        # Payload ZIPs already contain compressed wheels; ZIP_STORED avoids a costly second compression.
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    bundle.write(path, "LAILA-Local-Acceptance/" + path.relative_to(stage).as_posix(),
                                 compress_type=zipfile.ZIP_STORED if path.suffix == ".zip" else zipfile.ZIP_DEFLATED)
    target.with_suffix(".zip.sha256").write_text(common.digest(target) + "\n", encoding="ascii")
    print(target, flush=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist/local-acceptance")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "work/local-acceptance/cache")
    parser.add_argument("--previous-source", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--allow-dirty", action="store_true")
    args = parser.parse_args()
    build(args.output_dir.resolve(), args.cache_dir.resolve(), args.previous_source.resolve(), wheel=args.wheel.resolve(), allow_dirty=args.allow_dirty)
