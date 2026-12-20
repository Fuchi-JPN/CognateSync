# CognateSync Architecture Study

> English translation of the Japanese original: [CognateSyncアーキテクチャ検討_20261215.md](CognateSyncアーキテクチャ検討_20261215.md).

- **Version**: v0.1 draft for discussion
- **Created**: 2026-12-15
- **Positioning**: A study document for finalizing, within Specification Draft v0.1 (2026-12-14), especially the "integration methods with coding agents (CLI / Web admin screen / MCP server)" and the overall architecture
- **Prerequisite documents**: CognateSync企画書_20261213.md v0.2 / CognateSync仕様案_20261214.md v0.1
- **Figures**: CognateSyncアーキテクチャ図_20261215.png / .svg (overall picture of this study)
- **Status**: Under discussion. "Recommended" in this document is not a decision but material for judgment at M0

---

## 1. Central issues of the study

Kakehashi was a "simple API proxy between coding agents and LLM engines", whereas CognateSync:

1. Generates and manages three-layer artifacts (L1/L2/L3)
2. Accumulates and rematches translation assets
3. Performs audit (V0–V8) and iteration
4. Provides interfaces for both humans (operators) and AI agents

Because it handles these, **it cannot be designed around a single connection point**. In particular, for agent integration, Specification Draft §4 lists multiple entry points—"CLI, resident server, Web admin screen, MCP server"—but the following remain undecided:

- Division of roles and priorities among the entry points
- Which entry point to use for which agent interaction (ensuring generality)
- API standard for the resident server (D14)
- Asset viewing scope permitted via MCP (D16)

## 2. Design goals (restatement of constraints from the specification)

| ID | Goal | Source |
|---|---|---|
| A1 | A single core logic. No duplication to CLI/Web/MCP | Specification Draft §4.1, §17.3 |
| A2 | All major processing completes with the CLI alone even when the resident server is stopped | Specification Draft §4.2 |
| A3 | A structure in which quality is enforced **even if the agent does not cooperate** | Specification Draft §9.4, Proposal P4/P7 |
| A4 | No lock-in to a specific agent or specific protocol | Proposal: non-goals |
| A5 | Regenerate the same artifacts from the same inputs, assets, and settings (reproducibility) | Specification Draft §17.1 |
| A6 | The translation engine can be swapped via configuration (local LLM/cloud API) | Specification Draft §12.4 |
| A7 | The MVP is Linux-based and reproducible with Docker. No GPU requirement | Specification Draft §15 |

## 3. Overall picture: the "3 layers + 2 aspects" structure

```mermaid
flowchart TB
  subgraph L3P["Product adapter layer (thin)"]
    CLI[CLI<br/>cognatesync]
    WEB[Web management console<br/>for operators]
    MCP[MCP server<br/>agent mode]
  end

  subgraph L2S["Service layer (two forms, same code)"]
    SRV[Resident server (FastAPI)<br/>job queue + REST]
    IPC[In-process direct calls<br/>one-shot CLI mode]
  end

  subgraph L1C["Core cognatesync-core (pure domain library)"]
    ASSET[Translation asset management]
    EXTRACT[Language adapters<br/>AST/template analysis]
    REMATCH[Rematching]
    TR[Translation engine<br/>adapter]
    GEN[L2/L3 generation]
    VER[Verification V0–V8]
    REPORT[Reports/manifest]
  end

  CLI --> IPC --> L1C
  CLI -.optional.-> SRV
  WEB --> SRV
  MCP --> IPC
  SRV --> L1C
```

**The biggest structural decision**: The three entry points (CLI/Web/MCP) are not "three parallel products" but **three thin adapters over the same core** (maintaining the policy of Specification Draft §4.1). What this study newly clarifies is:

- **Provide the service layer in two forms—"in-process direct call" and "resident server"—from the same code** (a structural solution that satisfies A2)
- The MCP server **does not assume a resident server** (it calls the core directly via stdio). Minimize agent-side setup

## 4. Agent integration: the "two-aspect" model

A typical mistake in designing agent integration is "leaving quality to the agent's correct use of CognateSync tools". Specification Draft §9.4 explicitly rejects this. Therefore, we separate the integration methods into **two aspects of different natures** and design them separately.

### 4.1 Assistive Aspect (Assistance Plane) — "Make doing the right thing easy"

The agent uses it **voluntarily**. The system works even if it is not used.

| Means | Role | Generality | Cost |
|---|---|---|---|
| **AGENTS.md (+ rules generation)** | Injection of conventions and terminology reference at session start | Highest (de facto standard as of 2026. Adopted by 26.3% of popular GitHub repositories and 59.6% of top-starred ones. Read by Codex/Cursor/Copilot/Gemini CLI/Claude Code) | Zero (static text) |
| **CLI** | Execution of terminology lookup, classification, registration, and audit | High (all agents can execute a shell) | Zero (no schema injection; deterministic) |
| **MCP server (agent mode)** | Provide CLI-equivalent operations in a structured, typed manner | Medium (supported by major agents except Aider and others; a standard with 97 million SDK downloads per month) | Nonzero (schema tokens; mitigated by lazy loading) |

### 4.2 Enforcement Aspect (Enforcement Plane) — "No leaks even if they do not comply"

Guarantees that **do not depend on the agent's will**. Place the final line of defense for quality here.

| Means | Guarantee |
|---|---|
| **Physical repository separation (L1/L2/L3)** | P4: Japanese assets do not exist in the agent's working tree |
| **pre-commit hook (CLI invocation)** | Minimal check immediately before commit (precommit_check) |
| **Verification gate (local CLI)** | Gate for audit / mirror / verify. This gate also catches `--no-verify` bypass (no external CI required) |
| **CLI exit codes (0–7)** | Mechanical discrimination of success, failure, unsupported, violation, and non-passing |
| **package generation condition** | Do not generate L3 unless there is a manifest that passed V1–V6 (P7) |

### 4.3 Design principle

> **"The assistive aspect holds even if any one of its means is missing, and the enforcement aspect holds even if the agent ignores all of it."**

With this principle, MCP-incompatible agents (such as Aider) can participate equivalently via CLI + AGENTS.md, and even in environments that refuse even CLI execution (hosted agents), the verification gate preserves quality. **The generality problem is resolved not by "which means to choose" but by "providing all means as thin skins over the same core and placing guarantees outside the means."**

## 5. Entry point matrix by interaction

Organize, for each interaction, which entry point provides each of the 7 tools in Specification Draft §9.2.

| interaction | Primary channel | Alternative channel | Enforcement-aspect backing |
|---|---|---|---|
| Injection of session conventions and terminology reference | **AGENTS.md** (`cognatesync rules` generates and commits it) | MCP `session_start` (returns the same content dynamically) | Not required (it is guidance) |
| Terminology lookup (at naming time) | MCP `lookup_term` | `cognatesync glossary lookup <term>` | V3 (terminology consistency) is ensured by the audit |
| Pre-check of string classification | MCP `classify_string` | `cognatesync classify` | The classification pass of the audit makes the final decision |
| New registration of UI text | MCP `register_ui_string` | `cognatesync glossary add-message` | V1 (0 unresolved keys) ensures it |
| Pre-commit check | git pre-commit → `cognatesync audit --fast` | Manual CLI execution | The verification gate reruns the same check (the hook exists only for early failure) |
| Receiving violation reports | `cognatesync report --audience agent` (local execution, English) | MCP `report_violations` / optional CI comment | The verification gate itself |
| Pipeline from specification ingestion to L3 generation | Operator CLI / local verification gate / Web | — | V0–V8 + package generation condition |

**Consequence**: MCP is an optimization of convenience, and it is designed to be functionally a subset of the CLI (MCP tools = typed wrappers for CLI subcommands). This automatically satisfies A1 (no logic duplication).

## 6. Design of each component

### 6.1 cognatesync-core (core)

- **Pure Python library**. UI-independent, CLI/MCP-independent (MUST NOT in Specification Draft §4.2).
- Proposed package structure:
  ```text
  cognatesync_core/
    assets/        # glossary, message catalog, TM, override, ledger, provenance
    extract/       # language adapters (python/ jinja2/ node-ts/ ...)
    rematch/       # rematching (5 stages)
    translate/     # translation engine adapters (OpenAI-compatible = default)
    generate/      # L2 mirror generation / L3 annotation removal
    verify/        # V0–V8
    report/        # audit reports, manifest
    job/           # job state transitions (queued/running/succeeded/...)
  ```
- **Injection of external boundaries**: Make file system access, translation API calls, and time retrieval injectable as ports (interfaces). The purposes are (a) determinism in unit tests (directly tied to A5 reproducibility verification) and (b) absorbing Docker/local differences.
- Translation engine adapter: **Adopt OpenAI-compatible Chat Completions as the default contract** (satisfying the model-agnostic requirement in §12.4 through standardization of the API format). PLaMo-specific parameters (`target_lang`/`glossary`/`form` in `chat_template_kwargs`) are stored in the "extended parameters" slot on the engine configuration side. In the real-machine verification on 2026-12-15 (experiments/plamo_smoke_test.py), the behavior of 7 normal cases and 5 error cases was confirmed.

### 6.2 CLI (first-class interface)

- Implementation: a thin wrapper over the core (Click/Typer family). In single-shot mode, it calls the core directly in-process (no server required).
- In addition to the 12 commands in Specification Draft §6, define **agent-oriented subcommands** (`glossary lookup` / `classify` / `audit --fast`) as the canonical CLI-side definition, and make MCP tools wrappers for them (consequence of §5).
- The stable schema for `--json` output (§6.2) is **generated from a common schema definition** for both the CLI and REST API (a single schema source in pyproject).
- Exit codes 0–7 are a "common language" referenced with the same meaning by the verification gate, hooks, and MCP.

### 6.3 Resident server (optional infrastructure)

- **Positioning**: Infrastructure for the Web admin screen and simultaneous operation by multiple clients. It does not replace CLI single-shot mode.
- Implementation: **FastAPI + uvicorn**. REST + JSON + **automatic OpenAPI schema generation** (recommended answer to D14).
  - Do not adopt GraphQL. Reasons: (a) the consumers are the Web screen, verification gate, and scripts, with low client diversity; (b) a machine-readable contract via OpenAPI is more directly tied to A1/A5 (reproducibility and testing); (c) it does not share a failure surface with MCP/CLI.
- Job execution: **in-process asyncio worker + SQLite queue**. Do not include external brokers such as Celery/Redis in the MVP (do not add operational components). Idempotent job IDs and state transitions remain as in Specification Draft §7.3.
- Progress: polling (`/v1/jobs/{id}`) as the basis; add SSE if needed for the Web screen in the latter half of M2.
- Default `localhost` binding. Token authentication + TLS when exposed externally (§15.4).

### 6.4 MCP server (agent mode)

- Implementation: official MCP Python SDK. **Calls the core directly over the stdio transport** (no resident server required). `--transport http` is a future option.
- Tools: the 7 tools in Specification Draft §9.2 (`session_start` / `lookup_term` / `classify_string` / `register_ui_string` / `audit_working_tree` / `precommit_check` / `report_violations`).
- **Each tool calls the same core function as the corresponding CLI subcommand** (implementation form of the consequence in §5).
- Recommendation for D16 (asset viewing scope): agent mode sees the English side only. Japanese originals are not included in the `lookup_term` return value (only English terms and identifier proposals). Responses are in English (§9.3).
- operator mode is omitted in the MVP (optional as in Specification Draft §9.1), because the CLI has equivalent functionality.

### 6.5 Web admin screen (latter half of M2)

- Implementation: **server-side rendering (Jinja2 + HTMX)**. Do not introduce a build chain such as React (because of the out-of-scope declaration in §2.2 and minimizing maintenance components).
- The screens are the 8 screens in Specification Draft §8. They only call the API (MUST NOT: custom translation processing).
- The main purpose is manual confirmation (resolving `review-required` and registering overrides). This is the only area where a GUI is clearly superior to the CLI.

### 6.6 Git integration (hooks and local verification gate)

- `cognatesync init` generates `.git/hooks/pre-commit`, which calls `cognatesync audit --fast`.
- The verification gate is provided as a **local CLI command** (e.g., `cognatesync gate`), which runs `audit` → `mirror` → `verify` in order and returns pass/fail via exit code. Neither a resident server nor external CI is required.
- **The hook and the verification gate run the same check twice** (hook = improved developer experience, verification gate = guarantee). Since the hook can be bypassed with `--no-verify`, it is not counted as a guarantee.
- CI templates such as GitHub Actions may be bundled as **optional additional means**, but they are not a system requirement.

## 7. Physical placement (recommendation for D4)

| Option | P4 (do not show Japanese to agents) | Operation | Evaluation |
|---|---|---|---|
| Directory within the same repository | ✗ Mixed into the working tree | Easiest | Not acceptable (as stated in the Proposal) |
| Same repository, separate branch | △ Readable via `git show`, etc. | Easy | Questionable. Risk of leakage via branch references |
| **Separate repository (sibling directory)** | ✓ Physically absent | Moderate | **Recommended** |

Recommended layout:

```text
~/src/
  myapp/                  # L1 English source (agent's working target)
  myapp-ja-mirror/        # L2 generated-artifact repository (generated and pushed by CognateSync)
  myapp-ja-deploy/        # L3 generated-artifact repository (same as above)
```

- L2/L3 are generated by CognateSync and automatically committed (manual editing prohibited = P2). `.cognatesync/` assets are placed on the L1 side (fixes come from the asset side = P3).
- Why make L2/L3 git repositories: reviewability of diffs, investigation when V4/V7 fail, and "retaining generated artifacts with provenance" (A5).
- Topologically, sibling directories on the same host are the default, and specifying a remote push destination allows any CI execution form (not required).

## 8. Docker and distribution (recommendation for D17)

- The MVP is a **single image** (CLI + server + MCP + parsers + verification tools). Do not include a translation model (§15.2). API keys are environment variables.
- Decide on image splitting after language adapters increase and the image grows bloated (D17 can be decided at M2).
- Windows verification uses Linux containers in Docker Desktop (§15.3).

## 9. Correspondence with the roadmap

| Milestone | Work added by this study |
|---|---|
| M0 | Finalize decisions on physical placement (§7), API standard = REST/OpenAPI (§6.3), and MCP scope (§6.4) together with D1/D2 |
| M1 | Highest priority: skeleton of core + CLI + enforcement aspect (pre-commit hook and local verification gate). **AGENTS.md generation (`cognatesync rules`) is provided from M1** (because of zero cost and maximum generality) |
| M2 | MCP agent mode (stdio), resident server, jobs, all CLI commands |
| Latter half of M2 | Web admin screen (manual confirmation, overrides) |
| M3 | 30-case trial. Add usage rates by interaction (MCP/CLI/unused) to the metrics |

**Rationale for not building MCP in M1**: All interaction uses are covered by AGENTS.md + CLI (§5), and the enforcement aspect is also completed in M1. MCP is a "convenience optimization", and rather than building it out before actual agent behavior data is available from the 30-case trial (M3), it is more verifiable to build it lightly immediately after M2 implementation is complete. However, **core function signatures must be cut at the granularity of 7 tools from M1** (to maintain the consequence of §5).

## 10. Risks and countermeasures

| Risk | Countermeasure |
|---|---|
| The agent bypasses pre-commit | Do not count the hook as a guarantee. The local verification gate is the final line of defense (§4.2) |
| MCP schemas crowd the agent's context | Fix the tool count at 7, support lazy loading, minimize responses |
| CLI and MCP implementations duplicate each other | Mechanically test (from a single schema source) that MCP tools call the same core functions as CLI subcommands |
| Inconsistency between resident server state and asset files | The server holds no hidden state. State is limited to SQLite (jobs) and `.cognatesync/` (assets) |
| Instruction injection into AGENTS.md (fake conventions from outside) | Mark the section generated by `cognatesync rules` with delimiter comments, and regenerate and compare diffs during verification |
| Differences in translation API specifications (PLaMo-specific parameters, etc.) | Absorb via extended parameter slots + adapter configuration. Fix the contract to the OpenAI-compatible format |

## 11. Open questions (recommendations presented by this study)

| ID | Item | Recommendation | Final decision |
|---|---|---|---|
| D4 | Physical placement of L1/L2/L3 | Separate repositories (sibling directories) | M0 |
| D14 | Resident server API standard | REST + JSON + automatic OpenAPI generation / polling | M0 |
| D16 | Asset scope for MCP agent mode | English side only. Do not include Japanese originals in lookup_term return values | M0 |
| D17 | Docker image splitting | Single image for MVP; revisit splitting at M2 | M2 |
| (New) | Web screen technology | Jinja2 + HTMX (no build chain) | Latter half of M2 |
| (New) | MCP implementation timing | M2 (but design core functions at 7-tool granularity from M1) | M0 |
| D19 | Execution platform | **Fully local and self-contained**. Zero external SaaS or paid contracts required for execution. Cloud LLM APIs are optional | **Decided 2026-12-19** |

## 12. Local self-containment policy (added 2026-12-19)

**Policy**: Zero external services or paid contracts are required to run CognateSync. All components run on a single Linux host (within a LAN if needed), and only the LLM can optionally select a cloud API via configuration.

| Element | Realization under local self-containment |
|---|---|
| Git / Git host | Local git only. No remote repository required. L1/L2/L3 can be local repositories in sibling directories |
| CI | The "verification gate" = a local CLI command (`cognatesync gate`, etc.) runs audit → mirror → verify → package eligibility. External CI is optional |
| Resident server / Web admin screen | Bound to localhost. Not exposed externally |
| MCP server | Calls the core directly via stdio (no server required) |
| Translation engine | Default is a local LLM (PLaMo on the LAN, etc.). Cloud APIs are optional via configuration (A6) |
| Hook | `cognatesync init` generates `.git/hooks/pre-commit` locally |

**Basis for the guarantee**: `package` refuses to generate without a manifest that passed V1–V6 (P7). Since verification always runs every time L3 is generated, the quality gate for final artifacts closes locally even if hooks are bypassed or the agent ignores conventions. External CI is "an additional means for noticing earlier", not where the guarantee resides.

## 13. References

- AGENTS.md / CLAUDE.md census (22,854 repositories): arXiv 2610.31715 — https://arxiv.org/html/2610.31715v1
- AGENTS.md guide and risks: NeuralTrust — https://neuraltrust.ai/blog/agents-md
- MCP adoption status (97 million SDK downloads per month): MCP extensibility standard — https://github.com/bcbeidel/toolkit/blob/main/docs/context/mcp-extensibility-standard.md
- Summary of the MCP vs CLI debate: Hugging Face Blog — https://huggingface.co/blog/nielsr/mcp-vs-cli
- MCP vs CLI Decision Guide: claude-code-ultimate-guide — https://github.com/FlorianBruniaux/claude-code-ultimate-guide/blob/main/guide/ecosystem/mcp-vs-cli.md
- PLaMo 3 Translate real-machine verification (2026-12-15): experiments/plamo_smoke_test.py (this repository)
