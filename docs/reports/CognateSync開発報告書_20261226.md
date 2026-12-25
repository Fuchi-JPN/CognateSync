# CognateSync 開発報告書

- **作成日**: 2026-12-20（2026-12-26 更新）
- **対象**: CognateSync(監査可能な多言語ソース生成基盤)の設計・実装・検証
- **報告範囲**: M0 決定から、M1-A / M1-B / M1-C / M2 / M2 残項目 / M3 準備・実行、実用ケース(realistic)試験、P1/P2 改善、ポーカーゲーム実装、スケール・多様化改善(PR-01〜PR-16)まで

---

## 1. 概要

CognateSync は、**日本語の仕様書から英語の正本ソース(L1)を生成し、監査・翻訳・検証を経て日本語のデプロイ(L3)まで一気通貫で行う**基盤である。英語正本を唯一のソースとし、UI 文言・コメント・docstring を翻訳対象として抽出し、翻訳台帳(ledger)で管理する。ミラー(L2)は翻訳済みツリー、検証 V0〜V8 で品質を確認し、合格時のみ L3 パッケージを生成する。

本報告書は、設計・実装・実験の結果と、実験で見つかった不具合への対応をまとめる。

### 主な成果

- **M3 30 ケース**: 30/30 最終完了(100%)、翻訳パイプライン成功率 100%、false pass 0、個別アプリ専用の本体修正 0
- **実用ケース 5 本**: 5/5 が V0〜V8 合格、5/5 が Playwright E2E 合格(91 pytest テスト)
- **P1/P2 改善**: 監査・spec の改善を実装し、35/35 ケースで回帰合格
- **ポーカーゲーム**: 詳細仕様書を作成し、英語版・日本語版の実際に遊べるゲームを実装。V0〜V8 合格、両言語の E2E 合格
- **スケール・多様化改善(PR-01〜PR-16)**: 探索枝刈り、再対応付け索引、解析キャッシュ、並列翻訳・再試行・チェックポイント、依存ディレクトリ除外、混合スタック対応、アダプターレジストリ、tree-sitter TS/TSX、インラインスクリプト、言語別台帳、言語非依存検出、翻訳メモリ、シナリオ E2E、i18n 相互運用、モノレポ、マルチワーカーサーバーを実装。全 16 本のベンチマークで受け入れ基準を達成
- **PR-13〜PR-16 の新機能**: V6/V7 の宣言的 Playwright シナリオ、6 形式の i18n import/export、共有用語集付きモノレポ、複数ワークスペース・RBAC・メトリクス対応サーバー
- **テスト**: **285 passed, 1 skipped**、ruff クリーン

---

## 2. 開発の目的と背景

- 日本語で書いた仕様から、再現可能・監査可能な形でアプリケーションを生成する
- 翻訳対象(コメント・docstring・メッセージ)を機械的に抽出し、翻訳の網羅性・保護トークン・用語・構造等価・ビルド/テスト・日本語 GUI・デプロイ整合・来歴を検証する
- 参照スタックは Python(Flask + Jinja2)と Node.js(Express + Nunjucks + TypeScript)
- 完全ローカル完結(外部 SaaS 不使用)。翻訳エンジンは PLaMo 3 Translate 31B MLX-4bit(oMLX)

設計の詳細は `docs/plan/CognateSync仕様案_20261220.md`、`docs/plan/CognateSyncアーキテクチャ検討_20261215.md`、`docs/plan/CognateSync_M0決定_20261219.md`、`docs/plan/CognateSync_規模拡大・多様化改善設計メモ_20261220.md` を参照。

---

## 3. 実施した開発タスク(時系列)

| マイルストーン | 内容 | コミット |
|---|---|---|
| M0 決定 | 方針・用語・検証レベルの決定 | `docs/plan/CognateSync_M0決定_20261219.md` |
| M1-A | コア、CLI 骨格、AGENTS.md 生成、ローカルゲート | `e85453e` |
| M1-B | 翻訳エンジン、台帳/再対応付け、ミラー、検証 V0〜V8、パッケージ、マニフェスト | `867ea3e` |
| M1-C | Node.js 参照スタック(TS/Express/Nunjucks)、エンジン評価、M1-C レポート | `e384aa4` |
| M2 | ローカルサーバー(REST/OpenAPI、SQLite ジョブ)、MCP エージェントモード、最小 Web コンソール | `d7518f0` |
| M2 残項目 | spec コマンド、オーバーライド/承認 UI、Docker イメージ、Playwright V6、spec v0.4 | `f9e7393` |
| M3 準備 | 30 ケースのマトリクス、15 本の日本語仕様書、手順、統計・ケーススクリプト | `94b857e` |
| M3 実行 | 30 ケースの実行、結果、L1 アプリ、修正シナリオ、一般修正 | `7d29d7c` |
| realistic 試験 | 5 つの実用アプリ/ゲーム、仕様書、パイプライン + Playwright E2E 結果 | `9aca0b8` |
| P1/P2 改善 | 監査強化、spec のインラインコード保護、テスト容易性ガイダンス、`spec --prune`。回帰 35/35 | `b0bac30` |
| ポーカー | CognateSync 仕様書、遊べる L1/L3 実装、レビュー済み日本語訳、両言語 E2E | `5213889` |
| PR-01 | 探索枝刈り(scan include/exclude/max_file_bytes 等) | `be2ceea` |
| PR-02 | 再対応付けの索引化 | `9b93ac8` |
| PR-03 | 解析キャッシュと共有検証コンテキスト | `d492700` |
| PR-04 | 翻訳の並列化・再試行・チェックポイント | `dd604c6` |
| PR-05 | 依存ディレクトリ除外と setup フック | `99a4bc0` |
| PR-06 | 全スタックでの JS/TS 走査とファイル別テンプレート選択 | `6538e3f` |
| PR-07 | 抽出アダプターレジストリ | `b3ce2a7` |
| PR-08 | tree-sitter TS/TSX 抽出アダプター | `6b2e712` |
| PR-09 | インラインスクリプトと JSX/TSX テキスト対応 | `d8d905d` |
| PR-10 | 言語別台帳(translations / statuses / origins) | `e79ae10` |
| PR-11 | 言語非依存の検出・検証 | `7814462` |
| PR-12 | 翻訳コンテキスト・長文分割・翻訳メモリ | `79688f2` |
| PR-13 | V6/V7 への宣言的シナリオ E2E 統合 | `b13273d` |
| PR-14 | i18n 形式の相互運用(6 形式) | `74deb44` |
| PR-15 | モノレポ/プロジェクトグラフと共有用語集 | `d5521fa` |
| PR-16 | マルチワーカー・複数ワークスペース・RBAC・可観測性 | `0c579d6` |

---

## 4. 実装した機能

### 4.1 CLI(`cognatesync` / `python -m cognatesync_cli.main`)

| コマンド | 内容 |
|---|---|
| `init` | ワークスペース初期化(--stack python-flask / node-express、--hooks) |
| `spec` | 日本語 Markdown を英語実装手順書へ変換。「」の UI メッセージを抽出してカタログ登録、`--terms` で用語追加、`--prune` で stale メッセージ削除 |
| `rules` | AGENTS.md の生成・`--check`・stale 検出 |
| `glossary` | lookup / add-term / add-message / list / extract |
| `i18n` | import(外部 i18n ファイルを YAML カタログへマージ)/ export(6 形式: gettext / ARB / XLIFF / i18next / Android / iOS) |
| `projects` | モノレポの list / graph / impact / audit / mirror / verify / package(パッケージ単位・変更影響選択) |
| `audit` | 監査(--json / --fast) |
| `gate` | precommit(fast audit)/ full(audit→mirror→verify) |
| `mirror` | L2 ミラー生成(監査合格が前提) |
| `verify` | V0〜V8 検証(--suite predeploy/deploy/all、--mirror、--deploy) |
| `package` | V0〜V6 再検証合格後のみ L3 生成、manifest 出力 |
| `report` / `status` | レポート・状態表示 |
| `serve` | FastAPI サーバー(--host/--port/--token/--viewer-token/--operator-token/--workspace NAME=PATH/--workers/--cost-per-million-tokens) |
| `job` | ジョブ一覧・状態 |
| `mcp` | stdio MCP サーバー |

### 4.2 コア(`src/cognatesync_core`)

- **ID**: `proj_` / `term_` / `cs_` / `job_` / `man_` + ULID26(Crockford Base32)
- **モデル**: Config、Glossary、MessageCatalog、Ledger、Manifest、VerifyReport、OverrideFile、BrowserCheckConfig(Pydantic v2 strict)
- **資産**: glossary、messages、ledger(`.cognatesync/units/ledger.yaml`)、overrides(`.cognatesync/overrides/<lang>.yaml`)
- **抽出**:
  - Python: ast + tokenize(構造パス付き)
  - Jinja2 / Nunjucks: 共通 HTML walker
  - TypeScript: 字句スキャナ + tree-sitter TS/TSX アダプター(コメント/JSDoc/文字列/t() キー、JSX/TSX テキスト、インラインスクリプト)
  - アダプターレジストリ(PR-07)、ファイル別テンプレート選択、全スタックの JS/TS 走査(PR-06〜PR-09)
- **監査違反コード**:
  - CS-A001 ハードコード自然言語
  - CS-A002 非英語コメント/docstring
  - CS-A003 未解決キー
  - CS-A004 不正マーカー
  - CS-A005 動的キー
  - CS-A006 AGENTS.md stale
  - CS-A101 未対応構文
- **パイプライン**: 翻訳対象収集、5 段階再対応付け、ソースツリーハッシュ、git HEAD
- **翻訳エンジン**: OpenAI 互換 Chat Completions アダプター(plain / plamo_chat_template、length 時 max_tokens 倍化リトライ)。並列実行(concurrency)、再試行、チェックポイント/再開、重複排除(PR-04)
- **ミラー**: L2 生成。オーバーライド最優先、承認済み対象言語カタログも優先。コメント/docstring/メッセージ/テンプレートの翻訳反映、`locales/{lang}.json`、`.cognatesync/mirror/units.json`。言語別台帳(PR-10)
- **検証 V0〜V8**:
  - V0 資産整合
  - V1 翻訳網羅
  - V2 保護トークン
  - V3 用語
  - V4 構造等価(Python AST/docstring 正規化、テンプレート構造、TS はコメント除去後コード一致)
  - V5 ビルド・テスト(L1/L2/L3 で `COGNATESYNC_LANG` を設定)
  - V6 日本語 GUI(`checks.v6_commands` + 任意 `checks.v6_browser` + `checks.v6_scenarios` の宣言的 Playwright E2E)
  - V7 L3 整合
  - V8 来歴
- **スケール・多様化改善(PR-01〜PR-16)**:
  - 探索枝刈りと scan 設定(include / exclude / gitignore / 既定除外 / max_file_bytes / symlink 追従)、依存ディレクトリ除外、setup フック(PR-01, PR-05)
  - 再対応付けの索引化(PR-02)、抽出・構造・検証キャッシュと共有 `AnalysisContext`(PR-03)
  - 翻訳コンテキスト(ファイル・シンボル・周辺行)、長文の文境界分割、翻訳メモリ(TM)(PR-04, PR-12)
  - 言語別台帳、言語非依存のスクリプト判定(ja / ko / fr など)(PR-10, PR-11)
  - i18n 相互運用: gettext / ARB / XLIFF / i18next / Android / iOS の parse・render、キー正規化、既存 YAML カタログへのマージ、ICU 引数の保護トークン(PR-14)
  - モノレポ: `.cognatesync/projects.yaml`、依存グラフ、トポロジカル順、影響分析、共有用語集、パッケージ単位実行(PR-15)
  - シナリオ E2E: 複数画面・操作・言語別アサーション・スクリーンショット・再試行(PR-13)
- **パッケージ**: V0〜V6 再実行合格後のみ L3 生成(P7)。`.cognatesync` 除去、追跡注記除去、manifest 出力、V7〜V8 実行
- **ゲート**: precommit = fast audit、full = audit→mirror→verify(V0〜V6)して package 可否を返す
- **spec**: 日本語 Markdown → 英語実装手順書。必須 11 見出し、「」メッセージ抽出、用語追加、コードフェンス保持、スタック別構成/テスト規約

### 4.3 サーバー(`src/cognatesync_server`)

- FastAPI + uvicorn。`/v1/health`、`/v1/workspaces`、`/v1/metrics`、`/v1/project`、`/v1/assets/glossary`、`/v1/assets/messages`、`/v1/units`、`/v1/reports`、`/v1/reports/{name}`、`/v1/manifest`、`/v1/jobs`(POST/GET)、`/v1/jobs/{id}`、`/v1/jobs/{id}/cancel`、OpenAPI `/docs`
- ジョブ: `.cognatesync/jobs.db`(SQLite WAL)。種別 audit/mirror/verify/package、状態 queued/running/succeeded/failed/unsupported/review-required/canceled、idempotency_key、workspace / priority / progress / progress_message / cancel_requested / worker / duration_seconds(PR-16)
- マルチワーカー(worker プール、ワークスペース別キュー、同一ワークスペースは直列・別ワークスペースは並列)、queued の即時キャンセルと running の協調キャンセル(PR-16)
- 複数ワークスペース(`--workspace NAME=PATH`、`?workspace=`、`POST /v1/jobs` の `workspace`)、RBAC(`viewer` / `operator` / `admin`)、構造化 JSON ログ、`/v1/metrics`(HTTP・ジョブ・コスト見積もり)(PR-16)
- Web 画面: `/`、`/web/jobs`、`/web/jobs/{id}`、`/web/units`(オーバーライド保存・承認フォーム)、`/web/assets`、`/web/reports`
- `checks.v6_browser` の Playwright 実装
- `checks.v6_scenarios` のシナリオ実行(操作・アサーション・言語別期待値・スクリーンショット)(PR-13)

### 4.4 MCP(`src/cognatesync_mcp`)

- MCP SDK 2.4 の `MCPServer`
- 7 ツール: `session_start`、`lookup_term`、`classify_string`、`register_ui_string`、`audit_working_tree`、`precommit_check`、`report_violations`
- 英語のみ応答、日本語資産を返さない(P4)

---

## 5. 実験・検証結果

### 5.1 M3 30 ケース(サンプルレベル)

- 5 題材(todo / bbs / inventory / weather / memo)× 3 レベル(lv1〜lv3)× 2 スタック(python-flask 15 / node-express 15)
- 手順: `init` → `spec` → L1 実装 → `rules`/`audit`/`gate` → `mirror` → `verify` → `package` → `collect`
- 結果(`docs/m3/results/`、`docs/m3/summary.md`):

| 指標 | 基準 | 結果 |
|---|---|---|
| 結果件数 | 30 | 30 / 30 |
| 最終完了率 | ≥80% | **100.0%**(30/30) |
| 翻訳パイプライン成功率(有効 L1 基準) | ≥90% | **100.0%**(30/30) |
| 不合格 L3 の合格誤報 | 0 | 0 |
| 個別アプリ専用の本体修正 | 0 | 0 |
| Python / Node.js 成功例 | 各 1 件以上 | 15 / 15 |
| 修正シナリオ 6 項目 | 1 件以上 | 1 件(python-bbs-lv1) |
| 人手介入なし完了率 | 記録 | 100%(介入 0 件) |
| **総合判定** | | **PASS** |

- 失敗コード分布: なし(30 件すべて `none`)
- 監査ラウンド平均 2.0、所要時間平均 14.2 秒(記録のあるケースのみ)
- 修正シナリオ(6 項目、python-bbs-lv1): 文言変更の再翻訳、新規画面・メッセージ追加、ファイル移動時の ID 維持、コメント修正の再翻訳、未変更翻訳の再利用、L2/L3 の再生成と再検査 — すべて確認
- 詳細: `docs/m3/execution_record.md`

### 5.2 実用ケース(realistic)5 本

ポーカー設計書の複雑さに近づけるため、以下の 5 本を作成・実装・検証した。

| ケース | 種別 | 中核の複雑さ |
|---|---|---|
| オセロ | ゲーム | 合法手・反転・パス・終局、ミニマックス AI(3 難易度)、待った、ヒント、永続化 |
| 数独 | ゲーム | 一意解バックトラック生成(難易度別ヒント数)、解数カウント、検証、ヒント、候補 |
| 家計簿 | 実用 | 月次集計・カテゴリ内訳・予算超過警告、絞り込み、CSV 出力、全件成功/失敗のインポート |
| フラッシュカード | 実用 | SM-2 系 SRS(ease/interval/repetitions/due)、復習ログ、統計、4 段階採点 |
| レシピ・献立 | 実用 | レシピ・材料、週間献立、材料×単位の買い物リスト集計、検索・タグ |

- 結果: **5/5 が V0〜V8 合格、5/5 が Playwright E2E 合格**
- テスト: **91 pytest テスト**(12/18/24/23/14)
- 規模: 各アプリ Python 355〜476 行 + テンプレート 61〜231 行 + テスト 268〜500 行(合計 4,521 行)
- 翻訳: spec 322 ブロック / メッセージ 46 件 + 追加メッセージ 139 件
- 詳細: `docs/m3/realistic_e2e_report.md`

### 5.3 P1/P2 改善と回帰

実験で見つかった不具合から、CognateSync 本体の改善を実装した。

**P1: 監査**
1. テンプレートの 1 語ラベルの検出(`is_natural_language(..., strict=True)`)
2. インライン `<script>` の検出(CS-A101)
3. テンプレートの動的キー検出(CS-A005)、kwargs 付き静的キー抽出の統一
4. SQL キーワード拡張(PRAGMA 等)による誤検出の解消

**P2: spec コマンド**
5. インラインコード(バッククォート)の保護、日本語バッククォートのメッセージ非抽出
6. Tests セクションの強化(en/ja 両方でテスト、`markupsafe.escape`、404 応答形式への非依存、Nunjucks の空配列 truthiness、`data-testid` / JSON 状態 API)
7. `cognatesync spec --prune`(stale な `spec.message.*` の削除)

**回帰結果**:
- M3 30 ケース: 30/30 合格、stats PASS
- realistic 5 ケース: 5/5 合格、E2E 5/5 合格
- 修正シナリオ: 6 項目すべて確認
- 新ルールでも既存 35 ケースの監査は violations 0 / unsupported 0
- 詳細: `docs/m3/p1_p2_improvements.md`

### 5.4 ポーカーゲーム

ポーカー設計書を元に、CognateSync 用の詳細仕様書を作成し、英語版・日本語版の実際に遊べるゲームを実装した。

- **仕様書**: `docs/m3/specs/realistic/poker.md`(155 行)
- **実装**: `realistic_apps/realistic-poker/`
  - `app/__init__.py` 918 行(評価器・状態機械・ベッティング・CPU AI・ヒント・SQLite・ルート・API)
  - `app/templates/index.html` 149 行、`rules.html` 42 行
  - `tests/test_app.py` 968 行、29 テスト
  - `extra_messages.yaml` 95 キー、`extra_ja.yaml` 30 キー(レビュー済み日本語訳)
- **パイプライン**: spec 118 ブロック / メッセージ 19 件 / 追加メッセージ 95 件、監査 0、V0〜V8 合格、L3 生成
- **E2E**: `e2e/poker_e2e.py` で英語 L1・日本語 L3 をそれぞれ起動し、Playwright で操作。両言語で合格
- **翻訳レビュー**: 機械翻訳の誤訳(call→通話、river→川、pot→鍋、one pair→1組 など)を 30 キー分、承認済み日本語訳で差し替え
- 詳細: `docs/m3/poker_cognatesync_report.md`

### 5.5 スケール・多様化改善(PR-01〜PR-16)のベンチマーク

`benchmarks/README.md` の手順で各 PR のベンチマークを実行し、結果を `benchmarks/results/2026-12-20/pr-*.json` に保存した。**全 16 本で受け入れ基準を達成**している。

| PR | 改善内容 | 実測結果(受け入れ基準) |
|---|---|---|
| PR-01 | 探索枝刈り | `node_modules` 20,000 ファイル環境で naive 1.8799 s → pruned 0.000237 s(基準 <0.1 s) |
| PR-02 | 再対応付け索引 | 4,000 ユニットで naive 1.4255 s → indexed 0.0896 s(基準 <0.2 s、倍増比 <2.5) |
| PR-03 | 解析キャッシュ | 1,000 ファイル/5,000 ユニットで no-cache 11.17 s → warm 1.56 s(7.16x、ヒット率 100%。基準 ≥2x、≥90%) |
| PR-04 | 翻訳の並列化・再試行・再開 | 1,000 ユニット・100 ms 遅延で sequential 102.34 s → 8 並列 17.20 s(5.95x、基準 ≥4x)。再試行・再開・重複排除も成功 |
| PR-05 | 依存コピー除外・setup フック | コピー量 42.25 MB → 53 KB(99.87% 削減、基準 ≥50%)、コピー時間 0.171 s → 0.002 s |
| PR-06 | 混合スタック | Python-Flask に TS/Nunjucks、Node-Express に Jinja2 を追加。監査違反・未対応 0、V0〜V6 合格 |
| PR-07 | アダプターレジストリ | 11 ファイル/78 ユニットで結果一致、registry 0.014 s vs direct 0.0136 s(1.04x、基準 ±10% 以内) |
| PR-08 | tree-sitter TS/TSX | 40 ファイル/240 ユニットで結果一致・未対応 0、0.0204 s vs lexical 0.0116 s(1.75x、基準 2x 以内) |
| PR-09 | インラインスクリプト・JSX/TSX | ポーカー 31 ユニットで inline-script 未対応 0、監査違反 0、mirror 12 翻訳、V4 合格、UI 文言 7/7 翻訳 |
| PR-10 | 言語別台帳 | ja 19/19 翻訳後に fr 19/19 を追加しても ja 19/19 を保持。両言語で V1/V2/V3 合格 |
| PR-11 | 言語非依存の検出 | ja / ko / fr を正しく検出。6.51 µs/テキスト(旧 CJK 判定 5.67 µs、1.15x、基準内) |
| PR-12 | コンテキスト・長文・翻訳メモリ | 重複データのリクエスト 80 → 40(50% 削減、基準 ≥30%)、TM ヒット率 100%。10,000 文字ユニットを 6 チャンクに分割し成功、コンテキスト取得確認 |
| PR-13 | シナリオ E2E | en 3.1657 s / ja 2.8738 s で両言語合格、各言語 2 画面・計 4 スクリーンショット |
| PR-14 | i18n 相互運用 | 1,000 メッセージ × 6 形式で round-trip 全一致、最大合計 36.27 ms(基準 <1 s) |
| PR-15 | モノレポ | 2 パッケージ full 0.6555 s → incremental 0.3518 s(46.33% 削減、`web` のみ選択)。エンジン呼び出し 30 → 1、翻訳 30 件 → 1 件(19 件再利用) |
| PR-16 | マルチワーカー | 4 mirror ジョブ/4 ワークスペースで逐次 1.5650 s → 並列 0.6057 s(2.58x、スループット 2.56 → 6.60 jobs/s)。メトリクス出力確認 |

ベンチマークは `benchmarks/bench_*.py` に再現手順を実装しており、結果は `benchmarks/results/2026-12-20/` に保存されている。

---

## 6. 発見した不具合と対応

### 6.1 CognateSync 本体の不具合(修正済み)

| 不具合 | 対応 |
|---|---|
| `is_natural_language` が Jinja プレースホルダ内の英字を自然言語と誤判定 | プレースホルダ除去後に判定(7d29d7c) |
| spec 出力のスタック別規約の不足 | Application structure / Tests に追記(94b857e) |
| M3 scaffold で翻訳エンジン設定・検証コマンドが未設定 | scaffold で設定(94b857e) |

### 6.2 L1 アプリ側の不具合(アプリ内で修正)

| 不具合 | 対応 |
|---|---|
| Nunjucks では空配列が真になるため `{% if tasks %}` が Jinja2 と不一致 | `{% if tasks|length > 0 %}` に統一 |
| `t(NOTICE_KEYS[...])` の動的キー | 静的キーに修正 |
| 404 応答のハードコード "Not Found" | メッセージカタログ経由に修正 |
| GUI テストが `{count}` 付きメッセージの原文を照合 | プレースホルダ付きメッセージは照合対象外に |
| 英語訳のアポストロフィが HTML エスケープで不一致 | `markupsafe.escape` で比較 |
| `PRAGMA foreign_keys=ON` が自然言語と誤判定 | `# cognate:skip`(後に SQL キーワード拡張で解消) |
| 404 のプレーンテキスト/テンプレート差によるテスト不一致 | テストを修正 |
| Sudoku の `values`(SQLite 予約語)、Jinja の `dict.values` 衝突 | 実装内で修正 |
| ポーカー E2E のフォールド時スタック比較・match_over 時の next ボタン | E2E を修正 |
| ポーカー `extra_messages.yaml` のインデント崩れ | YAML を修正 |
| ポーカーの日本語用語誤訳 | 承認済み日本語訳 30 キーで差し替え |

### 6.3 スケール・多様化改善で対応した課題

| 課題 | 対応 |
|---|---|
| 大量ファイル探索で `node_modules` 等を走査して遅い | 既定除外・`scan.exclude`・`max_file_bytes` 等の枝刈り(PR-01)、依存ディレクトリのコピー除外(PR-05) |
| 再対応付けがユニット数に対して O(N²) に劣化 | 索引化された再対応付け(PR-02) |
| 検証・抽出の繰り返しが遅い | 抽出・構造・検証キャッシュと共有コンテキスト(PR-03) |
| 翻訳が逐次実行で遅く、レート制限や中断に弱い | 並列実行・再試行・チェックポイント/再開・重複排除(PR-04)、長文分割と TM(PR-12) |
| Node.js / TypeScript 混在スタックや JSX/TSX・インラインスクリプトを扱えない | ファイル別テンプレート選択、全スタック JS/TS 走査、アダプターレジストリ、tree-sitter アダプター、インラインスクリプト対応(PR-06〜PR-09) |
| 複数言語へミラーすると既存言語の翻訳が上書きされる | 言語別台帳(PR-10) |
| CJK 前提の言語判定・検証 | スクリプトプロファイルによる言語非依存検出(PR-11) |
| V6 が単一画面スモーク中心で複数画面 E2E を統合できない | 宣言的な `v6_scenarios` を V6/V7 に統合(PR-13) |
| 既存 i18n 資産と YAML カタログが相互運用できない | 6 形式の import/export、キー正規化、カタログマージ(PR-14) |
| 複数パッケージを 1 ワークスペースとして扱えない | `projects.yaml`、依存グラフ、影響分析、共有用語集(PR-15) |
| サーバーが単一ワーカー・単一ワークスペース・認証/観測性不足 | マルチワーカー、ワークスペース別キュー、RBAC、構造化ログ、メトリクス/コスト見積もり(PR-16) |

---

## 7. 品質指標

- **テスト**: **285 passed, 1 skipped**(2026-12-26 時点。M3 実行時点では 128 passed)
- **ベンチマーク**: PR-01〜PR-16 の 16 本すべてで受け入れ基準を達成(`benchmarks/results/2026-12-20/pr-*.json`)
- **ruff**: クリーン
- **翻訳エンジン**: PLaMo 3 Translate 31B MLX-4bit(oMLX、`192.0.2.20:1234`)、`temperature=0`、`max_tokens=1024`、`mode=plamo_chat_template`
- **Docker**: `cognatesync:m2` ビルド・コンテナ動作確認済み
- **E2E**: Playwright Chromium(google-chrome)で実施

---

## 8. 制約・未解決事項

- **D5(人間による翻訳品質評価)は未実施**: 自動基準(契約・用語集・再現性・連続実行)のみ確認済み。`experiments/plamo_eval_human_review.md` の 20 件サンプルは未採点
- **Windows(Docker)再現確認は未実施**: Linux 環境での構築完了後に実施する
- **L1 実装の作成主体**: 仕様書と同じセッションの AI エージェントが作成。独立追試では別のコーディングエージェントに `docs/instructions.en.md` と `AGENTS.md` のみを渡すのが望ましい
- **記録の偏り**: M3 の `time_seconds` / `audit_rounds` は修正シナリオ実施ケースのみ記録。平均値は記録のある 1 件に基づく
- **ケース成果物の保存場所**: ケース作業ディレクトリと L2/L3 成果物はリポジトリ外(`~/src/cognatesync-m3/`、`~/src/cognatesync-m3-realistic/`)にある
- **ポーカーの規模**: ポーカー設計書の単一 HTML 実装(約 4,300 行 + 演出・学習コンテンツ)と同等規模ではなく、コアの対戦・評価器・AI・ヒント・ルール画面に絞った実装
- **翻訳の人間レビュー**: ポーカーでは機械翻訳が不自然だった 30 キーを承認済み訳に差し替えたが、残りは機械翻訳のまま
- **V6 シナリオ**: 複数画面・操作は `checks.v6_scenarios` で記述できるが、複雑な条件分岐や独自 JavaScript 評価は限定的
- **i18n 相互運用**: gettext の複数形や複雑な ICU 構文はキー正規化・プレースホルダー抽出の範囲で扱う。正規化後に重複するキーはエラーになる
- **サーバー**: 同一ワークスペースで同時に running になるジョブは最大 1 件。追加ワークスペースは `--workspace NAME=PATH` で登録する。Web 画面と `/docs` は認証なし、RBAC は `/v1` API に適用される

---

## 9. 今後の予定(提案)

1. **Windows(Docker)での再現確認**(Linux 構築完了後)
2. **D5 の人間翻訳品質評価**(20 件サンプルの採点)
3. **D12(R)の確定**(実験結果を踏まえた最終判断)
4. **ポーカー級の追加ケース**: クライアント側 JS 主体の単一 HTML ゲーム(チュートリアル・クイズ・用語集・演出付き)
5. **node-express スタックでの realistic ケース**
6. **E2E シナリオの拡充**(スクリーンショット比較、複数シナリオ、API 検証の標準化)
7. **独立追試**: 別のコーディングエージェントによる L1 実装の再現性確認
8. **Web 管理画面の認証対応**: API の RBAC に合わせた Web 画面・`/docs` の保護

---

## 10. 環境・再現手順

### 環境

- Linux(Ubuntu 24.04.5)、Python 3.12.3、Node.js 26.13.0 LTS、TypeScript 7.1.2
- 翻訳エンジン: PLaMo 3 Translate 31B MLX-4bit(oMLX)
- ブラウザ: Google Chrome / Playwright Chromium
- Docker 29.9.2(イメージ `cognatesync:m2`)

### 再現手順

```sh
export PATH="$HOME/opt/node-v26.13.0-linux-x64/bin:$PATH"
export PLAMO_API_KEY=...
cd ~/src/CognateSync
. .venv/bin/activate

# 単体テスト
python -m pytest

# M3 30 ケース
python experiments/m3_run.py --case-ids <30 ids>
python experiments/m3_revision_scenario.py --case-id python-bbs-lv1 \
  --case-dir ~/src/cognatesync-m3/cases/python-bbs-lv1 --results-dir docs/m3/results
python experiments/m3_stats.py --results docs/m3/results --matrix docs/m3/test_matrix.yaml \
  --json-out docs/m3/results/stats.json --markdown-out docs/m3/summary.md

# realistic 5 ケース + E2E
python experiments/realistic_run.py --case-ids realistic-othello,realistic-sudoku,realistic-budget,realistic-flashcards,realistic-mealplanner
python e2e/realistic_e2e.py

# ポーカー
python experiments/realistic_run.py --case-ids realistic-poker
python e2e/poker_e2e.py

# スケール・多様化改善のベンチマーク(各 PR のコマンドは benchmarks/README.md を参照)
python benchmarks/bench_scenarios.py
python benchmarks/bench_i18n.py
python benchmarks/bench_server_jobs.py
```

---

## 11. 成果物一覧

| 種別 | 場所 |
|---|---|
| 仕様・設計 | `docs/plan/CognateSync仕様案_20261220.md`、`docs/plan/CognateSyncアーキテクチャ検討_20261215.md`、`docs/plan/CognateSync_M0決定_20261219.md` |
| M1-C / M2 結果 | `docs/plan/CognateSync_M1-C実験結果_20261220.md`、`docs/plan/CognateSync_M2実装結果_20261220.md` |
| M3 仕様・手順 | `docs/m3/specs/`(15 本)、`docs/m3/test_matrix.yaml`、`docs/m3/procedure.md` |
| M3 結果 | `docs/m3/results/`(30 件 + stats.json)、`docs/m3/summary.md`、`docs/m3/execution_record.md` |
| realistic 仕様 | `docs/m3/specs/realistic/`(6 本)、`docs/m3/test_matrix_realistic.yaml` |
| realistic 結果 | `docs/m3/results_realistic/`(6 件 + e2e_summary.json + poker_e2e.json)、`docs/m3/realistic_e2e_report.md`、`docs/m3/poker_cognatesync_report.md` |
| 改善記録 | `docs/m3/p1_p2_improvements.md` |
| 規模拡大・多様化の設計と計測 | `docs/plan/CognateSync_規模拡大・多様化改善設計メモ_20261220.md`、`benchmarks/README.md`、`benchmarks/results/2026-12-20/pr-01.json`〜`pr-16.json` |
| 更新文書 | `docs/plan/CognateSync利用ガイド_20261226.md`、`docs/plan/CognateSync詳細仕様書_20261226.md` |
| L1 実装 | `m3_apps/`(30 アプリ)、`realistic_apps/`(6 アプリ) |
| 実行スクリプト | `experiments/m3_case.py`、`experiments/m3_run.py`、`experiments/m3_stats.py`、`experiments/m3_revision_scenario.py`、`experiments/realistic_run.py` |
| E2E | `e2e/realistic_e2e.py`、`e2e/poker_e2e.py` |
| エンジン評価 | `experiments/plamo_eval_units.yaml`、`experiments/evaluate_engine.py`、`experiments/plamo_eval_report.json`、`experiments/plamo_eval_human_review.md` |
| 本報告書 | `docs/plan/CognateSync開発報告書_20261226.md` |
