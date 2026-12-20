"""Tests for L2 mirror generation."""

from __future__ import annotations

from pathlib import Path

import pytest

from cognatesync_core.assets.ledger import load_ledger
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.assets.overrides import upsert_override
from cognatesync_core.mirror.runner import AuditBlockedError, run_mirror
from cognatesync_core.workspace import Workspace


def test_mirror_generates_translated_tree(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    out = tmp_path / "mirror"
    result = run_mirror(workspace, "ja", out_path=out, engine=fake_engine)
    assert result.translated > 0
    assert result.mirror_path == out
    assert (out / "locales" / "ja.json").is_file()
    assert not (out / ".cognatesync" / "config.yaml").exists()
    assert (out / ".cognatesync" / "mirror" / "units.json").is_file()

    ja_catalog = load_messages(workspace, "ja")
    assert {message.key for message in ja_catalog.messages} == {
        "inventory.title",
        "inventory.search_placeholder",
        "inventory.empty_message",
        "inventory.delete_confirm",
    }
    assert any(message.text == "備品在庫管理" for message in ja_catalog.messages)

    routes = (out / "app" / "routes.py").read_text(encoding="utf-8")
    assert "訳 Routes for the sample inventory application." in routes
    assert "訳 Render the inventory overview page." in routes

    ledger = load_ledger(workspace)
    assert ledger.units
    assert all(unit.status in ("translated", "approved") for unit in ledger.units)


def test_mirror_reuses_translations_on_rerun(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    run_mirror(workspace, "ja", out_path=tmp_path / "mirror", engine=fake_engine)
    calls_first = len(fake_engine.calls)
    result = run_mirror(workspace, "ja", out_path=tmp_path / "mirror", engine=fake_engine)
    assert result.translated == 0
    assert result.reused > 0
    assert len(fake_engine.calls) == calls_first


def test_mirror_blocked_by_audit_violation(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    (sample_workspace / "app" / "bad.py").write_text('MSG = "Hello world"\n', encoding="utf-8")
    with pytest.raises(AuditBlockedError):
        run_mirror(
            Workspace(sample_workspace),
            "ja",
            out_path=tmp_path / "mirror",
            engine=fake_engine,
        )


def test_override_applied(sample_workspace: Path, fake_engine, tmp_path: Path) -> None:
    workspace = Workspace(sample_workspace)
    out = tmp_path / "mirror"
    run_mirror(workspace, "ja", out_path=out, engine=fake_engine)
    ledger = load_ledger(workspace)
    unit = next(
        u for u in ledger.units if u.kind == "message" and u.message_key == "inventory.title"
    )
    upsert_override(workspace, ledger.project_id, "ja", unit.id, "備品在庫一覧")
    calls_before = len(fake_engine.calls)
    result = run_mirror(workspace, "ja", out_path=out, engine=fake_engine)
    assert result.overridden == 1
    assert len(fake_engine.calls) == calls_before
    updated = next(u for u in load_ledger(workspace).units if u.id == unit.id)
    assert updated.current_translation is not None
    assert updated.current_translation.text == "備品在庫一覧"
    assert updated.status == "approved"
    assert "備品在庫一覧" in (out / "locales" / "ja.json").read_text(encoding="utf-8")
