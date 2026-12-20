# CognateSync

**[日本語](#日本語) | [English](#english)**

![CognateSync eyecatch](CognateSync_eyecatch.png)

> **Develop in English. Deliver in your language.**

---

## 日本語

CognateSyncは、日本語などの非英語による仕様書からAIアプリケーションを開発し、英語の正本ソース(L1)と、監査用の日本語ミラー(L2)、配布用の日本語デプロイ(L3)を生成するための、監査可能な多言語ソース生成基盤です。

英語では高いコーディング性能を発揮する一方、日本語の入出力が不安定なローカルLLMを活用しながら、利用者には日本語で開発し、日本語の成果物を受け取るワークフローを提供します。

> [!IMPORTANT]
> 現在は **M1〜M3 の実装・検証が完了**しています。CLI、ローカルサーバー、MCP サーバー、Web 管理画面、仕様書、実験結果をこのリポジトリで公開しています。この公開リポジトリでは、API キー・IP アドレス・ローカルパスなどのセキュリティ上・プライバシー上の情報をマスキングしています。

### 背景

量子化やエキスパート枝刈りを適用した小型モデルや、英語中心に最適化されたモデルでは、十分なコーディング能力を持っていても、日本語の生成が不安定になる場合があります。

この問題は、次のような場面に影響します。

- 日本語の仕様書や修正指示の理解
- 画面文言やエラーメッセージの日本語化
- コメントやdocstringを日本語で読める成果物の作成
- 日本語版アプリの継続的な保守

先行実装の[Kakehashi](https://github.com/Fuchi-JPN/kakehashi)では、コーディングエージェントとLLMの間で日英・英日翻訳を行うAPI Proxyを検証しました。しかし、ストリーム中の断片的なテキストでは、コードやツール呼び出しの構造を把握し、翻訳漏れを事後監査することが困難でした。

CognateSyncは、この経験から**ライブ翻訳ではなく、確定した静的リポジトリに対する翻訳・監査・再生成**へと方針を発展させたものです。

この問題は、まずローカル LLM で顕在化していますが、本質的にはオープンソース LLM 全般に共通する課題です。さらに、クローズドなクラウド LLM でも、学習データの偏りやコスト最適化の進展により、将来的に深刻化しうる問題です。日本語のようなマイナー言語の話者として、この将来的な危機に備えることが CognateSync の長期的な目標です。

### 基本原則

- **英語正本で開発する**: AIエージェントが開発する唯一の正本は英語のソースツリーです。
- **作業領域を分離する**: エージェントには英語正本と必要最小限の英語資料だけを見せ、日本語ミラーは作業ツリーに含めません。
- **対訳資産で対応関係を管理する**: 用語集、メッセージカタログ、翻訳台帳(ledger)、override、翻訳ユニットIDを組み合わせて管理します。
- **日本語版は生成物とする**: ミラーやデプロイ版を直接手直しせず、対訳資産や英語正本を修正して再生成します。
- **機械的に検査する**: 翻訳漏れ、IDの不整合、構造変化、プレースホルダ異常、ビルド・テスト失敗を検査します。
- **推測で翻訳しない**: 翻訳対象を特定できない場合は、未対応または要確認として明示的に停止します。
- **品質保証の範囲を限定する**: 翻訳対象の網羅性100%と、翻訳の自然さ・正確さ100%を区別します。

### アーキテクチャ

![CognateSync アーキテクチャ](cognatesync-arch.png)

SVG 原本: [日本語](docs/plan/cognatesync-arch.svg) / [English](docs/plan/cognatesync-arch-en.svg)

補助面(AGENTS.md・CLI・MCP)は任意、強制面(L1/L2/L3 の物理分離・pre-commit・検証ゲート・終了コード)はエージェント非依存の最終防衛線です。CLI と MCP は同一 core 関数を共用します。

### 三層の成果物

| 層 | 役割 | 既定の場所 |
|---|---|---|
| **L1 英語正本** | AIエージェントが実装・テスト・修正を行う開発上の正本 | プロジェクトルート |
| **L2 日本語監査用ミラー** | 英語正本との対応を保持し、翻訳や構造を検査するための生成物 | `../<repo>-ja-mirror/` |
| **L3 日本語デプロイ版** | 監査に合格したミラーから、実行に不要な翻訳管理注記を除去した最終成果物 | `../<repo>-ja-deploy/` |

デプロイ版で除去するのは、不要な翻訳・追跡用注記です。アプリの実行に必要な `t("message.x")` などの i18n メッセージキーは保持します。

### 現在のワークフロー

```mermaid
flowchart LR
  A[日本語仕様書] --> B[spec: 英語実装手順書 + メッセージ資産]
  B --> C[AI コーディングエージェントが L1 を実装]
  C --> D[audit / gate precommit]
  D -->|違反| C
  D --> E[mirror: L2 を生成]
  E --> F[verify: V0〜V6]
  F -->|不合格| C
  F --> G[package: L3 + manifest + V7〜V8]
```

1. `cognatesync init --stack python-flask`(または `node-express`)でワークスペースを作成します。
2. 日本語の仕様書を書き、`cognatesync spec --input docs/spec_ja.md` で英語の実装手順書とメッセージ資産を生成します。
3. AI コーディングエージェントに `AGENTS.md` と `docs/instructions.en.md` を渡し、L1 を英語で実装させます。
4. `cognatesync rules`、`cognatesync audit`、`cognatesync gate --stage precommit` で規約違反を検査・修正します。
5. `cognatesync mirror` で日本語ミラー(L2)を生成します。
6. `cognatesync verify` で V0〜V6 を検証します。必要なら Web 管理画面で翻訳を確認・承認します。
7. `cognatesync package` で V0〜V6 を再検証し、合格時のみ L3 と manifest を生成します(V7〜V8 を実行)。

修正するときも、日本語の修正指示から英語正本の修正を経て、ミラーとデプロイ版を再生成・再検査する流れを維持します。

### 実装済みの機能

- **CLI**: `init` / `spec` / `rules` / `audit` / `gate` / `glossary` / `mirror` / `verify` / `package` / `report` / `status` / `serve` / `job` / `mcp`
- **監査**: CS-A001(ハードコード文字列)、CS-A002(非英語コメント)、CS-A003(未解決キー)、CS-A004(不正マーカー)、CS-A005(動的キー)、CS-A006(AGENTS.md stale)、CS-A101(未対応構文・インラインスクリプト)
- **翻訳・ミラー**: OpenAI 互換 API(PLaMo 3 Translate 31B MLX-4bit を参照構成)、用語集、メッセージカタログ、翻訳台帳、override、承認済みカタログの優先利用
- **検証**: V0〜V8(pytest、実ブラウザの Playwright チェックを含む)
- **パッケージ**: L3 生成、manifest、来歴検証(V7・V8)
- **ローカルサーバー**: REST API / OpenAPI、SQLite ジョブ、日本語の Web 管理画面(概要・ジョブ・翻訳ユニット・対訳資産・レポート)
- **MCP サーバー**: 7 ツール(stdio)。エージェント向けに英語のみを返す
- **参照スタック**: `python-flask`(Flask + Jinja2)、`node-express`(Express + Nunjucks + TypeScript)
- **その他**: Docker イメージ、`spec --prune`、インラインコード保護、テスト容易性ガイダンス

### 検証の考え方

| ID | 検証内容 |
|---|---|
| V0 | 入力と対訳資産のスキーマ、ID、参照の整合性 |
| V1 | 翻訳対象の網羅性と未解決キーの有無 |
| V2 | プレースホルダと保護対象の一致 |
| V3 | 用語集との一致性 |
| V4 | 翻訳対象ノードを除いた構文構造の等価性 |
| V5 | 英語正本と日本語ミラーのビルド・テスト |
| V6 | 主要画面と動的メッセージの日本語 GUI 確認(任意で実ブラウザ) |
| V7 | 管理注記除去後のビルド・テスト・起動、不要 ID の不存在 |
| V8 | 正本、資産、モデル、設定の来歴と再現性 |

「多言語対応100%」は、定義した翻訳対象の網羅性が100%で、必要な機械検証に合格していることを意味します。誤訳の不存在、自然な日本語、仕様との完全一致を保証するものではありません。主要画面の表示、重要要件の逆翻訳、コメント等のサンプル比較などを併用し、人手で確認した範囲も記録します。

### 翻訳対象と保護対象

| 翻訳対象の例 | 翻訳しない・保護するものの例 |
|---|---|
| ソースコード内のコメント | 変数名、関数名、クラス名などの識別子 |
| docstring | 設定キー、環境変数名、プロトコル値 |
| UI文言、ボタン、確認・エラーメッセージ | SQL、正規表現、コマンド文字列 |
| 対応テンプレートのテキストと指定属性 | パス、URL、パッケージ名 |
| メッセージカタログのメッセージ | コード片、プレースホルダ、HTMLタグ |

曖昧な文字列には、`cognate:skip` / `cognate:translate` / `cognate:id=cs_<ULID26>` などの明示的なマーカーを用います。対応していない構文を黙って素通しし、翻訳漏れのまま成功とすることは避けます。

### モデルの役割分担

CognateSync は、コーディングモデルと翻訳モデルを分けて利用します。

- **コーディングモデル**: 英語でのコード生成、テスト、修正、規約遵守を担います。
- **翻訳モデル**: 日英・英日の仕様翻訳と、コード理解を伴う日本語化を担います。

翻訳エンジンは OpenAI 互換 API として交換可能です。参照構成は `pfnet/plamo-3-translate-31b-MLX-4bit` です。対訳辞書や翻訳メモリは、用語一致性、確定訳の再利用、監査可能性を補強します。

### クイックスタート

```sh
git clone <CognateSync のリポジトリ> ~/src/CognateSync
cd ~/src/CognateSync
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"

# プロジェクトを作成
mkdir ~/apps/my-app && cd ~/apps/my-app
git init
cognatesync init --stack python-flask --hooks
# .cognatesync/config.yaml の translation(endpoint / model / api_key_env)を設定
cognatesync rules

# 仕様書を書いて英語手順書を生成
cognatesync spec --input docs/spec_ja.md

# エージェントが L1 を実装(AGENTS.md と docs/instructions.en.md に従う)
cognatesync audit

# 日本語化と検証
export PLAMO_API_KEY=...
cognatesync mirror
cognatesync verify
cognatesync package

# Web 管理画面(日本語)
cognatesync serve    # http://127.0.0.1:8000
```

詳細な手順は [利用ガイド](docs/plan/CognateSync利用ガイド_20261220.md) を参照してください。

### 実例: 日英ポーカーゲーム

日本語の指示書から英語で実装し、英語版と日本語版のポーカーゲームを完成させるまでの流れを、画面キャプチャ付きで紹介しています。

[![CognateSync による日英ポーカーゲームの実装](docs/poker-example/poker-ja.png)](docs/poker-example.md)

▶ [CognateSync による日英ポーカーゲームの実装](docs/poker-example.md)

### 試験結果

- **M3 30 ケース**(5題材 × 3レベル × 2スタック): 30/30 最終完了(100%)、翻訳パイプライン成功率 100%、false pass 0、個別アプリ専用の本体修正 0
- **実用ケース 5 本**(オセロ、数独、家計簿、フラッシュカード、献立プランナー): 5/5 が V0〜V8 合格、5/5 が Playwright E2E 合格(91 pytest テスト)
- **P1/P2 改善**(監査強化、spec のインラインコード保護、テスト容易性、`spec --prune`): 35/35 ケースで回帰合格
- **ポーカーゲーム**: CognateSync 用の詳細仕様書を作成し、英語版・日本語版の遊べる実装を V0〜V8 と両言語の E2E で確認

### ドキュメント

| 文書 | 内容 |
|---|---|
| [詳細仕様書](docs/plan/CognateSync詳細仕様書_20261220.md) / [English](docs/plan/CognateSync_Detailed_Specification_20261220.md) | 実装ベースの詳細仕様(設定、資産、抽出、監査、翻訳、ミラー、V0〜V8、CLI、サーバー、MCP) |
| [利用ガイド](docs/plan/CognateSync利用ガイド_20261220.md) / [English](docs/plan/CognateSync_Usage_Guide_20261220.md) | Linux サーバーでのセットアップ、AI エージェント + MCP、Web 管理画面、検証・デプロイの手順 |
| [開発報告書](docs/plan/CognateSync開発報告書_20261220.md) / [English](docs/plan/CognateSync_Development_Report_20261220.md) | 開発の経緯、実装、実験結果、不具合対応、今後の予定 |
| [仕様案 v0.4](docs/plan/CognateSync仕様案_20261220.md) / [English](docs/plan/CognateSync_Specification_Draft_20261220.md) | 設計仕様 |
| [アーキテクチャ検討](docs/plan/CognateSyncアーキテクチャ検討_20261215.md) / [English](docs/plan/CognateSync_Architecture_Study_20261215.md) | アーキテクチャの検討内容 |
| [M0 決定](docs/plan/CognateSync_M0決定_20261219.md) / [English](docs/plan/CognateSync_M0_Decisions_20261219.md) | 方針・用語・検証レベルの決定 |
| [M1-C 実験結果](docs/plan/CognateSync_M1-C実験結果_20261220.md) / [English](docs/plan/CognateSync_M1-C_Results_20261220.md) / [M2 実装結果](docs/plan/CognateSync_M2実装結果_20261220.md) / [English](docs/plan/CognateSync_M2_Results_20261220.md) | 各マイルストーンの結果 |
| [M3 実行記録](docs/m3/execution_record.md) / [English](docs/m3/execution_record_en.md) / [M3 サマリー](docs/m3/summary.md) / [English](docs/m3/summary_en.md) | 30 ケースの実行記録と統計 |
| [realistic 試験](docs/m3/realistic_e2e_report.md) / [English](docs/m3/realistic_e2e_report_en.md) | 実用ケース 5 本の結果 |
| [ポーカー実装](docs/m3/poker_cognatesync_report.md) / [English](docs/m3/poker_cognatesync_report_en.md) | ポーカーゲームの仕様・実装・E2E |
| [P1/P2 改善](docs/m3/p1_p2_improvements.md) / [English](docs/m3/p1_p2_improvements_en.md) | 監査・spec の改善と回帰結果 |
| [日本語企画書 v0.2](docs/plan/CognateSync企画書_20261213.md) / [English Proposal v0.2](docs/plan/CognateSync_Proposal_20261213.md) | 初期の企画書(設計時点の文書) |

> 主要文書の英語版は各項目の English から参照できます。その他の英語版(旧仕様案、M1 実装計画、M3 試験手順・仕様書、資料など)は [English](#english) セクションの Additional English Documentation を参照してください。英語版は日本語原本の翻訳であり、日本語原本を正とします。

### リポジトリ構成

```text
src/cognatesync_core/    # コア(抽出、監査、翻訳、ミラー、検証、パッケージ)
src/cognatesync_cli/     # CLI
src/cognatesync_server/  # REST API、ジョブ、Web 管理画面
src/cognatesync_mcp/     # MCP エージェントモード
tests/                   # 単体・結合テスト
experiments/             # 評価、M3、realistic のスクリプト
e2e/                     # Playwright E2E
docs/                    # 仕様、ガイド、実験結果
m3_apps/                 # M3 の L1 実装(30 ケース)
realistic_apps/          # 実用ケースの L1 実装(6 アプリ)
Dockerfile / pyproject.toml
```

### プロジェクト状況と貢献

現在は M1〜M3 の実装・検証が完了し、公開・拡張を判断する段階です。次の課題は、Windows(Docker)での再現確認、D5 の人間による翻訳品質評価、D12(R)の確定、ポーカー級ケースの追加、E2E の V6 統合、独立したコーディングエージェントによる追試です。

プロジェクトの設計、ユースケース、検証対象アプリのアイデア、不具合の報告は [Issues](https://github.com/Fuchi-JPN/CognateSync/issues) で共有できます。

### ライセンス

ライセンスは未確定です。MIT を暫定候補としていますが、利用するモデル、パーサ、i18n ライブラリ、その他の部品との整合を確認した上で決定します。

**日本語の解説はここまでです。[英語の解説へ進む](#english)**

---

## English

CognateSync is an auditable multilingual source generation framework. It develops AI applications from specifications written in Japanese or other non-English languages, producing an authoritative English source tree (L1), a Japanese audit mirror (L2), and a Japanese deployment tree (L3).

It aims to leverage local LLMs that demonstrate strong coding performance in English but unstable Japanese input or output, while providing users with a workflow for developing in Japanese and receiving Japanese deliverables.

> [!IMPORTANT]
> The **M1–M3 implementation and validation are complete**. This repository publishes the CLI, local server, MCP server, web management console, specifications, and experimental results. Security- and privacy-sensitive values such as API keys, IP addresses, and local paths are masked in this public repository.

### Background

Small models that use quantization or expert pruning, and models optimized primarily for English, may offer adequate coding performance while producing unstable Japanese output.

This can affect:

- Understanding Japanese specifications and change requests
- Localizing UI text and error messages into Japanese
- Producing deliverables with readable Japanese comments and docstrings
- Ongoing maintenance of Japanese applications

The predecessor project, [Kakehashi](https://github.com/Fuchi-JPN/kakehashi), evaluated an API proxy for Japanese-English and English-Japanese translation between a coding agent and an LLM. However, streaming text fragments made it difficult to understand the structure of code and tool calls, and to audit for missing translations after the fact.

Based on this experience, CognateSync moves **from live translation to translation, auditing, and regeneration over finalized static repositories**.

This problem surfaces first in local LLMs, but it is fundamentally a challenge shared by open-source LLMs in general. It may also become more serious over time for closed cloud LLMs, as training data skew and cost optimization progress. As speakers of a minor language such as Japanese, preparing for this future risk is CognateSync's long-term goal.

### Basic Principles

- **Develop through an authoritative English tree**: The only source tree developed by the AI agent is the authoritative English source.
- **Separate workspaces**: Expose only the English source and minimum required English materials to the agent, keeping Japanese mirrors out of its working tree.
- **Manage correspondence through translation assets**: Combine glossaries, message catalogs, translation ledgers, overrides, and translation-unit IDs.
- **Treat Japanese versions as generated artifacts**: Do not directly patch mirrors or deployment versions. Correct the translation assets or English source and regenerate them.
- **Inspect mechanically**: Check for missing translations, inconsistent IDs, structural changes, placeholder errors, and build and test failures.
- **Do not guess at translation**: When a translation target cannot be identified, explicitly stop with an "unsupported" or "review required" status.
- **Limit quality claims**: Distinguish 100% coverage of translation targets from 100% naturalness and accuracy.

### Architecture

![CognateSync architecture](cognatesync-arch-en.png)

SVG sources: [Japanese](docs/plan/cognatesync-arch.svg) / [English](docs/plan/cognatesync-arch-en.svg)

The assistive aspect (AGENTS.md, CLI, MCP) is optional; the enforcement aspect (physical L1/L2/L3 separation, pre-commit, verification gate, exit codes) is the agent-independent final defense. The CLI and MCP share the same core functions.

### Three-layer Deliverables

| Layer | Role | Default location |
|---|---|---|
| **L1 English source** | The authoritative development tree implemented, tested, and modified by the AI agent | Project root |
| **L2 Japanese audit mirror** | A generated artifact that preserves translation-unit correspondence for inspecting translations and structure | `../<repo>-ja-mirror/` |
| **L3 Japanese deployment** | The final deliverable created from an approved mirror by removing translation-management annotations that are unnecessary at runtime | `../<repo>-ja-deploy/` |

Only unnecessary translation and tracking annotations are removed from the deployment version. i18n message keys required for execution, such as `t("message.x")`, are preserved.

### Current Workflow

```mermaid
flowchart LR
  A[Japanese specification] --> B[spec: English implementation instructions + message assets]
  B --> C[AI coding agent implements L1]
  C --> D[audit / gate precommit]
  D -->|violations| C
  D --> E[mirror: generate L2]
  E --> F[verify: V0–V6]
  F -->|fail| C
  F --> G[package: L3 + manifest + V7–V8]
```

1. Create a workspace with `cognatesync init --stack python-flask` (or `node-express`).
2. Write a Japanese specification and run `cognatesync spec --input docs/spec_ja.md` to generate the English implementation instructions and message assets.
3. Give `AGENTS.md` and `docs/instructions.en.md` to an AI coding agent and have it implement L1 in English.
4. Run `cognatesync rules`, `cognatesync audit`, and `cognatesync gate --stage precommit` to detect and fix rule violations.
5. Run `cognatesync mirror` to generate the Japanese mirror (L2).
6. Run `cognatesync verify` for V0–V6. If needed, review and approve translations in the web console.
7. Run `cognatesync package` to re-verify V0–V6 and, only if they pass, generate L3 and the manifest (V7–V8).

Changes follow the same path: Japanese change requests, modification of the English source, and regeneration and reinspection of the mirror and deployment version.

### Implemented Features

- **CLI**: `init` / `spec` / `rules` / `audit` / `gate` / `glossary` / `mirror` / `verify` / `package` / `report` / `status` / `serve` / `job` / `mcp`
- **Audit**: CS-A001 (hard-coded strings), CS-A002 (non-English comments), CS-A003 (unresolved keys), CS-A004 (invalid markers), CS-A005 (dynamic keys), CS-A006 (stale AGENTS.md), CS-A101 (unsupported syntax / inline scripts)
- **Translation and mirror**: OpenAI-compatible API (reference setup: PLaMo 3 Translate 31B MLX-4bit), glossary, message catalogs, translation ledger, overrides, and approved-catalog priority
- **Verification**: V0–V8 (pytest and optional real-browser Playwright checks)
- **Packaging**: L3 generation, manifest, provenance verification (V7–V8)
- **Local server**: REST API / OpenAPI, SQLite job queue, Japanese web management console (overview, jobs, translation units, assets, reports)
- **MCP server**: seven tools over stdio, returning English only to the agent
- **Reference stacks**: `python-flask` (Flask + Jinja2) and `node-express` (Express + Nunjucks + TypeScript)
- **Other**: Docker image, `spec --prune`, inline-code protection, testability guidance

### Validation Approach

| ID | Validation |
|---|---|
| V0 | Consistency of input and translation asset schemas, IDs, and references |
| V1 | Coverage of translation targets and absence of unresolved keys |
| V2 | Correspondence of placeholders and protected content |
| V3 | Consistency with the glossary |
| V4 | Equivalence of syntax structure, excluding translated nodes |
| V5 | Builds and tests for both the English source and Japanese mirror |
| V6 | Japanese GUI checks for primary screens and dynamic messages (optional real browser) |
| V7 | Builds, tests, and startup after annotation removal, with no unnecessary IDs remaining |
| V8 | Provenance and reproducibility of the source, assets, model, and configuration |

"100% multilingual support" means that coverage of the defined translation targets is 100% and the required automated inspections have passed. It does not guarantee the absence of mistranslation, natural Japanese, or complete specification compliance. Primary-screen display, back-translation of key requirements, and sampled comparisons of comments and other content will supplement automated checks. The scope of human review will also be recorded.

### Translation Targets and Protected Content

| Example Translation Targets | Content Excluded or Protected |
|---|---|
| Source-code comments | Identifiers such as variable, function, and class names |
| Docstrings | Configuration keys, environment variable names, and protocol values |
| UI text, buttons, confirmations, and error messages | SQL, regular expressions, and command strings |
| Text and designated attributes in supported templates | Paths, URLs, and package names |
| Message catalog messages | Code fragments, placeholders, and HTML tags |

Ambiguous strings use explicit markers such as `cognate:skip`, `cognate:translate`, and `cognate:id=cs_<ULID26>`. Unsupported syntax must not be silently skipped and reported as successful despite missing translations.

### Model Roles

CognateSync separates coding models from translation models.

- **Coding model**: Handles code generation, testing, correction, and compliance with rules in English.
- **Translation model**: Handles Japanese-English and English-Japanese translation of specifications and Japanese localization involving code understanding.

The translation engine is interchangeable through an OpenAI-compatible API. The reference setup is `pfnet/plamo-3-translate-31b-MLX-4bit`. Glossaries and translation memory supplement terminology consistency, approved translation reuse, and auditability.

### Quick Start

```sh
git clone <CognateSync repository> ~/src/CognateSync
cd ~/src/CognateSync
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"

# Create a project
mkdir ~/apps/my-app && cd ~/apps/my-app
git init
cognatesync init --stack python-flask --hooks
# Configure translation (endpoint / model / api_key_env) in .cognatesync/config.yaml
cognatesync rules

# Write a Japanese specification and generate English instructions
cognatesync spec --input docs/spec_ja.md

# The agent implements L1 following AGENTS.md and docs/instructions.en.md
cognatesync audit

# Localization and verification
export PLAMO_API_KEY=...
cognatesync mirror
cognatesync verify
cognatesync package

# Web management console (Japanese)
cognatesync serve    # http://127.0.0.1:8000
```

See the [usage guide](docs/plan/CognateSync利用ガイド_20261220.md) for details.

### Example: English and Japanese Poker Game

A walkthrough with screenshots: from a Japanese specification, implement in English, and finish with both an English and a Japanese poker game.

[![CognateSync English and Japanese poker game](docs/poker-example/poker-en.png)](docs/poker-example.md)

▶ [CognateSync: English and Japanese Poker Game](docs/poker-example.md)

### Experimental Results

- **M3 30 cases** (5 topics × 3 levels × 2 stacks): 30/30 final completion (100%), translation pipeline success 100%, false pass 0, no application-specific core modifications
- **Five realistic cases** (Othello, Sudoku, budget tracker, flashcard SRS, meal planner): 5/5 passed V0–V8 and 5/5 passed Playwright E2E (91 pytest tests)
- **P1/P2 improvements** (stricter audit, spec inline-code protection, testability, `spec --prune`): regression 35/35 passed
- **Poker game**: a detailed CognateSync specification and playable English/Japanese implementation, verified by V0–V8 and bilingual E2E

### Documents

| Document | Description |
|---|---|
| [Detailed Specification](docs/plan/CognateSync_Detailed_Specification_20261220.md) / [Japanese](docs/plan/CognateSync詳細仕様書_20261220.md) | Implementation-based specification (configuration, assets, extraction, audit, translation, mirror, V0–V8, CLI, server, MCP) |
| [Usage Guide](docs/plan/CognateSync_Usage_Guide_20261220.md) / [Japanese](docs/plan/CognateSync利用ガイド_20261220.md) | Setup on a Linux server, AI agent + MCP, web management console, verification and deployment |
| [Development Report](docs/plan/CognateSync_Development_Report_20261220.md) / [Japanese](docs/plan/CognateSync開発報告書_20261220.md) | Development history, implementation, experimental results, fixes, and future plans |
| [Proposal v0.4](docs/plan/CognateSync_Specification_Draft_20261220.md) / [Japanese](docs/plan/CognateSync仕様案_20261220.md) | Design specification |
| [Architecture Study](docs/plan/CognateSync_Architecture_Study_20261215.md) / [Japanese](docs/plan/CognateSyncアーキテクチャ検討_20261215.md) | Architecture study |
| [M0 Decisions](docs/plan/CognateSync_M0_Decisions_20261219.md) / [Japanese](docs/plan/CognateSync_M0決定_20261219.md) | Decisions on policies, terminology, and validation levels |
| [M1-C Results](docs/plan/CognateSync_M1-C_Results_20261220.md) / [Japanese](docs/plan/CognateSync_M1-C実験結果_20261220.md) / [M2 Results](docs/plan/CognateSync_M2_Results_20261220.md) / [Japanese](docs/plan/CognateSync_M2実装結果_20261220.md) | Milestone results |
| [M3 Execution Record](docs/m3/execution_record_en.md) / [Japanese](docs/m3/execution_record.md) / [M3 Summary](docs/m3/summary_en.md) / [Japanese](docs/m3/summary.md) | 30-case execution record and statistics |
| [Realistic Trial](docs/m3/realistic_e2e_report_en.md) / [Japanese](docs/m3/realistic_e2e_report.md) | Results of the five realistic cases |
| [Poker Implementation](docs/m3/poker_cognatesync_report_en.md) / [Japanese](docs/m3/poker_cognatesync_report.md) | Poker specification, implementation, and E2E |
| [P1/P2 Improvements](docs/m3/p1_p2_improvements_en.md) / [Japanese](docs/m3/p1_p2_improvements.md) | Audit and spec improvements and regression results |
| [Japanese Proposal v0.2](docs/plan/CognateSync企画書_20261213.md) / [English Proposal v0.2](docs/plan/CognateSync_Proposal_20261213.md) | Initial proposals (design-time documents) |

English documents are translations of the Japanese originals; the Japanese originals remain authoritative.

### Additional English Documentation

The following documents also have English translations. The Japanese originals remain in the repository.

| Document | Description |
|---|---|
| [M1 Implementation Plan](docs/plan/CognateSync_M1_Implementation_Plan_20261219.md) | M1 implementation plan (core + CLI skeleton, AGENTS.md generation, verification gate) |
| [Specification Draft 2026-12-19](docs/plan/CognateSync_Specification_Draft_20261219.md) | Specification draft v0.3 (M0 decisions reflected) |
| [Specification Draft 2026-12-14](docs/plan/CognateSync_Specification_Draft_20261214.md) | Specification draft v0.1 (working draft) |
| [Origin Story](docs/plan/CognateSync_Origin_Story.md) | Background on how the CognateSync project came about |
| [Proposal Draft](docs/plan/CognateSync_Proposal_Draft.md) | Initial proposal draft v0.1 |
| [M3 Procedure](docs/m3/procedure_en.md) | M3 trial procedure (pre-registered) |
| [Usage Guide (docs/guides copy)](docs/guides/CognateSync_Usage_Guide_20261220.md) | Copy of the usage guide in docs/guides |
| [Development Report (docs/reports copy)](docs/reports/CognateSync_Development_Report_20261220.md) | Copy of the development report in docs/reports |
| [PLaMo 3 Translate Guide](docs/materials/plamo-3-translate-macbook-en-guide.md) | Operating guide for PLaMo 3 Translate 31B MLX-4bit on MacBook |
| [HP ZBook Specification Report](docs/materials/HP-ZBook-15-G6-2_spec_report_en.md) | Hardware specification report for the build machine |

#### M3 Test Specifications

| Topic | English specifications |
|---|---|
| BBS | [Basic](docs/m3/specs/bbs-lv1-en.md) / [Standard](docs/m3/specs/bbs-lv2-en.md) / [Advanced](docs/m3/specs/bbs-lv3-en.md) |
| Inventory | [Basic](docs/m3/specs/inventory-lv1-en.md) / [Standard](docs/m3/specs/inventory-lv2-en.md) / [Advanced](docs/m3/specs/inventory-lv3-en.md) |
| Markdown memo | [Basic](docs/m3/specs/memo-lv1-en.md) / [Standard](docs/m3/specs/memo-lv2-en.md) / [Advanced](docs/m3/specs/memo-lv3-en.md) |
| Task management | [Basic](docs/m3/specs/todo-lv1-en.md) / [Standard](docs/m3/specs/todo-lv2-en.md) / [Advanced](docs/m3/specs/todo-lv3-en.md) |
| Weather | [Basic](docs/m3/specs/weather-lv1-en.md) / [Standard](docs/m3/specs/weather-lv2-en.md) / [Advanced](docs/m3/specs/weather-lv3-en.md) |
| Realistic apps | [Budget](docs/m3/specs/realistic/budget-en.md) / [Flashcards](docs/m3/specs/realistic/flashcards-en.md) / [Meal planner](docs/m3/specs/realistic/mealplanner-en.md) / [Othello](docs/m3/specs/realistic/othello-en.md) / [Poker](docs/m3/specs/realistic/poker-en.md) / [Sudoku](docs/m3/specs/realistic/sudoku-en.md) |
| Poker design documents | [Implementation progress](docs/m3/specs/poker/impl-progress-en.md) / [Design](docs/m3/specs/poker/poker-design-en.md) / [Implementation guide](docs/m3/specs/poker/poker-implementation-guide-en.md) |

### Repository Layout

```text
src/cognatesync_core/    # core (extraction, audit, translation, mirror, verify, package)
src/cognatesync_cli/     # CLI
src/cognatesync_server/  # REST API, jobs, web management console
src/cognatesync_mcp/     # MCP agent mode
tests/                   # unit and integration tests
experiments/             # evaluation, M3, realistic scripts
e2e/                     # Playwright E2E
docs/                    # specifications, guides, experimental results
m3_apps/                 # M3 L1 implementations (30 cases)
realistic_apps/          # realistic L1 implementations (6 apps)
Dockerfile / pyproject.toml
```

### Project Status and Contributions

The M1–M3 implementation and validation are complete, and the project is now at the publication and expansion decision stage. Next topics include Windows (Docker) reproduction, D5 human evaluation of translation quality, finalizing D12(R), additional poker-scale cases, integrating E2E into V6, and independent replication by a separate coding agent.

Project design proposals, use cases, validation-app ideas, and bug reports can be shared through [Issues](https://github.com/Fuchi-JPN/CognateSync/issues).

### License

The license has not yet been determined. MIT is a provisional candidate, subject to compatibility checks with the models, parsers, i18n libraries, and other components used.

**[Back to the top](#cognatesync) | [日本語](#日本語)**
