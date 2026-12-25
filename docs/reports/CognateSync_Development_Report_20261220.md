# CognateSync Development Report

> English translation of the Japanese original: [CognateSync開発報告書_20261226.md](./CognateSync開発報告書_20261226.md).

- **Date created**: 2026-12-20
- **Subject**: Design, implementation, and verification of CognateSync (auditable multilingual source-generation framework)
- **Report scope**: From the M0 decision through M1-A / M1-B / M1-C / M2 / M2 remaining items / M3 preparation and execution, realistic case trials, P1/P2 improvements, and poker game implementation

---

## 1. Overview

CognateSync is a framework that **generates English source-of-truth source (L1) from Japanese specifications, and carries it through audit, translation, and verification to Japanese deployment (L3) in one end-to-end flow**. The English source is the sole source; UI text, comments, and docstrings are extracted as translation targets and managed in a translation ledger. The mirror (L2) is the translated tree; quality is checked with verification V0–V8, and an L3 package is generated only when it passes.

This report summarizes the results of design, implementation, and experiments, and the responses to defects found in the experiments.

### Main Achievements

- **M3 30 cases**: 30/30 final completion (100%), translation pipeline success rate 100%, false pass 0, app-specific core fixes 0
- **5 realistic cases**: 5/5 passed V0–V8, 5/5 passed Playwright E2E (91 pytest tests)
- **P1/P2 improvements**: implemented audit and spec improvements, regression pass in 35/35 cases
- **Poker game**: created a detailed specification and implemented actually playable English and Japanese versions. V0–V8 pass, E2E pass in both languages
- **Tests**: 133 passed, 1 skipped, ruff clean

---

## 2. Development Purpose and Background

- Generate applications in a reproducible, auditable form from specifications written in Japanese
- Mechanically extract translation targets (comments, docstrings, messages) and verify translation coverage, protected tokens, terminology, structural equivalence, build/tests, Japanese GUI, deployment integrity, and provenance
- Reference stacks are Python (Flask + Jinja2) and Node.js (Express + Nunjucks + TypeScript)
- Fully local (no external SaaS). The translation engine is PLaMo 3 Translate 31B MLX-4bit (oMLX)

For design details, see `docs/plan/CognateSync仕様案_20261220.md`, `docs/plan/CognateSyncアーキテクチャ検討_20261215.md`, and `docs/plan/CognateSync_M0決定_20261219.md`.

---

## 3. Development Tasks Performed (Chronological)

| Milestone | Content | Commit |
|---|---|---|
| M0 decision | Decision on policy, terminology, and verification levels | `docs/plan/CognateSync_M0決定_20261219.md` |
| M1-A | Core, CLI skeleton, AGENTS.md generation, local gate | `e85453e` |
| M1-B | Translation engine, ledger/rematching, mirror, verification V0–V8, package, manifest | `867ea3e` |
| M1-C | Node.js reference stack (TS/Express/Nunjucks), engine evaluation, M1-C report | `e384aa4` |
| M2 | Local server (REST/OpenAPI, SQLite jobs), MCP agent mode, minimal Web console | `d7518f0` |
| M2 remaining items | spec command, override/approval UI, Docker image, Playwright V6, spec v0.4 | `f9e7393` |
| M3 preparation | 30-case matrix, 15 Japanese specifications, procedure, statistics/case scripts | `94b857e` |
| M3 execution | Execution of 30 cases, results, L1 apps, revision scenarios, general fixes | `7d29d7c` |
| realistic trials | 5 realistic apps/games, specifications, pipeline + Playwright E2E results | `9aca0b8` |
| P1/P2 improvements | Audit strengthening, spec inline code protection, testability guidance, `spec --prune`. Regression 35/35 | `b0bac30` |
| Poker | CognateSync specification, playable L1/L3 implementation, reviewed Japanese translations, bilingual E2E | `5213889` |

---

## 4. Implemented Features

### 4.1 CLI (`cognatesync` / `python -m cognatesync_cli.main`)

| Command | Content |
|---|---|
| `init` | Initialize workspace (--stack python-flask / node-express, --hooks) |
| `spec` | Convert Japanese Markdown into English implementation instructions. Extract 「」 UI messages and register them in the catalog, add terms with `--terms`, delete stale messages with `--prune` |
| `rules` | Generate AGENTS.md, `--check`, stale detection |
| `glossary` | lookup / add-term / add-message / list / extract |
| `audit` | Audit (--json / --fast) |
| `gate` | precommit (fast audit) / full (audit→mirror→verify) |
| `mirror` | Generate L2 mirror (requires passing audit) |
| `verify` | V0–V8 verification (--suite predeploy/deploy/all, --mirror, --deploy) |
| `package` | Generate L3 only after re-verification V0–V6 passes, output manifest |
| `report` / `status` | Report and status display |
| `serve` | FastAPI server (--host/--port/--token) |
| `job` | Job list and status |
| `mcp` | stdio MCP server |

### 4.2 Core (`src/cognatesync_core`)

- **IDs**: `proj_` / `term_` / `cs_` / `job_` / `man_` + ULID26 (Crockford Base32)
- **Models**: Config, Glossary, MessageCatalog, Ledger, Manifest, VerifyReport, OverrideFile, BrowserCheckConfig (Pydantic v2 strict)
- **Assets**: glossary, messages, ledger (`.cognatesync/units/ledger.yaml`), overrides (`.cognatesync/overrides/<lang>.yaml`)
- **Extraction**:
  - Python: ast + tokenize (with structure paths)
  - Jinja2 / Nunjucks: shared HTML walker
  - TypeScript: lexical scanner (comments/JSDoc/strings/t() keys)
- **Audit violation codes**:
  - CS-A001 Hard-coded natural language
  - CS-A002 Non-English comment/docstring
  - CS-A003 Unresolved key
  - CS-A004 Invalid marker
  - CS-A005 Dynamic key
  - CS-A006 AGENTS.md stale
  - CS-A101 Unsupported syntax
- **Pipeline**: translation target collection, 5-stage rematching, source tree hash, git HEAD
- **Translation engine**: OpenAI-compatible Chat Completions adapter (plain / plamo_chat_template, max_tokens doubling retry on length)
- **Mirror**: L2 generation. Overrides have the highest priority; the approved target-language catalog is also prioritized. Applies comment/docstring/message/template translations, `locales/{lang}.json`, `.cognatesync/mirror/units.json`
- **Verification V0–V8**:
  - V0 Asset integrity
  - V1 Translation coverage
  - V2 Protected tokens
  - V3 Terminology
  - V4 Structural equivalence (Python AST/docstring normalization, template structure, TS code match after comment removal)
  - V5 Build and tests (sets `COGNATESYNC_LANG` in L1/L2/L3)
  - V6 Japanese GUI (`checks.v6_commands` + optional `checks.v6_browser` Playwright)
  - V7 L3 integrity
  - V8 Provenance
- **Package**: Generate L3 only after re-running V0–V6 and passing (P7). Remove `.cognatesync`, remove tracking annotations, output manifest, run V7–V8
- **Gate**: precommit = fast audit, full = audit→mirror→verify (V0–V6) and returns package eligibility
- **spec**: Japanese Markdown → English implementation instructions. Required 11 headings, 「」 message extraction, term addition, code fence preservation, stack-specific structure/test conventions

### 4.3 Server (`src/cognatesync_server`)

- FastAPI + uvicorn. `/v1/health`, `/v1/project`, `/v1/assets/glossary`, `/v1/assets/messages`, `/v1/units`, `/v1/reports`, `/v1/manifest`, `/v1/jobs` (POST/GET), `/v1/jobs/{id}`, `/v1/jobs/{id}/cancel`, OpenAPI `/docs`
- Jobs: `.cognatesync/jobs.db` (SQLite WAL). Types audit/mirror/verify/package, statuses queued/running/succeeded/failed/unsupported/review-required/canceled, idempotency_key, single worker, cancel queued only
- Web screens: `/`, `/web/jobs`, `/web/jobs/{id}`, `/web/units` (override save/approve forms), `/web/assets`, `/web/reports`
- Playwright implementation for `checks.v6_browser`

### 4.4 MCP (`src/cognatesync_mcp`)

- `MCPServer` of MCP SDK 2.4
- 7 tools: `session_start`, `lookup_term`, `classify_string`, `register_ui_string`, `audit_working_tree`, `precommit_check`, `report_violations`
- English-only responses, does not return Japanese assets (P4)

---

## 5. Experiment and Verification Results

### 5.1 M3 30 Cases (Sample Level)

- 5 themes (todo / bbs / inventory / weather / memo) × 3 levels (lv1–lv3) × 2 stacks (python-flask 15 / node-express 15)
- Procedure: `init` → `spec` → L1 implementation → `rules`/`audit`/`gate` → `mirror` → `verify` → `package` → `collect`
- Results (`docs/m3/results/`, `docs/m3/summary.md`):

| Metric | Criterion | Result |
|---|---|---|
| Number of results | 30 | 30 / 30 |
| Final completion rate | ≥80% | **100.0%** (30/30) |
| Translation pipeline success rate (valid L1 basis) | ≥90% | **100.0%** (30/30) |
| False pass of non-passing L3 | 0 | 0 |
| App-specific core fixes | 0 | 0 |
| Python / Node.js successful cases | At least 1 each | 15 / 15 |
| 6 revision scenario items | At least 1 | 1 (python-bbs-lv1) |
| Completion rate without human intervention | Record | 100% (0 interventions) |
| **Overall judgment** | | **PASS** |

- Failure code distribution: none (all 30 `none`)
- Average audit rounds 2.0, average time 14.2 seconds (only cases with records)
- Revision scenarios (6 items, python-bbs-lv1): retranslation after text change, new screen/message addition, ID preservation on file move, retranslation after comment fix, reuse of unchanged translations, regeneration and re-checking of L2/L3 — all confirmed
- Details: `docs/m3/execution_record.md`

### 5.2 5 Realistic Cases

To approach the complexity of the poker design document, the following 5 were created, implemented, and verified.

| Case | Type | Core complexity |
|---|---|---|
| Othello | Game | Legal moves, flipping, pass, endgame, minimax AI (3 difficulties), undo, hints, persistence |
| Sudoku | Game | Unique-solution backtracking generation (hint count by difficulty), solution counting, validation, hints, candidates |
| Household budget | Practical | Monthly aggregation, category breakdown, budget overrun warning, filtering, CSV export, all-or-nothing import |
| Flashcards | Practical | SM-2 family SRS (ease/interval/repetitions/due), review log, statistics, 4-level grading |
| Recipes and meal planning | Practical | Recipes and ingredients, weekly meal plan, shopping list aggregation by ingredient × unit, search and tags |

- Results: **5/5 passed V0–V8, 5/5 passed Playwright E2E**
- Tests: **91 pytest tests** (12/18/24/23/14)
- Scale: each app Python 355–476 lines + templates 61–231 lines + tests 268–500 lines (total 4,521 lines)
- Translation: spec 322 blocks / 46 messages + 139 additional messages
- Details: `docs/m3/realistic_e2e_report.md`

### 5.3 P1/P2 Improvements and Regression

Implemented improvements to CognateSync itself based on defects found in experiments.

**P1: Audit**
1. Detection of one-word labels in templates (`is_natural_language(..., strict=True)`)
2. Detection of inline `<script>` (CS-A101)
3. Dynamic key detection in templates (CS-A005), unification of static key extraction with kwargs
4. Resolution of false positives through SQL keyword extension (PRAGMA, etc.)

**P2: spec command**
5. Protection of inline code (backticks), non-extraction of Japanese backtick messages
6. Strengthening of the Tests section (test in both en/ja, `markupsafe.escape`, independence from 404 response format, Nunjucks empty-array truthiness, `data-testid` / JSON state API)
7. `cognatesync spec --prune` (removal of stale `spec.message.*`)

**Regression results**:
- M3 30 cases: 30/30 pass, stats PASS
- realistic 5 cases: 5/5 pass, E2E 5/5 pass
- Revision scenarios: all 6 items confirmed
- Audit of existing 35 cases under the new rules: violations 0 / unsupported 0
- Details: `docs/m3/p1_p2_improvements.md`

### 5.4 Poker Game

Based on the poker design document, created a detailed specification for CognateSync and implemented actually playable English and Japanese versions of the game.

- **Specification**: `docs/m3/specs/realistic/poker.md` (155 lines)
- **Implementation**: `realistic_apps/realistic-poker/`
  - `app/__init__.py` 918 lines (evaluator, state machine, betting, CPU AI, hints, SQLite, routes, API)
  - `app/templates/index.html` 149 lines, `rules.html` 42 lines
  - `tests/test_app.py` 968 lines, 29 tests
  - `extra_messages.yaml` 95 keys, `extra_ja.yaml` 30 keys (reviewed Japanese translations)
- **Pipeline**: spec 118 blocks / 19 messages / 95 additional messages, audit 0, V0–V8 pass, L3 generated
- **E2E**: `e2e/poker_e2e.py` starts English L1 and Japanese L3 respectively and operates them with Playwright. Passed in both languages
- **Translation review**: 30 keys of machine translation errors (call→通話, river→川, pot→鍋, one pair→1組, etc.) were replaced with approved Japanese translations
- Details: `docs/m3/poker_cognatesync_report.md`

---

## 6. Defects Found and Responses

### 6.1 Defects in CognateSync Itself (Fixed)

| Defect | Response |
|---|---|
| `is_natural_language` misjudged Latin letters in Jinja placeholders as natural language | Judge after removing placeholders (7d29d7c) |
| Lack of stack-specific conventions in spec output | Added to Application structure / Tests (94b857e) |
| M3 scaffold had no translation engine settings or verification commands | Set in scaffold (94b857e) |

### 6.2 L1 App-Side Defects (Fixed Within the App)

| Defect | Response |
|---|---|
| In Nunjucks, empty arrays are truthy, so `{% if tasks %}` differed from Jinja2 | Unified to `{% if tasks\|length > 0 %}` |
| Dynamic key `t(NOTICE_KEYS[...])` | Changed to a static key |
| Hard-coded "Not Found" in 404 response | Changed to go through the message catalog |
| GUI test matched the source text of messages with `{count}` | Messages with placeholders excluded from matching |
| English apostrophes mismatched due to HTML escaping | Compare with `markupsafe.escape` |
| `PRAGMA foreign_keys=ON` misjudged as natural language | `# cognate:skip` (later resolved by SQL keyword extension) |
| Test mismatch due to 404 plain-text/template difference | Fixed the test |
| Sudoku `values` (SQLite reserved word), Jinja `dict.values` collision | Fixed in the implementation |
| Poker E2E stack comparison on fold, next button on match_over | Fixed the E2E |
| Indentation broken in poker `extra_messages.yaml` | Fixed the YAML |
| Japanese terminology mistranslation in poker | Replaced 30 keys with approved Japanese translations |

---

## 7. Quality Metrics

- **Tests**: 133 passed, 1 skipped (128 passed at M3 execution time)
- **ruff**: clean
- **Translation engine**: PLaMo 3 Translate 31B MLX-4bit (oMLX, `192.0.2.20:1234`), `temperature=0`, `max_tokens=1024`, `mode=plamo_chat_template`
- **Docker**: `cognatesync:m2` built and container operation confirmed
- **E2E**: conducted with Playwright Chromium (google-chrome)

---

## 8. Constraints and Unresolved Items

- **D5 (human translation quality evaluation) not performed**: only automated criteria (contract, glossary, reproducibility, continuous execution) confirmed. The 20 samples in `experiments/plamo_eval_human_review.md` are ungraded
- **Windows (Docker) reproduction confirmation not performed**: to be done after the Linux environment setup is complete
- **Author of the L1 implementation**: an AI agent in the same session as the specification. For an independent replication, it is desirable to give only `docs/instructions.en.md` and `AGENTS.md` to a different coding agent
- **Recording bias**: M3's `time_seconds` / `audit_rounds` are recorded only for cases where revision scenarios were performed. Averages are based on the one case with records
- **Location of case artifacts**: case working directories and L2/L3 artifacts are outside the repository (`~/src/cognatesync-m3/`, `~/src/cognatesync-m3-realistic/`)
- **Poker scale**: not equivalent in scale to the single-HTML implementation of the poker design document (about 4,300 lines + effects and learning content); focused on the core match, evaluator, AI, hints, and rules screens
- **Human review of translations**: in poker, 30 keys with unnatural machine translation were replaced with approved translations, but the rest remain machine-translated

---

## 9. Future Plans (Proposals)

1. **Reproduction confirmation on Windows (Docker)** (after Linux setup is complete)
2. **D5 human translation quality evaluation** (grading the 20 samples)
3. **Finalizing D12(R)** (final decision based on experiment results)
4. **Additional poker-class cases**: client-side JS-centric single-HTML games (with tutorial, quiz, glossary, and effects)
5. **realistic cases on the node-express stack**
6. **E2E integration into V6/V7** (`checks.e2e_commands` and operation steps in `v6_browser`)
7. **Independent replication**: reproducibility confirmation of the L1 implementation by another coding agent

---

## 10. Environment and Reproduction Procedure

### Environment

- Linux (Ubuntu 24.04.5), Python 3.12.3, Node.js 26.13.0 LTS, TypeScript 7.1.2
- Translation engine: PLaMo 3 Translate 31B MLX-4bit (oMLX)
- Browser: Google Chrome / Playwright Chromium
- Docker 29.9.2 (image `cognatesync:m2`)

### Reproduction Procedure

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

# ポーカー
python experiments/realistic_run.py --case-ids realistic-poker
python e2e/poker_e2e.py
```

---

## 11. Artifact List

| Type | Location |
|---|---|
| Specifications/design | `docs/plan/CognateSync仕様案_20261220.md`, `docs/plan/CognateSyncアーキテクチャ検討_20261215.md`, `docs/plan/CognateSync_M0決定_20261219.md` |
| M1-C / M2 results | `docs/plan/CognateSync_M1-C実験結果_20261220.md`, `docs/plan/CognateSync_M2実装結果_20261220.md` |
| M3 specifications/procedure | `docs/m3/specs/` (15), `docs/m3/test_matrix.yaml`, `docs/m3/procedure.md` |
| M3 results | `docs/m3/results/` (30 + stats.json), `docs/m3/summary.md`, `docs/m3/execution_record.md` |
| realistic specifications | `docs/m3/specs/realistic/` (6), `docs/m3/test_matrix_realistic.yaml` |
| realistic results | `docs/m3/results_realistic/` (6 + e2e_summary.json + poker_e2e.json), `docs/m3/realistic_e2e_report.md`, `docs/m3/poker_cognatesync_report.md` |
| Improvement records | `docs/m3/p1_p2_improvements.md` |
| L1 implementations | `m3_apps/` (30 apps), `realistic_apps/` (6 apps) |
| Execution scripts | `experiments/m3_case.py`, `experiments/m3_run.py`, `experiments/m3_stats.py`, `experiments/m3_revision_scenario.py`, `experiments/realistic_run.py` |
| E2E | `e2e/realistic_e2e.py`, `e2e/poker_e2e.py` |
| Engine evaluation | `experiments/plamo_eval_units.yaml`, `experiments/evaluate_engine.py`, `experiments/plamo_eval_report.json`, `experiments/plamo_eval_human_review.md` |
| This report | `docs/plan/CognateSync開発報告書_20261226.md` |
