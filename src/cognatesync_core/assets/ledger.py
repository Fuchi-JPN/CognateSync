"""Translation unit ledger load/save, migration, and hashing."""

from __future__ import annotations

import hashlib
import os
from typing import Any

import yaml

from cognatesync_core.config import canonical_json
from cognatesync_core.models import Ledger
from cognatesync_core.workspace import Workspace

LEDGER_SCHEMA_VERSION = 2


def migrate_ledger_data(data: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Migrate a raw ledger mapping to the current schema.

    v1 stored one ``current_translation`` (with a unit-level status/origin)
    per unit. v2 stores per-language ``translations``, ``translation_statuses``,
    and ``origins``. Returns ``(migrated_data, changed)``.
    """
    if not isinstance(data, dict):
        raise ValueError("ledger must be a mapping")
    version = int(data.get("schema_version", 1) or 1)
    if version >= LEDGER_SCHEMA_VERSION:
        return data, False
    if version != 1:
        raise ValueError(f"unsupported ledger schema_version: {version}")
    units: list[dict[str, Any]] = []
    for raw in data.get("units") or []:
        unit = dict(raw)
        status = str(unit.pop("status", "new"))
        current = unit.pop("current_translation", None)
        origin = unit.pop("origin", None)
        translations: dict[str, Any] = {}
        translation_statuses: dict[str, str] = {}
        origins: dict[str, Any] = {}
        if status in ("changed", "deleted", "review-required"):
            source_status = status
        else:
            source_status = "new"
            if current and current.get("lang"):
                lang = current["lang"]
                translations[lang] = current
                translation_statuses[lang] = (
                    status if status in ("translated", "approved") else "translated"
                )
                if origin:
                    origins[lang] = origin
        unit["status"] = source_status
        unit["translations"] = translations
        unit["translation_statuses"] = translation_statuses
        unit["origins"] = origins
        units.append(unit)
    migrated = {
        "schema_version": LEDGER_SCHEMA_VERSION,
        "project_id": data.get("project_id"),
        "units": units,
    }
    return migrated, True


def load_ledger(workspace: Workspace) -> Ledger:
    with workspace.ledger_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    migrated, _changed = migrate_ledger_data(data)
    return Ledger.model_validate(migrated)


def load_ledger_or_empty(workspace: Workspace, project_id: str) -> Ledger:
    if not workspace.ledger_path.is_file():
        return Ledger(project_id=project_id)
    return load_ledger(workspace)


def migrate_ledger_file(
    workspace: Workspace, *, dry_run: bool = False
) -> dict[str, Any]:
    """Persistently migrate ``ledger.yaml`` to the current schema.

    A v1 backup is written next to the ledger before the rewrite, so the
    migration can be rolled back by restoring ``ledger.v1.bak.yaml``.
    """
    with workspace.ledger_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    migrated, changed = migrate_ledger_data(data)
    ledger = Ledger.model_validate(migrated)
    translations = sum(len(unit.translations) for unit in ledger.units)
    summary: dict[str, Any] = {
        "schema_version": ledger.schema_version,
        "migrated": changed,
        "units": len(ledger.units),
        "translations": translations,
        "backup": None,
    }
    if not changed or dry_run:
        return summary
    backup = workspace.ledger_backup_path
    if not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_text(
            yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
    write_ledger(workspace, ledger)
    summary["backup"] = str(backup)
    return summary


def write_ledger(workspace: Workspace, ledger: Ledger) -> None:
    workspace.units_dir.mkdir(parents=True, exist_ok=True)
    temporary = workspace.ledger_path.with_suffix(
        workspace.ledger_path.suffix + f".{os.getpid()}.tmp"
    )
    with temporary.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(ledger.model_dump(), handle, sort_keys=False, allow_unicode=True)
    os.replace(temporary, workspace.ledger_path)


def ledger_hash(ledger: Ledger) -> str:
    return hashlib.sha256(
        canonical_json(ledger.model_dump(mode="json")).encode("utf-8")
    ).hexdigest()
