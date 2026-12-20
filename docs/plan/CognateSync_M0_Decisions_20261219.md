# CognateSync M0 Decisions (Reference Stack, ID Format, Pass Criteria)

> English translation of the Japanese original: [CognateSync_M0決定_20261219.md](CognateSync_M0決定_20261219.md).

- **Version**: v0.1 proposed decisions
- **Created**: 2026-12-19
- **Positioning**: Proposed decisions on the items to be finalized at M0 in the Specification Draft v0.1 §20 roadmap (reference stack, ID format, translation engine evaluation criteria, M3 pass criteria). To be reflected in Specification Draft v0.2 after approval
- **Prerequisite documents**: CognateSync企画書_20261213.md v0.2 / CognateSync仕様案_20261214.md v0.1 / CognateSyncアーキテクチャ検討_20261215.md / CognateSyncアーキテクチャ図_20261215.png

---

## 0. Decision summary

| Item | Proposed decision | Status |
|---|---|---|
| D1 Python reference stack | Python 3.12 + Flask 3 + Jinja2 3 + pytest + thin `t(key)`/JSON catalog | Proposed |
| D2 Node.js reference stack | Node.js 26.x (Active LTS) + TypeScript 5 + Express 5 + Nunjucks 3 + node:test + thin `t(key)`/JSON catalog | Proposed |
| D3 Electron | **Not included as an MVP requirement** (deferred to M4 as an extension candidate) | Proposed |
| ID format | All generated IDs are `prefix_` + ULID (26 characters). Only Message Keys use semantic dot keys | Proposed |
| Translation engine evaluation criteria | Evaluation set of 80 units + pass criteria for 6 metrics (fixed at M0; D5 adoption decision made at M1) | Proposed |
| M3 pass criteria (D10) | 30 cases, final completion rate ≥80%, translation pipeline success rate ≥90%, 0 false positives, 0 special-case modifications, etc. | Proposed |
| Iteration limit R (D12) | Provisional 5 (to be finalized in M1–M2) | Provisional |

---

## 1. D1: Python reference stack

| Element | Decision |
|---|---|
| Language | Python 3.12.x (standard on Ubuntu 24.04) |
| Web framework | Flask 3.x |
| Templates | Jinja2 3.x (server-side rendering) |
| Testing | pytest 8.x (+ Flask test client) |
| i18n | Thin `t(key)` function + `locales/{lang}.json` message catalog |
| Persistence | SQLite (standard `sqlite3`) |
| Packaging | `venv` + `pip` + `requirements.txt` |
| GUI testing | Playwright as first candidate (to be finalized in M1–M2 under D8) |
| Out of scope | Complex UIs such as React, JS build chains, mandatory ORM |

**Why use a thin `t(key)` + JSON catalog for i18n**:
- Machine checking of unresolved message keys (V1) is easy
- Avoids including gettext .po/.mo or Flask-Babel extensions in the MVP's parser targets
- Consistent with the constraint of not removing runtime keys `t("item.validation.required")` in L3 (Specification Draft §3.1)
- gettext / Flask-Babel can be added later as language adapters

**Example application structure**:
```text
app/
  __init__.py          # Flask app factory
  routes.py
  i18n.py              # t(key) implementation
  templates/           # Jinja2 templates
  static/
locales/
  en.json              # L1 runtime catalog
  ja.json              # L2/L3 runtime catalog
tests/
  test_*.py
```

**Parsing notes** (inheriting Specification Draft §10.3): Python comments are extracted separately with `tokenize`, and docstrings with `ast`. Expression parts of f-strings are not translated. Jinja2 `{{ }}` / `{% %}` are protected. Check whether docstring translation affects `__doc__` or string-comparison tests.

## 2. D2: Node.js reference stack

| Element | Decision |
|---|---|
| Runtime | Node.js 26.x Active LTS (promoted to LTS in 2026-10, 26.13.0 and later. Active LTS as of 2026-12) |
| Language | TypeScript 5.x (strict) |
| Web framework | Express 5.x |
| Templates | Nunjucks 3.x (server-side rendering) |
| Testing | `node:test` (standard) + `tsx` (unit), with Playwright as the first candidate for GUI testing |
| i18n | Thin `t(key)` function + `locales/{lang}.json` message catalog (same format as D1) |
| Persistence | SQLite (`node:sqlite`; verify stability in M1) |
| Packaging | npm + package-lock.json |
| Out of scope | Frontend frameworks such as React/Next.js, configurations requiring a bundler |

**Why choose Nunjucks**: Its syntax is Jinja2-family (`{{ }}` / `{% %}`), making it easy to share the template analysis adapter model with Jinja2 on the Python side. It reduces parser implementation duplication compared with EJS/Handlebars.

**Example application structure**:
```text
src/
  server.ts
  routes.ts
  i18n.ts              # t(key) implementation
  views/               # Nunjucks templates
  public/
locales/
  en.json
  ja.json
tests/
  *.test.ts
```

**Parsing notes** (inheriting Specification Draft §10.4): Comments are extracted via parser trivia, etc.; string literals are not translated wholesale; expression parts of template literals and Unicode escapes are protected.

## 3. D3: Handling of Electron

**Decision: Do not include it in the MVP's required configuration.**

Reasons:
- Specification Draft §2.2 excludes complex UI syntax (React, etc.) from the initial scope
- Electron desktop screen testing requires a target OS environment or VM rather than a normal Linux container (§15.3)
- The initial reference stacks follow the policy of addressing "units where the parser, replacer, and checker are all present" (§10.1), and MVP verification is prioritized for the two Web stacks

Electron is left for an extension decision at M4 (whether to "include it" in D3 is re-evaluated at M4).

## 4. Finalization of the ID format

**Decision: Generated IDs are `prefix_` + ULID 26 characters (Crockford Base32, uppercase), and only Message Keys are semantic dot keys.**

| ID | Format | Example |
|---|---|---|
| Project ID | `proj_<ULID26>` | `proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |
| Term ID | `term_<ULID26>` | `term_01JQ8Z6K7M9N2P3Q4R5S6T7V8X` |
| Message Key | `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$` | `item.validation.required` |
| Translation Unit ID | `cs_<ULID26>` | `cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |
| Job ID | `job_<ULID26>` | `job_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |
| Manifest ID | `man_<ULID26>` | `man_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |

**Rules** (inheriting the MUSTs in Specification Draft §3.3):
- Do not derive from line numbers
- Reuse existing IDs while preserving their meaning
- Do not allow rematching based solely on content similarity (rematching follows the 5 stages in Specification Draft §3.5)
- Keep the IDs of deleted units in the ledger as `deleted` and do not reuse them for new nodes
- ULIDs are sortable by time (advantageous for ordering debug and audit logs)
- Check uniqueness of Message Keys at registration; reuse of an existing key only when it preserves the meaning of the existing message

**Changes from the Specification Draft**: `proj_example` / `term_inventory` in Appendix A of the Specification Draft were design examples. In the finalized format, generated IDs are unified to ULIDs, and human-facing display names (`name` / `slug`) are held in separate fields.

**Left open**: The physical embedding policy for IDs (D7) is M1. Only the format is finalized.

## 5. Translation engine evaluation criteria (criteria fixed at M0, evaluation conducted at M1)

**Evaluation set**: 8 types (term / message / comment / docstring / document / template-text / template-attribute / log-message) × 5 units × 2 directions (ja→en, en→ja) = **80 units**. Include placeholders, glossary target terms, and code fragments. Created in M1 and fixed during evaluation.

| Metric | Pass criteria |
|---|---|
| Contract checks (ID match, unit count match, placeholder match, protected token match, no forbidden characters, finish_reason=stop) | 100% |
| Glossary compliance rate (raw output, automatic judgment) | ≥ 95% |
| Human sample evaluation (20 units, 5-point scale) | Average ≥ 4.0, 0 critical mistranslations |
| Output stability (temperature 0, exact match rate across 3 runs of the same input) | ≥ 95% |
| Continuous-run stability (100 requests) | Failure rate ≤ 1% |
| Throughput | Record. Expected that all translations for the 30-case trial complete within 24 hours |

**Initial baseline for PLaMo 3 Translate** (real-machine verification on 2026-12-15, `experiments/plamo_smoke_test.py`): 7/7 normal cases and 5/5 error cases behaved as the guide says, generation speed 9.4–9.8 tok/s, short-text TTFT 0.25s. Results for the production evaluation set will be obtained in M1.

**Handling of failures**: Follow the repair order in Specification Draft §14.2 and evaluate another model. Save evaluation results including failure examples, and record reproduction steps, configuration hash, and model version.

## 6. M3 pass criteria (D10)

### 6.1 Trial scale

- **30 cases**: Python 15 + Node.js 15
- **5 themes × 3 specification variations × 2 stacks = 30 cases**
- Themes: task management (ToDo), bulletin board, inventory management, weather information display, Markdown notes
  - Among the draft-stage themes, the CLI "CSV aggregation" is replaced with the GUI "inventory management" because the MVP targets GUI applications
- Specification variations: Lv1 basic (single screen, simple CRUD) / Lv2 standard (multiple screens, validation, error display) / Lv3 extended (state transitions, dynamic messages, more error types)
- Each specification is fixed and pre-registered before M3 starts

### 6.2 Terminology definitions

- **Valid L1**: A state in which L1 has passed `audit`. Zero convention violations (0 hardcoded text, 0 non-English comments/docstrings, 0 unresolved keys) and 0 unsupported syntax (no violations corresponding to F1/F2)
- **Final completion**: L3 generation and reporting are complete, and V1–V8 all pass
- **Translation pipeline success**: An L3 that passes V1–V8 could be generated from a valid L1

### 6.3 Pass criteria

| Criterion | Value |
|---|---|
| Final completion rate | **≥ 80%** (24 or more of 30 cases) |
| Translation pipeline success rate (based on valid L1) | **≥ 90%** |
| Number of cases where a failing L3 was falsely reported as passing | **0 cases** |
| App-specific core modifications | **0** (configuration and asset adjustments are allowed) |
| Successful cases for both Python and Node.js | **At least 1 each** |
| Modification scenario (the 6 items in §18.3) | **Confirm all items in at least 1 case** |
| Save of processing results, failure reasons, and reproduction steps for all cases | **Required** |
| Completion rate without human intervention | **Recorded** (outside the criteria; input for M4 decisions) |

**The 6 items of the modification scenario**: changing existing text / adding a new screen or new message / preserving IDs when moving files / retranslating when comments are fixed / reusing unchanged translations / regenerating and rechecking L2 and L3.

### 6.4 Withdrawal / reduction decisions (Proposal T1–T3)

- **T1 non-convergence**: V1 remains unmet in the majority even after at most R iterations
- **T2 collapse**: Cases remain where V4/V5 failures are not resolved even after regeneration and repair
- **T3 compliance**: Agent rule violations remain even after repeated rejections

Decision menu: (a) narrow the scope to the UI-text-key approach / (b) change the implementation form / (c) stop and publish negative results. Record the reasons and proceed.

### 6.5 Iteration limit R

**Provisional 5** (the provisional value in the Proposal). Finalization to be done as D12 in M1–M2.

## 7. Items left open

| ID | Item | Decision timing | Discussion status |
|---|---|---|---|
| D4 | Physical placement of L1/L2/L3 | M1 | "Separate repositories (sibling directories)" already recommended in the architecture study |
| D5 | Translation model adoption decision | M1 | Evaluation criteria finalized in this M0. Evaluation conducted in M1 |
| D6 | Serialization format for translation assets | M1 | YAML proposal (Specification Draft Appendix A) |
| D7 | ID embedding policy for docstrings, etc. | M1 | — |
| D8 | GUI automated testing tool | M1–M2 | Playwright is first candidate |
| D9 | Combination of development model and translation model | M1 | — |
| D11 | Scope of human translation review | M2 | — |
| D12 | Iteration limit R | M1–M2 | Provisional 5 |
| D13 | License and component reuse conditions | Before release | Core is provisionally MIT |
| D14 | Resident server API standard | Before M2 | REST + OpenAPI already recommended |
| D15 | Minimum feature set of the Web admin screen | Latter half of M2 | — |
| D16 | Asset viewing scope for MCP agent mode | Before M2 | English side only already recommended |
| D17 | Docker image splitting method | M2 | Single image already recommended |
| D18 | Execution environment for Electron testing | M2–M4 | Out of MVP scope |
| D19 | Execution platform | Decided (2026-12-19) | Fully local, self-contained |

---

*After approval of this proposed decision, it will be reflected in Specification Draft v0.2. Record the decision date and reason for change.*
