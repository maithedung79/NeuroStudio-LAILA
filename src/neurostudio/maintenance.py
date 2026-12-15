"""Offline workspace maintenance. Never expose these operations to account routes."""

import argparse
import json
from pathlib import Path
import sqlite3
from zipfile import BadZipFile

from .backup import backup_workspace, restore_workspace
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    backup = commands.add_parser(
        "backup", help="Snapshot a stopped workspace to a new archive"
    )
    backup.add_argument("--data-dir", type=Path, required=True)
    backup.add_argument("--output", type=Path, required=True)
    backup.set_defaults(operation=lambda args: snapshot(args.data_dir, args.output))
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


if __name__ == "__main__":
    main()
