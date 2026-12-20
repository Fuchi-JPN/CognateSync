"""Human-confirmed translation overrides (``.cognatesync/overrides/<lang>.yaml``)."""

from __future__ import annotations

import yaml

from cognatesync_core.models import OverrideEntry, OverrideFile
from cognatesync_core.workspace import Workspace


def load_overrides(workspace: Workspace, language: str, project_id: str) -> OverrideFile:
    path = workspace.overrides_path(language)
    if not path.is_file():
        return OverrideFile(project_id=project_id, language=language)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return OverrideFile.model_validate(data)


def write_overrides(workspace: Workspace, overrides: OverrideFile) -> None:
    workspace.overrides_dir.mkdir(parents=True, exist_ok=True)
    workspace.overrides_path(overrides.language).write_text(
        yaml.safe_dump(overrides.model_dump(), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


def upsert_override(
    workspace: Workspace,
    project_id: str,
    language: str,
    unit_id: str,
    text: str,
    note: str | None = None,
) -> OverrideFile:
    overrides = load_overrides(workspace, language, project_id)
    for entry in overrides.entries:
        if entry.unit_id == unit_id:
            entry.text = text
            entry.note = note
            break
    else:
        overrides.entries.append(OverrideEntry(unit_id=unit_id, text=text, note=note))
    write_overrides(workspace, overrides)
    return overrides
