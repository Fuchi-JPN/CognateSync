"""Tests for L2 mirror generation."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from cognatesync_core.assets.ledger import load_ledger
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.assets.overrides import upsert_override
from cognatesync_core.config import load_config, write_config
from cognatesync_core.mirror.runner import AuditBlockedError, run_mirror
from cognatesync_core.translate.engine import TranslationError, TranslationResponse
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
    assert all(
        unit.translation_statuses.get("ja") in ("translated", "approved")
        for unit in ledger.units
    )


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
    assert updated.translations["ja"].text == "備品在庫一覧"
    assert updated.translation_statuses["ja"] == "approved"
    assert "備品在庫一覧" in (out / "locales" / "ja.json").read_text(encoding="utf-8")


def test_mirror_deduplicates_identical_texts(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    text = "Duplicate comment for deduplication test."
    for name in ("dup_a.py", "dup_b.py"):
        (sample_workspace / "app" / name).write_text(
            f"# {text}\n", encoding="utf-8"
        )
    out = tmp_path / "mirror"
    result = run_mirror(workspace, "ja", out_path=out, engine=fake_engine)

    matching = [call for call in fake_engine.calls if call.text == text]
    assert len(matching) == 1
    assert result.deduplicated >= 1
    for name in ("dup_a.py", "dup_b.py"):
        assert "訳 " + text in (out / "app" / name).read_text(encoding="utf-8")


def test_mirror_runs_translations_concurrently(
    sample_workspace: Path, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    config = load_config(workspace)
    config.translation.concurrency = 4
    config.translation.checkpoint_every = 5
    write_config(workspace, config)
    for index in range(8):
        (sample_workspace / "app" / f"parallel_{index}.py").write_text(
            f"# Parallel comment {index}\n", encoding="utf-8"
        )

    class SlowEngine:
        def __init__(self) -> None:
            self.lock = threading.Lock()
            self.active = 0
            self.max_active = 0
            self.calls = 0

        def config_hash(self) -> str:
            return "slow"

        def translate(self, request):
            with self.lock:
                self.active += 1
                self.max_active = max(self.max_active, self.active)
                self.calls += 1
            time.sleep(0.01)
            with self.lock:
                self.active -= 1
            return TranslationResponse("訳 " + request.text, "stop", "slow")

    engine = SlowEngine()
    result = run_mirror(
        workspace, "ja", out_path=tmp_path / "mirror", engine=engine
    )
    assert result.translated > 0
    assert engine.max_active >= 2
    assert engine.max_active <= 4


def test_mirror_retries_transient_translation_errors(
    sample_workspace: Path, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    config = load_config(workspace)
    config.translation.concurrency = 1
    config.translation.retry.max_attempts = 2
    config.translation.retry.backoff_seconds = 0
    config.translation.checkpoint_every = 100
    write_config(workspace, config)

    class FlakyEngine:
        def __init__(self) -> None:
            self.calls = 0

        def config_hash(self) -> str:
            return "flaky"

        def translate(self, request):
            self.calls += 1
            if self.calls == 1:
                raise TranslationError("temporary", retryable=True)
            return TranslationResponse("訳 " + request.text, "stop", "flaky")

    engine = FlakyEngine()
    result = run_mirror(
        workspace, "ja", out_path=tmp_path / "mirror", engine=engine
    )
    assert result.translated > 0
    assert engine.calls >= 2


def test_mirror_checkpoints_and_resumes(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    config = load_config(workspace)
    config.translation.concurrency = 1
    config.translation.checkpoint_every = 1
    config.translation.retry.max_attempts = 1
    write_config(workspace, config)

    class FailingEngine:
        def __init__(self) -> None:
            self.calls = 0

        def config_hash(self) -> str:
            return "failing"

        def translate(self, request):
            self.calls += 1
            if self.calls >= 3:
                raise TranslationError("boom", retryable=False)
            return TranslationResponse("訳 " + request.text, "stop", "failing")

    with pytest.raises(TranslationError):
        run_mirror(
            workspace,
            "ja",
            out_path=tmp_path / "mirror",
            engine=FailingEngine(),
        )

    ledger = load_ledger(workspace)
    completed = {
        unit.id
        for unit in ledger.units
        if "ja" in unit.translations
    }
    assert len(completed) >= 2

    result = run_mirror(
        workspace, "ja", out_path=tmp_path / "mirror", engine=fake_engine
    )
    assert result.reused + result.catalog_approved >= len(completed)
    assert completed.isdisjoint({call.unit_id for call in fake_engine.calls})


def test_mirror_sends_file_symbol_and_surrounding_context(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    (sample_workspace / "app" / "ctx.py").write_text(
        "def greet(name):\n"
        "    # Say hello to the user.\n"
        "    return name\n",
        encoding="utf-8",
    )
    run_mirror(workspace, "ja", out_path=tmp_path / "mirror", engine=fake_engine)
    call = next(
        call for call in fake_engine.calls if call.text == "Say hello to the user."
    )
    assert call.file == "app/ctx.py"
    assert call.symbol == "greet"
    assert call.context is not None
    assert "file: app/ctx.py" in call.context
    assert "symbol: greet" in call.context
    assert "def greet(name):" in call.context


def test_mirror_records_tm_hits(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    config = load_config(workspace)
    config.translation.tm_min_chars = 10
    write_config(workspace, config)
    text = "Reusable comment for the translation memory."
    (sample_workspace / "app" / "tm_a.py").write_text(f"# {text}\n", encoding="utf-8")
    run_mirror(workspace, "ja", out_path=tmp_path / "mirror", engine=fake_engine)

    (sample_workspace / "app" / "tm_b.py").write_text(f"# {text}\n", encoding="utf-8")
    calls_before = len(fake_engine.calls)
    result = run_mirror(
        workspace, "ja", out_path=tmp_path / "mirror", engine=fake_engine
    )
    assert result.tm_hits == 1
    assert len(fake_engine.calls) == calls_before

    ledger = load_ledger(workspace)
    tm_unit = next(
        unit for unit in ledger.units if unit.path == "app/tm_b.py"
    )
    origin = tm_unit.origins["ja"]
    assert origin.engine == "translation-memory"
    assert origin.tm_hash is not None
    assert origin.tm_source == text


def test_mirror_tm_invalidated_by_prompt_profile(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    config = load_config(workspace)
    config.translation.tm_min_chars = 10
    write_config(workspace, config)
    text = "Reusable comment for the translation memory."
    (sample_workspace / "app" / "tm_a.py").write_text(f"# {text}\n", encoding="utf-8")
    run_mirror(workspace, "ja", out_path=tmp_path / "mirror", engine=fake_engine)

    config = load_config(workspace)
    config.translation.prompt_profile = "comment"
    write_config(workspace, config)
    (sample_workspace / "app" / "tm_b.py").write_text(f"# {text}\n", encoding="utf-8")
    calls_before = len(fake_engine.calls)
    result = run_mirror(
        workspace, "ja", out_path=tmp_path / "mirror", engine=fake_engine
    )
    assert result.tm_hits == 0
    assert len(fake_engine.calls) > calls_before
