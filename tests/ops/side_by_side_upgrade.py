"""Real Windows/Linux tabular upgrade on synthetic data, with a temporary test key.

Run with the trusted checkout's Python: python tests/ops/side_by_side_upgrade.py
--bundle /path/to/same-platform-offline.zip. Does not sign a production release.
Pass --previous-bundle to verify a transition between two distinct builds.
"""

import argparse
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import shlex
import subprocess
import sys
import tempfile
import time
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

from neurostudio.upgrade import (
    bundled_python,
    extract_package,
    stop_process,
    workspace_digest,
)
from neurostudio.util import file_hash


@contextmanager
def running(python, root, installation=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [str(python)]
    env = dict(os.environ, PYTHONUTF8="1")
    if installation:
        command += [str(installation / "offline_bootstrap.py")]
    else:
        command += ["-m", "neurostudio.launcher"]
        env["NEUROSTUDIO_ENGINE_PYTHON"] = str(python)
    command += ["--local", "--no-browser", "--data-dir", str(root), "--port", str(port)]
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(
            command,
            env=env,
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}/api/v1/", trust_env=False, timeout=10
            ) as api:
                deadline = time.monotonic() + 600
                while time.monotonic() < deadline:
                    assert process.poll() is None, "launcher exited"
                    try:
                        session = api.get("session")
                        session.raise_for_status()
                        break
                    except httpx.HTTPError:
                        time.sleep(0.2)
                else:
                    raise TimeoutError("launcher")
                assert session.json()["accounts"] is False
                api.headers["X-NeuroStudio"] = session.json()["token"]
                yield api
        finally:
            if process.poll() is None:
                stop_process(process)


def write(api, path, body=None, method="POST", **kwargs):
    response = api.request(method, path, json=body, **kwargs)
    response.raise_for_status()
    return response.json()


def wait(api, job):
    for _ in range(600):
        value = api.get("runs/" + job["id"]).json()
        if value["state"] == "COMPLETED":
            return value
        assert value["state"] not in {"FAILED", "CANCELLED", "INTERRUPTED"}, value.get(
            "error"
        )
        time.sleep(0.2)
    raise TimeoutError(job["kind"])


def maintenance(installation, action, options, outside, *, shell=False):
    python = (
        installation
        / ".venv"
        / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    command = [
        str(python),
        "-I",
        "-B",
        str(installation / "offline_bootstrap.py"),
        "--maintenance",
        "upgrade",
        action,
    ]
    for key, value in options.items():
        command.extend(["--" + key.replace("_", "-"), str(value)])
    if action == "apply":
        command.append("--confirm")
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    if shell:
        if os.name == "nt":
            script = outside / "maintenance smoke.ps1"

            def literal(value):
                return "'" + value.replace("'", "''") + "'"

            script.write_text(
                "& "
                + " ".join(literal(value) for value in command)
                + "\nexit $LASTEXITCODE\n",
                encoding="utf-8-sig",
            )
            command = ["powershell.exe", "-NoProfile", "-File", str(script)]
        else:
            command = ["bash", "-c", shlex.join(command)]
    result = subprocess.run(
        command,
        cwd=outside,
        env=env,
        capture_output=True,
        encoding="utf-8",
        timeout=600,
    )
    if result.returncode:
        raise AssertionError(result.stderr[-2000:])
    return json.loads(result.stdout)


def exercise(bundle, tmp, previous_bundle=None, client_bundle=None):
    with zipfile.ZipFile(bundle) as archive:
        manifest = json.loads(archive.read("OFFLINE_MANIFEST.json"))
    assert manifest["profile"] == "tabular"
    key = Ed25519PrivateKey.generate()  # Ephemeral test key, never written.
    release = dict(
        schema_version=1,
        product="NeuroStudio-LAILA",
        **manifest["build"],
        release_sequence=2,
        platform=manifest["platform"],
        architecture=manifest["architecture"],
        profile="tabular",
        bytes=bundle.stat().st_size,
        sha256=file_hash(bundle),
        key_id="test-only",
    )
    raw = json.dumps(release).encode()
    (tmp / "release.json").write_bytes(raw)
    (tmp / "release.sig").write_bytes(key.sign(raw))
    (tmp / "trust.json").write_text(
        json.dumps(
            dict(
                schema_version=1,
                keys={
                    "test-only": base64.b64encode(
                        key.public_key().public_bytes_raw()
                    ).decode()
                },
            )
        )
    )
    source, copied = tmp / "Kho cũ có dấu", tmp / "Kho sao chép có dấu"
    trusted = tmp / "Bản tin cậy có khoảng trắng"
    previous_bundle = previous_bundle or bundle
    with zipfile.ZipFile(previous_bundle) as archive:
        previous_manifest = json.loads(archive.read("OFFLINE_MANIFEST.json"))
    assert previous_manifest["profile"] == manifest["profile"]
    assert previous_manifest["platform"] == manifest["platform"]
    assert previous_manifest["architecture"] == manifest["architecture"]
    if previous_bundle != bundle:
        assert (
            previous_manifest["build"]["build_id"] != manifest["build"]["build_id"]
        ), "Use distinct builds to test an application upgrade"
    extract_package(previous_bundle, trusted)
    trusted_python = bundled_python(trusted)
    outside = tmp / "Ngoài thư mục bản cài"
    outside.mkdir()
    with running(trusted_python, source, trusted) as api:
        status = api.get("system/status").json()
        assert status["installation_profile"] == previous_manifest["profile"]
        assert status["build"]["build_id"] == previous_manifest["build"]["build_id"]
        assert status["local_active_jobs"] == 0
        assert status["engine_profile"] is None
        # Change only the workspace's engine-selection metadata. This is not a
        # claim that a second CPU/PyTorch engine has been installed.
        engine_file = source / "engine.json"
        engine_file.write_text('{"profile":"cpu"}', encoding="utf-8")
        switched = api.get("system/status").json()
        assert switched["engine_profile"] == "cpu"
        assert switched["installation_profile"] == manifest["profile"]
        engine_file.unlink()
        csv = "x,y,target\n" + "".join(f"{i},{i % 7},{i % 2}\n" for i in range(120))
        response = api.post(
            "datasets/import", files={"file": ("sample.csv", csv.encode(), "text/csv")}
        )
        response.raise_for_status()
        imported = wait(api, response.json())
        config = api.get("templates").json()["iris"]
        config["data"]["dataset_id"] = imported["result"]["dataset"]["id"]
        config["classes"] = 2
        project = write(api, "projects", config)
        runs = []
        for iteration in range(2):
            if iteration:
                for graph in config["graphs"]:
                    for node in graph["nodes"]:
                        if node["type"] == "LogisticRegression":
                            node["params"]["C"] = 0.25
                project = write(
                    api,
                    "projects/" + project["id"],
                    {"revision": project["revision"], "project": config},
                    method="PUT",
                )
            runs.append(
                wait(
                    api,
                    write(
                        api,
                        "runs",
                        {"project_id": project["id"], "revision": project["revision"]},
                    ),
                )
            )
        learning = write(
            api, "learning/data", {"completed": True, "quiz_answer": 0}, method="PUT"
        )
    baseline = workspace_digest(source)
    options = dict(
        data_dir=source,
        installation=tmp / "Bản cài mới",
        destination=copied,
        backup=tmp / "Trước cập nhật.zip",
        operation=tmp / "Lần nâng cấp",
        bundle=bundle,
        release=tmp / "release.json",
        signature=tmp / "release.sig",
        trust=tmp / "trust.json",
        profile="tabular",
        current_sequence=1,
    )
    installed_before = {
        str(path.relative_to(trusted)): (path.lstat().st_size, path.lstat().st_mtime_ns)
        for path in trusted.rglob("*")
    }
    assert (
        maintenance(trusted, "plan", options, outside, shell=True)["status"]
        == "planned"
    )
    assert maintenance(trusted, "plan", options, outside)["status"] == "planned"
    assert installed_before == {
        str(path.relative_to(trusted)): (path.lstat().st_size, path.lstat().st_mtime_ns)
        for path in trusted.rglob("*")
    }
    assert workspace_digest(source) == baseline
    receipt = maintenance(trusted, "apply", options, outside)
    assert receipt["build_id"] == manifest["build"]["build_id"]
    installation = options["installation"]
    new_python = bundled_python(installation)
    for action in ("status", "rollback"):
        checked = maintenance(
            trusted, action, {"operation": options["operation"]}, outside
        )
        assert checked["stage"] == "ready"
        assert checked["source_changed_since_snapshot"] is False
    with running(new_python, copied, installation) as api:
        assert (
            api.get("system/status").json()["installation_profile"]
            == manifest["profile"]
        )
        assert len(api.get("projects/" + project["id"] + "/versions").json()) == 2
        assert api.get("learning").is_success
        for expected in runs:
            actual = api.get("runs/" + expected["id"]).json()
            assert (
                actual["manifest"]["dataset_hash"]
                == expected["manifest"]["dataset_hash"]
            )
            assert actual["evaluation"] == expected["evaluation"]
            wait(api, write(api, "runs/" + expected["id"] + "/inference", {}))
        wait(
            api,
            write(
                api,
                "runs",
                {"project_id": project["id"], "revision": project["revision"]},
            ),
        )
    assert workspace_digest(source) == baseline
    with running(trusted_python, source, trusted) as api:
        assert (
            api.get("system/status").json()["build"]["build_id"]
            == previous_manifest["build"]["build_id"]
        )
        for expected in runs:
            assert (
                api.get("runs/" + expected["id"]).json()["evaluation"]
                == expected["evaluation"]
            )
    with running(new_python, copied, installation) as api:
        assert (
            api.get("system/status").json()["build"]["build_id"] == receipt["build_id"]
        )
    if client_bundle is not None:
        # Legacy releases accepted the generic launchers only. Upgrade their CLI
        # with a genuine generic build first, then exercise the actual Client ZIP
        # through that updated CLI. Never patch or relabel the old application.
        with zipfile.ZipFile(client_bundle) as archive:
            client_manifest = json.loads(archive.read("OFFLINE_MANIFEST.json"))
        assert client_manifest["edition"] == "client"
        assert client_manifest["build"]["build_id"] == manifest["build"]["build_id"]
        client_release = {**release, **client_manifest["build"], "release_sequence": 3,
                          "bytes": client_bundle.stat().st_size, "sha256": file_hash(client_bundle)}
        client_raw = json.dumps(client_release).encode()
        (tmp / "client-release.json").write_bytes(client_raw)
        (tmp / "client-release.sig").write_bytes(key.sign(client_raw))
        client_options = {**options, "data_dir": copied, "installation": tmp / "Client mới",
                          "destination": tmp / "Kho Client sao chép", "backup": tmp / "Trước Client.zip",
                          "operation": tmp / "Lần nâng cấp Client", "bundle": client_bundle,
                          "release": tmp / "client-release.json", "signature": tmp / "client-release.sig",
                          "current_sequence": 2}
        before_client = workspace_digest(copied)
        for _ in range(2):
            assert maintenance(installation, "plan", client_options, outside)["status"] == "planned"
        client_receipt = maintenance(installation, "apply", client_options, outside)
        assert client_receipt["build_id"] == manifest["build"]["build_id"]
        for action in ("status", "rollback"):
            assert maintenance(installation, action, {"operation": client_options["operation"]}, outside)["stage"] == "ready"
        client_installation = client_options["installation"]
        with running(bundled_python(client_installation), client_options["destination"], client_installation) as api:
            assert api.get("system/status").json()["build"]["build_id"] == client_receipt["build_id"]
            assert len(api.get("projects/" + project["id"] + "/versions").json()) == 2
            wait(api, write(api, "runs", {"project_id": project["id"], "revision": project["revision"]}))
        assert workspace_digest(copied) == before_client
        assert workspace_digest(source) == baseline
    print(
        json.dumps(
            dict(
                result="PASS",
                platform=sys.platform,
                previous_build_id=previous_manifest["build"]["build_id"],
                distinct_builds=(
                    previous_manifest["build"]["build_id"] != manifest["build"]["build_id"]
                ),
                receipt=receipt,
                two_csv_runs=True,
                two_revisions=True,
                predictions=True,
                new_training=True,
                old_workspace_preserved=True,
                rollback_and_reopen=True,
                maintenance_cli_outside_checkout=True,
                package_profile_independent_of_engine=True,
                learning_recorded=bool(learning),
                client_upgrade_after_legacy_bridge=client_bundle is not None,
            ),
            ensure_ascii=False,
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument(
        "--previous-bundle", type=Path,
        help="Trusted older ZIP; must have a different Build ID from --bundle",
    )
    parser.add_argument("--client-bundle", type=Path, help="Genuine Client package verified after updating the legacy CLI")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="LAILA upgrade ") as folder:
        exercise(
            args.bundle.resolve(), Path(folder),
            args.previous_bundle.resolve() if args.previous_bundle else None,
            args.client_bundle.resolve() if args.client_bundle else None,
        )


if __name__ == "__main__":
    main()
