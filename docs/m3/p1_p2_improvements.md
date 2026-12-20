# CognateSync 改善(P1・P2)実装記録

- **実施日**: 2026-12-20
- **目的**: M3(30 ケース)と realistic(5 ケース)の試験で遭遇した不具合から、CognateSync 本体の改善点(P1: 監査、P2: spec)を実装し、全ケースで回帰確認する
- **結果**: 実装完了、回帰は 35/35 ケース合格

## 1. 実装した改善

### P1: 監査

| # | 改善 | 内容 | 変更ファイル |
|---|---|---|---|
| 1 | テンプレートの 1 語ラベルの検出 | `is_natural_language(..., strict=True)` を追加し、テンプレートの text node / 翻訳対象属性では「2 文字以上の英字を含む」だけで CS-A001 とする。`<button>Add</button>` が検出され、`<span>B</span>` のような 1 文字記号は許容 | `audit/rules.py`、`audit/runner.py` |
| 2 | インライン `<script>` の検出 | テンプレート内のインラインスクリプトは監査・翻訳の対象外だったため、CS-A101(unsupported)として検出し、UI 文言はメッセージカタログへ移すよう促す | `extract/template_html.py`、`extract/jinja2_adapter.py`、`extract/nunjucks_adapter.py` |
| 3 | テンプレートの動的キー検出 | `{{ t(action.label) }}` のような動的キーを CS-A005 で検出。あわせて `t("key", ...)`(kwargs 付き)の静的キーも抽出するよう統一 | `extract/template_html.py`(共通 `collect_message_keys`)、両テンプレートアダプター |
| 4 | SQL キーワードの誤検出 | `_SQL_RE` に PRAGMA / VACUUM / ATTACH / DETACH / BEGIN / COMMIT / ROLLBACK / SAVEPOINT / RELEASE / EXPLAIN / REINDEX / ANALYZE / VALUES / REPLACE / TRUNCATE / SET / SHOW / DESCRIBE / USE / CALL / GRANT / REVOKE を追加。`PRAGMA foreign_keys=ON` の誤検出を解消 | `audit/rules.py` |

### P2: spec コマンド

| # | 改善 | 内容 | 変更ファイル |
|---|---|---|---|
| 5 | インラインコードの保護 | バッククォートのインラインコードは翻訳せずそのまま保持(コードフェンスは従来どおり保持)。また、日本語を含むバッククォートを UI メッセージとして抽出しない(メッセージ抽出は「」『』“”に限定) | `spec/runner.py` |
| 6 | Tests セクションの強化 | ①`COGNATESYNC_LANG=en/ja` の両方でテストを通す ②HTML 比較は `markupsafe.escape` ③プレーンテキスト/テンプレートの 404 応答差に依存しない ④Nunjucks は空配列が真なので `items|length > 0` ⑤操作要素に `data-testid`、ゲーム/自動化には JSON 状態 API、を追記 | `spec/runner.py` |
| 7 | 古いメッセージキーの整理 | `cognatesync spec --prune` を追加。現在の仕様に存在しない `spec.message.*` エントリを en/ja カタログから削除し、削除キーを結果に含める | `spec/runner.py`、`cognatesync_cli/commands/spec.py` |

## 2. 追加したテスト

- 監査: 1 語ラベルの検出 / 1 文字記号の許容 / テンプレート動的キー / インライン script の unsupported / PRAGMA の非検出
- spec: インラインコードの保持 / バッククォート日本語の非抽出 / `--prune` による stale キー削除 / Tests セクションのガイダンス含有
- テスト総数: **133 passed, 1 skipped**(従来 128 から増加)

## 3. 回帰確認

- **M3 30 ケース**: 全ケースを `experiments/m3_run.py` で再実行(spec → L1 → audit → mirror → verify → package → collect)。30/30 が V0〜V8 合格、`docs/m3/results/stats.json` は **PASS**
  - 最終完了率 100%、パイプライン成功率 100%、false pass 0、個別アプリ専用の本体修正 0、Python/Node 15/15
  - 修正シナリオ(python-bbs-lv1)も再実施し、6 項目すべて確認
- **realistic 5 ケース**: `experiments/realistic_run.py` で再実行。5/5 が V0〜V8 合格、監査違反 0
- **Playwright E2E**: `e2e/realistic_e2e.py` で日本語 L3 に対して 5/5 合格
- 新しい厳格ルール(1 語ラベル・動的キー・インライン script)でも、既存 35 ケースの監査は violations 0 / unsupported 0

## 4. 注意(挙動の変更)

- テンプレートに英語の bare テキスト(1 語でも)があると CS-A001 になります。これは意図した強化です。記号のみ・1 文字の表示(B/W 等)は許容します
- インライン `<script>` を含むテンプレートは unsupported になります。UI 文言はメッセージカタログへ移してください
- 日本語を含むバッククォートはメッセージとして抽出されなくなりました。UI メッセージは「」で書いてください
- インラインコードは翻訳されずに保持されます(仕様書の英語化でコードが書き換わらない)

## 5. 再現手順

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
```
