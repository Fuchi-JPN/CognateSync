# CognateSync M2 実装結果(常駐サーバー・ジョブ・MCP・最小Web)

- **版**: v0.1
- **作成日**: 2026-12-20
- **位置づけ**: M2 の実装結果とデモ結果。残項目を明示する
- **関連文書**: CognateSync仕様案_20261220.md v0.3 / CognateSync_M1-C実験結果_20261220.md

## 1. 実装内容

### 1.1 常駐サーバー(`cognatesync_server`)

- FastAPI + uvicorn。REST + JSON + **OpenAPI 自動生成**(`/docs` / `/openapi.json`)
- 既定バインド `127.0.0.1:8000`。`--token` または `COGNATESYNC_SERVER_TOKEN` で `/v1` に Bearer 認証(任意)
- 主な API:

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/v1/health` | 生存確認 |
| GET | `/v1/project` | 設定・資産数・ユニット状態・manifest 概要 |
| GET | `/v1/assets/glossary` | 用語集 |
| GET | `/v1/assets/messages?lang=` | メッセージカタログ |
| GET | `/v1/units` | 翻訳ユニット台帳 |
| GET | `/v1/reports` / `/v1/reports/{name}` | レポート一覧・内容 |
| GET | `/v1/manifest` | manifest |
| POST | `/v1/jobs` | ジョブ投入(`type` / `language` / `params` / `idempotency_key`) |
| GET | `/v1/jobs` / `/v1/jobs/{id}` | ジョブ一覧・状態 |
| POST | `/v1/jobs/{id}/cancel` | queued ジョブのキャンセル |

- ジョブ基盤: `.cognatesync/jobs.db`(SQLite、WAL)。種別 `audit` / `mirror` / `verify` / `package`、状態 `queued` / `running` / `succeeded` / `failed` / `unsupported` / `review-required` / `canceled`、`idempotency_key` による重複投入制御、単一ワーカー(プロセス内スレッド)、起動時に `running` を `failed` として復旧、キャンセルは queued のみ

### 1.2 最小 Web 管理画面(Jinja2、サーバー側レンダリング)

| 画面 | パス | 内容 |
|---|---|---|
| 概要 | `/` | プロジェクト情報、資産数、ユニット状態、最近のジョブ |
| ジョブ | `/web/jobs` | 一覧、種別/言語を指定した投入フォーム |
| ジョブ詳細 | `/web/jobs/{id}` | パラメータ・結果・エラー |
| 翻訳ユニット | `/web/units` | ID・種別・パス・状態・訳文 |
| 対訳資産 | `/web/assets` | 用語集、メッセージカタログ(言語別) |
| レポート | `/web/reports` | 保存済みレポート(V0〜V8 のチェック結果を含む) |

### 1.3 MCP サーバー(`cognatesync_mcp`)

- 起動: `cognatesync mcp` または `cognatesync-mcp`(stdio)。常駐サーバー不要
- MCP SDK 2.4 の `MCPServer` を使用
- **agent mode 7ツール**(仕様案 §9.2): `session_start` / `lookup_term` / `classify_string` / `register_ui_string` / `audit_working_tree` / `precommit_check` / `report_violations`
- 応答は英語のみ。日本語資産・override・APIキーを返さない(P4)。CLI と同じ core 関数を呼ぶ
- `register_ui_string` は英語のソースメッセージカタログへの登録のみ(翻訳は行わない)

### 1.4 CLI 追加

- `cognatesync serve`(サーバー起動)
- `cognatesync job list` / `cognatesync job status <id>`
- `cognatesync mcp`(stdio MCP サーバー)
- `cognatesync spec`(日本語仕様 → 英語実装手順書 + メッセージ/用語資産の更新)

### 1.5 `spec` コマンド(日本語仕様 → 英語詳細実装手順書)

- 入力: 日本語 Markdown 仕様(`--input`)。見出し・リスト・コードフェンスの構造を保持して翻訳
- 出力: 既定 `docs/instructions.en.md`。11 個の必須見出し(Scope and non-goals / Functional requirements / Screens and navigation / Data model / Application structure / Localization architecture / Message catalog references / Comment and docstring rules / Validation and error handling / Tests and acceptance checks / CognateSync packaging requirements)を出力
- 「」『』“”`` ` `` で囲まれた日本語文字列をメッセージ候補として抽出し、英語訳を `messages/en.yaml`、日本語原文を `messages/ja.yaml`(approved)へ登録(キーは `spec.message.mNNN`。既存の日本語本文と一致する場合は既存キーを再利用)
- `--terms <yaml>` で `{ja, en, identifier?}` の用語定義を追加可能(用語集へ draft で登録)
- 翻訳は `{placeholder}` の一致のみを検査(インラインコード内の日本語用語は翻訳対象)
- 承認済みの対象言語メッセージカタログは、以後の mirror で人手確定訳として優先利用される(上書きしない)

### 1.6 人手確認・override

- `.cognatesync/overrides/<lang>.yaml` を追加。`OverrideFile` / `OverrideEntry` モデル
- `mirror` は override を最優先で適用(保護トークン検査あり)。適用時は台帳 status を `approved`、origin を `engine=override` に記録
- Web の `/web/units` に各ユニットの訳文編集フォーム(override 保存)と承認ボタンを追加。ダッシュボードに audit/mirror/verify/package の実行ボタンを追加
- POST `/web/units/{id}/override` / `/web/units/{id}/approve`

### 1.7 Docker(D17)

- 単一イメージ `Dockerfile` を追加。Python 3.12 + Node.js 26 LTS + TypeScript + Flask/pytest + CognateSync CLI/server/MCP を包含
- LLM 重み・API キー・ユーザー資産は含めない。`/workspace` に L1 リポジトリをマウントして使用
- ビルド確認済み: `docker build -t cognatesync:m2 .` → コンテナ内で `cognatesync --version`、`node --version`、`tsc --version`、`status`、`serve` + `/v1/health` を確認

### 1.8 Playwright による V6 ブラウザ検査(D8)

- `checks.v6_browser`(command / url / expect_text / timeout_seconds / executable_path)を追加
- V6 / V7 で、設定時のみ Playwright Chromium を起動してページを開き、日本語文字の存在と `expect_text` の表示を確認
- 実機デモ(サンプル Flask アプリ、日本語ミラー、google-chrome)で合格を確認。`v6_commands` のみの構成も従来どおり動作

## 2. デモ結果(2026-12-20、Python 参考構成 + PLaMo 3 Translate)

```text
/v1/health   -> {"status":"ok","version":"0.1.0"}
/v1/project  -> sample-inventory / terms=2 / messages en=4, ja=4
jobs: audit -> succeeded, mirror -> succeeded, verify -> succeeded, package -> succeeded
/v1/reports  -> mirror-ja.json, package-ja.json, verify-ja-deploy.json, verify-ja-predeploy.json
/v1/manifest -> man_01MA7F1TPQFP78V6NF9DK1JZAV (ja, V0〜V8)
web          -> / , /web/jobs , /web/units , /web/assets , /web/reports すべて 200
MCP          -> initialize 応答(protocolVersion 2025-06-18, serverInfo cognatesync)

spec         -> 9ブロック翻訳、メッセージ2件追加(We're running low on stock. / Saving failed. Please try again.)
override     -> Web から override 登録(HTTP 303)後、mirror ジョブ succeeded(overridden=1, catalog_approved=2)
verify/package -> succeeded(override 反映後の L3 を生成)
docker       -> cognatesync:m2 ビルド成功、コンテナ内 CLI / node v26.15.1 / tsc 7.1.2 / serve 動作確認
playwright   -> V6 ブラウザ検査(google-chrome)合格
```

## 3. テスト

- **116 tests passed**(Node.js パイプライン統合テスト、Playwright ブラウザ検査を含む)、ruff クリーン
- M2 追加テスト: ジョブストア/ワーカー 6 件、REST API/Web 7 件、MCP ツール 6 件、CLI 2 件、spec 2 件、mirror override 1 件、V6 ブラウザ 1 件

## 4. 設計メモ

- ジョブワーカーは単一(資産ファイルの並行更新を避ける)。並列度制御は将来の課題
- `/v1` の認証は任意トークン。Web 画面は既定 localhost 前提でトークン保護対象外(外部公開時は前段で認証・TLS が必要)
- 実行中ジョブの協調キャンセルは未実装(queued のみキャンセル可能)
- MCP は常駐サーバーに依存せず、stdio で core を直接呼ぶ
- Web 管理画面は表示とジョブ投入まで(override 登録・翻訳確認・再生成指示の UI は残)

## 5. M2 残項目・制限

1. ジョブの並列度制御・実行中キャンセル・ログ詳細(現状は単一ワーカー、queued のみキャンセル可)
2. MCP operator mode(任意)
3. 30件試験の準備、D5 人間評価、D12(反復上限 R)確定(M3)
4. Windows(Docker)での再現確認
5. TS/JS アダプターの AST 化(tree-sitter 等)
6. `spec` のセクション自動合成の高度化(現状、一部の必須見出しは Functional requirements を参照する)
7. Web 管理画面の翻訳確認フローは最小限(override 登録・承認・ジョブ投入)。翻訳履歴・差分表示等は将来

## 6. 次のステップ

- M2 残: `spec` コマンド、Dockerfile、Web UI の確認/override 機能
- M3 準備: 30件の題材・仕様書、試験手順、統計スクリプト
