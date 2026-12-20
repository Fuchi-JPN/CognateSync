# CognateSync 仕様案

- **版**: v0.4(M2完了)
- **作成日**: 2026-12-14(初版)/ 2026-12-19(M0決定反映)/ 2026-12-20(M1完了・M2反映、M2残項目反映)
- **位置づけ**: 企画書 v0.2 とこれまでの検討を前提に、MVPで実装すべき機能・構成・契約を整理した仕様案。M0の決定事項と M1/M2 の実装結果を反映済み
- **正本**: [CognateSync企画書_20261213.md](./CognateSync企画書_20261213.md)
- **関連文書**:
  - [English Project Proposal](./CognateSync_Proposal_20261213.md)
  - [CognateSync企画に至った経緯](./CognateSync企画に至った経緯.md)
  - [PLaMo 3 Translate運用ガイド](../materials/plamo-3-translate-macbook-ja-en-guide.md)
  - [CognateSyncアーキテクチャ検討_20261215.md](./CognateSyncアーキテクチャ検討_20261215.md)
  - [CognateSync_M0決定_20261219.md](./CognateSync_M0決定_20261219.md)
  - [CognateSync_M1-C実験結果_20261220.md](./CognateSync_M1-C実験結果_20261220.md)
  - [CognateSync_M2実装結果_20261220.md](./CognateSync_M2実装結果_20261220.md)
- **状態**: M1完了(2026-12-20)。M2完了(2026-12-20: サーバー・ジョブ・MCP・Web(override/承認)・spec・Docker・Playwright V6)
- **反映箇所**: §3.3(ID形式)、§6(CLIのgate/serve/job)、§10.1(参考構成)、§10.4(TS実装メモ)、§12(翻訳エンジン評価結果)、§15.1(実行環境・ローカル完結)、§19(M3合格基準)、§20(ロードマップ)、§21(未決事項)
- **注意**: 本書に記載するコマンド名、APIパス、ファイル形式、ID例のうち設計案のものは、実装時に確定値へ置き換える

---

## 1. 本仕様の目的

本仕様は、CognateSyncのMVPを次の条件で構築するために必要な、共通用語、構成要素、処理契約、検査項目、権限境界を定義する。

1. **AIエージェントが開発するソースツリーを英語正本に限定する**
2. **日本語仕様・実装手順書から、ID付き対訳資産と英語版詳細実装手順書を生成する**
3. **静的リポジトリに対して翻訳・監査・再生成を行い、検査に合格した日本語デプロイ版を作る**
4. **CLI、常駐サーバー、Web管理画面、MCPサーバーを、同一の中核実装から提供する**
5. **翻訳エンジンを交換可能な契約にし、初期候補としてPLaMo 3 Translateを扱う**
6. **Linuxを初期検証基準とし、DockerコンテナでWindowsでの再現を確認する**

本仕様は、特定ツールへの依存を作らず、既存エージェント・CI・翻訳モデルの差し替えを許容する。

---

## 2. スコープ

### 2.1 対象

MVPで扱う範囲は次のとおり。

- **開発言語**: Python、Node.js。Node.js実装ではTypeScriptを採用できる
- **アプリ形態**: GUIを持つ小規模アプリ。Webアプリを基本とし、Electronは拡張候補
- **入力言語**: 日本語の仕様書、または日本語の仕様書と実装手順書
- **最終成果物**: 検査に合格した日本語デプロイ版リポジトリ
- **翻訳対象**: コメント、docstring、UI文言、明示的に指定したログ・エラーメッセージ、指定文書
- **翻訳方向**: 日本語→英語、英語→日本語
- **評価規模**: 初回本試験は30件を目標とし、数十件の多様な仕様書を連続処理できること

### 2.2 対象外

MVPでは次を実装しない。

- 変数名、関数名、クラス名などの識別子翻訳
- 対象外フレームワーク・構文の黙認
- 翻訳品質100%の自動保証
- 大規模業務アプリ向けスケーリング
- ライブ翻訳プロキシとしてのKakehashi互換機能
- 特定コーディングエージェントへの深いネイティブ統合
- モデル重みの配布またはリポジトリへの同梱
- React等の複雑なUI構文への初回対応

### 2.3 用語の規約

本書では次の語を使う。

| 語 | 意味 |
|---|---|
| MUST | 必須。実装がこれを満たさない場合はMVPの合格対象にしない |
| SHOULD | 強く推奨。満たさない場合は理由を仕様または実験記録に残す |
| MAY | 任意 |
| エージェント | 英語正本を開発するAIコーディングエージェント |
| 運用者 | CognateSyncのCLI・Web管理画面を操作する人 |
| 参考構成 | 対応を約束する言語・フレームワーク・テスト構成の組合せ |

---

## 3. 主要な概念と制約

### 3.1 三層の成果物

| 層 | 論理名 | 性質 |
|---|---|---|
| L1 | 英語正本リポジトリ | エージェントが開発・テスト・修正を行う唯一の正本 |
| L2 | 日本語監査用ミラー | L1から生成され、翻訳管理IDの参照を保持する検査用成果物 |
| L3 | 日本語デプロイ版 | L2から実行に不要な翻訳管理注記を除去した配布用成果物 |

制約:

- L2とL3はMUST生成物として扱う。運用者も直接編集して翻訳を反映してはならない
- L3の生成は、L2がV1〜V6に合格した後でなければならない
- L3で除去するのは、翻訳管理注記と実行に不要なsidecarのみである
- `t("message.x")`など、実行時に必要なi18nメッセージキーは削除してはならない

### 3.2 対訳資産

「対訳辞書」は次の要素を統合した論理資産として扱う。

| 資産 | 目的 |
|---|---|
| 用語集 | 固有名詞・業務用語・識別子用語の統一 |
| メッセージカタログ | UI文言・エラー・確認メッセージのキー管理 |
| 翻訳メモリ | 確定済み原文・訳文ペアの再利用 |
| override | 人手確定訳の優先適用 |
| 翻訳ユニット台帳 | L1内の翻訳対象ノードとIDの対応管理 |
| 来歴情報 | 正本コミット、資産ハッシュ、モデル版、生成設定の記録 |

物理形式は複数ファイルでよいが、論理的には一貫した資産集合として管理する。

### 3.3 ID設計

CognateSyncは次のIDを区別する。

| ID | 保持者 | 目的 | L3での扱い |
|---|---|---|---|
| Project ID | 全資産 | プロジェクト全体の一意識別 | 管理資産のみ |
| Term ID | 用語集 | 用語レコードの一意化 | 管理資産のみ |
| Message Key | メッセージカタログ・ソース | 実行時の文言解決 | 保持 |
| Translation Unit ID | 台帳・注記 | 翻訳対象ノードの追跡 | 注記は除去 |
| Job ID | 常駐サーバー | 翻訳・監査・生成処理の実行履歴 | 管理資産のみ |
| Manifest ID | 成果物 | 生成物と来歴の紐付け | 必要に応じて保持 |

IDは次を満たすMUSTがある。

- スコープ内で安定した一意性を持つ
- 行番号のみから導出しない
- 既存IDの意味を維持したまま再利用する
- 内容類似度だけでの再対応付けを許可しない

ID形式はM0で確定した(2026-12-19)。生成IDは `prefix_` + ULID 26文字(Crockford Base32、大文字)とし、Message Key のみ意味的ドットキーとする。

| ID | 形式 | 例 |
|---|---|---|
| Project ID | `proj_<ULID26>` | `proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |
| Term ID | `term_<ULID26>` | `term_01JQ8Z6K7M9N2P3Q4R5S6T7V8X` |
| Message Key | `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$` | `item.validation.required` |
| Translation Unit ID | `cs_<ULID26>` | `cs_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |
| Job ID | `job_<ULID26>` | `job_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |
| Manifest ID | `man_<ULID26>` | `man_01JQ8Z6K7M9N2P3Q4R5S6T7V8W` |

- 削除したユニットのIDは台帳に `deleted` として残し、新しいノードへ再利用しない
- 人間向けの表示名は `name` / `slug` として別フィールドに持つ(付録Aの `proj_example` / `term_inventory` は設計例であり、確定形式ではない)

### 3.4 翻訳ユニット

翻訳ユニットは、翻訳・検査・再対応付けの最小単位である。

| 種別 | 例 |
|---|---|
| `term` | 「在庫」「発注」 |
| `message` | 確認メッセージ、エラーメッセージ |
| `comment` | ソースコード内コメント |
| `docstring` | Python docstring等 |
| `document` | README・保守文書の段落や文 |
| `template-text` | HTMLテンプレートのテキストノード |
| `template-attribute` | `placeholder`、`title`、`aria-label`等 |
| `log-message` | 利用者向けと明示されたログ |

各ユニットは少なくとも次を保持する。

- 永続Translation Unit ID
- L1リポジトリ相対パス
- 種別
- メッセージキーまたは構文位置
- 原文テキストのハッシュ
- 必要に応じた周辺構造ハッシュ
- 対応する対訳レコードID
- 状態: `new` / `translated` / `approved` / `changed` / `review-required` / `deleted`

### 3.5 再対応付け

コード修正後、翻訳ユニットは次の順序で対応付ける。

1. 明示的なTranslation Unit ID注記の一致
2. Message Keyの一致
3. ファイルパスと構造パスによる一意な一致
4. 原文テキストと周辺構造による一意な一致
5. 一意に決まらない場合は`review-required`にし、自動適用しない

内容類似度のみで別ノードへ訳文を転記してはならない。

---

## 4. 全体アーキテクチャ

### 4.1 構成方針

CognateSyncは「CLI・Web・MCPの3製品」ではなく、**1つの中核と複数のアダプター**として構成する。

```mermaid
flowchart TD
  OP[運用者] --> CLI[CLI]
  OP --> WEB[Web管理画面]
  AG[AIコーディングエージェント] --> MCP[MCPサーバー]

  CLI --> SRV[常駐サーバー / API]
  WEB --> SRV
  MCP --> SRV

  SRV --> CORE[cognatesync-core]

  CORE --> AST[言語・テンプレート解析]
  CORE --> ASSET[対訳資産管理]
  CORE --> TR[翻訳エンジンアダプター]
  CORE --> GEN[ミラー・デプロイ生成]
  CORE --> VAL[監査・検証]
  CORE --> JOB[ジョブ管理]
  CORE --> LOG[来歴・レポート]
```

### 4.2 中核の役割

#### cognatesync-core

MUST:

- 仕様・手順書の解析と資産初期化
- 翻訳ユニット抽出、ID付与、再対応付け
- 翻訳エンジンアダプターの呼び出しと検査
- L2ミラー生成
- V0〜V8検証
- L3デプロイ版生成
- manifestとレポート生成
- ジョブの状態遷移管理

MUST NOT:

- UIに依存した処理を含む
- CLIやMCP固有の判断を混入させる
- 同一処理を各アダプターへ複製させる

#### CLI

CLIは全機能にアクセスできる第一級インターフェースとする。

MUST:

- coreの全主要処理を実行できる
- CIから非対話実行できる
- 終了コードで成功・失敗・未対応・要確認を区別できる
- 常駐サーバーが停止している場合でも、単発実行モードで基本処理を完了できる

#### 常駐サーバー

常駐サーバーはWeb管理画面とMCPの共通基盤とする。

MUST:

- ジョブの投入・進捗・結果を管理できる
- 対訳資産・ミラー・デプロイ版の状態を保持できる
- 翻訳エンジンアダプターへの接続を集約できる
- 複数クライアントからの同時操作に対して整合性を保つ
- 機密値を設定ファイルやレスポンスへ露出しない

SHOULD:

- 処理の並列度を制御できる
- 処理履歴とレポートを永続化できる
- 停止・再開・障害復旧手順を持つ

MAY:

- 翻訳モデルのローカル起動・停止を管理する
- ファイル監視で継続監査を行う

#### Web管理画面

Web管理画面は運用者向けGUIとする。

MUST:

- 常駐サーバーのAPIを呼び出す
- 日本語の仕様書・対訳資産・監査結果・進捗を表示できる
- 翻訳の確認・override登録・再生成指示を行える

MUST NOT:

- 独自に翻訳処理を実装する
- エージェント向け資産を直接露出する
- 監査を無効化してL3を生成できる

#### MCPサーバー

MCPサーバーはAIエージェント用の補助窓口とする。

MUST:

- `agent`モードと`operator`モードを分ける
- `agent`モードでは最小限の英語側情報と検査処理のみ公開する
- 違反を英語で返す
- 監査に不合格な変更を検出した場合、その旨を明示的に返す

MUST NOT:

- 日本語ミラーやデプロイ版の全文をエージェントへ返す
- APIキー、内部パス、運用者向け対訳資産を露出する
- 監査や検証を無効化する

MCPは強制機構ではなく、CLI・CI・リポジトリ構造による保証を補助する。

---

## 5. 権限と公開範囲

### 5.1 ロール

| ロール | 用途 | 主な操作 |
|---|---|---|
| `operator` | 運用者 | 仕様投入、資産修正、翻訳実行、監査、再生成、パッケージ化 |
| `agent` | AIコーディングエージェント | 英語計画の参照、用語照会、分類確認、違反報告 |
| `ci` | 自動検証 | 監査、検証、レポート生成、差し戻し |
| `admin` | 保守 | 設定変更、ジョブ停止、モデル設定管理 |

初期実装では`operator`、`agent`、`ci`の区別をMUSTとし、`admin`は任意とする。

### 5.2 エージェントへ見せてよい情報

エージェントへ渡してよいのは原則として次のみである。

- 英語正本
- 英語版詳細実装手順書
- 英語のコーディング規約
- 識別子命名に必要な英語側用語
- 英語で整形された違反レポート
- 翻訳可否の判定結果

### 5.3 エージェントへ見せてはならない情報

- L2ミラーの全文
- L3デプロイ版の全文
- 日本語の翻訳メモリ全文
- override全文
- 翻訳モデルのAPIキー
- 監査レポートの内部経路や機密情報
- 他のユーザー・他プロジェクトの資産

### 5.4 MCPエージェントモードの許可

| 許可 | 内容 |
|---|---|
| `session_start` | 現在の英語計画・許可パス・規約を返す |
| `lookup_term` | 英語用語・識別子案を返す |
| `classify_string` | 翻訳対象・skip・要確認を判定する |
| `register_ui_string` | 新規UI文言をメッセージカタログへ登録依頼する |
| `audit_working_tree` | L1の違反を検査する |
| `precommit_check` | コミット前の最小検査を実行する |
| `report_violations` | 英語の違反一覧を返す |

### 5.5 MCPエージェントモードの禁止

| 禁止 | 理由 |
|---|---|
| `mirror`実行 | ミラー生成は運用者・CIの責務 |
| `package`実行 | L3生成は検査合格後に行う |
| 日本語資産の全文取得 | P4違反とコンテキスト汚染 |
| override直接編集 | 人手確定訳の破壊防止 |
| 監査スキップ | P7違反 |
| APIキー取得 | 機密流出防止 |

---

## 6. CLI仕様案

コマンド名は確定ではない。MVPで提供すべき機能は次のとおり。

| コマンド | 目的 | 備考 |
|---|---|---|
| `cognatesync init` | 管理資産と設定の初期化 | 参考構成、言語、翻訳エンジン設定を登録 |
| `cognatesync spec` | 日本語仕様から英語詳細実装手順書を生成 | 対訳資産も同時に更新 |
| `cognatesync glossary` | 用語・メッセージ・資産の抽出・追加・確認 | サブコマンド型でもよい |
| `cognatesync rules` | エージェント用英語規約を生成 | AGENTS.md等への貼付用 |
| `cognatesync audit` | L1の規約違反・翻訳ユニット・未対応構文を監査 | `--json`対応 |
| `cognatesync gate` | ローカル検証ゲート(audit→mirror→verify) | 外部CI不要。終了コードで合否 |
| `cognatesync mirror` | 指定言語のL2ミラーを生成 | V0-V6前段の抽出と翻訳を含む |
| `cognatesync verify` | V0〜V8を実行 | `--suite predeploy`等の選択を許容 |
| `cognatesync package` | L3デプロイ版を生成 | L2合格後のみ成功 |
| `cognatesync report` | 監査・検証・処理履歴を出力 | 人向けと機械向けを出力 |
| `cognatesync status` | 資産・ジョブ・成果物の同期状況表示 | |
| `cognatesync serve` | 常駐サーバーを起動 | Web/MCP/APIの入口 |
| `cognatesync job` | ジョブ一覧・状態・ログ表示 | 常駐サーバー利用時 |

**実装状況(2026-12-20)**: `init` / `spec` / `rules` / `glossary` / `audit` / `gate` / `mirror` / `verify` / `package` / `report` / `status` / `serve` / `job` を実装済み。MCP は `cognatesync mcp`(stdio、agent mode 7ツール)で提供する。Docker イメージ(Dockerfile)と Playwright による V6 ブラウザ検査(任意設定)も追加済み。

### 6.1 終了コード

CLIは次を区別するMUSTがある。

| コード | 意味 |
|---|---|
| `0` | 成功 |
| `1` | 一般失敗 |
| `2` | 入力・設定不正 |
| `3` | 未対応構文または参考構成外 |
| `4` | 監査違反 |
| `5` | 検証不合格 |
| `6` | 翻訳エンジン障害 |
| `7` | ジョブ制御エラー |

### 6.2 出力契約

- 人向け出力は進捗と失敗原因を明示する
- 機械可読出力は安定したJSONスキーマに従う
- エラーには失敗コード、対象ファイル、翻訳ユニットID、推奨修正を含める
- 機密値をログへ出力してはならない

---

## 7. 常駐サーバーAPI案

APIパスは確定ではないが、MVPで必要な機能群は次のとおり。

### 7.1 リソース

| リソース | 説明 |
|---|---|
| Project | 1つの開発対象 |
| Job | 翻訳・監査・生成などの非同期処理 |
| AssetSet | 対訳資産集合 |
| TranslationUnit | 翻訳対象ノード |
| AuditReport | 監査結果 |
| VerificationReport | V0〜V8の結果 |
| Artifact | L1・L2・L3の成果物 |
| Manifest | 来歴情報 |

### 7.2 操作群

| 機能 | 目的 |
|---|---|
| プロジェクト登録・初期化 | 参考構成と入力資料を登録 |
| 仕様翻訳ジョブ | 日本語仕様から英語計画と資産を作成 |
| 監査ジョブ | L1走査と違反検出 |
| 翻訳ジョブ | 翻訳ユニット単位またはバッチ処理 |
| 再対応付けジョブ | 修正後のIDマッピング更新 |
| ミラー生成ジョブ | L2作成 |
| 検証ジョブ | V0〜V8実行 |
| パッケージジョブ | L3作成 |
| レポート取得 | 監査・検証・処理履歴 |
| 設定参照 | ロール許可内の設定閲覧 |

### 7.3 ジョブ状態

```text
queued -> running -> succeeded
                  -> failed
                  -> unsupported
                  -> review-required
                  -> canceled
```

制約:

- `failed`と`unsupported`を区別するMUSTがある
- `review-required`の成果物をL3として自動承認してはならない
- 同一ジョブはべき等IDを持ち、重複投入を制御できること
- 翻訳APIの順序制御はアダプター設定に従う

### 7.4 進捗レポート

進捗は少なくとも次を含む。

- Job ID
- 現在の段階
- 対象ユニット数
- 完了ユニット数
- 失敗ユニット数
- 監査ラウンド番号
- 直近の失敗原因
- 開始・終了時刻
- 再現に必要な設定ハッシュ

---

## 8. Web管理画面仕様案

Web管理画面は、次の画面群を持つ。

| 画面 | 目的 |
|---|---|
| プロジェクト一覧 | 状態・最終監査・成果物の確認 |
| 仕様投入 | 日本語仕様・手順書・用語指定・受入条件の登録 |
| 対訳資産管理 | 用語・メッセージ・翻訳メモリ・overrideの確認と修正 |
| 翻訳ユニット一覧 | 状態、翻訳対象、原文・訳文、ID、監査履歴 |
| 監査レポート | V0〜V8結果、失敗分類、差し戻し先 |
| ジョブ一覧 | 進捗、開始・終了、再現手順、モデル設定 |
| 成果物管理 | L1・L2・L3の関係、manifest、検査結果 |
| 設定 | 参考構成、翻訳エンジン、検査閾値、ロール |

表示上の制約:

- エージェントモードの資産と混在させない
- 機密値はマスク表示する
- 監査不合格のL3を「配布可能」と表示しない
- 人手確認済み範囲と未確認範囲を区別する

---

## 9. MCPサーバー仕様案

### 9.1 モード

| モード | 接続元 | 目的 |
|---|---|---|
| `agent` | コーディングエージェント | 実装補助と違反検査 |
| `operator` | 運用者ツール | 資産修正やジョブ操作 |

初期MVPでは`agent`モードの実装を必須とし、`operator`モードは任意とする。

### 9.2 agentモードの公開ツール

| ツール | 入力 | 出力 |
|---|---|---|
| `session_start` | project ID | 英語規約、計画参照、許可パス、制約 |
| `lookup_term` | 用語、文脈 | 英語用語、識別子案、禁止訳 |
| `classify_string` | 文字列、位置、種別候補 | `translate` / `skip` / `review-required` |
| `register_ui_string` | 文字列、用途、提案キー | 登録結果、Message Key |
| `audit_working_tree` | 対象範囲 | 違反一覧、失敗コード、修正方針 |
| `precommit_check` | 変更ファイル群 | 合否、検査ID、英語メッセージ |
| `report_violations` | 対象ID | 英語の詳細な修正案 |

### 9.3 応答規約

- 応答は原則英語とする
- 日本語の原文・訳文をそのまま返さない
- 機密パス・APIキーを含めない
- 未対応構文は「実装を続けてよい」ではなく「要対応」と返す
- 監査結果には監査ラウンドと検証IDを含める

### 9.4 強制手段との関係

MCPは補助である。次を保証しない。

- エージェントが必ず呼び出すこと
- 応答を必ず遵守すること
- 作業ツリー外のファイルへのアクセスを防ぐこと

強制は、リポジトリ分離、pre-commit、CI、CognateSync CLIによるV1〜V8で行う。

---

## 10. 参考構成と解析対象

### 10.1 初期参考構成(M0確定)

M0(2026-12-19)で次の2構成を初期参考構成とし、ElectronはMVPの必須構成に含めない(M4で再評価)。

| 系統 | 確定構成 | 主な解析対象 |
|---|---|---|
| Python Web | Python 3.12 + Flask 3 + Jinja2 3 + pytest 8 / i18n: 薄い `t(key)` + `locales/{lang}.json` / 永続化: SQLite(stdlib) | Pythonコメント、docstring、文字列、Jinja2テンプレート |
| Node.js Web | Node.js 26.x Active LTS + TypeScript 7.x(strict) + Express 5 + Nunjucks 3 + node:test + tsc / i18n: 薄い `t(key)` + `locales/{lang}.json` / 永続化: SQLite(`node:sqlite`) | コメント、文字列、Nunjucksテンプレート、UI属性 |

- 対象外: React/Next.js等のフロントエンドフレームワーク、バンドラー必須の構成、Electron(MVP)
- GUI検査ツールは Playwright を第一候補とし、D8 として M1〜M2 に確定する
- 対応範囲は言語名だけでは決めない。**解析器、置換器、検査器が揃った参考構成単位**で対応する。
- M1-C 実装メモ: TypeScript は M1-C 時点の最新安定 **7.1.2** を採用(TS7 で `moduleResolution=node10` が廃止されたため `nodenext` + `commonjs` を使用)

### 10.2 解析契約

各言語アダプターは次を提供するMUSTがある。

- 構文解析と構造抽出
- コメント・docstringの抽出
- 文字列リテラルの抽出と分類
- テンプレートのテキスト・属性抽出
- 置換後の再構築
- 構文破壊検出用の差分情報
- 未対応構文の明示的報告

### 10.3 Pythonの制約

- Python ASTはdocstringと式を扱えるが、コメントは`tokenize`等で別途抽出する
- コメント位置、改行、インデントを保持する
- 行継続、複数行文字列、型ヒント、f-stringの式部を破壊しない
- docstring翻訳が`__doc__`や文字列比較テストへ影響しないか検査する

### 10.4 Node.js / TypeScriptの制約

- コメントはparser trivia等で抽出する
- 文字列リテラルを一律翻訳しない
- JSX等を採用する場合、テキスト・属性・式を区別する
- Unicodeエスケープ、テンプレートリテラル内式を保護する
- クライアント側とサーバー側のメッセージカタログを整合させる

M1-C の実装メモ: TS/JS アダプターは外部パーサーを持たない字句スキャナー(コメント/JSDoc/文字列/テンプレートリテラルを引用符対応で走査)である。構造パスはファイル内序数(`comment/0` 等)、V4 はコメント除去後のコード一致で判定する。正規表現リテラルや複雑なテンプレート式のネストには限界があり、M2 以降で tree-sitter 等への置換を検討する(詳細は M1-C 実験結果 §6)。

### 10.5 GUIテンプレートの制約

少なくとも次を検査対象にする。

- テキストノード
- `title`
- `placeholder`
- `alt`
- `aria-label`
- フォームラベル
- ボタン・メニュー・ダイアログ
- 条件表示されるエラー文言

未対応のテンプレート記法は黙って素通ししてはならない。

---

## 11. 仕様・手順書処理

### 11.1 入力

利用者は次を投入できる。

- 日本語仕様書
- 日本語実装手順書
- 用語指定
- 必須画面・遷移
- 受入条件
- 翻訳しない固有名詞
- 対象アプリ形態

### 11.2 処理段階

1. 入力文書の解析
2. 用語・画面名・メッセージ・状態・操作の抽出
3. IDの割り当て
4. 用語集とメッセージカタログの初期化
5. 英語版詳細実装手順書の生成
6. 未登録日本語表現の資産追加
7. 逆翻訳または主要要件の意味確認
8. 利用者確認が必要な項目の提示
9. 計画と資産の確定

### 11.3 英語版詳細実装手順書

英語版詳細実装手順書は少なくとも次を含むMUSTがある。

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

### 11.4 未登録表現の扱い

手順書生成時に出現した新しい日本語文字列は、未登録のままにしてはならない。

- IDを割り当てる
- 対訳資産へ追加する
- 既存用語との衝突を確認する
- 逆翻訳で重要要件の意味損失を確認する
- 自動確定してはならない項目は`review-required`にする

---

## 12. 翻訳エンジン仕様

### 12.1 アダプター契約

翻訳エンジンは、リポジトリ全体ではなく翻訳ユニット単位で呼び出す。

アダプターは次を受け取るMUSTがある。

- Translation Unit ID
- 原文
- 種別
- 対象言語
- 保護対象リスト
- 必須用語リスト
- 必要最小限の文脈
- 返却構造の指定

アダプターは次を返すMUSTがある。

- 対応するTranslation Unit ID
- 訳文
- 使用したモデル・設定
- 正常終了・打ち切り・失敗の状態

### 12.2 翻訳後の検査

coreは訳文をソースへ戻す前に次を検査する。

- IDの一致
- 対象ユニット数の一致
- プレースホルダの一致
- 保護対象の一致
- 禁止文字・余計な説明文の混入有無
- 用語集との整合
- `finish_reason`または相当する完了状態

検査に不合格な訳文をL2へ適用してはならない。

### 12.3 初期候補モデル

PLaMo 3 Translateを初期評価候補とする。

- `pfnet/plamo-3-translate-31b-MLX-4bit`

このモデルの運用制約として、次を踏まえる。

- 翻訳専用であり、チャット・指示追従・コード生成には使えない
- `system`ロールは使えない
- 翻訳方向は`target_lang`で指定する
- 言語コードは小文字で、`en-US`等のリージョン副タグは使えない
- `glossary`はリスト形式で渡す
- `context`を渡すと訳語が安定する
- `temperature`は`0`を既定とする
- `stop`はモデル固有の特殊トークンを指定する
- 生成速度は概ね9.5〜9.9 tok/sであり、並列数を上げても総スループットはほぼ固定である
- 実用入力上限は約16,000トークン。安全側の分割目安は約12,000トークン
- 長文入力ではprefill throttlingが発生する可能性がある
- `max_tokens`不足で訳文が切れることがあるため、完了状態を必ず検査する
- Apple MLX向けモデルであり、Linux/Windowsコンテナへ重みを同梱して実行する用途には使えない

翻訳エンジンの評価基準は M0 決定文書 §5 に確定した(評価セット80ユニット、契約検査100%、用語集遵守率95%以上、人間評価平均4.0以上、再現性95%以上、連続実行失敗率1%以下、スループット記録)。M1-C の実測(2026-12-20、PLaMo 3 Translate): 契約検査 80/80(100%)、用語集遵守率 79/80(98.75%)、再現性 10/10(100%)、連続実行 100回で失敗0、平均 1.892秒/リクエスト。人間サンプル評価(20件)は保留で、サンプルは `experiments/plamo_eval_human_review.md` に生成済み。採用判定(D5)は**暫定採用(条件付き)**。

### 12.4 モデル非依存の要件

初期候補に固定せず、翻訳エンジンは次を満たすモデル・サービスへ差し替え可能にする。

- 構造化された入出力
- プレースホルダとコード片の保護
- 用語集・overrideの遵守
- 温度や再現性設定の制御
- レート制御と順序制御
- 来歴記録
- 失敗時の明示的エラー

### 12.5 キャッシュと再現性

- 原文、言語、種別、用語、モデル、設定が同一の場合、キャッシュを利用できる
- 確定済み翻訳メモリを優先する
- overrideが存在する場合は必ず優先する
- キャッシュヒット・ミスを来歴に記録する
- モデル名、バージョン、設定ハッシュ、プロンプト版をmanifestへ記録する

### 12.6 文体と用語

- 日本語翻訳では`form`の指定を許容する
- やさしい日本語は別言語扱いではなく、日本語の変種として管理する
- 用語集とoverrideはモデル生成訳より優先する
- 同一プロジェクト内で訳語が揺れている場合、V3で不合格にする

---

## 13. 検証仕様

### 13.1 検証項目

| ID | 名称 | 内容 |
|---|---|---|
| V0 | 資産整合性 | スキーマ、ID、参照、重複、欠落の検査 |
| V1 | 翻訳網羅性 | 翻訳対象の未翻訳・未解決キーが0件であること |
| V2 | プレースホルダ保護 | プレースホルダ、保護コード片、タグの一致 |
| V3 | 用語一致 | 用語集・overrideと一致し、禁止訳を含まないこと |
| V4 | 構造等価性 | 翻訳対象ノードを除いた構文構造の一致 |
| V5 | ビルド・テスト | L1とL2のビルド・テスト成功 |
| V6 | 日本語GUI | 主要画面と動的メッセージの日本語表示確認 |
| V7 | デプロイ整合性 | L3生成後のビルド・テスト・起動・不要ID不存在確認 |
| V8 | 来歴と再現性 | 正本、資産、モデル、設定、再生成手順の記録 |

### 13.2 V1の定義

V1は次を満たすこと。

- 抽出済み翻訳ユニットのうち未翻訳が0件
- メッセージキーの未解決が0件
- 参考構成外の未知ノードが0件
- `review-required`が残っていないこと

### 13.3 V4の実装定義

V4は、翻訳対象ノードを正本の原文へ戻した場合の構文構造が一致することを検査する。ファイルごとの比較結果には、少なくとも次を含める。

- ファイルパス
- 使用した解析器
- 差異の種類
- 対象ノードID
- 修復可能かどうか

### 13.4 V6の実装定義

V6では、仕様書に定義された主要画面・主要操作に対し、次を確認する。

- 日本語文言の表示
- 動的メッセージの翻訳
- 確認・エラー文言の翻訳
- 致命的なレイアウト崩壊の不在
- 残存する英語UI文言の不在

完全なアクセシビリティ検査や翻訳品質評価は含まない。

### 13.5 V7の実装定義

V7はL3に対して実行する。

- 翻訳管理注記の除去
- 実行時メッセージキーの保持
- ビルド成功
- テスト成功
- 起動確認
- 不要ID注記の不在
- manifestとの対応確認

### 13.6 「多言語対応100%」の定義

本システムにおける「多言語対応100%」は次に限定する。

> 定義済み翻訳対象のカバレッジが100%であり、要求した検証項目に合格していること。

次を保証しない。

- 誤訳の不在
- 自然な日本語
- 仕様との完全一致
- 全操作経路のテスト済み
- アクセシビリティ完全対応

---

## 14. 失敗コードと差し戻し

### 14.1 失敗コード

| コード | 意味 |
|---|---|
| F0 | コーディングモデルが仕様どおりの英語アプリを作れない |
| F1 | L1がi18n等の規約を遵守できない |
| F2 | 抽出・テンプレート・構文が未対応 |
| F3 | 翻訳漏れ、プレースホルダ異常、用語異常 |
| F4 | 日本語化による構文破壊・テスト失敗 |
| F5 | IDの衝突・消失・誤対応 |
| F6 | 日本語GUIの未翻訳・表示不良・機能差異 |
| F7 | L3生成後の破壊 |
| F8 | モデル接続・リソース・ツール等の基盤障害 |
| F9 | 日本語訳の品質が実用基準を満たさない |

### 14.2 修復順序

1. ツールで検出・拒否できるかを確認する
2. L1側の問題ならL1を修正する
3. 対訳資産の問題なら辞書・overrideを修正する
4. 解析器未対応なら対象を縮小するか正式に対応実装する
5. 翻訳モデル能力不足なら別モデルを評価する
6. L2・L3の直接編集で場当たり的に解消しない

---

## 15. 実行環境と配布

### 15.1 初期基準環境

初期開発・検証の基準はLinuxとする。基準環境は次のとおり。

- Ubuntu 24.04
- Python 3.12
- Node.js 26.x Active LTS
- Docker
- OpenAI互換翻訳API
- ローカルまたは信頼したネットワーク内の翻訳モデルサービス

**実行基盤は完全ローカル完結とする(D19、2026-12-19決定)。** 実行に必須の外部SaaS・課金契約はゼロとし、Git・検証ゲート・常駐サーバー・Web・MCP・翻訳(ローカルLLM)をすべてローカル(必要ならLAN内)で動かす。クラウドLLM APIのみ、設定で任意選択できる。GitHub Actions等の外部CIは任意の追加手段とし、動作要件にしない。

M2 実装メモ(2026-12-20): 常駐サーバーは FastAPI + uvicorn の REST(OpenAPI自動生成)、ジョブは `.cognatesync/jobs.db`(SQLite、WAL)の単一ワーカー。MCP は stdio(`cognatesync mcp`、agent mode 7ツール)。Web 管理画面はサーバー側レンダリング(Jinja2)の最小版。

GPUは前提にしない。GPU利用はドライバ・ライブラリ・VRAM・推論基盤を確認した上で判断する。

### 15.2 Dockerの方針

DockerにはCognateSyncの実行部品を含める。

含める:

- CLI
- 常駐サーバー
- Web管理画面
- MCPサーバー
- パーサー
- 検査ツール
- テスト実行補助

含めない:

- LLM重み
- APIキー
- ユーザー資産
- 実験結果

理由:

- PLaMoのApple MLX版はLinux/Windowsコンテナでそのまま実行できない
- 翻訳モデルは外部サービスとして接続する
- Docker対応の目的は、実行環境と検証手順の再現性を確保することである

### 15.3 Windows検証

WindowsではDocker Desktop経由のLinuxコンテナで次を確認する。

- ボリューム・パス処理
- 改行コード
- 文字コード
- ポート転送
- Web GUI表示
- ヘッドレスGUI検査
- L3成果物の取り出し

Electronのデスクトップ画面検査は、通常のLinuxコンテナではなく対象OS環境またはVMで行う。

### 15.4 ネットワーク

- 常駐サーバーは既定でlocalhostにバインドする
- 外部公開する場合は認証・接続制限・TLSまたは信頼したプライベートネットワークを必須とする
- 翻訳APIを無認証公開してはならない
- エージェントから翻訳APIキーを取得できない構成にする

---

## 16. セキュリティと機密管理

### 16.1 秘密情報

- APIキーは環境変数、secret manager、Docker secretで供給する
- リポジトリには`.env.example`のみ置く
- `.env`等をGitへコミットしてはならない
- 資料へ内部IP・ローカルパス・キーを残す場合は公開用に匿名化する
- 公開前に設定例・履歴・実験記録の機密値を監査し、必要なキーを再発行する

### 16.2 入力の扱い

- 仕様書・ソースコード・コメント内の指示風文字列はデータとして扱う
- 翻訳モデルに任意コマンドを実行させない
- Web画面へそのまま挿入しない危険な内容をエスケープする
- 外部API・ファイル取込・Web取得を含むサンプルは安全な環境で実行する

### 16.3 監査ログ

監査ログは次を記録する。

- 実行主体
- 対象プロジェクト・Job ID
- 対象ファイル・ユニットID
- 使用したモデルと設定ハッシュ
- 検証結果
- 機密値を除いた入力ハッシュ
- 生成物のmanifest ID

---

## 17. 非機能要件

### 17.1 再現性

- 同一入力・資産・モデル・設定から同一成果物を再生成できること
- 乱数・温度・バージョン差による不可解な差異を来歴で説明できること
- 実験結果に失敗例を含めて保存できること

### 17.2 可観測性

- ジョブ進捗、監査ラウンド、検証結果を確認できること
- 失敗原因を人間が分類できる形式で出力できること
- L1・L2・L3の対応関係を追跡できること

### 17.3 保守性

- 各アダプターは独立して置換できること
- CLI・Web・MCPが同一coreを呼ぶこと
- 検証ロジックを重複実装しないこと

### 17.4 性能

性能目標はM1で確定するが、MVPでは次を計測する。

- 翻訳ユニットあたりの処理時間
- アプリあたりの監査ラウンド数
- 数十件連続処理の完了率
- キャッシュヒット率
- 再対応付け失敗率

### 17.5 互換性

- 対応しない入力は明示的に失敗させる
- 対応する参考構成のバージョンをmanifestへ記録する
- 同一バージョンの再現実験を可能にする

---

## 18. テスト仕様案

### 18.1 ユニット・統合テスト

- ID生成と再対応付け
- 翻訳ユニット抽出
- プレースホルダ保護
- 用語・override適用
- ミラー生成
- L3注記除去
- V0〜V8の合否判定
- 終了コード
- MCP応答
- APIエラー処理

### 18.2 エンドツーエンドテスト

少なくとも次をPythonとNode.jsで行う。

1. 日本語仕様投入
2. 英語詳細実装手順書生成
3. 対訳資産初期化
4. エージェントによる英語実装
5. L1監査
6. 翻訳とL2生成
7. V0〜V6実行
8. L3生成
9. V7〜V8実行
10. 成果物報告

### 18.3 修正テスト

次を少なくとも1件実施する。

- 既存文言の変更
- 新規画面・新規メッセージの追加
- ファイル移動時のID維持
- コメント修正時の再翻訳
- 未変更翻訳の再利用
- L2・L3の再生成と再検査

### 18.4 大規模試験

M3で実施する。目標件数は30件とし、次を記録する。

- L1開発成功率
- 翻訳パイプライン成功率
- L3到達率
- 人手介入なし完了率
- 失敗コード分布
- 監査ラウンド数
- 翻訳品質サンプル評価
- 処理時間

---

## 19. 合格基準(M3、M0確定)

M0(2026-12-19)で次を確定した。

### 19.1 試験規模

- 30件(Python 15件 + Node.js 15件)
- 5題材 × 3仕様バリエーション(Lv1 基本 / Lv2 標準 / Lv3 拡張)× 2スタック
- 題材: タスク管理(ToDo)、掲示板、在庫管理、天気情報表示、Markdownメモ
- 仕様書は M3 開始前に固定し事前登録する
- **M3 事前登録(2026-12-20)**: `docs/m3/test_matrix.yaml`(30ケース)、`docs/m3/specs/`(15本の日本語仕様書)、`docs/m3/procedure.md`(試験手順)、`experiments/m3_stats.py`(統計)、`experiments/m3_case.py`(ケース補助)。Windows(Docker)確認は Linux 環境での構築完了後に実施する

### 19.2 用語

- **有効なL1**: L1が `audit` に合格した状態(規約違反0、未対応構文0)
- **最終完了**: L3の生成・報告が完了し、V1〜V8がすべて合格していること
- **翻訳パイプライン成功**: 有効なL1からV1〜V8合格のL3を生成できたこと

### 19.3 合格基準

- PythonとNode.jsの双方で、同一coreによる成功例があること
- 最終完了率 **80%以上**(30件中24件以上)
- 有効なL1に対する翻訳パイプライン成功率 **90%以上**
- 不合格のL3を合格と誤報した件数 **0件**
- 個別アプリ専用の本体修正に依存しないこと(**0件**。設定・資産の調整は可)
- 合格アプリのV1〜V8がすべて合格していること
- 修正シナリオ(§18.3の6項目)を1件以上で確認すること
- 全件の処理結果・失敗理由・再現手順を保存すること
- 人手介入なし完了率は記録する(基準外、M4の判断材料)

---

## 20. ロードマップとの対応

| 里程碑 | 本仕様で確定すべき範囲 |
|---|---|
| M0(完了 2026-12-19) | 参考構成、ID形式、翻訳エンジン評価基準、M3合格基準 |
| M1(完了 2026-12-20) | core、CLI、AGENTS.md生成、ローカル検証ゲート、最小翻訳パイプライン、少数GUIアプリ |
| M2(完了 2026-12-20) | 常駐サーバー、MCP agent mode、CLI全コマンド、検証スイート、Dockerイメージ、Playwright V6 |
| M2後半 | 最小Web管理画面(2026-12-20 実装済み: override/承認/ジョブ投入) |
| M3(準備完了 2026-12-20) | 30件規模の連続試験と統計(題材・仕様書・手順・統計スクリプトを事前登録済み) |
| M4 | 他言語・Electron・プラグイン形態の判断 |

---

## 21. 未決事項

| ID | 事項 | 決定タイミング | 状態 |
|---|---|---|---|
| D1 | Python初期参考構成の確定 | M0 | **確定(2026-12-19)** |
| D2 | Node.js初期Web/UI構成の確定 | M0 | **確定(2026-12-19)** |
| D3 | Electronを必須構成に含めるか | M0〜M1 | **MVP対象外(2026-12-19、M4で再評価)** |
| D4 | L1・L2・L3の物理配置 | M1 | **確定(2026-12-20): 別リポジトリ(兄弟ディレクトリ)** |
| D5 | 翻訳モデルの採用判定基準 | M1 | **暫定採用(条件付き、2026-12-20)**: PLaMo。自動基準合格、人間評価待ち |
| D6 | 対訳資産のシリアライズ形式 | M1 | **確定(2026-12-20): YAML(glossary/messages/ledger)+ JSON(locales/manifest)** |
| D7 | docstring等のID埋め込み方針 | M1 | **M1はサイドカー方式(台帳)。インライン注記は将来** |
| D8 | GUI自動検査ツールの選定 | M1〜M2 | **Playwright を任意設定(`checks.v6_browser`)で実装(2026-12-20)**。実ブラウザ検査は設定時のみ実行 |
| D9 | 開発モデルと翻訳モデルの組合せ | M1 | 未決 |
| D10 | M3の確定件数と成功率閾値 | M2終了時 | **確定(2026-12-19)**(M3開始前に変更が必要な場合は理由を記録) |
| D11 | 人手翻訳レビューの範囲 | M2 | 未決 |
| D12 | 反復上限Rの確定値 | M1〜M2 | 暫定5(M1〜M2で確定) |
| D13 | ライセンスと部品再利用条件 | 公開前 | 未決(本体MIT暫定) |
| D14 | 常駐サーバーのREST/GraphQL等の詳細API規格 | M2前 | **確定(2026-12-20): REST + JSON + OpenAPI(FastAPI)、ジョブはSQLiteキュー** |
| D15 | Web管理画面の最小機能一式 | M2後半 | **実装済み(2026-12-20)**: 概要/ジョブ/ユニット(override・承認)/資産/レポート |
| D16 | MCP agent modeで許可する資産閲覧範囲 | M2前 | **確定(2026-12-20): 英語側のみ(7ツール、stdio)** |
| D17 | Dockerイメージの分割方式 | M2 | **単一イメージで実装(2026-12-20)**: Python 3.12 + Node 26 + TypeScript + Flask/pytest + CLI/server/MCP |
| D18 | Electron検査の実施環境 | M2〜M4 | 未決 |
| D19 | 実行基盤 | — | **確定(2026-12-19): 完全ローカル完結** |

---

## 22. 企画書との対応表

| 企画書の要件 | 本仕様の対応 |
|---|---|
| 英語正本・ミラー・デプロイ版の三層 | §3.1 |
| ユニークID付き対訳資産 | §3.2〜§3.5 |
| 英語詳細実装手順書 | §11.3 |
| 未登録日本語表現の辞書化 | §11.4 |
| エージェントへの規約配布 | §5.2〜§5.5、§9 |
| 静的監査と反復 | §13、§14 |
| 翻訳専用LLMの利用 | §12 |
| V1〜V5の検査 | §13 |
| 日本語GUI確認 | §13.1 V6 |
| 管理注記除去後のデプロイ版 | §3.1、§13.1 V7 |
| 来歴と再現性 | §12.5、§13.1 V8 |
| Linux先行・Docker再現 | §15 |
| CLI・Web・MCPの統合構造 | §4〜§9 |
| PLaMo候補 | §12.3 |

---

## 付録A. 対訳資産の論理スキーマ案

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

## 付録B. manifestスキーマ案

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

## 付録C. エージェント用英語規約案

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

## 付録D. 翻訳リクエスト例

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

## 付録E. 翻訳レスポンス検査例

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

## 付録F. 監査レポート例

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

## 付録G. 実験結果テーブルの例

| Spec ID | Stack | L1 dev | L1 audit | L2 verify | L3 package | Japanese GUI | Manual intervention | Time | Failure code |
|---|---|---|---|---|---|---|---|---:|---|
| GH-001 | Python Web | Pass | Pass | Pass | Pass | Pass | None | - | - |
| GH-002 | Node.js Web | Pass | Fail | - | - | - | Retry 2 | - | F1 |
| GH-003 | Python Web | Fail | - | - | - | - | - | - | F0 |
