# CognateSync Project Proposal

- **Version**: v0.2 Proposal
- **Created**: 2026-12-13
- **Purpose**: An auditable multilingual source-generation framework that enables users in non-English-speaking regions to develop AI applications in their native language
- **Purpose of This Document**: A revised proposal that incorporates the draft's requirements, differences from the draft, feasibility assessment, MVP scope, and validation methods
- **Original Japanese Document**: [CognateSync企画書_20261213.md](https://github.com/Fuchi-JPN/CognateSync/blob/main/docs/plan/CognateSync%E4%BC%81%E7%94%BB%E6%9B%B8_20261213.md)
- **Language Note**: This document is an English translation of the original Japanese document. If any ambiguity or discrepancy arises, the Japanese original takes precedence.
- **Note**: The performance of the models, external services, and supported configurations described in this document must be verified through separate experiments. This document does not present the results of experiments that have not been conducted.

---

## 1. Executive Summary

CognateSync is a system for developing applications with AI agents from specifications and implementation procedures written in Japanese or other non-English languages, and producing an English source tree together with non-English source trees for translation, auditing, and distribution.

The immediate motivation for this project is the difficulty Japanese-speaking users face when using local LLMs for application development. These models may demonstrate strong coding performance in English while producing unstable Japanese output due to factors such as pruning, quantization, and biases in training. Rather than modifying the models themselves, CognateSync addresses this issue through the design of the development workflow and the structure of its deliverables.

The basic policies are as follows.

1. **AI agents develop only the English source tree.**
2. **Generate translation assets with unique IDs and a detailed English implementation plan from the Japanese specification.**
3. **After the syntax and translation targets have been finalized, perform translation, auditing, and regeneration at the repository level.**
4. **Separate the Japanese audit mirror from the Japanese deployment version, from which translation-management annotations have been removed.**
5. **Use a specialized translation LLM with strong Japanese-English and English-Japanese translation capabilities and an understanding of code as the default translator. Bilingual dictionaries, translation memory, and overrides supplement the translation LLM.**
6. **Automatically inspect for missing translations, invalid ID references, placeholder inconsistencies, structural changes, and build and test failures.**
7. **Rather than promising 100% translation quality, explicitly define what can be inspected, what requires human review, and the conditions for stopping when failures occur.**

The MVP will not end with a one-off demonstration using a single ToDo application. It will primarily target Python and Node.js and provide Japanese specifications for small GUI applications. The initial objective is to establish the basic mechanisms with a small number of applications, then validate generality with approximately ten applications, and finally generate Japanese deployment versions from English source trees using the same tool and process for several dozen specifications.

### 1.1 One-line Project Summary

> **Develop in English. Deliver in your language.**

### 1.2 Current Feasibility Assessment

- **An MVP targeting small GUI applications**: Relatively feasible
- **Mechanisms for detecting missing translations and corruption of code structure**: Highly feasible
- **Supporting limited reference configurations for Python and Node.js**: Relatively feasible
- **Supporting any language and any framework**: Not realistic for the initial MVP
- **A fully automated guarantee of translation quality**: Not achievable, and therefore excluded from the project objectives
- **Usefulness for target users**: Potentially high, but to be confirmed through experiments and usage reports after release

---

## 2. Background and Problems

### 2.1 Instability of Non-English AI Coding

Running local LLMs with limited memory may require techniques such as quantization or expert pruning. In addition, small models optimized for coding performance in English may sacrifice output quality in languages such as Japanese.

In the author's environment, even with two or three Macs with 64 GB of memory used in parallel, it remains difficult to operate unpruned models with sufficient coding performance. This necessitates the use of pruned models such as REAP. At the same time, pruning and English-centric optimization can degrade the quality of Japanese generation.

Rather than treating this as a problem affecting only particular models, this project views it as the following general issue.

> **It is not always possible to expect a single small model to provide both strong coding ability and stable input and output in each user's native language.**

### 2.2 Specific Difficulties for Japanese Users

When a coding model cannot handle Japanese adequately, the following problems arise.

- It cannot accurately interpret Japanese specifications or change requests.
- It does not generate Japanese text for application UIs.
- Source-code comments and docstrings are written in English, making maintenance difficult for users.
- Unintended languages, such as Chinese or English, are inserted into Japanese text.
- Even when users can review implementation status in Japanese, the deliverables cannot be distributed directly to Japanese users.
- Users who are not proficient in English cannot verify the correctness of deliverables at the code level.

Localizing only an application's UI into Japanese is insufficient. If developer-facing comments, documentation, logs, and error messages remain in English, the goal of development and maintenance in Japanese is not adequately achieved.

### 2.3 Treating This as a Long-term Issue

More capable models and corrective LoRAs may improve individual problems. However, similar issues may recur whenever new languages, models, quantization methods, or pruning methods emerge.

CognateSync does not aim to completely eliminate any particular language-mixing phenomenon. Its objective is as follows.

> **Combine stable English-language development with the generation of auditable native-language deliverables outside the model, even when multilingual quality varies across models.**

### 2.4 Lessons Learned from Kakehashi

The predecessor implementation, [Kakehashi](https://github.com/Fuchi-JPN/kakehashi), is an API proxy that sits between a coding agent and an LLM engine and translates between Japanese and English in both directions. Although this approach offered the advantage of immediately translating streaming text, the following limitations were observed.

- It is difficult to understand the overall structure of code blocks, identifiers, tool calls, and conversations.
- Translating fragments before they are finalized results in insufficient context.
- It is difficult to inspect for missing translations after the fact.
- Structural equivalence between repositories cannot be verified.
- It is difficult to incorporate iterative regeneration and auditing after translation.

CognateSync responds to these limitations by **moving from live translation to static repository translation**.

---

## 3. Objectives, Non-objectives, and Scope

### 3.1 Objectives

| ID | Objective |
|---|---|
| G1 | Enable users in Japan and other non-English-speaking regions to create specifications, implementation procedures, and change requests in their native language and develop AI applications. |
| G2 | Limit the AI coding agent's context and working tree to English so that its English-language coding performance can be utilized. |
| G3 | Use translation assets and translation-management IDs to make the correspondence between the English source and non-English versions traceable. |
| G4 | Enable automated inspection of coverage across translation targets, including code, comments, docstrings, UI text, and designated documents. |
| G5 | Detect code corruption caused by translation using syntax trees, placeholders, IDs, builds, and tests. |
| G6 | Generate a Japanese deployment version with translation-management annotations removed as the final deliverable. |
| G7 | Handle modifications through the same workflow: Japanese input, modification of the English source, regeneration of non-English versions, and re-auditing. |
| G8 | Validate practical utility rather than application-specific behavior using small Python and Node.js GUI applications. |

### 3.2 Non-objectives

- Merely extending the Kakehashi live-translation proxy
- Modifying model weights, quantization, pruning, or decoding methods
- Completely replacing human translation review
- Guaranteeing 100% translation quality
- Unconditionally supporting any programming language or framework
- Replacing general-purpose translation management systems (TMS)
- Implementation lock-in to a specific model, vendor, or coding agent
- Supporting large-scale business applications from the alpha release
- Completely proving specification compliance based solely on successful builds and tests

### 3.3 MVP Scope

The final MVP validation will cover the following.

- **Development languages**: Python and Node.js. TypeScript may be used for Node.js implementations as needed.
- **Application formats**: Applications must have a GUI. Web applications will be the primary format, with candidates including Electron.
- **Input**: A Japanese specification, or a Japanese specification together with Japanese implementation procedures.
- **Final output**: A Japanese deployment version generated from the English source and passing the required inspections.
- **Evaluation scale**: Several dozen Japanese specifications in the final phase. The initial full test will target 30 specifications, with their number and composition fixed before the experiment.
- **Translation targets**: Comments, docstrings, UI text, user-facing logs and error messages, and designated documents such as README files.
- **Translation engine**: A specialized translation LLM with strong Japanese-English and English-Japanese translation capabilities and an understanding of code will be the default.

### 3.4 Explicit MVP Limitations

- Identifiers such as variable, function, and class names will not be translated.
- Unsupported frameworks and syntax will fail explicitly as "unsupported" rather than being silently processed.
- Fully automated success for every case is not an absolute initial requirement. However, failed deliverables will not be reported as successes.
- The naturalness and accuracy of translations will be evaluated separately from automated inspections.
- Support for complex UI syntax such as React and for languages other than Python and Node.js will be considered after the initial basic configurations are functional.

### 3.5 MVP Definition of "Translating All Source Code into Japanese"

For the MVP, this expression from the original background material is limited to the following meaning.

- Execution logic, APIs, schemas, keys, and identifiers remain common with the English source.
- Natural-language portions read by Japanese users are rendered in Japanese.
- Targets are comments, docstrings, UI text, designated logs and error messages, and designated documents.
- Hard-coded natural language is not translated in bulk based on guesses. Targets are determined using i18n keys, syntactic positions, schemas, and explicit markers.

This does not conceal a deviation from the original background material. It defines a deliberate scope limitation for the MVP to preserve code maintainability and language semantics.

---

## 4. Target Users and Value Proposition

### 4.1 Primary Users

- Individual developers who want to give specifications and change requests to AI agents in Japanese
- Beginners and learners who find English code comments difficult to understand
- Users who want to use local LLMs with strong English-language performance while producing Japanese deliverables

### 4.2 Secondary Users

- Small teams that need Japanese comments, UI text, and maintenance documentation
- Developers who want to regenerate source trees in multiple languages from a single source tree
- Users who need a development workflow that does not depend on a model's multilingual output quality

### 4.3 Potentially Out-of-scope Users

- Developers who are comfortable with English specifications, comments, and UIs
- Users whose requirements are fully met by existing i18n mechanisms
- Teams that do not want to manage Japanese versions as generated artifacts
- Users for whom the cost of CognateSync auditing and regeneration exceeds its benefits

### 4.4 Value Proposition

Existing i18n mechanisms primarily address UI text. CognateSync integrates the following processes.

1. Converting Japanese specifications and implementation procedures into material for English-language development
2. Creating translation assets and IDs
3. Distributing English development rules to the agent
4. Statically auditing the English source
5. Generating non-English mirrors that include comments and documents
6. Inspecting structure, IDs, text, and tests
7. Generating a deployment version with translation-management annotations removed
8. Retranslating and re-auditing after modifications

Beyond translation itself, a major source of value is **the ability to trace relationships among the source, mirrors, and translation assets after repeated modifications**.

---

## 5. Concept and Principles

### 5.1 An "English Tower" and a "Tower for Each Language"

Rather than mixing English and Japanese or other languages in a single AI context, CognateSync maintains a separate source tree for each language.

- **English tower**: The source developed by the AI
- **Non-English tower**: An audit mirror generated from the source
- **Deployment tower**: A deliverable produced by removing translation-management annotations from a mirror and distributing it to users

The name CognateSync derives from "cognate" and "synchronize." Trees in different languages that have diverged from the same origin are synchronized through regeneration and inspection.

### 5.2 Basic Principles

| ID | Principle |
|---|---|
| P1 | Treat the English source as the sole authoritative version for development. |
| P2 | Treat non-English mirrors and deployment versions as generated artifacts. Do not manually edit these artifacts to feed translations back into the system. |
| P3 | Reflect human translation corrections in translation assets or overrides, and regenerate the artifacts. |
| P4 | Expose to the AI agent only the English source working tree and the minimum required English materials. |
| P5 | Represent translation targets, exclusions, IDs, and processing results in a machine-verifiable form. |
| P6 | If the target syntax cannot be interpreted, do not translate it based on guesses. Stop with an "unsupported" or "review required" status. |
| P7 | Do not distribute a deployment version that has failed inspection as a deliverable. |
| P8 | Connect models through replaceable interfaces without removing the model capabilities required for translation from the requirements. |
| P9 | Publish failure cases without concealing them, with their causes classified. |
| P10 | Do not add application-specific processing to the CognateSync core merely to complete individual applications. |

### 5.3 Separating the Agent Workspace from the Translation-management Area

To enforce P4 strictly, the following information must not be unnecessarily exposed to the AI coding agent, regardless of its physical storage location.

- Full Japanese translation mirrors
- Full Japanese translation memory
- Japanese document translation results
- Japanese diffs used for auditing

In principle, the agent receives only the following.

- The English source
- The detailed English implementation plan
- English coding rules
- English terminology information required for identifier naming
- Violation reports needed to correct the English source

Japanese materials and translation assets intended for the operator are placed in a logically independent management area. Even when stored under the same directory, configuration and experiments must confirm that they are excluded from the agent's readable scope.

---

## 6. Three-layer Deliverable Structure

### 6.1 English Authoritative Repository

This is the repository developed by the AI coding agent.

Examples of its contents include:

- English source code
- English comments and docstrings
- English UI text resources
- A detailed English implementation plan
- Tests and build configuration
- Safe ID annotations identifying translation targets
- Explicit translation markers

### 6.2 Japanese Audit Mirror Repository

This repository is regenerated from the English source and contains references to translation-management IDs.

Its purposes are:

- Verifying correspondence with the English source
- Inspecting missing translations and translation differences
- Regenerating artifacts after translation assets are updated
- Auditing syntax, placeholders, terminology, and tests

This layer is not distributed directly as the user's final deliverable.

### 6.3 Japanese Deployment Repository

This repository is produced from the Japanese audit mirror by removing translation-management annotations that users do not need.

- It provides a ready-to-use Japanese UI.
- It provides readable Japanese comments, docstrings, and documents.
- It excludes annotations such as `cognate:id` that are unnecessary for execution.
- Builds, tests, and primary screens are inspected after annotations are removed.
- The deployment manifest can track the corresponding English source commit and related information.

### 6.4 Precise Definition of ID Removal

If "remove all IDs" were interpreted as including i18n keys required at runtime, the application would stop functioning. The different kinds of IDs must therefore be distinguished.

| ID | Purpose | Treatment in Deployment Version |
|---|---|---|
| Translation-management ID | Associates translation units such as comments with the English source | Remove annotations when unnecessary for execution |
| Message key | Resolves text at runtime, as in `t("message.x")` | Retain |
| Term ID | Uniquely identifies a record in the glossary | Retain in management assets; remove annotations from deliverables |
| Translation-unit ID | Associates AST nodes or document fragments | Retain in management assets; remove annotations from deliverables |
| Manifest provenance ID | Records the source commit, dictionary version, and generation configuration | May be retained as distribution provenance |

Consequently, the MVP interprets the original requirement to "remove all IDs" as follows.

> **Remove all translation and tracking annotations that do not need to remain in the deliverable. Do not remove i18n message keys required for application execution.**

---

## 7. Translation Assets and ID Design

### 7.1 Treat the Bilingual Dictionary as a Logically Integrated Asset

The original requirement for a "bilingual dictionary with unique IDs" cannot be satisfied by a list of terms alone. To handle specifications, implementation procedures, UI text, messages, comments, and documents, it is defined as a logical asset integrating the following components.

| Component | Purpose |
|---|---|
| Glossary | Standardizes proper nouns, domain terms, identifier terminology, and translations |
| Message catalog | Manages keys and translations for UI text, buttons, dialogs, and error messages |
| Translation memory | Reuses approved translations of comments, document fragments, and similar content |
| Overrides | Gives priority to translations approved manually by users |
| Translation-unit registry | Associates translatable nodes in files with translation-management IDs |
| Provenance information | Records the source commit, asset hash, translation model, generation time, and related information |

These components do not have to be forcibly combined into one file. **Users should be able to treat them as a coherent set of translation assets, while their physical representation is divided according to maintainability.**

### 7.2 Required Properties of Translation Assets

- Assign a stable unique ID to each record.
- Preserve the original Japanese text, English text, target type, and status.
- Distinguish manually approved translations from model-generated translations.
- Track change history or versions.
- Store placeholders in a verifiable form.
- Reuse the same approved translation during regeneration.
- Do not apply a translation to another node based solely on an ambiguous match.

### 7.3 Translation-unit Types

| Type | Example |
|---|---|
| `term` | Terms such as 在庫 (stock) and 発注 (purchase order) |
| `message` | UI text, confirmations, and error messages |
| `comment` | Comments in source code |
| `docstring` | Python docstrings and similar constructs |
| `document` | Sentence- or paragraph-level units from README files, specifications, and procedures |
| `template-text` | Text nodes in HTML templates |
| `template-attribute` | Attributes such as `placeholder`, `title`, and `aria-label` |
| `log-message` | Logs or errors explicitly designated as user-facing |

### 7.4 ID Stability

IDs must not be tied solely to line numbers. When code modifications move lines, translations could be incorrectly applied to different content.

The following information must be preserved for each translation unit.

- Persistent unique ID
- Repository-relative file path in the source tree
- Target type
- Message key or syntactic location information
- Hash of the source text
- Hash of surrounding structure where necessary
- ID of the corresponding translation record

After code modifications, units are rematched in the following order.

1. Match an explicitly specified translation-management ID.
2. Match a message key.
3. Match uniquely using the file path and structural path.
4. Match uniquely using the source text and surrounding structure.
5. If no unique match is found, do not apply automatically; mark it for review.

Translations must not be automatically transferred to another node based solely on content similarity.

### 7.5 Physical Embedding of IDs

Logical translation-management IDs are mandatory, but not all of them need to be embedded directly into source code.

- Explicit annotations can be used in locations that do not affect execution, such as comments.
- When annotations inside strings such as docstrings would appear in runtime `__doc__` values or UI, side effects must be assessed.
- If no safe embedding location exists, use a sidecar translation-unit registry.
- Message keys are managed through standard i18n mechanisms.

### 7.6 Markers

Proposed markers:

```text
cognate:skip
cognate:translate
cognate:id=cs_...
```

- `skip`: Explicitly exclude from translation
- `translate`: Explicitly designate for translation rather than relying on automatic classification
- `id`: Explicitly declare an association with a translation unit

The exact marker syntax will be defined during implementation. Markers must not have unnecessary effects on execution results, displayed strings, or package contents.

---

## 8. Division of Responsibilities Between Models and Engines

### 8.1 Separate Coding Models from Translation Models

CognateSync does not assume that a single model will perform every task.

| Role | Required Capabilities |
|---|---|
| Translating specifications and procedures into English | Japanese comprehension, English technical writing, preservation of requirements, and glossary compliance |
| Coding in English | Code generation, testing, correction, and compliance with rules |
| Translating source into Japanese | High-quality English-to-Japanese translation, code understanding, structural and placeholder protection, and terminology compliance |
| Audit assistance | Identifying semantic discrepancies, unnatural translations, and missing requirements, without replacing automated auditing |

Even if the development model is weak in Japanese, the system may still be viable if the translation model is strong in Japanese. This is an important assumption behind CognateSync.

### 8.2 Use a Specialized Translation LLM by Default

Translation engines will be replaceable, but the project's default implementation choice is as follows.

> **Use a specialized translation LLM with strong Japanese-English and English-Japanese translation capabilities and an understanding of source code and technical writing.**

A bilingual dictionary and translation memory alone cannot produce high-quality translations of new or context-dependent explanatory text. Conventional machine translation can be used as a comparison target or partial substitute, but will not be the default without evaluation of code understanding, identifier protection, and terminology compliance.

### 8.3 Translation Model Candidate

The current candidate from the original background material is retained as an evaluation candidate rather than a fixed model requirement.

- `pfnet/plamo-3-translate-31b-MLX-4bit`

The following must be evaluated before adoption:

- Accuracy and naturalness of Japanese UI text
- Quality of English-to-Japanese translation of comments, docstrings, and technical writing
- Quality of Japanese-to-English translation of specifications and procedures
- Protection of code fragments, identifiers, paths, and URLs
- Preservation of placeholders
- Compliance with glossaries and overrides
- Stability of structured output
- Feasibility, memory usage, and processing time on 32 GB-class Mac systems
- Extensibility to languages other than Japanese
- Licensing and redistribution terms

Adoption will not be based solely on model names or published specifications. Candidates will be compared using actual CognateSync workloads.

### 8.4 Translation Engine Input and Output Requirements

The translation engine must not receive an unstructured entire source tree and be allowed to rewrite it freely. In principle, it receives the following.

- Translation-unit ID
- Source text
- Target type
- A small amount of necessary context
- Identifiers, code fragments, and placeholders to protect
- Required terminology and specified translations
- Target language
- Required output structure

The returned value must associate translations with their translation-unit IDs. Before reinserting translations into source, the tool verifies the following.

- ID correspondence
- Correspondence in the number of translation targets
- Preservation of protected items
- Preservation of placeholders
- Absence of prohibited characters and unnecessary explanatory text
- Consistency with the glossary

### 8.5 Reproducibility and Caching

- Record the model name, version, configuration, and prompt version in the manifest.
- Do not unnecessarily retranslate units approved in the translation memory.
- Allow caching when source text, terminology, and model configuration are identical.
- Fix configuration during experiments so that outcomes dependent on nondeterministic model output can be distinguished.

---

## 9. Overall Workflow

```mermaid
flowchart TD
  A[0 Submit Japanese specifications and implementation procedures] --> B[1 Create initial translation assets]
  B --> C[2 Generate detailed English implementation plan]
  C --> D[3 Add unregistered Japanese expressions to dictionary and verify back-translation]
  D --> E[4 Distribute English development rules and materials to agent]
  E --> F[5 Implement in English source repository]
  F --> G[6 Statically audit English source]
  G -->|Rule violations or unsupported syntax| F
  G --> H[7 Finalize translation units and translation assets]
  H --> I[8 Generate Japanese audit mirror]
  I --> J[9 Run V1 through V6 inspections]
  J -->|Classify failure causes| G
  J --> K[10 Generate Japanese deployment version and remove ID annotations]
  K --> L[11 Reinspect deployment version and check primary GUI]
  L -->|Fail| G
  L -->|Pass| M[12 Report as deliverable]
```

### Step 0: Submit Japanese Materials

The user submits the following.

- Japanese specification
- Japanese implementation procedures where necessary
- Terminology specifications
- Target application format
- Required screens, actions, error cases, and acceptance criteria

If input is ambiguous, the AI must not independently add requirements. Items requiring clarification are presented to the user.

### Step 1: Create Initial Translation Assets

Extract the following from the submitted documents.

- Domain terms and proper nouns
- Screen, field, and button names
- Error and confirmation messages
- State and operation names
- English terms used for identifier naming
- Japanese strings that will later appear in screens or logs

Assign a unique ID to each item and create the initial glossary and message catalog.

### Step 2: Generate the Detailed English Implementation Plan

As required by the original background material, generate a detailed English implementation plan that goes beyond merely translating the specification and includes the following.

- Scope and non-objectives
- File and module layout
- Data model
- Screens and navigation
- APIs or primary processing
- Message keys for i18n targets
- Comment and docstring policies
- Test policy
- Acceptance criteria
- References to translation assets

### Step 3: Register Unregistered Japanese Expressions and Verify Them

Do not leave new Japanese strings and messages appearing during plan generation unregistered.

- Assign IDs to new expressions.
- Add them to translation assets as necessary.
- Verify terminology consistency with the specification.
- Use back-translation to check whether the meaning of key requirements has been lost.
- Define which areas require user confirmation.

Proceed to implementation only after finalizing the detailed English implementation plan and translation assets.

### Step 4: Distribute Rules to the Agent

At minimum, establish the following rules.

- Write comments and docstrings in English.
- Do not hard-code user-facing text.
- Use message keys from the designated i18n mechanism for screen text.
- Route natural language in templates through the corresponding extraction mechanism.
- Follow English naming rules and terminology information for identifiers.
- Do not include protocol values, configuration keys, SQL, regular expressions, URLs, or paths as translation targets.
- Add explicit markers to ambiguous strings that must not be translated.
- Do not directly modify the Japanese mirror or Japanese deployment version.
- Do not access any tree other than the English source.

### Step 5: Implement the English Source

The AI agent develops the English source based on the detailed English implementation plan.

- Create tests together with code.
- First make the English source build and tests pass.
- Organize UI text resources and keys.
- Add UI text, logs, and errors introduced during implementation to the message catalog.
- Do not modify the English source while the Japanese mirror is being generated.

### Step 6: Statically Audit the English Source

Primary audit items include:

- Hard-coded user-facing text
- Unregistered message keys
- Non-English comments and docstrings
- Unsupported syntax
- Inconsistent translation markers
- Template syntax that cannot be inspected
- Insufficient tests or startup instructions

Correct rule violations in the English source, not in the Japanese mirror.

### Step 7: Finalize Translation Units and Translation Assets

- Extract target nodes.
- Assign or preserve IDs.
- Prepare translations for new translation units.
- Apply existing approved translations, overrides, and memory.
- Identify nodes that must not be translated.
- Fix the source hash at the time of the audit.

### Step 8: Generate the Japanese Audit Mirror

- Preserve executable syntax, identifiers, and protected strings.
- Replace only target nodes with Japanese.
- Generate language-specific message catalogs.
- Preserve translation-management IDs and provenance.
- Enable the same artifacts to be regenerated from the same source, assets, and configuration.

### Step 9: Inspect the Mirror

Run V1 through V6. If any inspection fails, do not proceed. Classify the cause and correct either the English source or the translation assets.

### Step 10: Generate the Japanese Deployment Version

From the inspected mirror, remove only translation-management annotations that are unnecessary for execution.

- Remove annotations such as `cognate:id`.
- Exclude unnecessary sidecar files.
- Preserve runtime message keys.
- Preserve Japanese text, comments, and documents.
- Associate source with provenance information.

### Step 11: Reinspect the Deployment Version and Check the GUI

- Builds and tests
- Startup verification
- Japanese display on primary screens
- Japanese display in dynamic messages, validation, and confirmation dialogs
- No remaining unnecessary management-ID annotations
- No significant layout corruption

### Step 12: Report the Deliverable

Report the passing Japanese deployment version together with the following.

- English source commit or hash
- Translation asset version
- Translation model and version
- Inspections performed and their results
- Areas reviewed manually
- Unresolved warnings
- Regeneration procedure

---

## 10. Modification and Maintenance Workflow

Users can review implementation details in the Japanese deployment version and request changes in Japanese. However, the basic MVP workflow does not directly edit deployment source code and feed changes back into translation assets.

### 10.1 Basic Modification Procedure

1. The user submits change requests, revised specifications, or revised procedures in Japanese.
2. Add or update terminology and messages corresponding to the changes in the translation assets.
3. Generate a detailed English implementation plan for the modifications.
4. Check the meaning of the specifications, acceptance criteria, and impact on existing functionality.
5. The AI agent modifies only the English source.
6. Audit and test the English source.
7. Match old and new translation units and translate only changed content.
8. Preserve unchanged approved translations.
9. Regenerate the Japanese mirror and Japanese deployment version.
10. Run all inspections and check the primary GUI.
11. Report the passing version as the deliverable.

### 10.2 Handling Manual Japanese Corrections

When a Japanese translation is unnatural, do not directly edit the mirror or deployment version. Instead:

- Add an override
- Correct the glossary
- Promote a translation to an approved translation in memory
- Reconsider wording in the English source

### 10.3 Handling Deletion, Movement, and Splitting

- IDs should preferably survive file moves.
- Do not automatically apply approved translations when comments or docstrings are split or merged ambiguously.
- Record deleted translation units as deleted in the registry.
- Distinguish retranslation due to specification changes from simple relocation.

---

## 11. Translation Targets and Protected Content

### 11.1 Translation Targets

| Target | Condition |
|---|---|
| Source comments | Extractable using supported syntax parsing |
| Docstrings | Side effects on execution have been verified |
| UI text | Extractable from i18n resources or a supported template mechanism |
| User-facing errors | Identified by an explicit message key or syntactic location |
| Confirmation, guidance, and status messages | Managed in the message catalog |
| README and maintenance documents | Files designated as targets |
| Template attributes | Designated attributes such as `title`, `placeholder`, and `aria-label` |

### 11.2 Content Excluded from Translation

- Variable, function, class, and module names
- Protocol values, configuration keys, and environment variable names
- Paths, URLs, and package names
- SQL, regular expressions, and command strings
- JSON used for tool calls
- Internal API status values
- Language-independent test expectations
- Code fragments, identifiers, placeholders, HTML tags, and other ranges designated for protection

### 11.3 Ambiguous Strings

Do not assume that a string can be translated because the application would probably still run.

- Translate only classified items.
- Allow explicit designation using `cognate:skip` and `cognate:translate`.
- If an item cannot be classified, fail the inspection as unsupported or improve the structure in the English source.
- Do not report success while leaving target items untranslated.

---

## 12. Validation Specification

### 12.1 Validation Items

| ID | Item | Acceptance Condition |
|---|---|---|
| V0 | Input and translation asset consistency | Schemas, IDs, and references are valid, with no duplicates or omissions |
| V1 | Translation coverage | Zero untranslated targets and unresolved keys |
| V2 | Placeholders and protected content | Count, type, and required order match between source and mirror |
| V3 | Terminology consistency | Required terms match the glossary and overrides; no prohibited translations are present |
| V4 | Structural equivalence | Syntax structure matches after excluding translated nodes |
| V5 | Build and tests | Both the English source and Japanese mirror succeed before deployment |
| V6 | Japanese GUI | Primary screens and dynamic messages display Japanese, with no fatal visual corruption |
| V7 | Deployment integrity | Build, tests, and startup succeed after management annotations are removed; unnecessary IDs do not remain |
| V8 | Provenance and reproducibility | Provenance for the source, assets, model, and configuration is recorded, and a regeneration procedure exists |

### 12.2 Definition of "100% Multilingual Support"

When used in CognateSync, this phrase is limited to the following definition.

> **Coverage of the defined translation targets is 100%, and the required automated inspections have passed.**

It does not mean any of the following.

- The Japanese is completely natural.
- There are absolutely no mistranslations.
- The deliverable perfectly matches the specification.
- Every operational path has been tested.
- Accessibility and Japanese layout are perfect.

### 12.3 Evaluating Translation Appropriateness

Automated auditing alone cannot detect inaccurate or unnatural translations. Use the following measures together.

- Inspect glossary compliance and prohibited translations.
- Back-translate important requirements.
- Obtain observations from an evaluation model different from the translation model (optional).
- Display primary screens and messages.
- Compare source and translated text for sampled comments and docstrings.
- Have a person review approved translations.

Do not determine acceptance based solely on model-based translation quality evaluation. Always record the scope of human review.

---

## 13. MVP Technologies and Scope

### 13.1 Basic Policy

The MVP does not define support solely by the language names Python and Node.js. **It supports designated reference configurations.**

Initially, the following configurations are candidates.

| Category | Proposed Reference Configuration | Primary Translation Targets |
|---|---|---|
| Python Web | Flask + Jinja2 + Python tests | Python comments, docstrings, messages, and Jinja templates |
| Node.js Web | Node.js + TypeScript or JS + designated HTML/UI configuration | Comments, messages, HTML/UI text, and attributes |
| Electron | Node.js + Electron + designated HTML/UI configuration | Fixed-format targets on both Node.js and UI sides |

Final reference configurations will be selected during M0 to M1. Whether to make Electron a mandatory reference configuration will also be decided based on how easily it can be added after the basic Web configuration works. Configurations outside the scope may remain unsupported during the planning stage.

### 13.2 Technical Considerations for Python Processing

- Python's AST can handle docstrings and expressions, but comments must be extracted separately using tools such as `tokenize`.
- Preserve comment locations, line breaks, and indentation.
- Do not corrupt line continuations, multiline strings, type hints, or formatted strings.
- Check whether docstring translation affects string-based tests or runtime specifications.
- Do not translate expression portions of f-strings.

### 13.3 Technical Considerations for Node.js/TypeScript Processing

- Extract comments using parser trivia or equivalent mechanisms.
- Do not translate every string literal indiscriminately.
- If JSX or similar syntax is adopted, distinguish among text, attributes, and expressions.
- Protect Unicode escapes and expressions inside template literals.
- Maintain consistency between client-side and server-side message catalogs.

### 13.4 Considerations for GUI Template Processing

Inspect HTML templates and UI definitions separately from the code AST.

- Text nodes
- `title`
- `placeholder`
- `alt`
- `aria-label`
- Form labels
- Buttons, menus, and dialogs
- Conditionally displayed errors

Do not silently skip unsupported template notation. When adding a reference configuration, implement extraction, replacement, and validation together.

### 13.5 Behavior When Content Is Unsupported

In the following situations, the system must be able to stop without guessing at translation targets.

- Syntax parsing fails.
- A template outside the reference configuration is detected.
- A message key cannot be resolved.
- A translation unit cannot be matched uniquely.
- No safe generation method exists, such as with docstring annotations that affect runtime behavior.
- Protected code fragments cannot be reliably extracted.

---

## 14. Shared Core and Proposed CLI

### 14.1 Shared Core

Responsibilities of the provisional `cognatesync-core`:

- Manage input documents and translation assets
- Extract translation units
- Provide language-specific adapters
- Provide translation engine adapters
- Manage IDs and origins
- Generate mirrors
- Generate deployment versions
- Perform static, syntax, and placeholder inspections
- Orchestrate test and GUI inspections
- Generate reports and manifests

### 14.2 Proposed CLI Commands

Command names are not final.

| Command | Purpose |
|---|---|
| `init` | Initialize management settings, reference configurations, and inspection settings |
| `spec` | Generate a detailed English implementation plan from a Japanese specification |
| `glossary` | Extract, add, and confirm terms, messages, and translation assets |
| `rules` | Generate English rules for the agent |
| `audit` | Audit the English source for rule violations, unsupported syntax, and translation units |
| `mirror` | Generate an audit mirror for the specified language |
| `verify` | Run inspections such as V1 through V6 |
| `package` | Generate a deployment version with management annotations removed and inspect V7 |
| `report` | Output inspection results, failure classifications, and provenance |
| `status` | Display synchronization status among translation assets, source, mirror, and deployment version |

### 14.3 Logical Example of Management Files

```text
.cognatesync/
  config.yaml
  glossary.yaml
  messages/
    en.yaml
    ja.yaml
  overrides/
    ja.yaml
  translation-memory/
  units/
  reports/
  manifest.json
```

Because of P4, separation of information shown to the agent from operator management information takes priority. This directory example is a logical structure; its final physical arrangement has not been determined.

### 14.4 Implementation Format

The default is CLI + CI + generated artifact repositories or branches.

Placement candidates:

| Configuration | Advantages | Disadvantages |
|---|---|---|
| Separate directories in the same repository | Easy experimentation | Japanese mirrors are more likely to be exposed to the agent |
| Separate branches in the same repository | Easy to treat as generated artifacts | Requires operational and history management |
| Separate repositories | Easier to completely separate working areas | Adds synchronization, CI, and publication procedures |

For the MVP, the priority is reproducible management of all three artifact layers. Physical placement will be selected after P4 is satisfied.

---

## 15. Purpose of MVP Evaluation

### 15.1 Do Not End with One ToDo Application

Success with one application does not establish whether CognateSync is a general-purpose tool.

- It may have succeeded through application-specific processing.
- It may have translated only simple text.
- It may fail immediately with another language or syntax.
- ID management may break after modifications.

Therefore, final validation will use **several dozen cases with different specifications, domains, UI structures, and processing requirements**.

### 15.2 Several Dozen Cases as the Final Acceptance Criterion, Not the Initial Execution Target

- Initial phase: Establish basic mechanisms with a small number of cases.
- Intermediate phase: Approximately ten cases to determine whether application-specific handling is unnecessary.
- Final phase: A full test of several dozen cases to evaluate success rates, failure causes, and costs.

Resolve fundamental design issues before the large test rather than focusing solely on mass generation.

### 15.3 Specification Diversity

Avoid generating many ToDo-like applications that differ only in field names. Include the following categories.

| Category | Examples |
|---|---|
| CRUD-oriented | Library management, equipment management, customer lists |
| State transitions | Task progress management, reservation handling, inquiry handling |
| Search and aggregation | Household accounting, sales aggregation, inventory analysis |
| Input validation | Surveys, expense requests, member registration |
| Multiple screens | List, details, editing, history, and settings |
| Asynchronous processing | External API display, file import, and progress display |
| Desktop use | Local notes and similar applications if Electron is included in the supported configuration |

### 15.4 Reasons for Focusing on GUIs

Because translation is a core feature, GUIs allow concrete verification of the following.

- Whether Japanese defined in the specification appears in screens
- Whether dynamic text is translated in addition to static text
- Whether errors, confirmations, and status displays are included
- Whether internal values or user input has been translated incorrectly
- Whether longer Japanese strings corrupt the UI
- Whether actual user-facing deliverables, not only comments, are in Japanese

---

## 16. Japanese Specification Set Design

### 16.1 Items Included in Each Specification

- Application purpose
- Target users
- Required screens and navigation
- Required functions
- Data fields
- Primary actions
- Input validation
- Normal paths and primary error paths
- Japanese text to be displayed
- Error and confirmation messages
- State names
- Minimum nonfunctional requirements
- Features not to implement
- Automated tests or manual operation verification procedures
- Completion criteria

### 16.2 Specification Quality Control

- Fix inputs before the test.
- Check specifications for contradictions and omissions.
- Do not retain only easy applications as success candidates.
- Report failed specifications without excluding them.
- Use reference tests and hidden inspections to check whether the agent has given special treatment to literal strings from a specification.

### 16.3 Determining Generality

Only cases processed by the same CognateSync core count as successes.

Permitted application-specific data:

- Specifications
- The application's glossary
- The application's message content
- Necessary manually approved translations

Prohibited practices:

- Translation code that branches on a particular application name
- Permanent exceptions that process only particular filenames under different rules
- Declaring completion by disabling auditing
- Making only one version pass by directly editing the Japanese mirror

---

## 17. Experimental Design

### 17.1 Phased Experiments

| Phase | Scale | Purpose |
|---|---:|---|
| M1 | 1–2 Python cases and 1–2 Node.js cases | Establish basic three-layer generation and auditing |
| M2 | Approximately 10 cases | Determine whether varied specifications can be handled without core modifications |
| M3 | Several dozen cases (initial target: 30) | Validate the final MVP at scale and collect statistics |
| M4 | Additional configurations and condition comparisons | Decide whether to expand frameworks, models, and languages |

### 17.2 Comparison Conditions

To measure the characteristics of CognateSync, compare the following on a small representative set of tasks.

- **Condition A**: Give instructions directly to a coding model in Japanese
- **Condition B**: Use live translation such as Kakehashi
- **Condition C**: Use CognateSync

Whether to run all several dozen cases under every condition will depend on time and cost. At minimum, compare representative tasks and aggregate them separately from the large Condition C test.

### 17.3 Primary Hypotheses

| ID | Hypothesis |
|---|---|
| H0 | Users exist who want to develop applications and obtain deliverables in a native language such as Japanese. |
| H1 | Auditing compliance in the English source and returning violations for correction can reliably produce translatable source code. |
| H2 | Static translation and iterative auditing can reduce missing translations compared with live translation. |
| H3 | A specialized translation LLM can generate practically usable Japanese UI text and technical writing. |
| H4 | ID, syntax, placeholder, and test inspections can detect and correct code corruption. |
| H5 | The same core can generate multiple Python and Node.js GUI applications. |
| H6 | Translation-unit associations can be preserved across modifications, and unchanged approved translations can be reused. |
| H7 | Target users consider the cost of translation, auditing, and regeneration acceptable. |

### 17.4 Metrics to Record

#### English Development

- Specification compliance rate
- First-build success rate
- First-test pass rate
- Rule compliance rate
- Number of correction cycles
- Number of unsupported syntax constructs

#### Translation

- Number of translation targets
- Initial coverage
- Final coverage
- Placeholder errors
- Terminology violations
- ID mismatches
- Untranslated items in the Japanese UI
- Number of translations manually corrected
- Sample evaluation of translation quality

#### Structure and Functionality

- Number of V4 failures
- Number of V5 failures
- Number of GUI inspection failures
- Functional differences found only in the Japanese version
- Number of failures after deployment annotation removal

#### Cost

- Development model tokens and elapsed time
- Translation model tokens or processing volume and elapsed time
- Number of audit rounds
- Human intervention time
- Cloud costs or local execution time where applicable

### 17.5 Aggregate Success Rates Separately

At minimum, distinguish the following four rates.

1. **English source development success rate**: Percentage of applications meeting the specification and basic inspections
2. **Translation pipeline success rate**: Percentage of valid English sources from which Japanese mirrors pass inspection
3. **Japanese GUI acceptance rate**: Percentage of deliverables for which primary screens and dynamic text have been confirmed in Japanese
4. **No-intervention completion rate**: Percentage reaching the final deployment version through automated processing alone, excluding qualitative review

Do not conflate coding model implementation failures with CognateSync translation failures.

### 17.6 Provisional Acceptance Criteria

Values will be fixed after M1 results and before M3 begins. Current targets are as follows.

- Successful cases using the same core are obtained in both Python and Node.js.
- Final coverage of translation targets is 100% in accepted applications.
- Zero failed deployment versions are incorrectly reported as passing.
- The provisional target for overall M3 completion is at least 80%.
- The provisional target for translation pipeline success over valid English sources is at least 90%.
- Accepted applications meet the specification's primary functions and primary Japanese GUI requirements.
- Success does not depend on application-specific core modifications.
- At least one modification scenario confirms ID preservation, retranslation, and reinspection.
- Processing results, failure causes, and reproduction procedures are preserved for every case.

The 80% and 90% values are provisional experimental targets. They must not be presented as MVP quality guarantees without a finalized value before the experiment.

---

## 18. Failure Classification and Stopping Conditions

### 18.1 Failure Codes

| Code | Cause |
|---|---|
| F0 | The coding model cannot build the English application as specified. |
| F1 | i18n and related rules cannot be followed in the English source. |
| F2 | Extraction, templates, or syntax are unsupported. |
| F3 | Missing translations, placeholder errors, or terminology errors. |
| F4 | Structural corruption or test failures caused by Japanese localization. |
| F5 | ID collisions, loss, or mismatches. |
| F6 | Untranslated text, display problems, or functional differences in the Japanese GUI. |
| F7 | Deployment version corruption after management annotations are removed. |
| F8 | Infrastructure failures involving model connections, resources, or tools. |
| F9 | Japanese translation quality does not meet practical requirements. |

### 18.2 Repair Priorities

1. Check whether the tool can detect and reject the problem rather than delegating everything to a model.
2. If the problem is in the English source, correct the English source.
3. If the problem is in translation assets, correct the dictionary or overrides.
4. If the extractor lacks support, reduce scope or formally implement support.
5. If the translation model lacks sufficient capability, compare another model.
6. Do not resolve the immediate problem by directly editing the Japanese mirror.

### 18.3 Stopping and Withdrawal Conditions

| ID | Condition | Decision |
|---|---|---|
| T1 | Repeated corrections still cannot reliably produce a rule-compliant English source | Reduce supported configurations or change the rule-enforcement method |
| T2 | Missing translations do not converge despite repeated static auditing | Reconsider extraction and ID design, or reduce scope |
| T3 | Structural corruption caused by Japanese localization cannot be resolved through regeneration or repair | Reduce scope to an i18n-centric system or discontinue |
| T4 | Japanese quality from specialized translation models does not meet practical requirements | Change models, reduce scope, or reconsider the project |
| T5 | IDs are unstable during modifications and incorrect translation application cannot be prevented | Redesign translation units |
| T6 | Processing time and effort substantially exceed normal development and reduce value | Reduce processing targets or reconsider target users |
| T7 | The system cannot generalize to varied applications despite valid English sources | Declare the MVP unsuccessful and publish the negative results |

When withdrawing, record which stages worked and which hypotheses were disproved.

---

## 19. Roadmap and Exit Criteria

### M0: Finalize the Project and Scope

Tasks:

- Check requirements from the original material against this document
- Select supported Python and Node.js reference configurations
- Prepare an evaluation set for translation models
- Finalize the types of IDs and the meaning of ID removal
- Fix M1 application specifications and acceptance criteria

Exit criteria:

- Implementers share the same understanding of supported scope.
- Supported and unsupported configurations can be distinguished.
- The generation procedure for the three-layer structure can be explained.

### M1: Initial Small-scale Experiments

Tasks:

- Build one or two differently structured GUI applications in each of Python and Node.js
- Generate detailed English implementation plans from Japanese specifications
- Build English sources
- Generate audit results, Japanese mirrors, and Japanese deployment versions
- Check primary GUIs
- Evaluate the capabilities of specialized translation models

Exit criteria:

- At least one application in each language reaches the final deliverable stage.
- Startup can be verified after ID removal.
- Primary technical obstacles can be explained.

### M2: MVP of the CLI and Audit Pipeline

Tasks:

- Implement functionality centered on `audit`, `mirror`, `verify`, `package`, and `report`
- Apply the same core to approximately ten cases
- Validate modification and regeneration
- Implement explicit failure for unsupported inputs

Exit criteria:

- Ten cases can be processed without application-specific core modifications.
- Success, failure, and unsupported status can be distinguished.
- Iteration counts, quality, and processing time demonstrate readiness for M3.

### M3: Final MVP Experiment with Several Dozen Cases

Tasks:

- Run the initial target of 30 Japanese GUI application specifications
- Preserve all results and failure cases
- Evaluate using acceptance criteria fixed in advance
- Conduct representative A/B/C comparisons where necessary

Exit criteria:

- A decision can be made whether to proceed with, reduce, or discontinue the MVP.
- Third parties can reproduce the results using the same specifications and procedures.

### M4: Publication and Expansion Decisions

- English and Japanese README files
- Quick start guide
- List of supported reference configurations
- Unsupported configurations and limitations
- Publication of experimental results
- Decisions on expanding to Electron, additional frameworks, and additional languages
- Decisions on adopting plugin or agent interoperability standards

---

## 20. Principal Risks and Countermeasures

| Risk | Impact | Countermeasure |
|---|---|---|
| Agent does not follow i18n rules | Translation targets cannot be extracted | Auditing, correction cycles, reference configuration constraints, and measurement of rule compliance |
| Translating every string corrupts the application | Execution failure and broken internal semantics | Process only classified nodes, protect content, and stop for unsupported cases |
| Insufficient Japanese quality from the translation model | Deliverables are impractical | Compare specialized models, use glossaries and overrides, and evaluate quality |
| Prioritizing model independence removes quality prerequisites | The system becomes indistinguishable from generic translation tools | Abstract the implementation while retaining required capabilities |
| IDs become unstable during code modifications | Mistranslation and broken references | Explicit IDs, structural paths, hashes, and rejection of ambiguous matches |
| Three-layer management is complex | Increased operating costs | Automated generation, manifests, a single command, and clear artifact definitions |
| Annotations in docstrings affect execution | Test or display corruption | Sidecars, side-effect checks, and post-deployment inspection |
| GUI text is missed | English remains in screens | Extract HTML/UI attributes and inspect dynamic text and actual screens |
| Acceptance is incorrectly based only on tests | Unnatural Japanese or specification differences are missed | Separate quality evaluation from automated inspection |
| Mass generation of similar specifications creates a false impression of generality | Practical utility is not demonstrated | Vary domains, screens, and processing; prohibit application-specific workarounds |
| Advances in models weaken the premise | Lower incentive to adopt | Also evaluate value as an auditable multilingual generation framework |
| Local models are slow | Several dozen validations become difficult | Caching, incremental translation, processing-time measurement, and model comparison |
| Japanese assets leak into the agent context | The English-only context design breaks down | Separate working areas and verify access targets and logs |

---

## 21. Security, Licensing, and Publication Policy

### 21.1 Security and Confidentiality

- Sending source code and specifications to an external translation API requires an explicit user choice.
- Enable recording of which material was sent externally.
- For repositories containing confidential information, prioritize local translation as a candidate.
- Examples involving external APIs, Web retrieval, or file imports use safe input in the validation environment.
- Treat instruction-like strings in source as data, not commands to the translation engine, by separating data from instructions.

### 21.2 Licensing

- MIT is a provisional candidate for the core license, but the final decision must be consistent with the components used.
- Verify the licenses of parsers, i18n libraries, translation models, and translation asset formats.
- Check model usage and redistribution terms separately.
- When reusing code from existing OSS projects, check the terms for the applicable version rather than judging by project name alone.

### 21.3 Open-source Publication

- Provide English and Japanese README files.
- Clearly list supported reference configurations and unsupported items.
- Aim for a quick start that demonstrates a basic example in 5–10 minutes.
- Publish experimental results, including failure cases.
- Do not confuse 100% coverage with 100% translation quality in public claims.
- Define the scope of individual support and provide issue templates.

---

## 22. Traceability to Original Requirements

| Requirement from Original Background Material | Corresponding Section | Status |
|---|---|---|
| Maintain parallel repositories in English, Japanese, and other languages | §5, §6 | Clarified |
| Support Japanese specifications and procedures | §9, Steps 0–3 | Clarified |
| Create a bilingual dictionary with unique IDs | §7 | Expanded into integrated translation assets |
| Convert Japanese strings to English strings with IDs | §7, §9 | Distinguished message keys from translation-management IDs |
| Generate a detailed English implementation plan | §9, Step 2 | Filled a gap in the draft |
| Add previously unregistered Japanese expressions from the procedures to the dictionary | §9, Step 3 | Clarified |
| Develop in English following the English implementation plan | §9, Steps 4–5 | Clarified |
| Generate Japanese source using IDs as references | §7 and §9, Steps 7–8 | Clarified |
| Audit functional equivalence, translation appropriateness, and ID references | §12 | Separated automated inspection from quality review |
| Remove IDs from the Japanese deployment version | §6.4 and §9, Step 10 | Distinguished management annotation removal from runtime key retention |
| Report the deployment version as the deliverable | §9, Step 12 | Clarified |
| Process modifications in the same way | §10 | Clarified |
| Use a translation model with strong Japanese-English performance and coding knowledge | §8 | Restored as a required capability |
| Retain PLaMo Translate as a translation model candidate | §8.3 | Retained as an evaluation candidate |
| Eventually target other minority languages | §3, §19 | Japanese first, followed by phased expansion |

---

## 23. Open Decisions

| ID | Open Decision | Decision Timing |
|---|---|---|
| D1 | Whether to adopt a Flask-based configuration or another configuration as the initial Python reference | M0 |
| D2 | Initial Node.js Web/UI configuration | M0 |
| D3 | Whether Electron is mandatory for the initial MVP or an expansion in M2 or later | M0–M1 |
| D4 | Whether the three layers use separate repositories or branches | M1 |
| D5 | Initial translation model selection and evaluation criteria | M1 |
| D6 | Specific file formats and serialization for translation assets | M1 |
| D7 | Choice between inline and sidecar IDs for docstrings and similar content | M1 |
| D8 | Inspection tools and automated GUI verification tools | M1–M2 |
| D9 | Development models and cloud/local combinations | M1 |
| D10 | Final M3 case count, composition ratio, and success-rate thresholds | End of M2, before M3 |
| D11 | Scope and procedures for human review of translation quality | M2 |
| D12 | Modification retest count and iteration limit R; the draft's R = 5 remains provisional | M1–M2 |
| D13 | Licensing and reuse terms for the core, translation assets, and generated artifacts | Before publication |

---

## 24. Overall Assessment

CognateSync is a feasible and potentially valuable project that seeks to reconcile English-centric AI coding performance with native-language deliverables for Japanese users.

The following design choices improve its feasibility.

- Separation of the English source from non-English mirrors
- Auditing static repositories rather than live translation
- Management through translation-unit IDs, translation assets, and overrides
- Automated inspection of syntax, placeholders, and tests
- Separation of audit mirrors from deployment versions
- A clearly defined role for specialized translation LLMs

However, success depends on the following.

1. Whether agents can reliably produce translatable English sources.
2. Whether specialized translation LLMs can generate practically useful Japanese translations involving code understanding.
3. Whether the system can handle varied Python and Node.js GUI applications without application-specific implementation.
4. Whether ID management remains stable across modifications and regeneration.
5. Whether users accept the costs of development, translation, and auditing.

The MVP objective is not a single ToDo demonstration. It is **a complete workflow that generates an English source, Japanese audit mirror, and Japanese deployment version from Japanese specifications for Python and Node.js GUI applications**. In its final phase, the same core will be applied to several dozen diverse Japanese specifications, documenting translation quality, GUI results, processing time, ID stability, and failure classifications in addition to success rates.

This will demonstrate whether CognateSync can become not merely "a translation demo that works with one sample," but "a practical tool that supports iterative AI development in users' native languages."

---

## Appendix A. Example Translation Asset Data

The following is a conceptual example; the file format has not been finalized.

```yaml
schema_version: 1
terms:
  - id: term_inventory
    source:
      ja: 在庫
    target:
      en: stock
    identifier: stock
    status: approved
    note: "Use stock, not inventory"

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
    message_id: null
    source_hash: sha256:...
    glossary_ids:
      - term_inventory
    status: translated
```

## Appendix B. Minimum Structure of a Detailed English Implementation Plan

```markdown
# Implementation Plan

## 1. Scope and non-goals
## 2. Functional requirements
## 3. Screens and navigation
## 4. Data model
## 5. Application structure
## 6. Localization architecture
## 7. Message catalog and glossary references
## 8. Source comment and docstring rules
## 9. Validation and error handling
## 10. Tests and acceptance checks
## 11. CognateSync packaging requirements
```

## Appendix C. Example Agent Rules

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

## Appendix D. Example Audit Report

```text
Application: inventory-manager-ja-spec-007
Source commit: 8b9c...
Glossary hash: 4ef1...
Translation model: <model-name>/<version>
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

## Appendix E. Conceptual Manifest Example

```json
{
  "schema_version": 1,
  "project": "inventory-manager",
  "source_commit": "<commit>",
  "source_hash": "<hash>",
  "language": "ja",
  "glossary_hash": "<hash>",
  "translation_memory_version": "<version>",
  "translation_engine": {
    "name": "<model>",
    "version": "<version>",
    "configuration_hash": "<hash>"
  },
  "generator_version": "<version>",
  "checks": ["V0", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8"],
  "generated_at": "<timestamp>"
}
```

## Appendix F. Example Experiment Results Table

| Spec ID | Stack | English dev | Rule audit | Mirror verify | Japanese GUI | Package | Manual intervention | Time | Failure code |
|---|---|---|---|---|---|---|---|---:|---|
| GH-001 | Python Web | Pass | Pass | Pass | Pass | Pass | None | - | - |
| GH-002 | Node.js Web | Pass | Fail | - | - | - | Retry 2 | - | F1 |
| GH-003 | Python Web | Fail | - | - | - | - | - | - | F0 |

This table distinguishes failures in English implementation, translation, GUI validation, and deployment so that the practical value of CognateSync is neither overestimated nor underestimated.
