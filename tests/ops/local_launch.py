"""Smoke test the actual personal launcher on Windows and Linux with a fresh installation."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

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
    command = (
        ["cmd.exe", "/d", "/c", "call", name]
        if os.name == "nt"
        else ["bash", "Start Local.sh" if offline else "start-local.sh"]
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("NEUROSTUDIO_", "PYTHONPATH", "VIRTUAL_ENV"))
    }
    if offline or repeat:
        env.update(UV_OFFLINE="1", UV_PYTHON_DOWNLOADS="never")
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
    parser.add_argument("--bundle", type=Path, help="Freshly extracted offline ZIP")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "Kho dữ liệu"
        folder = args.bundle.resolve() if args.bundle else Path(tmp) / "LAILA thử"
        if not args.bundle:
            stage(folder)
        with launch(folder, data, offline=bool(args.bundle), repeat=False) as client:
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
            print("PASS personal launcher, clean CPU install and real Iris training")
        with launch(folder, data, offline=bool(args.bundle), repeat=True) as client:
            assert client.get("projects").raise_for_status().json() == [project]
            assert client.get("runs/" + job["id"]).json()["state"] == "COMPLETED"
            print("PASS offline restart, saved project and training history")


if __name__ == "__main__":
    main()
