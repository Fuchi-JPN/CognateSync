# CognateSync

**[日本語](#日本語) | [English](#english)**

![CognateSync eyecatch](CognateSync_eyecatch.png)

> **Develop in English. Deliver in your language.**

---

## 日本語

CognateSyncは、日本語などの非英語による仕様書・実装手順書からAIアプリを開発し、英語で開発したソースツリーと、翻訳・監査・配布用の言語別ソースツリーを生成することを目指すプロジェクトです。

英語では高いコーディング性能を発揮する一方、日本語の入出力が不安定なローカルLLMを活用しながら、利用者には日本語で開発し、日本語の成果物を受け取るワークフローを提供することを目指します。

> [!IMPORTANT]
> 本リポジトリは現在、**企画・設計段階**です。CLI、アプリケーション、実験用パイプラインはまだ提供されていません。以下は実装済み機能ではなく、企画書に基づく設計案です。

### 背景

量子化やエキスパート枝刈りを適用した小型モデルや、英語中心に最適化されたモデルでは、十分なコーディング能力を持っていても、日本語の生成が不安定になる場合があります。

この問題は、次のような場面に影響します。

- 日本語の仕様書や修正指示の理解
- 画面文言やエラーメッセージの日本語化
- コメントやdocstringを日本語で読める成果物の作成
- 日本語版アプリの継続的な保守

先行実装の[Kakehashi](https://github.com/Fuchi-JPN/kakehashi)では、コーディングエージェントとLLMの間で日英・英日翻訳を行うAPI Proxyを検証しました。しかし、ストリーム中の断片的なテキストでは、コードやツール呼び出しの構造を把握し、翻訳漏れを事後監査することが困難でした。

CognateSyncは、この経験から**ライブ翻訳ではなく、確定した静的リポジトリに対する翻訳・監査・再生成**へと方針を発展させたものです。

### 基本原則

- **英語正本で開発する**: AIエージェントが開発する唯一の正本は英語のソースツリーです。
- **作業領域を分離する**: エージェントには英語正本と必要最小限の英語資料だけを見せ、日本語ミラーは作業ツリーに含めません。
- **対訳資産で対応関係を管理する**: 用語集、メッセージカタログ、翻訳メモリ、override、翻訳ユニットIDを組み合わせて管理します。
- **日本語版は生成物とする**: ミラーやデプロイ版を直接手直しせず、対訳資産や英語正本を修正して再生成します。
- **機械的に検査する**: 翻訳漏れ、IDの不整合、構造変化、プレースホルダ異常、ビルド・テスト失敗を検査します。
- **推測で翻訳しない**: 翻訳対象を特定できない場合は、未対応または要確認として明示的に停止します。
- **品質保証の範囲を限定する**: 翻訳対象の網羅性100%と、翻訳の自然さ・正確さ100%を区別します。

### 三層の成果物

CognateSyncでは、単一の英語正本から、次の三層を管理する設計を検討しています。

| 層 | 役割 |
|---|---|
| **英語正本リポジトリ** | AIエージェントが実装・テスト・修正を行う、開発上の正本 |
| **日本語監査用ミラー** | 英語正本との翻訳管理IDによる対応を保持し、翻訳や構造を検査するための生成物 |
| **日本語デプロイ版** | 監査に合格したミラーから、実行に不要な翻訳管理注記を除去した最終成果物 |

デプロイ版で除去するのは、不要な翻訳・追跡用注記です。アプリの実行に必要な`t("message.x")`などのi18nメッセージキーは保持します。

### ワークフロー案

```mermaid
flowchart LR
  A[日本語仕様・手順書] --> B[対訳資産と英語版詳細実装手順書]
  B --> C[英語正本を開発]
  C --> D[英語正本を静的監査]
  D -->|規約違反| C
  D --> E[日本語監査用ミラーを生成]
  E --> F[構造・ID・文言・テストを検証]
  F -->|不合格: 原因を修正| D
  F -->|合格| G[翻訳管理注記を除去]
  G --> H[日本語デプロイ版を再検証]
```

1. 日本語の仕様書と実装手順書を入力します。
2. ユニークIDを持つ対訳資産と、英語版の詳細実装手順書を生成します。
3. 手順書に現れた未登録の日本語表現も対訳資産へ追加し、主要要件を逆翻訳などで確認します。
4. AIエージェントには英語の規約と資料を渡し、英語正本だけを開発させます。
5. 正本の規約違反、ハードコードされた文言、未対応構文を静的に監査します。
6. 翻訳ユニットとIDを確定し、翻訳専用LLM、対訳資産、翻訳メモリ、overrideを用いて日本語ミラーを生成します。
7. 構造、ID、プレースホルダ、用語、ビルド、テスト、主要な日本語GUIを検査します。
8. 合格したミラーから翻訳管理注記を除去し、再検証した日本語デプロイ版を成果物として報告します。

修正するときも、日本語の修正指示から英語正本の修正を経て、ミラーとデプロイ版を再生成・再検査する流れを維持します。

### 翻訳対象と保護対象

| 翻訳対象の例 | 翻訳しない・保護するものの例 |
|---|---|
| ソースコード内のコメント | 変数名、関数名、クラス名などの識別子 |
| docstring | 設定キー、環境変数名、プロトコル値 |
| UI文言、ボタン、確認・エラーメッセージ | SQL、正規表現、コマンド文字列 |
| 指定したログ・保守文書・README | パス、URL、パッケージ名 |
| 対応テンプレートのテキストと指定属性 | コード片、プレースホルダ、HTMLタグ |

曖昧な文字列には、明示的なマーカーや対応する構文上の判定方式を用います。対応していない構文を黙って素通しし、翻訳漏れのまま成功とすることは避けます。

### 検証の考え方

| ID | 検証内容 |
|---|---|
| V0 | 入力と対訳資産のスキーマ、ID、参照の整合性 |
| V1 | 翻訳対象の網羅性と未解決キーの有無 |
| V2 | プレースホルダと保護対象の一致 |
| V3 | 用語集・overrideとの一致性 |
| V4 | 翻訳対象ノードを除いた構文構造の等価性 |
| V5 | 英語正本と日本語ミラーのビルド・テスト |
| V6 | 主要画面と動的メッセージの日本語GUI確認 |
| V7 | 管理注記除去後のビルド・テスト・起動、不要IDの不存在 |
| V8 | 正本、資産、モデル、設定の来歴と再現性 |

「多言語対応100%」は、定義した翻訳対象の網羅性が100%で、必要な機械検証に合格していることを意味します。誤訳の不存在、自然な日本語、仕様との完全一致を保証するものではありません。主要画面の表示、重要要件の逆翻訳、コメント等のサンプル比較などを併用し、人手で確認した範囲も記録します。

### モデルの役割分担

CognateSyncは、コーディングモデルと翻訳モデルを分けて利用する設計です。

- **コーディングモデル**: 英語でのコード生成、テスト、修正、規約遵守を担います。
- **翻訳モデル**: 日英・英日の仕様翻訳と、コード理解を伴う日本語化を担います。

翻訳エンジンは交換可能な構成を目指しますが、既定の候補は**高品質な日英・英日翻訳能力とソースコード・技術文の理解能力を持つ翻訳専用LLM**です。対訳辞書や翻訳メモリは、初出の翻訳をモデルに任せる代わりに、用語一致性、確定訳の再利用、監査可能性を補強します。

現時点の評価候補は`pfnet/plamo-3-translate-31b-MLX-4bit`です。名称だけで採用を決めず、翻訳品質、コード片・識別子・プレースホルダの保護、用語遵守、構造化出力、処理時間、メモリ使用量、ライセンスを実題材で評価します。

### MVPの対象

MVPでは、ToDo 1件のデモで終了せず、実用性を検証するための段階的な試験を目指します。

- **対象言語**: Python、Node.js（必要に応じてTypeScript）
- **対象アプリ**: GUIを持つ小規模アプリ。Webを基本とし、Electronを拡張候補とする
- **入力**: 日本語の仕様書、または日本語の仕様書と実装手順書
- **出力**: 検査に合格した日本語デプロイ版
- **最終検証**: 多様な日本語仕様書数十件（初回本試験は30件を目標）
- **対応範囲**: 任意のフレームワークではなく、明示した参考構成

参考構成の候補は、PythonではFlask + Jinja2、Node.jsでは既定のHTML/UI構成です。Electronを含めるかどうか、構成の具体的な選択はM0～M1で確定します。

サンプルには、業務領域やUI構造の異なるCRUD、状態遷移、検索・集計、入力検証、複数画面、非同期処理などを含めます。特定のアプリ名やファイル名に合わせた個別処理で完成させるのではなく、同じCognateSync本体で処理できることを確認します。

### ロードマップ

| 段階 | 内容 | 出口条件 |
|---|---|---|
| **M0** | 企画と対象範囲の確定 | 対応構成、IDの意味、初期仕様と受入条件を確定する |
| **M1** | 少数のGUIアプリによる基本検証 | PythonとNode.jsの各1件以上で最終成果物まで到達し、ID除去後の起動を確認する |
| **M2** | CLIと監査パイプラインのMVP | 約10件を個別の本体修正なしで処理し、成功・失敗・未対応を区別できる |
| **M3** | 数十件による最終MVP試験 | 全件の成否と原因を記録し、継続・縮小・中止を判断できる |
| **M4** | 公開・拡張判断 | 実験結果、制限、再現手順を示し、他言語・他構成の拡張を判断する |

評価では、英語正本の開発成功率、翻訳パイプライン成功率、日本語GUI合格率、人手介入なし完了率を分けて記録します。処理時間、反復回数、翻訳品質、失敗例も検証対象です。

### ドキュメント

| 文書 | 内容 |
|---|---|
| [日本語企画書 v0.2](docs/plan/CognateSync%E4%BC%81%E7%94%BB%E6%9B%B8_20261213.md) | 要件、三層構造、対訳資産、ID設計、ワークフロー、MVP、実験計画の日本語原本 |
| [English Project Proposal v0.2](docs/plan/CognateSync_Proposal_20261213.md) | 日本語企画書の英訳版 |

詳細な技術要件、検証条件、失敗分類、停止条件、未決事項は企画書を参照してください。企画書内のCLIコマンドやディレクトリ構成は設計例であり、現時点で利用できるコマンドを示すものではありません。

### プロジェクト状況と貢献

現在は、実装より前に要件と検証方法を整える段階です。今後はまず少数のGUIアプリで翻訳専用モデル、英語正本の規約遵守、三層生成、修正時のID安定性を検証する方針です。

企画内容に対する提案、対象ユースケース、検証対象アプリのアイデアは、[Issues](https://github.com/Fuchi-JPN/CognateSync/issues)で共有できます。実装の受入条件、対応範囲、インストール方法は、MVPの進捗に合わせて追記する予定です。

### ライセンス

ライセンスは未確定です。MITを暫定候補としていますが、利用するモデル、パーサ、i18nライブラリ、その他の部品との整合を確認した上で決定します。

**日本語の解説はここまでです。[英語の解説へ進む](#english)**

---

## English

CognateSync is a proposed project for developing AI applications from specifications and implementation procedures written in Japanese or other non-English languages, producing an English source tree and language-specific source trees for translation, auditing, and distribution.

It aims to leverage local LLMs that demonstrate strong coding performance in English but unstable Japanese input or output, while providing users with a workflow for developing in Japanese and receiving Japanese deliverables.

> [!IMPORTANT]
> This repository is currently in the **planning and design phase**. It does not yet provide a CLI, application, or experimental pipeline. The following describes a proposed design based on the project proposal, not implemented features.

### Background

Small models that use quantization or expert pruning, and models optimized primarily for English, may offer adequate coding performance while producing unstable Japanese output.

This can affect:

- Understanding Japanese specifications and change requests
- Localizing UI text and error messages into Japanese
- Producing deliverables with readable Japanese comments and docstrings
- Ongoing maintenance of Japanese applications

The predecessor project, [Kakehashi](https://github.com/Fuchi-JPN/kakehashi), evaluated an API proxy for Japanese-English and English-Japanese translation between a coding agent and an LLM. However, streaming text fragments made it difficult to understand the structure of code and tool calls, and to audit for missing translations after the fact.

Based on this experience, CognateSync moves **from live translation to translation, auditing, and regeneration over finalized static repositories**.

### Basic Principles

- **Develop through an authoritative English tree**: The only source tree developed by the AI agent is the authoritative English source.
- **Separate workspaces**: Expose only the English source and minimum required English materials to the agent, keeping Japanese mirrors out of its working tree.
- **Manage correspondence through translation assets**: Combine glossaries, message catalogs, translation memory, overrides, and translation-unit IDs.
- **Treat Japanese versions as generated artifacts**: Do not directly patch mirrors or deployment versions. Correct the translation assets or English source and regenerate them.
- **Inspect mechanically**: Check for missing translations, inconsistent IDs, structural changes, placeholder errors, and build and test failures.
- **Do not guess at translation**: When a translation target cannot be identified, explicitly stop with an "unsupported" or "review required" status.
- **Limit quality claims**: Distinguish 100% coverage of translation targets from 100% naturalness and accuracy.

### Three-layer Deliverables

CognateSync is considering a design with three layers managed from one authoritative English tree.

| Layer | Role |
|---|---|
| **English authoritative repository** | The authoritative development tree implemented, tested, and modified by the AI agent |
| **Japanese audit mirror** | A generated artifact that preserves translation-management ID associations for inspecting translations and structure |
| **Japanese deployment version** | The final deliverable created from an approved mirror by removing translation-management annotations that are unnecessary at runtime |

Only unnecessary translation and tracking annotations are removed from the deployment version. i18n message keys required for execution, such as `t("message.x")`, are preserved.

### Proposed Workflow

```mermaid
flowchart LR
  A[Japanese specifications and procedures] --> B[Translation assets and detailed English implementation plan]
  B --> C[Develop English source]
  C --> D[Statically audit English source]
  D -->|Rule violations| C
  D --> E[Generate Japanese audit mirror]
  E --> F[Validate structure, IDs, text, and tests]
  F -->|Fail: classify and correct cause| D
  F -->|Pass| G[Remove translation-management annotations]
  G --> H[Revalidate Japanese deployment version]
```

1. Submit Japanese specifications and implementation procedures.
2. Generate translation assets with unique IDs and a detailed English implementation plan.
3. Register any previously unregistered Japanese expressions found in the plan, and verify key requirements using methods such as back-translation.
4. Give English rules and materials to the AI agent and let it develop only the English source.
5. Statically audit the source for rule violations, hard-coded user-facing text, and unsupported syntax.
6. Finalize translation units and IDs, and use a specialized translation LLM, translation assets, translation memory, and overrides to generate the Japanese mirror.
7. Inspect structure, IDs, placeholders, terminology, builds, tests, and the primary Japanese GUI.
8. Remove translation-management annotations from the approved mirror, and report the revalidated Japanese deployment version as the deliverable.

Changes follow the same path: Japanese change requests, modification of the English source, and regeneration and reinspection of the mirror and deployment version.

### Translation Targets and Protected Content

| Example Translation Targets | Content Excluded or Protected |
|---|---|
| Source-code comments | Identifiers such as variable, function, and class names |
| Docstrings | Configuration keys, environment variable names, and protocol values |
| UI text, buttons, confirmations, and error messages | SQL, regular expressions, and command strings |
| Designated logs, maintenance documents, and README files | Paths, URLs, and package names |
| Text and designated attributes in supported templates | Code fragments, placeholders, and HTML tags |

Ambiguous strings require explicit markers or a supported syntactic classification mechanism. Unsupported syntax must not be silently skipped and reported as successful despite missing translations.

### Validation Approach

| ID | Validation |
|---|---|
| V0 | Consistency of input and translation asset schemas, IDs, and references |
| V1 | Coverage of translation targets and absence of unresolved keys |
| V2 | Correspondence of placeholders and protected content |
| V3 | Consistency with glossaries and overrides |
| V4 | Equivalence of syntax structure, excluding translated nodes |
| V5 | Builds and tests for both the English source and Japanese mirror |
| V6 | Japanese GUI checks for primary screens and dynamic messages |
| V7 | Builds, tests, and startup after annotation removal, with no unnecessary IDs remaining |
| V8 | Provenance and reproducibility of the source, assets, model, and configuration |

"100% multilingual support" means that coverage of the defined translation targets is 100% and the required automated inspections have passed. It does not guarantee the absence of mistranslation, natural Japanese, or complete specification compliance. Primary-screen display, back-translation of key requirements, and sampled comparisons of comments and other content will supplement automated checks. The scope of human review will also be recorded.

### Model Roles

CognateSync separates coding models from translation models.

- **Coding model**: Handles code generation, testing, correction, and compliance with rules in English.
- **Translation model**: Handles Japanese-English and English-Japanese translation of specifications and Japanese localization involving code understanding.

The translation engine is intended to be replaceable. The default candidate, however, is **a specialized translation LLM with strong Japanese-English and English-Japanese translation capabilities and an understanding of source code and technical writing**. Rather than replacing the translation of new text through dictionaries and translation memory, these assets supplement terminology consistency, approved translation reuse, and auditability.

The current evaluation candidate is `pfnet/plamo-3-translate-31b-MLX-4bit`. Adoption will not be based on its name alone. Actual workloads will be used to evaluate translation quality, protection of code fragments, identifiers and placeholders, terminology compliance, structured output, processing time, memory usage, and licensing.

### MVP Scope

The MVP is designed to evaluate practical utility rather than ending with a single ToDo demonstration.

- **Languages**: Python and Node.js (TypeScript as needed)
- **Applications**: Small applications with GUIs; primarily Web applications, with Electron as a possible extension
- **Input**: A Japanese specification, or a Japanese specification and implementation procedures
- **Output**: A Japanese deployment version that passes inspection
- **Final evaluation**: Several dozen diverse Japanese specifications, targeting 30 for the initial full test
- **Supported scope**: Explicit reference configurations, not arbitrary frameworks

Candidate reference configurations include Flask + Jinja2 for Python and a designated HTML/UI configuration for Node.js. The exact configurations, and whether to include Electron, will be decided during M0 to M1.

Samples will include CRUD, state transitions, search and aggregation, input validation, multiple screens, and asynchronous processing across diverse domains and UI structures. Success must come from the same CognateSync core rather than special handling for a particular application or filename.

### Roadmap

| Phase | Contents | Exit Criteria |
|---|---|---|
| **M0** | Finalize the proposal and scope | Select supported configurations, define the meaning of IDs, and fix initial specifications and acceptance criteria |
| **M1** | Basic validation with a small number of GUI applications | Reach the final deliverable stage for at least one application in each language and verify startup after ID removal |
| **M2** | MVP of the CLI and audit pipeline | Process approximately ten cases without application-specific core modifications, distinguishing success, failure, and unsupported status |
| **M3** | Final MVP validation across several dozen cases | Record all outcomes and their causes and decide whether to continue, reduce scope, or stop |
| **M4** | Publication and expansion decisions | Present experimental results, limitations, and reproduction procedures and decide on expansion to other languages and configurations |

Evaluation will separately record English source development success, translation pipeline success, Japanese GUI acceptance, and no-intervention completion rates. Processing time, iteration counts, translation quality, and failure cases will also be evaluated.

### Documents

| Document | Description |
|---|---|
| [Japanese Project Proposal v0.2](docs/plan/CognateSync%E4%BC%81%E7%94%BB%E6%9B%B8_20261213.md) | The authoritative Japanese proposal covering requirements, three-layer architecture, translation assets, ID design, workflows, MVP scope, and experimental plans |
| [English Project Proposal v0.2](docs/plan/CognateSync_Proposal_20261213.md) | English translation of the Japanese proposal |

See the proposals for detailed technical requirements, validation criteria, failure classifications, stopping conditions, and open decisions. CLI commands and directory layouts in the proposals are design examples and do not represent commands currently available for use.

### Project Status and Contributions

The current priority is to refine requirements and validation methods before implementation. The next step is to evaluate specialized translation models, rule compliance in the English source, three-layer generation, and ID stability across modifications using a small number of GUI applications.

Proposals about the project design, target use cases, and ideas for validation applications can be shared through [Issues](https://github.com/Fuchi-JPN/CognateSync/issues). Implementation acceptance criteria, supported configurations, and installation instructions will be added as the MVP progresses.

### License

The license has not yet been determined. MIT is a provisional candidate, subject to compatibility checks with the models, parsers, i18n libraries, and other components used.

**[Back to the top](#cognatesync) | [日本語](#日本語)**
