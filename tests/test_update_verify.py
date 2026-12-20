import base64
import hashlib
import json
import zipfile

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from neurostudio.update_verify import UpdateError, verify_update


def package(tmp_path, *, profile="tabular", platform="linux", extra=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    files = {
        "README.txt": b"test installer",
        "app/neurostudio/__init__.py": b'__version__="0.0.2"',
    }
    if extra:
        files.update(extra)
    identity = hashlib.sha256()
    for name, content in sorted(files.items()):
        if name.startswith("app/neurostudio/"):
            relative = name[len("app/neurostudio/") :]
            identity.update(
                relative.encode()
                + b"\0"
                + hashlib.sha256(content).hexdigest().encode()
                + b"\n"
            )
    content_hash = identity.hexdigest()
    build = dict(
        version="0.0.2",
        build_id="0.0.2+" + content_hash[:12],
        content_sha256=content_hash,
        git_sha="b" * 40,
    )
    inner = dict(
        platform=platform,
        architecture="x86_64",
        profile=profile,
        build=build,
        files={
            name: hashlib.sha256(content).hexdigest() for name, content in files.items()
        },
    )
    archive = tmp_path / "update.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        for name, content in files.items():
            output.writestr(name, content)
        output.writestr("OFFLINE_MANIFEST.json", json.dumps(inner))
    manifest = dict(
        schema_version=1,
        product="NeuroStudio-LAILA",
        **build,
        release_sequence=2,
        platform=platform,
        architecture="x86_64",
        profile=profile,
        bytes=archive.stat().st_size,
        sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        key_id="test",
    )
    raw = json.dumps(manifest, sort_keys=True).encode()
    release = tmp_path / "release.json"
    release.write_bytes(raw)
    signature = tmp_path / "release.sig"
    signature.write_bytes(key.sign(raw))
    trust = tmp_path / "trusted.json"
    trust.write_text(
        json.dumps(
            dict(
                schema_version=1,
                keys={
                    "test": base64.b64encode(
                        key.public_key().public_bytes_raw()
                    ).decode()
                },
                revoked=[],
                minimum_sequence=0,
            )
        )
    )
    return archive, release, signature, trust, key, manifest


def verify(item, **kwargs):
    archive, release, signature, trust, _, _ = item
    return verify_update(
        archive,
        release,
        signature,
        trust,
        profile=kwargs.pop("profile", "tabular"),
        current_sequence=kwargs.pop("current_sequence", 1),
        host_platform=kwargs.pop("host_platform", "linux"),
        host_arch="x86_64",
        **kwargs,
    )


@pytest.mark.parametrize("profile", ["tabular", "analysis", "cpu"])
@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_valid_signed_metadata_for_profiles_and_platforms_is_read_only(
    tmp_path, profile, platform
):
    item = package(tmp_path, profile=profile, platform=platform)
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    result = verify(item, profile=profile, host_platform=platform)
    assert result["status"] == "verified"
    assert result["target_build_id"] == item[5]["build_id"]
    assert str(tmp_path) not in json.dumps(result)
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


@pytest.mark.parametrize("index", [0, 1, 2])
def test_each_tampered_signed_input_is_rejected(tmp_path, index):
    item = package(tmp_path)
    path = item[index]
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(data)
    with pytest.raises((UpdateError, ValueError)):
        verify(item)


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_signed_client_launchers_are_in_scope_but_arbitrary_root_programs_are_not(tmp_path, platform):
    launchers = {name: b"signed fixture launcher" for name in
                 ("Start LAILA Client.sh", "Start LAILA Client.cmd", "Start LAILA Client.ps1")}
    item = package(tmp_path / "client", platform=platform, extra=launchers)
    assert verify(item, host_platform=platform)["status"] == "verified"
    item = package(tmp_path / "other", platform=platform, extra={"Start LAILA Other.exe": b"outside scope"})
    with pytest.raises(UpdateError, match="UPDATE_ARCHIVE_SCOPE"):
        verify(item, host_platform=platform)


def test_untrusted_revoked_old_and_wrong_profile_are_rejected(tmp_path):
    item = package(tmp_path)
    with pytest.raises(UpdateError, match="UPDATE_OLD_RELEASE"):
        verify(item, current_sequence=2)
    with pytest.raises(UpdateError, match="UPDATE_PROFILE"):
        verify(item, profile="cpu")
    with pytest.raises(UpdateError, match="UPDATE_PLATFORM"):
        verify(item, host_platform="win32")
    trust = json.loads(item[3].read_text())
    trust["revoked"] = ["test"]
    item[3].write_text(json.dumps(trust))
    with pytest.raises(UpdateError, match="UPDATE_KEY_REVOKED"):
        verify(item)
    trust["revoked"] = []
    trust["keys"] = {}
    item[3].write_text(json.dumps(trust))
    with pytest.raises(UpdateError, match="UPDATE_KEY_UNKNOWN"):
        verify(item)


@pytest.mark.parametrize(
    "name",
    [
        "../escape",
        "app/a/../../escape",
        "app/x:stream",
        "APP/neurostudio/__INIT__.py",
        "workspace/studio.db",
    ],
)
def test_signed_but_unsafe_archive_is_rejected(tmp_path, name):
    item = package(tmp_path, extra={name: b"canary"})
    with pytest.raises(UpdateError):
        verify(item)
    assert not (tmp_path.parent / "escape").exists()


def test_signed_duplicate_json_key_is_rejected(tmp_path):
    item = package(tmp_path)
    raw = item[1].read_bytes()
    raw = b'{"schema_version":1,' + raw[1:]
    item[1].write_bytes(raw)
    item[2].write_bytes(item[4].sign(raw))
    with pytest.raises(UpdateError, match="UPDATE_DUPLICATE_KEY"):
        verify(item)


def test_cli_rejects_missing_inputs_with_redacted_json(tmp_path):
    import subprocess
    import sys

    response = subprocess.run(
        [
            sys.executable,
            "-m",
            "neurostudio.maintenance",
            "verify-update",
            "--bundle",
            str(tmp_path / "missing.zip"),
            "--release",
            str(tmp_path / "missing.json"),
            "--signature",
            str(tmp_path / "missing.sig"),
            "--trust",
            str(tmp_path / "trusted.json"),
            "--profile",
            "tabular",
            "--current-sequence",
            "0",
        ],
        capture_output=True,
        text=True,
    )
    assert response.returncode == 2
    assert json.loads(response.stdout)["code"] == "UPDATE_INPUT"
    assert str(tmp_path) not in response.stdout + response.stderr


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_case_distinct_runtime_files_follow_target_filesystem(tmp_path, platform):
    item = package(
        tmp_path,
        platform=platform,
        extra={"tools/data/A": b"one", "tools/data/a": b"two"},
    )
    if platform == "win32":
        with pytest.raises(UpdateError, match="UPDATE_ARCHIVE_ENTRY"):
            verify(item, host_platform=platform)
    else:
        assert verify(item, host_platform=platform)["status"] == "verified"
