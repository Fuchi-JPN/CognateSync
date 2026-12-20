# CognateSync Improvement (P1/P2) Implementation Record

> English translation of the Japanese original: [p1_p2_improvements.md](p1_p2_improvements.md).

- **Date**: 2026-12-20
- **Purpose**: Implement improvements to the CognateSync core (P1: audit, P2: spec) based on defects encountered in the M3 (30-case) and realistic (5-case) trials, and run regression checks on all cases
- **Result**: Implementation complete; regression passed 35/35 cases

## 1. Implemented improvements

### P1: Audit

| # | Improvement | Details | Changed files |
|---|---|---|---|
| 1 | Detection of single-word template labels | Added `is_natural_language(..., strict=True)`; for template text nodes and translatable attributes, merely containing two or more English letters now triggers CS-A001. `<button>Add</button>` is detected, while single-character symbols such as `<span>B</span>` are allowed | `audit/rules.py`, `audit/runner.py` |
| 2 | Detection of inline `<script>` | Inline scripts in templates were outside the scope of audit and translation, so they are now detected as CS-A101 (unsupported), prompting UI text to be moved to the message catalog | `extract/template_html.py`, `extract/jinja2_adapter.py`, `extract/nunjucks_adapter.py` |
| 3 | Detection of dynamic template keys | Dynamic keys such as `{{ t(action.label) }}` are detected as CS-A005. Static keys in `t("key", ...)` (with kwargs) are also now extracted consistently | `extract/template_html.py` (shared `collect_message_keys`), both template adapters |
| 4 | False positives for SQL keywords | Added PRAGMA / VACUUM / ATTACH / DETACH / BEGIN / COMMIT / ROLLBACK / SAVEPOINT / RELEASE / EXPLAIN / REINDEX / ANALYZE / VALUES / REPLACE / TRUNCATE / SET / SHOW / DESCRIBE / USE / CALL / GRANT / REVOKE to `_SQL_RE`. Resolved the false positive on `PRAGMA foreign_keys=ON` | `audit/rules.py` |

### P2: spec command

| # | Improvement | Details | Changed files |
|---|---|---|---|
| 5 | Protection of inline code | Backtick inline code is kept as-is without translation (code fences are preserved as before). Also, backtick spans containing Japanese are no longer extracted as UI messages (message extraction is limited to 「」『』“”) | `spec/runner.py` |
| 6 | Strengthening the Tests section | Added: ① tests pass under both `COGNATESYNC_LANG=en/ja` ② HTML comparison uses `markupsafe.escape` ③ do not depend on differences in 404 responses between plain text and templates ④ Nunjucks empty arrays are truthy, so use `items|length > 0` ⑤ add `data-testid` to interactive elements and a JSON state API for games/automation | `spec/runner.py` |
| 7 | Cleanup of stale message keys | Added `cognatesync spec --prune`. Deletes `spec.message.*` entries that do not exist in the current specification from the en/ja catalogs and includes the deleted keys in the result | `spec/runner.py`, `cognatesync_cli/commands/spec.py` |

## 2. Added tests

- Audit: detection of single-word labels / allowance of single-character symbols / dynamic template keys / unsupported inline script / non-detection of PRAGMA
- spec: preservation of inline code / non-extraction of Japanese in backticks / stale key deletion by `--prune` / inclusion of Tests section guidance
- Total tests: **133 passed, 1 skipped** (up from 128)

## 3. Regression verification

- **M3 30 cases**: Reran all cases with `experiments/m3_run.py` (spec → L1 → audit → mirror → verify → package → collect). 30/30 passed V0–V8, and `docs/m3/results/stats.json` is **PASS**
  - Final completion rate 100%, pipeline success rate 100%, false pass 0, core modifications specific to an individual app 0, Python/Node 15/15
  - The revision scenario (python-bbs-lv1) was also rerun, confirming all 6 items
- **realistic 5 cases**: Reran with `experiments/realistic_run.py`. 5/5 passed V0–V8, audit violations 0
- **Playwright E2E**: 5/5 passed for the Japanese L3 with `e2e/realistic_e2e.py`
- Even with the new strict rules (single-word labels, dynamic keys, inline scripts), audits of the existing 35 cases showed violations 0 / unsupported 0

## 4. Notes (behavior changes)

- Any English bare text in a template (even a single word) now triggers CS-A001. This is an intentional tightening. Symbol-only or single-character displays (such as B/W) are allowed
- Templates containing inline `<script>` become unsupported. Move UI text to the message catalog
- Japanese in backticks is no longer extracted as a message. Write UI messages in 「」
- Inline code is preserved without translation (code is not rewritten when specifications are translated into English)

## 5. Reproduction steps

```sh
export PATH="$HOME/opt/node-v26.13.0-linux-x64/bin:$PATH"
export PLAMO_API_KEY=...
cd ~/src/CognateSync
. .venv/bin/activate

# 単体テスト
python -m pytest

# M3 30 ケース
python experiments/m3_run.py --case-ids <30 ids>
python experiments/m3_revision_scenario.py --case-id python-bbs-lv1 \
  --case-dir ~/src/cognatesync-m3/cases/python-bbs-lv1 --results-dir docs/m3/results
python experiments/m3_stats.py --results docs/m3/results --matrix docs/m3/test_matrix.yaml \
  --json-out docs/m3/results/stats.json --markdown-out docs/m3/summary.md

# realistic 5 ケース + E2E
python experiments/realistic_run.py --case-ids realistic-othello,realistic-sudoku,realistic-budget,realistic-flashcards,realistic-mealplanner
python e2e/realistic_e2e.py
```
