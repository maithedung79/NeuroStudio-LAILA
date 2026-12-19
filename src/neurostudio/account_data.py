"""Portable configurations and study progress. Never package the workspace or run files."""

import json
from pathlib import Path
import re
from tempfile import SpooledTemporaryFile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
import zlib

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from starlette.background import BackgroundTask

from .auth.permissions import CurrentWorkspace, check_training_options
from .auth.project_writes import create_project
from .core.schema import Project
from .util import canonical, read_json


README = """Neuro Studio · LAILA
VI
Mỗi tệp JSON trong projects/ là cấu hình mới nhất của một dự án đang dùng.
progress.json chứa tiến độ học. Không có dữ liệu tải lên, mô hình, lượt chạy,
lịch sử, thùng rác hay thông tin đăng nhập.
Trong Tài khoản, chọn Nhập tệp ZIP để tạo dự án mới và bổ sung tiến độ học.
Hoặc giải nén và nhập từng tệp JSON ở trang Dự án. Chọn lại dữ liệu riêng
nếu chưa có trong tài khoản hiện tại. Chỉ mở tệp bạn tin cậy.

EN
Each JSON in projects/ is the current configuration of an active project.
progress.json contains lesson progress. No uploads, models, runs, history,
trash or sign-in details are included.
Choose Import ZIP in Account to create new projects and merge learning progress.
Alternatively, unzip and import individual project JSON files in Projects.
Reconnect personal datasets if unavailable. Only open files you trust.
"""
FORMAT = "neurostudio-account-v1"
router = APIRouter(prefix="/api/v1/account")


def validate_progress(lesson_id: str, body: dict):
    lessons = read_json(Path(__file__).with_name("curriculum.json"))["lessons"]
    lesson = next((entry for entry in lessons if entry["id"] == lesson_id), None)
    if (
        not lesson
        or not isinstance(body, dict)
        or set(body) - {"completed", "quiz_answer"}
        or type(body.get("completed")) is not bool
    ):
        raise ValueError("LEARNING_PROGRESS: Invalid lesson or progress.")
    answer = body.get("quiz_answer")
    if answer is not None and (
        type(answer) is not int or not 0 <= answer < len(lesson["choices"])
    ):
        raise ValueError("LEARNING_PROGRESS: Invalid answer.")
    if body["completed"] and answer != lesson["correct"]:
        raise ValueError(
            "LEARNING_QUIZ: Answer the lesson quiz correctly before completing it."
        )


@router.get("/export")
def export_account(store: CurrentWorkspace):
    projects, progress = store.snapshot()
    if len(projects)>1000:raise ValueError('ACCOUNT_ARCHIVE_LIMIT: Tối đa 1.000 dự án mỗi gói. Xuất riêng JSON từng dự án để sao lưu thêm. / Maximum 1,000 projects per ZIP; export individual project JSON files for additional projects.')
    stream = SpooledTemporaryFile(max_size=2**20)
    try:
        with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
            archive.writestr("README.txt", README)
            archive.writestr(
                "manifest.json",
                canonical({"format": FORMAT, "projects": len(projects)}),
            )
            archive.writestr("progress.json", canonical(progress))
            for project in projects:
                archive.writestr(
                    f"projects/{project['id']}.json", canonical(project["project"])
                )
        stream.seek(0)
        _read_archive(stream)
        stream.seek(0)
    except Exception:
        stream.close()
        raise
    return StreamingResponse(
        iter(lambda: stream.read(64 * 1024), b""),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="NeuroStudio-projects.zip"'
        },
        background=BackgroundTask(stream.close),
    )


def _read_archive(file):
    # Read JSON entries by name, without extracting uploaded paths onto the server.
    try:
        with ZipFile(file) as archive:
            entries = archive.infolist()
            if len(entries) > 1003 or sum(e.file_size for e in entries) > 64 * 1024**2:
                raise ValueError("ACCOUNT_ARCHIVE_LIMIT")
            names = set(archive.namelist())
            if len(names) != len(entries):
                raise ValueError("ACCOUNT_ARCHIVE_INVALID")
            manifest = json.loads(archive.read("manifest.json"))
            progress = json.loads(archive.read("progress.json"))
            paths = names - {"manifest.json", "progress.json", "README.txt"}
            if (
                len(paths) > 1000
                or not isinstance(progress, dict)
                or manifest != {"format": FORMAT, "projects": len(paths)}
                or not all(
                    re.fullmatch(r"projects/[a-zA-Z0-9_-]{1,128}\.json", p)
                    for p in paths
                )
            ):
                raise ValueError("ACCOUNT_ARCHIVE_INVALID")
            return [
                Project.model_validate_json(archive.read(p)) for p in sorted(paths)
            ], progress
    except (
        KeyError,
        BadZipFile,
        RuntimeError,
        UnicodeError,
        ValidationError,
        json.JSONDecodeError,
        RecursionError,
        zlib.error,
        EOFError,
    ) as error:
        raise ValueError("ACCOUNT_ARCHIVE_INVALID") from error


@router.post("/import")
def import_account(store: CurrentWorkspace, file: UploadFile = File(...)):
    projects, progress = _read_archive(file.file)
    available = {"iris", "diabetes", "cifar10"} | {d["id"] for d in store.datasets()}
    reconnect = 0
    for project in projects:
        check_training_options(store, project.training.model_dump())
        if project.data.dataset_id not in available:
            project.data.dataset_id = "unavailable"
            reconnect += 1
    for lesson, value in progress.items():
        validate_progress(lesson, value)
    with store.connect(charge=True) as db:
        for project in projects:
            create_project(db, project.model_dump(), store.owner_id)
        for lesson, value in progress.items():
            # Never regress an already completed lesson.
            db.execute(
                "INSERT INTO progress(owner_id,id,body) VALUES(?,?,?) "
                "ON CONFLICT(owner_id,id) DO UPDATE SET body=excluded.body "
                "WHERE json_extract(progress.body,'$.completed')=0",
                (store.owner_id, lesson, canonical(value)),
            )
    return {"created": len(projects), "reconnect": reconnect}
