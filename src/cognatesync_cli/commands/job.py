"""``cognatesync job`` commands."""

from __future__ import annotations

import click

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.report.schemas import ExitCode, make_result


@click.group(name="job")
def job_group() -> None:
    """Inspect jobs stored in .cognatesync/jobs.db."""


@job_group.command("list")
@click.option("--limit", default=50, show_default=True, type=int)
@click.option("--status", "status_filter", default=None)
@click.option("--json", "as_json", is_flag=True)
def job_list(limit: int, status_filter: str | None, as_json: bool) -> None:
    """List recent jobs."""
    workspace = get_workspace()
    from cognatesync_server.jobs import JobStore

    store = JobStore(workspace)
    store.init()
    jobs = store.list(limit=limit, status=status_filter)
    payload = make_result(
        "job.list",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"jobs": len(jobs)},
        data={"jobs": jobs},
    )
    lines = [
        f"{job['id']} {job['type']} {job['status']} {job['language'] or '-'} {job['created_at']}"
        for job in jobs
    ] or ["no jobs"]
    emit(payload, as_json, "\n".join(lines))


@job_group.command("status")
@click.argument("job_id")
@click.option("--json", "as_json", is_flag=True)
def job_status(job_id: str, as_json: bool) -> None:
    """Show one job's status and result."""
    workspace = get_workspace()
    from cognatesync_server.jobs import JobStore

    store = JobStore(workspace)
    store.init()
    job = store.get(job_id)
    if job is None:
        fail(f"job not found: {job_id}", ExitCode.INPUT_ERROR)
    payload = make_result(
        "job.status",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"id": job["id"], "status": job["status"]},
        data={"job": job},
    )
    lines = [
        f"job: {job['id']}",
        f"type: {job['type']}",
        f"status: {job['status']}",
        f"language: {job['language'] or '-'}",
        f"error: {job['error'] or '-'}",
    ]
    emit(payload, as_json, "\n".join(lines))
