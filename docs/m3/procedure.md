# CognateSync M3 試験手順(事前登録)

- **版**: v0.1
- **登録日**: 2026-12-20
- **位置づけ**: M3 の 30 件試験を開始する前に固定する題材・仕様書・手順・集計方法。変更する場合は理由を記録し、変更前後を残す
- **関連**: CognateSync仕様案_20261220.md v0.4 §19 / 企画書 §9 / CognateSync_M0決定_20261219.md §6

---

## 1. 試験セット(事前登録)

- **30 件 = 5 題材 × 3 レベル × 2 スタック**
- 題材: `todo`(タスク管理)、`bbs`(掲示板)、`inventory`(在庫管理)、`weather`(天気情報表示)、`memo`(Markdownメモ)
- レベル: `lv1` 基本(単一画面・単純CRUD)、`lv2` 標準(複数画面・バリデーション・エラー表示)、`lv3` 拡張(状態遷移・動的メッセージ・エラー種別増)
- 仕様書: `docs/m3/specs/<topic>-<level>.md`(15 本。両スタックで共通)
- ケース一覧: `docs/m3/test_matrix.yaml`(30 ケース)
- **事前登録の記録**: 試験開始前に、この手順・matrix・specs の git commit を記録する。以後、仕様書と matrix は変更しない(変更する場合は変更理由を記録し、旧版を残す)

## 2. 環境

- Linux(Ubuntu 24.04)、Python 3.12、Node.js 26.13.0 LTS、TypeScript 7.1.2
- 翻訳エンジン: PLaMo 3 Translate 31B MLX-4bit(oMLX、`192.0.2.20:1234`)
- CognateSync: 試験開始時点の commit
- 完全ローカル完結(D19)。外部SaaS・課金契約なし
- 実行前に Docker イメージをビルドしておく(Linux 環境での構築完了後に Windows(Docker)確認を実施)

## 3. ケースの実施手順

1. ケース作業ディレクトリを作成する: `~/src/cognatesync-m3/cases/<case_id>`(`git init`)
2. `cognatesync init --stack <stack> --hooks`
3. 仕様書を `docs/spec_ja.md` にコピーし、`cognatesync spec --input docs/spec_ja.md --json`
   - 出力: `docs/instructions.en.md`、メッセージ/用語資産の更新
4. コーディングエージェントが `AGENTS.md` と `docs/instructions.en.md` に従って L1 を実装する
   - 参考構成: `python-flask` = Flask + Jinja2、`node-express` = Express + Nunjucks + TypeScript
   - エージェントは日本語ミラー/デプロイ版を参照しない(P4)
   - テストは L1 に作成する
5. `cognatesync rules` → `cognatesync audit --json` → `cognatesync gate --stage precommit`
   - audit 不合格なら L1 を修正して再監査(監査ラウンド数を記録)
6. `cognatesync mirror --json` → `cognatesync verify --json` → `cognatesync package --json`
7. 結果を `docs/m3/results/<case_id>.json` に保存する(§4)
8. 失敗時: F0〜F9 の失敗コードを記録する(§5)。修復順序は仕様案 §14.2。反復上限 R = 5(暫定、D12)
9. 修正シナリオ(§6)を代表 1 件以上で実施し記録する

補助スクリプト:

```sh
# ケースの雛形作成(init + 仕様コピー + spec 実行)
python experiments/m3_case.py scaffold --case-id python-todo-lv1 \
  --dest ~/src/cognatesync-m3/cases/python-todo-lv1 \
  --endpoint http://192.0.2.20:1234/v1 \
  --model plamo-3-translate-31b-MLX-4bit --api-key-env PLAMO_API_KEY

# レポートから結果 JSON を収集
python experiments/m3_case.py collect --case-id python-todo-lv1 \
  --case-dir ~/src/cognatesync-m3/cases/python-todo-lv1 \
  --results-dir docs/m3/results
```

`scaffold` は翻訳エンジン設定と、スタック別の検証コマンド(`checks.v5_commands` / `v6_commands`)も設定する。
検証コマンドの前提: Python は `tests/test_gui.py`、Node.js は `tests/gui.test.ts` に日本語 GUI 確認テストを置く。

## 4. 結果 JSON スキーマ

```json
{
  "case_id": "python-todo-lv1",
  "stack": "python-flask",
  "topic": "todo",
  "level": "lv1",
  "spec": "docs/m3/specs/todo-lv1.md",
  "l1_dev": "pass",
  "l1_valid": true,
  "l1_audit": {"violations": 0, "unsupported": 0},
  "l3_reported": true,
  "checks": {"V0": true, "V1": true, "V2": true, "V3": true, "V4": true, "V5": true, "V6": true, "V7": true, "V8": true},
  "final_completion": true,
  "pipeline_success": true,
  "false_pass": false,
  "manual_intervention": false,
  "manual_intervention_note": "",
  "core_modifications": 0,
  "audit_rounds": 1,
  "failure_code": null,
  "time_seconds": 0,
  "manifest_id": "man_...",
  "notes": "",
  "revision_scenario": {
    "message_change": true,
    "new_screen_or_message": true,
    "file_move_id_preserved": true,
    "comment_change_retranslated": true,
    "unchanged_translation_reused": true,
    "l2_l3_regenerated_verified": true
  },
  "cognatesync_commit": "...",
  "engine": {"model": "plamo-3-translate-31b-MLX-4bit", "endpoint": "..."},
  "started_at": "...",
  "finished_at": "..."
}
```

- `final_completion` = L3 到達 かつ V1〜V8 全合格
- `pipeline_success` = 有効な L1(`l1_valid`)から V1〜V8 合格の L3 を生成できた
- `false_pass` = `l3_reported` かつ V1〜V8 のいずれかが不合格
- `experiments/m3_case.py collect` がレポートから自動記入する。手動項目(`l1_dev` / `manual_intervention` / `core_modifications` / `audit_rounds` / `failure_code` / `time_seconds` / `revision_scenario` / `notes`)はケースディレクトリの `m3_notes.yaml` に書く

## 5. 失敗コード(仕様案 §14.1)

| コード | 意味 |
|---|---|
| F0 | コーディングモデルが仕様どおりの英語アプリを作れない |
| F1 | L1 が i18n 等の規約を遵守できない |
| F2 | 抽出・テンプレート・構文が未対応 |
| F3 | 翻訳漏れ、プレースホルダ異常、用語異常 |
| F4 | 日本語化による構文破壊・テスト失敗 |
| F5 | ID の衝突・消失・誤対応 |
| F6 | 日本語 GUI の未翻訳・表示不良・機能差異 |
| F7 | L3 生成後の破壊 |
| F8 | モデル接続・リソース・ツール等の基盤障害 |
| F9 | 日本語訳の品質が実用基準を満たさない |

## 6. 修正シナリオ(6 項目)

完了したケース 1 件以上で、L1 を修正 → 再 audit → mirror → verify → package を実行し、次を記録する。

1. 既存文言の変更
2. 新規画面・新規メッセージの追加
3. ファイル移動時の ID 維持
4. コメント修正時の再翻訳
5. 未変更翻訳の再利用
6. L2・L3 の再生成と再検査

## 7. 集計と合格判定

```sh
python experiments/m3_stats.py --results docs/m3/results --matrix docs/m3/test_matrix.yaml
```

- 出力: JSON(標準出力、`--json-out` で保存可)と Markdown サマリー(`--markdown-out`)
- 合格基準(M0 確定、仕様案 §19.3):
  - 最終完了率 **80% 以上**(30 件中 24 件以上)
  - 有効な L1 基準の翻訳パイプライン成功率 **90% 以上**
  - 不合格の L3 を合格と誤報した件数 **0**
  - 個別アプリ専用の本体修正 **0**
  - Python / Node.js 双方の成功例 **各 1 件以上**
  - 修正シナリオ 6 項目を **1 件以上**で確認
  - 全件の結果・失敗理由・再現手順を保存
  - 人手介入なし完了率は記録(基準外)
- 撤退・縮小判断は T1〜T3(仕様案 §6.4)

## 8. A/B/C 比較(必要に応じ)

代表題材で A(日本語で直接指示)/ B(Kakehashi 等のライブ翻訳)/ C(CognateSync)を比較する。30 件試験とは別集計とする。

## 9. Windows(Docker)確認

Linux 環境での構築・試験が完了した後に実施する(本手順の対象外)。
