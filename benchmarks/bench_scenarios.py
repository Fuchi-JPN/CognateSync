"""Benchmark PR-13 scenario E2E on a synthetic two-screen poker app."""

from __future__ import annotations

import argparse
import json
import platform
import shlex
import shutil
import socket
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.models import (
    ScenarioConfig,
    ScenarioLanguageExpectation,
    ScenarioStep,
)
from cognatesync_core.verify.scenarios import run_scenarios

STRINGS = {
    "en": {
        "title": "Poker Practice",
        "deal": "Deal new hand",
        "status_prefix": "Your hand:",
        "rules_link": "Rules",
        "rules_title": "Poker Rules",
        "rules_hands": "Royal flush / Straight flush / Four of a kind",
        "back": "Back",
    },
    "ja": {
        "title": "ポーカー練習",
        "deal": "新しい手札を配る",
        "status_prefix": "あなたの手札:",
        "rules_link": "ルール",
        "rules_title": "ポーカーのルール",
        "rules_hands": "ロイヤルフラッシュ / ストレートフラッシュ / フォーカード",
        "back": "戻る",
    },
}


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _index_html(language: str) -> str:
    text = STRINGS[language]
    status_prefix = json.dumps(text["status_prefix"], ensure_ascii=False)
    return f"""<!doctype html>
<html lang="{language}">
<head><meta charset="utf-8"><title>{text["title"]}</title></head>
<body>
<h1>{text["title"]}</h1>
<p id="status">{text["status_prefix"]} -</p>
<button id="deal" type="button">{text["deal"]}</button>
<a id="rules-link" href="rules.html">{text["rules_link"]}</a>
<script>
// Deal five cards for the practice table.
const RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"];
const SUITS = ["S", "H", "D", "C"];
document.getElementById("deal").addEventListener("click", function () {{
  const hand = [];
  while (hand.length < 5) {{
    const card =
      RANKS[Math.floor(Math.random() * RANKS.length)] +
      SUITS[Math.floor(Math.random() * SUITS.length)];
    if (!hand.includes(card)) hand.push(card);
  }}
  document.getElementById("status").textContent =
    {status_prefix} + " " + hand.join(", ");
}});
</script>
</body>
</html>
"""


def _rules_html(language: str) -> str:
    text = STRINGS[language]
    return f"""<!doctype html>
<html lang="{language}">
<head><meta charset="utf-8"><title>{text["rules_title"]}</title></head>
<body>
<h1>{text["rules_title"]}</h1>
<ul id="hands"><li>{text["rules_hands"]}</li></ul>
<a id="back-link" href="index.html">{text["back"]}</a>
</body>
</html>
"""


def _write_app(base: Path) -> None:
    for language in ("en", "ja"):
        app_dir = base / language
        app_dir.mkdir(parents=True)
        (app_dir / "index.html").write_text(
            _index_html(language), encoding="utf-8"
        )
        (app_dir / "rules.html").write_text(
            _rules_html(language), encoding="utf-8"
        )


def _scenario(port: int) -> ScenarioConfig:
    return ScenarioConfig(
        name="poker-flow",
        command=(
            f"{shlex.quote(sys.executable)} -m http.server {port} "
            "--bind 127.0.0.1"
        ),
        url=f"http://127.0.0.1:{port}/",
        timeout_seconds=20,
        steps=[
            ScenarioStep(action="assert_visible", selector="#deal"),
            ScenarioStep(
                action="assert_text",
                selector="h1",
                text_by_lang={
                    "en": STRINGS["en"]["title"],
                    "ja": STRINGS["ja"]["title"],
                },
            ),
            ScenarioStep(action="click", selector="#deal"),
            ScenarioStep(
                action="assert_text",
                selector="#status",
                text_by_lang={
                    "en": STRINGS["en"]["status_prefix"],
                    "ja": STRINGS["ja"]["status_prefix"],
                },
            ),
            ScenarioStep(action="screenshot", path="index.png"),
            ScenarioStep(action="click", selector="#rules-link"),
            ScenarioStep(
                action="assert_text",
                selector="h1",
                text_by_lang={
                    "en": STRINGS["en"]["rules_title"],
                    "ja": STRINGS["ja"]["rules_title"],
                },
            ),
            ScenarioStep(
                action="assert_text",
                selector="#hands",
                text_by_lang={
                    "en": "Royal flush",
                    "ja": "ロイヤルフラッシュ",
                },
            ),
            ScenarioStep(action="screenshot", path="rules.png"),
            ScenarioStep(action="click", selector="#back-link"),
            ScenarioStep(action="assert_visible", selector="#deal"),
        ],
        languages={
            "en": ScenarioLanguageExpectation(
                expect_text=[STRINGS["en"]["title"]],
                expect_scripts=["Latin"],
                lang="en",
            ),
            "ja": ScenarioLanguageExpectation(
                expect_text=[STRINGS["ja"]["title"]],
                expect_scripts=["Katakana"],
                lang="ja",
            ),
        },
    )


def run_language(
    workspace_root: Path, app_base: Path, language: str
) -> dict[str, object]:
    port = _free_port()
    executable_path = shutil.which("google-chrome") or shutil.which("chromium")
    started = time.perf_counter()
    errors = run_scenarios(
        workspace_root=workspace_root,
        root=app_base / language,
        language=language,
        scenarios=[_scenario(port)],
        fallback_executable_path=executable_path,
        label="benchmark",
    )
    seconds = time.perf_counter() - started
    screenshot_dir = (
        workspace_root
        / ".cognatesync"
        / "scenarios"
        / language
        / "poker-flow"
    )
    screenshots = (
        sorted(path.name for path in screenshot_dir.glob("*.png"))
        if screenshot_dir.is_dir()
        else []
    )
    return {
        "passed": not errors,
        "seconds": round(seconds, 4),
        "screenshots": len(screenshots),
        "screenshot_files": screenshots,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="cognatesync-scenarios-") as temp:
        base = Path(temp)
        app_base = base / "app"
        _write_app(app_base)
        workspace_root = base / "screens"
        results = {
            language: run_language(workspace_root, app_base, language)
            for language in ("en", "ja")
        }

    total_seconds = sum(float(item["seconds"]) for item in results.values())
    total_screenshots = sum(int(item["screenshots"]) for item in results.values())
    both_success = all(bool(item["passed"]) for item in results.values())
    two_screens_each = all(int(item["screenshots"]) >= 2 for item in results.values())
    payload = {
        "benchmark": "pr-13-scenario-e2e",
        "dataset": "synthetic-two-screen-poker",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "parameters": {
            "languages": ["en", "ja"],
            "screens": 2,
            "steps": 11,
            "timeout_seconds": 20,
        },
        "results": {
            **results,
            "total_seconds": round(total_seconds, 4),
            "total_screenshots": total_screenshots,
        },
        "acceptance": {
            "both_languages_success": both_success,
            "two_or_more_screens": two_screens_each,
            "met": both_success and two_screens_each,
        },
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
