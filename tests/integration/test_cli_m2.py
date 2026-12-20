"""Integration tests for M2 CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from cognatesync_cli.main import cli
from cognatesync_core.workspace import Workspace
from cognatesync_server.jobs import JobStore


def test_cli_has_m2_commands() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    for command in ("serve", "job", "mcp", "mirror", "verify", "package"):
        assert command in result.output


def test_job_cli(sample_workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(sample_workspace)
    store = JobStore(Workspace(sample_workspace))
    store.init()
    job = store.create("audit")
    runner = CliRunner()

    result = runner.invoke(cli, ["job", "list", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["data"]["jobs"][0]["id"] == job["id"]

    result = runner.invoke(cli, ["job", "status", job["id"], "--json"])
    assert result.exit_code == 0
    assert json.loads(result.output)["data"]["job"]["status"] == "queued"

    result = runner.invoke(cli, ["job", "status", "job_missing"])
    assert result.exit_code == 2
