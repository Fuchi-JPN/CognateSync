"""Tests for the local verification gate and hook installer."""

from __future__ import annotations

from pathlib import Path

import pytest

from cognatesync_cli.commands.init import install_hook
from cognatesync_core.gate.runner import run_gate
from cognatesync_core.report.schemas import ExitCode
from cognatesync_core.workspace import Workspace


def test_gate_precommit_pass(sample_workspace: Path) -> None:
    outcome = run_gate(Workspace(sample_workspace), "precommit")
    assert outcome.exit_code == ExitCode.SUCCESS
    assert outcome.summary["violations"] == 0


def test_gate_precommit_violation(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "bad.py").write_text('MSG = "Hello world"\n', encoding="utf-8")
    outcome = run_gate(Workspace(sample_workspace), "precommit")
    assert outcome.exit_code == ExitCode.AUDIT_VIOLATION


def test_gate_full_blocked_by_audit_violation(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "bad.py").write_text('MSG = "Hello world"\n', encoding="utf-8")
    outcome = run_gate(Workspace(sample_workspace), "full")
    assert outcome.exit_code == ExitCode.AUDIT_VIOLATION


def test_gate_unknown_stage(sample_workspace: Path) -> None:
    with pytest.raises(ValueError):
        run_gate(Workspace(sample_workspace), "nope")


def test_install_hook(sample_workspace: Path) -> None:
    (sample_workspace / ".git").mkdir()
    hook = install_hook(Workspace(sample_workspace))
    assert hook.is_file()
    assert "cognatesync gate --stage precommit" in hook.read_text(encoding="utf-8")
