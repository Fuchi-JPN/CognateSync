"""Tests for the SQLite job store and worker."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from cognatesync_core.workspace import Workspace
from cognatesync_server.jobs import JobStore, JobWorker, execute_job


def test_job_store_create_get_list(sample_workspace: Path) -> None:
    store = JobStore(Workspace(sample_workspace))
    store.init()
    job = store.create("audit")
    assert job["status"] == "queued"
    assert job["id"].startswith("job_")
    assert store.get(job["id"])["type"] == "audit"
    assert [item["id"] for item in store.list()] == [job["id"]]


def test_job_store_idempotency(sample_workspace: Path) -> None:
    store = JobStore(Workspace(sample_workspace))
    store.init()
    first = store.create("audit", idempotency_key="k1")
    second = store.create("audit", idempotency_key="k1")
    assert first["id"] == second["id"]


def test_job_cancel(sample_workspace: Path) -> None:
    store = JobStore(Workspace(sample_workspace))
    store.init()
    job = store.create("audit")
    ok, message = store.cancel(job["id"])
    assert ok
    assert message == "canceled"
    assert store.get(job["id"])["status"] == "canceled"
    ok, _ = store.cancel(job["id"])
    assert not ok


def test_job_unknown_type(sample_workspace: Path) -> None:
    store = JobStore(Workspace(sample_workspace))
    store.init()
    with pytest.raises(ValueError):
        store.create("nope")


def test_execute_audit_job(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    store = JobStore(workspace)
    store.init()
    store.create("audit")
    claimed = store.claim_next()
    assert claimed is not None
    assert claimed["status"] == "running"
    status, summary, error = execute_job(workspace, claimed)
    assert status == "succeeded"
    assert summary["violations"] == 0
    assert error is None


def test_worker_processes_job(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    store = JobStore(workspace)
    store.init()
    job = store.create("audit")
    worker = JobWorker(workspace, poll_interval=0.05)
    worker.start()
    try:
        deadline = time.time() + 10
        while time.time() < deadline:
            current = store.get(job["id"])
            if current and current["status"] in ("succeeded", "failed", "unsupported"):
                break
            time.sleep(0.05)
    finally:
        worker.stop()
    assert store.get(job["id"])["status"] == "succeeded"
