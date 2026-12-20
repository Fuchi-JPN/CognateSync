# CognateSync M3 実行記録

- **実施日**: 2026-12-20
- **位置づけ**: 事前登録済みの M3 試験(30 ケース)の実行結果と記録
- **関連**: `docs/m3/procedure.md` / `docs/m3/test_matrix.yaml` / `docs/m3/specs/` / `docs/m3/summary.md` / `docs/m3/results/`

## 1. 環境

- Linux(Ubuntu 24.04.5)、Python 3.12.3、Node.js 26.13.0 LTS、TypeScript 7.1.2
- 翻訳エンジン: PLaMo 3 Translate 31B MLX-4bit(oMLX、`192.0.2.20:1234`)
- 実行時の CognateSync commit: `94b857e`(M3 準備完了時点)。実行中に見つけた一般バグの修正を本記録とあわせてコミット
- 完全ローカル完結(D19)。外部SaaS・課金契約なし
- Windows(Docker)での再現確認は、Linux 環境での構築完了後に実施するため本記録の対象外

## 2. 結果サマリー(`docs/m3/summary.md`、`docs/m3/results/stats.json`)

| 指標 | 基準 | 結果 | 判定 |
|---|---|---|---|
| 結果件数 | 30 | 30 / 30 | OK |
| 最終完了率 | ≥ 80% | **100.0%**(30 / 30) | OK |
| 翻訳パイプライン成功率(有効 L1 基準) | ≥ 90% | **100.0%**(30 / 30) | OK |
| 不合格 L3 の合格誤報 | 0 | 0 | OK |
| 個別アプリ専用の本体修正 | 0 | 0 | OK |
| Python / Node.js の成功例 | 各 1 件以上 | 15 / 15 | OK |
| 修正シナリオ 6 項目 | 1 件以上 | 1 件(python-bbs-lv1) | OK |
| 全件の結果・失敗理由・再現手順の保存 | 必須 | 30 件の JSON を保存 | OK |
| 人手介入なし完了率 | 記録 | 100%(人手介入 0 件) | 記録 |
| **総合判定** | | **PASS** | |

失敗コード分布: なし(30 件すべて `none`)。

## 3. 実施方法

- 30 ケース = 5 題材 × 3 レベル × 2 スタック。15 本の日本語仕様書を両スタックで使用
- 各ケースは次の手順で実施(`experiments/m3_case.py` / `experiments/m3_run.py`):
  1. `cognatesync init --stack <stack> --hooks`(scaffold が翻訳エンジン設定・検証コマンドも設定)
  2. `cognatesync spec --input docs/spec_ja.md`(日本語仕様 → 英語実装手順書 + メッセージ資産)
  3. L1 実装(コーディングエージェントが英語正本を実装。実装ファイルは `m3_apps/<case_id>/` に保存)
  4. `cognatesync rules` → `audit` → `gate --stage precommit`
  5. `cognatesync mirror` → `verify` → `package`
  6. `experiments/m3_case.py collect` で結果 JSON を収集
- ケース作業ディレクトリ: `~/src/cognatesync-m3/cases/<case_id>`(リポジトリ外)
- ログ: `~/src/cognatesync-m3/logs/<case_id>/`
- L1 実装の補助メッセージ(`app.title` など)は、エージェントが `cognatesync glossary add-message` で登録した
- `locales/en.json` はソースメッセージカタログから生成した

## 4. 修正シナリオ(6 項目)— python-bbs-lv1

`experiments/m3_revision_scenario.py` で実施。すべて成功。

1. **既存文言の変更**: `button.post` の英語文言を変更 → mirror で再翻訳
2. **新規画面・新規メッセージの追加**: `app.about` を追加し、`/about` 画面を追加 → 翻訳・検証
3. **ファイル移動時の ID 維持**: `app/i18n.py` → `app/i18n_support.py` に移動 → 台帳の ID が維持され、パスが更新された
4. **コメント修正時の再翻訳**: コメント文言を変更 → 同じ Translation Unit ID で再翻訳された
5. **未変更翻訳の再利用**: mirror の summary で `reused=20` を確認
6. **L2・L3 の再生成と再検査**: audit / mirror / verify / package がすべて成功

## 5. 実行中に発見・修正した一般バグ(アプリ個別の特例ではない)

- **`is_natural_language` が Jinja プレースホルダ(`__COGNATESYNC_JINJA_n__`)内の英字を自然言語と誤判定**: プレースホルダを除去してから判定するよう修正(`audit/rules.py`)
- **`spec` 出力のスタック別規約の不足**: Application structure / Tests にスタック別の構成・テスト規約を追記(`spec/runner.py`)
- **M3 scaffold で翻訳エンジン設定・検証コマンドが未設定**: `m3_case.py scaffold` が設定するよう修正
- **アプリ側の修正(一般バグではなく L1 実装の不備)**: Nunjucks では空配列が真になるため `{% if tasks %}` を `{% if tasks|length > 0 %}` に統一 / `t(NOTICE_KEYS[...])` の動的キーを静的キーに修正 / 404 応答のハードコード "Not Found" をメッセージカタログ経由に修正 / GUI テストがプレースホルダ付きメッセージの原文を照合していたのを修正

## 6. 制約・注意

- **L1 実装の作成主体**: 本試験の L1 実装は、このセッションのコーディングエージェント(DSH)が生成した。仕様書・英語実装手順書・AGENTS.md に基づくが、仕様書の作成者と実装者が同一セッションである点に注意。独立した追試では、別のコーディングエージェントに `docs/instructions.en.md` と `AGENTS.md` のみを渡して実装させることが望ましい
- **記録の偏り**: `time_seconds` と `audit_rounds` は修正シナリオを実施した python-bbs-lv1 のみ記録している。統計の平均(監査ラウンド 2.0、所要時間 14.2 秒)は記録のある 1 件に基づく。実装時間の体系的な計測は行っていない
- **ケース成果物の保存場所**: ケース作業ディレクトリと L2/L3 成果物はリポジトリ外(`~/src/cognatesync-m3/`)にある。リポジトリには結果 JSON、manifest ID、L1 実装(`m3_apps/`)、仕様書、手順、スクリプトを保存した
- **人間による翻訳品質評価(D5)は未実施**: 自動基準(契約・用語集・再現性・連続実行)のみ確認済み。`experiments/plamo_eval_human_review.md` の 20 件サンプルは未採点
- **Windows(Docker)再現確認は未実施**: Linux 環境での構築完了後に実施する
- **翻訳対象**: コメント・docstring・メッセージカタログ。アプリのデータ値(都市名・状態値など)は翻訳しない

## 7. 再現手順

```sh
export PATH="$HOME/opt/node-v26.13.0-linux-x64/bin:$PATH"
export PLAMO_API_KEY=...
cd ~/src/CognateSync
. .venv/bin/activate

# 30 ケースの実行(1 ケースずつでも可)
python experiments/m3_run.py --case-ids python-todo-lv1,node-todo-lv1,python-todo-lv2,node-todo-lv2,python-todo-lv3,node-todo-lv3,python-bbs-lv1,node-bbs-lv1,python-bbs-lv2,node-bbs-lv2,python-bbs-lv3,node-bbs-lv3,python-inventory-lv1,node-inventory-lv1,python-inventory-lv2,node-inventory-lv2,python-inventory-lv3,node-inventory-lv3,python-weather-lv1,node-weather-lv1,python-weather-lv2,node-weather-lv2,python-weather-lv3,node-weather-lv3,python-memo-lv1,node-memo-lv1,python-memo-lv2,node-memo-lv2,python-memo-lv3,node-memo-lv3

# 修正シナリオ
python experiments/m3_revision_scenario.py --case-id python-bbs-lv1 \
  --case-dir ~/src/cognatesync-m3/cases/python-bbs-lv1 --results-dir docs/m3/results

# 統計
python experiments/m3_stats.py --results docs/m3/results --matrix docs/m3/test_matrix.yaml \
  --json-out docs/m3/results/stats.json --markdown-out docs/m3/summary.md
```
