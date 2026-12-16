"""Deterministic content-based build identity across source, wheels, offline bundles, and diagnostics."""

from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

META_FILENAME = "_build_meta.json"
PACKAGE_VERSION = "0.0.1b1"


def _package_version(package_root: Path) -> str:
    init_path = package_root / "__init__.py"
    if init_path.is_file():
        text = init_path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
        if match:
            return match.group(1)
    return PACKAGE_VERSION


def _iter_identity_files(package_root: Path) -> list[tuple[str, Path]]:
    items: list[tuple[str, Path]] = []
    for path in package_root.rglob("*"):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        rel = path.relative_to(package_root).as_posix()
        if rel == META_FILENAME:
            continue
        # Include all Python source modules, lockfiles, packaged templates, and built static assets.
        if path.suffix in {".py", ".lock", ".json"} or rel.startswith("static/"):
            items.append((rel, path))
    items.sort(key=lambda pair: pair[0])
    return items


def compute_content_sha256(package_root: Path | None = None) -> str:
    """Compute a deterministic SHA-256 fingerprint across backend Python and packaged frontend static files."""
    root = (package_root or Path(__file__).resolve().parent).resolve()
    manifest_digest = hashlib.sha256()
    for rel, path in _iter_identity_files(root):
        file_digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                file_digest.update(chunk)
        manifest_digest.update(rel.encode("utf-8"))
        manifest_digest.update(b"\0")
        manifest_digest.update(file_digest.hexdigest().encode("ascii"))
        manifest_digest.update(b"\n")
    return manifest_digest.hexdigest()


def _read_clean_build_meta(package_root: Path, content_sha256: str) -> str | None:
    meta_path = package_root / META_FILENAME
    if not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict):
        return None
    # Never attribute a clean commit SHA if installed content differs from what was sealed at build time.
    if meta.get("git_clean") is not True or meta.get("content_sha256") != content_sha256:
        return None
    git_sha = meta.get("git_sha")
    if isinstance(git_sha, str) and re.fullmatch(r"[0-9a-f]{7,40}", git_sha):
        return git_sha[:12]
    return None


def build_info_for_package(package_root: Path | None = None) -> dict[str, str | None]:
    """Build identity dictionary with zero host paths, environment variables, or credentials."""
    root = (package_root or Path(__file__).resolve().parent).resolve()
    version = _package_version(root)
    content_sha256 = compute_content_sha256(root)
    git_sha = _read_clean_build_meta(root, content_sha256)
    return {
        "version": version,
        "build_id": f"{version}+{content_sha256[:12]}",
        "content_sha256": content_sha256,
        "git_sha": git_sha,
    }


@lru_cache(maxsize=1)
def get_build_info() -> dict[str, str | None]:
    """Return cached build identity for the active installation without calling Git or network."""
    return build_info_for_package()


def clear_build_info_cache() -> None:
    get_build_info.cache_clear()
