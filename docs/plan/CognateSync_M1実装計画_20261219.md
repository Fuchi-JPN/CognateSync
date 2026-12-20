# CognateSync M1 実装計画(core + CLI 雛形 / AGENTS.md 生成 / 検証ゲート)

- **版**: v0.1
- **作成日**: 2026-12-19
- **位置づけ**: 仕様案 v0.2 に基づく M1 の実装計画。最初の実装単位 M1-A の詳細を中心に、M1 全体の分割と完了条件を定義する
- **前提文書**: CognateSync仕様案_20261219.md v0.2 / CognateSyncアーキテクチャ検討_20261215.md / CognateSync_M0決定_20261219.md
- **制約**: 完全ローカル完結(D19)。外部SaaS・課金契約は使わない。MCP・Web管理画面は M1 では実装しない(M2)

---

## 1. M1 のゴール

### 1.1 企画書 M1 の出口条件

- Python / Node.js 各言語で最低1件が最終成果物(L3)まで到達
- ID注記除去後の起動確認
- 主要な技術的阻害要因を説明できる

### 1.2 本計画の焦点(ユーザー指定)

**core + CLI 雛形、AGENTS.md 生成、検証ゲート** を最優先で実装する。アーキテクチャ検討の結論どおり:

- エージェント向けの最汎用手段は **AGENTS.md(`cognatesync rules`)と CLI**
- 強制面は **pre-commit フック + ローカル検証ゲート(`cognatesync gate`)**、保証の最終根拠は core の `package` 生成条件
- MCPサーバーは M2(ただし core の関数シグネチャは M1 から7ツール粒度で設計する)

### 1.3 M1 の3段階

| 段階 | 内容 | 完了条件(出口) |
|---|---|---|
| **M1-A** | 基盤: リポジトリ、core、資産スキーマ、ID、CLI雛形、`init`、`rules`(AGENTS.md)、`audit`(Python/Jinja2)、`gate --stage precommit`、pre-commitフック、テスト | サンプルL1で audit/gate が正しい終了コードを返し、AGENTS.md 生成・`--check`・フック設置が動く |
| **M1-B** | 翻訳パイプライン最小: 翻訳エンジンアダプター(OpenAI互換)、`glossary` 抽出/登録、台帳、`mirror`(ja)、`verify`(V0〜V5)、`package`、`report`、`status`、`gate --stage full`、manifest | 1つのPython GUIアプリで L1→L2→V1〜V5合格→L3→V7〜V8合格に到達 |
| **M1-C** | Node.js 参考構成 + 三層実験: TS/Nunjucks アダプター、同パイプライン、各言語1〜2アプリ、翻訳モデル評価(D5)、阻害要因レポート | 企画書 M1 の出口条件を満たす |

**今回の実装対象は M1-A。** M1-B/C は概要のみ §14 に記す。

---

## 2. リポジトリ構成(M1-A)

```text
CognateSync/
  pyproject.toml
  README.md
  .gitignore
  docs/
    plan/                       # 既存の企画・仕様・本計画
  src/
    cognatesync_core/
      __init__.py
      ids.py                    # ULID生成・ID検証
      models.py                 # pydanticモデル(config/term/message/unit/...)
      workspace.py              # .cognatesync/ のレイアウトとパス解決
      config.py                 # config.yaml の読み書き
      assets/
        glossary.py             # 用語集の読み書き・検証
        messages.py             # メッセージカタログの読み書き・検証
      extract/
        base.py                 # 抽出結果の共通モデル(Unit, Violation)
        python_adapter.py       # ast + tokenize
        jinja2_adapter.py       # jinja2 lexer + html.parser
      audit/
        markers.py              # cognate:skip / cognate:translate / cognate:id の解釈
        rules.py                # 監査ルール定義(コード付き)
        runner.py               # audit 実行・集計
      rules/
        template.py             # AGENTS.md テンプレート
        agents_md.py            # 生成・--check
      gate/
        runner.py               # ローカル検証ゲート
      report/
        schemas.py              # --json 出力の安定スキーマ
  tests/
    unit/
    integration/
    fixtures/
      sample_l1/                # 準拠した英語正本サンプル(最小Flaskアプリ)
      sample_l1_violations/     # 違反注入用フィクスチャ(または生成関数)
  experiments/                  # PLaMo検証など既存の実験
```

- console script: `cognatesync = cognatesync_cli.main:main`
- パッケージは `src/` レイアウト、`pip install -e .` で開発
- M2 で `cognatesync_mcp` / `cognatesync_server` / `cognatesync_web` を兄弟パッケージとして追加する前提の構成

## 3. 依存とツール(M1-A)

| 種別 | 選定 |
|---|---|
| Python | 3.12 |
| CLI | Click 8.x |
| モデル検証 | Pydantic v2 |
| YAML | PyYAML(safe_load) |
| テンプレート解析 | Jinja2 3.x(lexer)+ stdlib `html.parser` |
| Python解析 | stdlib `ast` + `tokenize` |
| テスト | pytest 8.x |
| Lint | ruff |
| ULID | 内部実装(`ids.py`)。外部依存にしない |

翻訳HTTPクライアントは M1-B で stdlib `urllib` を使う(既存の `experiments/plamo_smoke_test.py` と同じ方式)。外部サービス不要、ネットワークアクセスは翻訳時のみ。

## 4. 資産スキーマ(M1-Aで確定する範囲)

`.cognatesync/` のレイアウト:

```text
.cognatesync/
  config.yaml          # プロジェクト設定
  glossary.yaml        # 用語集
  messages/
    en.yaml            # L1 のメッセージカタログ
    ja.yaml            # 日本語カタログ(M1-B以降)
```

`config.yaml` の最小例:

```yaml
schema_version: 1
project_id: proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W
name: sample-inventory
source_lang: en
target_langs: [ja]
reference_stack: python-flask        # python-flask | node-express
i18n:
  function: t
  catalog_dir: locales
translation:
  engine: openai_compatible
  endpoint: http://192.0.2.20:1234/v1
  model: plamo-3-translate-31b-MLX-4bit
  api_key_env: PLAMO_API_KEY
  params: {}                         # エンジン固有の拡張パラメータ
```

`glossary.yaml` / `messages/en.yaml` は仕様案 付録Aの論理スキーマに従い、生成IDは M0 確定形式(§3.3)を使う。V0相当のスキーマ・ID・参照・重複・欠落の検査を、読み込み時に Pydantic + 追加検査で行う。

## 5. CLI 仕様(M1-Aの実装範囲)

| コマンド | M1-A | 内容 |
|---|---|---|
| `cognatesync --version` | ✔ | バージョン表示 |
| `cognatesync init` | ✔ | `.cognatesync/` と config を初期化。`--stack python-flask|node-express`、`--hooks` で pre-commit フック設置 |
| `cognatesync rules` | ✔ | AGENTS.md 生成。`--out`、`--stdout`、`--check` |
| `cognatesync glossary` | ✔(最小) | `lookup` / `add-term` / `add-message` / `list` |
| `cognatesync audit` | ✔ | Python + Jinja2 の監査。`--json`、`--fast` |
| `cognatesync gate` | ✔ | `--stage precommit`(audit のみ)。`--stage full` は M1-B |
| `cognatesync status` | ✔(最小) | 設定・資産の概要表示 |
| `mirror` / `verify` / `package` / `report` / `spec` / `serve` / `job` | M1-B以降 | 骨格のみ用意し、未実装は終了コード1 |

- 終了コードは仕様案 §6.1 の 0〜7 を共通語とする。M1-A が返すのは 0(成功)、1(一般失敗)、2(入力・設定不正)、3(未対応構文)、4(監査違反)
- `--json` 出力は `report/schemas.py` の安定スキーマに従う(共通キー: `schema_version` / `command` / `status` / `exit_code` / `summary` / `violations[]` / `unsupported[]`)
- サーバー・ネットワーク不要で完結する

## 6. AGENTS.md 生成(`cognatesync rules`)

- **生成対象**: L1 リポジトリのルート `AGENTS.md`
- **更新方式**: ファイル全体を上書きせず、`<!-- cognatesync:rules:start -->` 〜 `<!-- cognatesync:rules:end -->` の区間だけを生成・更新する。区間外は利用者の自由記述(ビルドコマンドなど)として保持する
- **決定的出力**: タイムスタンプを含めない(再現性 A5)。代わりに `config_hash` / `glossary_hash` をコメントで記録する
- **内容**:
  - 仕様案 付録Cの英語規約(コメント/docstring は英語、`t("key")` 必須、識別子は用語集に従う、ミラー/デプロイ版を触らない、`# cognate:skip` など)
  - i18n 機構の使い方(`t("key")`、カタログ位置 `locales/{lang}.json`)
  - 用語集の英語側情報(用語 → identifier)。日本語原文は入れない(P4)
  - マーカー(`cognate:skip` / `cognate:translate` / `cognate:id=cs_...`)の説明
  - 参照構成の指定(`python-flask` / `node-express`)
- **`--check`**: 再生成した区間とディスク上の区間を比較し、一致で 0、不一致で 1(ゲートからは違反として扱う)。決定的出力によりテスト可能
- 注: AGENTS.md は「補助面」の成果物。生成内容の正しさは audit 側の検査(V3 用語一致など)が最終担保する

## 7. audit の検査項目(M1-A)

### 7.1 Python

- **ハードコード自然言語**: `t("key")` に包まれていない文字列リテラルで、自然言語らしいもの(空白を含む・日本語を含む等)を検出 → F1
- **非英語コメント/docstring**: コメント・docstring に英語以外の文字(日本語等)を検出 → F1
- **未解決メッセージキー**: `t("key")` のキーが `messages/en.yaml` に存在しない → F1
- **未対応構文**: 構文解析に失敗、または f-string 式部など保護すべき箇所の抽出に失敗 → F2(終了コード3)
- **マーカー不整合**: `cognate:id=` の形式不正など → F1
- **t() の使い方**: リテラルキー以外の動的キーは警告/違反とする

### 7.2 Jinja2 テンプレート

- テキストノード・属性(`title` / `placeholder` / `alt` / `aria-label`)のハードコード自然言語 → F1
- `{{ }}` / `{% %}` の保護(式部を翻訳対象にしない)
- 未対応のテンプレート構文は黙って素通しせず F2

### 7.3 マーカー

- `# cognate:skip`(同じ行の末尾、または直前行)で明示的に翻訳対象外
- `# cognate:translate` で自動分類に頼らず翻訳対象化
- `# cognate:id=cs_...` で Translation Unit ID を明示
- 正確な構文は M1-A 実装時に `markers.py` で確定し、README に記載する

### 7.4 出力

- 違反はコード付き(例: `CS-A001` ハードコード文字列、`CS-A002` 非英語コメント、`CS-A003` 未解決キー、`CS-A004` マーカー不整合、`CS-A101` 未対応構文)
- 各違反: コード / ファイル / 行 / 種別 / メッセージ / 推奨修正 / (あれば)ユニットID
- `--json` の安定スキーマ、`--fast` は最小検査(構文解析+マーカー)でコミット前用

## 8. 検証ゲートとフック

- **`cognatesync gate --stage precommit`**(M1-A): `audit --fast` を実行し、終了コードをそのまま返す
- **`cognatesync gate --stage full`**(M1-B): `audit` → `mirror` → `verify`(V0〜V5)を順に実行し、package可否を表示する(実際のL3生成は `package` が manifest を検査して行う)
- **pre-commit フック**: `cognatesync init --hooks` が `.git/hooks/pre-commit` を生成:

```sh
#!/bin/sh
exec cognatesync gate --stage precommit
```

- フックは早期失敗用。`git commit --no-verify` で回避できるため保証と数えない。**保証の最終根拠は `package` が V1〜V6 合格 manifest なしに L3 を生成しないこと(P7)** であり、これは M1-B で実装する
- 外部CIは不要。GitHub Actions 等は任意の追加手段としてのみ後日テンプレート化する

## 9. テスト計画

- **ユニットテスト**: ID生成・検証(形式、ソート性、一意性)、モデル検証(V0相当)、workspace パス解決、Python 抽出(コメント/docstring/文字列/マーカー)、Jinja2 抽出(テキスト/属性/保護式)、監査ルール(テーブル駆動)、AGENTS.md 生成の決定性、`--check`、終了コード
- **統合テスト**: `tests/fixtures/sample_l1/`(準拠した英語正本)で `init` → `rules` → `audit` 0 → `gate --stage precommit` 0。違反注入で 4、構文エラーで 3。フックスクリプトの実行確認
- **CLIテスト**: subprocess(または Click CliRunner)で終了コードと `--json` スキーマを検証
- **ネットワーク不要**: M1-A は翻訳を呼ばない
- カバレッジ目安: 主要モジュール 80% 以上

## 10. タスク分解と実施順(M1-A)

| # | タスク | 内容 | 依存 |
|---|---|---|---|
| T1 | リポジトリ初期化 | ローカル `git init`、`pyproject.toml`、`src/` レイアウト、ruff/pytest 設定、`.gitignore`、初回コミット | — |
| T2 | core 基盤 | `ids.py`(ULID)、`models.py`、`workspace.py`、`config.py`、`glossary.py`、`messages.py`、読み込み時検証 | T1 |
| T3 | CLI 雛形 | Click エントリポイント、`--version`、終了コードヘルパ、`--json` 出力、`init`、`status` | T2 |
| T4 | Python 監査 | `python_adapter.py`、`markers.py`、`audit/rules.py`、`runner.py`、フィクスチャ | T2 |
| T5 | Jinja2 監査 | `jinja2_adapter.py`、テンプレート違反ルール | T4 |
| T6 | AGENTS.md 生成 | `rules/template.py`、`agents_md.py`、区間マーカー、`--check` | T2, T3 |
| T7 | 検証ゲート | `gate/runner.py`、`--stage precommit`、`init --hooks`、フック実行テスト | T4, T5, T6 |
| T8 | 仕上げ | README(クイックスタート)、コマンドリファレンス、テスト補完、デモ実行 | T7 |

実施順は T1 → T2 → (T3, T4) → T5 → T6 → T7 → T8。

## 11. M1-A 完了条件(Definition of Done)

- [ ] `pip install -e .` が成功し、`cognatesync --version` が動く
- [ ] `cognatesync init --stack python-flask --hooks` が `.cognatesync/` と pre-commit フックを生成する(冪等)
- [ ] `cognatesync rules` が AGENTS.md の生成区間を出力し、`--check` が決定的に判定する
- [ ] `cognatesync audit` が準拠フィクスチャで 0、違反注入で 4、未対応構文で 3 を返す
- [ ] `cognatesync audit --json` の出力が安定スキーマに従う
- [ ] `cognatesync gate --stage precommit` が audit の終了コードを正しく伝播する
- [ ] pre-commit フックが `git commit` 時に実行される(テストで確認)
- [ ] 全テストがパスし、ネットワークなしで完結する
- [ ] README のクイックスタートが手順どおりに動く

## 12. リスクと対処

| リスク | 対処 |
|---|---|
| 監査ヒューリスティックの誤検出 | 保守的なルールで開始し、マーカーで明示制御。テーブル駆動テストで網羅 |
| Jinja2 解析の複雑さ | Jinja2 の lexer で式部を保護し、HTML は `html.parser` で処理。未対応構文は F2 で明示失敗 |
| AGENTS.md の利用者編集との衝突 | 生成区間を `cognatesync:rules:start/end` で区切り、区間外を保持。`--check` は区間のみ比較 |
| スコープ膨張(MCP/Web) | M1-A では実装しない。CLI の関数は M2 の7ツール粒度で設計だけしておく |
| リポジトリが未 git | T1 でローカル `git init`(リモート不要、D19) |
| 翻訳の非決定性(M1-B) | V2/V3検査と manifest 記録で担保(本計画の範囲外) |

## 13. M1-B / M1-C の概要(参考)

**M1-B**: 翻訳エンジンアダプター(OpenAI互換、PLaMo設定)、翻訳ユニット台帳と再対応付け、`glossary` 抽出、`mirror`(ja)、`verify`(V0〜V5)、`package`(注記除去・V7)、`report`、`gate --stage full`、manifest。デモ: 最小Flaskアプリで L1→L3。

**M1-C**: Node.js 参考構成(TypeScript + Express + Nunjucks)、Nunjucks アダプター、同パイプライン、各言語1〜2アプリの三層実験、翻訳モデル評価(D5、80ユニット)、技術的阻害要因のレポート。

**既存の検証済み事項**: PLaMo 3 Translate の実機検証(2026-12-15、`experiments/plamo_smoke_test.py`)で正常系7件・異常系5件がガイドどおりに動作することを確認済み。M1-B の翻訳アダプター実装はこれを再利用する。

---

*本計画の承認後、T1 から実装を開始する。*
