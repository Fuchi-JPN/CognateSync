# 実装進捗台帳(poker.html)

ガイド §11.1 に従い、フェーズ完了ごとに1行だけ足す。

| 日付 | フェーズ | 実行した検証 | 結果 | 次 |
|---|---|---|---|---|
| 12-12 | M1 | `node --check` / `node _st.cjs poker.html '?selftest'` / ブラウザで素のDOM 1ハンド完遂 / 外部依存grep | PASS 85/85、probTable 2,598,960、総和不変、GATE1 通過 | M2 |
| 12-12 | M2 | `node --check` / selftest 89 assertions / ブラウザ 54ハンド自動索敵 / 360px+reduced-motion / `:root` トークン 53 項 + 要素 18 セレクタの computed style をモックと差分 | PASS、showdown めくり(A5)確認、360px で全ボタン可視(46px)、アニメ全停止、トークン 0 不一致、GATE2 通過 | M3 |
| 12-14 | M3 | `node --check` / selftest 220 assertions(T8・T13含む) / プリフロップ表 400万回MC でベイク→平均勝率 0.4999・AKs 66.8%・AA 84.6%・JTs 57.4% を公開値と突合 / ブラウザ索敵(不変条件を毎巡回で検査) / `AI.decide`・`Hint.best` を実測 | **ALL PASS 220/0**、不変条件 0 崩れ、console error 0、感情 4 状態を観測、`#cpuHole` めくり確認、`setModel` で DOM 構造不変・`data-model`/badge/aria のみ変化、`beforeAction` は mood→act 順、hard 600ロール=中央値 7.9ms/最大 9.5ms(260ms 窓内) | M4a |
