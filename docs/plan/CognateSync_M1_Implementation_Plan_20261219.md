# CognateSync M1 Implementation Plan (core + CLI skeleton / AGENTS.md generation / verification gate)

> English translation of the Japanese original: [CognateSync_M1実装計画_20261219.md](CognateSync_M1実装計画_20261219.md).

- **Version**: v0.1
- **Created**: 2026-12-19
- **Positioning**: M1 implementation plan based on Specification Draft v0.2. Focusing on the details of M1-A, the first implementation unit, it defines the division of the whole M1 and its completion conditions
- **Prerequisite documents**: CognateSync仕様案_20261219.md v0.2 / CognateSyncアーキテクチャ検討_20261215.md / CognateSync_M0決定_20261219.md
- **Constraints**: Fully local and self-contained (D19). No external SaaS or paid contracts. MCP and the Web admin screen are not implemented in M1 (M2)

---

## 1. M1 goal

### 1.1 Exit conditions for M1 in the Proposal

- At least one case in each of Python and Node.js reaches the final artifact (L3)
- Startup check after ID annotation removal
- Major technical blockers can be explained

### 1.2 Focus of this plan (user-specified)

Implement **core + CLI skeleton, AGENTS.md generation, and the verification gate** with the highest priority. As concluded in the architecture study:

- The most general means for agents is **AGENTS.md (`cognatesync rules`) and the CLI**
- The enforcement aspect is the **pre-commit hook + local verification gate (`cognatesync gate`)**, and the final basis of the guarantee is the core's `package` generation condition
- The MCP server is M2 (but core function signatures are designed at 7-tool granularity from M1)

### 1.3 The three stages of M1

| Stage | Content | Completion condition (exit) |
|---|---|---|
| **M1-A** | Foundation: repository, core, asset schemas, IDs, CLI skeleton, `init`, `rules` (AGENTS.md), `audit` (Python/Jinja2), `gate --stage precommit`, pre-commit hook, tests | audit/gate return the correct exit codes on a sample L1, and AGENTS.md generation, `--check`, and hook installation work |
| **M1-B** | Minimal translation pipeline: translation engine adapter (OpenAI-compatible), `glossary` extraction/registration, ledger, `mirror` (ja), `verify` (V0–V5), `package`, `report`, `status`, `gate --stage full`, manifest | One Python GUI app reaches L1→L2→V1–V5 pass→L3→V7–V8 pass |
| **M1-C** | Node.js reference stack + three-layer experiment: TS/Nunjucks adapters, the same pipeline, 1–2 apps per language, translation model evaluation (D5), blocker report | Meets the M1 exit conditions in the Proposal |

**The implementation target this time is M1-A.** M1-B/C are described only in outline in §14.

---

## 2. Repository structure (M1-A)

```text
CognateSync/
  pyproject.toml
  README.md
  .gitignore
  docs/
    plan/                       # existing proposal, specification, and this plan
  src/
    cognatesync_core/
      __init__.py
      ids.py                    # ULID generation and ID validation
      models.py                 # pydantic models (config/term/message/unit/...)
      workspace.py              # .cognatesync/ layout and path resolution
      config.py                 # reading and writing config.yaml
      assets/
        glossary.py             # reading, writing, and validating the glossary
        messages.py             # reading, writing, and validating the message catalog
      extract/
        base.py                 # common models for extraction results (Unit, Violation)
        python_adapter.py       # ast + tokenize
        jinja2_adapter.py       # jinja2 lexer + html.parser
      audit/
        markers.py              # interpretation of cognate:skip / cognate:translate / cognate:id
        rules.py                # audit rule definitions (with codes)
        runner.py               # audit execution and aggregation
      rules/
        template.py             # AGENTS.md template
        agents_md.py            # generation and --check
      gate/
        runner.py               # local verification gate
      report/
        schemas.py              # stable schema for --json output
  tests/
    unit/
    integration/
    fixtures/
      sample_l1/                # compliant English-source sample (minimal Flask app)
      sample_l1_violations/     # fixture for injecting violations (or generation function)
  experiments/                  # existing experiments such as PLaMo verification
```

- console script: `cognatesync = cognatesync_cli.main:main`
- The package uses a `src/` layout and is developed with `pip install -e .`
- A structure assuming that `cognatesync_mcp` / `cognatesync_server` / `cognatesync_web` are added as sibling packages in M2

## 3. Dependencies and tools (M1-A)

| Type | Selection |
|---|---|
| Python | 3.12 |
| CLI | Click 8.x |
| Model validation | Pydantic v2 |
| YAML | PyYAML (safe_load) |
| Template analysis | Jinja2 3.x (lexer) + stdlib `html.parser` |
| Python analysis | stdlib `ast` + `tokenize` |
| Testing | pytest 8.x |
| Lint | ruff |
| ULID | Internal implementation (`ids.py`). Not an external dependency |

The translation HTTP client uses stdlib `urllib` in M1-B (the same approach as the existing `experiments/plamo_smoke_test.py`). No external services are required; network access occurs only during translation.

## 4. Asset schemas (the scope finalized in M1-A)

Layout of `.cognatesync/`:

```text
.cognatesync/
  config.yaml          # project settings
  glossary.yaml        # glossary
  messages/
    en.yaml            # L1 message catalog
    ja.yaml            # Japanese catalog (M1-B and later)
```

Minimal example of `config.yaml`:

```yaml
schema_version: 1
project_id: proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W
name: sample-inventory
source_lang: en
target_langs: [ja]
reference_stack: python-flask        # python-flask | node-express
i18n:
  function: t
  catalog_dir: locales
translation:
  engine: openai_compatible
  endpoint: http://192.0.2.20:1234/v1
  model: plamo-3-translate-31b-MLX-4bit
  api_key_env: PLAMO_API_KEY
  params: {}                         # エンジン固有の拡張パラメータ
```

`glossary.yaml` / `messages/en.yaml` follow the logical schema in Specification Draft Appendix A, and generated IDs use the format finalized at M0 (§3.3). V0-equivalent checks of schema, IDs, references, duplicates, and missing items are performed at load time with Pydantic + additional checks.

## 5. CLI specification (implementation scope of M1-A)

| Command | M1-A | Content |
|---|---|---|
| `cognatesync --version` | ✔ | Show version |
| `cognatesync init` | ✔ | Initialize `.cognatesync/` and config. `--stack python-flask|node-express`; `--hooks` installs the pre-commit hook |
| `cognatesync rules` | ✔ | Generate AGENTS.md. `--out`, `--stdout`, `--check` |
| `cognatesync glossary` | ✔ (minimal) | `lookup` / `add-term` / `add-message` / `list` |
| `cognatesync audit` | ✔ | Audit Python + Jinja2. `--json`, `--fast` |
| `cognatesync gate` | ✔ | `--stage precommit` (audit only). `--stage full` is M1-B |
| `cognatesync status` | ✔ (minimal) | Show an overview of configuration and assets |
| `mirror` / `verify` / `package` / `report` / `spec` / `serve` / `job` | M1-B and later | Provide only skeletons; unimplemented commands exit with code 1 |

- Exit codes use 0–7 from Specification Draft §6.1 as a common language. M1-A returns 0 (success), 1 (general failure), 2 (invalid input/configuration), 3 (unsupported syntax), and 4 (audit violation)
- `--json` output follows the stable schema in `report/schemas.py` (common keys: `schema_version` / `command` / `status` / `exit_code` / `summary` / `violations[]` / `unsupported[]`)
- Completes without a server or network

## 6. AGENTS.md generation (`cognatesync rules`)

- **Generation target**: `AGENTS.md` at the root of the L1 repository
- **Update method**: Do not overwrite the whole file; generate and update only the section between `<!-- cognatesync:rules:start -->` and `<!-- cognatesync:rules:end -->`. Outside the section is preserved as free-form text by the user (build commands, etc.)
- **Deterministic output**: Do not include timestamps (reproducibility A5). Instead, record `config_hash` / `glossary_hash` in comments
- **Content**:
  - The English conventions in Specification Draft Appendix C (comments/docstrings in English, `t("key")` required, identifiers follow the glossary, do not touch mirror/deployment versions, `# cognate:skip`, etc.)
  - How to use the i18n mechanism (`t("key")`, catalog location `locales/{lang}.json`)
  - English-side information from the glossary (term → identifier). Do not include Japanese originals (P4)
  - Explanation of markers (`cognate:skip` / `cognate:translate` / `cognate:id=cs_...`)
  - Specification of the reference stack (`python-flask` / `node-express`)
- **`--check`**: Compare the regenerated section with the section on disk; 0 if they match, 1 if not (treated as a violation by the gate). Testable thanks to deterministic output
- Note: AGENTS.md is an artifact of the "assistive aspect". The correctness of the generated content is ultimately guaranteed by the audit checks (V3 terminology consistency, etc.)

## 7. audit check items (M1-A)

### 7.1 Python

- **Hardcoded natural language**: Detect string literals not wrapped in `t("key")` that look like natural language (contain spaces, contain Japanese, etc.) → F1
- **Non-English comments/docstrings**: Detect non-English characters (Japanese, etc.) in comments and docstrings → F1
- **Unresolved message keys**: The key of `t("key")` does not exist in `messages/en.yaml` → F1
- **Unsupported syntax**: Syntax parsing fails, or extraction of protected parts such as f-string expressions fails → F2 (exit code 3)
- **Marker inconsistency**: Malformed `cognate:id=`, etc. → F1
- **t() usage**: Dynamic keys other than literal keys are warnings/violations

### 7.2 Jinja2 templates

- Hardcoded natural language in text nodes and attributes (`title` / `placeholder` / `alt` / `aria-label`) → F1
- Protection of `{{ }}` / `{% %}` (do not make expression parts translation targets)
- Do not silently pass through unsupported template syntax; report F2

### 7.3 Markers

- `# cognate:skip` (at the end of the same line, or on the immediately preceding line) explicitly excludes it from translation
- `# cognate:translate` makes it a translation target without relying on automatic classification
- `# cognate:id=cs_...` explicitly specifies the Translation Unit ID
- The exact syntax will be finalized in `markers.py` during M1-A implementation and documented in the README

### 7.4 Output

- Violations have codes (e.g., `CS-A001` hardcoded string, `CS-A002` non-English comment, `CS-A003` unresolved key, `CS-A004` marker inconsistency, `CS-A101` unsupported syntax)
- Each violation: code / file / line / type / message / recommended fix / (if any) unit ID
- `--json` uses the stable schema; `--fast` is a minimal check (syntax parsing + markers) for pre-commit use

## 8. Verification gate and hooks

- **`cognatesync gate --stage precommit`** (M1-A): Run `audit --fast` and return its exit code as is
- **`cognatesync gate --stage full`** (M1-B): Run `audit` → `mirror` → `verify` (V0–V5) in order and display package eligibility (actual L3 generation is performed by `package`, which checks the manifest)
- **pre-commit hook**: `cognatesync init --hooks` generates `.git/hooks/pre-commit`:

```sh
#!/bin/sh
exec cognatesync gate --stage precommit
```

- The hook is for early failure. Since it can be bypassed with `git commit --no-verify`, it is not counted as a guarantee. **The final basis of the guarantee is that `package` does not generate L3 without a manifest that passed V1–V6 (P7)**, and this is implemented in M1-B
- External CI is not required. GitHub Actions, etc. will be templated later only as optional additional means

## 9. Test plan

- **Unit tests**: ID generation and validation (format, sortability, uniqueness), model validation (V0-equivalent), workspace path resolution, Python extraction (comments/docstrings/strings/markers), Jinja2 extraction (text/attributes/protected expressions), audit rules (table-driven), determinism of AGENTS.md generation, `--check`, exit codes
- **Integration tests**: With `tests/fixtures/sample_l1/` (compliant English source), `init` → `rules` → `audit` 0 → `gate --stage precommit` 0. 4 with injected violations and 3 with syntax errors. Verify execution of the hook script
- **CLI tests**: Verify exit codes and the `--json` schema via subprocess (or Click CliRunner)
- **No network required**: M1-A does not call translation
- Coverage guideline: 80% or more for major modules

## 10. Task breakdown and execution order (M1-A)

| # | Task | Content | Dependency |
|---|---|---|---|
| T1 | Repository initialization | Local `git init`, `pyproject.toml`, `src/` layout, ruff/pytest settings, `.gitignore`, initial commit | — |
| T2 | core foundation | `ids.py` (ULID), `models.py`, `workspace.py`, `config.py`, `glossary.py`, `messages.py`, validation at load time | T1 |
| T3 | CLI skeleton | Click entry point, `--version`, exit code helpers, `--json` output, `init`, `status` | T2 |
| T4 | Python audit | `python_adapter.py`, `markers.py`, `audit/rules.py`, `runner.py`, fixtures | T2 |
| T5 | Jinja2 audit | `jinja2_adapter.py`, template violation rules | T4 |
| T6 | AGENTS.md generation | `rules/template.py`, `agents_md.py`, section markers, `--check` | T2, T3 |
| T7 | Verification gate | `gate/runner.py`, `--stage precommit`, `init --hooks`, hook execution tests | T4, T5, T6 |
| T8 | Finishing | README (quick start), command reference, test completion, demo run | T7 |

Execution order: T1 → T2 → (T3, T4) → T5 → T6 → T7 → T8.

## 11. M1-A Definition of Done

- [ ] `pip install -e .` succeeds and `cognatesync --version` works
- [ ] `cognatesync init --stack python-flask --hooks` generates `.cognatesync/` and the pre-commit hook (idempotent)
- [ ] `cognatesync rules` outputs the generated section of AGENTS.md, and `--check` judges deterministically
- [ ] `cognatesync audit` returns 0 on the compliant fixture, 4 with injected violations, and 3 on unsupported syntax
- [ ] `cognatesync audit --json` output follows the stable schema
- [ ] `cognatesync gate --stage precommit` correctly propagates the audit exit code
- [ ] The pre-commit hook runs on `git commit` (confirmed by test)
- [ ] All tests pass and complete without network access
- [ ] The README quick start works as documented

## 12. Risks and mitigations

| Risk | Mitigation |
|---|---|
| False positives from audit heuristics | Start with conservative rules and control explicitly with markers. Cover with table-driven tests |
| Complexity of Jinja2 parsing | Protect expression parts with the Jinja2 lexer and process HTML with `html.parser`. Unsupported syntax fails explicitly with F2 |
| Conflicts with user edits to AGENTS.md | Delimit the generated section with `cognatesync:rules:start/end` and preserve outside the section. `--check` compares only the section |
| Scope creep (MCP/Web) | Not implemented in M1-A. Only design CLI functions at the 7-tool granularity for M2 |
| Repository is not a git repository | Local `git init` in T1 (no remote required, D19) |
| Translation non-determinism (M1-B) | Ensured by V2/V3 checks and manifest recording (outside the scope of this plan) |

## 13. Outline of M1-B / M1-C (reference)

**M1-B**: Translation engine adapter (OpenAI-compatible, PLaMo configuration), translation unit ledger and rematching, `glossary` extraction, `mirror` (ja), `verify` (V0–V5), `package` (annotation removal, V7), `report`, `gate --stage full`, manifest. Demo: L1→L3 with a minimal Flask app.

**M1-C**: Node.js reference stack (TypeScript + Express + Nunjucks), Nunjucks adapter, the same pipeline, a three-layer experiment with 1–2 apps per language, translation model evaluation (D5, 80 units), and a report on technical blockers.

**Already verified items**: Real-machine verification of PLaMo 3 Translate (2026-12-15, `experiments/plamo_smoke_test.py`) confirmed that 7 normal cases and 5 error cases behave as the guide says. The M1-B translation adapter implementation reuses this.

---

*After approval of this plan, implementation starts from T1.*
