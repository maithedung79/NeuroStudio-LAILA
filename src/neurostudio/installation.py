"""Read installation identity from this package's offline manifest, never a workspace."""

from functools import lru_cache
from pathlib import Path
import platform
import sys

from .build_info import build_info_for_package
from .update_verify import parse_json

MAX_MANIFEST = 16 * 1024**2


def profile_for_package(package: Path):
    package = package.resolve()
    if package.name != "neurostudio" or package.parent.name != "app":
        return None
    manifest = package.parent.parent / "OFFLINE_MANIFEST.json"
    if manifest.is_symlink() or manifest.is_junction():
        return None
    try:
        with manifest.open("rb") as stream:
            raw = stream.read(MAX_MANIFEST + 1)
        if len(raw) > MAX_MANIFEST:
            return None
        value = parse_json(raw)
        if not isinstance(value, dict) or not isinstance(value.get("build"), dict):
            return None
        build = build_info_for_package(package)
        if any(
            value["build"].get(key) != build[key]
            for key in ("version", "build_id", "content_sha256")
        ):
            return None
        if (
            value.get("platform") != sys.platform
            or value.get("architecture", "").lower() not in {"x86_64", "amd64"}
            or platform.machine().lower() not in {"x86_64", "amd64"}
        ):
            return None
        profile = value.get("profile")
        return (
            profile
            if isinstance(profile, str) and profile in {"tabular", "analysis", "cpu"}
            else None
        )
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return None


@lru_cache(maxsize=1)
def get_installation_profile():
    # Installed app files are immutable for a running launcher; switching a
    # training engine only changes workspace/engine.json, not this metadata.
    return profile_for_package(Path(__file__).resolve().parent)
