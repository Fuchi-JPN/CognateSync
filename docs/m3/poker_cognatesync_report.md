# ポーカーゲームの CognateSync 実装レポート

- **実施日**: 2026-12-20
- **目的**: `docs/m3/specs/poker/` の設計書(ポーカー道場)を元に、CognateSync 用の詳細仕様書を作成し、その仕様から英語版(L1)と日本語版(L3)の実際に遊べるポーカーゲームを実装する
- **結果**: 仕様書作成 → L1 実装 → 監査 → 日本語ミラー → V0〜V8 検証 → L3 パッケージ → 英語/日本語の Playwright E2E まで完了(すべて合格)

## 1. 仕様書

- `docs/m3/specs/realistic/poker.md`(155 行、日本語)
- 参照元: `docs/m3/specs/poker/poker-design.md`(990 行)、`poker-implementation-guide.md`(531 行)、`style-mockup.html`(1,047 行)
- 対象: ヘッズアップ・テキサス・ホールデム、ブラインド(SB 50 / BB 100、ボタンはハンドごとに交替)、チェック/コール/ベット/レイズ/フォールド/オールイン、最小レイズとオールイン例外、7 枚から最強 5 枚の評価(10 役、ホイール、タイブレーク、ロイヤルはストレートフラッシュの A ハイ)、ショーダウン、同値の山分け(端数は BB)、オールイン時の超過分返却、CPU のモンテカルロ勝率推定と 3 難易度、ヒント(勝率と推奨アクション)、役一覧のルール画面、SQLite 永続化、`/api/state`、`data-testid`
- 非目標: チュートリアル、卒業クイズ、用語集、ロボット 3 体の演出、音声、アニメーション、3 人以上の卓、オマハ、通信対戦、ランキング
- メッセージ一覧は「」で 19 件を定義(`spec` コマンドで `spec.message.m001`〜`m019` として登録)

## 2. 実装(L1: 英語版)

`realistic_apps/realistic-poker/` の構成:

| ファイル | 内容 |
|---|---|
| `app/__init__.py` | 918 行。ハンド評価器、ゲーム状態機械、ベッティング、CPU AI、ヒント、SQLite、ルート、JSON API |
| `app/templates/index.html` | 149 行。対局画面(サーバー描画、インライン CSS、`data-testid` 完備) |
| `app/templates/rules.html` | 42 行。10 役の一覧とベットのルール |
| `tests/test_app.py` | 968 行、29 テスト。評価器・状態遷移・AI・ヒント・API・永続化 |
| `extra_messages.yaml` | 95 キー(ラベル、ボタン、CPU のログ、役名、ルール本文) |
| `extra_ja.yaml` | 30 キー(レビュー済みの日本語訳。下記 4 参照) |

- 参照スタック: Python 3.12 + Flask 3 + Jinja2 3 + SQLite(標準ライブラリのみ、外部依存なし)
- CPU AI: 自分のホールカードと公開情報のみで判断。未公開札から相手の手と不足ボードをサンプリングするモンテカルロ勝率(easy 60 / normal 150 / hard 300 回)。ポットオッズと難易度別の閾値・雑音・ブラフ率で行動を決める
- ヒント: プレイヤーの勝率(150 回)とポットオッズから、チェック/コール/フォールド/ベット/レイズを推奨
- 永続化: `games` テーブル(id=1, state JSON)。再起動後も同じ対局を再開

## 3. CognateSync パイプラインの結果

- `experiments/realistic_run.py --case-ids realistic-poker` で実行
- `spec`: **118 ブロック / メッセージ 19 件 / 追加メッセージ 95 件**
- `audit`: violations 0 / unsupported 0
- `mirror`: 日本語ミラー生成(コメント・docstring・メッセージの翻訳)
- `verify`: **V0〜V8 すべて合格**
- `package`: L3(日本語デプロイ)生成、V7・V8 合格
- 結果: `docs/m3/results_realistic/realistic-poker.json`
  - `l1_valid=true`、`final_completion=true`、`checks` の V0〜V8 がすべて true、`l1_audit={violations:0, unsupported:0}`

## 4. 翻訳レビュー(日本語の品質)

PLaMo の機械翻訳でポーカー用語の誤訳が見つかったため、レビュー済みの日本語訳を承認済みカタログ(`extra_ja.yaml`)として追加した。`experiments/realistic_run.py` を拡張し、`extra_ja.yaml` のエントリを `.cognatesync/messages/ja.yaml` に `status: approved` でマージしてから mirror するようにした(mirror は承認済みカタログを優先する)。

修正例:
- `button.call` / `action.call`: 通話 → **コール**
- `label.to_call`: 電話する → **コール額**
- `phase.river` / `log.river`: 川 → **リバー**
- `label.pot`: 鍋 → **ポット**
- `label.phase`: 位相 → **フェーズ**
- `hand.one_pair` / `rules.hand_9_name`: 1組 → **ワンペア**
- `log.cpu_call`: CPU が {amount} 回呼び出します。 → **CPU が {amount} をコールしました。**
- `log.cpu_raise`: CPU が {amount} に上昇します。 → **CPU が {amount} にレイズしました。**
- `action.bet`: 賭け → **ベット**
- `rules.hand_10_desc`: ワンペア以下 → **ワンペア未満**

また、英語の `rules.hand_10_desc` の誤り(No pair or better)を修正した。

## 5. E2E テスト(英語 L1・日本語 L3)

`e2e/poker_e2e.py` が L1(英語、`cases/realistic-poker`)と L3(日本語、`cases/realistic-poker-ja-deploy`)を別々に起動し、Playwright Chromium で実際に操作する。

検証した流れ(両言語共通):
1. 新規対局: スタック 1450/1400、ポット 150、ホールカード 2 枚、ボード 0 枚、メッセージ m001
2. ヒント: 勝率(m014)と推奨アクション(m015)が表示される
3. 最小レイズ額を入力してレイズ → ポットが増える
4. コール/チェックでハンドを最後まで進める(フロップ 3 枚、ターン 4 枚、リバー 5 枚を確認)
5. ハンド結果(m009/m010/m011)を確認し、次のハンドでボタンが交替しカードが配られる
6. フォールド → CPU の勝ち(m010)、スタックが減少
7. 新規対局(easy)で初期化
8. オールイン → CPU がコール/フォールドしてハンド終了
9. ルール画面で 10 役の名前が表示される
10. 英語版はメッセージが ASCII、日本語版は日本語であることを確認

結果(`docs/m3/results_realistic/poker_e2e.json`):

```json
{"cases": [
  {"case_id": "realistic-poker", "language": "en", "passed": true},
  {"case_id": "realistic-poker", "language": "ja", "passed": true}
]}
```

## 6. 遊び方

```sh
export PATH="$HOME/opt/node-v26.13.0-linux-x64/bin:$PATH"
cd ~/src/CognateSync
. .venv/bin/activate

# 英語版(L1)
cd ~/src/cognatesync-m3-realistic/cases/realistic-poker
COGNATESYNC_LANG=en APP_DB=/tmp/poker-en.db python -m flask --app app run --port 5296
# ブラウザで http://127.0.0.1:5296/ を開く

# 日本語版(L3)
cd ~/src/cognatesync-m3-realistic/cases/realistic-poker-ja-deploy
COGNATESYNC_LANG=ja APP_DB=/tmp/poker-ja.db python -m flask --app app run --port 5297
# ブラウザで http://127.0.0.1:5297/ を開く
```

- 対局画面で難易度を選び「新しい対局」を押す。プリフロップは SB(ボタン)から、フロップ以降は BB から行動する
- フォールド/チェック/コール/レイズ(額を入力)/オールイン、ヒント、ルール画面を利用できる
- ハンド終了後は「次のハンド」で続行する。スタックが 0 になると対局終了

## 7. 制約・注意

- 参照スタックは Flask + Jinja2 のサーバー描画。ポーカー設計書の単一 HTML クライアント実装(約 4,300 行、ロボット・演出・音声・チュートリアル・クイズ・用語集・220 セルフテスト)と同等の規模ではなく、**コアの対戦・評価器・AI・ヒント・ルール画面**に絞った実装
- 日本語訳のうち、機械翻訳が不自然だった 30 キーはレビュー済みの承認済み訳で差し替えた。残りのキーは機械翻訳のまま(人間による全件レビューは未実施)
- L1 実装は仕様書と同じセッションの AI エージェントが作成(独立追試は別エージェントで要実施)
- E2E はスクリプト化された主要シナリオ(探索的テストではない)
- ケース作業ディレクトリと L2/L3 はリポジトリ外(`~/src/cognatesync-m3-realistic/`)にある

## 8. 再現手順

```sh
export PATH="$HOME/opt/node-v26.13.0-linux-x64/bin:$PATH"
export PLAMO_API_KEY=...
cd ~/src/CognateSync
. .venv/bin/activate

python experiments/realistic_run.py --case-ids realistic-poker
python e2e/poker_e2e.py
```
