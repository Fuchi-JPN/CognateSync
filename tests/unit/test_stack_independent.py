"""Tests for stack-independent JavaScript/TypeScript scanning."""

from __future__ import annotations

from pathlib import Path

from cognatesync_core.audit.runner import run_audit
from cognatesync_core.config import write_config
from cognatesync_core.models import Config
from cognatesync_core.pipeline.units import collect_units
from cognatesync_core.verify.runner import check_v4
from cognatesync_core.workspace import Workspace

PROJECT_ID = "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W"


def make_workspace(tmp_path: Path) -> Workspace:
    root = tmp_path / "ws"
    root.mkdir()
    workspace = Workspace(root)
    write_config(
        workspace,
        Config(project_id=PROJECT_ID, name="stack-independent"),
    )
    return workspace


def test_typescript_is_scanned_in_python_flask(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    (workspace.root / "app.ts").write_text(
        "const x = 1; // Hello world\n", encoding="utf-8"
    )

    result = run_audit(workspace)
    assert result.files_scanned == 1
    assert result.unit_count == 1
    assert [unit.text for unit in collect_units(workspace)] == ["Hello world"]


def test_v4_compares_typescript_in_python_flask(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    (workspace.root / "app.ts").write_text(
        "const x = 1; // Hello world\n", encoding="utf-8"
    )
    mirror = tmp_path / "mirror"
    mirror.mkdir()
    (mirror / "app.ts").write_text(
        "const x = 1; // 訳 Hello world\n", encoding="utf-8"
    )

    result = check_v4(workspace, mirror)
    assert result.passed, result.details
