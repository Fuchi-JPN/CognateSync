"""Tests for AGENTS.md generation and checking."""

from __future__ import annotations

from pathlib import Path

from cognatesync_core.assets.glossary import load_glossary, write_glossary
from cognatesync_core.rules.agents_md import (
    END_MARKER,
    START_MARKER,
    check_agents_md,
    render_block,
    write_agents_md,
)
from cognatesync_core.workspace import Workspace


def test_render_block(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    block = render_block(workspace)
    assert START_MARKER in block
    assert END_MARKER in block
    assert "stock" in block
    assert "equipment" in block
    # P4: the agent-facing rules block must not leak Japanese source/targets.
    assert "在庫" not in block
    assert "備品" not in block
    # Deterministic output (A5).
    assert block == render_block(workspace)


def test_write_and_check(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    path = write_agents_md(workspace)
    assert path.is_file()
    ok, _ = check_agents_md(workspace)
    assert ok

    content = path.read_text(encoding="utf-8")
    path.write_text("# Project notes\n\n" + content + "\nMore notes.\n", encoding="utf-8")
    ok, _ = check_agents_md(workspace)
    assert ok  # content outside the generated block is ignored
    write_agents_md(workspace)
    assert "# Project notes" in path.read_text(encoding="utf-8")

    glossary = load_glossary(workspace)
    glossary.terms[0].note = "changed"
    write_glossary(workspace, glossary)
    ok, detail = check_agents_md(workspace)
    assert not ok
    assert "out of date" in detail
