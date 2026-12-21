"""Build one pinned worker runtime per node; never install GPU wheels in the host venv."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
PROFILES = ("cpu", "torch-cpu", "cuda", "cuda-legacy", "rocm", "xpu")
BASE = "python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64"


def select_profile(requested, *, device="auto", directories=(), inventory=None):
    if requested != "auto":
        return requested
    sys.path.insert(0, str(ROOT / "src"))
    from neurostudio.hardware import hardware_inventory
    from neurostudio.gpu_worker import discover
    detected = inventory if inventory is not None else hardware_inventory()
    candidates = discover(directories)
    if device != "auto":
        candidates = [d for d in candidates if device == d.selector or device in d.aliases]
        if len(candidates) != 1:
            raise ValueError("BUILD_GPU_DEVICE: Pinned CDI device not found; no CPU fallback.")
    vendors = {d.vendor for d in candidates}
    if len(vendors) > 1:
        raise ValueError("BUILD_GPU_AMBIGUOUS: Choose --gpu-device or an explicit runtime for this node.")
    if vendors:
        vendor = next(iter(vendors))
        if vendor == "nvidia.com/gpu":
            return detected["recommended_profile"] if detected["recommended_profile"] in {"cuda", "cuda-legacy"} else "cuda"
        return {"amd.com/gpu": "rocm", "intel.com/gpu": "xpu"}[vendor]
    selected = detected["recommended_profile"]
    if selected == "mps":
        raise ValueError("BUILD_MPS_NATIVE: Metal requires native macOS, not Docker.")
    return "torch-cpu" if selected == "cpu" else selected


def local_requirements(text, wheels):
    """Keep hashes/markers while mapping only official Torch URLs to downloaded wheels."""
    try:
        from packaging.markers import Marker
    except ImportError:
        from pip._vendor.packaging.markers import Marker
    def replace(match):
        url = urlsplit(match[0])
        if url.hostname not in {"download.pytorch.org", "download-r2.pytorch.org"}:
            raise ValueError("BUILD_WHEEL_ORIGIN: Unexpected direct wheel origin")
        name = unquote(url.path.rsplit("/", 1)[-1])
        if "/" in name or "\\" in name or not name.endswith(".whl") or active and not (wheels / name).is_file():
            raise ValueError("BUILD_WHEEL_MISSING: " + name)
        return "file:///wheels/" + quote(name, safe="-_.+") + ("#" + url.fragment if url.fragment else "")
    lines=[]
    for line in re.sub(r"\\\r?\n", " ", text).splitlines():
        active=True
        if ' @ ' in line and ';' in line:
            marker=re.split(r'\s+--hash=',line.split(';',1)[1],maxsplit=1)[0].strip()
            active=Marker(marker).evaluate({'sys_platform':'linux','platform_machine':'x86_64',
                                           'platform_system':'Linux','os_name':'posix','python_version':'3.12'})
        lines.append(re.sub(r"(?<= @ )https://[^\s;]+", replace, line))
    return '\n'.join(lines)+'\n'


def plan(profile):
    if profile not in PROFILES:
        raise ValueError("BUILD_PROFILE")
    locks = ["core-runtime.lock", "engine-base.lock"]
    if profile != "cpu":
        locks.append("torch-" + ("cpu" if profile == "torch-cpu" else profile) + ".lock")
    # ROCm/XPU locks already include core/base requirements, with one consistent resolution.
    if profile in {"rocm", "xpu"}:
        locks = ["torch-" + profile + ".lock"]
    gpu = profile not in {"cpu", "torch-cpu"}
    return dict(profile=profile, worker_profile="torch-gpu" if gpu else "tabular" if profile == "cpu" else "torch-cpu",
                locks=locks, dockerfile="Dockerfile.gpu" if gpu else "Dockerfile" if profile == "cpu" else "Dockerfile.torch-cpu",
                tag="neurostudio-worker:" + ("torch-" + profile if gpu else profile),
                minimum_free_gib=45 if profile == "rocm" else 30 if gpu else 6 if profile == "torch-cpu" else 4,
                base=BASE, gpu=gpu)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", nargs="?", default="cpu", choices=(*PROFILES, "auto"))
    parser.add_argument("--gpu-device", default="auto")
    parser.add_argument("--cdi-dir", type=Path, action="append")
    parser.add_argument("--tag")
    parser.add_argument("--plan", action="store_true", help="Resolve the plan without downloading/building")
    parser.add_argument("--runtime-base", default=BASE, help="Digest-pinned Python 3.12 base; may supply an operator-tested Intel userspace driver")
    args = parser.parse_args()
    if sys.platform != "linux" or platform.machine().lower() not in {"x86_64", "amd64"} or sys.version_info[:2] != (3, 12):
        parser.error("Worker images require Linux x86-64 and Python 3.12; MPS is native macOS only.")
    try:
        if args.profile != 'auto' and args.gpu_device != 'auto':
            raise ValueError('BUILD_GPU_DEVICE: --gpu-device selects the runtime only with auto')
        selected = select_profile(args.profile, device=args.gpu_device, directories=args.cdi_dir or [Path('/etc/cdi'), Path('/var/run/cdi')])
        config = plan(selected)
        if not config['gpu'] and args.runtime_base != BASE:
            raise ValueError('BUILD_BASE: --runtime-base applies to GPU images only')
        if not re.fullmatch(r"[^\s]+@sha256:[0-9a-f]{64}", args.runtime_base):
            raise ValueError("BUILD_BASE: Use a digest-pinned runtime base")
        config['base'] = args.runtime_base
        config['tag'] = args.tag or config['tag']
        print(json.dumps(config), flush=True)
        if args.plan:
            return
        work = ROOT / "work"
        work.mkdir(exist_ok=True)
        if shutil.disk_usage(work).free < config['minimum_free_gib'] * 1024**3:
            raise ValueError(f"BUILD_DISK: Need at least {config['minimum_free_gib']} GiB free, including container layer copies. Use a larger GPU host.")
        with tempfile.TemporaryDirectory(prefix="worker-build-", dir=work) as tmp:
            folder = Path(tmp)
            requirements = folder / "requirements.txt"
            requirements.write_text("\n".join((ROOT / "src/neurostudio" / name).read_text() for name in config['locks']))
            subprocess.run([sys.executable, "-m", "pip", "--isolated", "download", "--only-binary=:all:", "--require-hashes",
                            "-r", str(requirements), "-d", str(folder)], check=True)
            requirements.write_text(local_requirements(requirements.read_text(), folder))
            subprocess.run(["uv", "build", "--wheel", "--out-dir", str(folder)], cwd=ROOT, check=True)
            shutil.copy2(ROOT / "packaging/worker" / config['dockerfile'], folder / "Dockerfile")
            command = ["docker", "build", "--network=default" if config['gpu'] else "--network=none",
                       "-t", config['tag']]
            if config['gpu']:
                command += ["--build-arg", "RUNTIME_BASE=" + config['base']]
            subprocess.run([*command, str(folder)], check=True)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(2, str(error) + "\n")


if __name__ == "__main__":
    main()
