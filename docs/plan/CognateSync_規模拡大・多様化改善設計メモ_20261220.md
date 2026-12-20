# CognateSync 規模拡大・多様化改善設計メモ

- **版**: 2026-12-20
- **対象**: CognateSync 0.1.0(2026-12-20 時点の実装)
- **位置づけ**: 現在より大規模・多様なソースコードを扱うための改善提案、PR 分割、受け入れ基準、ベンチマーク条件を定義する設計メモ
- **関連文書**: [詳細仕様書](./CognateSync詳細仕様書_20261220.md)、[開発報告書](./CognateSync開発報告書_20261220.md)、[利用ガイド](./CognateSync利用ガイド_20261220.md)

---

## 0. エグゼクティブサマリ

現行の CognateSync は、**単一スタック・全木一括走査・逐次翻訳・単一ターゲット言語** に最適化されている。M3 の 30 ケース、realistic 5 ケース、ポーカー実装までは十分に機能するが、10,000 ファイル超のモノレポ、複数言語・複数フレームワークが混在するリポジトリ、クライアント側 JS 中心のアプリ、複数ターゲット言語の同時運用には、そのままでは対応しきれない。

本メモでは、調査で確認したボトルネックを踏まえ、次の 5 系統の改善を提案する。

1. **探索・再マッチ・検証のアルゴリズムとキャッシュ**(規模)
2. **翻訳実行の並列化・チェックポイント・翻訳メモリ**(規模・コスト)
3. **アダプターのプラグイン化と tree-sitter 等による多言語対応**(多様性)
4. **複数ターゲット言語を同時に維持できる台帳設計**(多様性)
5. **シナリオ型 E2E と大規模向け検証・運用基盤**(品質・運用)

優先順位は、**P0 = 既存の設計・検証契約を変えずに効く規模改善**、**P1 = 多様性・多言語対応の本丸**、**P2 = 大規模運用・エコシステム** とする。

| 優先 | 改善 | 対象 | 期待効果 |
|---|---|---|---|
| P0 | 探索の枝刈り、再マッチのインデックス化、解析キャッシュ、翻訳のチェックポイント/並列化、依存ディレクトリのコピー回避 | 規模 | 大規模リポジトリでの実用性を確保 |
| P1 | アダプターレジストリ、tree-sitter 汎用アダプター、inline script/JSX 対応、言語別台帳、言語非依存検証、コンテキスト付与/TM | 多様性 | 多言語・多スタック・多ターゲット言語へ拡張 |
| P2 | i18n 形式相互運用、モノレポ/プロジェクトグラフ、マルチワーカー、観測性、仕様差分・影響分析 | 運用・エコシステム | 大規模チーム・長期運用に対応 |

---

## 1. 背景と現状

### 1.1 現行パイプライン

CognateSync は、英語正本(L1)を唯一の編集対象とし、日本語監査ミラー(L2)と日本語デプロイ(L3)を生成する監査可能な多言語ソース生成基盤である。現行の主要処理は次のとおり。

1. **audit**: ソースツリーを走査し、翻訳対象 unit・メッセージキー・違反・unsupported を収集する
2. **collect_units / rematch**: 翻訳対象を抽出し、既存台帳と再対応付けする
3. **translate**: 未翻訳 unit を翻訳エンジンに渡し、台帳と対象メッセージカタログを更新する
4. **mirror**: L2 ツリーを生成し、翻訳を反映する
5. **verify V0〜V8**: 資産整合性、網羅性、プレースホルダ保護、用語一貫性、構造等価性、ビルド/テスト、GUI、デプロイ整合性、来歴を検証する
6. **package**: V0〜V6 合格後に L3 を生成し、manifest を付与する

CLI、FastAPI サーバー、Web 管理画面、MCP サーバーは同一 core 関数を共用している。

### 1.2 調査で確認したボトルネック

#### 1.2.1 探索が全木走査になっている

[`discover_source_files`](../../src/cognatesync_core/audit/runner.py) は `workspace.root.rglob("*")` で全ファイルを列挙してから `EXCLUDED_DIRS` で除外している。`node_modules` や `.venv` の中も一度走査してから捨てるため、依存ディレクトリが大きいほど無駄が大きい。[`source_tree_hash`](../../src/cognatesync_core/pipeline/tree.py) も全ファイルを走査し、全ファイルを読み込んでハッシュを計算する。

**実測**: 1 ソースファイル + `node_modules` 配下 20,000 ファイルの一時ツリーで、`discover_source_files` は **1.901 秒**。ディレクトリを走査時に枝刈りする同等の walk は **0.000 秒(表示上)** だった。

除外リストは固定で、`.gitignore`、`include`/`exclude` 設定、`target`/`.next`/`coverage`/`vendor` などの一般的なビルド出力への対応がない。

#### 1.2.2 再マッチが O(N²) になっている

[`rematch`](../../src/cognatesync_core/pipeline/rematch.py) は、各 unit について台帳全体を複数回走査する(明示 ID、メッセージキー、パス+構造パス、ソースハッシュ+構造パス、ソースハッシュ+種別)。台帳が大きくなると、unit 数 × 台帳エントリ数の比較が発生する。

**実測(合成データ、明示 ID なし)**:

| unit 数 | rematch 時間 |
|---:|---:|
| 250 | 0.012 秒 |
| 500 | 0.036 秒 |
| 1,000 | 0.116 秒 |
| 2,000 | 0.340 秒 |
| 4,000 | 1.518 秒 |

倍増ごとに約 3〜4 倍になっている。10,000〜50,000 unit のリポジトリでは、verify が rematch を複数回呼ぶため、数秒〜数十秒単位で効いてくる。

#### 1.2.3 検証で同じ解析を何度も実行している

[`verify/runner.py`](../../src/cognatesync_core/verify/runner.py) では、V1 が `run_audit(fast=True)` と `_assignments()`(collect_units + rematch)を実行し、V2 と V3 が `_assignments()` を再実行し、V4 がファイルを再読込・再パースし、V8 が `source_tree_hash` で全ファイルを再読込する。同じリポジトリを 4〜5 回解析している状態である。

#### 1.2.4 翻訳が逐次・1 unit 1 リクエスト・チェックポイントなし

[`run_mirror`](../../src/cognatesync_core/mirror/runner.py) は、unit ごとに `engine.translate()` を逐次呼び出し、全 unit の完了後に `write_ledger()` を 1 回だけ実行する。

- 並列化・バッチ化・重複排除なし
- ネットワークエラーや 429/5xx のリトライ・バックオフなし
- 途中で失敗すると、それまでの翻訳結果が台帳に保存されていない
- 同じ文字列が複数ファイルにあっても、unit ごとに別々に翻訳する
- `config.params.context` の単一文字列以外、ファイルパス・関数/クラス文脈・周辺コード・既存訳を渡していない

#### 1.2.5 スタック・言語が固定されている

[`Config.reference_stack`](../../src/cognatesync_core/models.py) は `python-flask` / `node-express` の 2 値である。

- `node-express` 以外では JS/TS の走査を丸ごと止めている。**Python-Flask プロジェクトのフロントエンド JS/TS は翻訳対象外**である。
- テンプレートエンジンはスタック単位で Jinja2 / Nunjucks を切り替えており、1 プロジェクト内で複数テンプレートエンジンを使えない。
- 対応アダプターは Python AST、TS/JS の字句スキャナー、Jinja2、Nunjucks、HTML テンプレートのみである。Java/Kotlin/C#/Go/Rust/Ruby/PHP/Swift/C/C++/Shell/SQL などは未対応である。
- `<script>` 内は `inline-script` として unsupported になる。単一 HTML + クライアント JS のポーカーゲームのようなケースは現状通せない。
- メッセージカタログは独自 YAML 形式のみで、gettext `.po`、ARB、XLIFF、Android `strings.xml`、iOS `.strings` などの既存 i18n 資産を取り込めない。

#### 1.2.6 複数ターゲット言語を同時に維持できない

[`LedgerUnit`](../../src/cognatesync_core/models.py) は `current_translation: TranslationText | None` を 1 つしか持たない。`target_langs` はリストで定義されているが、台帳は「最後に翻訳した 1 言語」しか保持しない。

**実測**: サンプルワークスペース(19 unit)で `ja` → `fr` の順に `mirror` を実行すると、`fr` 実行後に全 unit の `current_translation` が `fr` になり、`V1(ja)` が 19 件の untranslated で失敗した。

関連して、V6 は「ページに CJK が含まれること」を日本語版の合格条件にしており、`contains_cjk` は監査・spec・MCP の判定にも使われている。日本語以外のターゲット言語(韓国語・アラビア語・欧州言語など)には、この判定系がそのまま使えない。

#### 1.2.7 翻訳コンテキストと長文対応が弱い

- 翻訳リクエストには `config.params.context` の単一文字列しか渡せず、ファイルパス・言語・関数/クラス名・周辺コード・直前/直後の unit・既存訳が渡らない。
- 長い docstring やコメントを分割する仕組みがなく、モデルのコンテキスト超過時は失敗する。`max_tokens` は既定 1024 で、`length` のとき 1 回だけ倍にして再試行する。
- `spec` は `contains_cjk` で翻訳要否を判定し、`「」『』“”` の引用符だけをメッセージとして抽出する。**日本語以外のマイナー言語の仕様書は対象外**である。また段落・見出し・リスト項目ごとに逐次翻訳し、チェックポイントや差分翻訳はない。
- プレースホルダ抽出は `{name}` のみで、`protected_tokens` も Jinja プレースホルダとバッククォート以外は見ない。printf `%s`、ICU `{count, plural, ...}`、i18next 補間、シェル `${VAR}` などは V2 の保護対象外である。

#### 1.2.8 実行基盤が単一ワーカー

[`JobWorker`](../../src/cognatesync_server/jobs.py) は 1 スレッド・1 ワークスペース・1 キューである。ジョブは直列実行され、大規模プロジェクトの mirror/verify/package を並列化できない。`gate full` とジョブ実行は `target_langs[0]` だけを使うため、複数ターゲット言語のワークフローも未配線である。

### 1.3 既知の制約との関係

[詳細仕様書](./CognateSync詳細仕様書_20261220.md) の「19. Constraints and Known Limitations」には、次のような既知の制約がすでに記載されている。

- reference stack は `python-flask` と `node-express` のみ
- `<script>` は unsupported
- `python-flask` では `.js` / `.ts` を走査しない
- V6 は CJK の有無と `expect_text` のみ
- `.njk` の tracking annotation 除去が対象外
- サーバーは 1 workspace / 1 worker

本メモは、これらを大規模化・多様化の観点から整理し、**既存の制約を解消しつつ、その先のスケール設計まで含めた改善計画** を定義するものである。

### 1.4 目標

- **規模**: 10,000 ファイル超、100,000 unit 超、複数パッケージを含むモノレポでも実用的な時間で audit / mirror / verify / package を実行できること
- **多様性**: 複数のプログラミング言語、フレームワーク、テンプレートエンジン、i18n 形式、クライアント側 JS アプリを扱えること
- **多言語**: 日本語以外のターゲット言語を同時に維持でき、言語ごとの検証・レビューができること
- **品質**: コンテキストを渡し、長文を分割し、翻訳メモリを活用して、大規模コードベースでも翻訳品質を落とさないこと
- **監査可能性**: 速度・拡張性と引き換えに、台帳・manifest・V0〜V8・レポートの決定性と明示性を失わないこと
- **ローカルファースト**: 翻訳エンジンは OpenAI 互換 API を基本とし、ローカル LLM でも実用的に動くこと

---

## 2. 設計方針

1. **監査可能性を最優先する**: 最適化後も、台帳・manifest・V0〜V8・レポートの決定性を維持する。`unsupported` と `review-required` を黙ってスキップしない。
2. **増分処理を基本にする**: 全木を毎回解析・コピー・翻訳するのではなく、変更されたファイル・unit・言語だけを処理する。キャッシュは入力(内容、設定、アダプター、用語集、モデル設定)から決定できる形にする。
3. **探索は枝刈りする**: 除外ディレクトリは走査しない。`.gitignore` と設定可能な include/exclude を尊重する。
4. **アダプターはプラグイン化する**: 言語・テンプレート・i18n 形式ごとにアダプターを登録し、コアは拡張子・設定・検出結果で選択する。`reference_stack` はスキャフォールド用に残しても、抽出の可否を決める唯一の基準にしない。
5. **台帳は言語別に持つ**: 1 unit に対して複数ターゲット言語の翻訳・状態・来歴を保持できるようにする。
6. **翻訳はコンテキストと検証を伴う**: ファイル・シンボル・周辺コード・用語集・既存訳を渡し、長文は分割する。翻訳メモリは文脈と設定を含むキーで管理する。
7. **検証は共有解析とシナリオで行う**: V1/V2/V3/V4 で同じ解析を繰り返さず、E2E は複数画面・操作・アサーションを設定できるようにする。
8. **計測してから最適化する**: `benchmarks/` に再現可能な計測を置き、PR ごとに before/after を記録する。

**非目標**:

- ライブ翻訳への回帰(静的リポジトリに対する翻訳・監査・再生成という方針は維持する)
- クラウド SaaS への依存(ローカル LLM を first-class に保つ)
- 監査可能性を犠牲にした高速化(キャッシュで違反や unsupported を隠さない)
- 全言語・全フレームワークの一括対応(まず TS/TSX + inline script、次に主要言語へ段階的に拡大する)
- テスト用の日本語仕様書(`docs/m3/specs/`)の英語版を置くこと(仕様書は CognateSync の翻訳入力であり、英語版は置かない)

---

## 3. 改善提案

### 3.1 規模(A): インデックス・増分・並列化

#### A1. 探索の枝刈りと設定可能な除外

- `os.walk(topdown=True)` で、除外ディレクトリを `dirnames` から取り除き、走査自体を行わない。
- `.gitignore` の尊重、`scan.include` / `scan.exclude`、デフォルト除外(`node_modules`, `.venv`, `venv`, `target`, `.next`, `coverage`, `vendor`, `dist`, `build`, `.git`, `.cognatesync` など)をサポートする。
- バイナリファイル・巨大ファイル(例: 1MB 超)をスキップし、`unsupported` ではなく「対象外」としてレポートできるようにする。
- `discover_source_files` と `source_tree_hash` で共通の探索ロジックを使う。

**期待効果**: 走査時間を「全ファイル数」から「ソースファイル数」に比例させる。20k ファイルの例では 1.9 秒 → ほぼ 0 秒。

#### A2. Workspace index / 解析キャッシュ

- ファイル内容ハッシュ + アダプター設定 + ツールバージョンをキーに、抽出結果(units、message keys、unsupported)をコンテンツアドレスでキャッシュする。
- audit / collect_units / verify で 1 回の解析結果を共有する `AnalysisContext` を導入し、変更ファイルだけ再解析する。
- キャッシュは `.cognatesync/cache/` などに置き、`--no-cache` で無効化できるようにする。
- キャッシュキーには、アダプターのバージョン、設定、用語集、モデル設定、ツールバージョンを含める。

**期待効果**: V1/V2/V3/V4 の重複解析をなくし、verify を 2〜5 倍高速化する。

#### A3. 再マッチのインデックス化

- 5 段階のマッチングを、`id` / `message_key` / `(path, structure_path)` / `(source_hash, structure_path)` / `(source_hash, kind)` の辞書インデックスで O(N) にする。
- 衝突時のみ候補集合を調べ、あいまい一致は従来どおり `review-required` にする。
- 既存のマッチング優先順位と意味論は変えない。

**期待効果**: 4,000 unit で 1.5 秒 → 数十ミリ秒台。10k〜50k unit でも実用的に。

#### A4. ストリーミング来歴・ハッシュ

- `source_tree_hash` を git tree hash または per-file manifest に置き換え、全ファイルをメモリに読まない。
- 除外ロジックを A1 と共通化する。
- manifest には、ツールバージョン、設定ハッシュ、用語集ハッシュ、台帳ハッシュ、アダプター構成を含める。

**期待効果**: V8/package の I/O とメモリを削減する。

#### A5. コピー戦略の改善

- mirror/package で依存ディレクトリ(`node_modules`, `.venv` など)をコピーしない。
- 代わりに `setup_commands`(例: `npm ci`, `pip install -e .`)を mirror/deploy で実行できるようにする。
- 未変更ファイルはハードリンクまたはコピーオンライトで共有する `copy_mode` を設定可能にする。
- node-express のテスト用フィクスチャは `node_modules` が 45MB・1,304 ファイルある。現状はこれを mirror/package にコピーする設定になっている。

**期待効果**: Node プロジェクトの 45MB〜GB 単位のコピーを回避し、V5 の依存セットアップを明示的に管理できる。

#### A6. 翻訳のチェックポイント・再開・並列化

- unit バッチごとに台帳を原子的に保存する。失敗時は再開可能にする。
- HTTP 429/5xx/ネットワークエラーに指数バックオフでリトライする。
- ワーカー数・レート制限・タイムアウトを設定可能にする。
- 重複文字列は同一実行内で 1 回だけ翻訳して fan-out する。
- 翻訳結果の検証(保護トークン、用語集、空文字、長さ)は従来どおり unit ごとに行う。

**期待効果**: 大規模翻訳の時間・コスト・失敗時損失を大幅に削減する。ローカル LLM の遅さ・不安定さを吸収する。

### 3.2 多様性(B): アダプターのプラグイン化と対応言語拡大

#### B1. アダプターレジストリ

- `reference_stack` から抽出を切り離し、ファイル拡張子・設定・検出結果でアダプターを選ぶ。
- 1 プロジェクト内で Python + TS + Jinja2 + Nunjucks を混在可能にする。
- プラグイン API を公開し、新しい言語・フレームワークをコア変更なしで追加できるようにする。
- `reference_stack` は `init` のスキャフォールドとデフォルト設定に残すが、抽出の可否を決める唯一の基準にしない。

#### B2. tree-sitter ベースの汎用アダプター

- tree-sitter の文法とクエリで、コメント・docstring・文字列リテラルのバイト範囲を抽出する。
- Java/Kotlin/C#/Go/Rust/Ruby/PHP/Swift/C/C++/Shell/SQL などをカバーする。
- Python AST と TS 字句スキャナーは、高速な特化バックエンドとして残す。
- 構文エラーは `unsupported` として明示し、部分的な抽出で誤魔化さない。
- バイト範囲は UTF-8 のオフセットで保持し、ミラー適用時に安全に置換する。

#### B3. フロントエンド/テンプレートの拡張

- JSX/TSX、Vue、Svelte、Astro、EJS、Handlebars、ERB、Blade、Thymeleaf、Razor などに対応する。
- `<script>` / `<style>` を埋め込み言語として抽出し、HTML 内のオフセットに反映する。
- CSS/SCSS コメントも対象にする。
- テンプレートエンジンはファイル単位・設定単位で選択できるようにする。

#### B4. i18n 形式の相互運用

- gettext `.po`、ARB、XLIFF、i18next JSON、Android `strings.xml`、iOS `.strings` の import/export に対応する。
- `t()` 以外のキー抽出(`$t`, `i18next.t`, `gettext`, `FormattedMessage`, ICU)をプラグイン化する。
- 複数形・ICU MessageFormat を保護トークンとして扱う。

#### B5. モノレポ/プロジェクトグラフ

- 複数パッケージ・サービスを 1 つのワークスペースで扱う。
- パッケージごとの設定、共有用語集、依存グラフ、影響範囲の計算をサポートする。
- `projects:` マニフェストでパッケージ境界を定義し、パッケージ単位に増分処理する。

### 3.3 複数ターゲット言語(C)

#### C1. 言語別台帳

- `LedgerUnit.current_translation` を `translations: dict[str, TranslationText]` に拡張し、言語ごとの status / origin / cache を保持する。
- 既存台帳のマイグレーションと後方互換を用意する。
- 台帳スキーマのバージョンを上げ、V0 で検証する。

#### C2. 言語非依存の検出・検証

- `contains_cjk` 依存を廃し、Unicode script / 言語プロファイルで判定する。
- V6 は「CJK 必須」ではなく、設定された `expect_text` / `expect_scripts` / `lang` 属性で検証する。
- audit / spec / MCP も同様に一般化する。
- `spec` の入力言語も CJK に限定せず、設定されたソース言語で判定する。

#### C3. 言語別の用語集・翻訳メモリ・レビュー

- 言語ごとの用語ペア、翻訳メモリ、レビューキュー、品質指標を分離する。
- V3 の用語一致も言語別の正規化(大文字小文字、語形、Unicode 正規化)に対応する。

### 3.4 翻訳品質・コンテキスト(D)

#### D1. コンテキスト付与

- 翻訳リクエストにファイルパス、言語、unit 種別、囲む関数/クラス/コンポーネント、周辺コード、直前/直後の unit、用語集、既存訳、プロジェクトドメインを渡す。
- エンジンごとにプロンプトプロファイル(system/user、PLaMo chat template、plain)を定義する。

#### D2. 長文 unit の分割とトークン管理

- 長い docstring/コメントを段落・文単位に分割し、オーバーラップ付きで再結合する。
- モデルのコンテキスト長に応じて動的に `max_tokens` を計算する。
- 失敗時は分割・縮小・別モデルへフォールバックする。

#### D3. 翻訳メモリと重複排除

- `(source_hash, kind, glossary_hash, context_key)` で TM を構築する。
- 同一実行内の重複は 1 回だけ翻訳する。
- TM ヒットは来歴に記録し、用語集・モデル・設定変更で無効化する。
- 文脈依存の衝突は `review-required` にする。

#### D4. エンジンの堅牢化と拡張

- リトライ/バックオフ、レート制限、並列度設定、構造化出力(JSON)によるバッチ翻訳、OpenAI 互換以外のエンジンアダプター、モデルフォールバックをサポートする。

### 3.5 検証・運用(E)

#### E1. シナリオ型 E2E を V6/V7 に統合

- 複数 URL/ルート、操作手順、アサーション、スクリーンショットを設定可能にする。
- プロジェクト既存の Playwright テストを再利用する。
- ターゲット言語ごとの期待テキスト/スクリプトを検証する。

#### E2. ビルド/テストマトリクス

- コマンドごとの `cwd` / `env` / `timeout` / `retries`、サービス起動/停止、並列シャード、テスト選択、キャッシュを設定可能にする。

#### E3. サーバー/ジョブのスケール

- マルチワーカー、ワークスペースごとのキュー、優先度、キャンセル、進捗/再開、認証/RBAC、複数ワークスペースの同時実行に対応する。

#### E4. 観測性とベンチマーク

- 構造化ログ、メトリクス(走査時間、unit 数、翻訳トークン数、TM ヒット率、検証時間、キャッシュヒット率)、コスト見積もりを追加する。
- `benchmarks/` に合成リポジトリと OSS リポジトリの計測ハーネスを置く。

#### E5. 仕様の差分翻訳・影響分析

- 見出し文脈を付与したチャンク翻訳、仕様の差分から変更 unit を特定、影響するファイル・検証だけ再実行する。
- 安定したメッセージキーとクロスリファレンスを維持する。

---

## 4. 提案する設定例(未実装)

```yaml
schema_version: 1
project_id: proj_...
name: sample-inventory
source_lang: en
target_langs: [ja, fr]

scan:
  include: ["src/**", "app/**", "templates/**"]
  exclude: ["**/node_modules/**", "**/.venv/**", "**/dist/**", "**/coverage/**"]
  respect_gitignore: true
  max_file_bytes: 1000000

adapters:
  - language: python
    extensions: [".py"]
  - language: typescript
    extensions: [".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"]
  - template: jinja2
    extensions: [".html", ".jinja", ".jinja2", ".j2"]
  - template: nunjucks
    extensions: [".njk"]

translation:
  engine: openai_compatible
  endpoint: http://127.0.0.1:8000/v1
  model: plamo-3-translate-31b
  concurrency: 4
  retry:
    max_attempts: 3
    backoff_seconds: 1.0
  checkpoint_every: 50
  params:
    timeout: 600
    max_tokens: 2048

checks:
  setup_commands: ["npm ci"]
  v5_commands: ["pytest", "npm test"]
  v6_browser:
    command: "python -m flask --app app run --port 5000"
    url: "http://127.0.0.1:5000/"
    expect_text: []
    expect_scripts: ["Hiragana", "Katakana", "Han"]
```

---

## 5. PR 分割と実装タスク

### 5.1 PR 一覧

| PR | タイトル | 優先 | 依存 | 主な範囲 |
|---|---|---|---|---|
| PR-01 | 探索の枝刈りと設定可能な除外 | P0 | - | discovery, config, tree hash |
| PR-02 | 再マッチのインデックス化 | P0 | - | pipeline/rematch |
| PR-03 | Workspace index / 解析キャッシュ | P0 | PR-01, PR-02 | audit, units, verify |
| PR-04 | 翻訳実行のチェックポイント・リトライ・並列化 | P0 | - | translate, mirror, ledger |
| PR-05 | 依存ディレクトリのコピー回避と setup hooks | P0 | - | mirror, package, checks |
| PR-06 | スタック非依存の JS/TS 走査とファイル単位テンプレート選択 | P0 | PR-01 | audit, units, template_select, package |
| PR-07 | アダプターレジストリ | P1 | PR-06 | extract, adapters, config |
| PR-08 | tree-sitter 汎用アダプター(まず TS/TSX) | P1 | PR-07 | extract, adapters |
| PR-09 | inline script / JSX/TSX 対応 | P1 | PR-08 | template_html, extract, mirror, verify |
| PR-10 | 言語別台帳とマイグレーション | P1 | - | models, ledger, mirror, verify, gate, jobs |
| PR-11 | 言語非依存の検出・検証 | P1 | PR-10 | audit, verify, spec, MCP |
| PR-12 | コンテキスト付与・長文分割・翻訳メモリ | P1 | PR-04 | translate, mirror, spec |
| PR-13 | シナリオ型 E2E を V6/V7 に統合 | P1 | - | verify, config, checks |
| PR-14 | i18n 形式の相互運用 | P2 | PR-07 | assets, adapters, CLI |
| PR-15 | モノレポ/プロジェクトグラフ | P2 | PR-07, PR-10 | config, discovery, pipeline |
| PR-16 | マルチワーカー/マルチワークスペース/観測性 | P2 | PR-04 | server, jobs, report |

### 5.2 P0 PR の詳細

#### PR-01: 探索の枝刈りと設定可能な除外

**目的**: 全木走査をやめ、除外ディレクトリを走査しない。`.gitignore` と include/exclude をサポートする。

**変更範囲**:

- `scan` 設定の追加(`include`, `exclude`, `respect_gitignore`, `max_file_bytes`)
- `os.walk(topdown=True)` による枝刈り探索の実装
- `discover_source_files` と `source_tree_hash` の共通化
- デフォルト除外の拡充(`target`, `.next`, `coverage`, `vendor`, `dist`, `build`, `node_modules`, `.venv` など)
- テスト: 除外ディレクトリが走査されないこと、`.gitignore`、include/exclude、巨大ファイル、シンボリックリンク

**受け入れ基準**:

- [ ] 既存の M3 30 ケース、realistic 5 ケース、ポーカーで audit の結果が変わらない
- [ ] `pytest` 全件合格、`ruff` クリーン
- [ ] 除外ディレクトリ内のファイルが `files_scanned` に数えられない
- [ ] `.gitignore` に従う設定と従わない設定の両方でテストがある
- [ ] 既存の `source_tree_hash` と互換性のあるハッシュ、または明示的なバージョンアップと移行がある
- [ ] README/詳細仕様書に設定を追記

**ベンチマーク条件**:

- データセット: DS-01(1 ソースファイル + `node_modules` 配下 20,000 ファイル)
- コマンド: `python benchmarks/bench_discovery.py --dataset synthetic_discovery`
- 指標: `discover_source_files` の wall time、peak RSS、`files_scanned`
- 目標: ベースライン 1.901 秒 → **0.1 秒未満**(95% 以上削減)
- 再現性: キャッシュクリア、3 回中央値、同一マシン

**リスク**: `.gitignore` の解釈差、symlink の扱い、Windows のパス区切り。既存の除外対象を減らすと誤検出が増えるため、デフォルトは保守的にする。

#### PR-02: 再マッチのインデックス化

**目的**: rematch の計算量を O(N²) から O(N) にする。

**変更範囲**:

- `rematch` 内に `id` / `message_key` / `(path, structure_path)` / `(source_hash, structure_path)` / `(source_hash, kind)` のインデックスを構築
- 既存の優先順位と `review-required` の意味論を維持
- テスト: 明示 ID、重複、削除、移動、あいまい一致

**受け入れ基準**:

- [ ] 既存の rematch テストの出力が同一
- [ ] 明示 ID、メッセージキー、パス+構造パス、ソースハッシュ+構造パス、ソースハッシュ+種別の 5 段階の優先順位が維持されている
- [ ] 衝突時に `review-required` になるケースのテストがある
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-02(250 / 500 / 1,000 / 2,000 / 4,000 / 10,000 unit、明示 ID なし)
- コマンド: `python benchmarks/bench_rematch.py --units 4000`
- 指標: rematch の wall time、倍増ごとのスケーリング比
- 目標: 4,000 unit で **0.2 秒未満**、倍増ごとの比 **2.5 倍未満**

**リスク**: インデックスのキー衝突・重複の扱い。既存のリスト順序に依存する挙動がないか確認する。

#### PR-03: Workspace index / 解析キャッシュ

**目的**: audit / collect_units / verify で同じ解析を繰り返さない。

**変更範囲**:

- `AnalysisContext` の導入(1 回の解析結果を V1〜V4 で共有)
- ファイル内容ハッシュ + アダプター設定 + ツールバージョンによる抽出結果キャッシュ
- `--no-cache` と `.cognatesync/cache/` の管理
- キャッシュ無効化のテスト(ファイル変更、設定変更、アダプター/ツールバージョン変更)

**受け入れ基準**:

- [ ] predeploy verify が 1 回の解析パスで V1〜V4 を実行する
- [ ] ファイル変更時に該当ファイルだけ再解析される
- [ ] 設定・用語集・アダプターバージョン変更でキャッシュが無効化される
- [ ] キャッシュなしでも同じ結果になる
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-03(1,000 ファイル / 5,000 unit の合成ワークスペース)
- コマンド: `python benchmarks/bench_verify.py --dataset synthetic_workspace --suite predeploy`
- 指標: predeploy verify の wall time、V1〜V4 の解析回数、キャッシュヒット率
- 目標: ベースライン比 **2 倍以上高速化**、未変更ツリーでキャッシュヒット率 **90% 以上**

**リスク**: キャッシュの肥大化、無効化漏れによる古い結果の返却。キャッシュキーに全入力を含め、テストで無効化を保証する。

#### PR-04: 翻訳実行のチェックポイント・リトライ・並列化

**目的**: 大規模翻訳の時間・コスト・失敗時損失を削減する。

**変更範囲**:

- `translation.concurrency`, `retry.max_attempts`, `retry.backoff_seconds`, `checkpoint_every` の設定
- unit バッチごとの原子的な台帳保存
- 429/5xx/ネットワークエラーの指数バックオフ
- 重複文字列の同一実行内 1 回翻訳
- 再開時の重複翻訳防止
- テスト: 失敗注入、並列実行、再開、重複排除

**受け入れ基準**:

- [ ] 翻訳途中で失敗しても、成功済み unit が台帳に保存されている
- [ ] 再開時に成功済み unit を再翻訳しない
- [ ] 一時的な 429/5xx でリトライし、最終的に成功する
- [ ] 並列実行でも台帳の unit 状態が決定的である
- [ ] 保護トークン・用語集の検証は unit ごとに維持されている
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-03 または 1,000 unit の合成データ、fake engine(100ms/unit)
- コマンド: `python benchmarks/bench_translation.py --units 1000 --latency-ms 100 --concurrency 8`
- 指標: wall time、翻訳リクエスト数、再開時間、重複翻訳数
- 目標: 逐次比 **4 倍以上高速化**(8 並列)、失敗後の再開で完了済み分を再翻訳しない
- 追加: 10% の一時失敗を注入して、最終成功率 100%

**リスク**: 並列度によるモデル負荷、レート制限、台帳の同時書き込み。SQLite または原子的な rename で保存し、並列書き込みを避ける。

#### PR-05: 依存ディレクトリのコピー回避と setup hooks

**目的**: `node_modules` / `.venv` などの依存ディレクトリを mirror/package にコピーしない。

**変更範囲**:

- `mirror`/`package` の除外に `node_modules` / `.venv` を追加
- `checks.setup_commands` の追加(mirror/deploy の V5 前に実行)
- `copy_mode`(copy / hardlink / symlink)の設定(可能なら)
- node-express のテストフィクスチャで `node_modules` なしでも V5 が通るようにする

**受け入れ基準**:

- [ ] mirror/deploy に `node_modules` / `.venv` が含まれない
- [ ] `setup_commands` が V5 の前に実行される
- [ ] Node フィクスチャで V0〜V8 が通る
- [ ] Python フィクスチャで既存の V0〜V8 が通る
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-04(`tests/fixtures/sample_node`、`node_modules` 45MB / 1,304 ファイル)
- コマンド: `python benchmarks/bench_mirror_package.py --dataset node_fixture`
- 指標: mirror/package の wall time、出力サイズ、コピーしたファイル数
- 目標: `node_modules` をコピーしないことで、mirror/package の時間とサイズを **50% 以上削減**

**リスク**: 依存をコピーしないと V5 が動かないプロジェクトがある。`setup_commands` を必須にできる設定と、従来のコピーを残す opt-in を用意する。

#### PR-06: スタック非依存の JS/TS 走査とファイル単位テンプレート選択

**目的**: `reference_stack` に依存せず、JS/TS とテンプレートをファイル単位で扱う。

**変更範囲**:

- `reference_stack != "node-express"` のとき `script_files = []` にする処理を削除
- JS/TS を全スタックで走査(ただし `minified`/`vendor` は除外)
- テンプレートエンジンをファイル拡張子・設定で選択
- package の `_TEMPLATE_SUFFIXES` に `.njk` / `.ts` / `.js` / `.tsx` / `.jsx` を追加し、tracking marker 除去を統一
- テスト: Python-Flask + JS/TS、Node-Express + `.njk`

**受け入れ基準**:

- [ ] Python-Flask プロジェクトの JS/TS が audit/collect_units の対象になる
- [ ] Node-Express の `.njk` の `cognate:id=` が package 後に除去される
- [ ] 既存の M3 30 ケース、realistic 5 ケース、ポーカーが回帰しない
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-05(Python-Flask + JS/TS + Jinja2、Node-Express + Nunjucks の混在フィクスチャ)
- コマンド: `python benchmarks/bench_mixed_stack.py --dataset mixed_stack`
- 指標: audit の unit 数、unsupported 数、V0〜V8 の成否
- 目標: JS/TS が対象になり、既存ケースの回帰なし

**リスク**: JS/TS を全スタックで走査すると、vendored/minified ファイルが大量に拾われる。除外と `max_file_bytes` を併用する。

### 5.3 P1 PR の詳細

#### PR-07: アダプターレジストリ

**目的**: 言語・テンプレートアダプターをプラグイン化し、コア変更なしに追加できるようにする。

**変更範囲**:

- `AdapterRegistry` の導入
- Python / TypeScript / Jinja2 / Nunjucks をレジストリに登録
- ファイル拡張子・設定・検出結果によるアダプター選択
- 既存の `reference_stack` はデフォルト設定に残す

**受け入れ基準**:

- [ ] 既存の抽出結果が同一
- [ ] 新しいアダプターを登録するテストがある(ダミーアダプター)
- [ ] 1 プロジェクト内で複数アダプターが共存できる
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**: 既存フィクスチャで抽出時間の回帰がないこと(±10% 以内)。

#### PR-08: tree-sitter 汎用アダプター(まず TS/TSX)

**目的**: tree-sitter でコメント・docstring・文字列を抽出し、多言語対応の基盤を作る。

**変更範囲**:

- tree-sitter の依存追加とバージョン固定
- TS/TSX の tree-sitter アダプター(まずプロトタイプ)
- 構文エラー時の `unsupported`
- バイト範囲によるミラー適用
- 既存の TS 字句スキャナーとの比較テスト

**受け入れ基準**:

- [ ] TS/TSX の有効なファイルで `unsupported` が出ない
- [ ] コメント・docstring・文字列の抽出結果が既存スキャナーと一致する(テストフィクスチャ)
- [ ] 構文エラーは `unsupported` になる
- [ ] ミラー適用後もコード構造が一致する(V4)
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-06(小規模 React/TSX アプリ)
- 指標: 抽出時間、unit 数、unsupported 数
- 目標: 既存 TS 字句スキャナーの **2 倍以内**の時間で、TSX を扱えること

**リスク**: tree-sitter の文法バージョン、パーサーのメンテナンス、UTF-8 オフセットの扱い。構文エラーを黙って無視しない。

#### PR-09: inline script / JSX/TSX 対応

**目的**: `<script>` 内の JS と JSX/TSX を翻訳対象にする。

**変更範囲**:

- `<script>` / `<style>` を埋め込み言語として抽出
- HTML 内のオフセットに翻訳を反映
- JSX/TSX のテキスト・属性の抽出
- V4 の構造等価性チェックを埋め込み言語に対応
- 単一 HTML ポーカーゲームのプロトタイプで検証

**受け入れ基準**:

- [ ] `<script>` 内のコメント・UI 文字列が翻訳対象になる
- [ ] `inline-script` の `unsupported` が出なくなる
- [ ] V4 が HTML + JS の構造等価性を検証できる
- [ ] ポーカー単一 HTML プロトタイプで audit/mirror/V4 が通る
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-07(単一 HTML ポーカーゲーム)
- 指標: unit 数、unsupported 数、V4 の成否、ブラウザでの表示
- 目標: `inline-script` の unsupported 0、V4 合格

**リスク**: HTML 内の埋め込み言語の境界検出、テンプレート構文との干渉。tree-sitter の HTML/JS グラマーを使う。

#### PR-10: 言語別台帳とマイグレーション

**目的**: 複数ターゲット言語の翻訳を同時に保持する。

**変更範囲**:

- `LedgerUnit` の `translations: dict[str, TranslationText]` 化
- 言語ごとの status / origin / cache
- 台帳スキーマのバージョンアップと v1→v2 マイグレーション
- mirror / verify / gate / jobs / manifest の言語別対応
- テスト: ja + fr 同時実行、V1/V2/V3 両言語、V8 manifest

**受け入れ基準**:

- [ ] ja と fr を同時に維持し、両方の V1 が通る
- [ ] 言語を切り替えても以前の翻訳が消えない
- [ ] 既存台帳が自動またはコマンドで移行できる
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-08(サンプルワークスペース、ja + fr)
- 指標: 言語別の翻訳保持、V1 の成否、台帳サイズ
- 目標: 2 言語同時で両方 V1 合格、翻訳の上書きなし

**リスク**: 台帳の互換性、manifest のハッシュ、既存テストの更新。移行スクリプトとロールバックを用意する。

#### PR-11: 言語非依存の検出・検証

**目的**: 日本語以外のターゲット言語に対応する。

**変更範囲**:

- `contains_cjk` 依存の廃止または一般化
- Unicode script / 言語プロファイル
- V6 の `expect_text` / `expect_scripts` / `lang` 対応
- audit / spec / MCP の一般化
- テスト: ja / ko / fr

**受け入れ基準**:

- [ ] V6 が ja / ko / fr で動作する
- [ ] `contains_cjk` のハードコードが残っていない
- [ ] 既存の日本語ケースが回帰しない
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**: 機能テスト中心。V6 の実行時間が既存比で大幅に増えないこと。

**リスク**: スクリプト判定の精度、混在言語のページ。設定で明示できるようにする。

#### PR-12: コンテキスト付与・長文分割・翻訳メモリ

**目的**: 翻訳品質とコストを改善する。

**変更範囲**:

- 翻訳リクエストへのコンテキスト追加(ファイル、シンボル、周辺コード、既存訳、用語集)
- プロンプトプロファイル
- 長文 unit の分割・再結合
- 翻訳メモリと重複排除
- テスト: コンテキストのキャプチャ、長文、TM ヒット、重複排除

**受け入れ基準**:

- [ ] 翻訳リクエストにファイル・シンボル・周辺情報が含まれる
- [ ] 長い docstring が分割されても保護トークンが保持される
- [ ] TM ヒットが来歴に記録され、設定変更で無効化される
- [ ] 既存の翻訳テストが回帰しない
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-03 または重複の多い合成データ
- 指標: 翻訳リクエスト数、トークン数、wall time、TM ヒット率
- 目標: 重複データでリクエスト数 **30% 以上削減**、長文 10,000 文字の unit が成功

**リスク**: コンテキスト増によるトークン増、TM の文脈不一致、プロンプトによる品質変化。A/B 評価とサンプルレビューを行う。

#### PR-13: シナリオ型 E2E を V6/V7 に統合

**目的**: 大規模 UI を複数画面・操作で検証する。

**変更範囲**:

- `v6_scenarios` 設定(URL、操作、アサーション、スクリーンショット)
- Playwright シナリオランナー
- プロジェクト既存の E2E テストの再利用
- ターゲット言語ごとの期待テキスト/スクリプト
- テスト: 複数画面、操作、失敗ケース

**受け入れ基準**:

- [ ] 複数画面・操作のシナリオが実行できる
- [ ] 失敗時にどのステップで失敗したかレポートされる
- [ ] 既存の `v6_browser` が後方互換で動作する
- [ ] ポーカーアプリの両言語でシナリオが通る
- [ ] `pytest` 全件合格、`ruff` クリーン

**ベンチマーク条件**:

- データセット: DS-07(ポーカー)または DS-06(TSX アプリ)
- 指標: シナリオ実行時間、成否、スクリーンショット数
- 目標: 2 画面以上のシナリオが両言語で成功

**リスク**: テストの flakiness、サービスの起動待ち、ブラウザ依存。リトライとタイムアウトを設定可能にする。

### 5.4 P2 PR の詳細

#### PR-14: i18n 形式の相互運用

- gettext `.po`、ARB、XLIFF、i18next JSON、Android `strings.xml`、iOS `.strings` の import/export
- 既存形式のキー抽出と保護トークン
- 受け入れ基準: サンプルファイルの round-trip、既存 YAML カタログとの共存
- ベンチマーク: 1,000 メッセージの import/export 時間

#### PR-15: モノレポ/プロジェクトグラフ

- `projects:` マニフェスト、パッケージ境界、共有用語集、依存グラフ、影響分析
- 受け入れ基準: 2 パッケージのモノレポでパッケージ単位に audit/mirror/verify
- ベンチマーク: パッケージ単位の増分実行時間

#### PR-16: マルチワーカー/マルチワークスペース/観測性

- マルチワーカー、ワークスペース別キュー、優先度、進捗、キャンセル、認証/RBAC
- 構造化ログ、メトリクス、コスト見積もり
- 受け入れ基準: 4 ジョブの並列実行、メトリクスの出力
- ベンチマーク: 4 ジョブの wall time、スループット

---

## 6. 共通の受け入れ基準

すべての PR に共通する条件:

- [ ] `pytest` 全件合格
- [ ] `ruff` クリーン
- [ ] 既存の M3 30 ケース、realistic 5 ケース、ポーカーの V0〜V8 と E2E が回帰しない(重い場合は代表サブセット + 全件の夜間実行)
- [ ] `audit` / `verify` の意味論が意図せず変わっていない
- [ ] `unsupported` と `review-required` を黙ってスキップしていない
- [ ] 台帳・manifest・レポートの決定性が維持されている
- [ ] ドキュメント(README、詳細仕様書、本メモ)を更新
- [ ] ベンチマーク結果を `benchmarks/results/` に JSON / Markdown で記録
- [ ] 秘密情報・個人情報をフィクスチャに含めない
- [ ] 後方互換性の破壊がある場合は、マイグレーションとリリースノートを用意

---

## 7. ベンチマーク計画

### 7.1 共通条件

- **環境**: Ubuntu 24.04.5、Python 3.12、Node.js 26、同一マシン。CPU/メモリを記録する。
- **測定**: `time.perf_counter()` の wall time、`/usr/bin/time -v` または `resource` の peak RSS。各条件 3 回の中央値。
- **キャッシュ**: コールド計測はキャッシュクリア後、ウォーム計測は同一プロセス/キャッシュで行う。
- **再現性**: データセットは固定のシードで生成し、OSS リポジトリはコミットハッシュを固定する。
- **比較**: ベースラインと改善後を同じマシン・同じデータセットで比較する。絶対時間ではなく相対改善率を主指標にする。
- **記録**: コマンドライン、環境、データセット、結果を JSON と Markdown で保存する。

### 7.2 データセット

| ID | データセット | 用途 |
|---|---|---|
| DS-01 | 1 ソースファイル + `node_modules` 配下 20,000 ファイル | 探索の枝刈り |
| DS-02 | 250 / 500 / 1,000 / 2,000 / 4,000 / 10,000 unit(明示 ID なし) | 再マッチのスケーリング |
| DS-03 | 1,000 ファイル / 5,000 unit の合成ワークスペース | 解析キャッシュ、翻訳、verify |
| DS-04 | `tests/fixtures/sample_node`(`node_modules` 45MB / 1,304 ファイル) | コピー戦略、setup hooks |
| DS-05 | Python-Flask + JS/TS + Jinja2、Node-Express + Nunjucks の混在フィクスチャ | スタック非依存走査 |
| DS-06 | 小規模 React/TSX アプリ | tree-sitter、JSX/TSX |
| DS-07 | 単一 HTML ポーカーゲームのプロトタイプ | inline script、シナリオ E2E |
| DS-08 | サンプルワークスペース(ja + fr) | 多言語台帳 |
| DS-09 | 固定コミットの OSS リポジトリ 2〜3 本(Flask / Express / TS モノレポ) | 実データでの検証 |

### 7.3 ベンチマークマトリクス

| PR | データセット | 指標 | ベースライン | 目標 |
|---|---|---|---|---|
| PR-01 | DS-01 | `discover_source_files` 時間 | 1.901 秒 | < 0.1 秒 |
| PR-02 | DS-02(4,000 unit) | rematch 時間 | 1.518 秒 | < 0.2 秒 |
| PR-03 | DS-03 | predeploy verify 時間、キャッシュヒット率 | 実測値 | 2 倍以上高速化、ヒット率 90% 以上 |
| PR-04 | 1,000 unit、100ms/unit、8 並列 | wall time、再開時間、重複翻訳数 | 逐次 100 秒 | < 25 秒、再開で再翻訳なし |
| PR-05 | DS-04 | mirror/package 時間、出力サイズ | 実測値 | 50% 以上削減 |
| PR-06 | DS-05 | JS/TS の unit 数、unsupported 数 | JS/TS 0 unit | JS/TS が対象、回帰なし |
| PR-07 | 既存フィクスチャ | 抽出時間、結果一致 | 実測値 | ±10% 以内、結果一致 |
| PR-08 | DS-06 | 抽出時間、unsupported 数 | 実測値 | 既存 TS スキャナーの 2 倍以内、TSX 対応 |
| PR-09 | DS-07 | inline-script unsupported 数、V4 | unsupported あり | unsupported 0、V4 合格 |
| PR-10 | DS-08 | ja/fr の V1、台帳サイズ | ja のみ | 両言語合格、上書きなし |
| PR-11 | DS-08 / ja・ko・fr | V6 の成否 | CJK のみ | 3 言語で合格 |
| PR-12 | 重複の多い合成データ | リクエスト数、TM ヒット率 | 実測値 | リクエスト 30% 以上削減 |
| PR-13 | DS-07 | シナリオ成否、実行時間 | 1 URL のみ | 2 画面以上、両言語成功 |
| PR-14 | 1,000 メッセージ | import/export 時間 | 実測値 | 実用的な時間、round-trip 一致 |
| PR-15 | 2 パッケージのモノレポ | パッケージ単位の実行時間 | 全体実行 | パッケージ単位の増分実行 |
| PR-16 | 4 ジョブ | wall time、スループット | 逐次 | 並列実行で高速化 |

### 7.4 計測ハーネスの構成(提案)

```text
benchmarks/
  README.md
  datasets/
    make_discovery_fixture.py
    make_synthetic_workspace.py
    make_mixed_stack_fixture.py
    make_tsx_fixture.py
  bench_discovery.py
  bench_rematch.py
  bench_verify.py
  bench_translation.py
  bench_mirror_package.py
  bench_mixed_stack.py
  results/
    2026-12-20/
      baseline.json
      pr-01.json
      ...
      summary.md
```

---

## 8. リスクと未決事項

### 8.1 リスク

- **tree-sitter の依存・保守**: 文法バージョンとノード API の追随が必要。構文エラーは `unsupported` とし、黙ってスキップしない。
- **並列化・バッチ化の品質低下**: まずは「1 unit 1 リクエストの並列化」から。バッチ化は unit ID と検証を必須にし、保護トークン・用語・構造の検査を維持する。
- **TM の文脈依存**: `source_hash` だけでなく、kind・glossary_hash・context_key・モデル/設定を含めてキー化する。文脈が異なる再利用は `review-required` にする。
- **多言語台帳のスキーマ移行**: 既存台帳・manifest(V8)・レポートの後方互換を用意する。移行スクリプトとテストが必要。
- **依存ディレクトリの除外**: `node_modules` を mirror/deploy から外すと V5 が動かなくなる可能性がある。`setup_commands` や L1 へのシンボリックを設定で選べるようにする。
- **キャッシュの無効化**: アダプターのバージョン、設定、用語集、モデル設定、ツールバージョンを含めてキャッシュキーを作る。古い訳を返さない。
- **JS/TS の全スタック走査**: vendored/minified ファイルを大量に拾わないよう、除外とサイズ上限を併用する。
- **ベンチマークの公平性**: マシン差・キャッシュ状態・バックグラウンド負荷を揃える。相対改善率と中央値を記録する。

### 8.2 未決事項

- 最初に追加する汎用アダプターは TS/TSX か、Java/Go か
- 複数ターゲット言語の台帳は 1 ファイル内の `translations` 辞書か、言語別ファイルか
- mirror/package のコピー戦略はハードリンクかコピーオンライトか、Windows での扱い
- 生成物・minified・vendored ファイルのデフォルト除外範囲
- 翻訳品質の人間評価(D5)をどのタイミングで行うか
- アダプター/キャッシュのバージョン管理方法
- モノレポの設定形式(`projects:` か、パッケージごとの `.cognatesync` か)
- マルチワーカー時の SQLite の扱い(キュー、ロック、再開)

---

## 9. ロードマップ

### Phase 1: 規模の基礎(P0)

- PR-01, PR-02, PR-03, PR-04, PR-05, PR-06
- 目標: 10,000 ファイル / 50,000 unit の合成ワークスペースで、audit / verify / mirror が実用的な時間で完了する
- 判断ポイント: DS-09 の OSS リポジトリでベースライン比の改善を確認

### Phase 2: 多様性・多言語(P1)

- PR-07, PR-08, PR-09, PR-10, PR-11, PR-12, PR-13
- 目標: TS/TSX + inline script の単一 HTML アプリ、ja + fr の同時運用、シナリオ E2E
- 判断ポイント: ポーカー単一 HTML プロトタイプで V0〜V8 が通ること

### Phase 3: 大規模運用・エコシステム(P2)

- PR-14, PR-15, PR-16
- 目標: i18n 形式の相互運用、モノレポ、マルチワーカー、観測性
- 判断ポイント: 実チームのモノレポでのパイロット

---

## 10. 付録

### 10.1 調査時のコード参照

| 対象 | 参照 |
|---|---|
| ソース探索 | [`audit/runner.py`](../../src/cognatesync_core/audit/runner.py) |
| ツリーハッシュ | [`pipeline/tree.py`](../../src/cognatesync_core/pipeline/tree.py) |
| 再マッチ | [`pipeline/rematch.py`](../../src/cognatesync_core/pipeline/rematch.py) |
| 検証 | [`verify/runner.py`](../../src/cognatesync_core/verify/runner.py) |
| ミラー生成 | [`mirror/runner.py`](../../src/cognatesync_core/mirror/runner.py) |
| パッケージ | [`package/runner.py`](../../src/cognatesync_core/package/runner.py) |
| 台帳モデル | [`models.py`](../../src/cognatesync_core/models.py) |
| テンプレート選択 | [`extract/template_select.py`](../../src/cognatesync_core/extract/template_select.py) |
| HTML/テンプレート | [`extract/template_html.py`](../../src/cognatesync_core/extract/template_html.py) |
| 監査ルール | [`audit/rules.py`](../../src/cognatesync_core/audit/rules.py) |
| spec | [`spec/runner.py`](../../src/cognatesync_core/spec/runner.py) |
| プレースホルダ | [`placeholders.py`](../../src/cognatesync_core/placeholders.py) |
| ジョブ | [`server/jobs.py`](../../src/cognatesync_server/jobs.py) |

### 10.2 測定ログ(2026-12-20)

- **再マッチ**: 250 unit 0.012s、500 0.036s、1,000 0.116s、2,000 0.340s、4,000 1.518s(合成データ、明示 ID なし)
- **探索**: 1 ソース + `node_modules` 20,000 ファイルで `discover_source_files` 1.901s、枝刈り walk 0.000s(表示上)
- **複数ターゲット**: サンプルワークスペース 19 unit で ja → fr の順に mirror を実行すると、fr 後に全 unit が fr になり、V1(ja) が 19 件の untranslated で失敗
- **node_modules**: テスト用 Node フィクスチャの `node_modules` は 45MB / 1,304 ファイル

### 10.3 用語

- **unit**: 翻訳対象の 1 単位(コメント、docstring、テンプレートテキスト/属性、メッセージ)
- **ledger**: 翻訳 unit の台帳
- **mirror**: L2。翻訳反映済みのソース + 実行時カタログ
- **deploy**: L3。監査済みミラーから注記を除去した配布用成果物
- **adapter**: 言語・テンプレート・i18n 形式ごとの抽出・適用実装
- **TM**: 翻訳メモリ
- **unsupported**: 構文解析できない等、明示的に処理対象外としたもの
- **review-required**: 自動判定できず、人間の確認が必要なもの
