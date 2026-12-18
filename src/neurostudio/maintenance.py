"""Offline workspace maintenance. Never expose these operations to account routes."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys
from zipfile import BadZipFile

from .backup import backup_workspace, restore_workspace
from .ops_check import OpsThresholds, inspect_workspace, prune_backups
from .workspace_lock import WorkspaceBusy, workspace_lock


def snapshot(root: Path, output: Path, *, write_sha256=False):
    if not (root / "studio.db").is_file():
        raise ValueError("WORKSPACE_NOT_FOUND")
    with workspace_lock(root):
        return snapshot_locked(root, output, write_sha256=write_sha256)


def snapshot_locked(root: Path, output: Path, *, write_sha256=False):
    """Snapshot while the caller holds workspace_lock for the entire operation."""
    root, output = root.resolve(), output.absolute()
    if not (root / "studio.db").is_file():
        raise ValueError(
            "WORKSPACE_NOT_FOUND: Thư mục --data-dir không chứa studio.db. Chọn đúng thư mục dữ liệu LAILA."
        )
    if output.resolve().is_relative_to(root):
        raise ValueError("BACKUP_OUTSIDE_WORKSPACE_REQUIRED")
    return backup_workspace(root, output, write_sha256=write_sha256)


def _run_backup(args):
    return snapshot(args.data_dir, args.output, write_sha256=args.write_sha256)


def _run_check(args):
    thresholds = OpsThresholds.from_env(
        window_hours=args.window_hours,
        max_queue_depth=args.max_queue_depth,
        max_wait_p95_seconds=args.max_wait_p95_seconds,
        max_failure_rate=args.max_failure_rate,
        min_failure_samples=args.min_failure_samples,
        max_pending_removals=args.max_pending_removals,
        min_free_mib=args.min_free_mib,
        min_free_inodes_percent=args.min_free_inodes_percent,
        max_backup_age_hours=args.max_backup_age_hours,
        max_backup_clock_skew_seconds=args.max_backup_clock_skew_seconds,
    )
    return inspect_workspace(
        args.data_dir,
        backup_dir=args.backup_dir,
        worker_socket=args.worker_socket,
        thresholds=thresholds,
    )


def _run_verify_update(args):
    from pydantic import ValidationError
    from .update_verify import UpdateError, verify_update
    try:
        return verify_update(args.bundle, args.release, args.signature, args.trust,
                             profile=args.profile, current_sequence=args.current_sequence)
    except UpdateError as error:
        code = str(error)
    except ValidationError:
        code = "UPDATE_SCHEMA"
    except (OSError, ValueError, KeyError, BadZipFile):
        code = "UPDATE_INPUT"
    return dict(schema_version=1, status="rejected", code=code)


def _run_upgrade(args):
    from .upgrade import apply_upgrade, plan, status
    if args.upgrade_action in {"status", "rollback"}:
        return status(args.operation_dir)
    keys = ("data_dir", "installation", "destination", "backup", "bundle",
            "release", "signature", "trust", "profile", "current_sequence")
    values = {key: getattr(args, key) for key in keys}
    values["operation"] = args.operation_dir
    return apply_upgrade(confirm=args.confirm, **values) if args.upgrade_action == "apply" else plan(**values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    backup = commands.add_parser(
        "backup", help="Snapshot a stopped workspace to a new archive"
    )
    backup.add_argument("--data-dir", type=Path, required=True)
    backup.add_argument("--output", type=Path, required=True)
    backup.add_argument("--write-sha256", action="store_true", help="Create a new .zip.sha256 sidecar")
    backup.set_defaults(operation=_run_backup)
    restore = commands.add_parser(
        "restore", help="Verify and restore to a new directory"
    )
    restore.add_argument("--archive", type=Path, required=True)
    restore.add_argument("--sha256", required=True)
    restore.add_argument("--destination", type=Path, required=True)
    restore.set_defaults(
        operation=lambda args: restore_workspace(
            args.archive, args.destination, args.sha256.lower()
        )
    )
    check = commands.add_parser(
        "check",
        help="Read-only operational metrics, backup checksum/age and threshold check",
    )
    check.add_argument("--data-dir", type=Path, required=True)
    check.add_argument("--backup-dir", type=Path)
    check.add_argument("--worker-socket", type=Path)
    check.add_argument("--window-hours", type=float)
    check.add_argument("--max-queue-depth", type=int)
    check.add_argument("--max-wait-p95-seconds", type=float)
    check.add_argument("--max-failure-rate", type=float)
    check.add_argument("--min-failure-samples", type=int)
    check.add_argument("--max-pending-removals", type=int)
    check.add_argument("--min-free-mib", type=float)
    check.add_argument("--min-free-inodes-percent", type=float)
    check.add_argument("--max-backup-age-hours", type=float)
    check.add_argument("--max-backup-clock-skew-seconds", type=float)
    check.set_defaults(operation=_run_check, is_check=True)
    prune = commands.add_parser(
        "prune-backups",
        help="Safely prune expired verified backup archives beyond retention thresholds",
    )
    prune.add_argument("--backup-dir", type=Path, required=True)
    prune.add_argument("--keep-days", type=int, default=14)
    prune.add_argument("--min-keep", type=int, default=3)
    prune.add_argument("--dry-run", action="store_true")
    prune.set_defaults(
        operation=lambda args: prune_backups(
            args.backup_dir,
            keep_days=args.keep_days,
            min_keep=args.min_keep,
            dry_run=args.dry_run,
        )
    )
    verify = commands.add_parser("verify-update", help="Verify a signed offline package without executing it")
    verify.add_argument("--bundle", type=Path, required=True)
    verify.add_argument("--release", type=Path, required=True)
    verify.add_argument("--signature", type=Path, required=True)
    verify.add_argument("--trust", type=Path, required=True)
    verify.add_argument("--profile", choices=["tabular","analysis","cpu"], required=True)
    verify.add_argument("--current-sequence", type=int, required=True)
    verify.set_defaults(operation=_run_verify_update, is_verification=True)
    upgrade = commands.add_parser("upgrade", help="Offline side-by-side upgrade; never overwrite the old workspace")
    actions = upgrade.add_subparsers(dest="upgrade_action", required=True)
    for name in ("plan", "apply", "status", "rollback"):
        action = actions.add_parser(name)
        action.add_argument("--operation", type=Path, required=True, dest="operation_dir")
        if name in {"plan", "apply"}:
            for flag in ("data-dir", "installation", "destination", "backup", "bundle", "release", "signature", "trust"):
                action.add_argument("--" + flag, type=Path, required=True)
            action.add_argument("--profile", choices=["tabular", "analysis", "cpu"], required=True)
            action.add_argument("--current-sequence", type=int, required=True)
            action.add_argument("--confirm", action="store_true")
        action.set_defaults(operation=_run_upgrade)
    args = parser.parse_args()
    try:
        result = args.operation(args)
    except BadZipFile as error:
        parser.error(
            f"BACKUP_ARCHIVE_CORRUPT: Tệp ZIP sao lưu bị hỏng hoặc không phải định dạng ZIP hợp lệ. ({error})"
        )
    except (
        WorkspaceBusy,
        ValueError,
        OSError,
        sqlite3.Error,
        KeyError,
    ) as error:
        parser.error(str(error))
    # ASCII JSON also works when Windows redirects stdout with a legacy codec.
    print(json.dumps(result, ensure_ascii=True))
    if getattr(args, "is_verification", False) and result.get("status") == "rejected":
        sys.exit(2)
    if getattr(args, "is_check", False) and not result.get("ok", False):
        sys.exit(2)


if __name__ == "__main__":
    main()
