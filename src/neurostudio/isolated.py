"""Worker image entry point. All job files live in a bounded, private tmpfs."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys

from . import transport as wire
from .docker_worker import validate_task
from .util import atomic_json, read_json


def compile_tabular(spec, dest, *, profile="tabular", kind="train"):
    from .compiler import compile_project
    from .core.schema import Project

    project = Project.model_validate(
        {k: v for k, v in spec.items() if k in Project.model_fields}
    )
    validate_task(kind, {"project": project.model_dump()}, profile=profile)
    compile_project(project, dest)


def execute(root: Path, reader, writer, kind: str, run_id: str, *, profile: str | None = None):
    from .worker import main as worker

    active_profile = profile or os.environ.get("NEUROSTUDIO_WORKER_PROFILE", "tabular")
    task = wire.receive(reader)
    if (
        task.get("kind") != kind
        or task.get("run_id") != run_id
        or not wire.valid_id(run_id)
    ):
        raise ValueError("WORKER_ID")
    validate_task(kind, task, profile=active_profile)
    inputs = root / "input"
    inputs.mkdir()
    files = wire.receive_files(reader, inputs, wire.INPUT_FILES)
    out = root / "runs" / run_id
    out.mkdir(parents=True)
    if task.get("parent_run"):
        parent = task["parent_run"]
        if not wire.valid_id(parent) or parent == run_id:
            raise ValueError("PARENT_ID")
        previous = root / "runs" / parent
        previous.mkdir()
        parent_files = (
            wire.EXPLORATION_FILES
            if kind == "exploration_export"
            else wire.PARENT_FILES
        )
        for name in files & parent_files:
            (inputs / name).replace(previous / name)
        task["run_directory"] = str(previous)
        if kind == "export":
            compile_tabular(
                read_json(previous / "config.json"),
                previous / "compiled-project",
                profile=active_profile,
                kind="export",
            )
    elif kind in {
        "export",
        "exploration_export",
        "inference",
        "evaluate",
        "study",
    }:
        raise ValueError("MISSING_PARENT")
    if kind == "train":
        compile_tabular(task["project"], out / "compiled-project", profile=active_profile)
    split = task.get("split_import")
    if split:
        if kind != "import" or not set(split["files"]) <= {
            "train",
            "validation",
            "test",
        }:
            raise ValueError("SPLIT_FILES")
        split["files"] = {key: str(inputs / (key + ".csv")) for key in split["files"]}
        split["directory"] = str(root / "prepared")
    elif task.get("dataset", {}).get("kind") == "csv":
        task["dataset"]["path"] = str(inputs / "source.csv")
    if kind == "clean":
        task["output_dataset"]["path"] = str(out / "data.csv")
    if kind in {"export", "exploration_export"}:
        task["output_directory"] = str(out / "export")
    atomic_json(out / "task.json", task)
    worker(
        out,
        on_event=lambda e: wire.send(
            writer, {"type": "event", "event": e}, wire.EVENT_BYTES
        ),
    )
    results = {}
    if read_json(out / "status.json", {}).get("state") == "COMPLETED":
        if split:
            shutil.move(root / "prepared" / "data.csv", out / "data.csv")
        for name in sorted(wire.output_files(kind, profile=active_profile)):
            if (out / name).is_file():
                results[name] = out / name
    wire.send_files(writer, results)


def main():
    if os.environ.get("NEUROSTUDIO_REQUIRE_LIMITS") == "1":
        from .worker_limits import enforced

        if not enforced():
            raise SystemExit(1)
    # Reserve the original stdout for framed results. ML libraries may print.
    kind, identifier = sys.argv[1:]
    with os.fdopen(os.dup(1), "wb") as writer:
        os.dup2(2, 1)
        watchdog = None
        if os.environ.get("NEUROSTUDIO_WORKER_PROFILE") == "torch-gpu":
            from .gpu_worker import probe
            from .engine.accelerators import start_watchdog
            try:
                probe()
                watchdog = start_watchdog()
            except (RuntimeError, ValueError, OSError, ImportError, AssertionError):
                raise SystemExit(78)
        try:
            execute(Path("/work"), sys.stdin.buffer, writer, kind, identifier)
        finally:
            if watchdog:
                watchdog[0].set()
                watchdog[1].join(timeout=1)


if __name__ == "__main__":
    main()
