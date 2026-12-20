# CognateSync M1-C 実験結果(Node.js 参考構成・翻訳エンジン評価・阻害要因)

- **版**: v0.1
- **作成日**: 2026-12-20
- **位置づけ**: M1-C の実験結果と、企画書 M1 出口条件の確認
- **関連文書**: CognateSync仕様案_20261219.md v0.2 / CognateSync_M1実装計画_20261219.md / CognateSync_M0決定_20261219.md

## 1. 実験環境

- Ubuntu 24.04.5 LTS(HP-ZBook-15-G6-2 / 12コア / 78GB RAM)
- Python 3.12.3
- Node.js 26.13.0 LTS(`~/opt/node-v26.13.0-linux-x64`)、npm 11.20.0、TypeScript 7.1.2
- 翻訳エンジン: PLaMo 3 Translate 31B MLX-4bit(oMLX / `192.0.2.20:1234`、LAN 内、APIキーは環境変数)
- 完全ローカル完結(D19)。外部SaaS・課金契約なし

## 2. Node.js 参考構成(D2)の三層実験

サンプル: `tests/fixtures/sample_node/`(TypeScript + Express 5 + Nunjucks 3、i18n は薄い `t(key)` + `locales/{lang}.json`、テストは `node:test`)

```text
audit   : files: 5, units: 38, violations: 0, unsupported: 0
mirror  : translated=5, reused=0, review_required=0
verify  : V0〜V6 すべて PASS
package : L3 生成、manifest=man_01MA7E0YRV3EHETXGV7RJHP8WP
report  : checks V0〜V8、レポート4件
```

- 翻訳対象: TypeScript のコメント 1 件 + メッセージカタログ 4 件
- L3 は `.cognatesync` を含まず、`cognatesync-manifest.json` を保持
- Node.js 参考構成では `node_modules` を L2/L3 に同梱(実行に必要)。Python 参考構成では除外

## 3. Python 参考構成(M1-B)の結果(再掲)

```text
audit   : files: 6, units: 40, violations: 0
mirror  : translated=19, reused=0, review_required=0
verify  : V0〜V6 すべて PASS
package : L3 生成、manifest=man_01MA7DPBTYZ5WH8C1RP5CNFFCW
rerun mirror: translated=0, reused=19
```

## 4. 翻訳エンジン評価(D5)

評価セット: `experiments/plamo_eval_units.yaml`(8種別 × 5ユニット × 2方向 = 80リクエスト)
スクリプト: `experiments/evaluate_engine.py`
結果JSON: `experiments/plamo_eval_report.json`
人間レビュー用サンプル: `experiments/plamo_eval_human_review.md`(20件、未採点)

| 指標 | M0合格基準 | 実測 | 判定 |
|---|---|---|---|
| 契約検査(保護トークン一致・正常終了・非空) | 100% | 80 / 80 (100%) | 合格 |
| 用語集遵守率(生出力、自動判定) | ≥ 95% | 79 / 80 (98.75%) | 合格 |
| 出力安定性(temp 0、同一入力3回の完全一致) | ≥ 95% | 10 / 10 (100%) | 合格 |
| 連続実行安定性(100リクエスト) | 失敗率 ≤ 1% | 0 / 100 (0%) | 合格 |
| スループット | 30件試験が24時間以内の見込み | 平均 1.892 秒/リクエスト(80件で151.4秒)、短文 0.689 秒/リクエスト | 合格(見込み) |
| 人間サンプル評価(20件、5段階) | 平均 ≥ 4.0、致命的誤訳 0 | **未実施**(サンプル生成済み) | 保留 |

**用語集違反の1件**: `template-attribute-1`(ja→en)「在庫検索」→ "Search Inventory"(用語集の 在庫→stock を満たさず)。V3 が最終成果物の段階で検出する設計が機能することを確認。

**採用判定(D5)**: 自動基準はすべて合格。人間サンプル評価が未実施のため **暫定採用(条件付き)** とする。人間評価の結果、致命的誤訳が確認された場合は再評価する。V3 ゲートが最終成果物を守るため、生出力の揺れは許容範囲と判断する。

## 5. M1 出口条件(企画書 M1)の確認

| 条件 | 結果 |
|---|---|
| Python / Node.js 各言語で最低1件が最終成果物(L3)まで到達 | **達成**(両方 V0〜V8 合格) |
| ID注記除去後の起動確認 | **達成**(V7: L3 でのビルド・テスト・GUIコマンド実行)。M1 ではインライン注記を挿入せずサイドカー方式のため、除去対象は `.cognatesync` サイドカーとマーカー |
| 主要な技術的阻害要因を説明できる | **達成**(§6) |

## 6. 技術的阻害要因・制限(M1-C 時点)

1. **TS/JS アダプターが字句スキャナ**: 正規表現リテラルやテンプレートリテラル `${}` の複雑なネストに限界。構造パスはファイル内序数(`comment/0` 等)で、スコープを考慮しない。V4 は「コメント除去後のコード一致」であり AST 等価ではない。→ M2 で tree-sitter 等の導入を検討。
2. **Nunjucks 保護はクォート対応スキャナ**: `{% raw %}` 等の特殊構文は未対応。未閉じ構文は F2(未対応)として検出する。reference 構成外の記法は明示失敗させる方針。
3. **Node.js の node_modules を L2/L3 に同梱**: サイズ増。package-lock で依存を固定。将来は npm ci / オフラインキャッシュ運用を検討(D17)。
4. **TypeScript のバージョン差分**: TS 7 で `moduleResolution: node`(node10)が廃止されたため、`nodenext` + `commonjs` を採用。M0 の「TypeScript 5.x」表記は M1-C 時点の最新安定 **7.1.2** に読み替えが必要(仕様案 v0.3 で更新)。
5. **PLaMo の速度と入力上限**: 約 10 tok/s、並列でも総スループットはほぼ固定。実用入力上限 16k トークン、prefill throttling あり。30件試験ではキャッシュ・差分翻訳が必須。
6. **用語集遵守率 98.75%(生出力)**: V3 で検出・review-required に落とす設計。人間による最終確認(20件サンプル)は未実施。
7. **V6 は設定コマンド方式**: Flask test client / Node fetch による確認で、実ブラウザ検査(Playwright)ではない。レイアウト崩れ・アクセシビリティは未検査(D8)。
8. **翻訳対象の限定**: コメント・docstring・メッセージカタログ(およびテンプレートの自然言語テキスト)。識別子・文字列リテラルは対象外(MVP 仕様どおり)。テンプレートの自然言語テキストは i18n ルール上 L1 では違反となるため、実運用ではメッセージカタログ経由が主になる。
9. **Windows での再現確認(Docker)は未実施**。
10. **再対応付けはヒューリスティック**: 構造パス+ハッシュ。大規模リファクタリングでのID維持は未検証。

## 7. 次のステップ(M2)

- 常駐サーバー(REST + OpenAPI)・ジョブキュー・MCP agent mode・Web管理画面(最小)
- TS アダプターの AST 化(tree-sitter 等)検討、Playwright による V6 強化
- 30件試験の題材・仕様書準備、D5 人間評価の実施、D12(反復上限 R)確定
- 仕様案 v0.3 更新(TypeScript 7、M1-C で確定した詳細)

## 8. 再現手順

```sh
export PATH="$HOME/opt/node-v26.13.0-linux-x64/bin:$PATH"
export PLAMO_API_KEY=...
cd ~/src/CognateSync
. .venv/bin/activate

# Python 参考構成
rm -rf /tmp/cs_demo2 /tmp/cs_demo2-ja-mirror /tmp/cs_demo2-ja-deploy
cp -r tests/fixtures/sample_l1 /tmp/cs_demo2
cd /tmp/cs_demo2 && git init -q -b main && git add -A && git commit -q -m "initial L1"
cognatesync rules && cognatesync audit && cognatesync mirror && cognatesync verify && cognatesync package && cognatesync report

# Node.js 参考構成
cd ~/src/CognateSync/tests/fixtures/sample_node && npm install --no-audit --no-fund
cd ~/src/CognateSync
rm -rf /tmp/cs_node /tmp/cs_node-ja-mirror /tmp/cs_node-ja-deploy
cp -a tests/fixtures/sample_node /tmp/cs_node
cd /tmp/cs_node && git init -q -b main && git add -A && git commit -q -m "initial L1"
cognatesync rules && cognatesync audit && cognatesync mirror && cognatesync verify && cognatesync package && cognatesync report

# 翻訳エンジン評価
cd ~/src/CognateSync
python experiments/evaluate_engine.py
```
