# M3 Realistic Cases E2E Trial Report

> English translation of the Japanese original: [realistic_e2e_report.md](realistic_e2e_report.md).

- **Date**: 2026-12-20
- **Purpose**: Since practicality cannot be judged from the 30 M3 cases (sample-code scale), review the specification in `docs/m3/specs/poker/` and then create 5 specifications for realistic apps/games of comparable complexity, and run the full CognateSync pipeline (spec → L1 → audit → mirror → verify → package) and Playwright E2E tests
- **Related**: `docs/m3/specs/realistic/`, `docs/m3/test_matrix_realistic.yaml`, `experiments/realistic_run.py`, `e2e/realistic_e2e.py`, `docs/m3/results_realistic/`

## 1. Comparison with the poker specification (honest assessment)

`poker-design.md` (990 lines) contains a single HTML (approx. 3,050 lines of JS + approx. 1,100 lines of CSS + approx. 180 lines of HTML), a hand evaluator, out calculation, win rate, Monte Carlo AI, bet state machine, side pots, a glossary of 40 terms, a 30-question graduation quiz, a 4-step tutorial + 3 practice-match scenes, 2 courses, emotional presentation for 3 robots, WebAudio, localStorage, keyboard controls, reduced-motion, a built-in self-test with 220 assertions, a manual checklist, and an estimate of about 10.5 person-days.

The five cases this time cover the same **kinds of requirements**—algorithms, state machines, multiple screens, persistence, validation, multilingual support, automated tests, and E2E—but their absolute scale is smaller than poker's:

| Perspective | poker | The five cases this time (each) |
|---|---|---|
| Specification | Design 990 lines + procedure 531 lines + mock 1,047 lines | 80–93 lines (design + acceptance + E2E + message list) |
| Implementation | Single HTML approx. 4,300 lines | Python 355–476 lines + templates 61–231 lines + tests 268–500 lines |
| Tests | Built-in 220 assertions + manual check | pytest 12–24 (91 total) + Playwright E2E |
| Learning content and presentation | Tutorial, quiz, glossary, animation, audio | None (help text only) |
| Browser interaction | Advanced client-side JS state machine | Server-rendered forms + some without JS |

**Conclusion**: The depth of requirements (domain algorithms, multi-table persistence, multiple screens, i18n, automated verification) is clearly above the M3 samples, but not the same scale as poker's "large single-HTML client game + learning content + presentation." For judging practicality, these results are a valid intermediate step, but final confirmation at poker level requires adding cases that include a client-side game, tutorial, quiz, and presentation.

## 2. Created specifications (5)

| Case | Type | Core complexity |
|---|---|---|
| `othello.md` Othello vs CPU | Game | Legal move detection, flipping, passes, end-of-game detection, minimax AI (3 depth levels, evaluation function), undo, hints, SQLite persistence |
| `sudoku.md` Sudoku | Game | Backtracking generation with a unique solution (hint count by difficulty), solution counting, validation, hints, candidate display, reset, persistence |
| `budget.md` Household budget management | Real-world | Income/expense aggregation, category breakdown, monthly budget and overrun warning, filtering, CSV export, all-or-nothing CSV import |
| `flashcards.md` Flashcard SRS | Real-world | SM-2-style spaced repetition (ease/interval/repetitions/due), review log, statistics, 4-level grading, deck and card management |
| `mealplanner.md` Recipe and meal planner | Real-world | Recipes and ingredients (quantities and units), weekly meal plan (7 days × 3 meals), shopping list aggregation by ingredient name × unit, search and tags, cascade deletion |

Each specification includes screens, data model, algorithms, routes, validation, persistence, acceptance criteria, E2E scenarios, non-functional requirements, and a message list (text in 「」 is subject to extraction).

## 3. Method

- Automatically run spec → `cognatesync spec` (generate the English implementation instructions + message assets with PLaMo) → L1 implementation → `rules` → `audit` → `gate` → `mirror` → `verify` → `package` via `experiments/realistic_run.py`
- The L1 implementations were created by 5 subagents following the specifications and conventions (`realistic_apps/<case_id>/`). Aiming for zero audit violations, all UI text goes through the message catalog
- Verification: V5 = pytest (English L1 + Japanese L2), V6 = pytest + Playwright browser (Japanese mirror), V7 = pytest + browser for the Japanese L3, V8 = provenance
- E2E: `e2e/realistic_e2e.py` launches the Japanese L3 and performs the main operations with Playwright Chromium (hints, moves, AI responses, undo, end of game, correct/incorrect answer validation, candidates, CSV import/export, SRS grading, meal assignment and shopping list aggregation, etc.)

## 4. Results

| Case | spec blocks | Messages | Additional messages | Python | Templates | Tests | pytest | V0–V8 | Playwright E2E |
|---|---|---|---|---|---|---|---|---|---|
| realistic-othello | 62 | 11 | 17 | 422 lines | 61 lines | 268 lines | 12 | All passed | Passed |
| realistic-sudoku | 58 | 8 | 12 | 355 lines | 61 lines | 388 lines | 18 | All passed | Passed |
| realistic-budget | 71 | 11 | 57 | 476 lines | 231 lines | 403 lines | 24 | All passed | Passed |
| realistic-flashcards | 66 | 8 | 24 | 391 lines | 137 lines | 500 lines | 23 | All passed | Passed |
| realistic-mealplanner | 65 | 8 | 29 | 383 lines | 170 lines | 275 lines | 14 | All passed | Passed |
| **Total** | **322** | **46** | **139** | **2,027** | **660** | **1,834** | **91** | **5/5** | **5/5** |

- Final completion: 5 / 5 (100%)
- Audit: violations 0 / unsupported 0 for all cases
- L3 packages: 5 / 5 generated, V7 and V8 passed
- E2E: 5 / 5 passed (`docs/m3/results_realistic/e2e_summary.json`)
- Core modifications specific to an individual app: 0 (no changes to the CognateSync core)

## 5. Issues discovered and fixed during execution

All were fixes on the L1 app side; no changes to the CognateSync core were needed.

1. **English apostrophes and HTML escaping**: PLaMo's English translations included "It's a tie." and similar text, which became `&#39;` due to Jinja auto-escaping. The tests' raw string comparisons failed, so the tests were fixed to compare using `markupsafe.escape` (common to all 5 apps)
2. **Audit heuristic false positive (worked around on the app side)**: `PRAGMA foreign_keys=ON` was judged to be natural language. Added `# cognate:skip` (flashcards)
3. **404 response format differences**: mealplanner's 404 is plain text, while the others use templates. The test expectations were adjusted
4. **Bugs detected by subagents during implementation**: Sudoku's `values` is an SQLite reserved word; Jinja's `game.values` resolves to a dict method → fixed within the implementation

## 6. Findings on the practicality assessment

- **Positive**: 5/5 passed end-to-end through "Japanese specification → English L1 → audit 0 → Japanese mirror → V0–V8 → L3 → Playwright E2E" in one continuous flow. Including multi-table SQLite, domain algorithms (minimax, unique-solution generation, SM-2, aggregation), CSV import/export, Japanese UI translation, and browser verification, it is closer to practical use than the M3 samples
- **Limited**: Does not include poker-scale client-side games, learning content, presentation, accessibility, or large numbers of built-in self-tests. The five cases this time are in the "medium-sized realistic web app" class and cannot be said to be comparable in scale to poker
- **Other constraints**: The stack is python-flask only. The L1 implementations were created by AI agents in the same session as the specifications (an independent replication must be performed by a different agent). Human quality evaluation of the Japanese translations (D5) has not been performed. E2E consists of scripted main scenarios, not exploratory testing. Case working directories and L2/L3 are outside the repository (`~/src/cognatesync-m3-realistic/`)
- **Next steps (proposals)**: For poker-level confirmation, (a) add 1–2 single-HTML games primarily in client-side JS (with tutorial, quiz, glossary, and presentation), (b) add realistic cases on the node-express stack, and (c) conduct the D5 human evaluation

## 7. Reproduction steps

```sh
export PATH="$HOME/opt/node-v26.13.0-linux-x64/bin:$PATH"
export PLAMO_API_KEY=...
cd ~/src/CognateSync
. .venv/bin/activate

python experiments/realistic_run.py \
  --case-ids realistic-othello,realistic-sudoku,realistic-budget,realistic-flashcards,realistic-mealplanner

python e2e/realistic_e2e.py
```
