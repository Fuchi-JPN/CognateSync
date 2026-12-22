"""Tests for the MCP agent-mode tool implementations."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from cognatesync_mcp import tools


@pytest.fixture()
def ws(sample_workspace: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(sample_workspace)
    return sample_workspace


def test_session_start(ws: Path) -> None:
    data = tools.session_start()
    assert data["project_id"].startswith("proj_")
    assert "Localization rules" in data["rules"]
    assert any(term["term"] == "stock" for term in data["glossary"])
    # P4: no Japanese assets in agent-facing data.
    assert "在庫" not in json.dumps(data, ensure_ascii=False)


def test_lookup_term_no_japanese(ws: Path) -> None:
    data = tools.lookup_term("stock")
    assert data["matches"][0]["term"] == "stock"
    assert data["matches"][0]["identifier"] == "stock"
    assert "在庫" not in json.dumps(data, ensure_ascii=False)


def test_classify_string(ws: Path) -> None:
    assert tools.classify_string("Hello world")["classification"] == "translate"
    assert tools.classify_string("utf-8")["classification"] == "skip"
    assert tools.classify_string("在庫")["classification"] == "review-required"
    assert tools.classify_string("재고 관리")["classification"] == "review-required"
    assert tools.classify_string("Привет мир")["classification"] == "review-required"


def test_register_ui_string(ws: Path) -> None:
    result = tools.register_ui_string("Saved {count} items.", "inventory.saved")
    assert result["status"] == "registered"
    assert result["placeholders"] == ["count"]
    duplicate = tools.register_ui_string("Saved {count} items.", "inventory.saved")
    assert duplicate["status"] == "error"
    invalid = tools.register_ui_string("Text", "Invalid Key")
    assert invalid["status"] == "error"
    non_english = tools.register_ui_string("재고 관리", "inventory.ko")
    assert non_english["status"] == "error"


def test_audit_and_precommit(ws: Path) -> None:
    assert tools.audit_working_tree()["passed"] is True
    assert tools.precommit_check()["passed"] is True
    (ws / "app" / "bad.py").write_text('MSG = "Hello world"\n', encoding="utf-8")
    data = tools.audit_working_tree()
    assert data["passed"] is False
    assert data["violations"][0]["code"] == "CS-A001"
    report = tools.report_violations(files=["app/bad.py"])
    assert len(report["violations"]) == 1
    assert tools.report_violations(files=["app/routes.py"])["violations"] == []


def test_mcp_server_registers_seven_tools() -> None:
    from cognatesync_mcp.server import create_server

    server = create_server()
    tools_list = asyncio.run(server.list_tools())
    names = {tool.name for tool in tools_list}
    assert names == {
        "session_start",
        "lookup_term",
        "classify_string",
        "register_ui_string",
        "audit_working_tree",
        "precommit_check",
        "report_violations",
    }
