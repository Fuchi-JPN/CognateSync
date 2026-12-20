# CognateSync Scale and Diversity Improvement Design Note

> English translation of the Japanese original: [CognateSync_規模拡大・多様化改善設計メモ_20261220.md](./CognateSync_規模拡大・多様化改善設計メモ_20261220.md).

- **Version**: 2026-12-20
- **Target**: CognateSync 0.1.0 (implementation as of 2026-12-20)
- **Positioning**: A design note defining improvement proposals, PR breakdown, acceptance criteria, and benchmark conditions for handling larger and more diverse source code than today.
- **Related documents**: [Detailed Specification](./CognateSync_Detailed_Specification_20261220.md), [Development Report](./CognateSync_Development_Report_20261220.md), [Usage Guide](./CognateSync_Usage_Guide_20261220.md)

---

## 0. Executive Summary

Current CognateSync is optimized for **a single stack, whole-tree batch scanning, sequential translation, and a single target language**. It works well for the 30 M3 cases, the 5 realistic cases, and the poker implementation, but it cannot directly handle monorepos with more than 10,000 files, repositories mixing multiple languages and frameworks, apps centered on client-side JS, or simultaneous operation of multiple target languages.

Based on the bottlenecks confirmed during investigation, this note proposes five groups of improvements.

1. **Discovery, rematch, and verification algorithms and caching** (scale)
2. **Translation execution parallelization, checkpoints, and translation memory (TM)** (scale and cost)
3. **Plugin-based adapters and multilingual support via tree-sitter and other means** (diversity)
4. **Ledger design that can maintain multiple target languages simultaneously** (diversity)
5. **Scenario E2E and large-scale verification and operations infrastructure** (quality and operations)

The priorities are **P0 = scale improvements that take effect without changing existing design and verification contracts**, **P1 = the core work for diversity and multilingual support**, and **P2 = large-scale operations and ecosystem**.

| Priority | Improvement | Area | Expected effect |
|---|---|---|---|
| P0 | Discovery pruning, rematch indexing, analysis caching, translation checkpoints/parallelization, avoiding dependency-directory copies | Scale | Ensure practicality on large repositories |
| P1 | Adapter registry, generic tree-sitter adapters, inline script/JSX support, per-language ledgers, language-independent verification, context injection/TM | Diversity | Extend to multiple languages, stacks, and target languages |
| P2 | i18n format interoperability, monorepo/project graph, multi-worker, observability, specification diffing/impact analysis | Operations and ecosystem | Support large teams and long-term operations |

---

## 1. Background and Current State

### 1.1 Current Pipeline

CognateSync is an auditable multilingual source-generation framework that uses the English source (L1) as its sole editing target and generates a Japanese audit mirror (L2) and Japanese deployment (L3). The main current processing steps are as follows.

1. **audit**: Scan the source tree and collect translation units, message keys, violations, and unsupported items.
2. **collect_units / rematch**: Extract translation targets and remap them against the existing ledger.
3. **translate**: Pass untranslated units to the translation engine and update the ledger and target message catalogs.
4. **mirror**: Generate the L2 tree and apply translations.
5. **verify V0–V8**: Verify asset integrity, completeness, placeholder protection, terminology consistency, structural equivalence, build/tests, GUI, deployment consistency, and provenance.
6. **package**: Generate L3 after V0–V6 pass and attach the manifest.

The CLI, FastAPI server, Web admin UI, and MCP server share the same core functions.

### 1.2 Bottlenecks Confirmed by Investigation

#### 1.2.1 Discovery Performs a Whole-Tree Scan

[`discover_source_files`](../../src/cognatesync_core/audit/runner.py) enumerates all files with `workspace.root.rglob("*")` and then excludes them with `EXCLUDED_DIRS`. Because it first traverses `node_modules` and `.venv` and then discards them, the larger the dependency directories, the greater the waste. [`source_tree_hash`](../../src/cognatesync_core/pipeline/tree.py) also scans all files, reads every file, and computes hashes.

**Measured**: In a temporary tree with 1 source file + 20,000 files under `node_modules`, `discover_source_files` took **1.901 seconds**. An equivalent walk that prunes directories during traversal took **0.000 seconds (as displayed)**.

The exclusion list is fixed and does not support `.gitignore`, `include`/`exclude` settings, or common build outputs such as `target`/`.next`/`coverage`/`vendor`.

#### 1.2.2 Rematch Is O(N²)

[`rematch`](../../src/cognatesync_core/pipeline/rematch.py) scans the entire ledger multiple times for each unit (explicit ID, message key, path + structure path, source hash + structure path, source hash + kind). As the ledger grows, comparisons scale with the number of units × the number of ledger entries.

**Measured (synthetic data, no explicit IDs)**:

| Units | rematch time |
|---:|---:|
| 250 | 0.012 seconds |
| 500 | 0.036 seconds |
| 1,000 | 0.116 seconds |
| 2,000 | 0.340 seconds |
| 4,000 | 1.518 seconds |

Each doubling increases the time by roughly 3–4×. In repositories with 10,000–50,000 units, verify calls rematch multiple times, so this adds seconds to tens of seconds.

#### 1.2.3 Verification Repeatedly Runs the Same Analysis

In [`verify/runner.py`](../../src/cognatesync_core/verify/runner.py), V1 runs `run_audit(fast=True)` and `_assignments()` (collect_units + rematch), V2 and V3 re-run `_assignments()`, V4 rereads and reparses files, and V8 rereads every file with `source_tree_hash`. The same repository is analyzed 4–5 times.

#### 1.2.4 Translation Is Sequential, One Request per Unit, with No Checkpoints

[`run_mirror`](../../src/cognatesync_core/mirror/runner.py) calls `engine.translate()` sequentially for each unit and calls `write_ledger()` only once after all units complete.

- No parallelization, batching, or deduplication
- No retry/backoff for network errors or 429/5xx
- If it fails midway, translation results so far are not saved to the ledger
- Even when the same string appears in multiple files, it is translated separately for each unit
- Apart from the single string in `config.params.context`, it does not pass file paths, function/class context, surrounding code, or existing translations

#### 1.2.5 Stacks and Languages Are Fixed

[`Config.reference_stack`](../../src/cognatesync_core/models.py) has two values: `python-flask` / `node-express`.

- For stacks other than `node-express`, JS/TS scanning is stopped entirely. **Frontend JS/TS in Python-Flask projects is not a translation target**.
- Template engines are switched between Jinja2 / Nunjucks by stack, so multiple template engines cannot be used within one project.
- Supported adapters are only the Python AST, the TS/JS lexical scanner, Jinja2, Nunjucks, and HTML templates. Java/Kotlin/C#/Go/Rust/Ruby/PHP/Swift/C/C++/Shell/SQL and others are unsupported.
- Content inside `<script>` becomes unsupported as `inline-script`. Cases such as a poker game built from a single HTML file plus client-side JS cannot currently pass.
- The message catalog is only the custom YAML format; existing i18n assets such as gettext `.po`, ARB, XLIFF, Android `strings.xml`, and iOS `.strings` cannot be imported.

#### 1.2.6 Multiple Target Languages Cannot Be Maintained Simultaneously

[`LedgerUnit`](../../src/cognatesync_core/models.py) has only one `current_translation: TranslationText | None`. Although `target_langs` is defined as a list, the ledger holds only the last translated language.

**Measured**: In the sample workspace (19 units), running `mirror` for `ja` → `fr` in that order caused every unit's `current_translation` to become `fr` after the `fr` run, and `V1(ja)` failed with 19 untranslated items.

Relatedly, V6 makes “the page contains CJK” the pass condition for the Japanese version, and `contains_cjk` is also used in audit, spec, and MCP decisions. This detection scheme cannot be used as-is for target languages other than Japanese (Korean, Arabic, European languages, etc.).

#### 1.2.7 Translation Context and Long-Text Support Are Weak

- Only the single string in `config.params.context` can be passed in a translation request; file paths, language, function/class names, surrounding code, the previous/next unit, and existing translations are not passed.
- There is no mechanism to split long docstrings or comments, and the request fails when the model's context is exceeded. `max_tokens` defaults to 1024, and on `length` it is doubled once and retried.
- `spec` uses `contains_cjk` to determine whether translation is needed and extracts only strings enclosed in the quotation marks `「」『』“”` as messages. **Specification documents in minor languages other than Japanese are out of scope**. Also, it translates paragraph by paragraph, heading by heading, and list item by list item sequentially, with no checkpoints or diff-based translation.
- Placeholder extraction handles only `{name}`, and `protected_tokens` likewise looks only at Jinja placeholders and backticks. printf `%s`, ICU `{count, plural, ...}`, i18next interpolation, shell `${VAR}`, and the like are not protected by V2.

#### 1.2.8 Execution Infrastructure Is Single-Worker

[`JobWorker`](../../src/cognatesync_server/jobs.py) is one thread, one workspace, and one queue. Jobs run serially, and mirror/verify/package for large projects cannot be parallelized. `gate full` and job execution use only `target_langs[0]`, so workflows for multiple target languages are not wired up either.

### 1.3 Relationship to Known Constraints

The “19. Constraints and Known Limitations” section of the [Detailed Specification](./CognateSync_Detailed_Specification_20261220.md) already lists the following known constraints.

- The reference stack is only `python-flask` and `node-express`
- `<script>` is unsupported
- `python-flask` does not scan `.js` / `.ts`
- V6 checks only CJK presence and `expect_text`
- Removal of tracking annotations in `.njk` is out of scope
- The server is 1 workspace / 1 worker

This note organizes these constraints from the perspective of scaling and diversification, and defines **an improvement plan that resolves the existing constraints while also covering the scale design beyond them**.

### 1.4 Goals

- **Scale**: audit / mirror / verify / package can run in practical time even on monorepos with more than 10,000 files, more than 100,000 units, and multiple packages
- **Diversity**: handle multiple programming languages, frameworks, template engines, i18n formats, and client-side JS apps
- **Multilingual**: maintain target languages other than Japanese simultaneously and verify/review each language
- **Quality**: pass context, split long texts, use translation memory, and avoid degrading translation quality even on large codebases
- **Auditability**: do not lose the determinism and explicitness of the ledger, manifest, V0–V8, and reports in exchange for speed and extensibility
- **Local-first**: base the translation engine on an OpenAI-compatible API, and make it practically usable with local LLMs as well

---

## 2. Design Principles

1. **Prioritize auditability**: Even after optimization, maintain the determinism of the ledger, manifest, V0–V8, and reports. Do not silently skip `unsupported` and `review-required`.
2. **Use incremental processing as the default**: Instead of analyzing, copying, and translating the whole tree every time, process only changed files, units, and languages. Make caches determinable from inputs (content, configuration, adapters, glossary, model settings).
3. **Prune discovery**: Do not traverse excluded directories. Respect `.gitignore` and configurable include/exclude.
4. **Make adapters plugins**: Register adapters per language, template, and i18n format, and have the core select them by extension, configuration, and detection results. Even if `reference_stack` remains for scaffolding, do not make it the sole criterion for whether extraction is possible.
5. **Keep the ledger per language**: Allow one unit to hold translations, status, and provenance for multiple target languages.
6. **Translate with context and verification**: Pass files, symbols, surrounding code, glossaries, and existing translations, and split long texts. Manage translation memory under keys that include context and configuration.
7. **Verify with shared analysis and scenarios**: Do not repeat the same analysis in V1/V2/V3/V4, and make E2E configurable with multiple screens, actions, and assertions.
8. **Measure before optimizing**: Place reproducible measurements in `benchmarks/` and record before/after results for each PR.

**Non-goals**:

- A return to live translation (maintain the policy of translating, auditing, and regenerating static repositories)
- Dependence on cloud SaaS (keep local LLMs first-class)
- Speedups at the expense of auditability (do not hide violations or unsupported items behind caches)
- One-shot support for all languages and frameworks (start with TS/TSX + inline script, then expand gradually to major languages)
- Providing English versions of the Japanese test specifications (`docs/m3/specs/`) (the specifications are translation inputs for CognateSync; do not provide English versions)

---

## 3. Improvement Proposals

### 3.1 Scale (A): Indexing, Incrementality, and Parallelization

#### A1. Discovery Pruning and Configurable Exclusions

- With `os.walk(topdown=True)`, remove excluded directories from `dirnames` and do not traverse them at all.
- Support respecting `.gitignore`, `scan.include` / `scan.exclude`, and default exclusions (`node_modules`, `.venv`, `venv`, `target`, `.next`, `coverage`, `vendor`, `dist`, `build`, `.git`, `.cognatesync`, etc.).
- Skip binary files and huge files (e.g., over 1 MB), and allow them to be reported as “out of scope” rather than `unsupported`.
- Use common discovery logic in `discover_source_files` and `source_tree_hash`.

**Expected effect**: Make scan time proportional to “number of source files” rather than “total number of files”. In the 20k-file example, 1.9 seconds → nearly 0 seconds.

#### A2. Workspace Index / Analysis Cache

- Cache extraction results (units, message keys, unsupported) by content address, keyed by file content hash + adapter configuration + tool version.
- Introduce `AnalysisContext` that shares one analysis result across audit / collect_units / verify, and reanalyze only changed files.
- Place the cache under `.cognatesync/cache/` or similar, and allow disabling it with `--no-cache`.
- Include adapter version, configuration, glossary, model settings, and tool version in the cache key.

**Expected effect**: Eliminate duplicate analysis in V1/V2/V3/V4 and speed up verify by 2–5×.

#### A3. Rematch Indexing

- Make the five-stage matching O(N) using dictionary indexes for `id` / `message_key` / `(path, structure_path)` / `(source_hash, structure_path)` / `(source_hash, kind)`.
- Only inspect candidate sets on collisions; keep ambiguous matches as `review-required` as before.
- Do not change the existing matching priority or semantics.

**Expected effect**: 4,000 units from 1.5 seconds → tens of milliseconds. Practical even at 10k–50k units.

#### A4. Streaming Provenance and Hashes

- Replace `source_tree_hash` with a git tree hash or per-file manifest, so all files are not read into memory.
- Share the exclusion logic with A1.
- Include tool version, configuration hash, glossary hash, ledger hash, and adapter configuration in the manifest.

**Expected effect**: Reduce I/O and memory for V8/package.

#### A5. Improved Copy Strategy

- Do not copy dependency directories (`node_modules`, `.venv`, etc.) in mirror/package.
- Instead, allow `setup_commands` (e.g., `npm ci`, `pip install -e .`) to run in mirror/deploy.
- Make `copy_mode` configurable so unchanged files can be shared via hard links or copy-on-write.
- The node-express test fixture has a 45 MB, 1,304-file `node_modules`. Currently it is configured to copy this into mirror/package.

**Expected effect**: Avoid 45 MB–GB-scale copies for Node projects, and manage V5 dependency setup explicitly.

#### A6. Translation Checkpoints, Resumption, and Parallelization

- Atomically save the ledger for each unit batch. Make failures resumable.
- Retry HTTP 429/5xx/network errors with exponential backoff.
- Make worker count, rate limit, and timeout configurable.
- Translate duplicate strings only once within the same run and fan out the result.
- As before, verify translation results (protected tokens, glossary, empty strings, length) per unit.

**Expected effect**: Greatly reduce the time, cost, and loss on failure for large-scale translation. Absorb the slowness and instability of local LLMs.

### 3.2 Diversity (B): Plugin-Based Adapters and Expanded Language Support

#### B1. Adapter Registry

- Decouple extraction from `reference_stack`, and select adapters by file extension, configuration, and detection results.
- Allow Python + TS + Jinja2 + Nunjucks to coexist within one project.
- Expose a plugin API so new languages and frameworks can be added without changing the core.
- Keep `reference_stack` for `init` scaffolding and default configuration, but do not make it the sole criterion for whether extraction is possible.

#### B2. tree-sitter-Based Generic Adapters

- Extract byte ranges for comments, docstrings, and string literals using tree-sitter grammars and queries.
- Cover Java/Kotlin/C#/Go/Rust/Ruby/PHP/Swift/C/C++/Shell/SQL and others.
- Keep the Python AST and TS lexical scanner as fast, specialized backends.
- Report syntax errors explicitly as `unsupported` and do not mask them with partial extraction.
- Keep byte ranges as UTF-8 offsets and apply replacements safely during mirroring.

#### B3. Frontend/Template Extensions

- Support JSX/TSX, Vue, Svelte, Astro, EJS, Handlebars, ERB, Blade, Thymeleaf, Razor, and others.
- Extract `<script>` / `<style>` as embedded languages and reflect them in offsets within the HTML.
- Also cover CSS/SCSS comments.
- Allow template engines to be selected per file or per configuration.

#### B4. i18n Format Interoperability

- Support import/export for gettext `.po`, ARB, XLIFF, i18next JSON, Android `strings.xml`, and iOS `.strings`.
- Make key extraction for forms other than `t()` (`$t`, `i18next.t`, `gettext`, `FormattedMessage`, ICU) pluggable.
- Treat plurals and ICU MessageFormat as protected tokens.

#### B5. Monorepo/Project Graph

- Handle multiple packages and services in one workspace.
- Support per-package configuration, shared glossaries, dependency graphs, and impact-scope calculation.
- Define package boundaries in a `projects:` manifest and process incrementally per package.

### 3.3 Multiple Target Languages (C)

#### C1. Per-Language Ledger

- Extend `LedgerUnit.current_translation` to `translations: dict[str, TranslationText]`, retaining status / origin / cache per language.
- Provide migration and backward compatibility for existing ledgers.
- Raise the ledger schema version and validate it in V0.

#### C2. Language-Independent Detection and Verification

- Remove dependence on `contains_cjk` and decide using Unicode scripts / language profiles.
- V6 verifies using the configured `expect_text` / `expect_scripts` / `lang` attributes rather than requiring CJK.
- Generalize audit / spec / MCP in the same way.
- Do not limit the input language of `spec` to CJK either; determine it from the configured source language.

#### C3. Per-Language Glossaries, TM, and Reviews

- Separate terminology pairs, TM, review queues, and quality metrics by language.
- V3 terminology matching also supports per-language normalization (letter case, word forms, Unicode normalization).

### 3.4 Translation Quality and Context (D)

#### D1. Context Injection

- Pass the file path, language, unit kind, enclosing function/class/component, surrounding code, previous/next unit, glossary, existing translations, and project domain in the translation request.
- Define a prompt profile (system/user, PLaMo chat template, plain) per engine.

#### D2. Splitting Long Units and Token Management

- Split long docstrings/comments into paragraphs or sentences and reassemble them with overlap.
- Compute `max_tokens` dynamically according to the model's context length.
- On failure, fall back to splitting, shrinking, or another model.

#### D3. TM and Deduplication

- Build TM with `(source_hash, kind, glossary_hash, context_key)`.
- Translate duplicates within the same run only once.
- Record TM hits in provenance, and invalidate them when the glossary, model, or configuration changes.
- Mark context-dependent collisions as `review-required`.

#### D4. Engine Hardening and Expansion

- Support retry/backoff, rate limiting, concurrency settings, batch translation via structured output (JSON), engine adapters beyond OpenAI-compatible APIs, and model fallback.

### 3.5 Verification and Operations (E)

#### E1. Integrate Scenario E2E into V6/V7

- Make multiple URLs/routes, action steps, assertions, and screenshots configurable.
- Reuse the project's existing Playwright tests.
- Verify expected text/scripts per target language.

#### E2. Build/Test Matrix

- Make per-command `cwd` / `env` / `timeout` / `retries`, service startup/shutdown, parallel shards, test selection, and caching configurable.

#### E3. Server/Job Scale

- Support multi-worker operation, per-workspace queues, priorities, cancellation, progress/resumption, authentication/RBAC, and concurrent execution of multiple workspaces.

#### E4. Observability and Benchmarks

- Add structured logs, metrics (scan time, unit count, translation tokens, TM hit rate, verification time, cache hit rate), and cost estimates.
- Place measurement harnesses for synthetic and OSS repositories under `benchmarks/`.

#### E5. Specification Diff Translation and Impact Analysis

- Translate chunks with heading context, identify changed units from specification diffs, and rerun only affected files and verifications.
- Maintain stable message keys and cross-references.

---

## 4. Proposed Configuration Example (Not Implemented)

```yaml
schema_version: 1
project_id: proj_...
name: sample-inventory
source_lang: en
target_langs: [ja, fr]

scan:
  include: ["src/**", "app/**", "templates/**"]
  exclude: ["**/node_modules/**", "**/.venv/**", "**/dist/**", "**/coverage/**"]
  respect_gitignore: true
  max_file_bytes: 1000000

adapters:
  - language: python
    extensions: [".py"]
  - language: typescript
    extensions: [".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"]
  - template: jinja2
    extensions: [".html", ".jinja", ".jinja2", ".j2"]
  - template: nunjucks
    extensions: [".njk"]

translation:
  engine: openai_compatible
  endpoint: http://127.0.0.1:8000/v1
  model: plamo-3-translate-31b
  concurrency: 4
  retry:
    max_attempts: 3
    backoff_seconds: 1.0
  checkpoint_every: 50
  params:
    timeout: 600
    max_tokens: 2048

checks:
  setup_commands: ["npm ci"]
  v5_commands: ["pytest", "npm test"]
  v6_browser:
    command: "python -m flask --app app run --port 5000"
    url: "http://127.0.0.1:5000/"
    expect_text: []
    expect_scripts: ["Hiragana", "Katakana", "Han"]
```

---

## 5. PR Breakdown and Implementation Tasks

### 5.1 PR List

| PR | Title | Priority | Depends on | Main scope |
|---|---|---|---|---|
| PR-01 | Discovery pruning and configurable exclusions | P0 | - | discovery, config, tree hash |
| PR-02 | Rematch indexing | P0 | - | pipeline/rematch |
| PR-03 | Workspace index / analysis cache | P0 | PR-01, PR-02 | audit, units, verify |
| PR-04 | Translation checkpoints, retries, and parallelization | P0 | - | translate, mirror, ledger |
| PR-05 | Avoid copying dependency directories and setup hooks | P0 | - | mirror, package, checks |
| PR-06 | Stack-independent JS/TS scanning and per-file template selection | P0 | PR-01 | audit, units, template_select, package |
| PR-07 | Adapter registry | P1 | PR-06 | extract, adapters, config |
| PR-08 | Generic tree-sitter adapter (TS/TSX first) | P1 | PR-07 | extract, adapters |
| PR-09 | Inline script / JSX/TSX support | P1 | PR-08 | template_html, extract, mirror, verify |
| PR-10 | Per-language ledger and migration | P1 | - | models, ledger, mirror, verify, gate, jobs |
| PR-11 | Language-independent detection and verification | P1 | PR-10 | audit, verify, spec, MCP |
| PR-12 | Context injection, long-text splitting, and TM | P1 | PR-04 | translate, mirror, spec |
| PR-13 | Integrate scenario E2E into V6/V7 | P1 | - | verify, config, checks |
| PR-14 | i18n format interoperability | P2 | PR-07 | assets, adapters, CLI |
| PR-15 | Monorepo/project graph | P2 | PR-07, PR-10 | config, discovery, pipeline |
| PR-16 | Multi-worker/multi-workspace/observability | P2 | PR-04 | server, jobs, report |

### 5.2 Details of P0 PRs

#### PR-01: Discovery Pruning and Configurable Exclusions

**Purpose**: Stop whole-tree scanning and do not traverse excluded directories. Support `.gitignore` and include/exclude.

**Scope of changes**:

- Add `scan` configuration (`include`, `exclude`, `respect_gitignore`, `max_file_bytes`)
- Implement pruned discovery using `os.walk(topdown=True)`
- Share logic between `discover_source_files` and `source_tree_hash`
- Expand default exclusions (`target`, `.next`, `coverage`, `vendor`, `dist`, `build`, `node_modules`, `.venv`, etc.)
- Tests: excluded directories are not traversed; `.gitignore`; include/exclude; huge files; symbolic links

**Acceptance criteria**:

- [ ] Audit results are unchanged for the existing 30 M3 cases, 5 realistic cases, and poker
- [ ] All `pytest` tests pass, `ruff` clean
- [ ] Files in excluded directories are not counted in `files_scanned`
- [ ] Tests exist for both configurations: one that respects `.gitignore` and one that does not
- [ ] A hash compatible with the existing `source_tree_hash`, or an explicit version bump and migration, is provided
- [ ] Document the configuration in the README/Detailed Specification

**Benchmark conditions**:

- Dataset: DS-01 (1 source file + 20,000 files under `node_modules`)
- Command: `python benchmarks/bench_discovery.py --dataset synthetic_discovery`
- Metrics: `discover_source_files` wall time, peak RSS, `files_scanned`
- Target: baseline 1.901 seconds → **under 0.1 seconds** (95% or more reduction)
- Reproducibility: clear caches, median of 3 runs, same machine

**Risk**: Differences in `.gitignore` interpretation, symlink handling, and Windows path separators. Since reducing the existing exclusions increases false detections, keep the defaults conservative.

#### PR-02: Rematch Indexing

**Purpose**: Reduce rematch complexity from O(N²) to O(N).

**Scope of changes**:

- Build indexes for `id` / `message_key` / `(path, structure_path)` / `(source_hash, structure_path)` / `(source_hash, kind)` inside `rematch`
- Keep the existing priority and `review-required` semantics
- Tests: explicit IDs, duplicates, deletions, moves, ambiguous matches

**Acceptance criteria**:

- [ ] Output of the existing rematch tests is identical
- [ ] The five-stage priority is preserved: explicit ID, message key, path + structure path, source hash + structure path, source hash + kind
- [ ] Tests cover cases that become `review-required` on collision
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-02 (250 / 500 / 1,000 / 2,000 / 4,000 / 10,000 units, no explicit IDs)
- Command: `python benchmarks/bench_rematch.py --units 4000`
- Metrics: rematch wall time, scaling ratio per doubling
- Target: **under 0.2 seconds** at 4,000 units, ratio per doubling **under 2.5×**

**Risk**: Index key collisions and duplicate handling. Check whether any behavior depends on the existing list order.

#### PR-03: Workspace Index / Analysis Cache

**Purpose**: Do not repeat the same analysis in audit / collect_units / verify.

**Scope of changes**:

- Introduce `AnalysisContext` (share one analysis result across V1–V4)
- Cache extraction results by file content hash + adapter configuration + tool version
- `--no-cache` and management of `.cognatesync/cache/`
- Tests for cache invalidation (file changes, configuration changes, adapter/tool version changes)

**Acceptance criteria**:

- [ ] predeploy verify runs V1–V4 in a single analysis pass
- [ ] When a file changes, only that file is reanalyzed
- [ ] The cache is invalidated when configuration, glossary, or adapter version changes
- [ ] The same results are produced without a cache
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-03 (synthetic workspace with 1,000 files / 5,000 units)
- Command: `python benchmarks/bench_verify.py --dataset synthetic_workspace --suite predeploy`
- Metrics: predeploy verify wall time, number of analysis runs in V1–V4, cache hit rate
- Target: **2× or more speedup** over baseline, cache hit rate **90% or higher** on unchanged trees

**Risk**: Cache bloat and stale results from missed invalidation. Include all inputs in the cache key and guarantee invalidation with tests.

#### PR-04: Translation Checkpoints, Retries, and Parallelization

**Purpose**: Reduce the time, cost, and loss on failure for large-scale translation.

**Scope of changes**:

- Configuration for `translation.concurrency`, `retry.max_attempts`, `retry.backoff_seconds`, `checkpoint_every`
- Atomic ledger saves per unit batch
- Exponential backoff for 429/5xx/network errors
- Translate duplicate strings once within the same run
- Prevent duplicate translation on resume
- Tests: failure injection, parallel execution, resumption, deduplication

**Acceptance criteria**:

- [ ] If translation fails midway, successfully translated units are saved in the ledger
- [ ] Successful units are not retranslated on resume
- [ ] Transient 429/5xx are retried and eventually succeed
- [ ] Ledger unit state is deterministic even under parallel execution
- [ ] Protected token and glossary validation are maintained per unit
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-03 or synthetic data with 1,000 units, fake engine (100 ms/unit)
- Command: `python benchmarks/bench_translation.py --units 1000 --latency-ms 100 --concurrency 8`
- Metrics: wall time, number of translation requests, resume time, duplicate translations
- Target: **4× or more speedup** over sequential (8 parallel), no retranslation of completed work after failure
- Additional: inject 10% transient failures and achieve a final success rate of 100%

**Risk**: Model load due to concurrency, rate limits, and concurrent ledger writes. Save with SQLite or atomic rename to avoid concurrent writes.

#### PR-05: Avoid Copying Dependency Directories and Setup Hooks

**Purpose**: Do not copy dependency directories such as `node_modules` / `.venv` into mirror/package.

**Scope of changes**:

- Add `node_modules` / `.venv` to `mirror`/`package` exclusions
- Add `checks.setup_commands` (run before V5 in mirror/deploy)
- Configure `copy_mode` (copy / hardlink / symlink) if possible
- Make the node-express test fixture pass V5 without `node_modules`

**Acceptance criteria**:

- [ ] mirror/deploy do not contain `node_modules` / `.venv`
- [ ] `setup_commands` run before V5
- [ ] V0–V8 pass on the Node fixture
- [ ] Existing V0–V8 pass on the Python fixture
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-04 (`tests/fixtures/sample_node`, `node_modules` 45 MB / 1,304 files)
- Command: `python benchmarks/bench_mirror_package.py --dataset node_fixture`
- Metrics: mirror/package wall time, output size, number of files copied
- Target: **reduce mirror/package time and size by 50% or more** by not copying `node_modules`

**Risk**: Some projects cannot run V5 without copying dependencies. Provide a setting that can require `setup_commands`, and an opt-in that retains the previous copying behavior.

#### PR-06: Stack-Independent JS/TS Scanning and Per-File Template Selection

**Purpose**: Handle JS/TS and templates per file without depending on `reference_stack`.

**Scope of changes**:

- Remove the code that sets `script_files = []` when `reference_stack != "node-express"`
- Scan JS/TS across all stacks (except `minified`/`vendor`)
- Select template engines by file extension and configuration
- Add `.njk` / `.ts` / `.js` / `.tsx` / `.jsx` to `_TEMPLATE_SUFFIXES` in package, and unify tracking marker removal
- Tests: Python-Flask + JS/TS, Node-Express + `.njk`

**Acceptance criteria**:

- [ ] JS/TS in Python-Flask projects becomes subject to audit/collect_units
- [ ] `cognate:id=` in Node-Express `.njk` is removed after package
- [ ] The existing 30 M3 cases, 5 realistic cases, and poker do not regress
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-05 (mixed fixture with Python-Flask + JS/TS + Jinja2 and Node-Express + Nunjucks)
- Command: `python benchmarks/bench_mixed_stack.py --dataset mixed_stack`
- Metrics: audit unit count, unsupported count, V0–V8 pass/fail
- Target: JS/TS becomes targeted, with no regression in existing cases

**Risk**: Scanning JS/TS across all stacks picks up many vendored/minified files. Combine exclusions with `max_file_bytes`.

### 5.3 Details of P1 PRs

#### PR-07: Adapter Registry

**Purpose**: Make language/template adapters pluggable so they can be added without changing the core.

**Scope of changes**:

- Introduce `AdapterRegistry`
- Register Python / TypeScript / Jinja2 / Nunjucks in the registry
- Select adapters by file extension, configuration, and detection results
- Keep the existing `reference_stack` in default configuration

**Acceptance criteria**:

- [ ] Existing extraction results are identical
- [ ] Tests register a new adapter (dummy adapter)
- [ ] Multiple adapters can coexist within one project
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**: No regression in extraction time on existing fixtures (within ±10%).

#### PR-08: Generic tree-sitter Adapter (TS/TSX First)

**Purpose**: Extract comments, docstrings, and strings with tree-sitter and build a foundation for multilingual support.

**Scope of changes**:

- Add tree-sitter dependency and pin version
- TS/TSX tree-sitter adapter (prototype first)
- `unsupported` on syntax errors
- Apply mirrors using byte ranges
- Comparison tests against the existing TS lexical scanner

**Acceptance criteria**:

- [ ] `unsupported` is not emitted for valid TS/TSX files
- [ ] Comment, docstring, and string extraction results match the existing scanner (test fixtures)
- [ ] Syntax errors become `unsupported`
- [ ] Code structure matches after mirror application (V4)
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-06 (small React/TSX app)
- Metrics: extraction time, unit count, unsupported count
- Target: handle TSX within **2×** the time of the existing TS lexical scanner

**Risk**: tree-sitter grammar versions, parser maintenance, and UTF-8 offset handling. Do not silently ignore syntax errors.

#### PR-09: Inline Script / JSX/TSX Support

**Purpose**: Make JS inside `<script>` and JSX/TSX translation targets.

**Scope of changes**:

- Extract `<script>` / `<style>` as embedded languages
- Reflect translations in offsets within HTML
- Extract JSX/TSX text and attributes
- Extend V4 structural equivalence checks to embedded languages
- Verify with a single-HTML poker game prototype

**Acceptance criteria**:

- [ ] Comments and UI strings inside `<script>` become translation targets
- [ ] `inline-script` `unsupported` no longer occurs
- [ ] V4 can verify structural equivalence of HTML + JS
- [ ] audit/mirror/V4 pass on the single-HTML poker prototype
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-07 (single-HTML poker game)
- Metrics: unit count, unsupported count, V4 pass/fail, browser display
- Target: 0 `inline-script` unsupported, V4 pass

**Risk**: Detecting boundaries of embedded languages in HTML and interference with template syntax. Use tree-sitter HTML/JS grammars.

#### PR-10: Per-Language Ledger and Migration

**Purpose**: Hold translations for multiple target languages simultaneously.

**Scope of changes**:

- Change `LedgerUnit` to `translations: dict[str, TranslationText]`
- Per-language status / origin / cache
- Bump ledger schema version and migrate v1→v2
- Per-language support in mirror / verify / gate / jobs / manifest
- Tests: simultaneous ja + fr, V1/V2/V3 for both languages, V8 manifest

**Acceptance criteria**:

- [ ] Maintain ja and fr simultaneously, and both V1 checks pass
- [ ] Switching languages does not erase earlier translations
- [ ] Existing ledgers can be migrated automatically or via command
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-08 (sample workspace, ja + fr)
- Metrics: per-language translation retention, V1 pass/fail, ledger size
- Target: both languages pass V1 simultaneously, with no translation overwrite

**Risk**: Ledger compatibility, manifest hashes, and updating existing tests. Provide a migration script and rollback.

#### PR-11: Language-Independent Detection and Verification

**Purpose**: Support target languages other than Japanese.

**Scope of changes**:

- Remove or generalize dependence on `contains_cjk`
- Unicode scripts / language profiles
- V6 support for `expect_text` / `expect_scripts` / `lang`
- Generalize audit / spec / MCP
- Tests: ja / ko / fr

**Acceptance criteria**:

- [ ] V6 works for ja / ko / fr
- [ ] No hardcoded `contains_cjk` remains
- [ ] Existing Japanese cases do not regress
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**: Mainly functional tests. V6 runtime must not increase substantially compared with the existing implementation.

**Risk**: Accuracy of script detection and pages with mixed languages. Make it explicit in configuration.

#### PR-12: Context Injection, Long-Text Splitting, and TM

**Purpose**: Improve translation quality and cost.

**Scope of changes**:

- Add context to translation requests (file, symbol, surrounding code, existing translations, glossary)
- Prompt profiles
- Splitting and reassembly of long units
- TM and deduplication
- Tests: context capture, long text, TM hits, deduplication

**Acceptance criteria**:

- [ ] Translation requests include file, symbol, and surrounding information
- [ ] Protected tokens are preserved even when a long docstring is split
- [ ] TM hits are recorded in provenance and invalidated by configuration changes
- [ ] Existing translation tests do not regress
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-03 or synthetic data with many duplicates
- Metrics: number of translation requests, token count, wall time, TM hit rate
- Target: **30% or more reduction** in requests on duplicate data; a 10,000-character long unit succeeds

**Risk**: Token growth from added context, TM context mismatch, and quality changes due to prompts. Conduct A/B evaluation and sample review.

#### PR-13: Integrate Scenario E2E into V6/V7

**Purpose**: Verify large-scale UIs across multiple screens and actions.

**Scope of changes**:

- `v6_scenarios` configuration (URLs, actions, assertions, screenshots)
- Playwright scenario runner
- Reuse the project's existing E2E tests
- Expected text/scripts per target language
- Tests: multiple screens, actions, failure cases

**Acceptance criteria**:

- [ ] Scenarios with multiple screens and actions can run
- [ ] Reports the step that failed when a scenario fails
- [ ] Existing `v6_browser` works with backward compatibility
- [ ] Scenarios pass in both languages of the poker app
- [ ] All `pytest` tests pass, `ruff` clean

**Benchmark conditions**:

- Dataset: DS-07 (poker) or DS-06 (TSX app)
- Metrics: scenario runtime, pass/fail, screenshot count
- Target: scenarios with 2 or more screens succeed in both languages

**Risk**: Test flakiness, waiting for service startup, and browser dependency. Make retries and timeouts configurable.

### 5.4 Details of P2 PRs

#### PR-14: i18n Format Interoperability

- Import/export for gettext `.po`, ARB, XLIFF, i18next JSON, Android `strings.xml`, and iOS `.strings`
- Key extraction and protected tokens for existing formats
- Acceptance criteria: round-trip of sample files, coexistence with existing YAML catalogs
- Benchmark: import/export time for 1,000 messages

#### PR-15: Monorepo/Project Graph

- `projects:` manifest, package boundaries, shared glossary, dependency graph, impact analysis
- Acceptance criteria: per-package audit/mirror/verify on a 2-package monorepo
- Benchmark: per-package incremental runtime

#### PR-16: Multi-Worker/Multi-Workspace/Observability

- Multi-worker, per-workspace queues, priorities, progress, cancellation, authentication/RBAC
- Structured logs, metrics, cost estimates
- Acceptance criteria: parallel execution of 4 jobs, metrics output
- Benchmark: wall time and throughput for 4 jobs

---

## 6. Common Acceptance Criteria

Conditions common to all PRs:

- [ ] All `pytest` tests pass
- [ ] `ruff` clean
- [ ] V0–V8 and E2E do not regress for the existing 30 M3 cases, 5 realistic cases, and poker (if heavy, a representative subset + nightly run of the full set)
- [ ] The semantics of `audit` / `verify` have not changed unintentionally
- [ ] `unsupported` and `review-required` are not silently skipped
- [ ] Determinism of the ledger, manifest, and reports is maintained
- [ ] Update documentation (README, Detailed Specification, this note)
- [ ] Record benchmark results as JSON / Markdown in `benchmarks/results/`
- [ ] Do not include secrets or personal information in fixtures
- [ ] If backward compatibility is broken, provide migration and release notes

---

## 7. Benchmark Plan

### 7.1 Common Conditions

- **Environment**: Ubuntu 24.04.5, Python 3.12, Node.js 26, same machine. Record CPU/memory.
- **Measurement**: wall time from `time.perf_counter()`, peak RSS from `/usr/bin/time -v` or `resource`. Median of 3 runs per condition.
- **Cache**: cold measurements after clearing the cache; warm measurements in the same process/cache.
- **Reproducibility**: generate datasets with a fixed seed; pin OSS repositories to commit hashes.
- **Comparison**: compare baseline and improved versions on the same machine and dataset. Use relative improvement rate, not absolute time, as the primary metric.
- **Recording**: save commands, environment, datasets, and results in JSON and Markdown.

### 7.2 Datasets

| ID | Dataset | Use |
|---|---|---|
| DS-01 | 1 source file + 20,000 files under `node_modules` | Discovery pruning |
| DS-02 | 250 / 500 / 1,000 / 2,000 / 4,000 / 10,000 units (no explicit IDs) | Rematch scaling |
| DS-03 | Synthetic workspace with 1,000 files / 5,000 units | Analysis cache, translation, verify |
| DS-04 | `tests/fixtures/sample_node` (`node_modules` 45 MB / 1,304 files) | Copy strategy, setup hooks |
| DS-05 | Mixed fixture with Python-Flask + JS/TS + Jinja2 and Node-Express + Nunjucks | Stack-independent scanning |
| DS-06 | Small React/TSX app | tree-sitter, JSX/TSX |
| DS-07 | Single-HTML poker game prototype | inline script, scenario E2E |
| DS-08 | Sample workspace (ja + fr) | Multilingual ledger |
| DS-09 | 2–3 OSS repositories pinned to commits (Flask / Express / TS monorepo) | Validation on real data |

### 7.3 Benchmark Matrix

| PR | Dataset | Metric | Baseline | Target |
|---|---|---|---|---|
| PR-01 | DS-01 | `discover_source_files` time | 1.901 seconds | < 0.1 seconds |
| PR-02 | DS-02 (4,000 units) | rematch time | 1.518 seconds | < 0.2 seconds |
| PR-03 | DS-03 | predeploy verify time, cache hit rate | measured value | 2× or more speedup, hit rate 90% or higher |
| PR-04 | 1,000 units, 100 ms/unit, 8 parallel | wall time, resume time, duplicate translations | sequential 100 seconds | < 25 seconds, no retranslation on resume |
| PR-05 | DS-04 | mirror/package time, output size | measured value | 50% or more reduction |
| PR-06 | DS-05 | JS/TS unit count, unsupported count | JS/TS 0 units | JS/TS targeted, no regression |
| PR-07 | Existing fixtures | extraction time, result agreement | measured value | within ±10%, results match |
| PR-08 | DS-06 | extraction time, unsupported count | measured value | within 2× of existing TS scanner, TSX support |
| PR-09 | DS-07 | inline-script unsupported count, V4 | unsupported present | 0 unsupported, V4 pass |
| PR-10 | DS-08 | ja/fr V1, ledger size | ja only | both languages pass, no overwrite |
| PR-11 | DS-08 / ja, ko, fr | V6 pass/fail | CJK only | pass in 3 languages |
| PR-12 | Synthetic data with many duplicates | request count, TM hit rate | measured value | 30% or more reduction in requests |
| PR-13 | DS-07 | scenario pass/fail, runtime | 1 URL only | 2 or more screens, success in both languages |
| PR-14 | 1,000 messages | import/export time | measured value | practical time, round-trip match |
| PR-15 | 2-package monorepo | per-package runtime | full run | per-package incremental execution |
| PR-16 | 4 jobs | wall time, throughput | sequential | speedup via parallel execution |

### 7.4 Measurement Harness Structure (Proposed)

```text
benchmarks/
  README.md
  datasets/
    make_discovery_fixture.py
    make_synthetic_workspace.py
    make_mixed_stack_fixture.py
    make_tsx_fixture.py
  bench_discovery.py
  bench_rematch.py
  bench_verify.py
  bench_translation.py
  bench_mirror_package.py
  bench_mixed_stack.py
  results/
    2026-12-20/
      baseline.json
      pr-01.json
      ...
      summary.md
```

---

## 8. Risks and Open Issues

### 8.1 Risks

- **tree-sitter dependencies and maintenance**: Need to keep up with grammar versions and node APIs. Treat syntax errors as `unsupported`; do not silently skip them.
- **Quality degradation from parallelization and batching**: Start with “parallelizing one request per unit.” For batching, require unit IDs and validation, and maintain checks for protected tokens, terminology, and structure.
- **Context dependence of TM**: Key not only by `source_hash` but also by kind, glossary_hash, context_key, and model/configuration. Mark reuse with different context as `review-required`.
- **Schema migration for the multilingual ledger**: Provide backward compatibility for existing ledgers, manifests (V8), and reports. Migration scripts and tests are needed.
- **Excluding dependency directories**: Removing `node_modules` from mirror/deploy may prevent V5 from running. Allow choosing `setup_commands` or symlinks to L1 in configuration.
- **Cache invalidation**: Build cache keys including adapter version, configuration, glossary, model settings, and tool version. Do not return stale translations.
- **Scanning JS/TS across all stacks**: Combine exclusions and size limits to avoid picking up large numbers of vendored/minified files.
- **Benchmark fairness**: Equalize machine differences, cache state, and background load. Record relative improvement rates and medians.

### 8.2 Open Issues

- Should the first generic adapter added be TS/TSX, or Java/Go?
- Should the multi-target-language ledger use a `translations` dictionary within one file, or per-language files?
- Should the mirror/package copy strategy use hard links or copy-on-write, and how should it be handled on Windows?
- What is the default exclusion scope for generated, minified, and vendored files?
- When should human evaluation of translation quality (D5) be performed?
- How should adapter/cache versions be managed?
- Monorepo configuration format (`projects:` or per-package `.cognatesync`)?
- Handling SQLite with multiple workers (queues, locks, resumption)?

---

## 9. Roadmap

### Phase 1: Foundations for Scale (P0)

- PR-01, PR-02, PR-03, PR-04, PR-05, PR-06
- Goal: audit / verify / mirror finish in practical time on a synthetic workspace with 10,000 files / 50,000 units
- Decision point: Confirm improvement over baseline on the DS-09 OSS repositories

### Phase 2: Diversity and Multilingual Support (P1)

- PR-07, PR-08, PR-09, PR-10, PR-11, PR-12, PR-13
- Goal: TS/TSX + inline script single-HTML app, simultaneous ja + fr operation, scenario E2E
- Decision point: V0–V8 pass on the single-HTML poker prototype

### Phase 3: Large-Scale Operations and Ecosystem (P2)

- PR-14, PR-15, PR-16
- Goal: i18n format interoperability, monorepo, multi-worker, observability
- Decision point: pilot in a real team's monorepo

---

## 10. Appendix

### 10.1 Code References from the Investigation

| Target | Reference |
|---|---|
| Source discovery | [`audit/runner.py`](../../src/cognatesync_core/audit/runner.py) |
| Tree hash | [`pipeline/tree.py`](../../src/cognatesync_core/pipeline/tree.py) |
| Rematch | [`pipeline/rematch.py`](../../src/cognatesync_core/pipeline/rematch.py) |
| Verification | [`verify/runner.py`](../../src/cognatesync_core/verify/runner.py) |
| Mirror generation | [`mirror/runner.py`](../../src/cognatesync_core/mirror/runner.py) |
| Package | [`package/runner.py`](../../src/cognatesync_core/package/runner.py) |
| Ledger model | [`models.py`](../../src/cognatesync_core/models.py) |
| Template selection | [`extract/template_select.py`](../../src/cognatesync_core/extract/template_select.py) |
| HTML/template | [`extract/template_html.py`](../../src/cognatesync_core/extract/template_html.py) |
| Audit rules | [`audit/rules.py`](../../src/cognatesync_core/audit/rules.py) |
| spec | [`spec/runner.py`](../../src/cognatesync_core/spec/runner.py) |
| Placeholders | [`placeholders.py`](../../src/cognatesync_core/placeholders.py) |
| Jobs | [`server/jobs.py`](../../src/cognatesync_server/jobs.py) |

### 10.2 Measurement Log (2026-12-20)

- **Rematch**: 250 units 0.012s, 500 0.036s, 1,000 0.116s, 2,000 0.340s, 4,000 1.518s (synthetic data, no explicit IDs)
- **Discovery**: 1 source + `node_modules` 20,000 files, `discover_source_files` 1.901s, pruned walk 0.000s (as displayed)
- **Multiple targets**: In the sample workspace with 19 units, running mirror in the order ja → fr made all units fr after the fr run, and V1(ja) failed with 19 untranslated items
- **node_modules**: The test Node fixture's `node_modules` is 45 MB / 1,304 files

### 10.3 Terminology

- **unit**: A single translation target (comment, docstring, template text/attribute, message)
- **ledger**: The ledger of translation units
- **mirror**: L2. Source with translations applied + runtime catalog
- **deploy**: L3. Distribution artifact with annotations removed from the audited mirror
- **adapter**: Extraction/application implementation for each language, template, or i18n format
- **TM**: Translation memory
- **unsupported**: Items explicitly excluded from processing, such as those that cannot be parsed
- **review-required**: Items that cannot be determined automatically and require human review
