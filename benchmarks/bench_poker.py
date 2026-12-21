"""Benchmark PR-09 inline script support on a single-HTML poker game (DS-07)."""

from __future__ import annotations

import argparse
import json
import platform
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.assets.glossary import write_glossary
from cognatesync_core.assets.messages import write_messages
from cognatesync_core.audit.runner import run_audit
from cognatesync_core.config import write_config
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.models import (
    Config,
    Glossary,
    MessageCatalog,
    MessageEntry,
)
from cognatesync_core.translate.engine import TranslationResponse
from cognatesync_core.verify.runner import check_v4
from cognatesync_core.workspace import Workspace

PROJECT_ID = "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8Y"

MESSAGES = [
    MessageEntry(key="poker.title", text="Five-Card Draw Poker"),
    MessageEntry(
        key="poker.subtitle", text="Deal a hand and see what you get."
    ),
    MessageEntry(key="poker.deal", text="Deal new hand"),
]

POKER_HTML = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>{{ t("poker.title") }}</title>
</head>
<body>
<h1>{{ t("poker.title") }}</h1>
<p>{{ t("poker.subtitle") }}</p>
<button id="deal">{{ t("poker.deal") }}</button>
<p id="status"></p>
<style>
body { font-family: sans-serif; margin: 2rem; }
.card { border: 1px solid #333; border-radius: 6px; padding: 0.5rem 1rem; }
</style>
<script>
// Simple five-card draw poker for a single player.
const RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"];
const SUITS = ["S", "H", "D", "C"];

/** Deal five random cards to the player. */
function dealHand() {
  const hand = [];
  while (hand.length < 5) {
    const card = RANKS[randomRank()] + SUITS[randomSuit()];
    if (!hand.includes(card)) {
      hand.push(card);
    }
  }
  return hand;
}

function randomRank() {
  return Math.floor(Math.random() * RANKS.length);
}

function randomSuit() {
  return Math.floor(Math.random() * SUITS.length);
}

function describeHand(hand) {
  const ranks = hand.map(function (card) { return card.slice(0, -1); });
  const counts = {};
  for (const rank of ranks) {
    counts[rank] = (counts[rank] || 0) + 1;
  }
  const values = Object.values(counts);
  if (values.includes(4)) {
    return "Four of a kind!";
  }
  if (values.includes(3) && values.includes(2)) {
    return "Full house!";
  }
  if (values.includes(3)) {
    return "Three of a kind!";
  }
  if (values.filter(function (v) { return v === 2; }).length === 2) {
    return "Two pairs!";
  }
  if (values.includes(2)) {
    return "One pair!";
  }
  return "No pairs this time.";
}

function render() {
  const hand = dealHand();
  const status = document.getElementById("status");
  status.textContent = "Your hand: " + hand.join(", ") + " - " + describeHand(hand);
}

document.getElementById("deal").addEventListener("click", render);
</script>
</body>
</html>
"""

UI_STRINGS = [
    "Four of a kind!",
    "Full house!",
    "Three of a kind!",
    "Two pairs!",
    "One pair!",
    "No pairs this time.",
    "Your hand: ",
]


class FakeEngine:
    def config_hash(self) -> str:
        return "fake-engine-config-hash"

    def translate(self, request):
        return TranslationResponse("訳: " + request.text, "stop", "fake-model")


def build_workspace(root: Path) -> Workspace:
    workspace = Workspace(root)
    write_config(workspace, Config(project_id=PROJECT_ID, name="poker"))
    write_glossary(workspace, Glossary(project_id=PROJECT_ID, terms=[]))
    write_messages(
        workspace,
        MessageCatalog(
            project_id=PROJECT_ID, language="en", messages=MESSAGES
        ),
    )
    (root / "index.html").write_text(POKER_HTML, encoding="utf-8")
    return workspace


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="cognatesync-poker-") as temp:
        root = Path(temp) / "poker"
        root.mkdir()
        workspace = build_workspace(root)

        started = time.perf_counter()
        audit = run_audit(workspace, use_cache=False)
        audit_seconds = time.perf_counter() - started

        mirror = Path(temp) / "poker-ja-mirror"
        started = time.perf_counter()
        mirror_result = run_mirror(
            workspace, "ja", out_path=mirror, engine=FakeEngine(), use_cache=False
        )
        mirror_seconds = time.perf_counter() - started

        v4 = check_v4(workspace, mirror)
        mirror_html = (mirror / "index.html").read_text(encoding="utf-8")
        translated_ui_strings = sum(
            1
            for text in UI_STRINGS
            if "訳: " + text in mirror_html
        )

    payload = {
        "benchmark": "pr-09-inline-script-jsx",
        "dataset": "ds-07-single-html-poker",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "results": {
            "audit_seconds": round(audit_seconds, 4),
            "audit_units": audit.unit_count,
            "audit_violations": len(audit.violations),
            "inline_script_unsupported": sum(
                1
                for entry in audit.unsupported
                if entry.kind == "inline-script"
            ),
            "unsupported": len(audit.unsupported),
            "mirror_seconds": round(mirror_seconds, 4),
            "mirror_translated": mirror_result.translated,
            "v4_pass": v4.passed,
            "ui_strings_total": len(UI_STRINGS),
            "ui_strings_translated": translated_ui_strings,
        },
        "acceptance": {
            "no_inline_script_unsupported": len(audit.unsupported) == 0,
            "audit_pass": not audit.violations and not audit.unsupported,
            "mirror_success": mirror_result.translated > 0,
            "v4_pass": v4.passed,
            "ui_strings_translated": translated_ui_strings == len(UI_STRINGS),
            "met": (
                len(audit.unsupported) == 0
                and not audit.violations
                and mirror_result.translated > 0
                and v4.passed
                and translated_ui_strings == len(UI_STRINGS)
            ),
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
