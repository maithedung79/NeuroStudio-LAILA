"""Custom Hatchling build hook to embed deterministic build metadata inside wheels."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


def _load_compute_content_sha256(package_root: Path):
    build_info_path = package_root / "build_info.py"
    spec = importlib.util.spec_from_file_location("_neurostudio_build_info", build_info_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {build_info_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.compute_content_sha256, mod.META_FILENAME


def _clean_git_sha(repo_root: Path) -> tuple[bool, str | None]:
    if not (repo_root / ".git").exists():
        return False, None
    try:
        status = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=repo_root,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
        if status.strip():
            return False, None
        head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        ).strip()
        if len(head) >= 12:
            return True, head[:12]
    except (OSError, subprocess.SubprocessError):
        pass
    return False, None


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict) -> None:
        if self.target_name != "wheel":
            return
        repo_root = Path(self.root).resolve()
        package_root = repo_root / "src" / "neurostudio"
        compute_content_sha256, meta_filename = _load_compute_content_sha256(package_root)
        content_sha256 = compute_content_sha256(package_root)
        git_clean, git_sha = _clean_git_sha(repo_root)

        self._tmp_dir = Path(tempfile.mkdtemp(prefix="neurostudio-build-meta-"))
        meta_path = self._tmp_dir / meta_filename
        meta_path.write_text(
            json.dumps(
                {
                    "content_sha256": content_sha256,
                    "git_clean": git_clean,
                    "git_sha": git_sha,
                },
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        force_include = build_data.setdefault("force_include", {})
        force_include[str(meta_path)] = f"neurostudio/{meta_filename}"

    def finalize(self, version: str, build_data: dict, artifact_path: str) -> None:
        tmp_dir = getattr(self, "_tmp_dir", None)
        if tmp_dir is not None:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            self._tmp_dir = None
