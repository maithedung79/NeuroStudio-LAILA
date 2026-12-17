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


def snapshot(root: Path, output: Path):
    root, output = root.resolve(), output.absolute()
    if not (root / "studio.db").is_file():
        raise ValueError(
            "WORKSPACE_NOT_FOUND: Thư mục --data-dir không chứa studio.db. Chọn đúng thư mục dữ liệu LAILA."
        )
    if output.resolve().is_relative_to(root):
        raise ValueError("BACKUP_OUTSIDE_WORKSPACE_REQUIRED")
    try:
        with workspace_lock(root):
            return backup_workspace(root, output)
    except WorkspaceBusy as exc:
        raise WorkspaceBusy(
            "WORKSPACE_BUSY: Kho dữ liệu đang được mở bởi một phiên LAILA khác. Dừng launcher trước khi sao lưu."
        ) from exc


def _run_backup(args):
    result = snapshot(args.data_dir, args.output)
    if args.write_sha256:
        with Path(str(args.output) + ".sha256").open("x", encoding="utf-8") as checksum:
            checksum.write(f"{result['sha256']}  {args.output.name}\n")
    return result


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
    print(json.dumps(result, ensure_ascii=False))
    if getattr(args, "is_check", False) and not result.get("ok", False):
        sys.exit(2)


if __name__ == "__main__":
    main()
