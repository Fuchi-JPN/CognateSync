"""SQLite-backed job store, multi-worker runner, and job metrics."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cognatesync_core.audit.runner import exit_code_for, run_audit
from cognatesync_core.config import load_config
from cognatesync_core.ids import new_id
from cognatesync_core.mirror.runner import AuditBlockedError, run_mirror
from cognatesync_core.package.runner import PackageBlockedError, run_package
from cognatesync_core.report.schemas import ExitCode
from cognatesync_core.report.store import save_report
from cognatesync_core.translate.engine import TranslationError
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace
from cognatesync_server.observability import structured_log

JOB_TYPES = ("audit", "mirror", "verify", "package")
JOB_STATUSES = (
    "queued",
    "running",
    "succeeded",
    "failed",
    "unsupported",
    "review-required",
    "canceled",
)

_COLUMN_MIGRATIONS = {
    "workspace": "TEXT NOT NULL DEFAULT 'default'",
    "priority": "INTEGER NOT NULL DEFAULT 0",
    "progress": "INTEGER NOT NULL DEFAULT 0",
    "progress_message": "TEXT",
    "cancel_requested": "INTEGER NOT NULL DEFAULT 0",
    "worker": "TEXT",
    "duration_seconds": "REAL",
}


class JobCanceled(Exception):
    """Raised by cooperative cancellation checks inside a job."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _job_from_row(row: sqlite3.Row) -> dict[str, Any]:
    job = dict(row)
    for field in ("params", "summary"):
        value = job.get(field)
        if isinstance(value, str):
            try:
                job[field] = json.loads(value)
            except json.JSONDecodeError:
                job[field] = {} if field == "params" else None
    return job


class JobStore:
    """Jobs are persisted in ``.cognatesync/jobs.db`` (SQLite, WAL)."""

    def __init__(self, workspace: Workspace, *, db_path: Path | None = None):
        self.workspace = workspace
        self.db_path = Path(db_path) if db_path is not None else (
            workspace.cognatesync_dir / "jobs.db"
        )

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def init(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    language TEXT,
                    params TEXT NOT NULL DEFAULT '{}',
                    summary TEXT,
                    error TEXT,
                    idempotency_key TEXT UNIQUE,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    workspace TEXT NOT NULL DEFAULT 'default',
                    priority INTEGER NOT NULL DEFAULT 0,
                    progress INTEGER NOT NULL DEFAULT 0,
                    progress_message TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    worker TEXT,
                    duration_seconds REAL
                )
                """
            )
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(jobs)")
            }
            for name, definition in _COLUMN_MIGRATIONS.items():
                if name not in columns:
                    connection.execute(
                        f"ALTER TABLE jobs ADD COLUMN {name} {definition}"
                    )
            connection.commit()

    def create(
        self,
        job_type: str,
        language: str | None = None,
        params: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        *,
        workspace: str = "default",
        priority: int = 0,
    ) -> dict[str, Any]:
        if job_type not in JOB_TYPES:
            raise ValueError(f"unknown job type: {job_type!r}")
        self.init()
        if idempotency_key:
            existing = self.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return existing
        job = {
            "id": new_id("job"),
            "type": job_type,
            "status": "queued",
            "language": language,
            "params": params or {},
            "summary": None,
            "error": None,
            "idempotency_key": idempotency_key,
            "created_at": _now(),
            "started_at": None,
            "finished_at": None,
            "workspace": workspace,
            "priority": int(priority),
            "progress": 0,
            "progress_message": None,
            "cancel_requested": 0,
            "worker": None,
            "duration_seconds": None,
        }
        try:
            with self._connect() as connection:
                connection.execute(
                    "INSERT INTO jobs (id, type, status, language, params, summary, "
                    "error, idempotency_key, created_at, started_at, finished_at, "
                    "workspace, priority, progress, progress_message, "
                    "cancel_requested, worker, duration_seconds) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        job["id"],
                        job["type"],
                        job["status"],
                        job["language"],
                        json.dumps(job["params"], ensure_ascii=False),
                        None,
                        None,
                        job["idempotency_key"],
                        job["created_at"],
                        None,
                        None,
                        job["workspace"],
                        job["priority"],
                        job["progress"],
                        job["progress_message"],
                        job["cancel_requested"],
                        job["worker"],
                        job["duration_seconds"],
                    ),
                )
        except sqlite3.IntegrityError:
            if idempotency_key:
                existing = self.get_by_idempotency_key(idempotency_key)
                if existing is not None:
                    return existing
            raise
        return job

    def get(self, job_id: str) -> dict[str, Any] | None:
        self.init()
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _job_from_row(row) if row is not None else None

    def get_by_idempotency_key(self, key: str) -> dict[str, Any] | None:
        self.init()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE idempotency_key = ?", (key,)
            ).fetchone()
        return _job_from_row(row) if row is not None else None

    def list(
        self,
        limit: int = 50,
        status: str | None = None,
        workspace: str | None = None,
    ) -> list[dict[str, Any]]:
        self.init()
        clauses: list[str] = []
        parameters: list[Any] = []
        if status:
            clauses.append("status = ?")
            parameters.append(status)
        if workspace:
            clauses.append("workspace = ?")
            parameters.append(workspace)
        where = f"WHERE {' AND '.join(clauses)} " if clauses else ""
        parameters.append(limit)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM jobs {where}ORDER BY created_at DESC, id DESC LIMIT ?",
                parameters,
            ).fetchall()
        return [_job_from_row(row) for row in rows]

    def update(self, job_id: str, **fields: Any) -> dict[str, Any] | None:
        if not fields:
            return self.get(job_id)
        if "params" in fields and not isinstance(fields["params"], str):
            fields["params"] = json.dumps(fields["params"], ensure_ascii=False)
        if (
            "summary" in fields
            and fields["summary"] is not None
            and not isinstance(fields["summary"], str)
        ):
            fields["summary"] = json.dumps(fields["summary"], ensure_ascii=False)
        columns = ", ".join(f"{name} = ?" for name in fields)
        values = [*fields.values(), job_id]
        with self._connect() as connection:
            connection.execute(f"UPDATE jobs SET {columns} WHERE id = ?", values)
        return self.get(job_id)

    def claim_next(self, worker: str | None = None) -> dict[str, Any] | None:
        self.init()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM jobs WHERE status = 'queued' "
                "AND workspace NOT IN "
                "(SELECT DISTINCT workspace FROM jobs WHERE status = 'running') "
                "ORDER BY priority DESC, created_at, id LIMIT 1"
            ).fetchone()
            if row is None:
                connection.rollback()
                return None
            connection.execute(
                "UPDATE jobs SET status = 'running', started_at = ?, worker = ?, "
                "progress = 0, progress_message = ? WHERE id = ?",
                (_now(), worker or "worker", "started", row["id"]),
            )
            connection.commit()
        return self.get(row["id"])

    def cancel(self, job_id: str) -> tuple[bool, str]:
        self.init()
        job = self.get(job_id)
        if job is None:
            return False, "job not found"
        status = job["status"]
        if status == "queued":
            self.update(
                job_id,
                status="canceled",
                finished_at=_now(),
                progress_message="canceled",
            )
            return True, "canceled"
        if status == "running":
            self.update(job_id, cancel_requested=1)
            return True, "cancel requested"
        return False, f"job is {status}; only queued or running jobs can be canceled"

    def is_cancel_requested(self, job_id: str) -> bool:
        self.init()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT cancel_requested FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
        return bool(row[0]) if row is not None else False

    def recover_on_startup(self) -> int:
        """Mark jobs that were running during a crash as failed."""
        self.init()
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE jobs SET status = 'failed', error = ?, finished_at = ? "
                "WHERE status = 'running'",
                ("server restarted while the job was running", _now()),
            )
            return cursor.rowcount

    def metrics(self) -> dict[str, Any]:
        """Return aggregate job metrics for observability."""
        self.init()
        with self._connect() as connection:
            total = connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            by_status = {
                row[0]: row[1]
                for row in connection.execute(
                    "SELECT status, COUNT(*) FROM jobs GROUP BY status"
                )
            }
            by_type = {
                row[0]: row[1]
                for row in connection.execute(
                    "SELECT type, COUNT(*) FROM jobs GROUP BY type"
                )
            }
            by_workspace = {
                row[0]: row[1]
                for row in connection.execute(
                    "SELECT workspace, COUNT(*) FROM jobs GROUP BY workspace"
                )
            }
            durations = [
                row[0]
                for row in connection.execute(
                    "SELECT duration_seconds FROM jobs WHERE duration_seconds IS NOT NULL"
                )
            ]
        total_duration = sum(durations)
        return {
            "total": total,
            "by_status": by_status,
            "by_type": by_type,
            "by_workspace": by_workspace,
            "total_duration_seconds": round(total_duration, 6),
            "average_duration_seconds": (
                round(total_duration / len(durations), 6) if durations else 0.0
            ),
        }


def _checks_summary(report) -> list[dict[str, Any]]:
    return [
        {
            "id": check.id,
            "name": check.name,
            "passed": check.passed,
            "details": check.details,
        }
        for check in report.checks
    ]


def execute_job(
    workspace: Workspace,
    job: dict[str, Any],
    *,
    progress=None,
    cancel_check=None,
) -> tuple[str, dict[str, Any], str | None]:
    """Execute a job and return (status, summary, error)."""
    job_type = job["type"]
    params = job.get("params") or {}

    def report(percent: int, message: str) -> None:
        if progress is not None:
            progress(percent, message)

    def check_cancel() -> None:
        if cancel_check is not None and cancel_check():
            raise JobCanceled()

    check_cancel()
    report(5, f"{job_type} started")
    config = load_config(workspace)
    language = job.get("language") or (config.target_langs[0] if config.target_langs else "ja")
    if job_type == "audit":
        check_cancel()
        report(20, "auditing")
        result = run_audit(workspace)
        code = exit_code_for(result)
        summary = result.summary()
        report(90, "audit finished")
        if code == ExitCode.SUCCESS:
            return "succeeded", summary, None
        if code == ExitCode.UNSUPPORTED:
            return "unsupported", summary, None
        return "failed", summary, None
    if job_type == "mirror":
        check_cancel()
        report(20, "mirroring")
        try:
            result = run_mirror(
                workspace,
                language,
                out_path=Path(params["out"]) if params.get("out") else None,
            )
        except AuditBlockedError as exc:
            code = exit_code_for(exc.audit)
            status = "unsupported" if code == ExitCode.UNSUPPORTED else "failed"
            return status, exc.audit.summary(), None
        except TranslationError as exc:
            return "failed", {}, str(exc)
        summary = {
            "language": language,
            "mirror": str(result.mirror_path),
            "translated": result.translated,
            "reused": result.reused,
            "review_required": result.review_required,
            "overridden": result.overridden,
            "catalog_approved": result.catalog_approved,
            "deduplicated": result.deduplicated,
        }
        save_report(workspace, f"mirror-{language}.json", {"summary": summary})
        report(90, "mirror finished")
        status = "review-required" if result.review_required else "succeeded"
        return status, summary, None
    if job_type == "verify":
        check_cancel()
        report(20, "verifying")
        suite = params.get("suite", "predeploy")
        report_result = run_verify(
            workspace,
            language,
            mirror_path=Path(params["mirror"]) if params.get("mirror") else None,
            suite=suite,
            deploy_path=Path(params["deploy"]) if params.get("deploy") else None,
        )
        save_report(
            workspace,
            f"verify-{language}-{suite}.json",
            report_result.model_dump(mode="json"),
        )
        summary = {
            "language": language,
            "suite": suite,
            "passed": report_result.passed,
            "checks": _checks_summary(report_result),
        }
        report(90, "verify finished")
        return ("succeeded" if report_result.passed else "failed"), summary, None
    if job_type == "package":
        check_cancel()
        report(20, "packaging")
        try:
            result = run_package(
                workspace,
                language,
                mirror_path=Path(params["mirror"]) if params.get("mirror") else None,
                out_path=Path(params["out"]) if params.get("out") else None,
            )
        except PackageBlockedError as exc:
            summary = {
                "language": language,
                "stage": exc.stage,
                "checks": _checks_summary(exc.report),
            }
            return "failed", summary, None
        except TranslationError as exc:
            return "failed", {}, str(exc)
        summary = {
            "language": language,
            "deploy": str(result.deploy_path),
            "manifest_id": result.manifest.manifest_id,
        }
        report(90, "package finished")
        return "succeeded", summary, None
    raise ValueError(f"unknown job type: {job_type!r}")


class JobWorker:
    """Background worker pool that polls the shared SQLite job queue."""

    def __init__(
        self,
        workspace: Workspace,
        poll_interval: float = 0.5,
        *,
        workers: int = 1,
        workspaces: dict[str, Workspace] | None = None,
    ):
        self.workspace = workspace
        self.store = JobStore(workspace)
        self.poll_interval = poll_interval
        self.workers = max(1, int(workers))
        self.workspaces = dict(workspaces) if workspaces is not None else {
            "default": workspace
        }
        if "default" not in self.workspaces:
            self.workspaces["default"] = workspace
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        if any(thread.is_alive() for thread in self._threads):
            return
        self.store.init()
        self.store.recover_on_startup()
        self._stop.clear()
        self._threads = []
        for index in range(1, self.workers + 1):
            thread = threading.Thread(
                target=self._loop,
                args=(index,),
                name=f"cognatesync-jobs-{index}",
                daemon=True,
            )
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=5)

    def _loop(self, worker_number: int) -> None:
        worker_name = f"worker-{worker_number}"
        while not self._stop.is_set():
            job = self.store.claim_next(worker=worker_name)
            if job is None:
                self._stop.wait(self.poll_interval)
                continue
            self._process(job, worker_name)

    def _process(self, job: dict[str, Any], worker_name: str) -> None:
        started = time.perf_counter()
        status = "failed"
        summary: dict[str, Any] = {}
        error: str | None = None
        workspace_name = job.get("workspace") or "default"
        target_workspace = self.workspaces.get(workspace_name)

        def progress(percent: int, message: str) -> None:
            self.store.update(
                job["id"],
                progress=max(0, min(100, int(percent))),
                progress_message=message,
            )

        try:
            if target_workspace is None:
                raise RuntimeError(f"unknown workspace: {workspace_name!r}")
            status, summary, error = execute_job(
                target_workspace,
                job,
                progress=progress,
                cancel_check=lambda: self.store.is_cancel_requested(job["id"]),
            )
        except JobCanceled:
            status, summary, error = "canceled", {}, None
        except Exception as exc:  # noqa: BLE001 - job failures are recorded
            status, summary, error = "failed", {}, f"{type(exc).__name__}: {exc}"
        duration = time.perf_counter() - started
        try:
            self.store.update(
                job["id"],
                status=status,
                summary=summary,
                error=error,
                finished_at=_now(),
                duration_seconds=round(duration, 6),
                progress=100,
                progress_message=status,
            )
        except Exception:  # noqa: BLE001 - worker loop must not crash
            pass
        structured_log(
            "job.finished",
            job_id=job["id"],
            type=job["type"],
            workspace=workspace_name,
            status=status,
            duration_seconds=round(duration, 6),
            worker=worker_name,
        )
