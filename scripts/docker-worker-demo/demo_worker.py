#!/usr/bin/env python3
"""Harmless demo worker simulating NeuroStudio worker isolation contracts."""
from __future__ import annotations

import argparse
import csv
import json
import os
import socket
import tempfile
import time
from pathlib import Path


def atomic_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def check_dataset_readonly(dataset_dir: Path) -> bool:
    """Return True if writing into dataset_dir is blocked."""
    probe = dataset_dir / f".write-probe-{os.getpid()}"
    try:
        probe.write_text("probe", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return False
    except OSError:
        return True


def check_network_isolated() -> bool:
    """Return True if outbound TCP connection is blocked."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.3)
    try:
        sock.connect(("1.1.1.1", 53))
        return False
    except OSError:
        return True
    finally:
        sock.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="NeuroStudio Docker worker isolation demo")
    parser.add_argument("directory", nargs="?", default="/workspace/run", help="Run directory")
    args = parser.parse_args()

    out = Path(args.directory)
    out.mkdir(parents=True, exist_ok=True)
    task = json.loads((out / "task.json").read_text(encoding="utf-8"))
    seq = 0

    def emit(kind: str, data: dict) -> None:
        nonlocal seq
        seq += 1
        event = {
            "seq": seq,
            "run_id": out.name,
            "type": kind,
            "time": time.time(),
            "data": data,
        }
        with (out / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
            f.flush()
        if kind == "status":
            atomic_json(out / "status.json", data)

    began = time.monotonic()
    timeout = float(task.get("timeout_seconds", 30))

    def control() -> None:
        if (out / "cancel").exists():
            raise InterruptedError("CANCELLED: Phát hiện file cờ cancel.")
        if time.monotonic() - began > timeout:
            raise TimeoutError("TIMEOUT: Đã vượt timeout_seconds.")

    try:
        emit("status", {"state": "PREPARING"})
        dataset_path = Path(task.get("dataset_path", "/workspace/dataset/sample.csv"))
        with dataset_path.open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        values = [float(r["value"]) for r in rows]

        emit("status", {"state": "RUNNING"})
        epochs = int(task.get("epochs", 3))
        step_delay = float(task.get("step_delay_seconds", 0.2))
        for epoch in range(1, epochs + 1):
            control()
            time.sleep(step_delay)
            emit("metric", {"epoch": epoch, "rows": len(values), "mean": sum(values) / max(1, len(values))})

        control()
        result = {
            "rows": len(values),
            "mean": sum(values) / max(1, len(values)),
            "min": min(values) if values else None,
            "max": max(values) if values else None,
            "isolation": {
                "uid": os.getuid(),
                "gid": os.getgid(),
                "dataset_readonly": check_dataset_readonly(dataset_path.parent),
                "network_isolated": check_network_isolated(),
                "tmp_dir": tempfile.gettempdir(),
            },
        }
        atomic_json(out / "result.json", result)
        emit("status", {"state": "COMPLETED"})
        return 0
    except InterruptedError as exc:
        emit("status", {"state": "CANCELLED", "message": str(exc)})
        return 0
    except Exception as exc:
        (out / "error.log").write_text(f"{type(exc).__name__}: {exc}\n", encoding="utf-8")
        emit("status", {"state": "FAILED", "message": f"{type(exc).__name__}: {exc}"})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
