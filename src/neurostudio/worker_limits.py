"""Check the limits actually applied to this process inside a cgroup v2 worker."""

import os
from pathlib import Path


def enforced(root=Path("/sys/fs/cgroup")) -> bool:
    def value(name):
        return (root / name).read_text(encoding="ascii").strip()

    memory_gib = 4 if os.environ.get("NEUROSTUDIO_WORKER_PROFILE") in {"torch-cpu", "torch-gpu"} else 2
    try:
        quota, period = map(int, value("cpu.max").split())
        return (
            0 < quota <= 2 * period
            and 0 < int(value("memory.max")) <= memory_gib * 1024**3
            and int(value("memory.swap.max")) == 0
            and 0 < int(value("pids.max")) <= 128
        )
    except (OSError, ValueError):
        # Missing cgroup controllers and "max" both mean there is no proof of
        # the requested upper bound. Docker may accept flags but ignore them.
        return False


if __name__ == "__main__":
    if not enforced():
        raise SystemExit(1)
    print("limits-ok")
