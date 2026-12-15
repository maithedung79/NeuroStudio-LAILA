from pathlib import Path
from types import SimpleNamespace

import pytest

from neurostudio import docker_worker
from neurostudio.storage import Store
from neurostudio.supervisor import Supervisor


def test_missing_image_stops_startup(tmp_path, monkeypatch):
    def unavailable(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(docker_worker.subprocess, "check_output", unavailable)
    with pytest.raises(ValueError):
        Supervisor(Store(tmp_path), worker_image="missing")


def test_limits_and_scoped_mounts(tmp_path, monkeypatch):
    monkeypatch.setattr(docker_worker.os, "getuid", lambda: 1234, raising=False)
    monkeypatch.setattr(docker_worker.os, "getgid", lambda: 1234, raising=False)
    root = tmp_path.resolve()
    current, parent, source = "a" * 32, "b" * 32, "c" * 32
    out = root / "runs" / current
    previous = root / "runs" / parent
    data = root / "datasets" / source
    for folder in [out, previous, data]:
        folder.mkdir(parents=True)
    dataset = dict(id=source, kind="csv", path=str(data / "source.csv"))
    workspace = SimpleNamespace(
        root=root, owner_id="owner", job=lambda i: {"id": i}, dataset=lambda i: dataset
    )
    job = dict(
        id=current,
        owner_id="owner",
        kind="evaluate",
        parent_id=parent,
        spec={"dataset": dataset},
    )
    args = docker_worker.command("image", workspace, job)
    mounts = [a for a in args if a.startswith("type=bind")]
    assert mounts == [
        f"type=bind,src={out},dst={out}",
        f"type=bind,src={previous},dst={previous},readonly",
        f"type=bind,src={data},dst={data},readonly",
    ]
    assert {
        "--read-only",
        "--network=none",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--memory=2g",
        "--pids-limit=128",
        "--cpus=2",
        "--pull=never",
        "1234:1234",
    } <= set(args)
    assert args[-2:] == ["image", str(out)]
    with pytest.raises(ValueError):
        docker_worker.command("image", workspace, dict(job, owner_id="other"))


@pytest.mark.parametrize(
    "kind,spec",
    [
        ("doctor", {}),
        ("download", {}),
        ("task_train", {}),
        ("train", {"project": {"backend": "torch"}}),
        ("import", {"dataset": {"kind": "images"}}),
        ("import", {"split_import": {"files": {"train": "images.zip"}}}),
    ],
)
def test_unsupported_work_is_rejected(kind, spec):
    with pytest.raises(ValueError, match="DOCKER_CPU_ONLY"):
        docker_worker.validate_task(kind, spec)


def test_mount_requires_direct_directory(tmp_path):
    root = tmp_path.resolve()
    with pytest.raises(ValueError):
        docker_worker.child(root, "runs", "../missing")
    path = root / "runs" / ("a" * 32)
    path.parent.mkdir()
    try:
        path.symlink_to(Path(root), target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks unavailable")
    with pytest.raises(ValueError):
        docker_worker.child(root, "runs", path.name)


def test_restart_never_runs_isolated_job_on_host(tmp_path, monkeypatch):
    import time

    store = Store(tmp_path)
    queued = Supervisor(store)
    queued.image = "configured"
    job = queued.submit(store, "profile", {"dataset": store.dataset("iris")})
    queued.ready(job["id"])
    restarted = Supervisor(store)
    launched = []

    def forbidden(*args, **kwargs):
        launched.append(True)
        raise AssertionError("unexpected host worker")

    monkeypatch.setattr(docker_worker.subprocess, "Popen", forbidden)
    restarted.start()
    try:
        deadline = time.monotonic() + 5
        while store.job(job["id"])["state"] != "FAILED":
            assert time.monotonic() < deadline
            time.sleep(0.05)
        assert not launched
        assert "--worker-image" in store.job(job["id"])["error"]
    finally:
        restarted.close()


def test_recover_only_worker_markers(tmp_path, monkeypatch):
    identifier = "a" * 32
    marker = tmp_path / ("docker-" + identifier)
    unrelated = tmp_path / "docker-settings"
    marker.touch()
    unrelated.touch()
    removed = []
    monkeypatch.setattr(docker_worker, "remove_container", removed.append)
    assert docker_worker.recover(tmp_path) == {identifier}
    assert removed == [identifier]
    assert not marker.exists() and unrelated.exists()


def test_export_reserves_space_before_enqueue(tmp_path, monkeypatch):
    store = Store(tmp_path)
    supervisor = Supervisor(store)
    original = supervisor.submit(store, "train", {})
    store.state(original["id"], "COMPLETED")
    folder = supervisor.directory(original["id"])
    (folder / "pipeline.joblib").write_bytes(b"model")
    available = SimpleNamespace(free=250 * 1024**2 + 9)
    monkeypatch.setattr("neurostudio.supervisor.shutil.disk_usage", lambda _: available)
    with pytest.raises(ValueError, match="DISK_FULL"):
        supervisor.submit(store, "export", {}, parent=original["id"])
    assert len(store.jobs()) == 1
    available.free += 1
    supervisor.check_export_space("export", original["id"])
