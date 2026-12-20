"""Integration tests for the CLI."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from cognatesync_cli.main import cli

FIXTURE = Path(__file__).parent.parent / "fixtures" / "sample_l1"


@pytest.fixture()
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture()
def workspace_copy(tmp_path: Path) -> Path:
    target = tmp_path / "sample_l1"
    shutil.copytree(FIXTURE, target)
    return target


def test_init_and_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runner: CliRunner
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli, ["init", "--name", "demo"])
    assert result.exit_code == 0
    assert (tmp_path / ".cognatesync" / "config.yaml").is_file()
    assert (tmp_path / ".cognatesync" / "glossary.yaml").is_file()
    assert (tmp_path / ".cognatesync" / "messages" / "en.yaml").is_file()

    result = runner.invoke(cli, ["init"])
    assert result.exit_code == 0
    assert "already initialized" in result.output

    result = runner.invoke(cli, ["status", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["schema_version"] == 1
    assert payload["summary"]["name"] == "demo"


def test_init_hooks_requires_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runner: CliRunner
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli, ["init", "--hooks"])
    assert result.exit_code == 2


def test_init_hooks_installs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runner: CliRunner
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    result = runner.invoke(cli, ["init", "--hooks"])
    assert result.exit_code == 0
    assert (tmp_path / ".git" / "hooks" / "pre-commit").is_file()


def test_rules_and_check(
    workspace_copy: Path, monkeypatch: pytest.MonkeyPatch, runner: CliRunner
) -> None:
    monkeypatch.chdir(workspace_copy)
    result = runner.invoke(cli, ["rules"])
    assert result.exit_code == 0
    assert (workspace_copy / "AGENTS.md").is_file()
    result = runner.invoke(cli, ["rules", "--check"])
    assert result.exit_code == 0


def test_audit_json_and_exit_code(
    workspace_copy: Path, monkeypatch: pytest.MonkeyPatch, runner: CliRunner
) -> None:
    monkeypatch.chdir(workspace_copy)
    result = runner.invoke(cli, ["audit", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["command"] == "audit"
    assert payload["status"] == "ok"

    (workspace_copy / "app" / "bad.py").write_text('MSG = "Hello world"\n', encoding="utf-8")
    result = runner.invoke(cli, ["audit", "--json"])
    assert result.exit_code == 4
    payload = json.loads(result.output)
    assert payload["status"] == "violation"


def test_gate_precommit(
    workspace_copy: Path, monkeypatch: pytest.MonkeyPatch, runner: CliRunner
) -> None:
    monkeypatch.chdir(workspace_copy)
    result = runner.invoke(cli, ["gate", "--stage", "precommit"])
    assert result.exit_code == 0


def test_gate_full_blocked_by_audit_violation(
    workspace_copy: Path, monkeypatch: pytest.MonkeyPatch, runner: CliRunner
) -> None:
    monkeypatch.chdir(workspace_copy)
    (workspace_copy / "app" / "bad.py").write_text('MSG = "Hello world"\n', encoding="utf-8")
    result = runner.invoke(cli, ["gate", "--stage", "full"])
    assert result.exit_code == 4


def test_glossary_commands(
    workspace_copy: Path, monkeypatch: pytest.MonkeyPatch, runner: CliRunner
) -> None:
    monkeypatch.chdir(workspace_copy)
    result = runner.invoke(cli, ["glossary", "lookup", "stock"])
    assert result.exit_code == 0

    result = runner.invoke(
        cli,
        ["glossary", "add-term", "--en", "item", "--ja", "品目", "--identifier", "item"],
    )
    assert result.exit_code == 0

    result = runner.invoke(
        cli,
        ["glossary", "add-message", "--key", "item.name_required", "--text", "Enter an item name."],
    )
    assert result.exit_code == 0

    result = runner.invoke(
        cli,
        ["glossary", "add-message", "--key", "item.name_required", "--text", "Duplicate."],
    )
    assert result.exit_code == 2

    result = runner.invoke(cli, ["glossary", "list", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["summary"]["terms"] == 3
    assert payload["summary"]["messages"] == 5


def test_audit_without_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runner: CliRunner
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli, ["audit"])
    assert result.exit_code == 2
