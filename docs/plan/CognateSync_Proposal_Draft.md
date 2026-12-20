# CognateSync Proposal (Draft v0.1)
> English translation of the Japanese original: [CognateSync企画書_下書き.md](CognateSync企画書_下書き.md).

- Created: 2026-12-11
- Positioning: An AI development methodology for non-English languages (implementation form undecided; §7 defines the decision criteria)
- Status: Draft. To be revised based on the verification results in §9
- Author: (to be filled in)
- Evidence level: **A** full text confirmed / **B** summary of search results and bibliographic details only / **C** the author's observation. All research and reports cited in this document are B or lower

---

## 1. Summary

- **Problem**: In LLMs trained and calibrated mainly on English, coding is most stable in English; mixing in non-English languages such as Japanese causes output to break down or other languages to be mixed in.
- **Proposal**: Split the source tree into "the English tower (source of truth)" and "a tower for each language (mirror)", and have the AI develop only in the English tower. Non-English towers are generated from the static repository after the session, and audits are repeated to confirm completeness.
- **Core mechanisms**: (1) a glossary at the specification stage, (2) rules for agents, (3) static audit and iteration after the session, (4) mirror generation, (5) structural equivalence checks. Non-English versions are generated artifacts and are not edited by hand.
- **Target**: Users in Japan and other minor-language regions being able to develop and use applications in their native language.
- **Implementation form**: Until a de facto standard is established for plugins, a Git-mirror-based approach (CLI + CI) is the default.
- **Verification**: Test the hypothesis with a comparative experiment of three conditions (direct in native language / stream translation / CognateSync).
- **Withdrawal criteria**: If repeated static audits cannot translate everything, or cannot prevent code corruption, reduce scope or stop, record the reasons, and move on.

---

## 2. Background and Problems

### 2.1 Instability of Non-English Output (Reports and Observations)

| # | Fact / Observation | Source | Evidence |
|---|---|---|---|
| 1 | For Qwen4-35B-A3B, since 2026-12-04 there have been successive reports that Chinese and English words are mixed into responses in German, Russian, French, Polish, Italian, Japanese, and other languages. In one measurement, responses in German containing Chinese were 5% without reasoning and 11% with reasoning (the previous generation Qwen3.6 had 0 of 336). It is said to occur even with non-quantized 16-bit weights. A corrective LoRA of about 18MB has been released | [Report](https://pasqualepillitteri.it/ja/news/40288/qwen4-35b-gengo-konzai-lora) (effectively almost a single outlet), [GitHub release history](https://github.com/zephel01/Abyss/releases/tag/v1.3.251) | B |
| 2 | There is research investigating whether English-only calibration impairs low-resource languages under expert pruning (REAP). On the other hand, some reports say that English-only calibration still transfers across languages, so conclusions are split | [arXiv 2611.07654](https://arxiv.org/pdf/2611.07654), [arXiv 2610.15578](https://arxiv.org/pdf/2610.15578), REAP: [arXiv 2510.13999](https://arxiv.org/abs/2510.13999) | B |
| 3 | In MoE, performance in a given language is said to correlate strongly with routing similarity to English | [arXiv 2510.04694](https://arxiv.org/pdf/2510.04694) | B |
| 4 | CJK languages such as Japanese consume more tokens in cloud tokenizers than English with the same meaning (average 1.6× for o200k, average 2.0× for cl100k). Measured values in the CodeRouter documentation | [CodeRouter](https://pypi.org/project/coderouter-cli/) | B |
| 5 | In the author's environment (a Mac with 64GB of memory, a pruned local LLM), coding ability was preserved while Japanese generation broke down | Kakehashi README | C |

Note: Research conclusions are split, and the cause of the Qwen4 contamination is still at the stage of the author's claim, not a confirmed diagnosis. This project does not assume a specific cause; it aims to "work around variation in model-side multilingual quality outside the model, regardless of the cause."

### 2.2 Limitations of the Prior Implementation: Stream Translation (Kakehashi) (Evidence C)

- Implemented as an automatic Japanese↔English translation API proxy (Alpha 0.1).
- **Observation**: Stream processing had many translation omissions, and no post-hoc checks were possible.
- **Hypothesized cause**: In a stream, structures such as code blocks, identifiers, and tool calls cannot be grasped as a whole, and fragments are processed before they are finalized, so there is no opportunity to inspect.
- **Implication**: Move to a design where audits can be repeated on a static state (a repository) whose structure is finalized.

### 2.3 What Existing i18n Lacks

Externalizing UI text is possible with existing i18n mechanisms. What is lacking is the following four points.

1. A mechanism to make AI agents follow the rules
2. Comprehensive auditing of everything, including comments, docstrings, documents, and logs
3. Verification of structural equivalence between the source of truth and the mirror
4. Fixing terminology at the specification stage

---

## 3. Goals and Non-Goals

### Goals

| ID | Content |
|---|---|
| G1 | Users in Japan and other minor-language regions can develop and use applications in their native language |
| G2 | Keep the LLM context in a single language (English) |
| G3 | Mechanically confirm 100% completeness of non-English versions through repeated static audits |
| G4 | Detect code corruption (structural mismatch) |

### Non-Goals

- Extending the live translation proxy (Kakehashi). It remains as a component of the conversation layer, but is not the core of this project
- Translation of identifiers (variable names, function names) (out of scope for the MVP)
- Guaranteeing translation quality or replacing human review
- A general-purpose translation management system (TMS)
- Dependence on a specific model, vendor, or agent

---

## 4. Concept: The English Tower and Non-English Towers

- **Idea**: Because English and non-English are crammed into a single source tree at the same time, output breaks down with low-performance LLMs (Tower of Babel). Make the English tower the core of development and place non-English towers alongside it to realize non-English source trees.
- **Name**: CognateSync. A cognate is a word in each language that diverged from a common source. We keep trees for each language, which diverged from the same source, synchronized (sync).
- **Tagline idea**: *One tower per language. English is the foundation.*

### Principles

| ID | Principle |
|---|---|
| P1 | English is the source of truth |
| P2 | Mirrors are generated artifacts and are not edited by hand |
| P3 | Human corrections go into the glossary, translation memory, and override files (on the source-of-truth side) |
| P4 | Agents see only the English tree. Do not put mirrors in the working tree or context |
| P5 | Make everything mechanically checkable |

---

## 5. Target Users and Value

- **Primary**: Individual developers and beginners in Japan and other minor-language regions who want to use AI coding in their native language.
- **Secondary**: Users of pruned or quantized local LLMs where non-English output breaks down. Teams for which non-English comments and documents are necessary for maintenance.
- **Value provided**: Users write specifications in their native language and receive and maintain code (comments and text) in their native language. AI operates only in English.
- **Basis for demand (current)**: Reports of language mixing have appeared in multiple languages (B). However, there is no primary data on paid demand or adoption intent. Verify through issues and usage reports after release (§9 H0).
- **Out of scope**: Developers who are fine with English.

---

## 6. Method (Workflow)

```mermaid
flowchart TD
  A[Step 0: English specification and glossary] --> B[Step 1: Distribute rules to agents]
  B --> C[Step 2: Code in English (source of truth)]
  C --> D[Step 3: Static audit]
  D -->|rule violation| C
  D --> E[Step 4: Generate mirror]
  E --> F[Step 5: Verify V1–V5]
  F -->|Fail: classify cause| D
  F -->|Pass| G[Step 7: Distribute non-English versions as final deliverables]
```

### Steps

0. **Making the Specification English and Building the Glossary**: From the native-language specification, list all non-English elements. Replace them with English or language-independent keys (something like variable names). Finalize the glossary and have humans confirm it by back-translation.
1. **Rule Distribution**: Give the agent the following rules. Screen text must always go through `t("key")`. Write comments and docstrings in English. Identifiers follow the glossary. Do not hard-code natural-language strings.
2. **Coding in English**: Develop with the English tree as the source of truth.
3. **Static Audit**: After the session ends, scan the repository.
   - 3a. Detect rule violations (such as hard-coded text) and fix them on the source-of-truth side (send back to the agent).
   - 3b. Extract translation targets (keys, comments, docstrings, documents).
4. **Mirror Generation**: Generate trees per language using the glossary, translation memory, and a translation engine (LLM or machine translation).
5. **Verification**: Mechanically check V1–V5 below.
6. **Iteration**: If it fails, classify the cause (rule violation / translation omission / corruption), fix it, and return to step 3. At most R times (tentatively 5).
7. **Deliverable**: Distribute the non-English mirror as the final deliverable (branch, tag, release).

### Targets to Translate and Targets Not to Translate

| Translate | Do not translate |
|---|---|
| Screen text (via `t("key")`), comments, docstrings, READMEs and documents, user-facing logs and error messages | Identifiers, protocol and configuration keys, regular expressions, SQL, paths, URLs, JSON of tool calls, language-independent test expectations |

Ambiguous strings require an explicit marker (e.g., `# cognate: skip`); do not classify them by guessing.

### Verification Items

| ID | Content |
|---|---|
| V1 | Coverage: zero untranslated translation targets |
| V2 | Placeholders and tags match the source of truth |
| V3 | Matches the glossary (no terminology drift) |
| V4 | Structural equivalence: the syntax tree excluding translation-target nodes matches the source of truth |
| V5 | Build and tests pass on both the source of truth and the mirror |

### Definition of "100% Multilingual Support"

Translation-target node coverage is 100% and V1–V5 all pass. This is achievement against the definition and does not mean translation quality is 100%.

---

## 7. Implementation Form

### 7.1 Common Core

`cognatesync-core` (provisional): glossary, scanning (syntax-tree based), mirror generation, verification, reporting.

### 7.2 Default: Git-Mirror-Based (CLI + CI)

- **Placement options**

| Option | Pros | Cons |
|---|---|---|
| A directory in the same repository | Simple structure | Non-English gets mixed into the agent's working tree, violating P4 |
| A separate branch (regenerated in CI) | Working trees are separate. Easy to treat as generated artifacts | Requires branch operation |
| A separate repository | Fully separable | More synchronization and history management |

Tentatively, a separate branch or a separate repository. The reason is P4 (keep the agent's working tree English-only).

- **Provenance recording**: Record the source-of-truth commit, glossary hash, and translation memory version in `.cognatesync/manifest.json`.
- **Human corrections**: Place `.cognatesync/overrides/<lang>.yaml` and the glossary on the source-of-truth side. Do not edit mirrors by hand.
- **Command ideas**: `init`, `glossary`, `audit`, `mirror`, `verify`, `report`.

### 7.3 Plugin Form

The adoption condition is "a standard for plugins or skills adopted in common by multiple major coding agents is established." Until then, substitute with a thin procedure of rule files and CLI calls. Once the standard is established, attach thin adapters to the core.

### 7.4 Positioning of Kakehashi

An optional component limited to translating the conversation layer (natural language only). If the English source is the premise, it need not touch code or tool calls. Because leaks in streams are expected, it is not used to generate deliverables.

### 7.5 Reuse of Existing Components

- Adopt i18n formats and libraries (gettext, ICU, i18next, etc.).
- Use existing parsers for syntax analysis.
- For translation memory and glossary mechanisms, consider existing formats (TMX, TBX, etc.).
- Check component licenses (e.g., LocaleCI is shown as FSL-1.1, which may restrict reuse for competing uses).

---

## 8. Prior Art and Differentiation

| Example | Overview | Difference from This Project |
|---|---|---|
| [LocaleCI](https://github.com/martinez1991/localeci) | A CLI and GitHub Action that translates i18n files with an LLM per commit and mechanically verifies placeholders and so on | Targets i18n files. Comments, specifications, agent rules, and equivalence checks are out of scope |
| [DialectOS](https://github.com/KyaniteLabs/DialectOS) | An MCP server and CLI specialized for translating Spanish dialects. Includes a tool that translates only comments and preserves code | A standalone translation tool. No repository-wide audit or iteration |
| [LILT](https://github.com/aleaz/lilt) | For LaTeX. Segments by syntax tree, hides macros and math, manages in translation memory, and adopts after verification | Targets LaTeX. The ideas can be used as reference |
| [translint](https://pypi.org/project/translint/) | Inspection of translation files. Can be introduced as a skill for AI agents to inspect their own i18n changes | Limited to inspection of translation files |
| [llm-proxy-babylon](https://github.com/tverney/llm-proxy-babylon) | A proxy that pre-translates non-English prompts into English and forwards them to the LLM | A live proxy. Does no static audit |
| [AdaptiveAPI (LLMTrans)](https://github.com/DeeJayTC/LLMTrans) | An API proxy that translates bidirectionally with DeepL and similar and has a glossary | Same as above |
| [CodeRouter](https://pypi.org/project/coderouter-cli/) | A router that sits between coding agents and LLMs. Has routing based on the CJK ratio | Not a translation layer. A candidate for integration |
| [LiteLLM Proxy](https://docs.litellm.ai/docs/proxy/call_hooks) | Has hooks that insert processing before and after requests | A candidate for the plugin form (§7.3) |
| Corrective LoRA, language token restrictions | Suppress language mixing inside the model | Modifies weights or decoding. This project works around it on the outside |

**Differentiation points**: (1) rules for agents and a glossary at the specification stage, (2) comprehensive repository-wide auditing including comments and documents, (3) structural equivalence checks between source of truth and mirror, (4) a configuration that runs the agent only on the English tree (P4).

---

## 9. Verification Plan

### Hypotheses

| ID | Hypothesis |
|---|---|
| H0 | Demand: there are users who want development and use in their native language (issues and usage reports after release) |
| H1 (core) | If audits are repeated in a static state, omissions are fewer than with stream translation, and coverage converges to 100% |
| H2 | Agents can follow the rules (via keys, English comments) within R rounds of feedback |
| H3 | Equivalence checks can detect code corruption, and regeneration or repair can resolve it |
| H4 (secondary) | Keeping the context in English reduces language mixing and token consumption |

### Experimental Design (Tentative)

- **Conditions**: A: direct coding in the native language (Japanese) / B: stream translation (Kakehashi) / C: CognateSync
- **Subjects**: 5 small applications (e.g., ToDo, CSV aggregation CLI, bulletin board, weather API display, Markdown notes)
- **Models**: 3 types (open-weight models with reported language mixing, a pruned local MoE, a cloud control)
- **Trials**: 3 each
- **Metrics**: rule compliance rate, number of audit rounds, final coverage, corruption count (V4/V5 failures), language mixing count, token count, elapsed time
- **Recording**: Publish all results including failures, with reproduction steps

### Success Criteria (Tentative; Finalized Before the Experiment)

- A majority of C-condition trials pass all of V1–V5 within R rounds
- Fewer translation omissions and corruptions than condition B

---

## 10. Stopping Conditions and Withdrawal Criteria

The core hypothesis (H1) is that "repeating repository audits in a static state converges to 100% multilingual support." If any of the following applies, reconsider the approach.

| ID | Condition |
|---|---|
| T1 | Non-convergence: After the maximum R rounds of iteration, a majority of trials still fail to reach V1. Even repeated static audits cannot translate everything |
| T2 | Corruption: Cases remain where V4 or V5 fails and regeneration or repair does not resolve it. Code corruption cannot be prevented |
| T3 | Compliance: Agent rule violations remain even after repeated feedback (H2 does not hold) |

**Decision**: If any of T1–T3 applies, choose one of: (a) narrow the scope to the key-based approach for UI text, (b) change the implementation form, or (c) stop and publish the negative results. Record the reasons and move on.

---

## 11. Risks and Countermeasures

| Risk | Countermeasure |
|---|---|
| The agent does not follow the rules | Detect violations in audits and send them back. Measure the compliance rate (H2) |
| Divergence between source of truth and mirror (dual management) | Make mirrors generated artifacts and do not edit them by hand (P2). Manage provenance in the manifest |
| String classification is ambiguous | Require explicit markers |
| Translation quality for minor languages | Supplement with the glossary and override files, and make the system amenable to human review. Do not guarantee quality |
| Handling of identifiers | Out of scope for the MVP. Consider later |
| Model evolution weakens the premise | Design without assuming a cause, and revisit if the premise breaks. There are cases where a corrective LoRA appears within days |
| Component licenses | Check before adoption (§7.5) |
| Name collision | Run the checklist in §14 |
| OSS operation load | Adopt a no-individual-support policy and put issue templates in place first |
| Uncertainty of demand | Verify H0 through usage reports after release and reduce scope according to the results |

---

## 12. Roadmap (Exit Conditions, Not Time Periods)

| Stage | Content | Exit condition |
|---|---|---|
| M0 | Finalize the proposal, check the name | Of the open questions (§15), those needed for the MVP are decided |
| M1 | Minimal experiment (1 app, 1 model) | Understand trends in rule compliance rate and iteration count |
| M2 | CLI MVP (`audit`, `mirror`, `verify`; Japanese only) | V1–V5 pass for 1 app |
| M3 | Conduct and publish the comparative experiment (§9) | Can determine T1–T3 |
| M4 | Extend to other languages, decide the implementation form (presence of a plugin standard) | Finalize the approach |
| M5 | Release (English README, Japanese README) | A third party can reproduce following the steps |

---

## 13. Operating Policy as OSS

- **License**: MIT (tentative; align with component licenses)
- **Documentation**: English and Japanese READMEs. A quick start that runs in 5 minutes
- **Support**: State clearly that individual support is not provided, and prepare issue templates
- **Published measurements**: Publish experiment results including failures, with reproduction steps

---

## 14. Name

- **CognateSync**: Keep cognates synchronized (sync).
- **Collision check (as of 2026-12-10)**: A name identical to "CognateSync" itself was not found in searches. However, "Cognate" has multiple name collisions, as follows.
  - The programming language Cognate
  - PyPI's `cognate`, npm's LLM adapter `cognate`, a Ruby gem
  - Cognate, a scheduling app with synchronization features
- **Pre-release checks**: GitHub, PyPI, npm, domains, and the Japan Platform for Trademark Information (J-PlatPat). Consult experts for trademark judgments.
- **Repository name ideas**: `cognatesync` or `cognate-sync`

---

## 15. Open Questions

| # | Item | Criteria / method for decision |
|---|---|---|
| 1 | Placement of mirrors (separate branch or separate repository) | Can P4 be upheld? Operational effort |
| 2 | Whether to adopt the plugin form | Has a standard common to multiple major agents been established? |
| 3 | Target languages | Start with Japanese; add other languages as demand warrants |
| 4 | Translation engine (LLM or machine translation, local or cloud) | Quality, cost, confidentiality |
| 5 | Handling of identifiers | Decide based on M1–M2 results |
| 6 | License | Alignment with component licenses |
| 7 | Name check | Checklist in §14 |
| 8 | Iteration count R and success criteria values | Finalize based on M1 results |

---

## Appendix A. Example Glossary

```yaml
terms:
  - ja: 在庫
    en: stock
    identifier: stock
    note: "inventory ではなく stock を使う"
  - ja: 発注
    en: purchase order
    identifier: purchase_order
```

## Appendix B. Example Agent Rules (English)

```markdown
# Localization rules (CognateSync)

- Write all comments and docstrings in English.
- Never hard-code user-facing text. Use `t("key")` for every message shown to users.
- Name identifiers according to `.cognatesync/glossary.yaml`.
- Do not touch the localized mirror branch. Work only on the English tree.
- If a string must stay untranslated, mark it with `# cognate: skip`.
```

## Appendix C. Example Audit Report

```text
Audit round 2 / max 5
- V1 coverage:      312 / 318 nodes translated  (FAIL: 6 missing)
- V2 placeholders:  OK
- V3 glossary:      OK
- V4 structure:     OK (AST equal modulo localized nodes)
- V5 build & tests: OK (source), OK (mirror)
Cause classification: 4 translation gaps, 2 rule violations (hard-coded strings)
Next action: regenerate mirror; send 2 violations back to the agent
```

## Appendix D. Sources

- Qwen4 35B language mixing (report): https://pasqualepillitteri.it/ja/news/40288/qwen4-35b-gengo-konzai-lora
- Language token restriction release history: https://github.com/zephel01/Abyss/releases/tag/v1.3.251
- REAP: https://arxiv.org/abs/2510.13999
- English calibration and non-English: https://arxiv.org/pdf/2611.07654
- Cross-language transfer of calibration: https://arxiv.org/pdf/2610.15578
- MoE multilingual routing: https://arxiv.org/pdf/2510.04694
- CodeRouter: https://pypi.org/project/coderouter-cli/
- LiteLLM hooks: https://docs.litellm.ai/docs/proxy/call_hooks
- LocaleCI: https://github.com/martinez1991/localeci
- DialectOS: https://github.com/KyaniteLabs/DialectOS
- LILT: https://github.com/aleaz/lilt
- translint: https://pypi.org/project/translint/
- llm-proxy-babylon: https://github.com/tverney/llm-proxy-babylon
- AdaptiveAPI (LLMTrans): https://github.com/DeeJayTC/LLMTrans
