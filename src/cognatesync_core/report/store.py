"""Report storage under .cognatesync/reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from cognatesync_core.workspace import Workspace


def save_report(workspace: Workspace, name: str, payload: dict[str, Any]) -> Path:
    workspace.reports_dir.mkdir(parents=True, exist_ok=True)
    path = workspace.reports_dir / name
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def list_reports(workspace: Workspace) -> list[Path]:
    if not workspace.reports_dir.is_dir():
        return []
    return sorted(workspace.reports_dir.glob("*.json"))
