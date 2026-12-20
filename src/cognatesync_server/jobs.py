"""SQLite-backed job store and single-worker runner."""

from __future__ import annotations

import json
import sqlite3
import threading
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

    def __init__(self, workspace: Workspace):
        self.workspace = workspace
        self.db_path = workspace.cognatesync_dir / "jobs.db"

    def _connect(self) -> sqlite3.Connection:
        self.workspace.cognatesync_dir.mkdir(parents=True, exist_ok=True)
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
                    finished_at TEXT
                )
                """
            )

    def create(
        self,
        job_type: str,
        language: str | None = None,
        params: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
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
        }
        try:
            with self._connect() as connection:
                connection.execute(
                    "INSERT INTO jobs (id, type, status, language, params, summary, error, "
                    "idempotency_key, created_at, started_at, finished_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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

    def list(self, limit: int = 50, status: str | None = None) -> list[dict[str, Any]]:
        self.init()
        with self._connect() as connection:
            if status:
                rows = connection.execute(
                    "SELECT * FROM jobs WHERE status = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC, id DESC LIMIT ?",
                    (limit,),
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

    def claim_next(self) -> dict[str, Any] | None:
        self.init()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM jobs WHERE status = 'queued' ORDER BY created_at, id LIMIT 1"
            ).fetchone()
            if row is None:
                connection.rollback()
                return None
            connection.execute(
                "UPDATE jobs SET status = 'running', started_at = ? WHERE id = ?",
                (_now(), row["id"]),
            )
            connection.commit()
        return self.get(row["id"])

    def cancel(self, job_id: str) -> tuple[bool, str]:
        self.init()
        job = self.get(job_id)
        if job is None:
            return False, "job not found"
        if job["status"] != "queued":
            return False, f"job is {job['status']}; only queued jobs can be canceled"
        self.update(job_id, status="canceled", finished_at=_now())
        return True, "canceled"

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
    workspace: Workspace, job: dict[str, Any]
) -> tuple[str, dict[str, Any], str | None]:
    """Execute a job and return (status, summary, error)."""
    job_type = job["type"]
    params = job.get("params") or {}
    config = load_config(workspace)
    language = job.get("language") or (config.target_langs[0] if config.target_langs else "ja")
    if job_type == "audit":
        result = run_audit(workspace)
        code = exit_code_for(result)
        summary = result.summary()
        if code == ExitCode.SUCCESS:
            return "succeeded", summary, None
        if code == ExitCode.UNSUPPORTED:
            return "unsupported", summary, None
        return "failed", summary, None
    if job_type == "mirror":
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
        status = "review-required" if result.review_required else "succeeded"
        return status, summary, None
    if job_type == "verify":
        suite = params.get("suite", "predeploy")
        report = run_verify(
            workspace,
            language,
            mirror_path=Path(params["mirror"]) if params.get("mirror") else None,
            suite=suite,
            deploy_path=Path(params["deploy"]) if params.get("deploy") else None,
        )
        save_report(workspace, f"verify-{language}-{suite}.json", report.model_dump(mode="json"))
        summary = {
            "language": language,
            "suite": suite,
            "passed": report.passed,
            "checks": _checks_summary(report),
        }
        return ("succeeded" if report.passed else "failed"), summary, None
    if job_type == "package":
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
        return "succeeded", summary, None
    raise ValueError(f"unknown job type: {job_type!r}")


class JobWorker:
    """Single background worker that polls the SQLite queue."""

    def __init__(self, workspace: Workspace, poll_interval: float = 0.5):
        self.workspace = workspace
        self.store = JobStore(workspace)
        self.poll_interval = poll_interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self.store.init()
        self.store.recover_on_startup()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="cognatesync-jobs", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        while not self._stop.is_set():
            job = self.store.claim_next()
            if job is None:
                self._stop.wait(self.poll_interval)
                continue
            try:
                status, summary, error = execute_job(self.workspace, job)
            except Exception as exc:  # noqa: BLE001 - job failures are recorded
                status, summary, error = "failed", {}, f"{type(exc).__name__}: {exc}"
            self.store.update(
                job["id"],
                status=status,
                summary=summary,
                error=error,
                finished_at=_now(),
            )
