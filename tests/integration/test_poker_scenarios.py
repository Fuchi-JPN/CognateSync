"""Playwright scenario test for the realistic poker app (English and Japanese)."""

from __future__ import annotations

import shutil
import socket
import sys
from pathlib import Path

import pytest

from cognatesync_core.models import (
    ScenarioConfig,
    ScenarioLanguageExpectation,
    ScenarioStep,
)
from cognatesync_core.verify.scenarios import run_scenarios

CASES = Path.home() / "src" / "cognatesync-m3-realistic" / "cases"
POKER_EN = CASES / "realistic-poker"
POKER_JA = CASES / "realistic-poker-ja-deploy"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.mark.skipif(
    not POKER_EN.is_dir() or not POKER_JA.is_dir(),
    reason="realistic-poker cases are not available",
)
def test_poker_scenarios_both_languages(tmp_path: Path) -> None:
    pytest.importorskip("playwright.sync_api")
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if chrome is None:
        pytest.skip("no chrome executable available")
    expectations = {
        "en": ScenarioLanguageExpectation(
            expect_text=["Hint"], expect_scripts=["Latin"]
        ),
        "ja": ScenarioLanguageExpectation(
            expect_text=["ヒント"], expect_scripts=["Katakana"]
        ),
    }
    expected_h1 = {"en": "Poker rules", "ja": "ポーカーのルール"}
    expected_hand = {"en": "Royal flush", "ja": "ロイヤルフラッシュ"}
    expected_hint = {
        "en": "Your win rate is about",
        "ja": "あなたの勝率は約",
    }
    for language, app_dir in (("en", POKER_EN), ("ja", POKER_JA)):
        port = _free_port()
        db_path = tmp_path / f"poker-{language}.db"
        scenario = ScenarioConfig(
            name="poker-flow",
            url=f"http://127.0.0.1:{port}/",
            command=(
                f"APP_DB={db_path} {sys.executable} -m flask --app app "
                f"run --port {port}"
            ),
            timeout_seconds=40,
            executable_path=chrome,
            steps=[
                ScenarioStep(
                    action="assert_visible",
                    selector='[data-testid="button-hint"]',
                ),
                ScenarioStep(
                    action="click", selector='[data-testid="button-hint"]'
                ),
                ScenarioStep(
                    action="wait_for", selector='[data-testid="hint"]'
                ),
                ScenarioStep(
                    action="assert_text",
                    selector='[data-testid="hint"]',
                    text_by_lang=expected_hint,
                ),
                ScenarioStep(action="screenshot", path="poker.png"),
                ScenarioStep(
                    action="click", selector='[data-testid="button-rules"]'
                ),
                ScenarioStep(
                    action="assert_text",
                    selector="h1",
                    text_by_lang=expected_h1,
                ),
                ScenarioStep(
                    action="assert_text",
                    selector="body",
                    text_by_lang=expected_hand,
                ),
                ScenarioStep(action="screenshot", path="rules.png"),
                ScenarioStep(
                    action="click", selector='[data-testid="button-back"]'
                ),
                ScenarioStep(
                    action="assert_visible",
                    selector='[data-testid="button-hint"]',
                ),
            ],
            languages={language: expectations[language]},
        )
        errors = run_scenarios(
            workspace_root=tmp_path,
            root=app_dir,
            language=language,
            scenarios=[scenario],
            label="V6(L2)",
        )
        assert errors == [], errors
        shot_dir = (
            tmp_path / ".cognatesync" / "scenarios" / language / "poker-flow"
        )
        assert (shot_dir / "poker.png").is_file()
        assert (shot_dir / "rules.png").is_file()
