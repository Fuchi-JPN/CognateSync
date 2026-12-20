# CognateSync 利用ガイド

- **版**: 2026-12-20
- **対象**: Linux サーバー上で CognateSync を使い、一般的な AI コーディングエージェントと Web 管理画面(日本語)でアプリケーションを構築したい方
- **関連**: `README.md`、`docs/plan/CognateSync仕様案_20261220.md`、`docs/plan/CognateSync開発報告書_20261220.md`

---

## 0. このガイドでできること

1. Linux サーバーに CognateSync をセットアップする
2. 任意の Web アプリケーションの**日本語仕様書**を書き、英語の実装手順書に変換する
3. AI コーディングエージェントに **L1(英語正本)** を実装させる
4. 監査(audit)を通し、日本語ミラー(L2)を生成する
5. **日本語の Web 管理画面**で翻訳を確認・修正・承認し、検証(V0〜V8)とパッケージ(L3)を行う
6. L3(日本語デプロイ)を配布・実行する

### 重要な前提

- **英語正本(L1)が唯一のソース**です。エージェントは L1 の英語コードだけを編集します
- 日本語は、仕様書・Web 管理画面・翻訳レビュー・L3 で使います
- 参照スタックは **Python(Flask + Jinja2)** と **Node.js(Express + Nunjucks + TypeScript)** の 2 つです
- 対応するソースは Python / Jinja2 / TypeScript・JavaScript / Nunjucks・HTML テンプレートです。それ以外の言語・フレームワークは未対応です(拡張は可能)
- 外部 SaaS は使いません。翻訳は OpenAI 互換 API(参照構成: PLaMo 3 Translate 31B MLX-4bit)を使います
- **L2 / L3 は手で編集しません**。L1 を直し、mirror / verify / package を再実行します

---

## 1. CognateSync の全体像

```
日本語仕様書 (docs/spec_ja.md)
        │  cognatesync spec
        ▼
英語実装手順書 (docs/instructions.en.md) + メッセージ資産
        │  AI コーディングエージェントが実装
        ▼
L1: 英語正本 (カレントディレクトリ)
        │  cognatesync rules / audit / gate --stage precommit
        │  cognatesync mirror
        ▼
L2: 日本語ミラー (../<repo>-ja-mirror/)
        │  cognatesync verify (V0〜V6)
        │  cognatesync package (V0〜V6 再検証 + L3 生成 + V7〜V8)
        ▼
L3: 日本語デプロイ (../<repo>-ja-deploy/) + cognatesync-manifest.json
```

### 3 つのツリー

| ツリー | 場所 | 役割 |
|---|---|---|
| **L1** | プロジェクトのルート | 英語正本。ここだけを編集する |
| **L2** | `../<repo>-ja-mirror/` | 日本語ミラー。翻訳・検証用(編集しない) |
| **L3** | `../<repo>-ja-deploy/` | 日本語デプロイ。配布・実行用(編集しない) |

### 検証レベル

| ID | 名称 | 内容 |
|---|---|---|
| V0 | 資産整合 | スキーマ、ID、参照、メッセージカタログ、ミラーの存在 |
| V1 | 翻訳網羅 | 全ユニットが翻訳済み、review-required なし、メッセージキー網羅 |
| V2 | 保護トークン | `{placeholder}`、テンプレートのプレースホルダ、バッククォートのコードを保持 |
| V3 | 用語集 | 原文に用語が現れたら訳文に訳語が含まれる |
| V4 | 構造等価 | Python AST(docstring 除く)、テンプレート構造、TS/JS はコメント除去後コード一致 |
| V5 | ビルド・テスト | 設定したコマンドが L1 と L2 で成功 |
| V6 | 日本語 GUI | 設定した GUI チェックが L2(日本語)で成功(任意で実ブラウザ) |
| V7 | デプロイ整合 | L3 に `.cognatesync` なし、追跡注記なし、manifest 有効、ビルド/テスト/GUI 成功 |
| V8 | 来歴 | manifest のハッシュがソースツリー・用語集・台帳・エンジン設定と一致 |

`mirror` は監査不合格だと拒否されます。`package` は V0〜V6 が不合格だと L3 を作りません。

---

## 2. Linux サーバーの準備

### 2.1 必要なもの

- Python 3.12+
- Git
- Node.js 26.x LTS と `tsc`(Node.js スタックを使う場合)
- Google Chrome または Playwright Chromium(V6/V7 の実ブラウザチェックを使う場合)
- 翻訳エンジン(OpenAI 互換 API。参照構成: PLaMo 3 Translate 31B MLX-4bit)
- ネットワーク: 翻訳エンジンのエンドポイントに到達できること

### 2.2 インストール

```sh
git clone <CognateSync のリポジトリ> ~/src/CognateSync
cd ~/src/CognateSync
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
cognatesync --help
```

- Node.js スタックを使う場合は、Node.js 26 の `bin` を `PATH` に追加し、`tsc` が使えるようにします
- 実ブラウザチェックを使う場合は Playwright と Chromium(または Google Chrome)を準備します

### 2.3 翻訳エンジンの設定

環境変数に API キーを入れます(キーは config に書かない):

```sh
export PLAMO_API_KEY=...        # config の translation.api_key_env で指定した名前
```

翻訳エンジンの設定は各プロジェクトの `.cognatesync/config.yaml` に書きます(下記 3.2)。

### 2.4 Docker(任意)

同梱の Dockerfile でイメージを作れます:

```sh
docker build -t cognatesync:m2 .
docker run --rm -v /path/to/l1:/workspace cognatesync:m2 status
docker run --rm -p 8000:8000 -v /path/to/l1:/workspace cognatesync:m2 serve --host 0.0.0.0 --port 8000
```

イメージには Python 3.12、Node.js 26、TypeScript、Flask、pytest、CognateSync CLI/サーバー/MCP が含まれます。LLM の重み・API キー・ユーザー資産は含まれません。

---

## 3. プロジェクトを作る

### 3.1 ディレクトリと初期化

```sh
mkdir ~/apps/my-app
cd ~/apps/my-app
git init
cognatesync init --stack python-flask --hooks
```

- `--stack` は `python-flask` または `node-express`
- `--hooks` は git の pre-commit に `cognatesync gate --stage precommit` を仕込みます
- `init` は `.cognatesync/` を作ります(config、用語集、en/ja のメッセージカタログ)

### 3.2 `.cognatesync/config.yaml` を編集する

`init` 直後は翻訳エンジンの endpoint / model / api_key_env が空です。必ず設定します。

```yaml
schema_version: 1
project_id: proj_...              # 変更しない
name: my-app
source_lang: en
target_langs:
  - ja
reference_stack: python-flask    # python-flask | node-express
i18n:
  function: t
  catalog_dir: locales
translation:
  engine: openai_compatible
  endpoint: http://<翻訳エンジンのホスト>:1234/v1
  model: plamo-3-translate-31b-MLX-4bit
  api_key_env: PLAMO_API_KEY
  params:
    mode: plamo_chat_template
    temperature: 0
    max_tokens: 1024
    stop:
      - "<|plamo:tag|>"
      - "<|plamo:bos|>"
checks:
  v5_commands:
    - python -m pytest -q tests
  v6_commands:
    - python -m pytest -q tests/test_gui.py
  # 任意: 実ブラウザチェック
  # v6_browser:
  #   command: python -m flask --app app run --port 5055
  #   url: http://127.0.0.1:5055/
  #   expect_text: ["..."]
  #   timeout_seconds: 30
  #   executable_path: /usr/bin/google-chrome
```

- `params.mode: plamo_chat_template` は PLaMo 3 Translate 用の `chat_template_kwargs`(target_lang / source_lang / glossary / context)を送ります
- `checks.v5_commands` は L1/L2/L3、`checks.v6_commands` は L2/L3 で `COGNATESYNC_LANG` を設定して実行されます
- `checks.v6_browser` はサーバーを起動し、Playwright で URL を開き、日本語が含まれることと `expect_text` を確認します

### 3.3 AGENTS.md を生成する

```sh
cognatesync rules
```

- プロジェクトルートに `AGENTS.md` が生成されます(エージェントが読むルール)
- config や用語集を変更したら、必ず `cognatesync rules` を再実行します(古いと CS-A006 になります)

### 3.4 状態確認

```sh
cognatesync status
```

---

## 4. 仕様書を書く・英語手順書を作る

### 4.1 仕様書の書き方

`docs/spec_ja.md` に日本語 Markdown で書きます。推奨する見出し:

```markdown
# アプリ名 仕様書

## 1. 目的とスコープ
## 2. 画面
## 3. データモデル
## 4. ルールとアルゴリズム(または機能要件)
## 5. ルート
## 6. バリデーション
## 7. 永続化
## 8. 受入条件
## 9. E2Eテストシナリオ
## 10. 非機能要件
## 11. メッセージ一覧(この順で登録する)
```

### 4.2 メッセージの書き方(重要)

- UI に表示する文言は **「」** で囲みます(『』や“”も対象)
- **「」は仕様全体の出現順**に `spec.message.m001`、`m002`… として登録されます
- UI 文言以外を「」で囲むと、それもメッセージとして登録されてしまいます。**UI 文言は「メッセージ一覧」にまとめ、他の場所では「」を使わない**のがおすすめです
- `{count}` などのプレースホルダは翻訳でも保持されます(V2 で検証)
- **バッククォート `` ` `` はコードとして扱われ、メッセージには抽出されません**(翻訳時も保護されます)。コード・ルート・識別子はバッククォートで書いてください
- 日本語を含むバッククォートもメッセージにはなりません

例:

```markdown
## 11. メッセージ一覧(この順で登録する)

1. 「タスク名を入力してください。」
2. 「{count}件のタスクを表示しています。」
```

### 4.3 用語集(任意)

用語を固定したい場合は YAML を用意します:

```yaml
terms:
  - ja: 品目
    en: item
    identifier: item
    note: ""
```

### 4.4 英語手順書を生成する

```sh
cognatesync spec --input docs/spec_ja.md
# 用語も登録する場合
cognatesync spec --input docs/spec_ja.md --terms docs/terms.yaml
```

- 出力: `docs/instructions.en.md`(英語実装手順書)
- メッセージは `.cognatesync/messages/en.yaml`(英語、draft)と `ja.yaml`(日本語、approved)に登録されます
- 仕様書を変更して不要なメッセージを消した場合は `cognatesync spec --input docs/spec_ja.md --prune` で stale な `spec.message.*` を削除できます
- 生成後は `cognatesync rules` を再実行します(用語集が変わると AGENTS.md が stale になるため)

### 4.5 追加の UI 文言を登録する

仕様書にないラベル・ボタン名などは、エージェント(または人)が英語で登録します:

```sh
cognatesync glossary add-message --key button.save --text "Save"
cognatesync glossary add-message --key app.title --text "Task Manager"
```

- 英語(ソース)カタログに追加されます。日本語は mirror が翻訳します
- キーはドット区切りの識別子(例 `button.save`、`label.title`)
- 使われているキー・未解決キー・未使用キーの確認: `cognatesync glossary extract`

---

## 5. AI コーディングエージェントと実装する

### 5.1 基本方針

- エージェントには **L1(英語正本)だけ** を編集させます
- エージェントは `AGENTS.md` と `docs/instructions.en.md` を読んで実装します
- ユーザー向け文言は **すべて `t("key")`** 経由。ハードコードは監査違反(CS-A001)です
- コメント・docstring は英語(CS-A002)
- `t()` のキーは**リテラル**にします(`t(variable)` は CS-A005)
- L2 / L3 は編集させません
- 実装後は `cognatesync rules` → `cognatesync audit` → `cognatesync gate --stage precommit` を実行し、違反を直させます

### 5.2 MCP サーバー(推奨)

CognateSync は stdio の MCP サーバーを提供します。MCP 対応のコーディングエージェント(Claude Code / Codex / DSH / Cursor など)から利用できます。

```sh
cognatesync mcp        # または cognatesync-mcp
```

- 作業ディレクトリ(cwd)を **L1 リポジトリのルート**にします
- クライアント設定の例:

```json
{
  "mcpServers": {
    "cognatesync": {
      "command": "cognatesync-mcp",
      "cwd": "/home/you/apps/my-app"
    }
  }
}
```

- 提供ツール(応答は英語のみ。日本語資産は返しません):

| ツール | 用途 |
|---|---|
| `session_start` | 英語のルール、用語、許可パス、制約を返す(最初に呼ぶ) |
| `lookup_term` | 英語の用語・識別子候補を引く |
| `classify_string` | 文字列を translate / skip / review-required に分類 |
| `register_ui_string` | 英語の UI 文言をソースカタログに登録 |
| `audit_working_tree` | 英語ツリーを監査し、英語の違反を返す |
| `precommit_check` | 高速な pre-commit 監査 |
| `report_violations` | 詳細な違反レポート |

MCP を使わないエージェントでも、`AGENTS.md` / `docs/instructions.en.md` を読ませ、シェルで `cognatesync` コマンドを実行させれば同じ流れで進められます。

### 5.3 エージェントへの依頼例(日本語)

```
このリポジトリは CognateSync の L1(英語正本)です。
1. AGENTS.md と docs/instructions.en.md を読んでください。
2. 仕様に従って英語で実装してください。
3. ユーザー向けの文言は必ず t("key") を使い、新しい文言は
   .cognatesync/messages/en.yaml に英語で登録してください
   (cognatesync glossary add-message を使用)。
4. コメントと docstring は英語で書いてください。
5. 実装が終わったら次を実行し、違反をすべて直してください:
   cognatesync rules
   cognatesync audit
   cognatesync gate --stage precommit
6. L2/L3 と .cognatesync の台帳は編集しないでください。
```

### 5.4 エージェントが守るべき実装ルール(詳細)

- **メッセージ**: UI 文言は `t("key")`。テンプレートでは `{{ t("key") }}`。テンプレートのテキストノードに英語を直接書くと CS-A001(1 語でも検出)
- **動的キー禁止**: `t(action.label)` は不可。ラベルを先に `t("action.fold")` などで訳して変数に入れる
- **インライン `<script>` は不可**: テンプレート内のインラインスクリプトは CS-A101。UI 文言はメッセージカタログへ
- **テスト**: `pytest` / `node:test`。**英語と日本語の両方(`COGNATESYNC_LANG=en/ja`)で通る**こと。メッセージは `t("key")` で比較し、HTML と比較するときは `markupsafe.escape` を使う(翻訳にアポストロフィが入るため)。エラーの 404 がプレーンテキストかテンプレートかに依存しない
- **Nunjucks**: 空配列は真なので `{% if items|length > 0 %}` を使う
- **テスト容易性**: 操作要素に `data-testid`、状態確認用に JSON API(例 `/api/state`)を付ける
- **マーカー**(どうしても翻訳対象外にしたいとき): `# cognate:skip`(Python)、`// cognate:skip` / `/* cognate:skip */`(TS/JS)、`{# cognate:skip #}` / `<!-- cognate:skip -->`(テンプレート)。乱用しない

### 5.5 L1 の実行時カタログ(`locales/en.json`)を用意する

L1 アプリは `locales/{lang}.json` を読みます。L2/L3 の `ja.json` は mirror が生成しますが、**L1 の `en.json` は自分で生成**する必要があります(カタログの内容は `spec` と `add-message` で増えます)。

```sh
python - <<'PY'
import json
from pathlib import Path
import yaml

data = yaml.safe_load(Path(".cognatesync/messages/en.yaml").read_text(encoding="utf-8"))
payload = {"messages": [{"key": m["key"], "text": m["text"]} for m in data["messages"]]}
Path("locales").mkdir(exist_ok=True)
Path("locales/en.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(f"wrote locales/en.json ({len(payload['messages'])} messages)")
PY
```

- `spec` や `add-message` でメッセージを追加したら再実行します
- `locales/en.json` は L1 のアプリケーションコードから参照される通常のファイルです(監査・翻訳の対象外)

### 5.6 実装のループ

```sh
cognatesync rules                 # AGENTS.md 更新
cognatesync audit                 # 違反を確認(終了コード 4 = 違反)
cognatesync audit --json          # 機械可読
cognatesync gate --stage precommit
```

- `audit` が 0 件になるまで直します
- 監査コード: CS-A001(ハードコード)、CS-A002(非英語コメント)、CS-A003(未解決キー)、CS-A004(不正マーカー)、CS-A005(動的キー)、CS-A006(AGENTS.md stale)、CS-A101(未対応構文・インラインスクリプト)

---

## 6. 翻訳と日本語化(mirror)

```sh
export PLAMO_API_KEY=...
cognatesync mirror
```

- L2(`../<repo>-ja-mirror/`)を生成します
- コメント・docstring・テンプレート・メッセージを翻訳し、台帳(`.cognatesync/units/ledger.yaml`)を更新します
- 生成物: `locales/ja.json`、`.cognatesync/mirror/units.json`
- 未変更のユニットは再利用され、変更・追加分だけ翻訳されます
- 監査不合格のままでは実行できません

### 6.1 翻訳の確認と修正

翻訳は**人間が確認・承認**できます。方法は 2 つ:

1. **Web 管理画面**の「翻訳ユニット」(`/web/units`)で、訳文を編集して「override 保存」、または「承認」
2. **承認済みカタログ**: 対象言語のメッセージカタログ(`.cognatesync/messages/ja.yaml`)に `status: approved` のエントリを入れる。mirror は承認済みの対象言語カタログを優先します

```yaml
# .cognatesync/messages/ja.yaml の例(既存キーの訳文を差し替える)
messages:
  - key: button.call
    text: コール
    placeholders: []
    status: approved
```

- オーバーライドは `.cognatesync/overrides/<lang>.yaml` に保存され、次回の mirror で最優先されます
- 修正後は `cognatesync mirror` を再実行します
- 用語の一貫性は V3(用語集)で検査されます

### 6.2 翻訳の品質チェックのコツ

- 仕様書の「メッセージ一覧」に日本語を書いておくと、その日本語が**承認済み**として登録されるため、UI の主要文言は安定します
- 追加メッセージ(英語から翻訳)は用語の誤訳が起きやすいので、Web 管理画面で確認し、必要なら override / 承認済みカタログで直します
- ポーカー用語の例: `call` → 「コール」、`river` → 「リバー」、`pot` → 「ポット」、`one pair` → 「ワンペア」

---

## 7. Web 管理画面(日本語)の使い方

### 7.1 起動

L1 リポジトリのルートで:

```sh
cognatesync serve
# 既定: http://127.0.0.1:8000
cognatesync serve --port 8080
cognatesync serve --port 8000 --token SECRET   # /v1 に Bearer 認証
```

- サーバーは **L1 ワークスペース**で起動します
- 画面は日本語です
- **Web 画面自体には認証がありません**(`--token` は `/v1` API のみ)。ローカルホスト用です

### 7.2 サーバーへの安全な接続(Linux サーバー運用)

サーバー上で `cognatesync serve` を起動し、手元の PC から SSH ポート転送で接続するのが安全です:

```sh
# 手元の PC で
ssh -L 8000:127.0.0.1:8000 user@linux-server
# ブラウザで http://127.0.0.1:8000/ を開く
```

- 外部に公開する場合は、リバースプロキシで認証・TLS を付けてください(直接公開しない)
- API を使う場合は `Authorization: Bearer <token>` を付けます

### 7.3 画面一覧

| 画面 | URL | できること |
|---|---|---|
| 概要 | `/` | プロジェクト情報、用語数、メッセージ数、ユニット状態、manifest、最近のジョブ、`audit` / `mirror` / `verify` / `package` のワンクリック実行 |
| ジョブ | `/web/jobs` | ジョブの一覧と投入(種別・言語)、状態・時刻・エラー確認 |
| ジョブ詳細 | `/web/jobs/{id}` | パラメータと結果(サマリー)の確認 |
| 翻訳ユニット | `/web/units` | ユニット一覧、訳文の編集(override 保存)、承認 |
| 対訳資産 | `/web/assets` | 用語集とメッセージカタログ(en/ja)の閲覧 |
| レポート | `/web/reports` | 検証レポート(V0〜V8 の PASS/FAIL と詳細)の閲覧 |

### 7.4 ジョブの実行

- 概要画面のボタン、または `/web/jobs` のフォームから実行します
- 種別: `audit` / `mirror` / `verify` / `package`
- 言語: 通常は `ja`(空欄なら最初の対象言語)
- 単一ワーカーで順番に実行されます
- 状態: `queued` / `running` / `succeeded` / `failed` / `unsupported` / `review-required` / `canceled`
- `mirror` が review-required を返した場合は、`/web/units` で確認・承認します
- ジョブのキャンセルは Web 画面にはありません。REST API を使います:

```sh
curl -X POST \
  -H "Authorization: Bearer $COGNATESYNC_SERVER_TOKEN" \
  http://127.0.0.1:8000/v1/jobs/<job_id>/cancel
```

### 7.5 翻訳のレビューと承認

1. `/web/jobs` で `mirror` を実行(または CLI で `cognatesync mirror`)
2. `/web/units` を開く
3. 訳文を確認し、修正する場合はテキストエリアを編集して「override 保存」
4. 問題なければ「承認」を押す
5. `mirror` を再実行し、`verify` → `package` へ進む

- 「override 保存」は `.cognatesync/overrides/<lang>.yaml` に保存され、そのユニットを承認済みにします
- 「承認」は台帳の状態を approved にします
- 翻訳の確認は**対象言語の最初の言語**(既定 `ja`)が対象です

### 7.6 対訳資産とレポート

- `/web/assets`: 用語集の一覧と、言語別のメッセージカタログ(キー、本文、プレースホルダ、状態)を閲覧できます(読み取り専用)
- `/web/reports`: `.cognatesync/reports/` のレポートを表示します。V0〜V8 のチェック結果(PASS/FAIL)と詳細を確認できます

### 7.7 Web 画面でできないこと

- `spec` の実行、config の編集、用語集の追加、メッセージカタログの編集、ジョブのキャンセル
- これらは CLI(`cognatesync spec` / `glossary` / `job`)または REST API を使います

### 7.8 REST API(自動化向け)

- `/v1/health`、`/v1/project`、`/v1/assets/glossary`、`/v1/assets/messages`、`/v1/units`、`/v1/reports`、`/v1/reports/{name}`、`/v1/manifest`、`/v1/jobs`(POST/GET)、`/v1/jobs/{id}`、`/v1/jobs/{id}/cancel`
- OpenAPI: `/docs`、`/openapi.json`
- 認証: `--token` / `COGNATESYNC_SERVER_TOKEN` を設定した場合、`/v1` に `Authorization: Bearer <token>` が必要(`/v1/health` は除く)
- ジョブ作成は `idempotency_key` に対応しています

```sh
curl -X POST http://127.0.0.1:8000/v1/jobs \
  -H "Authorization: Bearer $COGNATESYNC_SERVER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"type":"mirror","language":"ja","idempotency_key":"mirror-1"}'
```

---

## 8. 検証とデプロイ

### 8.1 検証

```sh
cognatesync verify                 # predeploy: V0〜V6
cognatesync verify --suite all     # deploy も含む
```

- V5 は `checks.v5_commands` を **L1 と L2** で実行します
- V6 は `checks.v6_commands` と `checks.v6_browser` を **L2** で実行します
- 結果は `.cognatesync/reports/verify-<lang>-predeploy.json` などに保存されます

### 8.2 ゲート(まとめて確認)

```sh
cognatesync gate --stage precommit   # 高速監査
cognatesync gate --stage full        # audit → mirror → verify(V0〜V6)して package 可否を返す
```

### 8.3 パッケージ(L3 生成)

```sh
cognatesync package
```

- V0〜V6 を再検証し、合格した場合だけ L3(`../<repo>-ja-deploy/`)を生成します
- L3 には `.cognatesync` は含まれず、`cognatesync-manifest.json` が含まれます
- V7(L3 整合)と V8(来歴)を実行します

### 8.4 確認

```sh
cognatesync report     # manifest と保存済みレポート
cognatesync status
```

### 8.5 L3 の実行例

```sh
cd ../my-app-ja-deploy
python -m flask --app app run --port 8080
# または Node.js スタック
# npm install は不要(node_modules は L3 に同梱)
```

---

## 9. 任意のアプリケーションに対応させる

### 9.1 対応スタックとファイル

| スタック | ソース解析 | テンプレート | テスト |
|---|---|---|---|
| `python-flask` | Python(`.py`) | Jinja2(`.html` など) | pytest |
| `node-express` | TypeScript / JavaScript(`.ts` `.tsx` `.js` `.jsx` `.mjs` `.cjs`) | Nunjucks(`.njk` など) | `tsc` + `node --test` |

- これ以外の言語・フレームワークは現時点で未対応です(抽出アダプターの追加が必要)
- テンプレート内のインライン `<script>` は未対応です(CS-A101)。UI 文言はメッセージカタログへ
- python-flask スタックでは `.js` は走査対象外です。クライアント側 JS に UI 文言を置かないか、node-express スタックを使ってください

### 9.2 チェックの設定

```yaml
checks:
  v5_commands:
    - python -m pytest -q tests
  v6_commands:
    - python -m pytest -q tests/test_gui.py
  v6_browser:
    command: python -m flask --app app run --port 5055
    url: http://127.0.0.1:5055/
    expect_text: ["..."]
    timeout_seconds: 30
    executable_path: /usr/bin/google-chrome
```

- `v5_commands` はビルド + ユニットテスト(L1/L2/L3)
- `v6_commands` は GUI テスト(L2/L3)
- `v6_browser` は実ブラウザのスモークチェック(任意)
- コマンドは L1/L2/L3 それぞれのルートで実行され、`COGNATESYNC_LANG` が設定されます
- テストは **en/ja の両方**で通るように書きます(文言比較は `t()`、HTML 比較は `markupsafe.escape`)

### 9.3 実ブラウザの E2E を追加する

- `v6_browser` は「ページが開いて日本語が含まれるか + expect_text」のスモークです
- 操作を伴う E2E は、`v6_commands` に Playwright のテスト(例 `python -m pytest -q e2e`)を追加するか、別スクリプトで L3 に対して実行します

### 9.4 Node.js スタックの注意

- プロジェクトで `npm install` して `node_modules` を用意します
- mirror / package は `node_modules` を L2/L3 に同梱します
- `tsc` を `PATH` に用意します(Node.js 26 LTS + TypeScript)

---

## 10. トラブルシューティング

| 症状 | 原因と対処 |
|---|---|
| `audit` が CS-A001 | ハードコードされた自然言語。`t("key")` にし、`glossary add-message` で登録。テンプレートの 1 語ラベルも検出されます |
| CS-A002 | 非英語のコメント/docstring。英語にするか `cognate:skip` |
| CS-A003 | 未解決のメッセージキー。`glossary add-message` で追加 |
| CS-A004 | 不正なマーカー。`cognate:skip` / `cognate:translate` / `cognate:id=cs_<ULID26>` の形式に |
| CS-A005 | 動的キー `t(variable)`。リテラルキーに。ラベルは先に `t("key")` で訳す |
| CS-A006 | AGENTS.md が古い。`cognatesync rules` を実行 |
| CS-A101 | 未対応構文・インラインスクリプト。テンプレートの `<script>` を外し、UI 文言はカタログへ |
| `mirror` が実行できない(終了コード 4) | 監査不合格。`cognatesync audit` で修正 |
| V1 で review-required | `/web/units` で確認・override・承認 → `mirror` 再実行 |
| V5 でテスト失敗 | L1 と L2 の両方で実行されます。en/ja 両対応、エスケープ、404 応答の違いを確認 |
| V6 でブラウザ失敗 | `v6_browser.command` の起動・ポート・URL、Chrome のパス、タイムアウトを確認 |
| 翻訳が失敗(終了コード 6) | エンジンの endpoint / model / API キー環境変数、PLaMo の params(`mode` など)を確認 |
| `package` が L3 を作らない(終了コード 5) | V0〜V6 のいずれかが不合格。`/web/reports` または `cognatesync report` で確認 |
| Web 画面にアクセスできない | `serve` の host / port、SSH トンネル、ファイアウォールを確認 |
| `/v1` が 401 | `--token` / `COGNATESYNC_SERVER_TOKEN` と `Authorization: Bearer` を確認 |
| YAML のパースエラー | config・カタログ・用語集のインデントと引用符を確認 |
| Node.js のテストが依存不足 | プロジェクトで `npm install`、`tsc` が PATH にあるか確認 |
| 日本語の訳が不自然 | `/web/units` で override / 承認、または承認済みカタログで差し替え → `mirror` 再実行 |

---

## 11. 運用・セキュリティ

- **API キーは環境変数**で渡し、config やリポジトリに書かない
- **Web 画面は認証なし**。`127.0.0.1` で起動し、SSH トンネルで使う。公開時はリバースプロキシで認証・TLS を付ける
- **L2 / L3 は編集しない**。L1 を直して再生成する
- **`.cognatesync/` の台帳・オーバーライドは手で壊さない**。Web 画面または CLI を使う
- **バックアップ**: L1 のリポジトリと `.cognatesync/`、必要なら L3 をバックアップする
- **翻訳エンジン**: 外部 SaaS は使わず、ローカルの OpenAI 互換エンドポイントを設定する
- **ジョブ**: 単一ワーカーで順番に実行されます。長時間の mirror はキューに積まれます
- **AGENTS.md / レポート**: `AGENTS.md` は `rules` で再生成。レポートは `.cognatesync/reports/` に蓄積されます

---

## 12. 付録

### 12.1 コマンド早見表

| コマンド | 目的 |
|---|---|
| `cognatesync init --stack python-flask --hooks` | 初期化・フック導入 |
| `cognatesync spec --input docs/spec_ja.md [--terms terms.yaml] [--prune]` | 日本語仕様 → 英語手順書・メッセージ登録 |
| `cognatesync rules [--check]` | AGENTS.md 生成・確認 |
| `cognatesync glossary lookup/add-term/add-message/list/extract` | 用語・メッセージの管理 |
| `cognatesync audit [--json] [--fast]` | 監査 |
| `cognatesync gate --stage precommit|full` | ゲート |
| `cognatesync mirror [--lang ja] [--out ...]` | L2 生成 |
| `cognatesync verify [--suite predeploy|deploy|all]` | V0〜V8 検証 |
| `cognatesync package [--lang ja]` | L3 生成 + manifest + V7/V8 |
| `cognatesync report` / `status` | レポート・状態 |
| `cognatesync serve [--host 127.0.0.1] [--port 8000] [--token ...]` | REST + Web 管理画面 |
| `cognatesync job list|status <id>` | ジョブ確認 |
| `cognatesync mcp` | MCP サーバー(stdio) |

### 12.2 終了コード

| コード | 意味 |
|---|---|
| 0 | 成功 |
| 1 | 一般エラー |
| 2 | 入力・設定エラー |
| 3 | 未対応構文 |
| 4 | 監査違反 |
| 5 | 検証失敗 |
| 6 | 翻訳エンジン障害 |
| 7 | ジョブ制御エラー |

### 12.3 マーカー

- `# cognate:skip`(Python)/ `// cognate:skip` / `/* cognate:skip */`(TS/JS)/ `{# cognate:skip #}` / `<!-- cognate:skip -->`(テンプレート)
- `# cognate:translate`(曖昧な文字列を翻訳対象に)
- `# cognate:id=cs_<ULID26>`(翻訳ユニット ID を明示)

### 12.4 参考ドキュメント

- `README.md`: コマンド・設定・検証の概要
- `docs/plan/CognateSync仕様案_20261220.md`: 仕様
- `docs/plan/CognateSyncアーキテクチャ検討_20261215.md`: アーキテクチャ
- `docs/plan/CognateSync開発報告書_20261220.md`: 開発報告(実験結果・不具合対応)
- `docs/m3/realistic_e2e_report.md`: 実用ケースの試験レポート
- `docs/m3/poker_cognatesync_report.md`: ポーカーゲームの実装レポート
- `docs/m3/p1_p2_improvements.md`: 監査・spec 改善の記録

---

## 付録: 最小クイックスタート(メモアプリ)

```sh
# 1. プロジェクト
mkdir ~/apps/memo && cd ~/apps/memo
git init
cognatesync init --stack python-flask --hooks
# .cognatesync/config.yaml の translation を設定し、AGENTS.md を生成
cognatesync rules

# 2. 仕様書を書く(docs/spec_ja.md)。メッセージは「」で「メッセージ一覧」にまとめる
cognatesync spec --input docs/spec_ja.md

# 3. エージェントに L1 を実装させる
#    - AGENTS.md と docs/instructions.en.md を読む
#    - 英語で実装、UI 文言は t()、コメントは英語
#    - 追加文言は glossary add-message
#    - 完了後に rules / audit / gate --stage precommit
#    - locales/en.json を生成

# 4. 監査
cognatesync audit

# 5. 日本語化
export PLAMO_API_KEY=...
cognatesync mirror

# 6. Web 管理画面でレビュー
cognatesync serve
# 手元: ssh -L 8000:127.0.0.1:8000 user@linux-server
# ブラウザ: http://127.0.0.1:8000/ → ジョブ → 翻訳ユニット → 承認

# 7. 検証とパッケージ
cognatesync verify
cognatesync package

# 8. L3 を実行
cd ../memo-ja-deploy
python -m flask --app app run --port 8080
```

これで、日本語仕様 → 英語正本 → 日本語ミラー → 日本語デプロイまでを、AI エージェントと Web 管理画面を使って一貫して進められます。
