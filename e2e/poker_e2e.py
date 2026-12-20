"""Playwright E2E for the CognateSync poker case (L1 English and L3 Japanese)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from markupsafe import escape
from playwright.sync_api import sync_playwright

CASE_ID = "realistic-poker"
PORTS = {"en": 5296, "ja": 5297}


def wait_for(url: str, timeout: float = 60.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status < 500:
                    return True
        except Exception:  # noqa: BLE001 - poll until timeout
            time.sleep(0.3)
    return False


def start_server(app_dir: Path, port: int, db_path: Path, lang: str) -> subprocess.Popen:
    env = os.environ.copy()
    env["COGNATESYNC_LANG"] = lang
    env["APP_DB"] = str(db_path)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "flask",
            "--app",
            "app",
            "run",
            "--no-reload",
            "--port",
            str(port),
        ],
        cwd=str(app_dir),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if not wait_for(f"http://127.0.0.1:{port}/"):
        process.kill()
        raise RuntimeError("server did not start")
    return process


def load_messages(app_dir: Path, lang: str) -> dict[str, str]:
    data = json.loads((app_dir / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
    return {item["key"]: item["text"] for item in data["messages"]}


def esc_text(value: str) -> str:
    return str(escape(value))


def run_poker(page, base: str, app_dir: Path, lang: str) -> dict:
    msgs = load_messages(app_dir, lang)
    m001 = msgs["spec.message.m001"]
    if lang == "ja":
        assert any("\u3040" <= ch <= "\u30ff" for ch in m001), m001
    else:
        assert all(ord(ch) < 128 for ch in m001), m001

    page.goto(base, wait_until="networkidle")
    state = page.request.get(f"{base}api/state").json()
    assert state["stacks"] == [1450, 1400], state
    assert state["pot"] == 150, state
    assert state["board"] == [], state
    assert state["hand_no"] == 1, state
    assert state["button"] == 0, state
    assert state["actor"] == 0, state
    assert state["phase"] == "preflop", state
    assert len(state["holes"][0]) == 2, state
    assert m001 in page.locator('[data-testid="message"]').inner_text()
    assert page.locator('[data-testid="hole-player"] .card').count() == 2
    assert page.locator('[data-testid="board"] .card').count() == 0

    # Hint: equity + recommended action.
    page.click('[data-testid="button-hint"]')
    page.wait_for_load_state("networkidle")
    hint_text = page.locator('[data-testid="hint"]').inner_text()
    assert msgs["spec.message.m014"].split("{percent}")[0] in hint_text, hint_text
    assert msgs["spec.message.m015"].split("{action}")[0] in hint_text, hint_text
    state = page.request.get(f"{base}api/state").json()
    assert state["hint"] is not None, state
    assert state["legal_actions"], state

    # Raise to the minimum legal amount.
    min_raise = state["min_raise_to"]
    page.fill('[data-testid="raise-amount"]', str(min_raise))
    page.click('[data-testid="button-raise"]')
    page.wait_for_load_state("networkidle")
    raised = page.request.get(f"{base}api/state").json()
    assert raised["pot"] > state["pot"] or raised["hand_over"], (state, raised)

    # Play the hand to completion using check/call.
    for _ in range(80):
        current = page.request.get(f"{base}api/state").json()
        if current["hand_over"] or current["match_over"]:
            break
        assert current["actor"] == 0, current
        if current["phase"] == "flop":
            assert len(current["board"]) == 3, current
        elif current["phase"] == "turn":
            assert len(current["board"]) == 4, current
        elif current["phase"] == "river":
            assert len(current["board"]) == 5, current
        if current["to_call"] > 0:
            page.click('[data-testid="button-call"]')
        else:
            page.click('[data-testid="button-check"]')
        page.wait_for_load_state("networkidle")
    final = page.request.get(f"{base}api/state").json()
    assert final["hand_over"] or final["match_over"], final
    result_texts = (
        msgs["spec.message.m009"],
        msgs["spec.message.m010"],
        msgs["spec.message.m011"],
    )
    assert final["message"] in result_texts, final["message"]
    message_text = page.locator('[data-testid="message"]').inner_text()
    assert any(text in message_text for text in result_texts), message_text

    # Next hand: button alternates and cards are dealt. If the first hand ended
    # the match, skip to a fresh match and test folding there.
    did_fold = False
    if not final["match_over"]:
        prev_stacks = final["stacks"]
        page.click('[data-testid="button-next"]')
        page.wait_for_load_state("networkidle")
        next_state = page.request.get(f"{base}api/state").json()
        assert next_state["hand_no"] == final["hand_no"] + 1, next_state
        assert next_state["button"] == 1 - final["button"], next_state
        assert len(next_state["holes"][0]) == 2, next_state
        for _ in range(2):
            if not next_state["hand_over"]:
                break
            prev_stacks = next_state["stacks"]
            page.click('[data-testid="button-next"]')
            page.wait_for_load_state("networkidle")
            next_state = page.request.get(f"{base}api/state").json()
        assert next_state["actor"] == 0, next_state
        page.click('[data-testid="button-fold"]')
        page.wait_for_load_state("networkidle")
        folded = page.request.get(f"{base}api/state").json()
        assert folded["hand_over"], folded
        assert folded["message"] == msgs["spec.message.m010"], folded["message"]
        assert folded["stacks"][0] < prev_stacks[0], (prev_stacks, folded)
        did_fold = True

    # New game: reset state, easy difficulty.
    page.select_option('[data-testid="difficulty"]', "easy")
    page.click('[data-testid="button-new"]')
    page.wait_for_load_state("networkidle")
    fresh = page.request.get(f"{base}api/state").json()
    assert fresh["hand_no"] == 1, fresh
    assert fresh["difficulty"] == "easy", fresh
    assert fresh["stacks"] == [1450, 1400], fresh
    assert fresh["pot"] == 150, fresh
    assert fresh["button"] == 0, fresh
    assert fresh["actor"] == 0, fresh

    if not did_fold:
        page.click('[data-testid="button-fold"]')
        page.wait_for_load_state("networkidle")
        folded = page.request.get(f"{base}api/state").json()
        assert folded["hand_over"], folded
        assert folded["message"] == msgs["spec.message.m010"], folded["message"]
        assert folded["stacks"][0] < 1500, folded
        page.select_option('[data-testid="difficulty"]', "easy")
        page.click('[data-testid="button-new"]')
        page.wait_for_load_state("networkidle")

    # All-in: the CPU must call or fold, ending the hand.
    page.click('[data-testid="button-allin"]')
    page.wait_for_load_state("networkidle")
    allin = page.request.get(f"{base}api/state").json()
    assert allin["hand_over"] or allin["match_over"], allin
    assert allin["message"] in result_texts, allin["message"]

    # Rules page: all ten hand names are rendered in the active language.
    page.goto(f"{base}rules", wait_until="networkidle")
    html = page.content()
    for index in range(1, 11):
        key = f"rules.hand_{index}_name"
        assert key in msgs, key
        assert esc_text(msgs[key]) in html, key

    return {"language": lang, "passed": True}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases-root",
        default=str(Path.home() / "src" / "cognatesync-m3-realistic" / "cases"),
    )
    parser.add_argument("--chrome", default="/usr/bin/google-chrome")
    parser.add_argument("--out", default=str(Path("docs/m3/results_realistic/poker_e2e.json")))
    args = parser.parse_args()
    cases_root = Path(args.cases_root)
    deployments = [
        ("en", cases_root / CASE_ID),
        ("ja", cases_root / f"{CASE_ID}-ja-deploy"),
    ]
    results = []
    for lang, app_dir in deployments:
        db_path = cases_root / f"{CASE_ID}-{lang}-e2e.db"
        if db_path.exists():
            db_path.unlink()
        process = None
        try:
            process = start_server(app_dir, PORTS[lang], db_path, lang)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, executable_path=args.chrome)
                try:
                    page = browser.new_page()
                    page.set_default_timeout(60000)
                    result = run_poker(page, f"http://127.0.0.1:{PORTS[lang]}/", app_dir, lang)
                finally:
                    browser.close()
            results.append({"case_id": CASE_ID, "language": lang, **result})
        except Exception as exc:  # noqa: BLE001 - report and continue
            results.append(
                {
                    "case_id": CASE_ID,
                    "language": lang,
                    "passed": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
        finally:
            if process is not None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"cases": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    for item in results:
        print(json.dumps(item, ensure_ascii=False))
    return 0 if all(item["passed"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
