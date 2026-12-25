# CognateSync Detailed Specification

> English translation of the Japanese original: [CognateSync詳細仕様書_20261226.md](./CognateSync詳細仕様書_20261226.md).

- **Version**: 2026-12-20 (implementation-based)
- **Target implementation**: CognateSync 0.1.0 (latest commit at time of writing: `9d80ecc`)
- **Related documents**: `README.md`, `docs/plan/CognateSync仕様案_20261220.md`, `docs/plan/CognateSync開発報告書_20261220.md`, `docs/plan/CognateSync利用ガイド_20261226.md`

This document describes the specifications of configuration, assets, extraction, audit, translation, mirror, verification, packaging, CLI, server, and MCP, taking the **current implementation** as authoritative. For design background and experiment results, refer to the Development Report.

---

## 1. Overview

### 1.1 Purpose

CognateSync is an auditable multilingual source-generation framework that uses the English source (L1) as its sole source and generates a Japanese audit mirror (L2) and Japanese deployment (L3).

- Only English is placed in L1 (code, comments, docstrings, UI messages)
- Translation targets are comments, docstrings, natural language in templates, and message catalogs
- Translations are managed in a ledger, and changes, moves, and deletions are rematched
- Quality is ensured through audit, verification (V0–V8), and provenance (manifest)
- No external SaaS is used (translation uses an OpenAI-compatible API)

### 1.2 Three trees

| Tree | Default location | Role |
|---|---|---|
| **L1** | Project root | English source. The only editing target |
| **L2** | `../<root.name>-<lang>-mirror/` | Translated mirror. For verification |
| **L3** | `../<root.name>-<lang>-deploy/` | Translated deployment. For distribution |

### 1.3 Terminology

| Term | Meaning |
|---|---|
| Translation Unit | A single translation target unit. Comment, docstring, template text/attribute, or message. ID is `cs_<ULID26>` |
| Message Key | Key of the message catalog. Dotted lowercase, such as `app.title` |
| Ledger | Ledger of translation units (`.cognatesync/units/ledger.yaml`) |
| Override | Human-confirmed translation. `.cognatesync/overrides/<lang>.yaml`. Takes precedence over the ledger |
| Mirror | L2 tree. Source with translations applied + runtime catalog |
| Manifest | Provenance information of the package (`manifest.json` / `cognatesync-manifest.json`) |
| Source catalog | English message catalog (`.cognatesync/messages/en.yaml`) |
| Target catalog | Message catalog for the target language (`.cognatesync/messages/<lang>.yaml`) |

---

## 2. Package Structure and Dependencies

### 2.1 Structure

```text
src/cognatesync_core/
  __init__.py            # __version__ = "0.1.0"
  ids.py                 # prefixed ULID, message key validation
  models.py              # Pydantic v2 strict models
  workspace.py           # .cognatesync path definitions and discovery
  config.py              # config load/write/hash, canonical JSON
  placeholders.py        # {name} placeholder extraction
  assets/                # glossary / messages / ledger / overrides
  extract/               # registry / python_adapter / typescript_adapter /
                         # treesitter_typescript / template_html /
                         # jinja2_adapter / nunjucks_adapter / template_select
  audit/                 # rules / markers / runner
  rules/agents_md.py     # AGENTS.md generation and checking
  pipeline/              # units / rematch / tree
  translate/engine.py    # OpenAI-compatible engine
  mirror/                # runner / source_edit
  verify/runner.py       # V0–V8
  package/runner.py      # L3 generation and manifest
  gate/runner.py         # precommit / full
  report/                # schemas / store
  spec/runner.py         # Japanese specification → English instructions

src/cognatesync_cli/     # Click CLI (main.py + commands/*.py)
src/cognatesync_server/  # FastAPI + SQLite jobs + Web admin UI
src/cognatesync_mcp/     # stdio MCP server
tests/                   # unit / integration, fixtures (sample_l1 / sample_node)
experiments/             # scripts for evaluation, M3, realistic
docs/                    # design, reports, specifications
```

### 2.2 Dependencies (pyproject.toml)

- Runtime: `click>=8.1`, `pydantic>=2.5`, `PyYAML>=6.0`, `Jinja2>=3.1`, `fastapi>=0.115`, `uvicorn>=0.30`, `python-multipart>=0.0.9`, `mcp>=2.0`, `pathspec>=0.12`, `tree-sitter>=0.27,<0.28`, `tree-sitter-typescript>=0.23,<0.24`
- Development: `pytest>=8`, `ruff>=0.4`, `flask>=3`, `httpx>=0.27`
- Python >= 3.12
- Console scripts: `cognatesync`, `cognatesync-mcp`
- ruff: line-length 100, target py312, select E/F/I/UP/B (E501 ignored)

---

## 3. Workspace and Files

### 3.1 L1 Layout

```text
<root>/
  .cognatesync/
    config.yaml            # project settings
    glossary.yaml          # glossary
    messages/
      en.yaml              # English message catalog (source)
      ja.yaml              # Japanese message catalog (target)
    units/
      ledger.yaml          # translation ledger
    overrides/
      ja.yaml              # human-confirmed overrides (optional)
    reports/
      *.json               # verification, mirror, and package reports
    manifest.json          # manifest of the latest package (optional)
    jobs.db                # server job DB (optional, SQLite WAL)
  AGENTS.md                # rules block generated by the rules command
  docs/
    instructions.en.md     # output of the spec command (default)
  <app source>             # app/, tests/, locales/, etc.
```

### 3.2 Contents of L2 / L3

L2 (mirror):
- Copy of L1 (excluding excluded directories) + translations applied
- `locales/<lang>.json` (runtime catalog)
- `.cognatesync/mirror/units.json` (snapshot of translation units)
- `node_modules` and `.venv` are not bundled; if needed, provision them with `checks.setup_commands`

L3 (deployment):
- Copy of L2 (excluding excluded directories)
- Does not include `.cognatesync`
- Includes `cognatesync-manifest.json`
- `cognate:id=...` tracking annotations are removed
- `node_modules` and `.venv` are not bundled; if needed, provision them with `checks.setup_commands`

### 3.3 Excluded Directories

- Source discovery (`discover_source_files`): `.git` and `.cognatesync` are always excluded. When `scan.use_default_excludes` is true (default), `.venv`, `venv`, `node_modules`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `dist`, `build`, `target`, `.next`, `.nuxt`, `coverage`, `vendor`, `Pods`, `.gradle`, `.tox`, `.nox`, `.eggs`, `out`, `.cache`, `.parcel-cache`, `.turbo`, `.svelte-kit`, `.angular`, `bower_components`, and `*.egg-info` are excluded
- `scan.exclude` (gitignore-style patterns) is applied, and when `scan.respect_gitignore` is true (default), each directory's `.gitignore` is honored
- Source tree hash: applies the always-excluded directories, default excluded directories, `scan.exclude`, and `*.egg-info`. For compatibility with existing manifests, `.gitignore` and `scan.include` are not applied
- Mirror/package copying: the above plus `*.egg-info`. `node_modules` and `.venv` are not copied; if needed, provision dependencies with `checks.setup_commands`

### 3.4 Source File Types

| Kind | Extensions | Notes |
|---|---|---|
| Python | `.py` | Always scanned |
| Template | `.html` `.htm` `.jinja` `.jinja2` `.j2` `.njk` | Selected per file by extension (`.html`/`.htm` fall back to reference_stack) |
| Script | `.ts` `.tsx` `.js` `.jsx` `.mjs` `.cjs` | Scanned for all stacks |

### 3.5 Monorepo Projects (`.cognatesync/projects.yaml`)

`ProjectsManifest`:
- `schema_version`: int (default 1)
- `shared_glossary`: relative path (default `.cognatesync/glossary.yaml`); null disables shared terms
- `projects`: list of `ProjectSpec`

`ProjectSpec`:
- `name`: lowercase project identifier (`[a-z][a-z0-9_-]*`, unique)
- `path`: relative package path (no `..`, paths must not overlap)
- `depends_on`: list of project names (must exist and be acyclic)

- Each package path is an initialized CognateSync workspace (`.cognatesync/config.yaml`)
- Shared glossary terms are merged into each package glossary when loaded through a monorepo workspace (`Workspace(..., shared_glossary=path)`) or when `Workspace.discover()` finds the package under a projects manifest; a package term with the same ID takes precedence
- `topological_order(manifest)` returns dependencies before dependents
- `impacted_projects(manifest, changed_paths)` returns directly changed projects and their transitive dependents; changes to the shared glossary or projects manifest impact all projects, unrelated paths impact none
- `changed_paths_from_git(root, since)` returns `git diff --name-only <since>` plus untracked files
- `workspace_for_project(root, manifest, name)` builds the package `Workspace` with the shared glossary
- `select_projects(manifest, names=..., changed_files=...)` returns the selected projects in topological order
- CLI `projects` runs `list`, `graph`, `impact`, `audit`, `mirror`, `verify`, and `package` for selected packages (`--package NAME`, `--changed`, `--since REF`, `--changed-file PATH`); package commands run in dependency order and exit non-zero if any package fails

---

## 4. Configuration (`.cognatesync/config.yaml`)

`Config` is a Pydantic v2 strict model (`extra="forbid"`).

| Field | Type | Default | Description |
|---|---|---|---|
| `schema_version` | int | `1` | Schema version |
| `project_id` | str | — | `proj_<ULID26>`. Required |
| `name` | str | — | Project name. Required |
| `source_lang` | str | `en` | Source language |
| `target_langs` | list[str] | `["ja"]` | Target languages |
| `reference_stack` | `python-flask` \| `node-express` | `python-flask` | Reference stack |
| `i18n.function` | str | `t` | Message function name |
| `i18n.catalog_dir` | str | `locales` | Directory of the runtime catalog |
| `translation.engine` | str | `openai_compatible` | Engine type |
| `translation.endpoint` | str | `""` | Base URL of the OpenAI-compatible API |
| `translation.model` | str | `""` | Model ID |
| `translation.api_key_env` | str | `""` | Name of the environment variable holding the API key |
| `translation.params` | dict | `{}` | Engine-specific parameters |
| `translation.concurrency` | int | `1` | Number of concurrent translations (≥ 1) |
| `translation.retry.max_attempts` | int | `3` | Maximum attempts including the first (≥ 1) |
| `translation.retry.backoff_seconds` | float | `1.0` | Base seconds for exponential backoff (≥ 0) |
| `translation.checkpoint_every` | int | `50` | Number of completed units between ledger saves (≥ 1) |
| `translation.context_lines` | int | `2` | Source lines before and after a unit sent as surrounding context (≥ 0; 0 disables) |
| `translation.context_max_chars` | int | `400` | Maximum characters of surrounding context (≥ 0; 0 means no limit) |
| `translation.prompt_profile` | str | `default` | Prompt profile (`default` / `comment` / `ui` / `document`) |
| `translation.split_threshold` | int | `2000` | Long-text split threshold in characters (≥ 1; longer units are split) |
| `translation.tm_enabled` | bool | `true` | Enable the translation memory |
| `translation.tm_min_chars` | int | `40` | Minimum stripped source length eligible for the translation memory (≥ 0) |
| `checks.setup_commands` | list[str] | `[]` | Setup commands run in mirror/deploy before V5/V7 |
| `checks.v5_commands` | list[str] | `[]` | Build and test commands |
| `checks.v6_commands` | list[str] | `[]` | GUI test commands |
| `checks.v6_browser` | object \| null | `null` | Real-browser check |
| `checks.v6_scenarios` | list[object] | `[]` | Declarative Playwright E2E scenarios (URL, actions, assertions, screenshots) |
| `scan.include` | list[str] | `[]` | Gitignore-style patterns to include in scanning (empty means all) |
| `scan.exclude` | list[str] | `[]` | Gitignore-style patterns to exclude from scanning |
| `scan.respect_gitignore` | bool | `true` | Honor `.gitignore` files |
| `scan.use_default_excludes` | bool | `true` | Apply the default excluded directories |
| `scan.max_file_bytes` | int \| null | `null` | Skip files larger than this size (positive integer) |
| `scan.follow_symlinks` | bool | `false` | Follow symlinked directories |

Fields of `checks.v6_browser`:

| Field | Type | Default | Description |
|---|---|---|---|
| `command` | str | — | Server startup command (executed by the shell) |
| `url` | str | — | URL to check |
| `expect_text` | list[str] | `[]` | Strings that must appear in the HTML |
| `expect_scripts` | list[str] | `[]` | Unicode scripts (§7.4) that must appear in the HTML; empty means auto-detection from the target language |
| `lang` | str \| null | `null` | Expected value of the `<html lang>` attribute |
| `timeout_seconds` | float | `30.0` | Timeout for startup wait and page load |
| `executable_path` | str \| null | `null` | Chromium executable (optional) |

Fields of each `checks.v6_scenarios` entry:

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | str | — | Unique scenario name (required) |
| `url` | str \| null | `null` | Start URL (absolute, or relative to `checks.v6_browser.url`); falls back to `checks.v6_browser.url` |
| `command` | str \| null | `null` | Server startup command; falls back to `checks.v6_browser.command`. If neither is set, the URL must already be reachable |
| `steps` | list[object] | `[]` | Ordered actions (see below) |
| `expect_text` | list[str] | `[]` | Strings that must appear in the final page HTML (all languages) |
| `expect_scripts` | list[str] | `[]` | Unicode scripts (§7.4) that must appear in the final page HTML (all languages) |
| `lang` | str \| null | `null` | Expected `<html lang>` value (all languages) |
| `languages` | dict[str, object] | `{}` | Per-language expectations `{expect_text, expect_scripts, lang}`, appended to the base fields for that language |
| `timeout_seconds` | float \| null | `null` | Scenario timeout (falls back to `checks.v6_browser.timeout_seconds`, default 30) |
| `retries` | int | `0` | Extra attempts after a failed attempt (≥ 0) |
| `executable_path` | str \| null | `null` | Chromium executable (falls back to `checks.v6_browser.executable_path`) |
| `screenshot_on_failure` | bool | `true` | Save `failure-step-<n>.png` when a step fails |

Scenario step actions:

| `action` | Required fields | Behavior |
|---|---|---|
| `goto` | `url` | Navigate to the URL; relative URLs resolve against the scenario URL |
| `click` | `selector` | Click an element |
| `fill` | `selector`, `value` | Fill an input |
| `select` | `selector`, `value` | Select an option |
| `press` | `value` (`selector` optional) | Press a key on the element or page |
| `wait_for` | `selector` | Wait until the element is visible |
| `assert_text` | `text` or `text_by_lang` (`selector` optional) | Check the expected substring in the element's (or body's) inner text; `text_by_lang[language]` overrides `text` |
| `assert_visible` | `selector` | Wait for the element to become visible |
| `assert_url` | `value` | Check the substring appears in the current URL |
| `assert_script` | `text` or `text_by_lang` | Check the Unicode script in the page HTML (`script_present`) |
| `screenshot` | `path` | Save a full-page screenshot |

Every step also accepts `timeout_seconds` (overrides the scenario timeout). Language-specific assertion text uses `text_by_lang`. Screenshots are written under `<L1 workspace>/.cognatesync/scenarios/<language>/<scenario-name>/`; absolute paths and paths escaping that directory are rejected. A scenario opens its URL first, runs its steps in order, then checks the final page against the language expectations.

Keys used in `translation.params`:
- `mode`: `plain` (default) or `plamo_chat_template`
- `temperature` (default 0), `max_tokens` (default 1024), `stop` (list), `timeout` (default 600 seconds)
- `context`: string. Passed to `chat_template_kwargs.context` of `plamo_chat_template`

Hashes:
- `config_hash(config) = sha256(canonical_json(config.model_dump(mode="json")))`
- `canonical_json`: `json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))`
- `translation_config_hash` covers only `engine`, `endpoint`, `model`, `api_key_env`, `params`, and `prompt_profile`; execution settings (`concurrency`, `retry`, `checkpoint_every`) are excluded

---

## 5. Identifiers, Assets, and Hashes

### 5.1 IDs

- A generated ID is `prefix_` + a 26-character ULID (Crockford Base32, `0123456789ABCDEFGHJKMNPQRSTVWXYZ`)
- ULID regex: `^[0-7][0-9A-HJKMNP-TV-Z]{25}$`
- Prefixes: `proj` (project), `term` (term), `cs` (translation_unit), `job` (job), `man` (manifest)
- Validation regex: `^<prefix>_[0-7][0-9A-HJKMNP-TV-Z]{25}$`
- The first 10 characters of a ULID are a millisecond timestamp; the remaining 16 characters are 10 bytes of randomness

### 5.2 Message Keys

- Regex: `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$`
- Two or more segments; each segment consists of lowercase alphanumeric characters and underscores, starting with a lowercase letter

### 5.3 Glossary (`glossary.yaml`)

`Glossary`: `schema_version` (default 1), `project_id`, `terms: list[Term]`. Duplicate term ids are forbidden.

`Term`:
- `id`: `term_<ULID26>` (required)
- `source`: `dict[str, str]` (required, non-empty. Example: `{"en": "item"}`)
- `target`: `dict[str, str]` (default `{}`. Example: `{"ja": "品目"}`)
- `identifier`: str | null
- `status`: `draft` / `approved` / `review-required` (default `draft`)
- `note`: str | null

`glossary_hash` is the SHA-256 of the canonical JSON.

### 5.4 Message Catalog (`messages/<lang>.yaml`)

`MessageCatalog`: `schema_version`, `project_id`, `language`, `messages: list[MessageEntry]`. Duplicate keys are forbidden.

`MessageEntry`:
- `key`: message key (required)
- `text`: str (required)
- `placeholders`: list[str] (default `[]`). Must match the set of `{name}` and ICU arguments (`{count, plural, ...}`) extracted from `text`, or validation fails
- `status`: `draft` / `approved` / `review-required` (default `draft`)

`messages_hash` is the SHA-256 of the canonical JSON.

### 5.5 Ledger (`units/ledger.yaml`)

`Ledger`: `schema_version` (v2), `project_id`, `units: list[LedgerUnit]`. Duplicate unit ids are forbidden.

`LedgerUnit`:
- `id`: `cs_<ULID26>` (required)
- `kind`: string (`comment` / `docstring` / `string` / `template-text` / `template-attribute` / `message`, etc.)
- `path`: relative path from L1. For messages, `.cognatesync/messages/en.yaml`
- `structure_path`: str | null (structure path)
- `message_key`: str | null (message units only)
- `source_hash`: SHA-256 of the source text (`sha256:<hex>`)
- `source_text`: str (original source text; default `""`; recorded for translation memory and context)
- `status`: source status `new` / `changed` / `review-required` / `deleted` (default `new`)
- `translations`: `dict[lang, {lang, text}]` (per-language translations)
- `translation_statuses`: `dict[lang, status]` (`translated` / `approved`)
- `origins`: `dict[lang, {model, engine, config_hash, cache, tm_hash, tm_source}]` (`cache` is `hit` / `miss`)
  - `tm_hash`: translation memory key recorded when the translation was produced; the TM index is keyed by this stored value so configuration changes invalidate entries
  - `tm_source`: source text associated with the TM entry (or that produced the hit); null when the translation is not TM-eligible

Multiple target languages are retained simultaneously. `ledger_hash` is the SHA-256 of the canonical JSON.

v1 ledgers are auto-migrated to v2 on load (`current_translation` and the unit-level `status`/`origin` are mapped into that language's `translations`/`translation_statuses`/`origins`). Persisting the migration is done with `cognatesync ledger migrate`, which writes `.cognatesync/units/ledger.v1.bak.yaml` before rewriting (restore that backup over `ledger.yaml` to roll back).

### 5.6 Overrides (`overrides/<lang>.yaml`)

`OverrideFile`: `schema_version`, `project_id`, `language`, `entries: list[OverrideEntry]`. Duplicate unit_ids are forbidden.

`OverrideEntry`: `unit_id` (`cs_<ULID26>`), `text`, `note` (optional).

### 5.7 Manifest

`Manifest`:
- `schema_version` (default 1)
- `manifest_id`: `man_<ULID26>`
- `project_id`: `proj_<ULID26>`
- `source_commit`: str | null (git HEAD; null if not a git repository)
- `source_hash`: source tree hash (`sha256:<hex>`)
- `language`: target language
- `target_languages`: configured target language list
- `glossary_hash`: glossary hash
- `translation_memory_version`: ledger hash
- `translation_engine`: `{name, version, configuration_hash}`
- `generator_version`: version of CognateSync
- `checks`: `["V0", ..., "V8"]`
- `generated_at`: ISO-8601 (UTC)

### 5.8 Reports

`VerifyReport`: `schema_version`, `language`, `suite` (`predeploy` / `deploy` / `all`), `passed`, `checks: list[CheckResult]`, `generated_at`.

`CheckResult`: `id` (V0–V8), `name`, `passed`, `details: list[str]`.

Report files (`.cognatesync/reports/`):
- `mirror-<lang>.json` (mirror run from the CLI/job)
- `verify-<lang>-predeploy.json`
- `verify-<lang>-deploy.json`
- `verify-<lang>-<suite>.json` (verify job on the server; suite name)
- `package-<lang>.json` (`{language, deploy, manifest}`)

### 5.9 Source Tree Hash

- Scan L1 files in ascending `Path`-part order
- Exclusions: `.git`, `.cognatesync`, the default excluded directories (`scan.use_default_excludes`), `scan.exclude`, and `*.egg-info`
- `.gitignore` and `scan.include` are not applied (for compatibility with existing manifests)
- For each file, feed "relative path (UTF-8) + NUL + content + NUL" into SHA-256
- The result is `sha256:<hex>`

### 5.10 i18n Format Interoperability

- Supported formats: `gettext` (`.po`), `arb` (Flutter ARB), `xliff` (1.2 / 2.0), `i18next` (nested or flat JSON), `android` (`strings.xml`), and `ios` (`.strings`)
- Format names accept aliases (`po`, `xlf`, `i18next-json`, `strings-xml`, `apple-strings`, etc.); formats can also be detected from file names
- Imported keys are normalized to valid message keys (`inventory_title` -> `inventory.title`, camelCase splits into segments, single segments receive an `import.` prefix); duplicate keys after normalization are rejected
- Import computes `placeholders` (including ICU arguments) and merges entries into the language's YAML catalog:
  - Existing keys absent from the import are retained
  - New keys are appended with the requested `--status`
  - Existing keys whose text changed are updated (with the requested status); identical entries keep their status
  - `ImportSummary` reports `imported` / `added` / `updated` / `unchanged` / `retained`
- `import_catalog` / `export_catalog` and `cognatesync i18n import|export` read and write UTF-8 files
- When `--language` is omitted, the language is read from ARB `@@locale`, XLIFF `target-language` / `trgLang`, or gettext `Language:`; otherwise `source_lang` is used
- ICU MessageFormat arguments are extracted as placeholders and treated as protected tokens (`icu:<name>`) alongside `{name}`, Jinja placeholders, and backtick code spans

---

## 6. Source Extraction

### 6.1 File Discovery

`discover_source_files(workspace, scan=None)` returns `(python_files, template_files, script_files)`. When `scan` is omitted, it uses the `scan` section of `.cognatesync/config.yaml`; if the workspace is not initialized, it uses defaults.
- Discovery uses `os.walk(topdown=True)` and prunes excluded directories before descending
- `.git` and `.cognatesync` are always excluded. When `scan.use_default_excludes` is true, the default excluded directories are also excluded
- `scan.exclude` is applied, and when `scan.respect_gitignore` is true, each directory's `.gitignore` is honored
- When `scan.include` is non-empty, only matching files are targets
- Files larger than `scan.max_file_bytes` are skipped and recorded as `SkippedFile`
- `.py` → Python
- Template extensions → templates
- Script extensions → scripts (audited and collected for all stacks)
- Results are in ascending `Path`-part order

### 6.2 Python Extraction (`extract_python`)

- Parse with `ast.parse`. Failure is `unsupported` (`python-parse-error`)
- Extract comments with `tokenize`. Failure is `unsupported` (`python-tokenize-error`)
- Comments:
  - Ignore `#!` on the first line
  - Ignore technical comments beginning with `-*-`, `noqa`, `type: ignore`, `pragma: no cover`, `fmt:`, `ruff:`
  - Parse markers; invalid `cognate:id=...` goes into `marker_errors`
  - Comments with `cognate:skip` are not turned into units
  - If the body after removing markers is empty, it is not turned into a unit
  - kind=`comment`; unit_id is the ID from `cognate:id=` if present
- docstrings:
  - The string at the beginning of the body of Module / ClassDef / FunctionDef / AsyncFunctionDef
  - Markers are taken from the node's start line, end line, or the immediately preceding standalone line
  - Not turned into a unit if skipped. kind=`docstring`
- `t()` calls:
  - Detect `Call` nodes whose function name is `config.i18n.function`
  - First argument is a string literal → `MessageKeyUsage(key=...)`
  - Otherwise, or no arguments → `MessageKeyUsage(key=None, dynamic=True)`
- String literals:
  - Exclude docstrings, the first argument of `t()`, and f-string child elements
  - Ordinary strings have kind=`string`
  - For f-strings (`JoinedStr`), concatenated constant parts are treated as kind=`string` (excluded if empty)
  - Can be skipped with a marker
- Structure path:
  - Scope is `module` plus class/function names joined with dots
  - docstring is `<scope>/docstring`
  - Otherwise `<scope>/<kind>/<index>` (ordered by line and column within the same scope and kind)
- The unit's `text` is the source text as-is (comments are after marker removal)

### 6.3 TypeScript / JavaScript Extraction (tree-sitter)

- The default extraction uses tree-sitter (`tree-sitter-typescript`): the TSX grammar for `.tsx` / `.jsx` and the TypeScript grammar for the other script extensions. The registry's `typescript` adapter (§6.8) performs this dispatch
- The lexical scanner (`extract_typescript`) remains as the comparison baseline and fallback. Unit construction, marker handling, and `t()` detection are shared, so both produce identical results for valid sources
- Comments: `//`, `/* */`, `/** */` (JSDoc has kind=`docstring`)
- Technical comment prefixes: `eslint`, `@ts-`, `prettier-ignore`, `ts-ignore`, `istanbul ignore`, `c8 ignore`
- Marker parsing, skip, and unit_id are the same as in Python
- Strings: `'...'`, `"..."`, and constant parts of template literals (escape sequences pass through; strings inside `${}` are excluded)
- JSX text (TSX grammar only, kind=`jsx-text`): visible text becomes a unit; collection filters by natural language
- `t()` calls: literal → key, otherwise → dynamic. Declarations of `function t(` are excluded. Key strings are not turned into units
- Syntax errors are not silently ignored; they become `unsupported` (kind=`script-parse-error`)
- tree-sitter byte offsets are converted to character offsets for line/column computation (ASCII sources take a fast path)
- Mirror application (`apply_typescript_translations_treesitter`) replaces comments using tree-sitter byte ranges, falling back to the lexical implementation on syntax errors
- Structure path is `<kind>/<index>` (ordered by line and column)
- `strip_comments(source)` returns the string with comments replaced by whitespace (for V4; lexical implementation)

### 6.4 Template Extraction (Jinja2 / Nunjucks)

- The engine is selected per file by extension: `.njk` uses Nunjucks, `.jinja` / `.jinja2` / `.j2` use Jinja2, and `.html` / `.htm` fall back to `reference_stack`
- Jinja2 replaces `{{ }}`, `{% %}`, `{# #}` with `__COGNATESYNC_JINJA_<n>__` placeholders (preserving line count)
- Nunjucks protects `{{ }}`, `{% %}`, `{# #}` in its own way
- The shared HTML walker (`TemplateParser`) extracts the following:
  - Text nodes (kind=`template-text`)
  - Translatable attributes (kind=`template-attribute`): `title`, `placeholder`, `alt`, `aria-label`
  - Attribute values are ignored if the visible text is empty after removing markers/placeholders
- `cognate:skip` (template comment `{# ... #}` / `<!-- ... -->`) suppresses unit creation
- Structure path: element path + `text[i]` / `attr[name]`, etc.
- Content of inline `<script>` is extracted as an embedded language: after protection, the content is parsed with tree-sitter (TypeScript grammar) and comments / JSDoc / strings are returned as kind=`script-comment` / `script-docstring` / `script-string` units (lines and columns are mapped back into the template; `t()` key detection also works). Script syntax errors become `unsupported` (kind=`script-parse-error`)
- Template literals inside inline scripts become units but are not rewritten in the mirror (to preserve `${...}` interpolations)
- Content of inline `<style>` is not turned into units
- `t()` calls:
  - Within Jinja/Nunjucks syntax, from `t(...)`: if the first argument is a quoted string, it is a static key (kwargs allowed)
  - Otherwise it is a dynamic key (`dynamic=True`) and subject to CS-A005
- The template structure skeleton is generated by `structure_events` (for V4)

### 6.5 Collecting Translation Units (`collect_units`)

Collect the following from L1:

1. Python comments and docstrings (always)
2. Template text/attributes for which `is_natural_language(unit.text)` is true
3. Script comments and docstrings (all stacks); TSX JSX text (kind=`jsx-text`) when natural language
4. Comments and JSDoc inside inline `<script>` in templates (kind=`script-comment` / `script-docstring`) and natural-language strings (kind=`script-string`)
5. All messages in the source message catalog (`.cognatesync/messages/en.yaml`)

Message units:
- `kind="message"`, `file=".cognatesync/messages/en.yaml"`, `line=0`
- `structure_path="message/<key>"`, `message_key=<key>`
- `source_hash = text_hash(message.text)`

Protected tokens (`protected_tokens`):
- `{name}` placeholders
- `__COGNATESYNC_JINJA_<n>__`
- Backtick code spans `` `...` ``
- A `Counter` including occurrence counts
- Long-text splitting (`split_text`) never cuts inside a protected token span

Term pairs (`oriented_glossary`):
- If both `term.source` and `term.target` have the language, return pairs in that direction
- Reverse-direction definitions are also available

Context captured on each Python/script/template unit:
- `symbol`: nearest enclosing symbol name above the unit (`symbol_for`: `def` / `class` / `function` / `const` / `let` / `var` / arrow)
- `surrounding`: up to `translation.context_lines` lines before and after the unit, truncated to `translation.context_max_chars`
- `build_context(file, symbol, surrounding, base_context)` composes `file:`, `symbol:`, and `surrounding:` blocks; the optional `translation.params.context` is prepended

### 6.6 Rematching (`rematch`)

Input: current units (sorted by file, line, kind, structure_path, text) and the existing ledger. The following five stages:

1. **Explicit ID**: if the unit's `explicit_id` is in the ledger, match (duplicate use is ambiguous)
2. **Message key**: match if exactly one unused entry has a matching `message_key` (multiple → ambiguous)
3. **Path + structure path**: unused entry with matching `path` and `structure_path`
4. **Source hash + structure path**: matching `source_hash` and `structure_path`
5. **Source hash + kind**: matching `source_hash` and `kind`

No match:
- Create a new `LedgerUnit`. If ambiguous, status=`review-required`; otherwise `new`
- ID is `new_id("translation_unit")`

On match:
- `source_hash` changed: set `changed` when translations exist or status is not `new`, and clear `translations` / `translation_statuses` / `origins` for all languages
- Same: `deleted` / `changed` return to `new`
- Update `kind`, `path`, `structure_path`, `message_key`, `source_hash`

Finally, existing entries that did not match are set to `deleted` (those already `deleted` stay as they are). The ledger is sorted by ID.

The implementation indexes unused entries by `id`, `message_key`, `(path, structure_path)`, `(source_hash, structure_path)`, and `(source_hash, kind)`, making candidate lookup average O(1). Matched entries are removed from every index. Overall complexity, including sorting units and the ledger, is O(N log N).

### 6.7 Analysis Cache

Analysis results are cached under `.cognatesync/cache/`.

- **Extraction cache**: `.cognatesync/cache/extract/`. The key is the relative path + adapter key. The adapter key includes `reference_stack`, `i18n.function`, and the tool version (`CACHE_VERSION`). On read, the file content hash, adapter key, and cache version are validated; on mismatch, extraction is rerun.
- **Structure cache**: `.cognatesync/cache/structure/`. Normalized results for Python AST, template structure, and comment-stripped TS/JS are stored by content hash + adapter key + kind, shared between L1 and L2.
- **Ledger cache**: `.cognatesync/cache/ledger.json`. Validated by the ledger YAML content hash, `project_id`, and cache version, avoiding re-parsing YAML.
- `AnalysisContext` shares the source file list, extraction results, units, rematch results, glossary, message catalogs, and ledger across V0–V4. V1 audit, V2/V3 assignments, and V4 structural comparison use the same context.
- `audit`, `verify`, `mirror`, `package`, and `gate` accept `--no-cache` to disable the cache. To clear the cache, delete `.cognatesync/cache/`.
- Because the cache is under `.cognatesync`, it is not included in the source tree hash, mirror, or deployment.

### 6.8 Adapter Registry (`AdapterRegistry`)

- `cognatesync_core.extract.registry` provides `AdapterRegistry` and `LanguageAdapter`
- The default registry (`REGISTRY`) registers the following adapters:
  - Python (`.py`)
  - TypeScript (`.ts` / `.tsx` / `.js` / `.jsx` / `.mjs` / `.cjs`)
  - Jinja2 (`.html` / `.htm` / `.jinja` / `.jinja2` / `.j2`)
  - Nunjucks (`.html` / `.htm` / `.njk`)
- Adapter selection is by file extension. When multiple template adapters claim `.html` / `.htm`, an optional content detection hook (`detect`) wins, then the `reference_stack` fallback applies (the default `reference_stack` is unchanged)
- `register` / `unregister` add and remove adapters; re-registering the same name replaces it
- The core (`extract_source_file`, i.e. extraction through the analysis cache, and `glossary extract`) selects adapters via the registry, so new adapters can be added without core changes
- Cache keys (`adapter_key_for`) are unchanged; existing extraction results and caches remain valid

---

## 7. Audit

### 7.1 Execution (`run_audit`)

1. Read config / glossary / source message catalog (empty if the catalog is missing)
2. Discover source files
3. Extract Python, templates, and scripts
4. Apply rules
5. When `fast=False`, if AGENTS.md exists and the generated block is stale, CS-A006
6. Sort violations by `(file, line, code)` and unsupported by `(file, line, kind)`

`AuditResult.summary()`: `files_scanned`, `units`, `message_keys`, `violations`, `unsupported`, `skipped_files`.

### 7.2 Rules

| Code | Name | Condition |
|---|---|---|
| `CS-A001` | Hard-coded natural language | kind is `string` / `template-text` / `template-attribute` and the natural-language judgment is true |
| `CS-A002` | Non-source-language text | kind is `comment` / `docstring` / `script-comment` / `script-docstring` / `script-string` / `jsx-text` and contains a script outside the source language profile (§7.4) |
| `CS-A003` | Unresolved message key | static key of `t()` is not in the source catalog |
| `CS-A004` | Invalid marker | ID of `cognate:id=` is not `cs_<ULID26>` |
| `CS-A005` | Dynamic message key | key of `t()` is not a literal |
| `CS-A006` | AGENTS.md is stale | generated block exists and does not match the current config/glossary |
| `CS-A101` | Unsupported syntax | parse/tokenize/template errors, etc. |

- Template text/attribute use **strict judgment**; Python/TS `string` uses normal judgment
- `script-string` (inside inline scripts) and `jsx-text` are translation targets, so natural language does not trigger CS-A001
- `unsupported` is `ExitCode.UNSUPPORTED` (3); violations are `ExitCode.AUDIT_VIOLATION` (4)

### 7.3 Natural Language Detection (`is_natural_language`)

Input `text`:
1. If empty after strip, False
2. If it contains non-ASCII letters (accented Latin, Han, Hangul, etc.; §7.4), True
3. If URL (`scheme://...`), MIME (`type/subtype`), or a leading SQL keyword, False
4. If it starts with `/`, `./`, `../`, `~/`, or `\`, False
5. Build the string with Jinja placeholders (`__COGNATESYNC_JINJA_n__`) removed
6. Build `stripped` with `{name}` placeholders removed. If empty, False
7. **strict**: True if `stripped` contains two or more Latin letters (single-character symbols B/W are allowed)
8. If Jinja placeholders are present and `stripped` contains two or more Latin letters, True
9. If `{name}` placeholders are present and `stripped` contains two or more Latin letters, True
10. If MIME or `name=value` format, False
11. If there is no whitespace: True if it ends with `.!?` and contains Latin letters
12. Otherwise: True if there is at least one English word of two or more characters

SQL keywords: SELECT / INSERT / UPDATE / DELETE / CREATE / DROP / ALTER / WITH / PRAGMA / VACUUM / ATTACH / DETACH / BEGIN / COMMIT / ROLLBACK / SAVEPOINT / RELEASE / EXPLAIN / REINDEX / ANALYZE / VALUES / REPLACE / TRUNCATE / SET / SHOW / DESCRIBE / USE / CALL / GRANT / REVOKE.

### 7.4 Language Profiles (`langdetect`)

- Unicode script ranges detect a character's script (Latin / Greek / Cyrillic / Armenian / Hebrew / Arabic / Devanagari / Thai / Hiragana / Katakana / Han / Hangul)
- `LANGUAGE_PROFILES`: scripts allowed per language (ja = Hiragana, Katakana, Han, Latin; ko = Hangul, Han, Latin; fr = Latin; unknown languages default to Latin)
- `is_source_language_text(text, lang)`: true when every letter script fits the profile (ASCII text takes a fast path)
- `contains_target_language(text, lang)`: whether a page shows the target language. ja is signaled by Han, Hiragana, or Katakana; ko by Hangul (Han is shared by Japanese, Chinese, and Korean); Latin-script languages (fr, etc.) fall back to non-ASCII Latin letters such as accents
- `script_present(text, script)`: for explicit expectations; unknown script names are errors
- `has_non_ascii_letters(text)`: non-ASCII letter detection (used for the early True in `is_natural_language`)
- When precision matters, configure `checks.v6_browser.expect_scripts` / `expect_text` / `lang` explicitly

### 7.5 Markers

- `cognate:skip` — do not make that unit a target of translation or audit
- `cognate:translate` — make an ambiguous string a translation target (for unit creation judgment)
- `cognate:id=cs_<ULID26>` — explicitly specify the Translation Unit ID
- Format: `cognate\s*:\s*(skip|translate|id\s*=\s*([A-Za-z0-9_]+))`
- A comment on the same line and a standalone-line comment also apply to the node on the following line
- Invalid IDs produce `MarkerError` → CS-A004
- In templates, use `{# ... #}` or `<!-- ... -->` comments

### 7.6 AGENTS.md

- Start/end markers: `<!-- cognatesync:rules:start -->` / `<!-- cognatesync:rules:end -->`
- Contents: localization rules, reference stack, glossary table (English terms and identifiers), marker explanations
- Includes config_hash / glossary_hash. No timestamp (for reproducibility)
- In an existing file, only the generated block is replaced; everything else is preserved
- `--check` checks for a match. `is_stale` is True only when the block exists and does not match
- If AGENTS.md does not exist, it is not considered stale

---

## 8. Translation Engine (`OpenAICompatibleEngine`)

- Enabled when `translation.engine` is `openai_compatible` / `openai-compatible` / `openai`
- If `endpoint` does not end with `/chat/completions`, append it
- Request:
  - `model`: `translation.model`
  - `messages`:
    - `plain` mode: a `system` message with the prompt-profile instruction (plus the request context, if present) followed by a `user` message with the text
    - `plamo_chat_template` mode: a `user` message with the text only
  - `temperature`: `params.temperature` (default 0)
  - `max_tokens`: `params.max_tokens` (default 1024)
  - `stop`: `params.stop` (if present)
  - `chat_template_kwargs` (when `mode == "plamo_chat_template"`): `target_lang`, `source_lang`, `context` (if the request has context), `glossary` (if present), `form` (if present), `symbol` (if present), `file` (if present)
- Prompt profiles (`translation.prompt_profile`): `default`, `comment`, `ui`, `document`; `prompt_instruction(profile, target_lang)` selects the instruction line
- Long text: when `split_threshold > 0` and `len(text) > split_threshold`, `translate` splits the text with `split_text` (paragraph → line → sentence → hard cut, never splitting a protected token), translates each chunk and reassembles the result with `join_chunks`
- API key: the environment variable named by `api_key_env`. Error if not set
- HTTP header: `Authorization: Bearer <key>` (if a key exists)
- Timeout: `params.timeout` (default 600 seconds)
- When `finish_reason == "length"`, retry once with `max_tokens` doubled
- `finish_reason != "stop"` is an error
- `config_hash()` is `translation_config_hash(config)` (SHA-256 of canonical JSON; `concurrency`, `retry`, and `checkpoint_every` are excluded; `prompt_profile` is included)
- Exceptions are `TranslationError` (exit code 6 in the CLI)
- `TranslationError.retryable` is true for HTTP 429/5xx and network errors, and false for other 4xx responses and invalid responses
- `translate_with_retry(engine, request, retry)` retries `retryable=True` errors with `backoff_seconds * 2^attempt`; used by mirror and spec

---

## 9. Mirror (L2)

### 9.1 Execution Conditions

- `language` is in `config.target_langs`
- Audit (`run_audit`, fast=False) has violations 0 / unsupported 0. If not, `AuditBlockedError`

### 9.2 Process

1. Collect translation target units (`collect_units`)
2. Rematch with the ledger (`rematch`)
3. Get term pairs (`oriented_glossary`)
4. Read overrides (`overrides/<lang>.yaml`) and the target-language catalog
5. Build a dictionary of messages with `status == approved` from the target-language catalog
6. For each unit, determine the translation in the following priority:
   1. **Override** (unit ID match) — protected token validation, per-language status=`approved`, origin=`override`/`hit`, `overridden++`
   2. **Approved message catalog** (message unit and approved) — protected token validation, per-language status=`approved`, origin=`message-catalog`/`hit`, `catalog_approved++`
   3. **Existing translation** (the language's `translations[lang]` in the ledger) — reuse, `reused++`
   4. **Translation memory** (when `tm_enabled`) — look up the current TM key in the index built from ledger origins' recorded `tm_hash`; on a hit, protected token validation, per-language status=`translated`, origin engine=`translation-memory`/`cache="hit"` with `tm_hash`/`tm_source`, `tm_hits++`
   5. **Engine translation** — translate each distinct `(text, kind)` once and fan out; protected token validation, per-language status=`translated`, origin=`engine`, `translated++`, with duplicates counted in `deduplicated++`. The request carries `file`, `symbol`, `context` (built by `build_context`), and `prompt_profile`; the engine's `split_threshold` is set from `translation.split_threshold`
   - Units with source status `review-required` are skipped and `review_required++`
7. Save the ledger (atomic write; periodic saves every `checkpoint_every` completed units)
8. Write out the target-language catalog (in the key order of the source catalog, only entries that have translations; status is approved if approved, otherwise draft)
9. Generate the L2 tree:
   - Copy L1 (excluded directories. `node_modules` and `.venv` are not copied)
   - Apply comments/docstrings/strings (including JSX text) with `apply_python_translations` / `apply_typescript_translations_treesitter`
   - Apply templates (including inline `<script>` comments/strings) with `apply_template_translations`
   - Generate `locales/<lang>.json` (`{"messages": [{"key", "text"}]}`)
   - Generate `.cognatesync/mirror/units.json` (snapshot of the ledger)
10. Result: `MirrorResult(language, mirror_path, translated, reused, review_required, ledger, overridden, catalog_approved, deduplicated, tm_hits)`

### 9.3 Protected Token Validation

`validate_translation(source, translation)` raises `TranslationError` if the `protected_tokens` counters do not match. Targets are `{name}`, Jinja placeholders, and backtick code spans.

### 9.4 Default Paths and Constraints

- L2 default: `workspace.root.parent / f"{workspace.root.name}-{language}-mirror"`
- Error if the output destination is the same as the L1 root
- CLI/server save a `mirror-<lang>.json` report

### 9.5 Resolving review-required

- Save an override or approve in the Web admin screen's "Translation Units"
- Or add an approved entry to the target-language catalog
- Running `mirror` again prioritizes overrides/approved entries

### 9.6 Concurrent Translation and Checkpointing

- Use `ThreadPoolExecutor` with `translation.concurrency` workers; only engine calls run in workers. The ledger is updated in the main thread, and file/template/message translations are applied in assignment order.
- Translate each distinct `(text, kind)` once and fan out the result. The primary unit gets origin cache=`miss`, duplicates get `hit`, and `deduplicated` is incremented.
- Retry `retryable=True` `TranslationError` with exponential backoff according to `translation.retry.max_attempts` and `translation.retry.backoff_seconds`. HTTP 429/5xx and network errors are retryable; other 4xx responses and invalid responses are not.
- Save the ledger atomically every `translation.checkpoint_every` completed units. On failure, save completed translations and re-raise the exception. A rerun reuses the saved translations.
- `write_ledger` writes a temporary file and uses `os.replace`.
- `MirrorResult` includes `deduplicated`, and the CLI mirror summary includes it.

### 9.7 Translation Memory (TM)

- TM entries live in the ledger; no separate TM file is kept.
- Key (`tm_key`): SHA-256 of canonical JSON covering the source text, source/target languages, `engine`, `model`, `prompt_profile`, and, when supplied, the unit `kind` and sorted glossary pairs.
- A successful non-TM translation records `origins[lang].tm_hash` (the key under the configuration that produced it) and `tm_source` when the source text is TM-eligible (`len(text.strip()) >= tm_min_chars`).
- The index for a mirror run is keyed by each ledger unit's recorded `tm_hash`; lookups use the current `tm_key`. Changing the model, engine, prompt profile, kind, or glossary therefore invalidates old entries without deleting them.
- A TM hit records engine=`translation-memory`, cache=`hit`, `tm_hash`, and `tm_source` in `origins[lang]`, validates protected tokens, and is counted in `MirrorResult.tm_hits`.
- `tm_enabled: false` leaves existing translations reusable, but no TM lookups or hits occur.

---

## 10. Verification (V0–V8)

`run_verify(workspace, language, mirror_path=None, suite="predeploy", deploy_path=None)` returns a `VerifyReport`.

### V0: Asset integrity (`asset integrity`)

- config / glossary / source catalog / target catalog / ledger can be loaded
- Ledger's `project_id` matches config
- Ledger's `message_key` exists in the source catalog
- Mirror directory exists
- Mirror has `locales/<lang>.json`
- Fails if the source catalog is non-empty and the target catalog is empty

### V1: Translation coverage (`translation coverage`)

- Fast audit (`fast=True`) has no violations / unsupported
- For all units, the target language's `translation_statuses[lang]` is `translated` or `approved`, and that language's translation exists and is non-empty
- Source status `review-required` fails
- All keys in the source catalog have non-empty translations in the target catalog
- Extra keys in the target catalog fail

### V2: Protected tokens (`placeholder protection`)

- For all units whose translation is in the target language, `protected_tokens` matches the source

### V3: Glossary consistency (`glossary consistency`)

- For term pairs (source → target), if the unit's source text contains the source term (case-insensitive), the translation must contain the target term

### V4: Structural equivalence (`structural equivalence`)

- Python: compare the AST from `ast.parse`. Module/class/function leading docstrings are normalized to `<DOCSTRING>`
- Templates: compare template structure events; inline `<script>` content is included as its `normalize_script` form and `<style>` content as-is
- Scripts: code matches after `normalize_script` (comments and JSX text become spaces, quoted strings keep only their quotes, and template literals keep only their interpolations); falls back to `strip_comments` on syntax errors
- Fails if a file is missing in the mirror, on parse errors, or on structural mismatch

### V5: Build and tests (`build and tests`)

- If `checks.setup_commands` is non-empty, run it in L2 before V5 (`COGNATESYNC_LANG=language`, `COGNATESYNC_SOURCE_ROOT=<L1 root>`); skip when empty
- Run `checks.v5_commands` in L1 (`COGNATESYNC_LANG=source_lang`) and L2 (`COGNATESYNC_LANG=language`)
- Each command runs in the shell, timeout 600 seconds, `PYTHONDONTWRITEBYTECODE=1` set by default
- Fails if commands are not configured

### V6: Target-language GUI (`target-language GUI`)

- `_gui_errors(language, mirror, config, "V6(L2)", workspace=workspace)`:
  - If `v6_commands` is present, run it (`COGNATESYNC_LANG=language`)
  - If none of `v6_commands`, `v6_browser`, or `v6_scenarios` is present, fail
  - If `v6_browser` is present, perform a real browser check
  - If `v6_scenarios` is present, run each configured scenario
- Browser check:
  - Start the server command in the shell (cwd = mirror, `COGNATESYNC_LANG` set)
  - Poll for up to `timeout_seconds` until the URL responds (<500)
  - Open the URL with Playwright Chromium (headless, `executable_path` optional) and wait for `networkidle`
  - Each `expect_text` string must be included in the HTML
  - If `expect_scripts` is set, each script (§7.4) must be included in the HTML
  - Otherwise auto-detect with `contains_target_language(html, lang)`: ja is signaled by Han, Hiragana, or Katakana; ko by Hangul; Latin-script languages (fr, etc.) by non-ASCII Latin letters
  - If `lang` is set, the `<html lang>` attribute (`document.documentElement.lang`) must match
  - On exit, send SIGTERM to the server's process group (kill if necessary)
- Scenario runner (`checks.v6_scenarios`):
  - Resolve the start URL, server command, timeout, and browser executable from the scenario, falling back to `v6_browser`
  - Start the server command (if any) in the scenario root directory, wait for the URL, then launch headless Playwright Chromium
  - Open the start URL once, execute `steps` in order (each step has its own timeout), and take screenshots on `screenshot` steps
  - After the steps, validate `expect_text`, `expect_scripts`, and `lang` (base fields plus the current language's `languages` entry)
  - On failure, report the scenario name, step number, action, and error detail; capture `failure-step-<n>.png` when `screenshot_on_failure` is enabled
  - Retry a failed scenario up to `1 + retries` attempts
  - Existing project E2E tests remain usable through `v6_commands` and run alongside scenarios

### V7: Deployment integrity (`deployment integrity`)

- L3 directory exists
- `.cognatesync` does not exist in L3
- `cognate:id=` tracking annotations do not remain in L3 source (including templates)
- `cognatesync-manifest.json` exists and is valid
  - `project_id` / `language` match
  - `checks` includes V0–V6
- If `checks.setup_commands` is non-empty, run it in L3 before V5 (`COGNATESYNC_LANG=language`, `COGNATESYNC_SOURCE_ROOT=<L1 root>`)
- Run `v5_commands` in L3 (`COGNATESYNC_LANG=language`)
- Run GUI checks (`v6_commands` / `v6_browser` / `v6_scenarios`) in L3 (scenario screenshots use the L1 workspace as their root)

### V8: Provenance and reproducibility (`provenance and reproducibility`)

- Workspace `.cognatesync/manifest.json` exists and is valid
- `project_id` / `language` match
- `source_hash` matches the current L1 source tree hash
- `glossary_hash` matches the current glossary
- `translation_engine.configuration_hash` matches the current translation settings
- `translation_memory_version` matches the current ledger hash
- `generated_at` is ISO-8601
- `checks` includes V0–V8
- `generator_version` is non-empty

### Suites and Reports

- `suite="predeploy"`: V0–V6
- `suite="deploy"`: V7–V8
- `suite="all"`: all
- The CLI saves `verify-<lang>-predeploy.json` / `verify-<lang>-deploy.json`
- Verification failure exit code 5

---

## 11. Package (L3) and Manifest

### 11.1 Process (`run_package`)

1. `language` is in `target_langs`
2. Determine the L2 path (default `../<root.name>-<lang>-mirror`)
3. **Re-verify V0–V6** and save `verify-<lang>-predeploy.json`
4. If it fails, `PackageBlockedError(stage="predeploy")` (exit code 5)
5. Determine the L3 output destination (default `../<root.name>-<lang>-deploy`). Error if same as the L1 root
6. Delete the existing L3 and copy L2 (excluded directories. `node_modules` and `.venv` are not copied)
7. Remove `cognate:id=` tracking annotations from L3 `.py` / `.html` / `.htm` / `.jinja` / `.jinja2` / `.j2`
8. Generate the manifest:
   - `manifest_id = man_<ULID26>`
   - `source_commit = git HEAD` (null if absent)
   - `source_hash = source_tree_hash(workspace)`
   - `glossary_hash`
   - `translation_memory_version = ledger_hash`
   - `translation_engine = {name: model or engine, version: model or "", configuration_hash}`
   - `generator_version = __version__`
   - `checks = ["V0", ..., "V8"]`
   - `generated_at = UTC ISO-8601`
9. Write the manifest to `.cognatesync/manifest.json` and `cognatesync-manifest.json` (L3)
10. **Run V7–V8** and save `verify-<lang>-deploy.json`
11. Remove L3 caches (`.pytest_cache` / `__pycache__` / `.ruff_cache` / `.mypy_cache`)
12. If it fails, `PackageBlockedError(stage="deploy")`
13. Save `package-<lang>.json` (`{language, deploy, manifest}`)

### 11.2 Important Points

- Do not include `.cognatesync` in L3
- `cognatesync-manifest.json` is required in L3
- `package` does not generate L3 unless V0–V6 pass (P7 gate)
- Tracking annotations are removed from `.py` / `.html` / `.htm` / `.jinja` / `.jinja2` / `.j2` / `.njk` / `.ts` / `.tsx` / `.js` / `.jsx` / `.mjs` / `.cjs`

---

## 12. Gate (`cognatesync gate`)

### `--stage precommit` (default)

- Fast audit (`run_audit(workspace, fast=True)`) only
- Exit code is the audit result (0 / 3 / 4)

### `--stage full`

1. If target languages are empty, input error (2)
2. Audit (fast=False). If there are violations/unsupported, exit with that exit code
3. Run mirror (`target_langs[0]`). `TranslationError` is exit code 6
4. Run V0–V6 and save `verify-<lang>-predeploy.json`
5. 0 if passed, 5 if failed. The summary includes `package_eligible`
- Does not generate L3 itself (`package` handles it)

---

## 13. spec Command

### 13.1 Process (`run_spec`)

- Input: Markdown in the specification language
- `source_lang` (the specification language) is the argument `language` or `config.target_langs[0]` (fallback `ja`)
- Translation direction: specification language (`source_lang`) → source language (`target_lang` = `config.source_lang`)
- Engine: `create_engine(config.translation)` (replaceable via argument)
- Term pairs: `oriented_glossary(glossary, source_lang, target_lang)`
- Translation function:
  - If the text contains no characters of the specification language (§7.4), return it as-is
  - If it does, request the engine with `kind` (`document` / `message`)
  - If the set of `{name}` placeholders changes, `TranslationError`
- Markdown conversion (`_translate_markdown`):
  - Keep code fences (triple backticks) as-is
  - Translate headings, list items, and paragraphs
  - **Do not translate inline code (backticks); preserve it** (`_translate_preserving_code`)
  - Count blocks

### 13.2 Message Extraction

- Target quotes: 「」、『』、“” (backticks excluded)
- Only those containing characters of the specification language (§7.4)
- Same text only the first time, in order of appearance
- Registration:
  - If there is corresponding text in the existing target-language catalog, reuse its key
  - New entries are assigned in order starting from `spec.message.m001`, skipping existing keys
  - English text is translated by the engine (`kind="message"`), status=`draft`
  - Specification-language text stays as the source, status=`approved`
  - Placeholders are registered via `extract_placeholders`
- `--prune`: remove `spec.message.*` entries from the source- and specification-language catalogs that do not exist in the current specification

### 13.3 Terms (`--terms`)

- YAML is a list under `terms:` or a bare list
- Each item: the specification-language key (`ja`, etc.), `en` (the source-language key), `identifier` (optional), `note` (optional)
- Existing (source-language, specification-language) pairs are not added
- New ones are added as `Term(id=new_id("term"), status="draft")`

### 13.4 Output (`docs/instructions.en.md`)

Required 11 headings:

1. Scope and non-goals
2. Functional requirements
3. Screens and navigation
4. Data model
5. Application structure
6. Localization architecture
7. Message catalog references
8. Comment and docstring rules
9. Validation and error handling
10. Tests and acceptance checks
11. CognateSync packaging requirements

- `Application structure` / `Tests` add stack-specific content:
  - `python-flask`: Flask 3 + Jinja2 3 + pytest, app/, app/templates/, tests/, `python -m pytest -q tests`
  - `node-express`: Express 5 + Nunjucks 3 + TypeScript (strict, nodenext, commonjs), src/, src/templates/, tests/, `tsc -p tsconfig.json`, `node --test`
  - Test conventions: pass in both the source and specification languages, compare `t("key")`, compare HTML with `markupsafe.escape`, do not depend on differences in 404 response format, Nunjucks empty-array truthiness (`items|length > 0`), `data-testid` and JSON state API
- In `Message catalog references`, list `- \`<key>\`: <source-language text>`

### 13.5 Results and Exit Codes

- `SpecResult`: `output_path`, `translated_blocks`, `messages_added`, `terms_added`, `pruned`, `pruned_keys`, `messages`, `terms`
- CLI summary: `output`, `translated_blocks`, `messages_added`, `terms_added`, `pruned`
- `TranslationError` → 6, `ValidationError` / `OSError` / `ValueError` → 2

---

## 14. CLI Reference

### 14.1 Command List

| Command | Main options | Purpose |
|---|---|---|
| `init` | `--stack python-flask|node-express`, `--name`, `--hooks`, `--json` | Initialize workspace. Create config / glossary / en and ja catalogs. `--hooks` installs `cognatesync gate --stage precommit` as a git pre-commit hook |
| `spec` | `--input`, `--out`, `--terms`, `--lang`, `--prune`, `--json` | Japanese specification → English instructions; register messages and terms |
| `rules` | `--out`, `--stdout`, `--check`, `--json` | Generate, display, and check AGENTS.md |
| `audit` | `--json`, `--fast` | Audit. `--fast` skips the AGENTS.md check |
| `gate` | `--stage precommit|full`, `--json` | Gate |
| `ledger migrate` | `--dry-run`, `--json` | Migrate a v1 ledger to the per-language v2 schema (with backup) |
| `glossary lookup` | query, `--json` | Term lookup (partial match on source / target / identifier, case-insensitive) |
| `glossary add-term` | `--en`, `--ja`, `--identifier`, `--note`, `--status`, `--json` | Add a term |
| `glossary add-message` | `--key`, `--text`, `--status`, `--json` | Add a message to the source catalog (error if the key exists) |
| `glossary list` | `--json` | List terms and source messages |
| `glossary extract` | `--json` | Report used / unresolved / unused / dynamic keys |
| `i18n import` | `--format`, `--input`, `--language`, `--status`, `--json` | Import an external i18n file and merge it into the YAML catalog |
| `i18n export` | `--format`, `--output`, `--language`, `--json` | Export a YAML message catalog to an external i18n format |
| `projects list` | `--json` | List monorepo packages and the shared glossary |
| `projects graph` | `--json` | Show the project dependency graph and topological order |
| `projects impact` | `--changed`, `--since`, `--changed-file`, `--json` | Show packages impacted by changed paths |
| `projects audit` | `--package`, `--changed`, `--since`, `--changed-file`, `--fast`, `--no-cache`, `--json` | Audit selected packages |
| `projects mirror` | `--package`, `--changed`, `--since`, `--changed-file`, `--lang`, `--no-cache`, `--json` | Generate L2 mirrors for selected packages |
| `projects verify` | `--package`, `--changed`, `--since`, `--changed-file`, `--lang`, `--suite`, `--no-cache`, `--json` | Verify selected packages |
| `projects package` | `--package`, `--changed`, `--since`, `--changed-file`, `--lang`, `--no-cache`, `--json` | Package selected packages |
| `status` | `--json` | Settings, languages, term count, message count |
| `mirror` | `--lang`, `--out`, `--json` | Generate L2 |
| `verify` | `--lang`, `--mirror`, `--suite predeploy|deploy|all`, `--deploy`, `--json` | Verification |
| `package` | `--lang`, `--mirror`, `--out`, `--json` | Generate L3 |
| `report` | `--json` | List manifests and reports |
| `serve` | `--host`, `--port`, `--token`, `--viewer-token`, `--operator-token`, `--workspace NAME=PATH`, `--workers`, `--cost-per-million-tokens` | REST API + Web admin UI |
| `job list` | `--limit`, `--status`, `--json` | List jobs |
| `job status <id>` | `--json` | Job status |
| `mcp` | — | stdio MCP server |
| `--version` | — | Show version |

### 14.2 JSON Output

Structure of `make_result`:

```json
{
  "schema_version": 1,
  "command": "audit",
  "status": "ok | violation | failed | unsupported | error | blocked",
  "exit_code": 0,
  "summary": {},
  "violations": [],
  "unsupported": [],
  "data": {}
}
```

- `data` is included depending on the command (it may not be included)
- `violations` / `unsupported` dump models

### 14.3 Exit Codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | General error |
| 2 | Input/config error |
| 3 | Unsupported syntax |
| 4 | Audit violation |
| 5 | Verification failure |
| 6 | Translation engine failure |
| 7 | Job control error |

### 14.4 Workspace Discovery

- The CLI uses `Workspace.discover()` to look for `.cognatesync/config.yaml` from the current directory up to the parent directories
- Error if not found

---

## 15. Server (REST API / Web Admin UI / Jobs)

### 15.1 Startup

- `create_app(workspace, token=None, start_worker=True, workspaces=None, workers=1, tokens=None, cost_per_million_tokens=0.0)`
- `serve` command: host default `127.0.0.1`, port default `8000`, `--workers` default `1`, `--workspace NAME=PATH` repeatable for extra workspaces
- Tokens: `--token` (admin) or `COGNATESYNC_SERVER_TOKEN`; `--viewer-token` or `COGNATESYNC_SERVER_VIEWER_TOKEN`; `--operator-token` or `COGNATESYNC_SERVER_OPERATOR_TOKEN`
- The job worker pool runs N threads (default 1, polling 0.5 seconds); different workspaces run concurrently, while jobs in the same workspace are serialized
- On startup, jobs left in `running` are recovered to `failed`

### 15.2 Authentication

- When any token is configured, `/v1/*` (except `/v1/health`) requires `Authorization: Bearer <token>`
- Roles are `viewer` < `operator` < `admin`: GET endpoints require `viewer`; `POST /v1/jobs` and `POST /v1/jobs/{id}/cancel` require `operator`; `admin` can do everything
- Missing or mismatched token → 401; insufficient role → 403
- When no token is configured, `/v1/*` is open
- **Web screens (`/`, `/web/*`) are not subject to authentication** (assumes localhost use)

### 15.3 REST API

| Method | Path | Content |
|---|---|---|
| GET | `/v1/health` | `{status: "ok", version}` (no authentication) |
| GET | `/v1/workspaces` | Names and root paths of all workspaces |
| GET | `/v1/metrics` | HTTP/job metrics and cost estimates |
| GET | `/v1/project` | config, term count, message count, unit status counts, manifest (optional `workspace`) |
| GET | `/v1/assets/glossary` | Dump of the glossary (optional `workspace`) |
| GET | `/v1/assets/messages?lang=` | Dump of the message catalog (defaults to the source language; optional `workspace`) |
| GET | `/v1/units` | List of ledger units (including per-language translations / translation_statuses / origins; optional `workspace`) |
| GET | `/v1/reports` | List of report file names (optional `workspace`) |
| GET | `/v1/reports/{name}` | Report JSON (optional `workspace`) |
| GET | `/v1/manifest` | Manifest JSON (404 if absent; optional `workspace`) |
| POST | `/v1/jobs` | Create a job (202). Body `{type, language?, params?, idempotency_key?, workspace?, priority?}` |
| GET | `/v1/jobs?limit=&status=&workspace=` | List of jobs, optionally filtered by workspace |
| GET | `/v1/jobs/{id}` | Job details |
| POST | `/v1/jobs/{id}/cancel` | Cancel queued or request cancellation of running job. 404 / 409 |

- OpenAPI: `/docs`, `/openapi.json`
- Workspace-scoped endpoints default to `default`; an unknown `workspace` returns 404 (job creation returns 400)

### 15.4 Jobs

- Storage: `.cognatesync/jobs.db` (SQLite, WAL)
- Table `jobs`: `id`, `type`, `status`, `language`, `params`, `summary`, `error`, `idempotency_key`, `created_at`, `started_at`, `finished_at`, `workspace`, `priority`, `progress`, `progress_message`, `cancel_requested`, `worker`, `duration_seconds`
- Types: `audit` / `mirror` / `verify` / `package`
- Statuses: `queued` / `running` / `succeeded` / `failed` / `unsupported` / `review-required` / `canceled`
- `idempotency_key` is unique. If it already exists, return that job
- `claim_next` uses `BEGIN IMMEDIATE` to pick the highest-priority queued job (`priority DESC, created_at, id`) for a workspace without a running job and moves it to running
- A workspace has at most one running job; multiple workers run jobs from different workspaces concurrently
- Cancellation of queued jobs sets `canceled`; cancellation of running jobs sets `cancel_requested` and the worker honors it at cooperative checkpoints (`JobCanceled` → `canceled`)
- `progress` / `progress_message` report job stages (0–100); workers record `worker` and `duration_seconds` on finish
- Execution:
  - `audit`: audit (fast=False). success/failure/unsupported; summary is the audit summary
  - `mirror`: mirror. Audit block is failed/unsupported; `TranslationError` is failed + error; summary includes language, path, translated/reused/review_required/overridden/catalog_approved. Saves `mirror-<lang>.json`. If `review_required > 0`, status=`review-required`
  - `verify`: `params.suite` (default `predeploy`), `params.mirror` / `params.deploy` optional. Saves `verify-<lang>-<suite>.json`. Checks summary. succeeded if passed, failed if not
  - `package`: `params.mirror` / `params.out` optional. `PackageBlockedError` is failed + stage/checks. On success, deploy path and manifest_id
- The worker catches exceptions and sets `failed`, putting `ExceptionType: message` in `error`

### 15.5 Web Admin UI (Japanese)

| Path | Screen | Content |
|---|---|---|
| `/` | Overview | Project information, term count, message count, unit statuses, manifest, recent jobs, run buttons for `audit` / `mirror` / `verify` / `package` |
| `/web/jobs` | Jobs | List (up to 100), submit via the type/language form, status/time/error |
| `/web/jobs/{id}` | Job details | Parameters and result summary |
| `/web/units` | Translation units | List, translation textarea and "Save override", "Approve" if a translation exists |
| `/web/assets` | Bilingual assets | View glossary and message catalogs (en/ja) |
| `/web/reports` | Reports | Report check results (PASS/FAIL) and details |

- Saving an override upserts to `.cognatesync/overrides/<lang>.yaml` and sets the ledger status to `approved`
- Approving sets the ledger status to `approved` (a translation is required)
- The Web screen cannot edit config / terms / catalogs, run spec, or cancel jobs

### 15.6 Observability

- Structured logs are JSON lines from logger `cognatesync.server` with events `server.started`, `server.stopped`, `job.created`, `job.finished`, and `job.cancel` (fields include job id, type, workspace, status, priority, duration, worker)
- `GET /v1/metrics` returns `schema_version`, `observed_at`, `http` (`requests`, `errors`, `total_seconds`, `by_status`, `by_route`), `jobs` (`total`, `by_status`, `by_type`, `by_workspace`, `total_duration_seconds`, `average_duration_seconds`), `workspaces`, and `cost_estimate`
- `cost_estimate` sums ledger `source_text` characters per workspace, estimates tokens as `ceil(chars / 4)`, and computes `estimated_cost_usd = estimated_tokens / 1_000_000 * price_per_million_tokens`

---

## 16. MCP Agent Mode

- Run: `cognatesync mcp` or `cognatesync-mcp` (stdio)
- Finds the workspace from cwd with `Workspace.discover()`
- Responses are English only. Does not return Japanese assets or secrets
- Server name: `cognatesync`

### Tools

| Tool | Arguments | Return value |
|---|---|---|
| `session_start` | `project_id?` | `project_id`, `name`, `reference_stack`, `workspace_root`, `allowed_paths`, `message_function`, `catalog_dir`, `glossary` (English terms and identifiers), `rules` (AGENTS.md block). ID mismatch → `{error}` |
| `lookup_term` | `query`, `context?` | `query`, `matches` (English terms, identifiers, status) |
| `classify_string` | `text`, `kind?` | `text`, `classification` (`translate` / `skip` / `review-required`), `reason` |
| `register_ui_string` | `text`, `key`, `purpose?` | `status`, `key`, `text`, `placeholders`. Invalid key, non-source-language text, or duplicate → `{status: error, error}` |
| `audit_working_tree` | `paths?` | `passed`, `exit_code`, `summary`, `violations`, `unsupported` |
| `precommit_check` | `files?` | `passed`, `exit_code`, `violations`, `unsupported` (fast) |
| `report_violations` | `unit_ids?`, `files?` | `violations` (fast, filterable) |

- `classify_string`: empty → skip, text outside the source-language profile → review-required, natural language → translate, otherwise → skip
- `register_ui_string`: message key format, source language only, no duplicates. Added to the source catalog as draft
- `paths` / `files` arguments are currently not used for filtering (audit_working_tree / precommit_check). `report_violations` filters by unit_ids / files

---

## 17. Security and Operations

- API keys are environment variables (`translation.api_key_env`). Do not write them in config
- MCP responses are English only and do not return Japanese assets or secrets
- The Web screen has no authentication. Start it on `127.0.0.1` and use it via an SSH tunnel, etc. When exposing it, use a reverse proxy for authentication and TLS
- `--token` / `COGNATESYNC_SERVER_TOKEN` apply only to `/v1`
- Do not edit L2 / L3 by hand
- Do not include `.cognatesync` in L3
- Update the ledger, overrides, and catalogs via the CLI / Web screen
- Jobs use a worker pool; worker threads run different workspaces concurrently and serialize jobs within a workspace. On server restart, running jobs become failed
- API tokens support RBAC (`viewer` / `operator` / `admin`). When exposed, use TLS and protect the unauthenticated Web screen
- Reports, manifests, and jobs.db accumulate under `.cognatesync/`

---

## 18. Tests and Quality

- Tests: **133 passed, 1 skipped** (at time of writing)
- Test layout: `tests/unit`, `tests/integration`, fixtures `tests/fixtures/sample_l1` (Flask) and `sample_node` (Node)
- ruff: clean for `src`, `tests`, `experiments`, `e2e`
- Experiment scripts: `experiments/` (evaluation, M3, realistic)
- M3 results: 30/30 final completion (100%), pipeline success rate 100%, false pass 0, app-specific core fixes 0, 6 revision scenarios
- realistic results: 5/5 V0–V8 + 5/5 Playwright E2E, 91 pytest
- Poker: V0–V8 pass, E2E pass for English L1 and Japanese L3
- Details: `docs/m3/execution_record.md`, `docs/m3/realistic_e2e_report.md`, `docs/m3/poker_cognatesync_report.md`

---

## 19. Constraints and Known Limitations

- **Reference stack**: only `python-flask` and `node-express`. Other frameworks/languages are unsupported (requires adding extraction adapters)
- **Source language**: English by default. Audit, spec, and MCP detection use language profiles (§7.4) and support ja / ko / fr, etc. The reference stack's runtime catalog uses the `locales/<lang>.json` format
- **Template strict audit**: bare text containing two or more Latin letters is CS-A001 (intended specification). Single-character symbols are allowed
- **Python/TS natural language judgment**: single-word strings are not detected (heuristic). Templates are detected strictly
- **Translation engine**: OpenAI-compatible API only. Supports `plamo_chat_template` for PLaMo 3 Translate
- **Template t() keys**: detects static keys (quoted string first argument, including with kwargs) and dynamic keys. Complex expressions in templates are out of scope
- **V6 browser check**: `v6_browser` is a smoke check for target-language text and `expect_text`. Use `v6_scenarios` for declarative multi-screen/action Playwright E2E, or add existing E2E tests to `v6_commands`
- **Web screen**: no authentication; cannot edit config / terms / catalogs, run spec, or cancel jobs
- **Server**: multiple workspaces and worker threads (default 1); jobs are queued per workspace and at most one job per workspace runs at a time. The Web screen has no authentication
- **Human review**: translation approval is not enforced automatically (`review-required` fails V1)
- **Stale message keys**: can be removed with `spec --prune`. Extra keys in the target catalog are detected by V1
- **Windows (Docker) reproduction confirmation**: confirmed in a Linux environment. Windows-side confirmation is separate
- **D5 (human translation quality evaluation)**: automated criteria only. Human evaluation not performed

---

## 20. Appendix

### 20.1 Example config.yaml

```yaml
schema_version: 1
project_id: proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W
name: sample-inventory
source_lang: en
target_langs:
  - ja
reference_stack: python-flask
scan:
  include: []
  exclude: []
  respect_gitignore: true
  use_default_excludes: true
  max_file_bytes: null
  follow_symlinks: false
i18n:
  function: t
  catalog_dir: locales
translation:
  engine: openai_compatible
  endpoint: http://192.0.2.20:1234/v1
  model: plamo-3-translate-31b-MLX-4bit
  api_key_env: PLAMO_API_KEY
  params:
    mode: plamo_chat_template
    temperature: 0
    max_tokens: 1024
    stop:
      - "<|plamo:tag|>"
      - "<|plamo:bos|>"
  context_lines: 2
  context_max_chars: 400
  prompt_profile: default
  split_threshold: 2000
  tm_enabled: true
  tm_min_chars: 40
checks:
  setup_commands: []
  v5_commands:
    - python -m pytest -q tests
  v6_commands:
    - python -m pytest -q tests/test_gui.py
  v6_browser:
    command: python -m flask --app app run --port 5055
    url: http://127.0.0.1:5055/
    expect_text: []
    timeout_seconds: 30
    executable_path: /usr/bin/google-chrome
  v6_scenarios:
    - name: poker-flow
      url: http://127.0.0.1:5055/
      timeout_seconds: 30
      steps:
        - action: click
          selector: '[data-testid="button-hint"]'
        - action: assert_text
          selector: '[data-testid="hint"]'
          text_by_lang:
            en: "Your win rate is about"
            ja: "あなたの勝率は約"
        - action: goto
          url: /rules
        - action: screenshot
          path: rules.png
      languages:
        en:
          expect_text: ["Poker rules"]
          expect_scripts: ["Latin"]
          lang: en
        ja:
          expect_text: ["ポーカーのルール"]
          expect_scripts: ["Katakana"]
```

### 20.2 Example manifest

```json
{
  "schema_version": 1,
  "manifest_id": "man_01MA88W90021HJ923TEBPHNXXP",
  "project_id": "proj_01MA85YGWRZS9ET52RZJ66Z9K7",
  "source_commit": null,
  "source_hash": "sha256:...",
  "language": "ja",
  "glossary_hash": "sha256:...",
  "translation_memory_version": "sha256:...",
  "translation_engine": {
    "name": "plamo-3-translate-31b-MLX-4bit",
    "version": "plamo-3-translate-31b-MLX-4bit",
    "configuration_hash": "sha256:..."
  },
  "generator_version": "0.1.0",
  "checks": ["V0", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8"],
  "generated_at": "2026-12-20T07:42:00+00:00"
}
```

### 20.3 Example audit result (JSON)

```json
{
  "schema_version": 1,
  "command": "audit",
  "status": "violation",
  "exit_code": 4,
  "summary": {
    "files_scanned": 6,
    "units": 126,
    "message_keys": 18,
    "violations": 1,
    "unsupported": 0
  },
  "violations": [
    {
      "code": "CS-A001",
      "file": "app/templates/index.html",
      "line": 10,
      "kind": "template-text",
      "message": "hard-coded natural-language text",
      "suggestion": "Move the text to the message catalog and use t(\"key\").",
      "unit_id": null
    }
  ],
  "unsupported": []
}
```

### 20.4 Markers

| Location | Format |
|---|---|
| Python | `# cognate:skip` / `# cognate:translate` / `# cognate:id=cs_<ULID26>` |
| TS/JS | `// cognate:skip` / `/* cognate:skip */` / `// cognate:translate` / `// cognate:id=cs_<ULID26>` |
| Jinja2/Nunjucks | `{# cognate:skip #}` / `{# cognate:translate #}` / `{# cognate:id=cs_<ULID26> #}` |
| HTML template | `<!-- cognate:skip -->`, etc. |

### 20.5 Default Output Paths

- L2: `../<root.name>-<lang>-mirror/`
- L3: `../<root.name>-<lang>-deploy/`
- Reports: `.cognatesync/reports/`
- Manifest: `.cognatesync/manifest.json`, and `cognatesync-manifest.json` in L3
- AGENTS.md: `AGENTS.md` at the root
- spec output: `docs/instructions.en.md`
- Job DB: `.cognatesync/jobs.db`

### 20.6 Commit History (Main Ones)

| Commit | Content |
|---|---|
| `e85453e` | M1-A: core, CLI skeleton, AGENTS.md, local gate |
| `867ea3e` | M1-B: translation engine, ledger, mirror, V0–V8, package, manifest |
| `e384aa4` | M1-C: Node.js reference stack, engine evaluation |
| `d7518f0` | M2: local server, MCP, Web console |
| `f9e7393` | M2 remaining items: spec, override/approval UI, Docker, Playwright V6 |
| `94b857e` | M3 preparation: 30 cases, 15 specifications, procedure, statistics and case scripts |
| `7d29d7c` | M3 execution: 30 case results, L1 apps, revision scenarios, general fixes |
| `9aca0b8` | realistic trials: 5 apps, specifications, pipeline + E2E results |
| `b0bac30` | P1/P2 improvements: audit strengthening, spec code protection, testability, `spec --prune` |
| `5213889` | Poker: specification, playable L1/L3, reviewed Japanese translations, bilingual E2E |
| `f67182f` | Development report |
| `9d80ecc` | User guide |

### 20.7 References

- `docs/plan/CognateSync仕様案_20261220.md`: design specification
- `docs/plan/CognateSyncアーキテクチャ検討_20261215.md`: architecture
- `docs/plan/CognateSync開発報告書_20261220.md`: development report
- `docs/plan/CognateSync利用ガイド_20261226.md`: user guide
- `docs/m3/execution_record.md`: M3 execution record
- `docs/m3/realistic_e2e_report.md`: realistic trials
- `docs/m3/poker_cognatesync_report.md`: poker implementation
- `docs/m3/p1_p2_improvements.md`: P1/P2 improvements
