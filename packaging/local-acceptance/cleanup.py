"""POSIX post-exit cleanup: delete sealed kit files, never arbitrary neighbouring files."""
import json
from pathlib import Path
import zipfile
import encodings.cp437  # noqa: F401 -- preload before deleting the portable standard library

root = Path(__file__).resolve().parent
manifest = json.loads((root / "bundle.json").read_text(encoding="utf-8"))
errors = []
pending = root / "Reports/.pending-launcher-report.json"
report_target = None
if pending.is_file():
    try:
        name = json.loads(pending.read_text(encoding="utf-8-sig"))["archive"]
        allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
        if (not isinstance(name, str) or not name or not name[0].isalnum() or len(name) > 105
                or not name.endswith(".zip") or any(char not in allowed for char in name)):
            raise ValueError("Unsafe report handoff")
        target = root / "Reports" / name
        if not target.is_file() or target.is_symlink() or target.is_junction():
            raise ValueError("Report alias")
        report_target = target
    except (OSError, ValueError, TypeError, KeyError):
        errors.append("Invalid report handoff refused")
directories = set()
deleted = 0
for name in [*manifest["files"], "bundle.json", "SHA256SUMS"]:
    path = root / name
    if (not path.resolve().is_relative_to(root) or path == root
            or path.relative_to(root).parts[0] == "Reports"):
        errors.append("Unsafe cleanup path refused")
        continue
    parents = list(path.parents)[:len(path.relative_to(root).parts) - 1]
    if any(parent.is_symlink() or parent.is_junction() for parent in parents):
        errors.append("Cleanup through a directory alias refused")
        continue
    for parent in path.parents:
        if parent == root:
            break
        directories.add(parent)
    try:
        path.unlink(missing_ok=True)
        deleted += 1
    except OSError:
        errors.append("Could not remove: " + name)
for path in sorted(directories, key=lambda p: len(p.parts), reverse=True):
    try:
        path.rmdir()
    except OSError:
        # A user's extra files must be preserved.
        pass
receipt = {"sealed_files_deleted": not errors, "deleted_files": deleted, "errors": errors,
           "original_download_zip_deleted": False, "unlisted_user_files_deleted": False}
(root / "Reports/cleanup.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
if report_target is not None:
    with zipfile.ZipFile(report_target, "a", zipfile.ZIP_STORED) as bundle:
        bundle.writestr("launcher-cleanup.json", json.dumps(receipt, indent=2) + "\n")
    pending.unlink(missing_ok=True)
print("CLEANUP: " + ("done; only Reports and any unlisted user files remain" if not errors else "incomplete; see Reports/cleanup.json"))
raise SystemExit(bool(errors))
