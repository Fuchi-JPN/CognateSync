"""Playwright E2E tests for the realistic-complexity M3 trial.

Runs against the L3 (Japanese deployment) directories produced by
`experiments/realistic_run.py`.

Usage:
  python e2e/realistic_e2e.py --cases-root ~/src/cognatesync-m3-realistic/cases \
      --out docs/m3/results_realistic/e2e_summary.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

from markupsafe import escape
from playwright.sync_api import sync_playwright

CASES = [
    "realistic-othello",
    "realistic-sudoku",
    "realistic-budget",
    "realistic-flashcards",
    "realistic-mealplanner",
]
PORTS = {
    "realistic-othello": 5191,
    "realistic-sudoku": 5192,
    "realistic-budget": 5193,
    "realistic-flashcards": 5194,
    "realistic-mealplanner": 5195,
}


def wait_for(url: str, timeout: float = 40.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status < 500:
                    return True
        except Exception:  # noqa: BLE001 - poll until timeout
            time.sleep(0.3)
    return False


def start_server(deploy: Path, port: int, db_path: Path) -> subprocess.Popen:
    env = os.environ.copy()
    env["COGNATESYNC_LANG"] = "ja"
    env["APP_DB"] = str(db_path)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    process = subprocess.Popen(
        [sys.executable, "-m", "flask", "--app", "app", "run", "--port", str(port)],
        cwd=str(deploy),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if not wait_for(f"http://127.0.0.1:{port}/"):
        process.kill()
        raise RuntimeError("server did not start")
    return process


def load_messages(deploy: Path) -> dict[str, str]:
    data = json.loads((deploy / "locales" / "ja.json").read_text(encoding="utf-8"))
    return {item["key"]: item["text"] for item in data["messages"]}


def submit_form_with(page, selector: str) -> None:
    form = page.locator("form").filter(has=page.locator(selector)).first
    form.locator('button[type="submit"]').first.click()
    page.wait_for_load_state("networkidle")


def test_othello(page, base: str, deploy: Path) -> None:
    msgs = load_messages(deploy)
    page.goto(base, wait_until="networkidle")
    page.select_option('[data-testid="difficulty"]', "easy")
    page.click('[data-testid="button-new"]')
    page.wait_for_load_state("networkidle")
    state = page.request.get(f"{base}api/state").json()
    assert state["status"] == "playing", state
    assert state["turn"] == "black", state
    assert len(state["legal_moves"]) == 4, state

    page.click('[data-testid="button-hint"]')
    page.wait_for_load_state("networkidle")
    state = page.request.get(f"{base}api/state").json()
    hint = state["hint"]
    assert hint in state["legal_moves"], (hint, state["legal_moves"])
    assert page.locator(f'[data-testid="cell-{hint[0]}-{hint[1]}"][data-hint="1"]').count() == 1

    row, col = state["legal_moves"][0]
    page.click(f'[data-testid="cell-{row}-{col}"]')
    page.wait_for_load_state("networkidle")
    after = page.request.get(f"{base}api/state").json()
    assert after["board"] != state["board"]

    occupied = next((r, c) for r in range(8) for c in range(8) if after["board"][r][c] != 0)
    page.click(f'[data-testid="cell-{occupied[0]}-{occupied[1]}"]')
    page.wait_for_load_state("networkidle")
    rejected = page.request.get(f"{base}api/state").json()
    assert rejected["board"] == after["board"]
    assert str(escape(msgs["spec.message.m002"])) in page.content()

    page.click('[data-testid="button-undo"]')
    page.wait_for_load_state("networkidle")
    undone = page.request.get(f"{base}api/state").json()
    assert undone["board"] == state["board"]
    assert str(escape(msgs["spec.message.m009"])) in page.content()

    for _ in range(80):
        current = page.request.get(f"{base}api/state").json()
        if current["status"] != "playing":
            break
        moves = current["legal_moves"]
        if not moves:
            break
        rr, cc = moves[0]
        page.click(f'[data-testid="cell-{rr}-{cc}"]')
        page.wait_for_load_state("networkidle")
    final = page.request.get(f"{base}api/state").json()
    assert final["status"] != "playing", final
    content = page.content()
    assert any(
        msgs[key] in content
        for key in ("spec.message.m005", "spec.message.m006", "spec.message.m007")
    )


def test_sudoku(page, base: str, deploy: Path) -> None:
    msgs = load_messages(deploy)
    page.goto(base, wait_until="networkidle")
    page.select_option('[data-testid="difficulty"]', "easy")
    page.click('[data-testid="button-new"]')
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m001"])) in page.content()

    state = page.request.get(f"{base}api/state").json()
    solution = state["solution"]
    givens = state["givens"]
    empties = [i for i in range(81) if not givens[i]]
    assert empties

    idx = empties[0]
    page.fill(f'[data-testid="cell-{idx}"]', str(solution[idx]))
    page.press(f'[data-testid="cell-{idx}"]', "Enter")
    page.wait_for_load_state("networkidle")

    page.click('[data-testid="button-check"]')
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m004"])) in page.content()

    page.click('[data-testid="button-hint"]')
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m006"])) in page.content()
    state = page.request.get(f"{base}api/state").json()
    assert sum(1 for i in range(81) if state["values"][i] == 0) < len(empties)

    page.click('[data-testid="button-candidates"]')
    page.wait_for_load_state("networkidle")
    state = page.request.get(f"{base}api/state").json()
    assert any(state["candidates"][i] for i in range(81) if state["values"][i] == 0)

    page.click('[data-testid="button-reset"]')
    page.wait_for_load_state("networkidle")
    state = page.request.get(f"{base}api/state").json()
    assert all(state["values"][i] == state["puzzle"][i] for i in range(81))
    assert str(escape(msgs["spec.message.m008"])) in page.content()

    empties = [i for i in range(81) if not state["givens"][i]]
    wrong_idx = empties[0]
    for i in empties:
        value = solution[i] if i != wrong_idx else (solution[i] % 9) + 1
        page.request.post(f"{base}cell/{i}", form={"value": str(value)})
    page.goto(base, wait_until="networkidle")
    page.click('[data-testid="button-check"]')
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m005"])) in page.content()

    page.request.post(f"{base}cell/{wrong_idx}", form={"value": str(solution[wrong_idx])})
    page.goto(base, wait_until="networkidle")
    page.click('[data-testid="button-check"]')
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m003"])) in page.content()
    final = page.request.get(f"{base}api/state").json()
    assert final["status"] == "completed"


def test_budget(page, base: str, deploy: Path) -> None:
    msgs = load_messages(deploy)
    today = date.today()
    month = today.strftime("%Y-%m")
    day = today.isoformat()

    page.goto(f"{base}transactions/new", wait_until="networkidle")
    page.fill('[name="date"]', day)
    page.select_option('[name="category"]', "food")
    page.fill('[name="amount"]', "500")
    page.select_option('[name="kind"]', "expense")
    page.fill('[name="note"]', "sample")
    submit_form_with(page, '[name="amount"]')
    assert str(escape(msgs["spec.message.m001"])) in page.content()

    page.goto(base, wait_until="networkidle")
    assert "500" in page.locator('[data-testid="summary-expense"]').inner_text()

    page.goto(f"{base}budgets", wait_until="networkidle")
    if page.locator('[name="month"]').count():
        page.fill('[name="month"]', month)
    page.select_option('[name="category"]', "food")
    page.fill('[name="amount"]', "300")
    submit_form_with(page, '[name="amount"]')
    assert str(escape(msgs["spec.message.m007"])) in page.content()

    page.goto(base, wait_until="networkidle")
    assert page.locator('[data-testid="budget-warning"]').count() >= 1

    export = page.request.get(f"{base}export.csv")
    assert export.status == 200
    text = export.text()
    assert "date,category,amount,kind,note" in text
    assert "500" in text

    csv_data = (
        "date,category,amount,kind,note\n"
        f"{day},food,100,expense,imported\n"
        f"{day},food,200,expense,imported\n"
    )
    page.goto(f"{base}transactions", wait_until="networkidle")
    page.set_input_files(
        '[data-testid="import-file"]',
        {"name": "import.csv", "mimeType": "text/csv", "buffer": csv_data.encode("utf-8")},
    )
    submit_form_with(page, '[data-testid="import-file"]')
    assert str(escape(msgs["spec.message.m010"])) in page.content()
    page.goto(f"{base}transactions", wait_until="networkidle")
    assert "imported" in page.content()

    bad = f"date,category,amount,kind,note\n{day},food,abc,expense,bad\n"
    page.goto(f"{base}transactions", wait_until="networkidle")
    page.set_input_files(
        '[data-testid="import-file"]',
        {"name": "bad.csv", "mimeType": "text/csv", "buffer": bad.encode("utf-8")},
    )
    submit_form_with(page, '[data-testid="import-file"]')
    assert str(escape(msgs["spec.message.m011"])) in page.content()
    rows = page.locator('[data-testid="transaction-row"]').all_inner_texts()
    assert all("bad" not in row for row in rows)

    page.goto(f"{base}transactions/new", wait_until="networkidle")
    page.fill('[name="date"]', day)
    page.select_option('[name="category"]', "food")
    page.fill('[name="amount"]', "0")
    page.select_option('[name="kind"]', "expense")
    submit_form_with(page, '[name="amount"]')
    assert str(escape(msgs["spec.message.m004"])) in page.content()

    page.request.post(f"{base}transactions/1/delete")
    page.goto(f"{base}transactions", wait_until="networkidle")
    rows = page.locator('[data-testid="transaction-row"]').all_inner_texts()
    assert all("500" not in row for row in rows)


def test_flashcards(page, base: str, deploy: Path) -> None:
    msgs = load_messages(deploy)
    page.goto(base, wait_until="networkidle")
    page.fill('[data-testid="deck-name"]', "sample-deck")
    page.press('[data-testid="deck-name"]', "Enter")
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m001"])) in page.content()

    page.goto(f"{base}decks/1", wait_until="networkidle")
    page.fill('[data-testid="card-front"]', "sample-front")
    page.fill('[data-testid="card-back"]', "sample-back")
    page.press('[data-testid="card-front"]', "Enter")
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m002"])) in page.content()
    assert "sample-front" in page.content()

    page.goto(f"{base}decks/1/review", wait_until="networkidle")
    assert "sample-front" in page.locator('[data-testid="review-front"]').inner_text()
    page.click('[data-testid="show-answer"]')
    page.wait_for_load_state("networkidle")
    assert "sample-back" in page.locator('[data-testid="review-back"]').inner_text()
    page.click('[data-testid="grade-good"]')
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m006"])) in page.content()

    page.goto(f"{base}decks/1", wait_until="networkidle")
    assert "1" in page.locator('[data-testid="stat-total"]').inner_text()
    assert "1" in page.locator('[data-testid="stat-reviews"]').inner_text()

    page.goto(base, wait_until="networkidle")
    page.fill('[data-testid="deck-name"]', "")
    page.press('[data-testid="deck-name"]', "Enter")
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m005"])) in page.content()


def test_mealplanner(page, base: str, deploy: Path) -> None:
    msgs = load_messages(deploy)
    today = date.today().isoformat()

    page.goto(f"{base}recipes/new", wait_until="networkidle")
    page.fill('[data-testid="recipe-name"]', "recipe-a")
    page.fill('[data-testid="recipe-ingredients"]', "tomato, 2, pcs\nonion, 1, pcs")
    page.press('[data-testid="recipe-name"]', "Enter")
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m001"])) in page.content()

    page.goto(f"{base}recipes/new", wait_until="networkidle")
    page.fill('[data-testid="recipe-name"]', "recipe-b")
    page.fill('[data-testid="recipe-ingredients"]', "tomato, 3, pcs")
    page.press('[data-testid="recipe-name"]', "Enter")
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m001"])) in page.content()

    page.goto(f"{base}plan", wait_until="networkidle")
    page.select_option(f'[data-testid="plan-{today}-lunch"]', "1")
    page.click(f'[data-testid="plan-save-{today}-lunch"]')
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m003"])) in page.content()
    page.select_option(f'[data-testid="plan-{today}-dinner"]', "2")
    page.click(f'[data-testid="plan-save-{today}-dinner"]')
    page.wait_for_load_state("networkidle")

    page.goto(f"{base}shopping", wait_until="networkidle")
    assert str(escape(msgs["spec.message.m004"])) in page.content()
    rows = page.locator('[data-testid="shopping-row"]').all_inner_texts()
    tomato = next((row for row in rows if "tomato" in row), None)
    assert tomato is not None, rows
    assert "5" in tomato, tomato

    page.goto(f"{base}?q=recipe-a", wait_until="networkidle")
    assert "recipe-a" in page.content()
    assert "recipe-b" not in page.content()

    page.goto(f"{base}recipes/new", wait_until="networkidle")
    page.fill('[data-testid="recipe-name"]', "")
    page.press('[data-testid="recipe-name"]', "Enter")
    page.wait_for_load_state("networkidle")
    assert str(escape(msgs["spec.message.m005"])) in page.content()

    page.goto(f"{base}recipes/1", wait_until="networkidle")
    page.click('[data-testid="delete-recipe"]')
    page.wait_for_load_state("networkidle")
    page.goto(f"{base}shopping", wait_until="networkidle")
    rows = page.locator('[data-testid="shopping-row"]').all_inner_texts()
    tomato = next((row for row in rows if "tomato" in row), None)
    assert tomato is not None and "5" not in tomato, rows


TESTS = {
    "realistic-othello": test_othello,
    "realistic-sudoku": test_sudoku,
    "realistic-budget": test_budget,
    "realistic-flashcards": test_flashcards,
    "realistic-mealplanner": test_mealplanner,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases-root",
        default=str(Path.home() / "src" / "cognatesync-m3-realistic" / "cases"),
    )
    parser.add_argument("--chrome", default="/usr/bin/google-chrome")
    parser.add_argument("--out", default=str(Path("docs/m3/results_realistic/e2e_summary.json")))
    parser.add_argument("--case-ids", default=",".join(CASES))
    args = parser.parse_args()
    cases_root = Path(args.cases_root)
    results = []
    for case_id in [item.strip() for item in args.case_ids.split(",") if item.strip()]:
        deploy = cases_root / f"{case_id}-ja-deploy"
        db_path = cases_root / f"{case_id}-e2e.db"
        if db_path.exists():
            db_path.unlink()
        process = None
        try:
            process = start_server(deploy, PORTS[case_id], db_path)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, executable_path=args.chrome)
                try:
                    page = browser.new_page()
                    TESTS[case_id](page, f"http://127.0.0.1:{PORTS[case_id]}/", deploy)
                finally:
                    browser.close()
            result = {"case_id": case_id, "passed": True}
        except Exception as exc:  # noqa: BLE001 - report and continue
            result = {
                "case_id": case_id,
                "passed": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
        finally:
            if process is not None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))
        sys.stdout.flush()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"cases": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0 if all(item["passed"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
