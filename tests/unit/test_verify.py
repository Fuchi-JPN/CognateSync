"""Tests for V0-V8 verification."""

from __future__ import annotations

import shutil
import socket
from pathlib import Path

import pytest
import yaml

from cognatesync_core.analysis import AnalysisCache
from cognatesync_core.assets.glossary import load_glossary, write_glossary
from cognatesync_core.assets.ledger import load_ledger, write_ledger
from cognatesync_core.ids import new_id
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.models import BrowserCheckConfig, Term
from cognatesync_core.verify import context as verify_context
from cognatesync_core.verify.runner import _page_language_errors, run_verify
from cognatesync_core.workspace import Workspace


@pytest.fixture()
def mirrored(sample_workspace: Path, fake_engine, tmp_path: Path):
    workspace = Workspace(sample_workspace)
    mirror = tmp_path / "mirror"
    run_mirror(workspace, "ja", out_path=mirror, engine=fake_engine)
    return workspace, mirror


def test_verify_predeploy_passes(mirrored) -> None:
    workspace, mirror = mirrored
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    failing = [check for check in report.checks if not check.passed]
    assert report.passed, failing
    assert [check.id for check in report.checks] == ["V0", "V1", "V2", "V3", "V4", "V5", "V6"]


def test_verify_shares_analysis_and_uses_cache(mirrored, monkeypatch) -> None:
    workspace, mirror = mirrored
    cache = AnalysisCache(workspace)
    cache.clear()

    calls: list[int] = []
    original = verify_context.rematch

    def counting_rematch(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(verify_context, "rematch", counting_rematch)

    first = run_verify(
        workspace,
        "ja",
        mirror_path=mirror,
        suite="predeploy",
        cache=cache,
    )
    assert first.passed
    assert len(calls) == 1
    first_stats = cache.stats()
    assert first_stats["extraction_misses"] > 0
    assert first_stats["structure_misses"] > 0

    calls.clear()
    second = run_verify(
        workspace,
        "ja",
        mirror_path=mirror,
        suite="predeploy",
        cache=cache,
    )
    assert second.passed
    assert len(calls) == 1
    second_stats = cache.stats()
    assert second_stats["extraction_hits"] > first_stats["extraction_hits"]
    assert second_stats["structure_hits"] > first_stats["structure_hits"]


def test_verify_no_cache_does_not_create_cache(mirrored) -> None:
    workspace, mirror = mirrored
    cache_dir = workspace.cognatesync_dir / "cache"
    if cache_dir.exists():
        shutil.rmtree(cache_dir)

    report = run_verify(
        workspace,
        "ja",
        mirror_path=mirror,
        suite="predeploy",
        use_cache=False,
    )
    assert report.passed
    assert not cache_dir.exists()


def test_glossary_change_is_reflected_with_cache(mirrored) -> None:
    workspace, mirror = mirrored
    cache = AnalysisCache(workspace)
    cache.clear()

    first = run_verify(
        workspace, "ja", mirror_path=mirror, suite="predeploy", cache=cache
    )
    assert first.passed

    glossary = load_glossary(workspace)
    glossary.terms.append(
        Term(
            id=new_id("term"),
            source={"en": "Routes"},
            target={"ja": "ルート"},
        )
    )
    write_glossary(workspace, glossary)

    second = run_verify(
        workspace, "ja", mirror_path=mirror, suite="predeploy", cache=cache
    )
    v3 = next(check for check in second.checks if check.id == "V3")
    assert not v3.passed


def test_v1_fails_when_translation_missing(mirrored) -> None:
    workspace, mirror = mirrored
    ledger = load_ledger(workspace)
    for entry in ledger.units:
        if entry.kind == "comment":
            entry.translations.pop("ja", None)
            entry.translation_statuses.pop("ja", None)
            break
    write_ledger(workspace, ledger)
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    assert not report.passed
    assert not next(check for check in report.checks if check.id == "V1").passed


def test_v2_fails_on_placeholder_change(mirrored) -> None:
    workspace, mirror = mirrored
    ledger = load_ledger(workspace)
    for entry in ledger.units:
        if entry.kind == "message" and entry.message_key == "inventory.delete_confirm":
            assert "ja" in entry.translations
            entry.translations["ja"].text = "選択した件の備品を削除します。"
            break
    write_ledger(workspace, ledger)
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    assert not report.passed
    assert not next(check for check in report.checks if check.id == "V2").passed


def test_v3_fails_on_glossary_violation(mirrored) -> None:
    workspace, mirror = mirrored
    ledger = load_ledger(workspace)
    for entry in ledger.units:
        if entry.kind == "message" and entry.message_key == "inventory.title":
            assert "ja" in entry.translations
            entry.translations["ja"].text = "機器一覧"
            break
    write_ledger(workspace, ledger)
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    assert not report.passed
    assert not next(check for check in report.checks if check.id == "V3").passed


def test_v4_fails_on_structure_change(mirrored) -> None:
    workspace, mirror = mirrored
    routes = mirror / "app" / "routes.py"
    routes.write_text(
        routes.read_text(encoding="utf-8") + "\n\ndef extra_function() -> None:\n    pass\n",
        encoding="utf-8",
    )
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    assert not report.passed
    assert not next(check for check in report.checks if check.id == "V4").passed


def test_v5_fails_when_commands_missing(mirrored) -> None:
    workspace, mirror = mirrored
    data = yaml.safe_load(workspace.config_path.read_text(encoding="utf-8"))
    data["checks"]["v5_commands"] = []
    workspace.config_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    assert not report.passed
    assert not next(check for check in report.checks if check.id == "V5").passed


def test_v6_browser_check(mirrored) -> None:
    pytest.importorskip("playwright.sync_api")
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if chrome is None:
        pytest.skip("no chrome executable available")
    workspace, mirror = mirrored
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    data = yaml.safe_load(workspace.config_path.read_text(encoding="utf-8"))
    data["checks"]["v6_browser"] = {
        "command": f"python -m flask --app app run --port {port}",
        "url": f"http://127.0.0.1:{port}/",
        "expect_text": ["備品"],
        "timeout_seconds": 30,
        "executable_path": chrome,
    }
    workspace.config_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    failing = [check for check in report.checks if not check.passed]
    assert report.passed, failing


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_v6_scenarios_check(mirrored) -> None:
    pytest.importorskip("playwright.sync_api")
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if chrome is None:
        pytest.skip("no chrome executable available")
    workspace, mirror = mirrored
    port = _free_port()
    data = yaml.safe_load(workspace.config_path.read_text(encoding="utf-8"))
    data["checks"]["v6_commands"] = []
    data["checks"]["v6_scenarios"] = [
        {
            "name": "sample-flow",
            "command": f"python -m flask --app app run --port {port}",
            "url": f"http://127.0.0.1:{port}/",
            "timeout_seconds": 30,
            "executable_path": chrome,
            "steps": [
                {
                    "action": "assert_text",
                    "selector": "h1",
                    "text": "備品在庫管理",
                },
                {"action": "assert_visible", "selector": "input"},
                {"action": "screenshot", "path": "index.png"},
            ],
            "languages": {
                "ja": {"expect_text": ["備品"], "expect_scripts": ["Han"]}
            },
        }
    ]
    workspace.config_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    failing = [check for check in report.checks if not check.passed]
    assert report.passed, failing
    screenshot = (
        workspace.cognatesync_dir / "scenarios" / "ja" / "sample-flow" / "index.png"
    )
    assert screenshot.is_file()


def test_v6_scenarios_report_failing_step(mirrored) -> None:
    pytest.importorskip("playwright.sync_api")
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if chrome is None:
        pytest.skip("no chrome executable available")
    workspace, mirror = mirrored
    port = _free_port()
    data = yaml.safe_load(workspace.config_path.read_text(encoding="utf-8"))
    data["checks"]["v6_commands"] = []
    data["checks"]["v6_scenarios"] = [
        {
            "name": "broken-flow",
            "command": f"python -m flask --app app run --port {port}",
            "url": f"http://127.0.0.1:{port}/",
            "timeout_seconds": 30,
            "executable_path": chrome,
            "steps": [
                {"action": "assert_visible", "selector": "h1"},
                {
                    "action": "click",
                    "selector": "[data-testid='missing']",
                    "timeout_seconds": 0.5,
                },
            ],
            "expect_text": ["備品"],
        }
    ]
    workspace.config_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    assert not report.passed
    v6 = next(check for check in report.checks if check.id == "V6")
    assert not v6.passed
    detail = "\n".join(v6.details)
    assert "broken-flow" in detail
    assert "failed at step 2 (click)" in detail
    screenshot = (
        workspace.cognatesync_dir
        / "scenarios"
        / "ja"
        / "broken-flow"
        / "failure-step-2.png"
    )
    assert screenshot.is_file()


def browser_config(**kwargs) -> BrowserCheckConfig:
    return BrowserCheckConfig(command="x", url="http://127.0.0.1:9/", **kwargs)


def test_v6_page_language_errors_ja() -> None:
    config = browser_config()
    assert (
        _page_language_errors(
            "<html><body>在庫を管理する</body></html>", "ja", "ja", config
        )
        == []
    )
    errors = _page_language_errors(
        "<html><body>Hello world</body></html>", "ja", "ja", config
    )
    assert any("no ja text" in error for error in errors)


def test_v6_page_language_errors_ko() -> None:
    config = browser_config()
    assert (
        _page_language_errors(
            "<html><body>재고 관리</body></html>", "ko", "ko", config
        )
        == []
    )
    errors = _page_language_errors(
        "<html><body>在庫を管理する</body></html>", "ko", "ko", config
    )
    assert any("no ko text" in error for error in errors)


def test_v6_page_language_errors_fr() -> None:
    config = browser_config()
    assert (
        _page_language_errors(
            "<html><body>Gestion des équipements</body></html>",
            "fr",
            "fr",
            config,
        )
        == []
    )
    errors = _page_language_errors(
        "<html><body>plain ascii only</body></html>", "fr", "fr", config
    )
    assert any("no fr text" in error for error in errors)


def test_v6_expect_scripts() -> None:
    config = browser_config(expect_scripts=["Hiragana", "Katakana"])
    assert (
        _page_language_errors("<html>ひらがな カタカナ</html>", "ja", "ja", config)
        == []
    )
    errors = _page_language_errors(
        "<html>ひらがなのみ</html>", "ja", "ja", config
    )
    assert any("Katakana" in error for error in errors)
    unknown = browser_config(expect_scripts=["Klingon"])
    errors = _page_language_errors("<html>text</html>", "ja", "ja", unknown)
    assert any("unknown script" in error for error in errors)


def test_v6_lang_attribute() -> None:
    config = browser_config(lang="fr")
    assert (
        _page_language_errors(
            "<html lang='fr'><body>équipements</body></html>",
            "fr",
            "fr",
            config,
        )
        == []
    )
    errors = _page_language_errors(
        "<html lang='en'><body>équipements</body></html>", "en", "fr", config
    )
    assert any("lang attribute" in error for error in errors)


def test_v6_expect_text_still_checked() -> None:
    config = browser_config(expect_text=["備品"])
    errors = _page_language_errors("<html>在庫</html>", "ja", "ja", config)
    assert any("expected text not found" in error for error in errors)
