# CognateSync アーキテクチャ検討

- **版**: v0.1 検討案
- **作成日**: 2026-12-15
- **位置づけ**: 仕様案 v0.1 (2026-12-14) のうち、特に「コーディングエージェントとの連携手段(CLI / Web管理画面 / MCPサーバー)」と全体アーキテクチャを確定するための検討文書
- **前提文書**: CognateSync企画書_20261213.md v0.2 / CognateSync仕様案_20261214.md v0.1
- **図**: CognateSyncアーキテクチャ図_20261215.png / .svg(本検討の全体像)
- **状態**: 検討中。本文中の「推奨」は決定ではなく M0 での判断材料

---

## 1. 検討の中心課題

Kakehashi が「コーディングエージェントと LLM エンジンの間に入る単純な API Proxy」だったのに対し、CognateSync は:

1. 三層成果物(L1/L2/L3)の生成・管理
2. 対訳資産の蓄積と再対応付け
3. 監査(V0〜V8)と反復
4. 人(運用者)と AI エージェント双方のインターフェース

を担うため、**単一の接続ポイントでは設計できない**。特にエージェント連携について、仕様案 §4 は「CLI・常駐サーバー・Web管理画面・MCPサーバー」と複数の窓口を挙げているが、以下が未決である:

- 各窓口の役割分担と優先順位
- どの窓口をどのエージェント interaction に使うか(汎用性の確保)
- 常駐サーバーの API 規格(D14)
- MCP で許可する資産閲覧範囲(D16)

## 2. 設計目標(仕様からの制約の言い換え)

| ID | 目標 | 出典 |
|---|---|---|
| A1 | 中核ロジックは1つ。CLI・Web・MCPへの複製禁止 | 仕様案 §4.1, §17.3 |
| A2 | 常駐サーバー停止時でも CLI 単独で全主要処理が完結 | 仕様案 §4.2 |
| A3 | エージェントが**協力しなくても**品質が強制される構造 | 仕様案 §9.4, 企画書 P4/P7 |
| A4 | 特定エージェント・特定プロトコルへのロックイン禁止 | 企画書 非目的 |
| A5 | 同一入力・資産・設定から同一成果物を再生成(再現性) | 仕様案 §17.1 |
| A6 | 翻訳エンジンは設定で差し替え可能(ローカルLLM/クラウドAPI) | 仕様案 §12.4 |
| A7 | MVP は Linux 基準・Docker 再現。GPU 前提なし | 仕様案 §15 |

## 3. 全体像: 「3層 + 2面」構造

```mermaid
flowchart TB
  subgraph L3P["製品アダプター層(薄い)"]
    CLI[CLI<br/>cognatesync]
    WEB[Web管理画面<br/>運用者向け]
    MCP[MCPサーバー<br/>agent mode]
  end

  subgraph L2S["サービス層(2形態・同一コード)"]
    SRV[常駐サーバー(FastAPI)<br/>ジョブキュー + REST]
    IPC[プロセス内直接呼び出し<br/>CLI単発モード]
  end

  subgraph L1C["中核 cognatesync-core(純粋ドメインライブラリ)"]
    ASSET[対訳資産管理]
    EXTRACT[言語アダプター<br/>AST/テンプレート解析]
    REMATCH[再対応付け]
    TR[翻訳エンジン<br/>アダプター]
    GEN[L2/L3生成]
    VER[V0〜V8検証]
    REPORT[レポート/manifest]
  end

  CLI --> IPC --> L1C
  CLI -.オプション.-> SRV
  WEB --> SRV
  MCP --> IPC
  SRV --> L1C
```

**最大の構造判断**: 3つの窓口(CLI/Web/MCP)は「並列する3製品」ではなく、**同一中核の3つの薄いアダプター**である(仕様案 §4.1 の方針を維持)。この検討で新たに明確にするのは:

- **サービス層を「プロセス内直接呼び出し」と「常駐サーバー」の2形態とし、同一コードから提供する**(A2 を満たす構造的な解)
- MCPサーバーは**常駐サーバーを前提としない**(stdio で直接 core を呼ぶ)。エージェント側のセットアップを最小化する

## 4. エージェント連携:「2面」モデル

エージェント連携の設計を誤る典型は、「エージェントが CognateSync のツールを正しく使ってくれることに品質を委ねる」ことである。仕様案 §9.4 は明示的にこれを否定している。よって連携手段を**性質の異なる2つの面**に分離して設計する。

### 4.1 補助面(Assistance Plane)— 「正しいことをやりやすくする」

エージェントが**自発的に**利用する。使わなくてもシステムは動く。

| 手段 | 役割 | 汎用性 | コスト |
|---|---|---|---|
| **AGENTS.md(+rules生成)** | セッション開始時の規約・用語参照注入 | 最も高い(2026年時点で事実上の標準。人気GitHubリポジトリの26.3%、スター上位では59.6%が採用。Codex/Cursor/Copilot/Gemini CLI/Claude Code が読む) | 零(静的テキスト) |
| **CLI** | 用語照会・分類・登録・監査の実行 | 高い(全エージェントがシェルを実行できる) | 零(スキーマ注入なし・決定論的) |
| **MCPサーバー(agent mode)** | CLI同等の操作を構造化・型付きで提供 | 中(Aider等を除く主要エージェントが対応。月9,700万SDKダウンロード規模の標準) | nonzero(スキーマトークン。lazy loading で緩和) |

### 4.2 強制面(Enforcement Plane)— 「守らなくても漏れない」

エージェントの**意志に依存しない**保証。ここに品質の最終防衛線を置く。

| 手段 | 保証内容 |
|---|---|
| **物理的なリポジトリ分離(L1/L2/L3)** | P4: エージェントの作業ツリーに日本語資産が存在しない |
| **pre-commit フック(CLI呼び出し)** | コミット直前の最小検査(precommit_check) |
| **検証ゲート(ローカルCLI)** | audit / mirror / verify のゲート。`--no-verify` 回避もこのゲートが捕捉(外部CI不要) |
| **CLI終了コード(0〜7)** | 成功/失敗/未対応/違反/不合格の機械的判別 |
| **package の生成条件** | V1〜V6 合格 manifest がない限り L3 を生成しない(P7) |

### 4.3 設計原則

> **「補助面はどこか一つが欠けても成立し、強制面はエージェントが全部無視しても成立する」**

この原則により、MCP 非対応エージェント(Aider等)は CLI + AGENTS.md で等価に参加でき、CLI 実行すら拒む環境(ホストされたエージェント)でも検証ゲートが品質を保持する。**汎用性の問題は「どの手段を選ぶか」ではなく「すべての手段を同じ中核の薄い皮として提供し、保証は手段の外に置く」ことで解消される**。

## 5. interaction 別の窓口マトリクス

仕様案 §9.2 の7ツールを、各 interaction がどの窓口で提供されるか整理する。

| interaction | 主チャネル | 代替チャネル | 強制面での裏付け |
|---|---|---|---|
| セッション規約・用語参照の注入 | **AGENTS.md**(`cognatesync rules` が生成・コミット) | MCP `session_start`(同じ内容を動的に返す) | 不要(指針である) |
| 用語照会(命名時) | MCP `lookup_term` | `cognatesync glossary lookup <term>` | V3(用語一致)が監査で担保 |
| 文字列分類の事前確認 | MCP `classify_string` | `cognatesync classify` | audit の分類パスが最終判断 |
| UI文言の新規登録 | MCP `register_ui_string` | `cognatesync glossary add-message` | V1(未解決キー0件)が担保 |
| コミット前検査 | git pre-commit → `cognatesync audit --fast` | 手動 CLI 実行 | 検証ゲートが同じ検査を再実行(フックは早めの失敗のためだけに存在) |
| 違反レポートの受け取り | `cognatesync report --audience agent`(ローカル実行・英語) | MCP `report_violations` / 任意のCIコメント | 検証ゲートそのもの |
| 仕様投入〜L3生成のパイプライン | 運用者 CLI / ローカル検証ゲート / Web | — | V0〜V8 + package 生成条件 |

**帰結**: MCP は利便性の最適化であり、機能的には CLI の部分集合になるよう設計する(MCP ツール = CLI サブコマンドの型付きラッパ)。これにより A1(ロジック複製禁止)が自動的に満たされる。

## 6. 各コンポーネントの設計

### 6.1 cognatesync-core(中核)

- **純粋Pythonライブラリ**。UI非依存、CLI/MCP非依存(仕様案 §4.2 の MUST NOT)。
- パッケージ構成案:
  ```text
  cognatesync_core/
    assets/        # 用語集・メッセージカタログ・TM・override・台帳・来歴
    extract/       # 言語アダプター(python/ jinja2/ node-ts/ ...)
    rematch/       # 再対応付け(5段階)
    translate/     # 翻訳エンジンアダプター(OpenAI互換=既定)
    generate/      # L2ミラー生成・L3注記除去
    verify/        # V0〜V8
    report/        # 監査レポート・manifest
    job/           # ジョブ状態遷移(queued/running/succeeded/...)
  ```
- **外部境界の注入**: ファイルシステムアクセス・翻訳API呼び出し・時刻取得をポート(インターフェース)として注入可能にする。目的は (a) 単体テストでの決定論化(A5の再現性検証に直結) (b) Docker/ローカル差の吸収。
- 翻訳エンジンアダプター: **OpenAI 互換 Chat Completions を既定契約**とする(§12.4 のモデル非依存要件を、API 形式の標準化で満たす)。PLaMo 固有パラメータ(`chat_template_kwargs` の `target_lang`/`glossary`/`form`)はエンジン設定側の「拡張パラメータ」枠に格納する。2026-12-15 の実機検証(experiments/plamo_smoke_test.py)で正常系7件・異常系5件の挙動を確認済み。

### 6.2 CLI(第一級インターフェース)

- 実装: core の薄いラッパー(Click/Typer 系)。単発モードではプロセス内で core を直接呼ぶ(サーバー不要)。
- 仕様案 §6 の12コマンドに加え、**エージェント向けサブコマンド**(`glossary lookup` / `classify` / `audit --fast`)を CLI 側の正として定義し、MCP ツールはそのラッパとする(§5の帰結)。
- `--json` 出力の安定スキーマ(§6.2)は CLI と REST API で**共通のスキーマ定義から生成**する(pyproject 上の単一スキーマソース)。
- 終了コード 0〜7 は検証ゲート・フック・MCP が同一の意味で参照する「共通語」。

### 6.3 常駐サーバー(オプション基盤)

- **位置づけ**: Web管理画面と複数クライアント同時操作のための基盤。CLI 単発モードを置き換えるものではない。
- 実装: **FastAPI + uvicorn**。REST + JSON + **OpenAPI スキーマ自動生成**(D14 の推奨回答)。
  - GraphQL は採らない。理由: (a) 消費者はWeb画面・検証ゲート・スクリプトで、クライアント多様性が低い (b) OpenAPI による機械可読契約のほうが A1/A5(再現性・テスト)に直結する (c) MCP/CLI と障害面を共有しない。
- ジョブ実行: **プロセス内 asyncio ワーカー + SQLite キュー**。Celery/Redis 等の外部ブローカーは MVP に入れない(運用部品を増やさない)。べき等ジョブID・状態遷移は仕様案 §7.3 のまま。
- 進捗: ポーリング(`/v1/jobs/{id}`)を基本とし、SSE は M2後半の Web 画面で必要になれば追加。
- 既定 `localhost` バインド。外部公開時はトークン認証 + TLS(§15.4)。

### 6.4 MCPサーバー(agent mode)

- 実装: 公式 MCP Python SDK。**stdio トランスポートで直接 core を呼ぶ**(常駐サーバー不要)。`--transport http` は将来オプション。
- ツール: 仕様案 §9.2 の7ツール(`session_start` / `lookup_term` / `classify_string` / `register_ui_string` / `audit_working_tree` / `precommit_check` / `report_violations`)。
- **各ツールは対応する CLI サブコマンドの同一 core 関数を呼ぶ**(§5の帰結の実装形態)。
- D16(資産閲覧範囲)の推奨: agent mode は英語側のみ。日本語原文は `lookup_term` の返値に含めない(英語用語・識別子案のみ)。応答は英語(§9.3)。
- operator mode は MVP では省略(仕様案 §9.1 どおり任意)。CLI が同等機能を持つため。

### 6.5 Web管理画面(M2後半)

- 実装: **サーバー側レンダリング(Jinja2 + HTMX)**。React 等のビルドチェーンは導入しない(§2.2 の対象外宣言と、保守部品最小化のため)。
- 画面は仕様案 §8 の8画面。API を呼ぶだけ(MUST NOT: 独自翻訳処理)。
- 人手確認(`review-required` の解消・override 登録)が主目的。これは CLI より GUI が明確に優る唯一の領域である。

### 6.6 Git 統合(フック・ローカル検証ゲート)

- `cognatesync init` が `.git/hooks/pre-commit` を生成し、`cognatesync audit --fast` を呼ぶ。
- 検証ゲートは**ローカルCLIコマンド**(例: `cognatesync gate`)として提供し、`audit` → `mirror` → `verify` を順に実行して合否を終了コードで返す。常駐サーバーも外部CIも不要。
- **フックと検証ゲートは同じ検査を二重に実行する**(フック=開発体感向上、検証ゲート=保証)。フックは `--no-verify` で回避可能なので保証としては数えない。
- GitHub Actions 等のCIテンプレートは**任意の追加手段**として同梱してよいが、システムの動作要件にはしない。

## 7. 物理配置(D4 の推奨)

| 案 | P4(エージェントに日本語を見せない) | 運用 | 評価 |
|---|---|---|---|
| 同一リポジトリ内ディレクトリ | ✗ 作業ツリーに混入 | 最容易 | 不可(企画書どおり) |
| 同一リポジトリ・別ブランチ | △ `git show` 等で読める | 容易 | 微妙。ブランチ参照の漏洩リスク |
| **別リポジトリ(兄弟ディレクトリ)** | ✓ 物理的に存在しない | 中程度 | **推奨** |

推奨構成:

```text
~/src/
  myapp/                  # L1 英語正本(エージェントの作業対象)
  myapp-ja-mirror/        # L2 生成物リポジトリ(CognateSyncが生成・push)
  myapp-ja-deploy/        # L3 生成物リポジトリ(同上)
```

- L2/L3 は CognateSync が生成して自動コミット(人手編集禁止 = P2)。`.cognatesync/` 資産は L1 側に置く(修正は資産側から = P3)。
- L2/L3 を git リポジトリにする理由: 差分のレビュー可能性・V4/V7 の失敗時調査・「生成物も来歴付きで保持」(A5)。
- トポロジとして同一ホストの兄弟ディレクトリを既定とし、リモート push 先の指定で任意のCI実行形態にも対応できる(必須ではない)。

## 8. Docker と配布(D17 の推奨)

- MVP は**単一イメージ**(CLI + サーバー + MCP + パーサー + 検査ツール)。翻訳モデルは含めない(§15.2)。API キーは環境変数。
- イメージ分割は、多言語アダプターが増えてイメージが肥大化してから判断(D17 は M2 判断でよい)。
- Windows 検証は Docker Desktop の Linux コンテナで(§15.3)。

## 9. ロードマップとの対応

| マイルストーン | 本検討から追加する作業 |
|---|---|
| M0 | 物理配置(§7)・API規格=REST/OpenAPI(§6.3)・MCP範囲(§6.4)の決定を D1/D2 と一緒に確定 |
| M1 | core + CLI + 強制面の骨格(pre-commit フック・ローカル検証ゲート)を最優先。**AGENTS.md 生成(`cognatesync rules`)は M1 から提供**(零コストで最高汎用性のため) |
| M2 | MCP agent mode(stdio)・常駐サーバー・ジョブ・全CLIコマンド |
| M2後半 | Web管理画面(人手確認・override) |
| M3 | 30件試験。interaction 別の使用率(MCP/CLI/未使用)も計測対象に加える |

**M1 で MCP を作らない**根拠: AGENTS.md + CLI で interaction の全用途が成立し(§5)、強制面も M1 で完成する。MCP は「利便性の最適化」であり、30件試験(M3)で実際のエージェント行動データが取れる前に作り込むより、M2 の実装完了直後に軽く作るほうが検証可能。ただし**core の関数シグネチャは M1 から7ツール分の粒度で切っておく**こと(§5の帰結を維持するため)。

## 10. リスクと対策

| リスク | 対策 |
|---|---|
| エージェントが pre-commit を回避する | フックは保証と数えない。ローカル検証ゲートが最終防衛線(§4.2) |
| MCP スキーマがエージェントのコンテキストを圧迫 | ツール数7の固定・lazy loading 対応・応答の最小化 |
| CLI と MCP の実装が二重化する | MCP ツールは CLI サブコマンドと同一 core 関数を呼ぶ構造をテストで機械検査(同一スキーマソースから両方を生成) |
| 常駐サーバーの状態と資産ファイルの不整合 | サーバーは隠し状態を持たない。状態は SQLite(ジョブ)と `.cognatesync/`(資産)に限定 |
| AGENTS.md への指示注入(外部からの偽規約) | `cognatesync rules` が生成する部分を区切りコメントで明示し、検証時に再生成して差分比較 |
| 翻訳APIの仕様差(PLaMo固有パラメータ等) | 拡張パラメータ枠 + アダプター設定で吸収。契約は OpenAI 互換形式に固定 |

## 11. 未決事項(本検討が提示した推奨)

| ID | 事項 | 推奨 | 最終決定 |
|---|---|---|---|
| D4 | L1/L2/L3 の物理配置 | 別リポジトリ(兄弟ディレクトリ) | M0 |
| D14 | 常駐サーバーAPI規格 | REST + JSON + OpenAPI自動生成 / ポーリング | M0 |
| D16 | MCP agent mode の資産範囲 | 英語側のみ。日本語原文を lookup_term 返値に含めない | M0 |
| D17 | Dockerイメージ分割 | MVP単一イメージ、分割は M2 で再判断 | M2 |
| (新) | Web画面の技術 | Jinja2 + HTMX(ビルドチェーンなし) | M2後半 |
| (新) | MCP の実装タイミング | M2(ただし core 関数は M1 から7ツール粒度で設計) | M0 |
| D19 | 実行基盤 | **完全ローカル完結**。実行に必須の外部SaaS・課金契約はゼロ。クラウドLLM APIのみ任意選択 | **決定済み 2026-12-19** |

## 12. ローカル完結方針(2026-12-19 追記)

**方針**: CognateSync の実行に必須の外部サービス・課金契約はゼロとする。全コンポーネントが単一の Linux ホスト(必要なら LAN 内)で動作し、LLM のみ必要に応じてクラウド API を設定で選択できる。

| 要素 | ローカル完結での実現 |
|---|---|
| Git / Gitホスト | ローカルの git のみ。リモートリポジトリ不要。L1/L2/L3 は兄弟ディレクトリのローカルリポジトリでよい |
| CI | 「検証ゲート」= ローカルCLIコマンド(`cognatesync gate` 等)が audit → mirror → verify → package可否を実行。外部CIは任意 |
| 常駐サーバー / Web管理画面 | localhost バインド。外部公開しない |
| MCPサーバー | stdio で直接 core を呼ぶ(サーバー不要) |
| 翻訳エンジン | 既定はローカルLLM(LAN内の PLaMo 等)。クラウドAPIは設定で任意選択(A6) |
| フック | `.git/hooks/pre-commit` を `cognatesync init` がローカルに生成 |

**保証の根拠**: `package` は core が V1〜V6 合格の manifest なしには生成を拒否する(P7)。検証は L3 生成のたびに必ず実行されるため、フック回避やエージェントの規約無視があっても、最終成果物の品質ゲートはローカルで閉じる。外部CIは「早めに気づくための追加手段」であり、保証の所在ではない。

## 13. 参考文献

- AGENTS.md / CLAUDE.md センサス(22,854リポジトリ): arXiv 2610.31715 — https://arxiv.org/html/2610.31715v1
- AGENTS.md ガイド・リスク: NeuralTrust — https://neuraltrust.ai/blog/agents-md
- MCP 普及状況(月9,700万SDKダウンロード): MCP extensibility standard — https://github.com/bcbeidel/toolkit/blob/main/docs/context/mcp-extensibility-standard.md
- MCP vs CLI 論争の整理: Hugging Face Blog — https://huggingface.co/blog/nielsr/mcp-vs-cli
- MCP vs CLI Decision Guide: claude-code-ultimate-guide — https://github.com/FlorianBruniaux/claude-code-ultimate-guide/blob/main/guide/ecosystem/mcp-vs-cli.md
- PLaMo 3 Translate 実機検証(2026-12-15): experiments/plamo_smoke_test.py(本リポジトリ)
