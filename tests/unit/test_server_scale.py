"""Tests for multi-worker jobs, multi-workspace server, RBAC, and metrics."""

from __future__ import annotations

import json
import logging
import shutil
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cognatesync_core.assets.ledger import write_ledger
from cognatesync_core.config import load_config
from cognatesync_core.models import Ledger, LedgerUnit
from cognatesync_core.workspace import Workspace
from cognatesync_server.app import create_app
from cognatesync_server.jobs import (
    JobCanceled,
    JobStore,
    JobWorker,
)

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "fixtures" / "sample_l1"


def _wait_terminal(store: JobStore, job_ids: list[str], timeout: float = 10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        jobs = [store.get(job_id) for job_id in job_ids]
        if all(job is not None and job["status"] not in ("queued", "running") for job in jobs):
            return jobs
        time.sleep(0.01)
    raise AssertionError("jobs did not finish in time")


def test_job_store_priority_workspace_and_cancel(sample_workspace: Path) -> None:
    store = JobStore(Workspace(sample_workspace))
    store.init()
    low = store.create("audit", workspace="a", priority=0)
    other = store.create("audit", workspace="b", priority=5)
    high = store.create("audit", workspace="a", priority=10)
    assert high["workspace"] == "a"
    assert high["priority"] == 10
    assert high["progress"] == 0
    assert high["cancel_requested"] == 0

    claimed1 = store.claim_next(worker="w1")
    assert claimed1 is not None and claimed1["id"] == high["id"]
    assert claimed1["worker"] == "w1"
    claimed2 = store.claim_next(worker="w2")
    assert claimed2 is not None and claimed2["id"] == other["id"]
    assert store.claim_next(worker="w3") is None
    assert [job["id"] for job in store.list(workspace="a")] == [high["id"], low["id"]]

    ok, message = store.cancel(other["id"])
    assert ok is True and message == "cancel requested"
    assert store.is_cancel_requested(other["id"]) is True
    assert store.get(other["id"])["status"] == "running"

    store.update(high["id"], status="succeeded")
    claimed3 = store.claim_next(worker="w3")
    assert claimed3 is not None and claimed3["id"] == low["id"]

    queued = store.create("audit", workspace="c")
    ok, message = store.cancel(queued["id"])
    assert ok is True and message == "canceled"
    assert store.get(queued["id"])["status"] == "canceled"
    ok, message = store.cancel(queued["id"])
    assert ok is False
    assert "canceled" in message


def test_worker_parallel_across_workspaces(
    sample_workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = Workspace(sample_workspace)
    store = JobStore(workspace)
    store.init()
    workspaces = {
        "default": workspace,
        "w1": workspace,
        "w2": workspace,
        "w3": workspace,
    }
    all_active = threading.Event()
    release = threading.Event()
    lock = threading.Lock()
    active = 0
    max_active = 0

    def fake_execute(workspace, job, *, progress=None, cancel_check=None):
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
            if active == 4:
                all_active.set()
        if progress is not None:
            progress(50, "half")
        release.wait(timeout=2)
        with lock:
            active -= 1
        return "succeeded", {"ok": True}, None

    monkeypatch.setattr(
        "cognatesync_server.jobs.execute_job", fake_execute
    )
    jobs = [
        store.create("audit", workspace=name)
        for name in ("default", "w1", "w2", "w3")
    ]
    worker = JobWorker(
        workspace, poll_interval=0.01, workers=4, workspaces=workspaces
    )
    worker.start()
    try:
        assert all_active.wait(timeout=5), "all four workers should run jobs concurrently"
    finally:
        release.set()
    try:
        finished = _wait_terminal(store, [job["id"] for job in jobs])
    finally:
        worker.stop()
    assert max_active == 4
    for job in finished:
        assert job["status"] == "succeeded"
        assert job["progress"] == 100
        assert job["progress_message"] == "succeeded"
        assert job["duration_seconds"] is not None
        assert job["worker"] is not None


def test_worker_cancel_running_job(
    sample_workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = Workspace(sample_workspace)
    store = JobStore(workspace)
    store.init()
    started = threading.Event()

    def fake_execute(workspace, job, *, progress=None, cancel_check=None):
        started.set()
        while cancel_check is not None and not cancel_check():
            time.sleep(0.01)
        raise JobCanceled()

    monkeypatch.setattr(
        "cognatesync_server.jobs.execute_job", fake_execute
    )
    job = store.create("audit")
    worker = JobWorker(workspace, poll_interval=0.01, workers=1)
    worker.start()
    try:
        assert started.wait(timeout=3)
        ok, message = store.cancel(job["id"])
        assert ok is True and message == "cancel requested"
        finished = _wait_terminal(store, [job["id"]], timeout=5)[0]
    finally:
        worker.stop()
    assert finished["status"] == "canceled"
    assert finished["progress"] == 100
    assert finished["error"] is None


def test_worker_records_progress_for_real_audit(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    store = JobStore(workspace)
    store.init()
    job = store.create("audit")
    worker = JobWorker(workspace, poll_interval=0.01, workers=1)
    worker.start()
    try:
        finished = _wait_terminal(store, [job["id"]])[0]
    finally:
        worker.stop()
    assert finished["status"] == "succeeded"
    assert finished["progress"] == 100
    assert finished["progress_message"] == "succeeded"
    assert finished["duration_seconds"] >= 0
    assert finished["worker"] == "worker-1"


def test_multiworkspace_rbac_metrics_and_structured_logs(
    sample_workspace: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    primary = Workspace(sample_workspace)
    web_path = tmp_path / "web-workspace"
    shutil.copytree(FIXTURE_DIR, web_path)
    web = Workspace(web_path)
    project_id = load_config(primary).project_id
    unit = LedgerUnit(
        id="cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8Z",
        kind="comment",
        path="app/routes.py",
        structure_path="module/routes",
        source_hash="sha256:x",
        source_text="Hello world",
    )
    write_ledger(primary, Ledger(project_id=project_id, units=[unit]))
    caplog.set_level(logging.INFO, logger="cognatesync.server")

    app = create_app(
        primary,
        start_worker=False,
        workspaces={"web": web},
        token="admin-secret",
        tokens={"viewer": "viewer-secret", "operator": "operator-secret"},
        cost_per_million_tokens=10.0,
    )
    viewer = {"Authorization": "Bearer viewer-secret"}
    operator = {"Authorization": "Bearer operator-secret"}
    admin = {"Authorization": "Bearer admin-secret"}

    with TestClient(app) as client:
        assert client.get("/v1/health").status_code == 200
        assert client.get("/v1/project").status_code == 401
        assert client.get("/v1/project", headers={"Authorization": "Bearer nope"}).status_code == 401
        assert client.get("/v1/project", headers=viewer).status_code == 200
        assert client.get("/v1/project", headers=admin).status_code == 200

        workspaces = client.get("/v1/workspaces", headers=viewer)
        assert workspaces.status_code == 200
        names = {item["name"] for item in workspaces.json()["workspaces"]}
        assert names == {"default", "web"}
        web_project = client.get("/v1/project", params={"workspace": "web"}, headers=viewer)
        assert web_project.status_code == 200
        assert client.get(
            "/v1/project", params={"workspace": "missing"}, headers=viewer
        ).status_code == 404
        web_messages = client.get(
            "/v1/assets/messages",
            params={"lang": "en", "workspace": "web"},
            headers=viewer,
        )
        assert web_messages.status_code == 200
        assert len(web_messages.json()["messages"]) == 4

        forbidden = client.post(
            "/v1/jobs",
            json={"type": "audit", "workspace": "web"},
            headers=viewer,
        )
        assert forbidden.status_code == 403
        created = client.post(
            "/v1/jobs",
            json={"type": "audit", "workspace": "web", "priority": 7},
            headers=operator,
        )
        assert created.status_code == 202
        web_job = created.json()["job"]
        assert web_job["workspace"] == "web"
        assert web_job["priority"] == 7
        assert client.post(
            "/v1/jobs",
            json={"type": "audit", "workspace": "missing"},
            headers=operator,
        ).status_code == 400
        default_job = client.post(
            "/v1/jobs", json={"type": "audit"}, headers=admin
        ).json()["job"]
        assert default_job["workspace"] == "default"
        assert [
            job["id"]
            for job in client.get(
                "/v1/jobs", params={"workspace": "web"}, headers=viewer
            ).json()["jobs"]
        ] == [web_job["id"]]
        assert client.get(
            "/v1/jobs", params={"workspace": "missing"}, headers=viewer
        ).status_code == 404

        assert client.post(
            f"/v1/jobs/{web_job['id']}/cancel", headers=viewer
        ).status_code == 403
        canceled = client.post(
            f"/v1/jobs/{web_job['id']}/cancel", headers=operator
        )
        assert canceled.status_code == 200
        assert canceled.json()["job"]["status"] == "canceled"
        assert client.post(
            f"/v1/jobs/{web_job['id']}/cancel", headers=operator
        ).status_code == 409

        metrics_response = client.get("/v1/metrics", headers=viewer)
        assert metrics_response.status_code == 200
        metrics = metrics_response.json()
        assert metrics["schema_version"] == 1
        assert metrics["workspaces"] == ["default", "web"]
        assert metrics["jobs"]["total"] == 2
        assert metrics["jobs"]["by_status"] == {"canceled": 1, "queued": 1}
        assert metrics["jobs"]["by_workspace"] == {"default": 1, "web": 1}
        assert metrics["http"]["requests"] >= 1
        assert "GET /v1/project" in metrics["http"]["by_route"]
        cost = metrics["cost_estimate"]
        assert cost["source_chars"] == 11
        assert cost["estimated_tokens"] == 3
        assert cost["price_per_million_tokens"] == 10.0
        assert cost["estimated_cost_usd"] == pytest.approx(0.00003)
        assert cost["by_workspace"]["default"]["source_chars"] == 11
        assert cost["by_workspace"]["web"]["source_chars"] == 0

    events = []
    for record in caplog.records:
        if record.name != "cognatesync.server":
            continue
        try:
            events.append(json.loads(record.getMessage()))
        except json.JSONDecodeError:
            continue
    started = [event for event in events if event.get("event") == "server.started"]
    assert started and started[0]["workspaces"] == ["default", "web"]
    created_events = [
        event
        for event in events
        if event.get("event") == "job.created" and event.get("job_id") == web_job["id"]
    ]
    assert created_events
    assert created_events[0]["workspace"] == "web"
    assert created_events[0]["priority"] == 7
    assert any(event.get("event") == "job.cancel" for event in events)
    assert any(event.get("event") == "server.stopped" for event in events)
