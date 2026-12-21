"""Tests for the v1 to v2 per-language ledger migration."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from click.testing import CliRunner

from cognatesync_cli.main import cli
from cognatesync_core.assets.ledger import (
    load_ledger,
    migrate_ledger_file,
)
from cognatesync_core.config import write_config
from cognatesync_core.models import Config
from cognatesync_core.workspace import Workspace

PROJECT = "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W"


def v1_ledger_data() -> dict:
    return {
        "schema_version": 1,
        "project_id": PROJECT,
        "units": [
            {
                "id": "cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8A",
                "kind": "comment",
                "path": "app/a.py",
                "structure_path": "module/comment/0",
                "source_hash": "sha256:a",
                "status": "translated",
                "current_translation": {"lang": "ja", "text": "訳A"},
                "origin": {"engine": "openai_compatible", "cache": "miss"},
            },
            {
                "id": "cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8B",
                "kind": "message",
                "path": ".cognatesync/messages/en.yaml",
                "structure_path": "message/title",
                "message_key": "title",
                "source_hash": "sha256:b",
                "status": "approved",
                "current_translation": {"lang": "ja", "text": "題名"},
                "origin": {"engine": "override", "cache": "hit"},
            },
            {
                "id": "cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8C",
                "kind": "comment",
                "path": "app/c.py",
                "source_hash": "sha256:c",
                "status": "changed",
                "current_translation": None,
                "origin": None,
            },
            {
                "id": "cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8D",
                "kind": "comment",
                "path": "app/d.py",
                "source_hash": "sha256:d",
                "status": "review-required",
                "current_translation": None,
            },
            {
                "id": "cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8E",
                "kind": "comment",
                "path": "app/e.py",
                "source_hash": "sha256:e",
                "status": "deleted",
                "current_translation": None,
            },
        ],
    }


def write_v1(workspace: Workspace) -> None:
    write_config(
        workspace, Config(project_id=PROJECT, name="migration-fixture")
    )
    workspace.units_dir.mkdir(parents=True, exist_ok=True)
    workspace.ledger_path.write_text(
        yaml.safe_dump(v1_ledger_data(), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


def test_load_ledger_auto_migrates_v1(tmp_path: Path) -> None:
    workspace = Workspace(tmp_path)
    write_v1(workspace)
    ledger = load_ledger(workspace)
    assert ledger.schema_version == 2
    by_id = {unit.id: unit for unit in ledger.units}

    translated = by_id["cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8A"]
    assert translated.status == "new"
    assert translated.translations["ja"].text == "訳A"
    assert translated.translation_statuses["ja"] == "translated"
    assert translated.origins["ja"].engine == "openai_compatible"
    assert translated.origins["ja"].cache == "miss"

    approved = by_id["cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8B"]
    assert approved.translation_statuses["ja"] == "approved"
    assert approved.origins["ja"].engine == "override"

    changed = by_id["cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8C"]
    assert changed.status == "changed"
    assert changed.translations == {}
    assert by_id["cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8D"].status == "review-required"
    assert by_id["cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8E"].status == "deleted"


def test_migrate_ledger_file_writes_backup_and_v2(tmp_path: Path) -> None:
    workspace = Workspace(tmp_path)
    write_v1(workspace)
    summary = migrate_ledger_file(workspace)
    assert summary["migrated"] is True
    assert summary["schema_version"] == 2
    assert summary["units"] == 5
    assert summary["translations"] == 2
    assert summary["backup"] == str(workspace.ledger_backup_path)

    backup = workspace.ledger_backup_path
    assert backup.is_file()
    backup_data = yaml.safe_load(backup.read_text(encoding="utf-8"))
    assert backup_data["schema_version"] == 1

    migrated_data = yaml.safe_load(
        workspace.ledger_path.read_text(encoding="utf-8")
    )
    assert migrated_data["schema_version"] == 2
    assert migrated_data["units"][0]["translations"]["ja"]["text"] == "訳A"

    again = migrate_ledger_file(workspace)
    assert again["migrated"] is False
    assert again["backup"] is None


def test_migrate_dry_run_does_not_write(tmp_path: Path) -> None:
    workspace = Workspace(tmp_path)
    write_v1(workspace)
    original = workspace.ledger_path.read_text(encoding="utf-8")
    summary = migrate_ledger_file(workspace, dry_run=True)
    assert summary["migrated"] is True
    assert workspace.ledger_path.read_text(encoding="utf-8") == original
    assert not workspace.ledger_backup_path.exists()


def test_cli_ledger_migrate(
    tmp_path: Path, monkeypatch
) -> None:
    workspace = Workspace(tmp_path)
    write_v1(workspace)
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(cli, ["ledger", "migrate", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["summary"]["migrated"] is True
    assert payload["summary"]["schema_version"] == 2
    assert workspace.ledger_backup_path.is_file()
