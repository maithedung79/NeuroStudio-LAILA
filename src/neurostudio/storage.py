"""SQLite workspace. HTTP handlers receive a view bound to exactly one owner."""

from __future__ import annotations

from contextlib import contextmanager
import base64
import hashlib
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sqlite3
import time
import uuid

from . import quota
from .auth.ownership_migration import migrate_ownership
from .auth.ownership_repo import check_owner
from .auth.project_writes import clone_project, create_project, project_row
from .util import canonical


ACCOUNT_JOB_LIMIT = 3


class QueueFull(Exception):
    pass


class Conflict(Exception):
    pass


_TERMINAL_SQL = "('COMPLETED','FAILED','CANCELLED','INTERRUPTED')"
_ALLOWED_JOB_STATES = {
    "QUEUED",
    "PREPARING",
    "RUNNING",
    "EVALUATING",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
    "INTERRUPTED",
    "CANCEL_REQUESTED",
    "STOP_REQUESTED",
}


def encode_job_cursor(created: float, job_id: str) -> str:
    raw = json.dumps({"c": float(created), "i": str(job_id)}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_job_cursor(cursor: str) -> tuple[float, str]:
    if not isinstance(cursor, str) or not cursor or len(cursor) > 512:
        raise ValueError("INVALID_CURSOR: Con trỏ phân trang không hợp lệ.")
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise ValueError("INVALID_CURSOR: Con trỏ phân trang không hợp lệ.") from exc
    if not isinstance(payload, dict) or set(payload) != {"c", "i"}:
        raise ValueError("INVALID_CURSOR: Con trỏ phân trang không hợp lệ.")
    created = payload["c"]
    job_id = payload["i"]
    if (
        isinstance(created, bool)
        or not isinstance(created, (int, float))
        or not math.isfinite(float(created))
        or not isinstance(job_id, str)
        or not job_id
        or len(job_id) > 128
    ):
        raise ValueError("INVALID_CURSOR: Con trỏ phân trang không hợp lệ.")
    return float(created), job_id


def _project(row):
    return dict(
        id=row["id"],
        revision=row["revision"],
        project=json.loads(row["body"]),
        updated=row["updated"],
    )


_JOB_SELECT = (
    "SELECT j.*, jc.started_at AS started_at, jc.finished_at AS finished_at, "
    "coalesce(jc.compute_seconds, 0.0) AS compute_seconds, coalesce(jc.resource, 'cpu') AS compute_resource "
    "FROM jobs j LEFT JOIN job_compute jc ON jc.job_id = j.id"
)


def _job(row):
    data = dict(row)
    data["spec"] = json.loads(data["spec"])
    if data["owner_id"] and data["idempotency"]:
        data["idempotency"] = data["idempotency"].removeprefix(data["owner_id"] + ":")
    data.setdefault("started_at", None)
    data.setdefault("finished_at", None)
    data["compute_seconds"] = round(float(data.get("compute_seconds") or 0.0), 3)
    return data


def _owned_row(db, table, resource_id, owner_id):
    # table is supplied by the storage methods below, never from the request.
    row = db.execute(f"SELECT * FROM {table} WHERE id=?", (resource_id,)).fetchone()
    if not row:
        raise KeyError(resource_id)
    check_owner(row["owner_id"], owner_id)
    return row


def _owned_job_row(db, resource_id, owner_id):
    row = db.execute(f"{_JOB_SELECT} WHERE j.id=?", (resource_id,)).fetchone()
    if not row:
        raise KeyError(resource_id)
    check_owner(row["owner_id"], owner_id)
    return row


@dataclass(frozen=True)
class Workspace:
    root: Path
    owner_id: str | None

    @contextmanager
    def connect(self, *, write=False, snapshot=False, charge=False):
        db = sqlite3.connect(self.root / "studio.db", timeout=15)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            if write or charge:
                db.execute("BEGIN IMMEDIATE")
            elif snapshot:
                db.execute("BEGIN")
            yield db
            if charge:
                quota.check(db, self)
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def create(self, body, *, import_job=None):
        with self.connect(charge=True) as db:
            if import_job is not None:
                # The import and its first project share a durable link. A lost
                # HTTP acknowledgement must not create a second project.
                job = _job(_owned_row(db, "jobs", import_job, self.owner_id))
                if job["kind"] != "import" or job["state"] != "COMPLETED":
                    raise Conflict("Tác vụ nhập dữ liệu chưa hoàn tất.")
                spec = job["spec"]
                dataset_id = (spec.get("split_import") or {}).get("dataset_id") or (
                    spec.get("dataset") or {}
                ).get("id")
                if not dataset_id or body["data"]["dataset_id"] != dataset_id:
                    raise Conflict("Dữ liệu không khớp với tác vụ nhập.")
                if job["project_id"]:
                    return _project(project_row(db, job["project_id"], self.owner_id))
            identifier = create_project(db, body, self.owner_id)
            if import_job is not None:
                db.execute("UPDATE jobs SET project_id=? WHERE id=?", (identifier, import_job))
            return _project(project_row(db, identifier, self.owner_id))

    def create_local_copy_once(self, body, *, key, source_job, candidate):
        if self.owner_id is not None:
            raise ValueError("LOCAL_ONLY")
        signature = hashlib.sha256(canonical([body, source_job, candidate]).encode()).hexdigest()
        with self.connect(charge=True) as db:
            db.execute("CREATE TABLE IF NOT EXISTS local_project_copies (operation TEXT PRIMARY KEY, signature TEXT NOT NULL, project_id TEXT NOT NULL)")
            previous = db.execute("SELECT * FROM local_project_copies WHERE operation=?", (key,)).fetchone()
            if previous:
                if previous["signature"] != signature:
                    raise Conflict("IDEMPOTENCY_CONFLICT")
                return _project(project_row(db, previous["project_id"], None))
            identifier = create_project(db, body, None)
            db.execute("INSERT INTO local_project_copies VALUES(?,?,?)", (key, signature, identifier))
            return _project(project_row(db, identifier, None))

    def clone(self, identifier, *, name=None):
        with self.connect(charge=True) as db:
            new_id = clone_project(db, identifier, self.owner_id, name=name)
            return _project(project_row(db, new_id, self.owner_id))

    def project(self, id):
        with self.connect() as db:
            return _project(project_row(db, id, self.owner_id))

    def _projects(self, db):
        return [
            _project(row)
            for row in db.execute(
                "SELECT * FROM projects WHERE owner_id IS ? ORDER BY updated DESC, id",
                (self.owner_id,),
            )
        ]

    def projects(self):
        with self.connect() as db:
            return self._projects(db)

    def archive_project(self, id, revision):
        with self.connect(write=True) as db:
            row = project_row(db, id, self.owner_id)
            if row["revision"] != revision:
                raise Conflict("Dự án đã thay đổi. Tải lại trước khi xóa.")
            active = db.execute(
                f"SELECT 1 FROM jobs WHERE project_id=? AND state NOT IN {_TERMINAL_SQL}",
                (id,),
            ).fetchone()
            if active:
                raise Conflict("Dừng hoặc chờ tác vụ của dự án hoàn tất trước khi xóa.")
            db.execute(
                "INSERT INTO archived_projects(id,body,deleted,owner_id) VALUES(?,?,?,?)",
                (id, canonical(dict(row)), time.time(), self.owner_id),
            )
            db.execute("DELETE FROM projects WHERE id=?", (id,))
        return dict(id=id, archived=True)

    def archived_projects(self):
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM archived_projects WHERE owner_id IS ? ORDER BY deleted DESC",
                (self.owner_id,),
            )
            return [
                dict(
                    id=r["id"],
                    name=json.loads(json.loads(r["body"])["body"])["name"],
                    deleted=r["deleted"],
                )
                for r in rows
            ]

    def restore_project(self, id):
        with self.connect(write=True) as db:
            row = _owned_row(db, "archived_projects", id, self.owner_id)
            project = json.loads(row["body"])
            db.execute(
                "INSERT INTO projects(id,revision,body,updated,owner_id) VALUES(?,?,?,?,?)",
                (id, project["revision"], project["body"], time.time(), self.owner_id),
            )
            db.execute("DELETE FROM archived_projects WHERE id=?", (id,))
            return _project(project_row(db, id, self.owner_id))

    def versions(self, id):
        with self.connect(snapshot=True) as db:
            project_row(db, id, self.owner_id)
            return [
                dict(row)
                for row in db.execute(
                    "SELECT revision,created,json_extract(body,'$.name') AS name FROM versions "
                    "WHERE project_id=? ORDER BY revision DESC",
                    (id,),
                )
            ]

    def version(self, id, revision):
        with self.connect(snapshot=True) as db:
            project_row(db, id, self.owner_id)
            row = db.execute(
                "SELECT project_id AS id,revision,body,created AS updated FROM versions "
                "WHERE project_id=? AND revision=?",
                (id, revision),
            ).fetchone()
            if not row:
                raise KeyError(revision)
            return _project(row)

    def update(self, id, revision, body):
        with self.connect(charge=True) as db:
            current = project_row(db, id, self.owner_id)
            if current["revision"] != revision:
                raise Conflict("Dự án đã thay đổi ở tab khác. Tải lại trước khi lưu.")
            now = time.time()
            payload = canonical(body)
            db.execute(
                "UPDATE projects SET revision=revision+1,body=?,updated=? WHERE id=? AND revision=?",
                (payload, now, id, revision),
            )
            db.execute(
                "INSERT INTO versions(project_id,revision,body,created) VALUES(?,?,?,?)",
                (id, revision + 1, payload, now),
            )
            return _project(project_row(db, id, self.owner_id))

    def job(self, id):
        with self.connect() as db:
            return _job(_owned_job_row(db, id, self.owner_id))

    def job_by_key(self, key):
        if self.owner_id:
            key = self.owner_id + ":" + key
        with self.connect() as db:
            row = db.execute(f"{_JOB_SELECT} WHERE j.idempotency=?", (key,)).fetchone()
            if row is None:
                raise KeyError("operation")
            check_owner(row["owner_id"], self.owner_id)
            return _job(row)

    def jobs(self):
        with self.connect() as db:
            return [
                _job(row)
                for row in db.execute(
                    f"{_JOB_SELECT} WHERE j.owner_id IS ? ORDER BY j.created DESC, j.id DESC LIMIT 200",
                    (self.owner_id,),
                )
            ]

    def jobs_page(
        self,
        *,
        kinds: list[str] | tuple[str, ...] | None = None,
        project_id: str | None = None,
        state: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> dict:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("INVALID_LIMIT: Giới hạn mỗi trang phải từ 1 đến 200.")
        clauses = ["j.owner_id IS ?"]
        params: list = [self.owner_id]
        if kinds:
            clean_kinds = [k.strip() for k in kinds if isinstance(k, str) and k.strip()]
            if not clean_kinds or len(clean_kinds) > 20:
                raise ValueError("INVALID_KIND: Bộ lọc loại tác vụ không hợp lệ.")
            placeholders = ",".join("?" for _ in clean_kinds)
            clauses.append(f"j.kind IN ({placeholders})")
            params.extend(clean_kinds)
        if project_id is not None:
            if not isinstance(project_id, str) or not project_id.strip():
                raise ValueError("INVALID_PROJECT: Mã dự án không hợp lệ.")
            clauses.append("j.project_id = ?")
            params.append(project_id.strip())
        if state is not None and state != "":
            st = state.strip()
            if st.lower() == "active":
                clauses.append(f"j.state NOT IN {_TERMINAL_SQL}")
            elif st in _ALLOWED_JOB_STATES:
                clauses.append("j.state = ?")
                params.append(st)
            else:
                raise ValueError("INVALID_STATE: Trạng thái lọc không hợp lệ.")

        base_where = " AND ".join(clauses)
        page_clauses = list(clauses)
        page_params = list(params)
        if cursor:
            cur_created, cur_id = decode_job_cursor(cursor)
            page_clauses.append("(j.created < ? OR (j.created = ? AND j.id < ?))")
            page_params.extend([cur_created, cur_created, cur_id])
        page_where = " AND ".join(page_clauses)

        with self.connect() as db:
            total = int(
                db.execute(
                    f"SELECT count(*) FROM jobs j WHERE {base_where}",
                    tuple(params),
                ).fetchone()[0]
            )
            rows = db.execute(
                f"{_JOB_SELECT} WHERE {page_where} ORDER BY j.created DESC, j.id DESC LIMIT ?",
                (*page_params, limit + 1),
            ).fetchall()
        has_more = len(rows) > limit
        items = [_job(row) for row in rows[:limit]]
        next_cursor = (
            encode_job_cursor(items[-1]["created"], items[-1]["id"])
            if has_more and items
            else None
        )
        return {
            "items": items,
            "total": total,
            "has_more": has_more,
            "next_cursor": next_cursor,
        }

    def dataset_profile_job(self, dataset_id):
        """Find an import or profile beyond the recent-jobs window, scoped to this owner."""
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM jobs WHERE owner_id IS ? AND state='COMPLETED' "
                "AND kind IN ('import','profile','clean') AND COALESCE("
                "json_extract(spec,'$.output_dataset.id'),json_extract(spec,'$.split_import.dataset_id'),"
                "json_extract(spec,'$.dataset.id'))=? ORDER BY created DESC LIMIT 1",
                (self.owner_id, dataset_id),
            ).fetchone()
        return _job(row) if row else None

    def _active_count(self, db):
        return db.execute(
            f"SELECT count(*) FROM jobs WHERE owner_id IS ? AND state NOT IN {_TERMINAL_SQL}",
            (self.owner_id,),
        ).fetchone()[0]

    def active_job_count(self):
        """Count every nonterminal job in this workspace/owner, without pagination."""
        with self.connect() as db:
            return self._active_count(db)

    def queue_usage(self):
        if self.owner_id is None:
            return None
        with self.connect() as db:
            return {"active": self._active_count(db), "limit": ACCOUNT_JOB_LIMIT}

    def compute_usage(self, *, now=None, resource="cpu"):
        if self.owner_id is None:
            return None
        with self.connect(snapshot=True) as db:
            return quota.compute_usage(db, self, now=now, resource=resource)

    def enqueue(self, kind, spec, project_id=None, parent=None, key=None, *, resource="cpu"):
        if resource not in {"cpu", "gpu"}:
            raise ValueError("INVALID_COMPUTE_RESOURCE")
        id, now = uuid.uuid4().hex, time.time()
        if key is not None and (not isinstance(key, str) or not 1 <= len(key) <= 256):
            raise ValueError("IDEMPOTENCY_KEY_INVALID")
        if key and self.owner_id:
            key = self.owner_id + ":" + key
        with self.connect(write=True) as db:
            if project_id:
                project = project_row(db, project_id, self.owner_id)
            if parent:
                source = _owned_row(db, "jobs", parent, self.owner_id)
                if source["project_id"] != project_id:
                    raise Conflict("Lượt chạy không thuộc dự án này.")
            if key:
                found = db.execute(
                    f"{_JOB_SELECT} WHERE j.idempotency=?", (key,)
                ).fetchone()
                if found:
                    check_owner(found["owner_id"], self.owner_id)
                    existing = _job(found)
                    if (
                        existing["spec"],
                        existing["kind"],
                        existing["project_id"],
                        existing["parent_id"],
                    ) != (spec, kind, project_id, parent):
                        raise Conflict("IDEMPOTENCY_CONFLICT")
                    return existing
            if (
                project_id
                and kind == "train"
                and project["revision"]
                != spec.get("project_revision", project["revision"])
            ):
                raise Conflict("Dự án đã thay đổi ở tab khác. Tải lại trước khi chạy.")
            # In the same BEGIN IMMEDIATE as the insert, after idempotent replays.
            if self.owner_id is not None:
                if self._active_count(db) >= ACCOUNT_JOB_LIMIT:
                    raise QueueFull
                quota.check_compute(db, self, now=now)
                if resource == "gpu":
                    quota.check_compute(db, self, now=now, resource="gpu")
            db.execute(
                "INSERT INTO jobs(id,kind,state,spec,project_id,parent_id,created,updated,idempotency,owner_id) "
                "VALUES(?,?,'QUEUED',?,?,?,?,?,?,?)",
                (
                    id,
                    kind,
                    canonical(spec),
                    project_id,
                    parent,
                    now,
                    now,
                    key,
                    self.owner_id,
                ),
            )
            db.execute(
                "INSERT INTO job_compute(job_id,owner_id,kind,queued_at,compute_seconds,resource) VALUES(?,?,?,?,0.0,?)",
                (id, self.owner_id, kind, now, resource),
            )
            quota.check(db, self)
            return _job(_owned_job_row(db, id, self.owner_id))

    def cancel_queued(self, id):
        now = time.time()
        with self.connect(write=True) as db:
            changed = db.execute(
                "UPDATE jobs SET state='CANCELLED',updated=? WHERE id=? AND state='QUEUED' AND owner_id IS ?",
                (now, id, self.owner_id),
            )
            if changed.rowcount == 1:
                quota.record_compute_state(
                    db,
                    job_id=id,
                    owner_id=self.owner_id,
                    state="CANCELLED",
                    now=now,
                    compute_seconds=0.0,
                )
            return changed.rowcount == 1

    def state(self, id, state, error=None, *, compute_seconds=None, finished_at=None):
        now = time.time()
        with self.connect(write=True) as db:
            prev = db.execute(
                "SELECT updated FROM jobs WHERE id=? AND owner_id IS ?",
                (id, self.owner_id),
            ).fetchone()
            prev_updated = float(prev["updated"]) if prev and prev["updated"] is not None else None
            changed = db.execute(
                "UPDATE jobs SET state=?,updated=?,error=? WHERE id=? AND owner_id IS ?",
                (state, now, error, id, self.owner_id),
            )
            if changed.rowcount == 1:
                quota.record_compute_state(
                    db,
                    job_id=id,
                    owner_id=self.owner_id,
                    state=state,
                    now=now,
                    compute_seconds=compute_seconds,
                    finished_at=finished_at,
                    last_activity=prev_updated,
                )

    def worker_progress(self, id, state):
        now = time.time()
        with self.connect(write=True) as db:
            changed = db.execute(
                "UPDATE jobs SET state=?,updated=? WHERE id=? AND owner_id IS ? "
                "AND state IN ('PREPARING','RUNNING','EVALUATING')",
                (state, now, id, self.owner_id),
            )
            if changed.rowcount == 1:
                quota.record_compute_heartbeat(db, job_id=id, now=now)

    def heartbeat(self, id):
        now = time.time()
        with self.connect(write=True) as db:
            changed = db.execute(
                "UPDATE jobs SET updated=? WHERE id=? AND owner_id IS ? "
                "AND state IN ('PREPARING','RUNNING','EVALUATING','CANCEL_REQUESTED','STOP_REQUESTED')",
                (now, id, self.owner_id),
            )
            if changed.rowcount == 1:
                quota.record_compute_heartbeat(db, job_id=id, now=now)

    def _dataset_key(self, id):
        # User uploads have UUIDs. The downloadable template uses a fixed public name.
        return f"cifar10:{self.owner_id}" if self.owner_id and id == "cifar10" else id

    def save_dataset(self, id, body):
        with self.connect(charge=True) as db:
            self.record_dataset(db, id, body)

    def record_dataset(self, db, id, body):
        key = self._dataset_key(id)
        current = db.execute(
            "SELECT owner_id FROM datasets WHERE id=?", (key,)
        ).fetchone()
        if current:
            check_owner(current["owner_id"], self.owner_id)
        db.execute(
            "INSERT INTO datasets(id,body,owner_id) VALUES(?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET body=excluded.body",
            (key, canonical(body), self.owner_id),
        )

    def datasets(self):
        with self.connect() as db:
            return [
                json.loads(r["body"])
                for r in db.execute(
                    "SELECT body FROM datasets WHERE owner_id IS ? ORDER BY rowid",
                    (self.owner_id,),
                )
            ]

    def dataset(self, id):
        if id == "diabetes":
            return dict(
                id="diabetes",
                kind="diabetes",
                name="Diabetes · Hồi quy",
                hash="sklearn-diabetes-v1",
                task="regression",
            )
        if id == "iris":
            return dict(
                id="iris",
                kind="iris",
                name="Iris",
                hash="sklearn-iris-v1",
                task="classification",
            )
        with self.connect() as db:
            row = _owned_row(db, "datasets", self._dataset_key(id), self.owner_id)
            return json.loads(row["body"])

    def save_progress(self, id, body):
        with self.connect(charge=True) as db:
            db.execute(
                "INSERT OR REPLACE INTO progress(id,body,owner_id) VALUES(?,?,?)",
                (id, canonical(body), self.owner_id),
            )

    def _progress(self, db):
        return {
            r["id"]: json.loads(r["body"])
            for r in db.execute(
                "SELECT id,body FROM progress WHERE owner_id IS ?", (self.owner_id,)
            )
        }

    def progress(self):
        with self.connect() as db:
            return self._progress(db)

    def snapshot(self):
        with self.connect(snapshot=True) as db:
            return self._projects(db), self._progress(db)


class Store(Workspace):
    """Process-local workspace and supervisor queue. NULL is local data only."""

    def __init__(self, root):
        super().__init__(Path(root), None)
        self.root.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY,value TEXT);
            INSERT OR IGNORE INTO meta VALUES('schema','1');
            CREATE TABLE IF NOT EXISTS archived_projects(id TEXT PRIMARY KEY,body TEXT,deleted REAL);
            CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,revision INTEGER,body TEXT,updated REAL);
            CREATE TABLE IF NOT EXISTS versions(project_id TEXT,revision INTEGER,body TEXT,created REAL,PRIMARY KEY(project_id,revision));
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,kind TEXT,state TEXT,spec TEXT,project_id TEXT,parent_id TEXT,created REAL,updated REAL,idempotency TEXT UNIQUE,error TEXT);
            CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY,body TEXT);
            CREATE TABLE IF NOT EXISTS progress(id TEXT PRIMARY KEY,body TEXT);
            CREATE TABLE IF NOT EXISTS experiment_notes(run_id TEXT PRIMARY KEY,title TEXT,note TEXT,revision INTEGER);
            CREATE TABLE IF NOT EXISTS experiment_choices(project_id TEXT PRIMARY KEY,run_id TEXT);
            CREATE TABLE IF NOT EXISTS pending_removals(path TEXT PRIMARY KEY, owner_id TEXT NOT NULL);
            """)
        migrate_ownership(self.root / "studio.db")
        with self.connect() as db:
            db.executescript(f"""
                CREATE TABLE IF NOT EXISTS job_compute(
                    job_id TEXT PRIMARY KEY,
                    owner_id TEXT REFERENCES users(id),
                    kind TEXT NOT NULL,
                    queued_at REAL NOT NULL,
                    started_at REAL,
                    last_heartbeat_at REAL,
                    finished_at REAL,
                    compute_seconds REAL NOT NULL DEFAULT 0.0,
                    terminal_state TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_job_compute_owner_window
                    ON job_compute(owner_id, finished_at);
                INSERT OR IGNORE INTO job_compute(job_id,owner_id,kind,queued_at,finished_at,compute_seconds,terminal_state)
                SELECT id, owner_id, kind, created,
                       CASE WHEN state IN {_TERMINAL_SQL} THEN updated ELSE NULL END,
                       0.0,
                       CASE WHEN state IN {_TERMINAL_SQL} THEN state ELSE NULL END
                FROM jobs;
            """)
            cols = {row[1] for row in db.execute("PRAGMA table_info(job_compute)").fetchall()}
            if "last_heartbeat_at" not in cols:
                db.execute("ALTER TABLE job_compute ADD COLUMN last_heartbeat_at REAL")
            if "resource" not in cols:
                db.execute("ALTER TABLE job_compute ADD COLUMN resource TEXT NOT NULL DEFAULT 'cpu'")
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_jobs_active ON jobs(owner_id, created) "
                f"WHERE state NOT IN {_TERMINAL_SQL}"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_jobs_queued ON jobs(created, id) WHERE state='QUEUED'"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_jobs_owner_history "
                "ON jobs(owner_id, kind, created DESC, id DESC)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_jobs_owner_project_history "
                "ON jobs(owner_id, project_id, kind, created DESC, id DESC)"
            )

        from .personal_data import drain_removals

        drain_removals(self)

    def for_owner(self, owner_id):
        return Workspace(self.root, owner_id)

    def pending_jobs(self, state=None):
        where = "j.state=?" if state else f"j.state NOT IN {_TERMINAL_SQL}"
        with self.connect() as db:
            return [
                _job(row)
                for row in db.execute(
                    f"{_JOB_SELECT} WHERE {where} ORDER BY j.created,j.id",
                    (state,) if state else (),
                )
            ]

    def queue_heads(self):
        # Poll lightweight identifiers only. Read the full spec once after claim.
        heads = {}
        with self.connect() as db:
            for row in db.execute(
                "SELECT owner_id,id FROM jobs WHERE state='QUEUED' ORDER BY created,id"
            ):
                heads.setdefault(row["owner_id"], row["id"])
        return heads

    def claim(self, id):
        now = time.time()
        with self.connect(write=True) as db:
            changed = db.execute(
                "UPDATE jobs SET state='PREPARING',updated=? WHERE id=? AND state='QUEUED'",
                (now, id),
            )
            if changed.rowcount == 1:
                quota.record_compute_state(
                    db, job_id=id, owner_id=None, state="PREPARING", now=now
                )
            return changed.rowcount == 1
