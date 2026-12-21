"""Operator-owned CDI selection and an in-container PyTorch kernel probe.

The web client never supplies CDI names, container arguments or host paths.
Metal is supported by the native runtime; it cannot be injected into Linux Docker.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import re

VENDORS = {"nvidia.com/gpu": {"cuda"}, "amd.com/gpu": {"rocm"}, "intel.com/gpu": {"xpu"}}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,190}")


@dataclass(frozen=True)
class GpuDevice:
    selector: str
    identity: str = ""
    memory_mib: int | None = None
    groups: tuple[int, ...] = ()
    aliases: tuple[str, ...] = ()

    def __post_init__(self):
        kind, _, name = self.selector.partition("=")
        if kind not in VENDORS or not NAME.fullmatch(name) or name == "all" or ".." in name:
            raise ValueError("GPU_DEVICE_INVALID: Choose one CDI device, never all devices.")
        if self.memory_mib is not None and (type(self.memory_mib) is not int or not 64 <= self.memory_mib <= 1024**2):
            raise ValueError("GPU_MEMORY_BUDGET")
        if any(type(group) is not int or not 1 <= group <= 2**31-1 for group in self.groups):
            raise ValueError("GPU_DEVICE_GROUP")

    @property
    def vendor(self):
        return self.selector.partition("=")[0]

    @property
    def lock_name(self):
        return "gpu-" + hashlib.sha256((self.identity or self.selector).encode()).hexdigest() + ".lock"

    @property
    def label(self):
        return "io.laila.gpu-slot=" + self.lock_name[4:-5]


def discover(directories):
    """Read bounded JSON/YAML specs from trusted CDI directories.

    Device-node identity coalesces aliases for the same GPU into the same lock.
    Only Docker interprets the container edits; they are never sent by the web.
    """
    found = {}
    for directory in directories:
        directory = Path(directory)
        if not directory.exists():
            continue
        info = directory.stat()
        if directory.is_symlink() or not directory.is_dir() or info.st_uid not in {0, os.getuid()} or info.st_mode & 0o022:
            raise ValueError("GPU_CDI_DIRECTORY: CDI settings must be owned by root or the broker and not writable by others.")
        paths = sorted(directory.iterdir())
        if len(paths) > 512:
            raise ValueError("GPU_CDI_SIZE")
        for path in paths:
            if path.suffix not in {".json", ".yaml", ".yml"}:
                continue
            stat = path.stat()
            if path.is_symlink() or not path.is_file() or stat.st_uid not in {0, os.getuid()} or stat.st_mode & 0o022 or stat.st_size > 1024**2:
                raise ValueError("GPU_CDI_FILE")
            with path.open(encoding="utf-8") as stream:
                if path.suffix == ".json":
                    data = json.load(stream)
                else:
                    try:
                        import yaml
                    except ImportError as exc:
                        raise ValueError("GPU_CDI_YAML: Install neurostudio[gpu-broker] for YAML CDI specs.") from exc
                    try:
                        data = yaml.safe_load(stream)
                    except yaml.YAMLError as exc:
                        raise ValueError("GPU_CDI_YAML: Invalid CDI YAML configuration.") from exc
            if not isinstance(data, dict) or data.get("kind") not in VENDORS:
                continue
            devices = data.get("devices")
            if not isinstance(devices, list) or len(devices) > 512:
                raise ValueError("GPU_CDI_DEVICES")
            common_edits = data.get("containerEdits", {})
            if not isinstance(common_edits, dict) or not isinstance(common_edits.get("deviceNodes", []), list):
                raise ValueError("GPU_CDI_NODES")
            common_nodes = common_edits.get("deviceNodes", [])
            for item in devices:
                if not isinstance(item, dict) or item.get("name") == "all":
                    continue
                selector = data["kind"] + "=" + str(item.get("name", ""))
                edits = item.get("containerEdits", {})
                if not isinstance(edits, dict):
                    raise ValueError("GPU_CDI_NODES")
                nodes = edits.get("deviceNodes", [])
                if not isinstance(nodes, list):
                    raise ValueError("GPU_CDI_NODES")
                identity = sorted(str(node.get("hostPath") or node.get("path")) for node in nodes if isinstance(node, dict))
                identity = data["kind"] + ":" + json.dumps(identity) if identity else selector
                groups = set()
                # Common render nodes need their groups too, but must not merge
                # distinct per-device identities into a single shared-node lock.
                for node in [*common_nodes, *nodes]:
                    if not isinstance(node, dict):
                        raise ValueError("GPU_CDI_NODES")
                    try:
                        info = Path(node.get("hostPath") or node.get("path")).stat()
                        if info.st_gid > 0 and info.st_mode & 0o060 and not info.st_mode & 0o006:
                            groups.add(info.st_gid)
                    except (OSError, TypeError):
                        pass
                device = GpuDevice(selector, identity, groups=tuple(sorted(groups)))
                # Prefer persistent UUIDs over ordinal aliases when both exist.
                previous = found.get(device.identity)
                if previous is None:
                    found[device.identity] = device
                else:
                    preferred = device if ("GPU-" in selector or "MIG-" in selector) and len(selector) > len(previous.selector) else previous
                    found[device.identity] = replace(preferred, aliases=tuple(sorted({
                        previous.selector, device.selector, *previous.aliases,
                    } - {preferred.selector})))
    return sorted(found.values(), key=lambda d: ("MIG-" not in d.selector, d.selector))


def probe(*, cpu=False):
    from .engine import accelerators

    torch = accelerators.runtime()
    if cpu:
        # Prove the image really contains an executable PyTorch CPU runtime.
        a = torch.ones((4, 4), requires_grad=True)
        (a @ a).sum().backward()
        return {"v": 1, "backend": "cpu", "torch_version": str(torch.__version__)}
    devices = accelerators.available_devices(torch)
    if len(devices) != 1 or devices[0].type == "mps":
        raise RuntimeError("GPU_DEVICE_NOT_ASSIGNED: Exactly one Linux GPU must be visible.")
    device, _ = accelerators.choose_device("auto", fraction=.7, strict=True, torch=torch)
    budget = accelerators.configure_memory(device, .7, torch)
    return {"v": 1, "backend": accelerators.backend(device, torch), "memory_mib": budget // accelerators.MIB,
            "torch_version": str(torch.__version__)}


def main():
    parser = argparse.ArgumentParser(description="Probe the runtime inside a disposable worker")
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--details", action="store_true", help="Operator-only hardware/build diagnostics")
    args = parser.parse_args()
    try:
        if os.environ.get("NEUROSTUDIO_REQUIRE_LIMITS") == "1":
            from .worker_limits import enforced
            if not enforced():
                raise RuntimeError("WORKER_LIMITS")
        result = probe(cpu=args.cpu)
        if args.details:
            from .engine import accelerators
            from .build_info import get_build_info
            torch = accelerators.runtime()
            devices = accelerators.available_devices(torch)
            result.update(build=get_build_info(), devices=[accelerators.describe(d, torch) for d in devices],
                          cuda_runtime=getattr(torch.version, "cuda", None), hip_runtime=getattr(torch.version, "hip", None))
        print(json.dumps(result, allow_nan=False))
    except (RuntimeError, ValueError, ImportError, OSError, AssertionError) as error:
        import sys
        print("GPU_PROBE_FAILED: " + str(error), file=sys.stderr)
        raise SystemExit(78)


if __name__ == "__main__":
    main()
