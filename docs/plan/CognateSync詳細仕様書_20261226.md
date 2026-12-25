# CognateSync 詳細仕様書

- **版**: 2026-12-26(実装ベース)
- **対象実装**: CognateSync 0.1.0(2026-12-26 時点の最新コミット `0c579d6`、PR-13〜PR-16 反映)
- **関連文書**: `README.md`、`docs/plan/CognateSync仕様案_20261220.md`、`docs/plan/CognateSync開発報告書_20261220.md`、`docs/plan/CognateSync利用ガイド_20261226.md`

本書は、**現在の実装**を正として、設定・資産・抽出・監査・翻訳・ミラー・検証・パッケージ・CLI・サーバー・MCP の仕様を記述する。設計の背景や実験結果は開発報告書を参照。

---

## 1. 概要

### 1.1 目的

CognateSync は、英語正本(L1)を唯一のソースとして、日本語ミラー(L2)と日本語デプロイ(L3)を生成する監査可能な多言語ソース生成基盤である。

- L1 には英語のみを置く(コード・コメント・docstring・UI メッセージ)
- 翻訳対象はコメント・docstring・テンプレートの自然言語・メッセージカタログ
- 翻訳は台帳(ledger)で管理し、変更・移動・削除を再対応付けする
- 監査(audit)・検証(V0〜V8)・来歴(manifest)で品質を担保する
- 外部 SaaS を使わない(翻訳は OpenAI 互換 API)

### 1.2 3 つのツリー

| ツリー | 既定の場所 | 役割 |
|---|---|---|
| **L1** | プロジェクトルート | 英語正本。唯一の編集対象 |
| **L2** | `../<root.name>-<lang>-mirror/` | 翻訳済みミラー。検証用 |
| **L3** | `../<root.name>-<lang>-deploy/` | 翻訳済みデプロイ。配布用 |

### 1.3 用語

| 用語 | 意味 |
|---|---|
| Translation Unit | 翻訳対象の 1 単位。コメント・docstring・テンプレートのテキスト/属性・メッセージ。ID は `cs_<ULID26>` |
| Message Key | メッセージカタログのキー。`app.title` のようなドット区切り小文字 |
| Ledger | 翻訳ユニットの台帳(`.cognatesync/units/ledger.yaml`) |
| Override | 人間が確認した訳文。`.cognatesync/overrides/<lang>.yaml`。台帳より優先 |
| Mirror | L2 ツリー。翻訳反映済みのソース + 実行時カタログ |
| Manifest | パッケージの来歴情報(`manifest.json` / `cognatesync-manifest.json`) |
| Source catalog | 英語のメッセージカタログ(`.cognatesync/messages/en.yaml`) |
| Target catalog | 対象言語のメッセージカタログ(`.cognatesync/messages/<lang>.yaml`) |

---

## 2. パッケージ構成と依存関係

### 2.1 構成

```text
src/cognatesync_core/
  __init__.py            # __version__ = "0.1.0"
  ids.py                 # プレフィックス付き ULID、メッセージキー検証
  models.py              # Pydantic v2 strict モデル
  workspace.py           # .cognatesync のパス定義・探索
  config.py              # config の load/write/hash、canonical JSON
  placeholders.py        # {name} プレースホルダ抽出
  assets/                # glossary / messages / ledger / overrides
  extract/               # registry / python_adapter / typescript_adapter /
                         # treesitter_typescript / template_html /
                         # jinja2_adapter / nunjucks_adapter / template_select
  audit/                 # rules / markers / runner
  rules/agents_md.py     # AGENTS.md 生成・検査
  pipeline/              # units / rematch / tree
  translate/engine.py    # OpenAI 互換エンジン
  mirror/                # runner / source_edit
  verify/runner.py       # V0〜V8
  package/runner.py      # L3 生成・manifest
  gate/runner.py         # precommit / full
  report/                # schemas / store
  spec/runner.py         # 日本語仕様 → 英語手順書

src/cognatesync_cli/     # Click CLI(main.py + commands/*.py)
src/cognatesync_server/  # FastAPI + SQLite ジョブ + Web 管理画面
src/cognatesync_mcp/     # stdio MCP サーバー
tests/                   # unit / integration、fixtures(sample_l1 / sample_node)
experiments/             # 評価・M3・realistic 用スクリプト
docs/                    # 設計・報告・仕様
```

### 2.2 依存関係(pyproject.toml)

- 実行時: `click>=8.1`、`pydantic>=2.5`、`PyYAML>=6.0`、`Jinja2>=3.1`、`fastapi>=0.115`、`uvicorn>=0.30`、`python-multipart>=0.0.9`、`mcp>=2.0`、`pathspec>=0.12`、`tree-sitter>=0.27,<0.28`、`tree-sitter-typescript>=0.23,<0.24`
- 開発時: `pytest>=8`、`ruff>=0.4`、`flask>=3`、`httpx>=0.27`
- Python >= 3.12
- コンソールスクリプト: `cognatesync`、`cognatesync-mcp`
- ruff: line-length 100、対象 py312、select E/F/I/UP/B(E501 は無視)

---

## 3. ワークスペースとファイル

### 3.1 L1 のレイアウト

```text
<root>/
  .cognatesync/
    config.yaml            # プロジェクト設定
    glossary.yaml          # 用語集
    messages/
      en.yaml              # 英語メッセージカタログ(ソース)
      ja.yaml              # 日本語メッセージカタログ(対象)
    units/
      ledger.yaml          # 翻訳台帳
    overrides/
      ja.yaml              # 人間確認済みのオーバーライド(任意)
    reports/
      *.json               # 検証・ミラー・パッケージのレポート
    manifest.json          # 最新パッケージの manifest(任意)
    jobs.db                # サーバーのジョブ DB(任意、SQLite WAL)
  AGENTS.md                # rules コマンドが生成するルールブロック
  docs/
    instructions.en.md     # spec コマンドの出力(既定)
  <アプリのソース>          # app/、tests/、locales/ など
```

### 3.2 L2 / L3 の内容

L2(ミラー):
- L1 のコピー(除外ディレクトリを除く)+ 翻訳の反映
- `locales/<lang>.json`(実行時カタログ)
- `.cognatesync/mirror/units.json`(翻訳ユニットのスナップショット)
- Node.js スタックでは `node_modules` と `.venv` は同梱せず、必要なら `checks.setup_commands` で用意する

L3(デプロイ):
- L2 のコピー(除外ディレクトリを除く)
- `.cognatesync` は含まない
- `cognatesync-manifest.json` を含む
- `cognate:id=...` の追跡注記は除去
- Node.js スタックでは `node_modules` と `.venv` は同梱せず、必要なら `checks.setup_commands` で用意する

### 3.3 除外ディレクトリ

- ソース探索(`discover_source_files`): `.git`、`.cognatesync` を常に除外。`scan.use_default_excludes` が true(既定)のとき、`.venv`、`venv`、`node_modules`、`__pycache__`、`.pytest_cache`、`.ruff_cache`、`.mypy_cache`、`dist`、`build`、`target`、`.next`、`.nuxt`、`coverage`、`vendor`、`Pods`、`.gradle`、`.tox`、`.nox`、`.eggs`、`out`、`.cache`、`.parcel-cache`、`.turbo`、`.svelte-kit`、`.angular`、`bower_components`、`*.egg-info` を除外
- 追加で `scan.exclude`(gitignore 形式)を適用し、`scan.respect_gitignore` が true(既定)なら各ディレクトリの `.gitignore` を尊重する
- ソースツリーハッシュ: 常時除外、既定の除外ディレクトリ、`scan.exclude`、`*.egg-info` を適用する。既存 manifest との互換性のため、`.gitignore` と `scan.include` は適用しない
- ミラー/パッケージのコピー: 上記に加え、`*.egg-info`。`node_modules` と `.venv` はコピーせず、必要なら `checks.setup_commands` で依存を用意する

### 3.4 ソースファイルの種類

| 種別 | 拡張子 | 備考 |
|---|---|---|
| Python | `.py` | 常に走査 |
| テンプレート | `.html` `.htm` `.jinja` `.jinja2` `.j2` `.njk` | 拡張子でファイル単位に選択(`.html`/`.htm` は reference_stack にフォールバック) |
| スクリプト | `.ts` `.tsx` `.js` `.jsx` `.mjs` `.cjs` | 全スタックで走査 |

### 3.5 モノレポプロジェクト(`.cognatesync/projects.yaml`)

`ProjectsManifest`:
- `schema_version`: int(既定 1)
- `shared_glossary`: 相対パス(既定 `.cognatesync/glossary.yaml`)。null で共有用語を無効化
- `projects`: `ProjectSpec` のリスト

`ProjectSpec`:
- `name`: 小文字のプロジェクト識別子(`[a-z][a-z0-9_-]*`、一意)
- `path`: 相対パッケージパス(`..` 禁止、パス同士の重複・入れ子は禁止)
- `depends_on`: プロジェクト名のリスト(存在すること、循環なし)

- 各パッケージパスは初期化済みの CognateSync ワークスペース(`.cognatesync/config.yaml`)であること
- 共有用語集は、モノレポ用ワークスペース(`Workspace(..., shared_glossary=path)`)または `Workspace.discover()` が projects マニフェスト配下のパッケージを検出したときに各パッケージの用語集へマージされる。同じ ID のパッケージ側用語が優先される
- `topological_order(manifest)` は依存先を先に返す
- `impacted_projects(manifest, changed_paths)` は変更されたプロジェクトとその推移的依存先を返す。共有用語集または projects マニフェストの変更は全プロジェクトに影響し、無関係なパスは影響なし
- `changed_paths_from_git(root, since)` は `git diff --name-only <since>` と未追跡ファイルを返す
- `workspace_for_project(root, manifest, name)` は共有用語集付きのパッケージ `Workspace` を作る
- `select_projects(manifest, names=..., changed_files=...)` は選択プロジェクトをトポロジカル順で返す
- CLI `projects` は選択パッケージに対する `list`、`graph`、`impact`、`audit`、`mirror`、`verify`、`package` を提供する(`--package NAME`、`--changed`、`--since REF`、`--changed-file PATH`)。パッケージ処理は依存順に実行し、1 つでも失敗すれば非ゼロ終了する

---

## 4. 設定(`.cognatesync/config.yaml`)

`Config` は Pydantic v2 の strict モデル(`extra="forbid"`)である。

| フィールド | 型 | 既定値 | 説明 |
|---|---|---|---|
| `schema_version` | int | `1` | スキーマ版 |
| `project_id` | str | — | `proj_<ULID26>`。必須 |
| `name` | str | — | プロジェクト名。必須 |
| `source_lang` | str | `en` | ソース言語 |
| `target_langs` | list[str] | `["ja"]` | 対象言語 |
| `reference_stack` | `python-flask` \| `node-express` | `python-flask` | 参照スタック |
| `i18n.function` | str | `t` | メッセージ関数名 |
| `i18n.catalog_dir` | str | `locales` | 実行時カタログのディレクトリ |
| `translation.engine` | str | `openai_compatible` | エンジン種別 |
| `translation.endpoint` | str | `""` | OpenAI 互換 API のベース URL |
| `translation.model` | str | `""` | モデル ID |
| `translation.api_key_env` | str | `""` | API キーを入れる環境変数名 |
| `translation.params` | dict | `{}` | エンジン固有パラメータ |
| `translation.concurrency` | int | `1` | 同時翻訳数(1 以上) |
| `translation.retry.max_attempts` | int | `3` | リトライを含む最大試行回数(1 以上) |
| `translation.retry.backoff_seconds` | float | `1.0` | 指数バックオフの基準秒(0 以上) |
| `translation.checkpoint_every` | int | `50` | 台帳を保存する単位ユニット数(1 以上) |
| `translation.context_lines` | int | `2` | ユニットの前後に周辺コンテキストとして含めるソース行数(0 以上、0 で無効) |
| `translation.context_max_chars` | int | `400` | 周辺コンテキストの最大文字数(0 以上、0 で無制限) |
| `translation.prompt_profile` | str | `default` | プロンプトプロファイル(`default` / `comment` / `ui` / `document`) |
| `translation.split_threshold` | int | `2000` | 長文分割のしきい値(文字数、1 以上。超える unit は分割) |
| `translation.tm_enabled` | bool | `true` | 翻訳メモリを有効にする |
| `translation.tm_min_chars` | int | `40` | 翻訳メモリ対象にする最小の空白除去後原文長(0 以上) |
| `checks.setup_commands` | list[str] | `[]` | V5/V7 の前に mirror/deploy で実行するセットアップコマンド |
| `checks.v5_commands` | list[str] | `[]` | ビルド・テストコマンド |
| `checks.v6_commands` | list[str] | `[]` | GUI テストコマンド |
| `checks.v6_browser` | object \| null | `null` | 実ブラウザチェック |
| `checks.v6_scenarios` | list[object] | `[]` | 宣言的な Playwright E2E シナリオ(URL、操作、アサーション、スクリーンショット) |
| `scan.include` | list[str] | `[]` | 走査対象に含める gitignore 形式のパターン(空なら全対象) |
| `scan.exclude` | list[str] | `[]` | 走査対象から除外する gitignore 形式のパターン |
| `scan.respect_gitignore` | bool | `true` | `.gitignore` を尊重する |
| `scan.use_default_excludes` | bool | `true` | 既定の除外ディレクトリを適用する |
| `scan.max_file_bytes` | int \| null | `null` | このサイズを超えるファイルをスキップする(正の整数) |
| `scan.follow_symlinks` | bool | `false` | シンボリックリンクのディレクトリをたどる |

`checks.v6_browser` のフィールド:

| フィールド | 型 | 既定値 | 説明 |
|---|---|---|---|
| `command` | str | — | サーバー起動コマンド(シェルで実行) |
| `url` | str | — | 確認する URL |
| `expect_text` | list[str] | `[]` | HTML に含まれるべき文字列 |
| `expect_scripts` | list[str] | `[]` | HTML に含まれるべき Unicode スクリプト(§7.4。空なら対象言語から自動判定) |
| `lang` | str \| null | `null` | `<html lang>` 属性に期待する値 |
| `timeout_seconds` | float | `30.0` | 起動待ち・ページ読み込みのタイムアウト |
| `executable_path` | str \| null | `null` | Chromium の実行ファイル(任意) |

`checks.v6_scenarios` の各要素のフィールド:

| フィールド | 型 | 既定値 | 説明 |
|---|---|---|---|
| `name` | str | — | シナリオ名(一意、必須) |
| `url` | str \| null | `null` | 開始 URL(絶対 URL、または `checks.v6_browser.url` に対する相対 URL)。省略時は `checks.v6_browser.url` |
| `command` | str \| null | `null` | サーバー起動コマンド。省略時は `checks.v6_browser.command`。どちらもなければ URL が既に到達可能であること |
| `steps` | list[object] | `[]` | 実行する操作の一覧(下表) |
| `expect_text` | list[str] | `[]` | 最終ページの HTML に含まれるべき文字列(全言語共通) |
| `expect_scripts` | list[str] | `[]` | 最終ページの HTML に含まれるべき Unicode スクリプト(§7.4、全言語共通) |
| `lang` | str \| null | `null` | 期待する `<html lang>` の値(全言語共通) |
| `languages` | dict[str, object] | `{}` | 言語別の期待値 `{expect_text, expect_scripts, lang}`。基本フィールドに追加される |
| `timeout_seconds` | float \| null | `null` | シナリオのタイムアウト(省略時は `checks.v6_browser.timeout_seconds`、既定 30 秒) |
| `retries` | int | `0` | 失敗後の追加試行回数(0 以上) |
| `executable_path` | str \| null | `null` | Chromium の実行ファイル(省略時は `checks.v6_browser.executable_path`) |
| `screenshot_on_failure` | bool | `true` | ステップ失敗時に `failure-step-<n>.png` を保存する |

シナリオステップのアクション:

| `action` | 必須フィールド | 動作 |
|---|---|---|
| `goto` | `url` | URL へ移動する。相対 URL はシナリオの URL を基準に解決する |
| `click` | `selector` | 要素をクリックする |
| `fill` | `selector`、`value` | 入力欄に値を入力する |
| `select` | `selector`、`value` | 選択肢を選ぶ |
| `press` | `value`(`selector` 任意) | 要素またはページでキーを押す |
| `wait_for` | `selector` | 要素が表示されるまで待つ |
| `assert_text` | `text` または `text_by_lang`(`selector` 任意) | 要素(省略時は body)の内部テキストに期待文字列が含まれることを確認する。`text_by_lang[language]` は `text` より優先 |
| `assert_visible` | `selector` | 要素が表示されることを確認する |
| `assert_url` | `value` | 現在の URL に部分文字列が含まれることを確認する |
| `assert_script` | `text` または `text_by_lang` | ページ HTML に指定スクリプトが含まれることを確認する(`script_present`) |
| `screenshot` | `path` | ページ全体のスクリーンショットを保存する |

各ステップは `timeout_seconds` を受け付け、シナリオのタイムアウトを上書きする。言語別のアサーション文字列には `text_by_lang` を使う。スクリーンショットは `<L1 ワークスペース>/.cognatesync/scenarios/<language>/<scenario-name>/` に保存され、絶対パスやディレクトリ外へ出るパスは拒否される。シナリオは開始 URL を開いた後、ステップを順に実行し、最後にページ全体を言語別の期待値で検証する。

`translation.params` で使われるキー:
- `mode`: `plain`(既定)または `plamo_chat_template`
- `temperature`(既定 0)、`max_tokens`(既定 1024)、`stop`(list)、`timeout`(既定 600 秒)
- `context`: 文字列。`plamo_chat_template` の `chat_template_kwargs.context` に渡す

ハッシュ:
- `config_hash(config) = sha256(canonical_json(config.model_dump(mode="json")))`
- `canonical_json`: `json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))`
- `translation_config_hash` は `engine`、`endpoint`、`model`、`api_key_env`、`params`、`prompt_profile` のみを対象とし、実行設定(`concurrency`、`retry`、`checkpoint_every`)は含めない

---

## 5. 識別子・資産・ハッシュ

### 5.1 ID

- 生成 ID は `prefix_` + 26 文字の ULID(Crockford Base32、`0123456789ABCDEFGHJKMNPQRSTVWXYZ`)
- ULID の正規表現: `^[0-7][0-9A-HJKMNP-TV-Z]{25}$`
- プレフィックス: `proj`(project)、`term`(term)、`cs`(translation_unit)、`job`(job)、`man`(manifest)
- 検証正規表現: `^<prefix>_[0-7][0-9A-HJKMNP-TV-Z]{25}$`
- ULID は先頭 10 文字がミリ秒タイムスタンプ、残り 16 文字が 10 バイトの乱数

### 5.2 メッセージキー

- 正規表現: `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$`
- 2 セグメント以上、各セグメントは小文字英数字とアンダースコア、先頭は英小文字

### 5.3 用語集(`glossary.yaml`)

`Glossary`: `schema_version`(既定 1)、`project_id`、`terms: list[Term]`。term id の重複禁止。

`Term`:
- `id`: `term_<ULID26>`(必須)
- `source`: `dict[str, str]`(必須、空不可。例 `{"en": "item"}`)
- `target`: `dict[str, str]`(既定 `{}`。例 `{"ja": "品目"}`)
- `identifier`: str \| null
- `status`: `draft` / `approved` / `review-required`(既定 `draft`)
- `note`: str \| null

`glossary_hash` は canonical JSON の SHA-256。

### 5.4 メッセージカタログ(`messages/<lang>.yaml`)

`MessageCatalog`: `schema_version`、`project_id`、`language`、`messages: list[MessageEntry]`。キーの重複禁止。

`MessageEntry`:
- `key`: メッセージキー(必須)
- `text`: str(必須)
- `placeholders`: list[str](既定 `[]`)。`text` から抽出した `{name}` と ICU 引数(`{count, plural, ...}` など)の集合と一致しなければ検証エラー
- `status`: `draft` / `approved` / `review-required`(既定 `draft`)

`messages_hash` は canonical JSON の SHA-256。

### 5.5 台帳(`units/ledger.yaml`)

`Ledger`: `schema_version`(v2)、`project_id`、`units: list[LedgerUnit]`。unit id の重複禁止。

`LedgerUnit`:
- `id`: `cs_<ULID26>`(必須)
- `kind`: 文字列(`comment` / `docstring` / `string` / `template-text` / `template-attribute` / `message` など)
- `path`: L1 からの相対パス。メッセージは `.cognatesync/messages/en.yaml`
- `structure_path`: str \| null(構造パス)
- `message_key`: str \| null(メッセージユニットのみ)
- `source_hash`: 原文の SHA-256(`sha256:<hex>`)
- `source_text`: str(原文。既定 `""`。翻訳メモリとコンテキスト用に記録)
- `status`: ソース状態 `new` / `changed` / `review-required` / `deleted`(既定 `new`)
- `translations`: `dict[lang, {lang, text}]`(言語別の訳文)
- `translation_statuses`: `dict[lang, status]`(`translated` / `approved`)
- `origins`: `dict[lang, {model, engine, config_hash, cache, tm_hash, tm_source}]`(`cache` は `hit` / `miss`)
  - `tm_hash`: 訳文生成時の翻訳メモリキー。TM 索引はこの保存値で引くため、設定変更で既存エントリが無効化される
  - `tm_source`: TM エントリの原文(またはヒット元の原文)。TM 対象外では null

複数言語の訳文を同時に保持する。`ledger_hash` は canonical JSON の SHA-256。

v1 台帳は読み込み時に v2 へ自動移行する(`current_translation` と unit 単位の `status`/`origin` を、その言語の `translations`/`translation_statuses`/`origins` へ写像)。永続化は `cognatesync ledger migrate` で行い、書き換え前に `.cognatesync/units/ledger.v1.bak.yaml` を作成する(ロールバックはこのバックアップを `ledger.yaml` に戻す)。

### 5.6 オーバーライド(`overrides/<lang>.yaml`)

`OverrideFile`: `schema_version`、`project_id`、`language`、`entries: list[OverrideEntry]`。unit_id の重複禁止。

`OverrideEntry`: `unit_id`(`cs_<ULID26>`)、`text`、`note`(任意)。

### 5.7 Manifest

`Manifest`:
- `schema_version`(既定 1)
- `manifest_id`: `man_<ULID26>`
- `project_id`: `proj_<ULID26>`
- `source_commit`: str \| null(git HEAD。git リポジトリでなければ null)
- `source_hash`: ソースツリーハッシュ(`sha256:<hex>`)
- `language`: 対象言語
- `target_languages`: 設定上の対象言語リスト
- `glossary_hash`: 用語集ハッシュ
- `translation_memory_version`: 台帳ハッシュ
- `translation_engine`: `{name, version, configuration_hash}`
- `generator_version`: CognateSync のバージョン
- `checks`: `["V0", ..., "V8"]`
- `generated_at`: ISO-8601(UTC)

### 5.8 レポート

`VerifyReport`: `schema_version`、`language`、`suite`(`predeploy` / `deploy` / `all`)、`passed`、`checks: list[CheckResult]`、`generated_at`。

`CheckResult`: `id`(V0〜V8)、`name`、`passed`、`details: list[str]`。

レポートファイル(`.cognatesync/reports/`):
- `mirror-<lang>.json`(CLI/ジョブのミラー実行)
- `verify-<lang>-predeploy.json`
- `verify-<lang>-deploy.json`
- `verify-<lang>-<suite>.json`(サーバーの verify ジョブ。suite 名)
- `package-<lang>.json`(`{language, deploy, manifest}`)

### 5.9 ソースツリーハッシュ

- L1 のファイルを `Path` の部分順序で昇順に走査
- 除外: `.git`、`.cognatesync`、既定の除外ディレクトリ(`scan.use_default_excludes`)、`scan.exclude`、`*.egg-info`
- `.gitignore` と `scan.include` は適用しない(既存 manifest との互換性のため)
- 各ファイルについて「相対パス(UTF-8) + NUL + 内容 + NUL」を SHA-256 に投入
- 結果は `sha256:<hex>`

### 5.10 i18n 形式の相互運用

- 対応形式: `gettext`(`.po`)、`arb`(Flutter ARB)、`xliff`(1.2 / 2.0)、`i18next`(ネストまたはフラット JSON)、`android`(`strings.xml`)、`ios`(`.strings`)
- 形式名は別名(`po`、`xlf`、`i18next-json`、`strings-xml`、`apple-strings` など)を受け付け、ファイル名から自動判定もできる
- インポートしたキーは有効なメッセージキーへ正規化する(`inventory_title` → `inventory.title`、camelCase はセグメント分割、単一セグメントには `import.` を付与)。正規化後に重複するキーはエラー
- インポート時は `placeholders`(ICU 引数を含む)を計算し、その言語の YAML カタログへマージする:
  - インポートに含まれない既存キーは保持する
  - 新規キーは `--status` の状態で追加する
  - 既存キーの本文が変わった場合は更新する(状態は `--status`)。同一内容のエントリは状態を維持する
  - `ImportSummary` は `imported` / `added` / `updated` / `unchanged` / `retained` を返す
- `import_catalog` / `export_catalog` と `cognatesync i18n import|export` は UTF-8 ファイルを読み書きする
- `--language` 省略時は ARB の `@@locale`、XLIFF の `target-language` / `trgLang`、gettext の `Language:` から言語を検出し、なければ `source_lang` を使う
- ICU MessageFormat の引数はプレースホルダーとして抽出し、`{name}`、Jinja プレースホルダー、バッククォートのコードスパンとともに保護トークン(`icu:<name>`)として扱う

---

## 6. ソース抽出

### 6.1 ファイル探索

`discover_source_files(workspace, scan=None)` は `(python_files, template_files, script_files)` を返す。`scan` を省略した場合は `.cognatesync/config.yaml` の `scan` を使い、未初期化なら既定値を使う。
- 探索は `os.walk(topdown=True)` で行い、除外ディレクトリは走査前に枝刈りする
- `.git`、`.cognatesync` は常に除外。`scan.use_default_excludes` が true なら既定の除外ディレクトリも除外
- `scan.exclude` を適用し、`scan.respect_gitignore` が true なら各ディレクトリの `.gitignore` を適用する
- `scan.include` が非空なら、それに一致するファイルだけを対象にする
- `scan.max_file_bytes` を超えるファイルはスキップし、`SkippedFile` として記録する
- `.py` → Python
- テンプレート拡張子 → テンプレート
- スクリプト拡張子 → スクリプト(全スタックで監査・収集)
- 結果は `Path` の部分順序で昇順

### 6.2 Python 抽出(`extract_python`)

- `ast.parse` で構文解析。失敗は `unsupported`(`python-parse-error`)
- `tokenize` でコメントを抽出。失敗は `unsupported`(`python-tokenize-error`)
- コメント:
  - 1 行目の `#!` は無視
  - `-*-`、`noqa`、`type: ignore`、`pragma: no cover`、`fmt:`、`ruff:` で始まる技術コメントは無視
  - マーカーを解析し、不正な `cognate:id=...` は `marker_errors`
  - `cognate:skip` のコメントはユニット化しない
  - マーカーを除いた本文が空ならユニット化しない
  - kind=`comment`、unit_id は `cognate:id=` があればその ID
- docstring:
  - Module / ClassDef / FunctionDef / AsyncFunctionDef の本文先頭の文字列
  - マーカーはノードの開始行・終了行・直前の独立行から取得
  - skip ならユニット化しない。kind=`docstring`
- `t()` 呼び出し:
  - 関数名が `config.i18n.function` の `Call` を検出
  - 第 1 引数が文字列リテラル → `MessageKeyUsage(key=...)`
  - それ以外・引数なし → `MessageKeyUsage(key=None, dynamic=True)`
- 文字列リテラル:
  - docstring・`t()` の第 1 引数・f-string の子要素は除外
  - 通常の文字列は kind=`string`
  - f-string(`JoinedStr`)は定数部分を連結したテキストを kind=`string` として扱う(空なら除外)
  - マーカーで skip 可能
- 構造パス:
  - スコープは `module` + クラス/関数の名前をドットで連結
  - docstring は `<scope>/docstring`
  - それ以外は `<scope>/<kind>/<index>`(同一スコープ・同一 kind 内で行・列順)
- ユニットの `text` は原文のまま(コメントはマーカー除去後)

### 6.3 TypeScript / JavaScript 抽出(tree-sitter)

- 既定の抽出は tree-sitter(`tree-sitter-typescript`)で行う。`.tsx` / `.jsx` は TSX 文法、それ以外のスクリプト拡張子は TypeScript 文法。レジストリ(§6.8)の `typescript` アダプターがこの振り分けを行う
- 字句スキャナ(`extract_typescript`)は比較基準・フォールバックとして残す。ユニット構築・マーカー処理・`t()` 検出は両者で共通のため、有効なソースでは抽出結果が一致する
- コメント: `//`、`/* */`、`/** */`(JSDoc は kind=`docstring`)
- 技術コメントの接頭辞: `eslint`、`@ts-`、`prettier-ignore`、`ts-ignore`、`istanbul ignore`、`c8 ignore`
- マーカー解析・skip・unit_id は Python と同様
- 文字列: `'...'`、`"..."`、テンプレートリテラルの定数部分(エスケープシーケンスは素通し、`${}` 内の文字列は対象外)
- JSX テキスト(TSX 文法のみ、kind=`jsx-text`): 可視テキストをユニット化する。収集時は自然言語判定でフィルタする
- `t()` 呼び出し: リテラル → キー、それ以外 → dynamic。`function t(` の宣言は除外。キー文字列はユニット化しない
- 構文エラーは黙って無視せず `unsupported`(kind=`script-parse-error`)にする
- tree-sitter のバイトオフセットは文字オフセットに変換して行・列を計算する(ASCII ソースは高速パス)
- ミラー適用(`apply_typescript_translations_treesitter`)は tree-sitter のバイト範囲でコメントを置換する。構文エラー時は字句スキャナ実装にフォールバックする
- 構造パスは `<kind>/<index>`(行・列順)
- `strip_comments(source)` はコメントを空白に置換した文字列を返す(V4 用・字句スキャナ実装)

### 6.4 テンプレート抽出(Jinja2 / Nunjucks)

- エンジンはファイル拡張子で選択する: `.njk` は Nunjucks、`.jinja` / `.jinja2` / `.j2` は Jinja2、`.html` / `.htm` は `reference_stack` にフォールバック
- Jinja2 は `{{ }}`、`{% %}`、`{# #}` を `__COGNATESYNC_JINJA_<n>__` プレースホルダに置換(行数を保持)
- Nunjucks は `{{ }}`、`{% %}`、`{# #}` を独自に保護
- 共通の HTML ウォーカー(`TemplateParser`)が以下を抽出:
  - テキストノード(kind=`template-text`)
  - 翻訳対象属性(kind=`template-attribute`): `title`、`placeholder`、`alt`、`aria-label`
  - 属性の値はマーカー/プレースホルダを除いて可視テキストが空なら無視
- `cognate:skip`(テンプレートコメント `{# ... #}` / `<!-- ... -->`)でユニット化を抑止
- 構造パス: 要素パス + `text[i]` / `attr[name]` など
- インライン `<script>` の内容は組み込み言語として抽出する: 保護後のコンテンツを tree-sitter(TypeScript 文法)で解析し、コメント / JSDoc / 文字列を kind=`script-comment` / `script-docstring` / `script-string` のユニットとして返す(行・列はテンプレート内位置に変換、`t()` キー検出も機能)。スクリプトの構文エラーは `unsupported`(kind=`script-parse-error`)
- インラインスクリプトのテンプレートリテラルはユニット化されるがミラー適用の対象外(補間 `${...}` を保持するため)
- インライン `<style>` の内容はユニット化しない
- `t()` 呼び出し:
  - Jinja/Nunjucks の構文内の `t(...)` から、第 1 引数がクォート文字列なら静的キー(kwargs 付きも可)
  - それ以外は動的キー(`dynamic=True`)として CS-A005 の対象
- テンプレートの構造スケルトンは `structure_events` で生成(V4 用)

### 6.5 翻訳対象ユニットの収集(`collect_units`)

L1 から以下を集める:

1. Python のコメント・docstring(常に)
2. テンプレートのテキスト/属性のうち、`is_natural_language(unit.text)` が真のもの
3. スクリプトのコメント・docstring(全スタック)。TSX の JSX テキスト(kind=`jsx-text`)は自然言語判定が真のもの
4. テンプレート内インライン `<script>` のコメント・JSDoc(kind=`script-comment` / `script-docstring`)と、自然言語の文字列(kind=`script-string`)
5. ソースメッセージカタログ(`.cognatesync/messages/en.yaml`)の全メッセージ

メッセージユニット:
- `kind="message"`、`file=".cognatesync/messages/en.yaml"`、`line=0`
- `structure_path="message/<key>"`、`message_key=<key>`
- `source_hash = text_hash(message.text)`

保護トークン(`protected_tokens`):
- `{name}` プレースホルダ
- `__COGNATESYNC_JINJA_<n>__`
- バッククォートのコードスパン `` `...` ``
- 出現回数を含む `Counter`
- 長文分割(`split_text`)は保護トークンの内側では切らない

用語ペア(`oriented_glossary`):
- `term.source` と `term.target` の両方に言語があれば、その方向のペアを返す
- 逆方向の定義も利用可能

各 Python/スクリプト/テンプレート unit に付与するコンテキスト:
- `symbol`: unit より上で最も近い外側シンボル名(`symbol_for`: `def` / `class` / `function` / `const` / `let` / `var` / arrow)
- `surrounding`: 前後 `translation.context_lines` 行まで。`translation.context_max_chars` で切り詰める
- `build_context(file, symbol, surrounding, base_context)` が `file:`、`symbol:`、`surrounding:` を組み立て、`translation.params.context` があれば先頭に付ける

### 6.6 再対応付け(`rematch`)

入力: 現在のユニット(ソート: file, line, kind, structure_path, text)と既存台帳。以下の 5 段階:

1. **明示 ID**: ユニットの `explicit_id` が台帳にあれば一致(重複使用は ambiguous)
2. **メッセージキー**: `message_key` が一致する未使用エントリが 1 つなら一致(複数なら ambiguous)
3. **パス + 構造パス**: `path` と `structure_path` が一致する未使用エントリ
4. **原文ハッシュ + 構造パス**: `source_hash` と `structure_path` が一致
5. **原文ハッシュ + kind**: `source_hash` と `kind` が一致

一致なし:
- 新規 `LedgerUnit` を作成。ambiguous なら status=`review-required`、それ以外は `new`
- ID は `new_id("translation_unit")`

一致した場合:
- `source_hash` が変わった: 訳文がある、または status が `new` でなければ `changed` にし、全言語の `translations` / `translation_statuses` / `origins` をクリア
- 同じ: `deleted` / `changed` は `new` に戻す
- `kind`、`path`、`structure_path`、`message_key`、`source_hash` を更新

最後に、一致しなかった既存エントリは `deleted` にする(既に `deleted` はそのまま)。台帳は ID 順にソート。

実装では、未使用エントリを `id`、`message_key`、`(path, structure_path)`、`(source_hash, structure_path)`、`(source_hash, kind)` の索引で管理し、各ユニットの候補検索を平均 O(1) にする。一致したエントリは各索引から除去する。ユニットと台帳のソートを含めた全体の計算量は O(N log N)。

### 6.7 解析キャッシュ

解析結果は `.cognatesync/cache/` にキャッシュする。

- **抽出キャッシュ**: `.cognatesync/cache/extract/`。キーは相対パス + アダプターキー。アダプターキーには `reference_stack`、`i18n.function`、ツールバージョン(`CACHE_VERSION`)を含む。読み込み時にファイル内容ハッシュ、アダプターキー、キャッシュバージョンを検証し、不一致なら再抽出する。
- **構造キャッシュ**: `.cognatesync/cache/structure/`。Python AST、テンプレート構造、コメント除去済み TS/JS の正規化結果を、内容ハッシュ + アダプターキー + 種別で保存する。L1 と L2 で共有する。
- **台帳キャッシュ**: `.cognatesync/cache/ledger.json`。台帳 YAML の内容ハッシュ、`project_id`、キャッシュバージョンで検証し、YAML の再パースを避ける。
- `AnalysisContext` は V0〜V4 で、ソースファイル一覧、抽出結果、ユニット、再マッチ結果、用語集、メッセージカタログ、台帳を共有する。V1 の監査、V2/V3 の割り当て、V4 の構造比較は同じコンテキストを使う。
- `audit` / `verify` / `mirror` / `package` / `gate` は `--no-cache` を受け付け、キャッシュを無効化できる。キャッシュを消す場合は `.cognatesync/cache/` を削除する。
- キャッシュは `.cognatesync` 配下にあるため、ソースツリーハッシュ、ミラー、デプロイには含まれない。

### 6.8 アダプターレジストリ(AdapterRegistry)

- `cognatesync_core.extract.registry` が `AdapterRegistry` と `LanguageAdapter` を提供する
- 既定のレジストリ(`REGISTRY`)には次のアダプターが登録されている:
  - Python(`.py`)
  - TypeScript(`.ts` / `.tsx` / `.js` / `.jsx` / `.mjs` / `.cjs`)
  - Jinja2(`.html` / `.htm` / `.jinja` / `.jinja2` / `.j2`)
  - Nunjucks(`.html` / `.htm` / `.njk`)
- アダプター選択はファイル拡張子で行う。`.html` / `.htm` を複数のテンプレートアダプターが主張するときは、任意のコンテンツ検出フック(`detect`)が優先し、次に `reference_stack` でフォールバックする(既定の `reference_stack` は従来どおり)
- `register` / `unregister` でアダプターを追加・削除できる。同名の再登録は置換になる
- コア(`extract_source_file` = 解析キャッシュ経由の抽出、`glossary extract`)はレジストリ経由でアダプターを選択するため、新しいアダプターをコア変更なしで追加できる
- キャッシュキー(`adapter_key_for`)は変更なし。既存の抽出結果とキャッシュはそのまま使える

---

## 7. 監査

### 7.1 実行(`run_audit`)

1. config / glossary / ソースメッセージカタログを読む(カタログがなければ空)
2. ソースファイルを探索
3. Python・テンプレート・スクリプトを抽出
4. ルールを適用
5. `fast=False` のとき、AGENTS.md が存在し生成ブロックが古ければ CS-A006
6. 違反を `(file, line, code)` 順、未対応を `(file, line, kind)` 順にソート

`AuditResult.summary()`: `files_scanned`、`units`、`message_keys`、`violations`、`unsupported`、`skipped_files`。

### 7.2 ルール

| コード | 名称 | 条件 |
|---|---|---|
| `CS-A001` | ハードコードされた自然言語 | kind が `string` / `template-text` / `template-attribute` で、自然言語判定が真 |
| `CS-A002` | 非ソース言語テキスト | kind が `comment` / `docstring` / `script-comment` / `script-docstring` / `script-string` / `jsx-text` で、文字がソース言語プロファイル(§7.4)外のスクリプトを含む |
| `CS-A003` | 未解決メッセージキー | `t()` の静的キーがソースカタログにない |
| `CS-A004` | 不正マーカー | `cognate:id=` の ID が `cs_<ULID26>` でない |
| `CS-A005` | 動的メッセージキー | `t()` のキーがリテラルでない |
| `CS-A006` | AGENTS.md が古い | 生成ブロックが存在し、現在の config/glossary と不一致 |
| `CS-A101` | 未対応構文 | 解析・トークナイズ・テンプレートエラーなど |

- テンプレートの text/attribute は **strict 判定**、Python/TS の `string` は通常判定
- `script-string`(インラインスクリプト内)と `jsx-text` は翻訳対象のため、自然言語でも CS-A001 にはしない
- `unsupported` は `ExitCode.UNSUPPORTED`(3)、違反は `ExitCode.AUDIT_VIOLATION`(4)

### 7.3 自然言語判定(`is_natural_language`)

入力 `text`:
1. strip して空なら False
2. 非 ASCII の字母(アクセント付き英字・漢字・ハングル等、§7.4)を含むなら True
3. URL(`scheme://...`)、MIME(`type/subtype`)、SQL 先頭キーワードなら False
4. `/`、`./`、`../`、`~/`、`\` で始まるなら False
5. Jinja プレースホルダ(`__COGNATESYNC_JINJA_n__`)を除去した文字列を作る
6. `{name}` プレースホルダを除去した文字列 `stripped` を作る。空なら False
7. **strict**: `stripped` に 2 文字以上の英字があれば True(1 文字記号 B/W は許容)
8. Jinja プレースホルダがあり `stripped` に 2 文字以上の英字があれば True
9. `{name}` プレースホルダがあり `stripped` に 2 文字以上の英字があれば True
10. MIME または `name=value` 形式なら False
11. 空白がない場合: 末尾が `.!?` かつ英字を含むなら True
12. それ以外: 2 文字以上の英単語が 1 つでもあれば True

SQL キーワード: SELECT / INSERT / UPDATE / DELETE / CREATE / DROP / ALTER / WITH / PRAGMA / VACUUM / ATTACH / DETACH / BEGIN / COMMIT / ROLLBACK / SAVEPOINT / RELEASE / EXPLAIN / REINDEX / ANALYZE / VALUES / REPLACE / TRUNCATE / SET / SHOW / DESCRIBE / USE / CALL / GRANT / REVOKE。

### 7.4 言語プロファイル(`langdetect`)

- Unicode スクリプト範囲で文字のスクリプトを判定する(Latin / Greek / Cyrillic / Armenian / Hebrew / Arabic / Devanagari / Thai / Hiragana / Katakana / Han / Hangul)
- `LANGUAGE_PROFILES`: 言語ごとの許容スクリプト(ja = ひらがな・カタカナ・漢字・ラテン、ko = ハングル・漢字・ラテン、fr = ラテン、不明言語はラテン)
- `is_source_language_text(text, lang)`: テキストの字母スクリプトがすべてプロファイル内なら true(ASCII テキストは高速パス)
- `contains_target_language(text, lang)`: ページが対象言語を表示しているかの判定。ja は漢字・ひらがな・カタカナ、ko はハングル(漢字は日中韓で共有のため除外)、ラテン言語(fr など)は非 ASCII ラテン字母(アクセント)を信号とする
- `script_present(text, script)`: 明示指定用。未知のスクリプト名はエラー
- `has_non_ascii_letters(text)`: 非 ASCII の字母判定(`is_natural_language` の早期 True に使用)
- 精度が必要な場合は `checks.v6_browser.expect_scripts` / `expect_text` / `lang` で明示する

### 7.5 マーカー

- `cognate:skip` — そのユニットを翻訳・監査対象にしない
- `cognate:translate` — 曖昧な文字列を翻訳対象にする(ユニット化の判定用)
- `cognate:id=cs_<ULID26>` — Translation Unit ID を明示
- 書式: `cognate\s*:\s*(skip|translate|id\s*=\s*([A-Za-z0-9_]+))`
- 同じ行のコメントと、独立行のコメントは次の行のノードにも適用
- 不正な ID は `MarkerError` → CS-A004
- テンプレートでは `{# ... #}` や `<!-- ... -->` のコメントで使用

### 7.6 AGENTS.md

- 開始/終了マーカー: `<!-- cognatesync:rules:start -->` / `<!-- cognatesync:rules:end -->`
- 内容: ローカリゼーションルール、参照スタック、用語表(英語用語と identifier)、マーカー説明
- config_hash / glossary_hash を記載。タイムスタンプなし(再現性のため)
- 既存ファイルでは生成ブロックだけを置換し、それ以外は保持
- `--check` は一致を検査。`is_stale` はブロックが存在し不一致のときだけ True
- AGENTS.md が存在しない場合は stale とみなさない

---

## 8. 翻訳エンジン(`OpenAICompatibleEngine`)

- `translation.engine` が `openai_compatible` / `openai-compatible` / `openai` のとき有効
- `endpoint` の末尾が `/chat/completions` でなければ補う
- リクエスト:
  - `model`: `translation.model`
  - `messages`:
    - `plain` モード: プロンプトプロファイルの指示(リクエストに context があれば付加)を入れた `system` メッセージに続けて、本文を入れた `user` メッセージ
    - `plamo_chat_template` モード: 本文のみを入れた `user` メッセージ
  - `temperature`: `params.temperature`(既定 0)
  - `max_tokens`: `params.max_tokens`(既定 1024)
  - `stop`: `params.stop`(あれば)
  - `chat_template_kwargs`(`mode == "plamo_chat_template"` のとき): `target_lang`、`source_lang`、`context`(リクエストに context があれば)、`glossary`(あれば)、`form`(あれば)、`symbol`(あれば)、`file`(あれば)
- プロンプトプロファイル(`translation.prompt_profile`): `default`、`comment`、`ui`、`document`。`prompt_instruction(profile, target_lang)` が指示文を選ぶ
- 長文: `split_threshold > 0` かつ `len(text) > split_threshold` のとき、`split_text`(段落→行→文→強制分割。保護トークンの内側では切らない)で分割し、各チャンクを翻訳して `join_chunks` で再結合する
- API キー: `api_key_env` の環境変数。未設定ならエラー
- HTTP ヘッダ: `Authorization: Bearer <key>`(キーがある場合)
- タイムアウト: `params.timeout`(既定 600 秒)
- `finish_reason == "length"` のとき、1 回だけ `max_tokens` を 2 倍にして再試行
- `finish_reason != "stop"` はエラー
- `config_hash()` は `translation_config_hash(config)`(canonical JSON の SHA-256。`concurrency`、`retry`、`checkpoint_every` は含めない。`prompt_profile` は含む)
- 例外は `TranslationError`(CLI では終了コード 6)
- `TranslationError.retryable` は HTTP 429/5xx とネットワークエラーで true、その他の 4xx と不正レスポンスで false
- `translate_with_retry(engine, request, retry)` は `retryable=True` の例外を `backoff_seconds * 2^attempt` で再試行する。mirror と spec で使用

---

## 9. ミラー(L2)

### 9.1 実行条件

- `language` が `config.target_langs` に含まれる
- 監査(`run_audit`、fast=False)が violations 0 / unsupported 0 であること。不合格なら `AuditBlockedError`

### 9.2 処理

1. 翻訳対象ユニットを収集(`collect_units`)
2. 台帳と再対応付け(`rematch`)
3. 用語ペアを取得(`oriented_glossary`)
4. オーバーライド(`overrides/<lang>.yaml`)と対象言語カタログを読む
5. 対象言語カタログのうち `status == approved` のメッセージを辞書化
6. 各ユニットについて、以下の優先順で訳文を決める:
   1. **オーバーライド**(unit ID 一致) — 保護トークン検証、その言語の status=`approved`、origin=`override`/`hit`、`overridden++`
   2. **承認済みメッセージカタログ**(message unit かつ approved) — 保護トークン検証、その言語の status=`approved`、origin=`message-catalog`/`hit`、`catalog_approved++`
   3. **既存訳文**(台帳のその言語の `translations[lang]`) — 再利用、`reused++`
   4. **翻訳メモリ**(`tm_enabled` のとき) — 台帳の origin に保存された `tm_hash` で構築した索引を現在の TM キーで検索。ヒット時は保護トークン検証、その言語の status=`translated`、origin の engine=`translation-memory`/`cache="hit"` と `tm_hash`/`tm_source`、`tm_hits++`
   5. **エンジン翻訳** — 同一 `(text, kind)` のユニットを 1 回だけ翻訳して fan-out。保護トークン検証、その言語の status=`translated`、origin=`engine`、`translated++`、重複分は `deduplicated++`。リクエストには `file`、`symbol`、`context`(`build_context` で構築)、`prompt_profile` を含め、エンジンの `split_threshold` に `translation.split_threshold` を設定する
   - ソース状態が `review-required` のユニットはスキップし `review_required++`
7. 台帳を保存(原子的な書き込み。`checkpoint_every` ごとに途中保存)
8. 対象言語カタログを書き出す(ソースカタログのキー順、訳文があるもののみ。status は approved なら approved、それ以外は draft)
9. L2 ツリーを生成:
   - L1 をコピー(除外ディレクトリ。`node_modules` と `.venv` はコピーしない)
   - コメント/docstring/文字列(JSX テキストを含む)を `apply_python_translations` / `apply_typescript_translations_treesitter` で反映
   - テンプレート(インライン `<script>` のコメント・文字列を含む)を `apply_template_translations` で反映
   - `locales/<lang>.json` を生成(`{"messages": [{"key", "text"}]}`)
   - `.cognatesync/mirror/units.json` を生成(台帳のスナップショット)
10. 結果: `MirrorResult(language, mirror_path, translated, reused, review_required, ledger, overridden, catalog_approved, deduplicated, tm_hits)`

### 9.3 保護トークンの検証

`validate_translation(source, translation)` は、`protected_tokens` のカウンタが一致しなければ `TranslationError` にする。対象は `{name}`、Jinja プレースホルダ、バッククォートのコードスパン。

### 9.4 既定パスと制約

- L2 既定: `workspace.root.parent / f"{workspace.root.name}-{language}-mirror"`
- 出力先が L1 ルートと同じならエラー
- CLI/サーバーは `mirror-<lang>.json` レポートを保存

### 9.5 review-required の解消

- Web 管理画面の「翻訳ユニット」で override 保存または承認
- または対象言語カタログに承認済みエントリを追加
- 再び `mirror` を実行すると、override/承認済みが優先される

### 9.6 翻訳の並列実行とチェックポイント

- `translation.concurrency` の並列度で `ThreadPoolExecutor` を使い、エンジン呼び出しのみをワーカーで実行する。台帳の更新はメインスレッドで行い、ファイル・テンプレート・メッセージへの反映は割り当て順に行う。
- 同一の `(text, kind)` のユニットは 1 回だけ翻訳し、結果を fan-out する。初回のユニットは origin の cache=`miss`、重複分は `hit` とし、`deduplicated` を増やす。
- `translation.retry.max_attempts` と `translation.retry.backoff_seconds` に従い、`retryable=True` の `TranslationError` を指数バックオフで再試行する。HTTP 429/5xx とネットワークエラーが対象。HTTP 4xx(429 を除く)や不正なレスポンスは再試行しない。
- `translation.checkpoint_every` 単位の完了ごとに台帳を原子的に保存する。途中で失敗した場合は、完了済みの翻訳を保存してから例外を再送出する。再実行時は保存済みの訳文を再利用する。
- `write_ledger` は一時ファイルに書いて `os.replace` する。
- `MirrorResult` は `deduplicated` を含む。CLI の mirror サマリーにも含める。

### 9.7 翻訳メモリ(TM)

- TM エントリは台帳に保持する。別の TM ファイルは持たない。
- キー(`tm_key`): 原文、ソース/対象言語、`engine`、`model`、`prompt_profile`、および指定時は unit の `kind` とソート済み用語ペアを含む canonical JSON の SHA-256。
- 通常翻訳が成功すると、原文が TM 対象(`len(text.strip()) >= tm_min_chars`)の場合に、その設定で生成したキーを `origins[lang].tm_hash` に、原文を `tm_source` に記録する。
- mirror 実行時の索引は、各台帳ユニットに保存された `tm_hash` をキーにする。検索には現在の `tm_key` を使う。そのため model、engine、プロンプトプロファイル、kind、用語集の変更で既存エントリは削除せずに無効化される。
- TM ヒットは `origins[lang]` に engine=`translation-memory`、cache=`hit`、`tm_hash`、`tm_source` を記録し、保護トークンを検証して `MirrorResult.tm_hits` に数える。
- `tm_enabled: false` では既存訳文は再利用できるが、TM の検索とヒットは行われない。

---

## 10. 検証(V0〜V8)

`run_verify(workspace, language, mirror_path=None, suite="predeploy", deploy_path=None)` は `VerifyReport` を返す。

### V0: 資産整合(`asset integrity`)

- config / glossary / ソースカタログ / 対象カタログ / 台帳を読み込めること
- 台帳の `project_id` が config と一致
- 台帳の `message_key` がソースカタログに存在
- ミラーディレクトリが存在
- ミラーに `locales/<lang>.json` が存在
- ソースカタログが空でなく、対象カタログが空なら失敗

### V1: 翻訳網羅(`translation coverage`)

- 高速監査(`fast=True`)で violations / unsupported がない
- 全ユニットについて、対象言語の `translation_statuses[lang]` が `translated` か `approved`、その言語の訳文が存在して空でない
- ソース状態が `review-required` は失敗
- ソースカタログの全キーに対象カタログの訳文が存在(空でない)
- 対象カタログに余分なキーがあれば失敗

### V2: 保護トークン(`placeholder protection`)

- 訳文が対象言語である全ユニットについて、`protected_tokens` が原文と一致

### V3: 用語一貫性(`glossary consistency`)

- 用語ペア(ソース→対象)について、ユニット原文にソース用語が含まれる(大文字小文字無視)なら、訳文に訳語が含まれること

### V4: 構造等価(`structural equivalence`)

- Python: `ast.parse` の AST を比較。モジュール/クラス/関数の先頭 docstring は `<DOCSTRING>` に正規化
- テンプレート: テンプレート構造イベントを比較。インライン `<script>` の内容は `normalize_script` で正規化した形でイベントに含め、`<style>` の内容はそのまま含める
- スクリプト: `normalize_script` 後のコード一致(コメントと JSX テキストは空白に、クォート文字列は引用符のみに、テンプレートリテラルは補間のみに正規化)。構文エラー時は `strip_comments` にフォールバック
- ミラーにファイルがない、解析エラー、構造不一致は失敗

### V5: ビルド・テスト(`build and tests`)

- `checks.setup_commands` が非空なら、L2 で V5 の前に実行する(`COGNATESYNC_LANG=language`、`COGNATESYNC_SOURCE_ROOT=<L1 root>`)。空ならスキップ
- `checks.v5_commands` を L1(`COGNATESYNC_LANG=source_lang`)と L2(`COGNATESYNC_LANG=language`)で実行
- 各コマンドはシェルで実行、タイムアウト 600 秒、`PYTHONDONTWRITEBYTECODE=1` を既定で設定
- コマンドが未設定なら失敗

### V6: 対象言語 GUI(`target-language GUI`)

- `_gui_errors(language, mirror, config, "V6(L2)", workspace=workspace)`:
  - `v6_commands` があれば実行(`COGNATESYNC_LANG=language`)
  - `v6_commands`、`v6_browser`、`v6_scenarios` のいずれもなければ失敗
  - `v6_browser` があれば実ブラウザチェック
  - `v6_scenarios` があれば各シナリオを実行
- ブラウザチェック:
  - サーバーコマンドをシェルで起動(cwd = ミラー、`COGNATESYNC_LANG` 設定)
  - URL が応答(<500)するまで `timeout_seconds` の間ポーリング
  - Playwright Chromium(ヘッドレス、`executable_path` 任意)で URL を開き `networkidle` まで待つ
  - `expect_text` の各文字列が HTML に含まれること
  - `expect_scripts` があれば、各スクリプト(§7.4)が HTML に含まれること
  - なければ自動判定: `contains_target_language(html, lang)`。ja は漢字・ひらがな・カタカナ、ko はハングル、ラテン言語(fr など)は非 ASCII ラテン字母を信号とする
  - `lang` があれば `<html lang>` 属性(`document.documentElement.lang`)が一致すること
  - 終了時にサーバーのプロセスグループを SIGTERM(必要なら kill)
- シナリオランナー(`checks.v6_scenarios`):
  - 開始 URL、サーバーコマンド、タイムアウト、ブラウザ実行ファイルをシナリオから解決し、なければ `v6_browser` にフォールバックする
  - サーバーコマンドがあればシナリオのルートディレクトリで起動し、URL が応答するまで待ってからヘッドレスの Playwright Chromium を起動する
  - 開始 URL を一度開き、`steps` を順に実行する(各ステップは独自のタイムアウトを持つ)。`screenshot` ステップでスクリーンショットを保存する
  - 全ステップ実行後、`expect_text`、`expect_scripts`、`lang`(基本フィールドと、対象言語の `languages` エントリ)を検証する
  - 失敗時はシナリオ名、ステップ番号、アクション、エラー詳細を報告する。`screenshot_on_failure` が有効なら `failure-step-<n>.png` も保存する
  - 失敗したシナリオは `1 + retries` 回まで再試行する
  - 既存のプロジェクト E2E テストは `v6_commands` から引き続き利用でき、シナリオと併用できる

### V7: デプロイ整合(`deployment integrity`)

- L3 ディレクトリが存在
- L3 に `.cognatesync` が存在しない
- L3 のソース(テンプレート含む)に `cognate:id=` の追跡注記が残っていない
- `cognatesync-manifest.json` が存在し、有効
  - `project_id` / `language` が一致
  - `checks` に V0〜V6 が含まれる
- `checks.setup_commands` が非空なら、L3 で V5 の前に実行する(`COGNATESYNC_LANG=language`、`COGNATESYNC_SOURCE_ROOT=<L1 root>`)
- L3 で `v5_commands` を実行(`COGNATESYNC_LANG=language`)
- L3 で GUI チェック(`v6_commands` / `v6_browser` / `v6_scenarios`)を実行(シナリオのスクリーンショットの保存先は L1 ワークスペース)

### V8: 来歴(`provenance and reproducibility`)

- ワークスペースの `.cognatesync/manifest.json` が存在し有効
- `project_id` / `language` が一致
- `source_hash` が現在の L1 ソースツリーハッシュと一致
- `glossary_hash` が現在の用語集と一致
- `translation_engine.configuration_hash` が現在の翻訳設定と一致
- `translation_memory_version` が現在の台帳ハッシュと一致
- `generated_at` が ISO-8601
- `checks` に V0〜V8 が含まれる
- `generator_version` が空でない

### スイートとレポート

- `suite="predeploy"`: V0〜V6
- `suite="deploy"`: V7〜V8
- `suite="all"`: すべて
- CLI は `verify-<lang>-predeploy.json` / `verify-<lang>-deploy.json` を保存
- 検証失敗は終了コード 5

---

## 11. パッケージ(L3)と manifest

### 11.1 処理(`run_package`)

1. `language` が `target_langs` に含まれること
2. L2 パス(既定は `../<root.name>-<lang>-mirror`)を決定
3. **V0〜V6 を再検証**し、`verify-<lang>-predeploy.json` を保存
4. 不合格なら `PackageBlockedError(stage="predeploy")`(終了コード 5)
5. L3 出力先を決定(既定は `../<root.name>-<lang>-deploy`)。L1 ルートと同じならエラー
6. 既存の L3 を削除し、L2 をコピー(除外ディレクトリ。`node_modules` と `.venv` はコピーしない)
7. L3 の `.py` / `.html` / `.htm` / `.jinja` / `.jinja2` / `.j2` から `cognate:id=` 追跡注記を除去
8. manifest を生成:
   - `manifest_id = man_<ULID26>`
   - `source_commit = git HEAD`(なければ null)
   - `source_hash = source_tree_hash(workspace)`
   - `glossary_hash`
   - `translation_memory_version = ledger_hash`
   - `translation_engine = {name: model or engine, version: model or "", configuration_hash}`
   - `generator_version = __version__`
   - `checks = ["V0", ..., "V8"]`
   - `generated_at = UTC ISO-8601`
9. manifest を `.cognatesync/manifest.json` と `cognatesync-manifest.json`(L3)に書き出す
10. **V7〜V8 を実行**し、`verify-<lang>-deploy.json` を保存
11. L3 のキャッシュ(`.pytest_cache` / `__pycache__` / `.ruff_cache` / `.mypy_cache`)を削除
12. 不合格なら `PackageBlockedError(stage="deploy")`
13. `package-<lang>.json` を保存(`{language, deploy, manifest}`)

### 11.2 重要事項

- L3 には `.cognatesync` を含めない
- L3 の `cognatesync-manifest.json` は必須
- `package` は V0〜V6 を通らない限り L3 を生成しない(P7 ゲート)
- 追跡注記の除去対象は `.py` / `.html` / `.htm` / `.jinja` / `.jinja2` / `.j2` / `.njk` / `.ts` / `.tsx` / `.js` / `.jsx` / `.mjs` / `.cjs`

---

## 12. ゲート(`cognatesync gate`)

### `--stage precommit`(既定)

- 高速監査(`run_audit(workspace, fast=True)`)のみ
- 終了コードは監査結果(0 / 3 / 4)

### `--stage full`

1. 対象言語が空なら入力エラー(2)
2. 監査(fast=False)。違反/未対応があればその終了コードで終了
3. ミラーを実行(`target_langs[0]`)。`TranslationError` は終了コード 6
4. V0〜V6 を実行し、`verify-<lang>-predeploy.json` を保存
5. 合格なら 0、不合格なら 5。summary に `package_eligible` を含む
- L3 自体は生成しない(`package` が担当)

---

## 13. spec コマンド

### 13.1 処理(`run_spec`)

- 入力: 仕様言語の Markdown
- `source_lang`(仕様言語)は引数 `language` または `config.target_langs[0]`(なければ `ja`)
- 翻訳方向: 仕様言語(`source_lang`)→ ソース言語(`target_lang` = `config.source_lang`)
- エンジン: `create_engine(config.translation)`(引数で差し替え可)
- 用語ペア: `oriented_glossary(glossary, source_lang, target_lang)`
- 翻訳関数:
  - テキストに仕様言語の文字(§7.4 の判定)が含まれない場合はそのまま返す
  - 含む場合はエンジンに `kind`(`document` / `message`)で依頼
  - `{name}` プレースホルダの集合が変わったら `TranslationError`
- Markdown 変換(`_translate_markdown`):
  - コードフェンス(3 連バッククォート)はそのまま保持
  - 見出し・リスト項目・段落を翻訳
  - **インラインコード(バッククォート)は翻訳せず保持**(`_translate_preserving_code`)
  - ブロック数をカウント

### 13.2 メッセージ抽出

- 対象の引用符: 「」、『』、“”(バッククォートは対象外)
- 仕様言語の文字(§7.4)を含むものだけ
- 同一テキストは最初の 1 回だけ、出現順
- 登録:
  - 既存の対象言語カタログに対応するテキストがあれば、そのキーを再利用
  - 新規は `spec.message.m001` から順に、既存キーをスキップして割当
  - 英語テキストはエンジンで翻訳(`kind="message"`)、status=`draft`
  - 仕様言語テキストは原文のまま、status=`approved`
  - プレースホルダは `extract_placeholders` で登録
- `--prune`: 現在の仕様に存在しない `spec.message.*` エントリをソース言語・仕様言語カタログから削除

### 13.3 用語(`--terms`)

- YAML は `terms:` のリスト、またはリスト直接
- 各項目: 仕様言語キー(`ja` など)、`en`(= ソース言語キー)、`identifier`(任意)、`note`(任意)
- 既存の (ソース言語, 仕様言語) ペアは追加しない
- 新規は `Term(id=new_id("term"), status="draft")` として追加

### 13.4 出力(`docs/instructions.en.md`)

必須 11 見出し:

1. Scope and non-goals
2. Functional requirements
3. Screens and navigation
4. Data model
5. Application structure
6. Localization architecture
7. Message catalog references
8. Comment and docstring rules
9. Validation and error handling
10. Tests and acceptance checks
11. CognateSync packaging requirements

- `Application structure` / `Tests` はスタック別の内容を追加:
  - `python-flask`: Flask 3 + Jinja2 3 + pytest、app/、app/templates/、tests/、`python -m pytest -q tests`
  - `node-express`: Express 5 + Nunjucks 3 + TypeScript(strict、nodenext、commonjs)、src/、src/templates/、tests/、`tsc -p tsconfig.json`、`node --test`
  - テスト規約: ソース言語・仕様言語の両方で通す、`t("key")` 比較、HTML 比較は `markupsafe.escape`、404 応答の形式差に依存しない、Nunjucks の空配列 truthiness(`items|length > 0`)、`data-testid` と JSON 状態 API
- `Message catalog references` に `- \`<key>\`: <ソース言語テキスト>` を列挙

### 13.5 結果と終了コード

- `SpecResult`: `output_path`、`translated_blocks`、`messages_added`、`terms_added`、`pruned`、`pruned_keys`、`messages`、`terms`
- CLI の summary: `output`、`translated_blocks`、`messages_added`、`terms_added`、`pruned`
- `TranslationError` → 6、`ValidationError` / `OSError` / `ValueError` → 2

---

## 14. CLI リファレンス

### 14.1 コマンド一覧

| コマンド | 主なオプション | 目的 |
|---|---|---|
| `init` | `--stack python-flask|node-express`、`--name`、`--hooks`、`--json` | ワークスペース初期化。config / glossary / en・ja カタログを作成。`--hooks` は git pre-commit に `cognatesync gate --stage precommit` を設置 |
| `spec` | `--input`、`--out`、`--terms`、`--lang`、`--prune`、`--json` | 日本語仕様 → 英語手順書、メッセージ・用語登録 |
| `rules` | `--out`、`--stdout`、`--check`、`--json` | AGENTS.md の生成・表示・検査 |
| `audit` | `--json`、`--fast` | 監査。`--fast` は AGENTS.md 検査を省略 |
| `gate` | `--stage precommit|full`、`--json` | ゲート |
| `ledger migrate` | `--dry-run`、`--json` | v1 台帳を言語別 v2 へ移行(バックアップ作成) |
| `glossary lookup` | クエリ、`--json` | 用語検索(source / target / identifier の部分一致、大小文字無視) |
| `glossary add-term` | `--en`、`--ja`、`--identifier`、`--note`、`--status`、`--json` | 用語追加 |
| `glossary add-message` | `--key`、`--text`、`--status`、`--json` | ソースカタログにメッセージ追加(既存キーはエラー) |
| `glossary list` | `--json` | 用語とソースメッセージの一覧 |
| `glossary extract` | `--json` | 使用/未解決/未使用/動的キーのレポート |
| `i18n import` | `--format`、`--input`、`--language`、`--status`、`--json` | 外部 i18n ファイルをインポートし YAML カタログへマージ |
| `i18n export` | `--format`、`--output`、`--language`、`--json` | YAML メッセージカタログを外部 i18n 形式へエクスポート |
| `projects list` | `--json` | モノレポのパッケージと共有用語集の一覧 |
| `projects graph` | `--json` | プロジェクト依存グラフとトポロジカル順の表示 |
| `projects impact` | `--changed`、`--since`、`--changed-file`、`--json` | 変更パスの影響を受けるパッケージの表示 |
| `projects audit` | `--package`、`--changed`、`--since`、`--changed-file`、`--fast`、`--no-cache`、`--json` | 選択パッケージの監査 |
| `projects mirror` | `--package`、`--changed`、`--since`、`--changed-file`、`--lang`、`--no-cache`、`--json` | 選択パッケージの L2 生成 |
| `projects verify` | `--package`、`--changed`、`--since`、`--changed-file`、`--lang`、`--suite`、`--no-cache`、`--json` | 選択パッケージの検証 |
| `projects package` | `--package`、`--changed`、`--since`、`--changed-file`、`--lang`、`--no-cache`、`--json` | 選択パッケージのパッケージ化 |
| `status` | `--json` | 設定・言語・用語数・メッセージ数 |
| `mirror` | `--lang`、`--out`、`--json` | L2 生成 |
| `verify` | `--lang`、`--mirror`、`--suite predeploy|deploy|all`、`--deploy`、`--json` | 検証 |
| `package` | `--lang`、`--mirror`、`--out`、`--json` | L3 生成 |
| `report` | `--json` | manifest とレポートの一覧 |
| `serve` | `--host`、`--port`、`--token`、`--viewer-token`、`--operator-token`、`--workspace NAME=PATH`、`--workers`、`--cost-per-million-tokens` | REST API + Web 管理画面 |
| `job list` | `--limit`、`--status`、`--json` | ジョブ一覧 |
| `job status <id>` | `--json` | ジョブ状態 |
| `mcp` | — | stdio MCP サーバー |
| `--version` | — | バージョン表示 |

### 14.2 JSON 出力

`make_result` の構造:

```json
{
  "schema_version": 1,
  "command": "audit",
  "status": "ok | violation | failed | unsupported | error | blocked",
  "exit_code": 0,
  "summary": {},
  "violations": [],
  "unsupported": [],
  "data": {}
}
```

- `data` はコマンドにより含まれる(含まれない場合もある)
- `violations` / `unsupported` はモデルをダンプ

### 14.3 終了コード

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

### 14.4 ワークスペース探索

- CLI は `Workspace.discover()` で、カレントディレクトリから親へ `.cognatesync/config.yaml` を探す
- 見つからなければエラー

---

## 15. サーバー(REST API / Web 管理画面 / ジョブ)

### 15.1 起動

- `create_app(workspace, token=None, start_worker=True, workspaces=None, workers=1, tokens=None, cost_per_million_tokens=0.0)`
- `serve` コマンド: host 既定 `127.0.0.1`、port 既定 `8000`、`--workers` 既定 `1`、追加ワークスペース用に `--workspace NAME=PATH` を複数指定可能
- token: `--token`(admin)または `COGNATESYNC_SERVER_TOKEN`、`--viewer-token` または `COGNATESYNC_SERVER_VIEWER_TOKEN`、`--operator-token` または `COGNATESYNC_SERVER_OPERATOR_TOKEN`
- ジョブワーカーは N スレッド(既定 1、ポーリング 0.5 秒)で、別ワークスペースは並列に実行し、同じワークスペース内のジョブは直列化する
- 起動時に `running` のままのジョブを `failed` に回復

### 15.2 認証

- いずれかの token が設定されている場合、`/v1/*`(ただし `/v1/health` を除く)に `Authorization: Bearer <token>` が必要
- ロールは `viewer` < `operator` < `admin`: GET は `viewer`、`POST /v1/jobs` と `POST /v1/jobs/{id}/cancel` は `operator`、`admin` は全操作可能
- token の欠落・不一致は 401、権限不足は 403
- token が未設定の場合、`/v1/*` は認証なし
- **Web 画面(`/`、`/web/*`)は認証対象外**(ローカルホスト利用を想定)

### 15.3 REST API

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/v1/health` | `{status: "ok", version}`(認証不要) |
| GET | `/v1/workspaces` | 全ワークスペースの名前とルートパス |
| GET | `/v1/metrics` | HTTP・ジョブのメトリクスとコスト見積もり |
| GET | `/v1/project` | config、用語数、メッセージ数、ユニット状態数、manifest(`workspace` 任意) |
| GET | `/v1/assets/glossary` | 用語集のダンプ(`workspace` 任意) |
| GET | `/v1/assets/messages?lang=` | メッセージカタログのダンプ(既定はソース言語、`workspace` 任意) |
| GET | `/v1/units` | 台帳のユニット一覧(言語別の translations / translation_statuses / origins を含む、`workspace` 任意) |
| GET | `/v1/reports` | レポートファイル名の一覧(`workspace` 任意) |
| GET | `/v1/reports/{name}` | レポート JSON(`workspace` 任意) |
| GET | `/v1/manifest` | manifest JSON(なければ 404、`workspace` 任意) |
| POST | `/v1/jobs` | ジョブ作成(202)。本文 `{type, language?, params?, idempotency_key?, workspace?, priority?}` |
| GET | `/v1/jobs?limit=&status=&workspace=` | ジョブ一覧(ワークスペースで絞り込み可能) |
| GET | `/v1/jobs/{id}` | ジョブ詳細 |
| POST | `/v1/jobs/{id}/cancel` | queued のキャンセルまたは running へのキャンセル要求。404 / 409 |

- OpenAPI: `/docs`、`/openapi.json`
- ワークスペース対象エンドポイントは既定で `default`。未知の `workspace` は 404(ジョブ作成は 400)

### 15.4 ジョブ

- 保存先: `.cognatesync/jobs.db`(SQLite、WAL)
- テーブル `jobs`: `id`、`type`、`status`、`language`、`params`、`summary`、`error`、`idempotency_key`、`created_at`、`started_at`、`finished_at`、`workspace`、`priority`、`progress`、`progress_message`、`cancel_requested`、`worker`、`duration_seconds`
- 種別: `audit` / `mirror` / `verify` / `package`
- 状態: `queued` / `running` / `succeeded` / `failed` / `unsupported` / `review-required` / `canceled`
- `idempotency_key` は一意。既存ならそのジョブを返す
- `claim_next` は `BEGIN IMMEDIATE` で、running ジョブを持たないワークスペースの queued のうち優先度が高いもの(`priority DESC, created_at, id`)を running に移す
- 同一ワークスペースで同時に running になるジョブは最大 1 件。複数ワーカーは別ワークスペースのジョブを並列実行する
- queued のキャンセルは `canceled` にし、running のキャンセルは `cancel_requested` を立てる。ワーカーは協調チェックポイントで `JobCanceled` を送出し `canceled` にする
- `progress` / `progress_message` はジョブ段階(0〜100)を表し、終了時に `worker` と `duration_seconds` を記録する
- 実行:
  - `audit`: 監査(fast=False)。成功/失敗/未対応、summary は監査サマリー
  - `mirror`: ミラー。監査ブロックは failed/unsupported、`TranslationError` は failed + error、summary は言語・パス・translated/reused/review_required/overridden/catalog_approved。`mirror-<lang>.json` を保存。`review_required > 0` なら status=`review-required`
  - `verify`: `params.suite`(既定 `predeploy`)、`params.mirror` / `params.deploy` 任意。`verify-<lang>-<suite>.json` を保存。checks サマリー。合格なら succeeded、不合格なら failed
  - `package`: `params.mirror` / `params.out` 任意。`PackageBlockedError` は failed + stage/checks。成功なら deploy パスと manifest_id
- ワーカーは例外を捕まえて `failed` にし、`error` に `ExceptionType: message` を入れる

### 15.5 Web 管理画面(日本語)

| パス | 画面 | 内容 |
|---|---|---|
| `/` | 概要 | プロジェクト情報、用語数、メッセージ数、ユニット状態、manifest、最近のジョブ、`audit` / `mirror` / `verify` / `package` の実行ボタン |
| `/web/jobs` | ジョブ | 一覧(最大 100 件)、種別・言語のフォームで投入、状態・時刻・エラー |
| `/web/jobs/{id}` | ジョブ詳細 | パラメータと結果サマリー |
| `/web/units` | 翻訳ユニット | 一覧、訳文の textarea と「override 保存」、訳文がある場合「承認」 |
| `/web/assets` | 対訳資産 | 用語集とメッセージカタログ(en/ja)の閲覧 |
| `/web/reports` | レポート | レポートのチェック結果(PASS/FAIL)と詳細 |

- override 保存は `.cognatesync/overrides/<lang>.yaml` に upsert し、台帳の status を `approved` にする
- 承認は台帳の status を `approved` にする(訳文が必要)
- Web 画面では config / 用語 / カタログの編集、spec の実行、ジョブのキャンセルはできない

### 15.6 可観測性

- 構造化ログはロガー `cognatesync.server` の JSON 行で、`server.started`、`server.stopped`、`job.created`、`job.finished`、`job.cancel` を出力する(ジョブ ID、種別、ワークスペース、状態、優先度、所要時間、ワーカーなどのフィールド)
- `GET /v1/metrics` は `schema_version`、`observed_at`、`http`(`requests`、`errors`、`total_seconds`、`by_status`、`by_route`)、`jobs`(`total`、`by_status`、`by_type`、`by_workspace`、`total_duration_seconds`、`average_duration_seconds`)、`workspaces`、`cost_estimate` を返す
- `cost_estimate` はワークスペースごとの台帳 `source_text` の文字数を合計し、トークン数を `ceil(chars / 4)`、`estimated_cost_usd = estimated_tokens / 1_000_000 * price_per_million_tokens` で見積もる

---

## 16. MCP エージェントモード

- 実行: `cognatesync mcp` または `cognatesync-mcp`(stdio)
- cwd から `Workspace.discover()` でワークスペースを探す
- 応答は英語のみ。日本語資産・秘密情報は返さない
- サーバー名: `cognatesync`

### ツール

| ツール | 引数 | 戻り値 |
|---|---|---|
| `session_start` | `project_id?` | `project_id`、`name`、`reference_stack`、`workspace_root`、`allowed_paths`、`message_function`、`catalog_dir`、`glossary`(英語用語と identifier)、`rules`(AGENTS.md ブロック)。ID 不一致は `{error}` |
| `lookup_term` | `query`、`context?` | `query`、`matches`(英語用語・identifier・status) |
| `classify_string` | `text`、`kind?` | `text`、`classification`(`translate` / `skip` / `review-required`)、`reason` |
| `register_ui_string` | `text`、`key`、`purpose?` | `status`、`key`、`text`、`placeholders`。キー不正・非ソース言語・重複は `{status: error, error}` |
| `audit_working_tree` | `paths?` | `passed`、`exit_code`、`summary`、`violations`、`unsupported` |
| `precommit_check` | `files?` | `passed`、`exit_code`、`violations`、`unsupported`(fast) |
| `report_violations` | `unit_ids?`、`files?` | `violations`(fast、フィルタ可能) |

- `classify_string`: 空 → skip、ソース言語プロファイル外の文字 → review-required、自然言語 → translate、それ以外 → skip
- `register_ui_string`: メッセージキー形式・ソース言語のみ・重複不可。draft でソースカタログに追加
- `paths` / `files` 引数は現実装ではフィルタに未使用(audit_working_tree / precommit_check)。`report_violations` は unit_ids / files でフィルタ

---

## 17. セキュリティ・運用

- API キーは環境変数(`translation.api_key_env`)。config に書かない
- MCP 応答は英語のみで、日本語資産・秘密情報を返さない
- Web 画面は認証なし。`127.0.0.1` で起動し、SSH トンネル等で使う。公開時はリバースプロキシで認証・TLS
- `--token` / `COGNATESYNC_SERVER_TOKEN` は `/v1` のみに作用
- L2 / L3 は手で編集しない
- `.cognatesync` は L3 に含めない
- 台帳・オーバーライド・カタログは CLI / Web 画面で更新する
- ジョブはワーカープールで処理し、別ワークスペースは並列、同一ワークスペース内は直列。サーバー再起動時、running のジョブは failed になる
- API token は RBAC(`viewer` / `operator` / `admin`)に対応。外部公開時は TLS と認証なしの Web 画面の保護を行う
- レポート・manifest・jobs.db は `.cognatesync/` 配下に蓄積される

---

## 18. テストと品質

- テスト: **285 passed, 1 skipped**(2026-12-26 時点)
- テスト配置: `tests/unit`、`tests/integration`、fixtures `tests/fixtures/sample_l1`(Flask)と `sample_node`(Node)
- ruff: `src`、`tests`、`experiments`、`e2e` でクリーン
- 実験スクリプト: `experiments/`(評価、M3、realistic)
- M3 結果: 30/30 最終完了(100%)、パイプライン成功率 100%、false pass 0、個別アプリ専用の本体修正 0、修正シナリオ 6 項目
- realistic 結果: 5/5 V0〜V8 + 5/5 Playwright E2E、91 pytest
- ポーカー: V0〜V8 合格、英語 L1・日本語 L3 の E2E 合格
- 詳細は `docs/m3/execution_record.md`、`docs/m3/realistic_e2e_report.md`、`docs/m3/poker_cognatesync_report.md`

---

## 19. 制約・既知の制限

- **参照スタック**: `python-flask` と `node-express` のみ。他のフレームワーク・言語は未対応(抽出アダプターの追加が必要)
- **ソース言語**: 既定は英語。監査・spec・MCP の検出は言語プロファイル(§7.4)で行い、ja / ko / fr などに対応。参照スタックの実行時カタログは `locales/<lang>.json` 形式
- **テンプレートの strict 監査**: 2 文字以上の英字を含む bare テキストは CS-A001(意図した仕様)。1 文字記号は許容
- **Python/TS の自然言語判定**: 1 語だけの文字列は検出しない(ヒューリスティック)。テンプレートは strict で検出
- **翻訳エンジン**: OpenAI 互換 API のみ。PLaMo 3 Translate 向けの `plamo_chat_template` に対応
- **テンプレートの t() キー**: 静的キー(クォート文字列の第 1 引数、kwargs 付き含む)と動的キーを検出。テンプレート内の複雑な式は対象外
- **V6 のブラウザチェック**: `v6_browser` は対象言語のテキストと `expect_text` を確認するスモークチェック。複数画面・操作を伴う宣言的な Playwright E2E は `v6_scenarios` を使う。既存の E2E テストは `v6_commands` で実行できる
- **Web 画面**: 認証なし、config / 用語 / カタログの編集・spec 実行・ジョブキャンセルは不可
- **サーバー**: 複数ワークスペース・複数ワーカースレッド(既定 1)。ジョブはワークスペース別キューで管理し、同一ワークスペースで同時実行するジョブは最大 1 件。Web 画面は認証なし
- **人間レビュー**: 翻訳の承認は自動では強制されない(`review-required` は V1 で失敗)
- **古いメッセージキー**: `spec --prune` で削除可能。ターゲットカタログの余分なキーは V1 で検出
- **Windows(Docker)再現確認**: Linux 環境で確認済み。Windows 側の確認は別途
- **D5(人間による翻訳品質評価)**: 自動基準のみ。人間評価は未実施

---

## 20. 付録

### 20.1 config.yaml の例

```yaml
schema_version: 1
project_id: proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W
name: sample-inventory
source_lang: en
target_langs:
  - ja
reference_stack: python-flask
scan:
  include: []
  exclude: []
  respect_gitignore: true
  use_default_excludes: true
  max_file_bytes: null
  follow_symlinks: false
i18n:
  function: t
  catalog_dir: locales
translation:
  engine: openai_compatible
  endpoint: http://192.0.2.20:1234/v1
  model: plamo-3-translate-31b-MLX-4bit
  api_key_env: PLAMO_API_KEY
  params:
    mode: plamo_chat_template
    temperature: 0
    max_tokens: 1024
    stop:
      - "<|plamo:tag|>"
      - "<|plamo:bos|>"
  context_lines: 2
  context_max_chars: 400
  prompt_profile: default
  split_threshold: 2000
  tm_enabled: true
  tm_min_chars: 40
checks:
  setup_commands: []
  v5_commands:
    - python -m pytest -q tests
  v6_commands:
    - python -m pytest -q tests/test_gui.py
  v6_browser:
    command: python -m flask --app app run --port 5055
    url: http://127.0.0.1:5055/
    expect_text: []
    timeout_seconds: 30
    executable_path: /usr/bin/google-chrome
  v6_scenarios:
    - name: poker-flow
      url: http://127.0.0.1:5055/
      timeout_seconds: 30
      steps:
        - action: click
          selector: '[data-testid="button-hint"]'
        - action: assert_text
          selector: '[data-testid="hint"]'
          text_by_lang:
            en: "Your win rate is about"
            ja: "あなたの勝率は約"
        - action: goto
          url: /rules
        - action: screenshot
          path: rules.png
      languages:
        en:
          expect_text: ["Poker rules"]
          expect_scripts: ["Latin"]
          lang: en
        ja:
          expect_text: ["ポーカーのルール"]
          expect_scripts: ["Katakana"]
```

### 20.2 manifest の例

```json
{
  "schema_version": 1,
  "manifest_id": "man_01MA88W90021HJ923TEBPHNXXP",
  "project_id": "proj_01MA85YGWRZS9ET52RZJ66Z9K7",
  "source_commit": null,
  "source_hash": "sha256:...",
  "language": "ja",
  "glossary_hash": "sha256:...",
  "translation_memory_version": "sha256:...",
  "translation_engine": {
    "name": "plamo-3-translate-31b-MLX-4bit",
    "version": "plamo-3-translate-31b-MLX-4bit",
    "configuration_hash": "sha256:..."
  },
  "generator_version": "0.1.0",
  "checks": ["V0", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8"],
  "generated_at": "2026-12-20T07:42:00+00:00"
}
```

### 20.3 監査結果(JSON)の例

```json
{
  "schema_version": 1,
  "command": "audit",
  "status": "violation",
  "exit_code": 4,
  "summary": {
    "files_scanned": 6,
    "units": 126,
    "message_keys": 18,
    "violations": 1,
    "unsupported": 0
  },
  "violations": [
    {
      "code": "CS-A001",
      "file": "app/templates/index.html",
      "line": 10,
      "kind": "template-text",
      "message": "hard-coded natural-language text",
      "suggestion": "Move the text to the message catalog and use t(\"key\").",
      "unit_id": null
    }
  ],
  "unsupported": []
}
```

### 20.4 マーカー

| 場所 | 書式 |
|---|---|
| Python | `# cognate:skip` / `# cognate:translate` / `# cognate:id=cs_<ULID26>` |
| TS/JS | `// cognate:skip` / `/* cognate:skip */` / `// cognate:translate` / `// cognate:id=cs_<ULID26>` |
| Jinja2/Nunjucks | `{# cognate:skip #}` / `{# cognate:translate #}` / `{# cognate:id=cs_<ULID26> #}` |
| HTML テンプレート | `<!-- cognate:skip -->` など |

### 20.5 既定の出力パス

- L2: `../<root.name>-<lang>-mirror/`
- L3: `../<root.name>-<lang>-deploy/`
- レポート: `.cognatesync/reports/`
- manifest: `.cognatesync/manifest.json`、L3 に `cognatesync-manifest.json`
- AGENTS.md: ルートの `AGENTS.md`
- spec 出力: `docs/instructions.en.md`
- ジョブ DB: `.cognatesync/jobs.db`

### 20.6 コミット履歴(主なもの)

| コミット | 内容 |
|---|---|
| `e85453e` | M1-A: コア、CLI 骨格、AGENTS.md、ローカルゲート |
| `867ea3e` | M1-B: 翻訳エンジン、台帳、ミラー、V0〜V8、パッケージ、manifest |
| `e384aa4` | M1-C: Node.js 参照スタック、エンジン評価 |
| `d7518f0` | M2: ローカルサーバー、MCP、Web コンソール |
| `f9e7393` | M2 残項目: spec、オーバーライド/承認 UI、Docker、Playwright V6 |
| `94b857e` | M3 準備: 30 ケース、15 仕様、手順、統計・ケーススクリプト |
| `7d29d7c` | M3 実行: 30 ケース結果、L1 アプリ、修正シナリオ、一般修正 |
| `9aca0b8` | realistic 試験: 5 アプリ、仕様、パイプライン + E2E 結果 |
| `b0bac30` | P1/P2 改善: 監査強化、spec のコード保護、テスト容易性、`spec --prune` |
| `5213889` | ポーカー: 仕様、遊べる L1/L3、レビュー済み日本語訳、両言語 E2E |
| `f67182f` | 開発報告書 |
| `9d80ecc` | 利用ガイド |
| `79688f2` | PR-12: 翻訳コンテキスト、長文分割、翻訳メモリ |
| `b13273d` | PR-13: V6/V7 へ宣言的なシナリオ E2E を統合 |
| `74deb44` | PR-14: i18n 形式の相互運用(6 形式) |
| `d5521fa` | PR-15: モノレポ/プロジェクトグラフと共有用語集 |
| `0c579d6` | PR-16: マルチワーカー/複数ワークスペース/RBAC/可観測性 |

### 20.7 参考

- `docs/plan/CognateSync仕様案_20261220.md`: 設計仕様
- `docs/plan/CognateSyncアーキテクチャ検討_20261215.md`: アーキテクチャ
- `docs/plan/CognateSync開発報告書_20261220.md`: 開発報告
- `docs/plan/CognateSync利用ガイド_20261226.md`: 利用ガイド
- `docs/m3/execution_record.md`: M3 実行記録
- `docs/m3/realistic_e2e_report.md`: realistic 試験
- `docs/m3/poker_cognatesync_report.md`: ポーカー実装
- `docs/m3/p1_p2_improvements.md`: P1/P2 改善
