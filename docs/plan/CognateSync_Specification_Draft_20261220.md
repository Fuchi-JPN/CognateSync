# CognateSync Specification Draft

> English translation of the Japanese original: [CognateSync仕様案_20261220.md](./CognateSync仕様案_20261220.md).

- **Version**: v0.4 (M2 complete)
- **Created**: 2026-12-14 (initial version) / 2026-12-19 (M0 decisions reflected) / 2026-12-20 (M1 complete, M2 reflected, remaining M2 items reflected)
- **Positioning**: A specification draft organizing the features, architecture, and contracts to be implemented in the MVP, based on project proposal v0.2 and prior discussions. M0 decisions and M1/M2 implementation results have been reflected.
- **Source of truth**: [CognateSync Project Proposal](./CognateSync企画書_20261213.md)
- **Related documents**:
  - [English Project Proposal](./CognateSync_Proposal_20261213.md)
  - [Background to the CognateSync Proposal](./CognateSync_Origin_Story.md)
  - [PLaMo 3 Translate Operations Guide](../materials/plamo-3-translate-macbook-en-guide.md)
  - [CognateSync Architecture Review 20261215](./CognateSync_Architecture_Study_20261215.md)
  - [CognateSync M0 Decisions 20261219](./CognateSync_M0_Decisions_20261219.md)
  - [CognateSync M1-C Experiment Results 20261220](./CognateSync_M1-C_Results_20261220.md)
  - [CognateSync M2 Implementation Results 20261220](./CognateSync_M2_Results_20261220.md)
- **Status**: M1 complete (2026-12-20). M2 complete (2026-12-20: server, jobs, MCP, Web (override/approval), spec, Docker, Playwright V6)
- **Sections updated**: §3.3 (ID format), §6 (CLI gate/serve/job), §10.1 (reference stack), §10.4 (TS implementation notes), §12 (translation engine evaluation results), §15.1 (execution environment, fully local), §19 (M3 pass criteria), §20 (roadmap), §21 (open questions)
- **Note**: Among the command names, API paths, file formats, and ID examples in this document, those that are design proposals will be replaced with finalized values during implementation.

---

## 1. Purpose of This Specification

This specification defines the common terminology, components, processing contracts, check items, and permission boundaries needed to build the CognateSync MVP under the following conditions.

1. **Restrict the source tree developed by AI agents to the English source**
2. **Generate ID-tagged translation assets and an English detailed implementation guide from Japanese specifications and implementation procedure documents**
3. **Translate, audit, and regenerate a static repository, and produce a Japanese deployment that passes the checks**
4. **Provide the CLI, resident server, Web management console, and MCP server from the same core implementation**
5. **Make the translation engine a swappable contract, with PLaMo 3 Translate as the initial candidate**
6. **Use Linux as the initial verification baseline and confirm reproduction on Windows with Docker containers**

This specification avoids dependence on specific tools and allows the existing agents, CI, and translation models to be swapped.

---

## 2. Scope

### 2.1 In Scope

The MVP covers the following.

- **Development languages**: Python, Node.js. TypeScript may be used in Node.js implementations
- **Application form**: Small-scale applications with a GUI. Web applications as the baseline, with Electron as an extension candidate
- **Input language**: Japanese specifications, or Japanese specifications plus implementation procedure documents
- **Final deliverables**: A Japanese deployment repository that passes the checks
- **Translation targets**: Comments, docstrings, UI text, logs and error messages explicitly designated, and designated documents
- **Translation directions**: Japanese → English, English → Japanese
- **Evaluation scale**: Target 30 cases for the first full trial, with the ability to process dozens of diverse specifications consecutively

### 2.2 Out of Scope

The following are not implemented in the MVP.

- Translation of identifiers such as variable names, function names, and class names
- Tacit acceptance of unsupported frameworks and syntax
- Automatic guarantee of 100% translation quality
- Scaling for large-scale business applications
- Kakehashi-compatible functionality as a live translation proxy
- Deep native integration with specific coding agents
- Distribution of model weights or bundling them into the repository
- Initial support for complex UI syntax such as React

### 2.3 Terminology Conventions

The following terms are used in this document.

| Term | Meaning |
|---|---|
| MUST | Required. Implementations that do not satisfy this are not considered passing the MVP |
| SHOULD | Strongly recommended. If not satisfied, the reason must be recorded in the specification or experiment record |
| MAY | Optional |
| Agent | An AI coding agent that develops the English source |
| Operator | A person who operates the CognateSync CLI and Web management console |
| Reference stack | A combination of languages, frameworks, and test setups for which support is guaranteed |

---

## 3. Key Concepts and Constraints

### 3.1 Three-Layer Artifacts

| Layer | Logical name | Nature |
|---|---|---|
| L1 | English source repository | The single source of truth where the agent develops, tests, and fixes |
| L2 | Japanese audit mirror | An inspection artifact generated from L1 that retains references to translation management IDs |
| L3 | Japanese deployment | A distribution artifact created from L2 by removing translation management annotations unnecessary at runtime |

Constraints:

- L2 and L3 are treated as MUST-generated artifacts. Operators must not edit them directly to apply translations
- L3 may be generated only after L2 passes V1–V6
- Only translation management annotations and sidecars unnecessary at runtime are removed from L3
- Runtime i18n message keys such as `t("message.x")` must not be deleted

### 3.2 Translation Assets

The "translation dictionary" is treated as a logical asset integrating the following elements.

| Asset | Purpose |
|---|---|
| Glossary | Unification of proper nouns, business terms, and identifier terms |
| Message catalog | Key management for UI text, errors, and confirmation messages |
| Translation memory | Reuse of confirmed source/translation pairs |
| override | Preferential application of human-confirmed translations |
| Translation unit ledger | Management of correspondence between translation target nodes in L1 and IDs |
| Provenance information | Recording of source commits, asset hashes, model versions, and generation settings |

Physical formats may span multiple files, but the assets are managed logically as a consistent set.

### 3.3 ID Design

CognateSync distinguishes the following IDs.

| ID | Holder | Purpose | Handling in L3 |
|---|---|---|---|
| Project ID | All assets | Unique identification of the entire project | Management assets only |
| Term ID | Glossary | Uniqueness of term records | Management assets only |
| Message Key | Message catalog / source | Runtime text resolution | Retained |
| Translation Unit ID | Ledger / annotations | Tracking of translation target nodes | Annotations removed |
| Job ID | Resident server | Execution history of translation, audit, and generation processing | Management assets only |
| Manifest ID | Artifacts | Linking generated artifacts to provenance | Retained as needed |

IDs MUST satisfy the following.

- Stable uniqueness within their scope
- Not derived solely from line numbers
- Reuse existing IDs while preserving their meaning
- Do not allow rematching based solely on content similarity

The ID format was finalized at M0 (2026-12-19). Generated IDs consist of `prefix_` plus a 26-character ULID (Crockford Base32, uppercase), and only Message Keys use semantic dot keys.

| ID | Format | Example |
|---|---|---|
| Project ID | `proj_<ULID26>` | `proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |
| Term ID | `term_<ULID26>` | `term_01JQ8Z6K7M9N2P3Q4R5S6T7V8X` |
| Message Key | `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$` | `item.validation.required` |
| Translation Unit ID | `cs_<ULID26>` | `cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |
| Job ID | `job_<ULID26>` | `job_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |
| Manifest ID | `man_<ULID26>` | `man_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |

- IDs of deleted units remain in the ledger as `deleted` and are not reused for new nodes
- Human-readable display names are held in separate fields as `name` / `slug` (the `proj_example` / `term_inventory` in Appendix A are design examples, not finalized formats)

### 3.4 Translation Units

A translation unit is the smallest unit for translation, checks, and rematching.

| Kind | Example |
|---|---|
| `term` | "Inventory", "Purchase order" |
| `message` | Confirmation messages, error messages |
| `comment` | Comments in source code |
| `docstring` | Python docstrings, etc. |
| `document` | Paragraphs and sentences in READMEs and maintenance documents |
| `template-text` | Text nodes in HTML templates |
| `template-attribute` | `placeholder`, `title`, `aria-label`, etc. |
| `log-message` | Logs explicitly designated as user-facing |

Each unit holds at least the following.

- Persistent Translation Unit ID
- L1 repository-relative path
- Kind
- Message key or syntax position
- Hash of the source text
- Surrounding structure hash as needed
- Corresponding translation record ID
- Status: `new` / `translated` / `approved` / `changed` / `review-required` / `deleted`

### 3.5 Rematching

After code modifications, translation units are matched in the following order.

1. Match of explicit Translation Unit ID annotations
2. Match of Message Keys
3. Unique match by file path and structural path
4. Unique match by source text and surrounding structure
5. If not uniquely determined, set to `review-required` and do not apply automatically

Translations must not be copied to a different node based solely on content similarity.

---

## 4. Overall Architecture

### 4.1 Design Approach

CognateSync is configured not as "three products: CLI, Web, and MCP" but as **one core and multiple adapters**.

```mermaid
flowchart TD
  OP[Operator] --> CLI[CLI]
  OP --> WEB[Web management console]
  AG[AI coding agent] --> MCP[MCP server]

  CLI --> SRV[Resident server / API]
  WEB --> SRV
  MCP --> SRV

  SRV --> CORE[cognatesync-core]

  CORE --> AST[Language/template analysis]
  CORE --> ASSET[Translation asset management]
  CORE --> TR[Translation engine adapter]
  CORE --> GEN[Mirror/deployment generation]
  CORE --> VAL[Audit/verification]
  CORE --> JOB[Job management]
  CORE --> LOG[Provenance/reports]
```

### 4.2 Role of the Core

#### cognatesync-core

MUST:

- Parsing specifications and procedure documents and initializing assets
- Extracting translation units, assigning IDs, and rematching
- Calling translation engine adapters and checking their output
- Generating L2 mirrors
- V0–V8 verification
- Generating L3 deployments
- Generating manifests and reports
- Managing job state transitions

MUST NOT:

- Include processing that depends on the UI
- Mix in decisions specific to the CLI or MCP
- Duplicate the same processing in each adapter

#### CLI

The CLI is the first-class interface with access to all functionality.

MUST:

- Can execute all major core processing
- Can run non-interactively from CI
- Can distinguish success, failure, unsupported, and needs-review via exit codes
- Can complete basic processing in single-run mode even when the resident server is stopped

#### Resident Server

The resident server is the common foundation for the Web management console and MCP.

MUST:

- Can manage job submission, progress, and results
- Can hold the state of translation assets, mirrors, and deployments
- Can aggregate connections to translation engine adapters
- Maintains consistency under concurrent operations from multiple clients
- Does not expose confidential values in configuration files or responses

SHOULD:

- Can control processing parallelism
- Can persist processing history and reports
- Has stop, resume, and failure recovery procedures

MAY:

- Manage local startup and shutdown of translation models
- Perform continuous audits via file watching

#### Web Management Console

The Web management console is a GUI for operators.

MUST:

- Call the resident server's API
- Can display Japanese specifications, translation assets, audit results, and progress
- Allows translation confirmation, override registration, and regeneration instructions

MUST NOT:

- Implement translation processing on its own
- Directly expose agent-facing assets
- Be able to generate L3 while disabling audits

#### MCP Server

The MCP server is an auxiliary interface for AI agents.

MUST:

- Separate `agent` mode and `operator` mode
- Expose only minimal English-side information and check processing in `agent` mode
- Return violations in English
- Explicitly report when a change that fails the audit is detected

MUST NOT:

- Return the full text of the Japanese mirror or deployment to the agent
- Expose API keys, internal paths, or operator-facing translation assets
- Disable audits or verification

MCP is not an enforcement mechanism; it supplements the guarantees provided by the CLI, CI, and repository structure.

---

## 5. Permissions and Exposure Scope

### 5.1 Roles

| Role | Use | Main operations |
|---|---|---|
| `operator` | Operator | Specification intake, asset correction, translation execution, audit, regeneration, packaging |
| `agent` | AI coding agent | Referencing the English plan, term lookup, classification checks, violation reporting |
| `ci` | Automated verification | Audit, verification, report generation, rework |
| `admin` | Maintenance | Configuration changes, job cancellation, model settings management |

The initial implementation MUST distinguish `operator`, `agent`, and `ci`; `admin` is optional.

### 5.2 Information That May Be Shown to the Agent

In principle, only the following may be passed to the agent.

- English source
- English detailed implementation guide
- English coding rules
- English-side terminology needed for identifier naming
- Violation reports formatted in English
- Translation eligibility decisions

### 5.3 Information That Must Not Be Shown to the Agent

- Full text of the L2 mirror
- Full text of the L3 deployment
- Full text of the Japanese translation memory
- Full text of overrides
- Translation model API keys
- Internal paths and confidential information in audit reports
- Assets of other users or other projects

### 5.4 MCP Agent Mode Allowances

| Allowance | Content |
|---|---|
| `session_start` | Return the current English plan, allowed paths, and rules |
| `lookup_term` | Return English terms and identifier proposals |
| `classify_string` | Determine whether a string is a translation target, skip, or needs review |
| `register_ui_string` | Request registration of new UI text in the message catalog |
| `audit_working_tree` | Check L1 for violations |
| `precommit_check` | Run minimal pre-commit checks |
| `report_violations` | Return a violation list in English |

### 5.5 MCP Agent Mode Prohibitions

| Prohibition | Reason |
|---|---|
| Running `mirror` | Mirror generation is the responsibility of operators and CI |
| Running `package` | L3 generation is performed after checks pass |
| Retrieving full Japanese assets | P4 violation and context contamination |
| Direct editing of overrides | Prevents destruction of human-confirmed translations |
| Skipping audits | P7 violation |
| Obtaining API keys | Prevents secret leakage |

---

## 6. CLI Specification Draft

Command names are not final. The features to be provided in the MVP are as follows.

| Command | Purpose | Notes |
|---|---|---|
| `cognatesync init` | Initialize management assets and configuration | Register the reference stack, language, and translation engine settings |
| `cognatesync spec` | Generate the English detailed implementation guide from a Japanese specification | Update translation assets at the same time |
| `cognatesync glossary` | Extract, add, and check terms, messages, and assets | May use a subcommand form |
| `cognatesync rules` | Generate English rules for agents | For pasting into AGENTS.md, etc. |
| `cognatesync audit` | Audit L1 for rule violations, translation units, and unsupported syntax | Supports `--json` |
| `cognatesync gate` | Local verification gate (audit→mirror→verify) | No external CI required. Pass/fail via exit code |
| `cognatesync mirror` | Generate an L2 mirror for the specified language | Includes extraction and translation in the preliminary stage of V0–V6 |
| `cognatesync verify` | Execute V0–V8 | Allows selection such as `--suite predeploy` |
| `cognatesync package` | Generate the L3 deployment | Succeeds only after L2 passes |
| `cognatesync report` | Output audit, verification, and processing history | Output both human-readable and machine-readable |
| `cognatesync status` | Show synchronization status of assets, jobs, and artifacts | |
| `cognatesync serve` | Start the resident server | Entry point for Web/MCP/API |
| `cognatesync job` | Show job list, states, and logs | When using the resident server |

**Implementation status (2026-12-20)**: `init` / `spec` / `rules` / `glossary` / `audit` / `gate` / `mirror` / `verify` / `package` / `report` / `status` / `serve` / `job` have been implemented. MCP is provided via `cognatesync mcp` (stdio, agent mode, 7 tools). A Docker image (Dockerfile) and Playwright-based V6 browser checks (optional setting) have also been added.

### 6.1 Exit Codes

The CLI MUST distinguish the following.

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | General failure |
| `2` | Invalid input or configuration |
| `3` | Unsupported syntax or outside the reference stack |
| `4` | Audit violation |
| `5` | Verification failure |
| `6` | Translation engine failure |
| `7` | Job control error |

### 6.2 Output Contract

- Human-readable output makes progress and failure causes explicit
- Machine-readable output follows a stable JSON schema
- Errors include the failure code, target file, translation unit ID, and recommended fix
- Confidential values must not be written to logs

---

## 7. Resident Server API Draft

API paths are not final, but the feature groups required for the MVP are as follows.

### 7.1 Resources

| Resource | Description |
|---|---|
| Project | One development target |
| Job | Asynchronous processing such as translation, audit, and generation |
| AssetSet | Translation asset set |
| TranslationUnit | Translation target node |
| AuditReport | Audit results |
| VerificationReport | Results of V0–V8 |
| Artifact | L1, L2, and L3 artifacts |
| Manifest | Provenance information |

### 7.2 Operations

| Function | Purpose |
|---|---|
| Project registration and initialization | Register the reference stack and input materials |
| Specification translation job | Create the English plan and assets from a Japanese specification |
| Audit job | Scan L1 and detect violations |
| Translation job | Per-translation-unit or batch processing |
| Rematching job | Update ID mappings after modifications |
| Mirror generation job | Create L2 |
| Verification job | Execute V0–V8 |
| Packaging job | Create L3 |
| Report retrieval | Audit, verification, and processing history |
| Configuration reference | View configuration within role permissions |

### 7.3 Job States

```text
queued -> running -> succeeded
                  -> failed
                  -> unsupported
                  -> review-required
                  -> canceled
```

Constraints:

- There MUST be a distinction between `failed` and `unsupported`
- `review-required` artifacts must not be automatically approved as L3
- The same job has an idempotent ID, and duplicate submission can be controlled
- Ordering control for the translation API follows adapter settings

### 7.4 Progress Report

Progress includes at least the following.

- Job ID
- Current stage
- Number of target units
- Number of completed units
- Number of failed units
- Audit round number
- Most recent failure cause
- Start and end times
- Configuration hash required for reproduction

---

## 8. Web Management Console Specification Draft

The Web management console has the following screen groups.

| Screen | Purpose |
|---|---|
| Project list | Check status, latest audit, and artifacts |
| Specification input | Register Japanese specifications, procedure documents, terminology specifications, and acceptance conditions |
| Translation asset management | Check and correct terms, messages, translation memory, and overrides |
| Translation unit list | Status, translation targets, source and translated text, IDs, audit history |
| Audit report | V0–V8 results, failure classification, and rework destinations |
| Job list | Progress, start and end, reproduction procedures, model settings |
| Artifact management | Relationships among L1, L2, and L3, manifests, and check results |
| Settings | Reference stack, translation engine, check thresholds, roles |

Display constraints:

- Do not mix with agent-mode assets
- Confidential values are masked
- Do not display an L3 that failed the audit as "distributable"
- Distinguish manually confirmed ranges from unconfirmed ranges

---

## 9. MCP Server Specification Draft

### 9.1 Modes

| Mode | Connection source | Purpose |
|---|---|---|
| `agent` | Coding agent | Implementation assistance and violation checks |
| `operator` | Operator tools | Asset corrections and job operations |

In the initial MVP, implementing `agent` mode is required, and `operator` mode is optional.

### 9.2 Tools Exposed in Agent Mode

| Tool | Input | Output |
|---|---|---|
| `session_start` | project ID | English rules, plan reference, allowed paths, constraints |
| `lookup_term` | Term, context | English term, identifier proposals, prohibited translations |
| `classify_string` | String, position, kind candidates | `translate` / `skip` / `review-required` |
| `register_ui_string` | String, purpose, proposed key | Registration result, Message Key |
| `audit_working_tree` | Target scope | Violation list, failure codes, fix policy |
| `precommit_check` | Changed files | Pass/fail, check ID, English messages |
| `report_violations` | Target ID | Detailed fix proposals in English |

### 9.3 Response Rules

- Responses are in English in principle
- Do not return Japanese source or translated text as-is
- Do not include confidential paths or API keys
- For unsupported syntax, return "action required" rather than "you may continue implementation"
- Audit results include the audit round and verification ID

### 9.4 Relationship to Enforcement Mechanisms

MCP is the assistive aspect. It does not guarantee the following.

- That the agent always calls it
- That the agent always complies with responses
- That it prevents access to files outside the working tree

The enforcement aspect is handled through repository separation, pre-commit, CI, and V1–V8 via the CognateSync CLI.

---

## 10. Reference Stack and Analysis Targets

### 10.1 Initial Reference Stack (Finalized in M0)

At M0 (2026-12-19), the following two stacks were established as the initial reference stack, and Electron is not included as a required MVP stack (to be re-evaluated at M4).

| Family | Finalized stack | Main analysis targets |
|---|---|---|
| Python Web | Python 3.12 + Flask 3 + Jinja2 3 + pytest 8 / i18n: thin `t(key)` + `locales/{lang}.json` / persistence: SQLite (stdlib) | Python comments, docstrings, strings, Jinja2 templates |
| Node.js Web | Node.js 26.x Active LTS + TypeScript 7.x (strict) + Express 5 + Nunjucks 3 + node:test + tsc / i18n: thin `t(key)` + `locales/{lang}.json` / persistence: SQLite (`node:sqlite`) | Comments, strings, Nunjucks templates, UI attributes |

- Out of scope: frontend frameworks such as React/Next.js, configurations requiring a bundler, Electron (MVP)
- Playwright is the primary candidate for the GUI check tool and will be finalized as D8 during M1–M2
- Support scope is not determined by language name alone. Support is provided **per reference stack, where the parser, replacer, and checker are all in place**
- M1-C implementation note: TypeScript uses the latest stable **7.1.2** as of M1-C (`nodenext` + `commonjs` are used because `moduleResolution=node10` was removed in TS7)

### 10.2 Analysis Contract

Each language adapter MUST provide the following.

- Syntax analysis and structure extraction
- Extraction of comments and docstrings
- Extraction and classification of string literals
- Extraction of template text and attributes
- Reconstruction after replacement
- Diff information for detecting syntax breakage
- Explicit reporting of unsupported syntax

### 10.3 Python Constraints

- Python AST handles docstrings and expressions, but comments are extracted separately using `tokenize` or similar
- Preserve comment positions, line breaks, and indentation
- Do not break line continuations, multiline strings, type hints, or the expression parts of f-strings
- Check whether docstring translation affects `__doc__` or string comparison tests

### 10.4 Node.js / TypeScript Constraints

- Extract comments using parser trivia or similar
- Do not translate string literals uniformly
- If JSX or similar is adopted, distinguish text, attributes, and expressions
- Protect Unicode escapes and expressions inside template literals
- Keep client-side and server-side message catalogs consistent

M1-C implementation note: The TS/JS adapter is a lexical scanner without an external parser (it scans comments/JSDoc/strings/template literals with quote matching). Structural paths are ordinal positions within the file (`comment/0`, etc.), and V4 is judged by code equality after comment removal. There are limitations with regular expression literals and complex template expression nesting; replacing the adapter with tree-sitter or similar will be considered from M2 onward (see M1-C Experiment Results §6 for details).

### 10.5 GUI Template Constraints

At least the following are subject to checks.

- Text nodes
- `title`
- `placeholder`
- `alt`
- `aria-label`
- Form labels
- Buttons, menus, and dialogs
- Error text shown conditionally

Unsupported template notations must not be silently passed through.

---

## 11. Specification and Procedure Document Processing

### 11.1 Inputs

Users can input the following.

- Japanese specifications
- Japanese implementation procedure documents
- Terminology specifications
- Required screens and transitions
- Acceptance conditions
- Proper nouns that are not translated
- Target application form

### 11.2 Processing Stages

1. Parsing input documents
2. Extraction of terms, screen names, messages, states, and operations
3. Assignment of IDs
4. Initialization of the glossary and message catalog
5. Generation of the English detailed implementation guide
6. Addition of unregistered Japanese expressions to assets
7. Back-translation or semantic verification of key requirements
8. Presentation of items requiring user confirmation
9. Finalization of the plan and assets

### 11.3 English Detailed Implementation Guide

The English detailed implementation guide MUST include at least the following.

- Scope and non-goals
- Functional requirements
- Screens and navigation
- Data model
- Application structure
- Localization architecture
- Message catalog references
- Comment and docstring rules
- Validation and error handling
- Tests and acceptance checks
- CognateSync packaging requirements

### 11.4 Handling of Unregistered Expressions

New Japanese strings that appear during guide generation must not be left unregistered.

- Assign an ID
- Add to translation assets
- Check for conflicts with existing terms
- Confirm loss of meaning in important requirements via back-translation
- Set items that must not be finalized automatically to `review-required`

---

## 12. Translation Engine Specification

### 12.1 Adapter Contract

The translation engine is invoked per translation unit, not for the entire repository.

The adapter MUST receive the following.

- Translation Unit ID
- Source text
- Kind
- Target language
- Protected items list
- Required terms list
- Minimal necessary context
- Specification of the return structure

The adapter MUST return the following.

- Corresponding Translation Unit ID
- Translated text
- Model and settings used
- Status: normal completion, truncation, or failure

### 12.2 Post-Translation Checks

The core checks the following before returning translations to the source.

- ID match
- Match of the number of target units
- Placeholder match
- Protected items match
- Presence of prohibited characters or extraneous explanatory text
- Consistency with the glossary
- `finish_reason` or an equivalent completion state

Translations that fail these checks must not be applied to L2.

### 12.3 Initial Candidate Model

PLaMo 3 Translate is the initial evaluation candidate.

- `pfnet/plamo-3-translate-31b-MLX-4bit`

The following operational constraints of this model are taken into account.

- It is dedicated to translation and cannot be used for chat, instruction following, or code generation
- The `system` role cannot be used
- The translation direction is specified with `target_lang`
- Language codes are lowercase, and region subtags such as `en-US` cannot be used
- `glossary` is passed as a list
- Passing `context` stabilizes terminology
- `temperature` defaults to `0`
- `stop` specifies model-specific special tokens
- Generation speed is roughly 9.5–9.9 tok/s, and total throughput is nearly fixed even when parallelism is increased
- The practical input limit is about 16,000 tokens. A safe split guideline is about 12,000 tokens
- Prefill throttling may occur with long inputs
- Translations may be cut off when `max_tokens` is insufficient, so the completion state must always be checked
- It is a model for Apple MLX and cannot be used to bundle weights and run in Linux/Windows containers

The translation engine evaluation criteria were finalized in §5 of the M0 decision document (evaluation set of 80 units, contract check 100%, glossary compliance rate 95% or higher, average human evaluation 4.0 or higher, reproducibility 95% or higher, consecutive-run failure rate 1% or lower, throughput recorded). M1-C measurements (2026-12-20, PLaMo 3 Translate): contract check 80/80 (100%), glossary compliance 79/80 (98.75%), reproducibility 10/10 (100%), 0 failures in 100 consecutive runs, average 1.892 seconds per request. Human sample evaluation (20 items) is pending, and the samples have been generated in `experiments/plamo_eval_human_review.md`. The adoption decision (D5) is **provisional adoption (conditional)**.

### 12.4 Model-Independent Requirements

Without fixing on the initial candidate, the translation engine is made replaceable with a model or service satisfying the following.

- Structured input/output
- Protection of placeholders and code fragments
- Compliance with the glossary and override
- Control of temperature and reproducibility settings
- Rate control and ordering control
- Provenance recording
- Explicit errors on failure

### 12.5 Caching and Reproducibility

- Caching can be used when the source text, language, kind, terminology, model, and settings are identical
- Confirmed translation memory takes priority
- If an override exists, it always takes priority
- Record cache hits and misses in provenance
- Record the model name, version, settings hash, and prompt version in the manifest

### 12.6 Style and Terminology

- Specifying `form` is allowed for Japanese translations
- Easy Japanese is managed as a variant of Japanese, not as a separate language
- The glossary and override take priority over model-generated translations
- If terminology varies within the same project, V3 fails

---

## 13. Verification Specification

### 13.1 Verification Items

| ID | Name | Content |
|---|---|---|
| V0 | Asset integrity | Checks of schemas, IDs, references, duplicates, and missing items |
| V1 | Translation coverage | Zero untranslated translation targets and unresolved keys |
| V2 | Placeholder protection | Match of placeholders, protected code fragments, and tags |
| V3 | Terminology consistency | Consistent with the glossary and override, with no prohibited translations |
| V4 | Structural equivalence | Match of syntactic structure excluding translation target nodes |
| V5 | Build and tests | Successful build and tests for L1 and L2 |
| V6 | Japanese GUI | Confirmation of Japanese display of primary screens and dynamic messages |
| V7 | Deployment integrity | After L3 generation, confirmation of build, tests, startup, and absence of unnecessary IDs |
| V8 | Provenance and reproducibility | Recording of source of truth, assets, model, settings, and regeneration procedures |

### 13.2 Definition of V1

V1 must satisfy the following.

- Zero untranslated units among extracted translation units
- Zero unresolved message keys
- Zero unknown nodes outside the reference stack
- No remaining `review-required`

### 13.3 Implementation Definition of V4

V4 checks that the syntactic structure matches when translation target nodes are restored to their original source text. Per-file comparison results include at least the following.

- File path
- Parser used
- Type of difference
- Target node ID
- Whether it is repairable

### 13.4 Implementation Definition of V6

In V6, the following are confirmed for the primary screens and primary operations defined in the specification.

- Display of Japanese text
- Translation of dynamic messages
- Translation of confirmation and error text
- Absence of fatal layout breakage
- Absence of remaining English UI text

It does not include complete accessibility checks or translation quality evaluation.

### 13.5 Implementation Definition of V7

V7 is executed against L3.

- Removal of translation management annotations
- Retention of runtime message keys
- Successful build
- Successful tests
- Startup confirmation
- Absence of unnecessary ID annotations
- Confirmation of correspondence with the manifest

### 13.6 Definition of "100% Multilingual Support"

"100% multilingual support" in this system is limited to the following.

> Coverage of defined translation targets is 100%, and the requested verification items pass.

It does not guarantee the following.

- Absence of mistranslations
- Natural Japanese
- Complete consistency with the specification
- All operation paths tested
- Full accessibility support

---

## 14. Failure Codes and Rework

### 14.1 Failure Codes

| Code | Meaning |
|---|---|
| F0 | The coding model cannot build an English application as specified |
| F1 | L1 cannot comply with rules such as i18n |
| F2 | Extraction, templates, or syntax are unsupported |
| F3 | Translation omissions, placeholder anomalies, or terminology anomalies |
| F4 | Syntactic breakage or test failures due to Japanese localization |
| F5 | ID collisions, loss, or mismatches |
| F6 | Untranslated Japanese GUI, display defects, or functional differences |
| F7 | Breakage after L3 generation |
| F8 | Infrastructure failures such as model connection, resources, or tools |
| F9 | Japanese translation quality does not meet the practical criteria |

### 14.2 Repair Order

1. Confirm whether the tool can detect and reject it
2. If the issue is on the L1 side, fix L1
3. If the issue is in translation assets, fix the dictionary or override
4. If the parser is unsupported, narrow the scope or formally implement support
5. If the translation model lacks capability, evaluate another model
6. Do not resolve issues ad hoc by directly editing L2 or L3

---

## 15. Execution Environment and Distribution

### 15.1 Initial Baseline Environment

Linux is the baseline for initial development and verification. The baseline environment is as follows.

- Ubuntu 24.04
- Python 3.12
- Node.js 26.x Active LTS
- Docker
- OpenAI-compatible translation API
- Translation model services running locally or within a trusted network

**The execution platform is fully local (D19, decided 2026-12-19).** There are zero external SaaS services or billing contracts required for execution; Git, the verification gate, the resident server, Web, MCP, and translation (local LLM) all run locally (within the LAN if needed). Only cloud LLM APIs are optionally selectable in configuration. External CI such as GitHub Actions is an optional additional means and is not a functional requirement.

M2 implementation note (2026-12-20): The resident server is a FastAPI + uvicorn REST server (OpenAPI auto-generated), and jobs use a single worker with `.cognatesync/jobs.db` (SQLite, WAL). MCP is stdio (`cognatesync mcp`, agent mode, 7 tools). The Web management console is a minimal server-side-rendered (Jinja2) version.

GPU is not assumed. GPU use is decided after checking drivers, libraries, VRAM, and the inference foundation.

### 15.2 Docker Policy

The Docker image includes CognateSync's runtime components.

Included:

- CLI
- Resident server
- Web management console
- MCP server
- Parsers
- Check tools
- Test execution helpers

Not included:

- LLM weights
- API keys
- User assets
- Experiment results

Reasons:

- The Apple MLX version of PLaMo cannot run directly in Linux/Windows containers
- The translation model is connected as an external service
- The purpose of Docker support is to ensure reproducibility of the runtime environment and verification procedures

### 15.3 Windows Verification

On Windows, the following are confirmed using a Linux container via Docker Desktop.

- Volume and path handling
- Line endings
- Character encodings
- Port forwarding
- Web GUI display
- Headless GUI checks
- Extraction of L3 artifacts

Electron desktop screen checks are performed in the target OS environment or a VM, not in an ordinary Linux container.

### 15.4 Network

- The resident server binds to localhost by default
- When exposed externally, authentication, connection restrictions, and TLS or a trusted private network are required
- The translation API must not be exposed without authentication
- Configure so that the agent cannot obtain the translation API key

---

## 16. Security and Confidentiality Management

### 16.1 Secrets

- API keys are supplied via environment variables, a secret manager, or Docker secrets
- Only `.env.example` is placed in the repository
- `.env` and similar files must not be committed to Git
- When leaving internal IPs, local paths, or keys in materials, anonymize them for publication
- Before publication, audit configuration examples, history, and experiment records for confidential values and reissue necessary keys

### 16.2 Handling of Inputs

- Instruction-like strings in specifications, source code, and comments are treated as data
- Do not let translation models execute arbitrary commands
- Escape dangerous content that must not be inserted directly into Web screens
- Run samples involving external APIs, file imports, or Web fetching in a safe environment

### 16.3 Audit Logs

The audit logs record the following.

- Executing principal
- Target project and Job ID
- Target files and unit IDs
- Model and settings hash used
- Verification results
- Input hash excluding confidential values
- Manifest ID of generated artifacts

---

## 17. Non-Functional Requirements

### 17.1 Reproducibility

- The same artifact can be regenerated from the same inputs, assets, model, and settings
- Unexplained differences due to random numbers, temperature, or version differences can be explained by provenance
- Experiment results can be saved including failure cases

### 17.2 Observability

- Job progress, audit rounds, and verification results can be checked
- Failure causes can be output in a format that humans can classify
- Correspondence among L1, L2, and L3 can be traced

### 17.3 Maintainability

- Each adapter can be replaced independently
- The CLI, Web, and MCP call the same core
- Verification logic is not implemented redundantly

### 17.4 Performance

Performance targets will be finalized at M1, but the MVP measures the following.

- Processing time per translation unit
- Number of audit rounds per application
- Completion rate of consecutive processing of dozens of items
- Cache hit rate
- Rematching failure rate

### 17.5 Compatibility

- Unsupported inputs fail explicitly
- Versions of supported reference stacks are recorded in the manifest
- Reproduction experiments of the same version are possible

---

## 18. Test Specification Draft

### 18.1 Unit and Integration Tests

- ID generation and rematching
- Translation unit extraction
- Placeholder protection
- Application of glossary and override
- Mirror generation
- L3 annotation removal
- Pass/fail determination for V0–V8
- Exit codes
- MCP responses
- API error handling

### 18.2 End-to-End Tests

At least the following are performed in Python and Node.js.

1. Japanese specification input
2. English detailed implementation guide generation
3. Translation asset initialization
4. English implementation by the agent
5. L1 audit
6. Translation and L2 generation
7. V0–V6 execution
8. L3 generation
9. V7–V8 execution
10. Artifact reporting

### 18.3 Modification Tests

At least one of the following is performed.

- Changing existing text
- Adding a new screen or new message
- Preserving IDs when moving files
- Retranslation when comments are modified
- Reusing unchanged translations
- Regenerating and rechecking L2 and L3

### 18.4 Large-Scale Tests

Performed in M3. The target number of cases is 30, and the following are recorded.

- L1 development success rate
- Translation pipeline success rate
- L3 reach rate
- Completion rate without manual intervention
- Failure code distribution
- Number of audit rounds
- Sample evaluation of translation quality
- Processing time

---

## 19. Pass Criteria (M3, Finalized at M0)

The following were finalized at M0 (2026-12-19).

### 19.1 Test Scale

- 30 cases (15 Python + 15 Node.js)
- 5 subjects × 3 specification variations (Lv1 Basic / Lv2 Standard / Lv3 Extended) × 2 stacks
- Subjects: task management (ToDo), bulletin board, inventory management, weather information display, Markdown notes
- Specifications are fixed and pre-registered before M3 starts
- **M3 pre-registration (2026-12-20)**: `docs/m3/test_matrix.yaml` (30 cases), `docs/m3/specs/` (15 Japanese specifications), `docs/m3/procedure.md` (test procedure), `experiments/m3_stats.py` (statistics), and `experiments/m3_case.py` (case helper). Windows (Docker) verification is performed after construction in the Linux environment is complete

### 19.2 Terms

- **Valid L1**: The state in which L1 passes `audit` (zero rule violations, zero unsupported syntax)
- **Final completion**: L3 generation and reporting are complete, and all of V1–V8 have passed
- **Translation pipeline success**: An L3 that passes V1–V8 can be generated from a valid L1

### 19.3 Pass Criteria

- There is a successful example using the same core for both Python and Node.js
- Final completion rate of **80% or higher** (24 or more of 30 cases)
- Translation pipeline success rate of **90% or higher** against valid L1
- **Zero** cases of falsely reporting a failed L3 as passing
- No dependence on core modifications specific to individual applications (**0 cases**; adjustments to settings and assets are allowed)
- All V1–V8 pass for passing applications
- Confirm the modification scenarios (the six items in §18.3) in at least one case
- Store processing results, failure reasons, and reproduction procedures for all cases
- Record the completion rate without manual intervention (not a criterion; material for M4 decisions)

---

## 20. Correspondence with the Roadmap

| Milestone | Scope to be finalized in this specification |
|---|---|
| M0 (completed 2026-12-19) | Reference stacks, ID format, translation engine evaluation criteria, M3 pass criteria |
| M1 (completed 2026-12-20) | core, CLI, AGENTS.md generation, local verification gate, minimal translation pipeline, a small number of GUI applications |
| M2 (completed 2026-12-20) | Resident server, MCP agent mode, all CLI commands, verification suite, Docker image, Playwright V6 |
| M2 second half | Minimal Web management console (implemented 2026-12-20: overrides/approvals/job submission) |
| M3 (preparation complete 2026-12-20) | 30-case consecutive test and statistics (subjects, specifications, procedures, and statistics scripts pre-registered) |
| M4 | Decisions on other languages, Electron, and plugin forms |

---

## 21. Open Questions

| ID | Item | Decision timing | Status |
|---|---|---|---|
| D1 | Finalize the initial Python reference stack | M0 | **Finalized (2026-12-19)** |
| D2 | Finalize the initial Node.js Web/UI stack | M0 | **Finalized (2026-12-19)** |
| D3 | Whether to include Electron as a required stack | M0–M1 | **Out of MVP scope (2026-12-19; to be re-evaluated at M4)** |
| D4 | Physical placement of L1, L2, and L3 | M1 | **Finalized (2026-12-20): separate repositories (sibling directories)** |
| D5 | Adoption criteria for the translation model | M1 | **Provisional adoption (conditional, 2026-12-20)**: PLaMo. Automated criteria passed; human evaluation pending |
| D6 | Serialization format of translation assets | M1 | **Finalized (2026-12-20): YAML (glossary/messages/ledger) + JSON (locales/manifest)** |
| D7 | Policy for embedding IDs in docstrings, etc. | M1 | **M1 uses a sidecar approach (ledger). Inline annotations in the future** |
| D8 | Selection of a GUI automated check tool | M1–M2 | **Playwright implemented as an optional setting (`checks.v6_browser`) (2026-12-20)**. Real browser checks run only when configured |
| D9 | Combination of development model and translation model | M1 | Open |
| D10 | Final M3 case count and success rate thresholds | End of M2 | **Finalized (2026-12-19)** (record the reason if changes are needed before M3 starts) |
| D11 | Scope of manual translation review | M2 | Open |
| D12 | Final value of the iteration limit R | M1–M2 | Provisional 5 (to be finalized in M1–M2) |
| D13 | License and component reuse conditions | Before publication | Open (core provisionally MIT) |
| D14 | Detailed API specification such as REST/GraphQL for the resident server | Before M2 | **Finalized (2026-12-20): REST + JSON + OpenAPI (FastAPI), jobs in a SQLite queue** |
| D15 | Minimal feature set of the Web management console | M2 second half | **Implemented (2026-12-20)**: overview/jobs/units (overrides and approvals)/assets/reports |
| D16 | Asset viewing scope permitted in MCP agent mode | Before M2 | **Finalized (2026-12-20): English side only (7 tools, stdio)** |
| D17 | Docker image splitting method | M2 | **Implemented as a single image (2026-12-20)**: Python 3.12 + Node 26 + TypeScript + Flask/pytest + CLI/server/MCP |
| D18 | Environment for Electron checks | M2–M4 | Open |
| D19 | Execution platform | — | **Finalized (2026-12-19): fully local** |

---

## 22. Correspondence Table with the Project Proposal

| Project proposal requirement | Coverage in this specification |
|---|---|
| Three layers: English source, mirror, and deployment | §3.1 |
| Translation assets with unique IDs | §3.2–§3.5 |
| English detailed implementation guide | §11.3 |
| Dictionary registration of unregistered Japanese expressions | §11.4 |
| Distribution of rules to agents | §5.2–§5.5, §9 |
| Static audit and iteration | §13, §14 |
| Use of a translation-dedicated LLM | §12 |
| V1–V5 checks | §13 |
| Japanese GUI confirmation | §13.1 V6 |
| Deployment after removal of management annotations | §3.1, §13.1 V7 |
| Provenance and reproducibility | §12.5, §13.1 V8 |
| Linux first, Docker reproduction | §15 |
| Integrated structure of CLI, Web, and MCP | §4–§9 |
| PLaMo candidate | §12.3 |

---

## Appendix A. Draft Logical Schema for Translation Assets

```yaml
schema_version: 1
project_id: proj_example
terms:
  - id: term_inventory
    source:
      ja: 在庫
    target:
      en: stock
    identifier: stock
    status: approved
    note: "inventory ではなく stock を使う"

messages:
  - id: msg_item_required
    key: item.validation.required
    source:
      ja: 品目名を入力してください。
    target:
      en: Enter an item name.
    status: approved
    placeholders: []

translation_units:
  - id: cs_01JEXAMPLE0001
    kind: comment
    path: app/services/stock.py
    message_key: null
    source_hash: sha256:...
    glossary_ids:
      - term_inventory
    status: translated
    current_translation:
      lang: ja
      text: "予約済みの備品も、実在庫が少なければ警告対象に含める"
    origin:
      model: plamo-3-translate-31b-MLX-4bit
      config_hash: sha256:...
```

## Appendix B. Draft Manifest Schema

```json
{
  "schema_version": 1,
  "project_id": "proj_example",
  "source_commit": "<commit>",
  "source_hash": "<hash>",
  "language": "ja",
  "glossary_hash": "<hash>",
  "translation_memory_version": "<version>",
  "translation_engine": {
    "name": "plamo-3-translate-31b-MLX-4bit",
    "version": "<version>",
    "configuration_hash": "<hash>"
  },
  "generator_version": "<version>",
  "checks": ["V0", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8"],
  "generated_at": "<timestamp>"
}
```

## Appendix C. Draft English Rules for Agents

```markdown
# Localization rules (CognateSync)

- Work only in the English source tree.
- Write all comments and docstrings in English.
- Never hard-code user-facing text.
- Use the designated i18n mechanism for every user-visible message.
- Do not translate identifiers, configuration keys, paths, URLs, SQL, regular expressions, or protocol values.
- Keep identifiers consistent with the English naming glossary.
- Mark intentional exceptions explicitly with the approved CognateSync markers.
- Do not open or modify the localized mirror or deployment tree.
- Do not change source structure merely to pass localization checks.
- Add or update tests with implementation changes.
```

## Appendix D. Example Translation Request

```json
{
  "translation_unit_id": "cs_01JEXAMPLE0001",
  "source_text": "予約済みの備品も、実在庫が少なければ警告対象に含める",
  "source_lang": "ja",
  "target_lang": "en",
  "kind": "comment",
  "context": "Python GUI application for equipment inventory management.",
  "protected": ["status", "reserved"],
  "glossary": [
    {"source": "備品", "target": "equipment"},
    {"source": "在庫", "target": "stock"},
    {"source": "予約済み", "target": "reserved"}
  ],
  "temperature": 0
}
```

## Appendix E. Example Translation Response Check

```text
unit_id:                 cs_01JEXAMPLE0001 (OK)
target_lang:             en (OK)
kind:                    comment (OK)
finish_state:            stop (OK)
placeholders:            expected=[], actual=[] (OK)
protected tokens:        expected=[status, reserved], actual=[status, reserved] (OK)
glossary violations:     none (OK)
unexpected instruction:  none (OK)
verdict:                 ACCEPT
```

## Appendix F. Example Audit Report

```text
Application: inventory-manager-ja-spec-007
Source commit: 8b9c...
Glossary hash: 4ef1...
Translation model: plamo-3-translate-31b-MLX-4bit
Audit round: 2 / 5

V0 asset schema:      OK
V1 coverage:          318 / 318 translated (OK)
V2 placeholders:      OK
V3 glossary:          OK
V4 structure:         OK (AST equal modulo localized nodes)
V5 source build/test: OK
V5 mirror build/test: OK
V6 Japanese GUI:      7 / 7 primary screens confirmed
V7 package:           OK (tracking annotations removed; runtime keys preserved)
V8 provenance:        OK

Source implementation status: PASS
Translation pipeline status:  PASS
Manual review:
  - 12 UI messages checked
  - 8 comments sampled
  - No known blocking warnings

Output: Japanese deployment repository
```

## Appendix G. Example Experiment Results Table

| Spec ID | Stack | L1 dev | L1 audit | L2 verify | L3 package | Japanese GUI | Manual intervention | Time | Failure code |
|---|---|---|---|---|---|---|---|---:|---|
| GH-001 | Python Web | Pass | Pass | Pass | Pass | Pass | None | - | - |
| GH-002 | Node.js Web | Pass | Fail | - | - | - | Retry 2 | - | F1 |
| GH-003 | Python Web | Fail | - | - | - | - | - | - | F0 |
