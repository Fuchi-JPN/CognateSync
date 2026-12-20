"""Tests for the FastAPI server (REST API and minimal web console)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cognatesync_core.assets.ledger import load_ledger, write_ledger
from cognatesync_core.assets.overrides import load_overrides
from cognatesync_core.models import Ledger, LedgerUnit, TranslationText
from cognatesync_core.workspace import Workspace
from cognatesync_server.app import create_app


@pytest.fixture()
def client(sample_workspace: Path):
    app = create_app(Workspace(sample_workspace), start_worker=False)
    with TestClient(app) as test_client:
        yield test_client


def test_health_and_project(client: TestClient) -> None:
    assert client.get("/v1/health").json()["status"] == "ok"
    response = client.get("/v1/project")
    assert response.status_code == 200
    payload = response.json()
    assert payload["config"]["name"] == "sample-inventory"
    assert payload["glossary_terms"] == 2


def test_assets_and_units(client: TestClient) -> None:
    glossary = client.get("/v1/assets/glossary").json()
    assert len(glossary["terms"]) == 2
    messages = client.get("/v1/assets/messages", params={"lang": "en"}).json()
    assert len(messages["messages"]) == 4
    assert client.get("/v1/assets/messages", params={"lang": "xx"}).status_code == 404
    assert client.get("/v1/units").json()["units"] == []


def test_jobs_api(client: TestClient) -> None:
    response = client.post("/v1/jobs", json={"type": "audit", "idempotency_key": "abc"})
    assert response.status_code == 202
    job = response.json()["job"]
    assert job["status"] == "queued"
    again = client.post("/v1/jobs", json={"type": "audit", "idempotency_key": "abc"})
    assert again.json()["job"]["id"] == job["id"]
    listing = client.get("/v1/jobs").json()["jobs"]
    assert listing[0]["id"] == job["id"]
    assert client.get(f"/v1/jobs/{job['id']}").json()["job"]["id"] == job["id"]
    canceled = client.post(f"/v1/jobs/{job['id']}/cancel")
    assert canceled.status_code == 200
    assert canceled.json()["job"]["status"] == "canceled"
    assert client.post(f"/v1/jobs/{job['id']}/cancel").status_code == 409
    assert client.post("/v1/jobs", json={"type": "nope"}).status_code == 400


def test_reports_and_manifest(client: TestClient, sample_workspace: Path) -> None:
    assert client.get("/v1/reports").json()["reports"] == []
    assert client.get("/v1/manifest").status_code == 404
    reports_dir = sample_workspace / ".cognatesync" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "verify-ja-predeploy.json").write_text(
        json.dumps({"passed": True}), encoding="utf-8"
    )
    assert client.get("/v1/reports").json()["reports"] == ["verify-ja-predeploy.json"]
    assert client.get("/v1/reports/verify-ja-predeploy.json").json()["passed"] is True
    assert client.get("/v1/reports/missing.json").status_code == 404


def test_token_auth(sample_workspace: Path) -> None:
    app = create_app(Workspace(sample_workspace), token="secret", start_worker=False)
    with TestClient(app) as test_client:
        assert test_client.get("/v1/project").status_code == 401
        assert (
            test_client.get("/v1/project", headers={"Authorization": "Bearer secret"}).status_code
            == 200
        )


def test_web_pages(client: TestClient) -> None:
    for path in ("/", "/web/jobs", "/web/units", "/web/assets", "/web/reports"):
        response = client.get(path)
        assert response.status_code == 200, path
    response = client.post("/web/jobs", data={"type": "audit"}, follow_redirects=False)
    assert response.status_code == 303


def test_web_override_and_approve(client: TestClient, sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    project_id = "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W"
    unit = LedgerUnit(
        id="cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8Z",
        kind="message",
        path=".cognatesync/messages/en.yaml",
        structure_path="message/inventory.title",
        message_key="inventory.title",
        source_hash="sha256:x",
        status="translated",
        current_translation=TranslationText(lang="ja", text="備品在庫管理"),
    )
    write_ledger(workspace, Ledger(project_id=project_id, units=[unit]))
    response = client.post(
        f"/web/units/{unit.id}/override",
        data={"text": "備品目録", "language": "ja"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    ledger = load_ledger(workspace)
    assert ledger.units[0].current_translation is not None
    assert ledger.units[0].current_translation.text == "備品目録"
    assert ledger.units[0].status == "approved"
    overrides = load_overrides(workspace, "ja", project_id)
    assert overrides.entries[0].text == "備品目録"
    response = client.post(
        f"/web/units/{unit.id}/approve",
        data={"language": "ja"},
        follow_redirects=False,
    )
    assert response.status_code == 303
