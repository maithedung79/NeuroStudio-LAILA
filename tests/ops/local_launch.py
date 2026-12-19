"""Smoke test the actual personal launcher on Windows and Linux with a fresh installation."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import time
from zipfile import ZipFile

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[2]


def stage(target):
    target.mkdir()
    for item in (
        "LICENSE",
        "README.md",
        "THIRD_PARTY_NOTICES.md",
        "THIRD_PARTY_WEB_LICENSES.txt",
        "start-local.sh",
        "start.sh",
        "Start LAILA Local.cmd",
        "pyproject.toml",
        "hatch_build.py",
        "scripts/bootstrap.py",
        "scripts/bootstrap-uv.ps1",
        "packaging/core.lock",
        "packaging/uv.json",
    ):
        (target / item).parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / item, target / item)
    shutil.copytree(
        ROOT / "src", target / "src", ignore=shutil.ignore_patterns("__pycache__")
    )


@contextmanager
def launch(folder, data, *, offline, repeat):
    name = "Start Local.cmd" if offline else "Start LAILA Local.cmd"
    shell_name = "Start Local.sh" if offline else "start-local.sh"
    if offline:
        manifest = json.loads((folder / "OFFLINE_MANIFEST.json").read_text(encoding="utf-8"))
        if manifest.get("edition") == "client":
            name = "Start LAILA Client.cmd"
            shell_name = "Start LAILA Client.sh"
    command = (
        ["cmd.exe", "/d", "/c", "call", name]
        if os.name == "nt"
        else ["bash", shell_name]
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("NEUROSTUDIO_", "PYTHONPATH", "VIRTUAL_ENV"))
    }
    # Keep the cache empty on first launch and reuse only this installation's files.
    env["UV_CACHE_DIR"] = str(data.parent / "uv-cache")
    if offline or repeat:
        env.update(UV_OFFLINE="1", UV_PYTHON_DOWNLOADS="never")
    if offline:
        # A pre-warmed CI cache must not supply a wheel missing from the ZIP.
        env["UV_NO_INDEX"] = "1"
    log = data.parent / "launch.log"
    with log.open("wb") as out:
        proc = subprocess.Popen(
            [*command, "--no-browser", "--port", "0", "--data-dir", str(data)],
            cwd=folder,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
        )
    try:
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline and proc.poll() is None:
            match = re.search(
                rb"Neuro Studio: (http://127\.0\.0\.1:\d+)", log.read_bytes()
            )
            if match:
                break
            time.sleep(0.2)
        else:
            raise RuntimeError(log.read_text(errors="replace")[-3000:])
        with httpx.Client(
            base_url=match[1].decode() + "/api/v1/", timeout=15, trust_env=False
        ) as client:
            session = client.get("session").raise_for_status().json()
            assert session["accounts"] is False
            client.headers["X-NeuroStudio"] = session["token"]
            status = client.get("system/status").raise_for_status().json()
            assert status["engine_ready"] and status["worker_mode"] == "process"
            assert Path(status["data_directory"]).samefile(data)
            if offline:
                assert Path(status["engine_python"]).parent.parent.samefile(
                    folder / ".venv"
                )
            yield client
    finally:
        if proc.poll() is None:
            root = psutil.Process(proc.pid)
            children = root.children(recursive=True)
            for process in reversed([root, *children]):
                try:
                    process.terminate()
                except psutil.NoSuchProcess:
                    pass
            _, remaining = psutil.wait_procs(children, timeout=8)
            for process in remaining:
                process.kill()
        proc.wait(timeout=15)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bundle", type=Path, help="Offline ZIP or its extracted directory"
    )
    parser.add_argument("--sha256", help="Expected digest of the downloaded ZIP")
    parser.add_argument(
        "--loopback-only",
        action="store_true",
        help="Require an isolated Linux network namespace",
    )
    args = parser.parse_args()
    if args.loopback_only:
        interfaces = {name for _, name in socket.if_nameindex()}
        if interfaces != {"lo"}:
            raise RuntimeError("Expected only a loopback interface")
        print("PASS network isolation (loopback only)")
    if args.sha256 is not None and not (args.bundle and args.bundle.is_file()):
        parser.error("--sha256 requires a ZIP file")
    expected_build = None
    profile = None
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "Kho dữ liệu"
        folder = Path(tmp) / "LAILA thử"
        if args.bundle and args.bundle.is_file():
            with args.bundle.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
                if args.sha256 is not None and actual != args.sha256.lower():
                    raise ValueError("Offline ZIP SHA-256 mismatch")
                stream.seek(0)
                with ZipFile(stream) as archive:
                    manifest = json.loads(archive.read("OFFLINE_MANIFEST.json"))
                    expected_build = (manifest.get("build") or {}).get("build_id")
                    profile = manifest.get("profile")
                    print(
                        f"ZIP {manifest['platform']} {manifest.get('architecture')} "
                        f"{manifest.get('profile')} sha256={actual} build={expected_build}"
                    )
                    archive.extractall(folder)
            assert not (folder / ".venv").exists()
        elif args.bundle:
            folder = args.bundle.resolve(strict=True)
        else:
            stage(folder)
        # Only seed our disposable installs, never a directory supplied by a caller.
        existing_files = []
        if not args.bundle or args.bundle.is_file():
            existing_files.append(folder / ".laila-write-probe")
            if os.name == "nt" and not args.bundle:
                existing_files.append(folder / ".tools" / ".write-probe")
            for path in existing_files:
                path.parent.mkdir(exist_ok=True)
                with path.open("xb") as out:
                    out.write(b"keep this file")
        bundle_mb = (
            f"{args.bundle.stat().st_size / (1024 * 1024):.1f} MB"
            if args.bundle and args.bundle.is_file()
            else "source/dir"
        )
        t0 = time.monotonic()
        with launch(folder, data, offline=bool(args.bundle), repeat=False) as client:
            boot_seconds = time.monotonic() - t0
            if expected_build:
                status = client.get("system/status").raise_for_status().json()
                assert status["build"]["build_id"] == expected_build
            if profile:
                interpreter = folder / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
                subprocess.run([str(interpreter), "-I", "--version"], check=True)
            if profile in {"analysis", "cpu"}:
                engine = folder / (
                    ".venv/Scripts/python.exe"
                    if os.name == "nt"
                    else ".venv/bin/python"
                )
                smoke = {
                    "analysis": "import umap; print('UMAP', umap.__version__)",
                    "cpu": "import torch; print('PyTorch', torch.__version__); assert torch.ones(2).sum().item() == 2",
                }
                subprocess.run(
                    [str(engine), "-I", "-c", smoke[profile]], check=True, timeout=120
                )
            for path in existing_files:
                assert path.is_file() and path.read_bytes() == b"keep this file", path
            demo = client.get("templates").raise_for_status().json()["iris"]
            project = client.post("projects", json=demo).raise_for_status().json()
            spec = {"project_id": project["id"], "revision": project["revision"]}
            job = client.post("runs", json=spec).raise_for_status().json()
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                detail = client.get("runs/" + job["id"]).raise_for_status().json()
                if detail["state"] == "COMPLETED":
                    break
                assert detail["state"] not in {"FAILED", "CANCELLED", "INTERRUPTED"}, (
                    detail.get("error")
                )
                time.sleep(0.3)
            else:
                raise TimeoutError("Iris did not finish")
            assert detail["evaluation"]["split"] == "validation"

            # Also verify a synthetic CSV with Vietnamese labels & non-last target inside the clean/offline install.
            csv_body = "dài_cm,nhãn_loài,rộng_cm\n" + "".join(
                f"{1 + i * 0.1:.2f},{'nhóm_a' if i % 2 == 0 else 'nhóm_b'},{(i % 5) + 0.5:.1f}\n"
                for i in range(60)
            )
            imp = (
                client.post(
                    "datasets/import",
                    files={
                        "file": (
                            "du_lieu.csv",
                            csv_body.encode("utf-8-sig"),
                            "text/csv",
                        )
                    },
                )
                .raise_for_status()
                .json()
            )
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                imp_detail = client.get("runs/" + imp["id"]).raise_for_status().json()
                if imp_detail["state"] == "COMPLETED":
                    break
                assert imp_detail["state"] not in {
                    "FAILED",
                    "CANCELLED",
                    "INTERRUPTED",
                }, imp_detail.get("error")
                time.sleep(0.2)
            else:
                raise TimeoutError("CSV import did not finish")
            csv_ds = imp_detail["result"]["dataset"]["id"]
            csv_cfg = client.get("templates").raise_for_status().json()["iris"]
            csv_cfg["name"] = "CSV offline test"
            csv_cfg["data"]["dataset_id"] = csv_ds
            csv_cfg["data"]["target"] = "nhãn_loài"
            csv_cfg["data"]["features"] = []
            csv_cfg["classes"] = 2
            csv_project = (
                client.post("projects", json=csv_cfg).raise_for_status().json()
            )
            csv_job = (
                client.post(
                    "runs",
                    json={
                        "project_id": csv_project["id"],
                        "revision": csv_project["revision"],
                    },
                )
                .raise_for_status()
                .json()
            )
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                csv_detail = (
                    client.get("runs/" + csv_job["id"]).raise_for_status().json()
                )
                if csv_detail["state"] == "COMPLETED":
                    break
                assert csv_detail["state"] not in {
                    "FAILED",
                    "CANCELLED",
                    "INTERRUPTED",
                }, csv_detail.get("error")
                time.sleep(0.3)
            else:
                raise TimeoutError("CSV training did not finish")
            assert csv_detail["evaluation"]["split"] == "validation"
            sys_info = client.get("system/status").raise_for_status().json()
            print(
                f"PASS personal launcher, clean CPU install (version={sys_info['version']}, "
                f"bundle={bundle_mb}, startup={boot_seconds:.1f}s) and real Iris + CSV training"
            )
        with launch(folder, data, offline=bool(args.bundle), repeat=True) as client:
            if expected_build:
                status = client.get("system/status").raise_for_status().json()
                assert status["build"]["build_id"] == expected_build
            projects_by_id = {
                p["id"]: p for p in client.get("projects").raise_for_status().json()
            }
            assert projects_by_id == {
                project["id"]: project,
                csv_project["id"]: csv_project,
            }
            for run_id, expected in ((job["id"], detail), (csv_job["id"], csv_detail)):
                saved = client.get("runs/" + run_id).raise_for_status().json()
                assert saved["state"] == "COMPLETED"
                assert saved["evaluation"] == expected["evaluation"]
            print(
                "PASS offline restart, saved Iris + CSV projects and training history"
            )


if __name__ == "__main__":
    main()
