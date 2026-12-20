# Golden Felt ポーカー道場 実装手順書

対象: **AIエージェント1名が単独で `poker.html` を完成させる**こと。
正典: `docs/poker-design.md`(仕様)と `docs/style-mockup.html`(見た目の基準)。
本書は「どの順で作り、どこで検証し、どこで迷わないか」だけを定める。**仕様値の写し込みは design.md を見る**こと(本書に二重で書かない)。

---

## 0. この手順書の使い方

- 章の番号順に作業する。**ゲート(§3)を越える前に次のフェーズに着手しない。**
- 「**確定**」と書いた項目は**判断済み。再検討しない**。迷う時間より、決めて進める方が安い。
- 「**要確認**」は実装中に対象を見て決めるもの。ただし §12 の決定規則に従う。
- 各フェーズの終わりに **§8 の検証コマンド**を実行し、**§11 の台帳**に結果を1行書く。検証していないフェーズは未完了扱い。

---

## 1. 前提と制約(絶対破らない)

| # | 制約 | 検証方法 |
|---|---|---|
| C1 | 成果物は **`poker.html` 1ファイル**のみ。外部依存ゼロ(CDN/フォント/画像/音声/APIすべて不可) | `grep -n "https\?://\|src=\|@import\|fetch(" poker.html` がコメント以外ゼロ |
| C2 | `file://` で直接開いて動く | ブラウザで `file:///.../poker.html` を開いて起動 |
| C3 | `<script>` は**素の `<script>`**(`type="module"` にしない)。1本のIIFE内に名前空間を並べる | 起動時にCORS警告が出ないこと |
| C4 | ES2020 相当。トランスパイル・バンドル・ビルド工程なし | ビルドスクリプトを作らない |
| C5 | 永続化は `localStorage` のみ。キーは `gfpoker.save.v2` 1個 | 保存/復元が `file://` でも動く |
| C6 | UI文言は**すべて日本語**。コード・識別子は英語 | 画面に日本語以外が混ざらない(札の A/K/Q/J と S/H/D/C 記号は可) |
| C7 | CSSの `:root` トークンは **design.md §6.2 と1文字違わず同一**。モックアップの `:root` を**コピー**する | 目視diff。値を作り替えない |
| C8 | 不変条件を毎ハンドでアサート: `Σ(stack+committed)==開始時総額`、`deck+board+holes==52枚` | `?selftest` と全自動プレイで検証 |
| C9 | 最小フォント 16px、金額 18px、コントラスト 4.5:1。金は縁取り専用(本文にしない) | §10 チェック |
| C10 | `prefers-reduced-motion: reduce` で全アニメ80msフェードのみ | 設定を emulate して確認 |

**やらないこと(スコープ外を自分で増やさない)**
- 3人卓、Omaha、レンジ表、1ハンド・リプレイ、dead out、今日の1手、難易度自動提案 → **design.md §1.3 の v1.1 候補。v1では実装しない**(データ構造だけ先に空けておく)。
- ビルドツール、テストフレームワーク、lint設定、パッケージマニフェスト → **作らない**。検証は内蔵 `?selftest` と手動チェックのみ。
- 圧縮・難読化 → しない(編集可能性を優先)。

---

## 2. 成果物と完了条件(Definition of Done)

以下が**すべて**成立したら完了。

1. `poker.html` が単体で起動し、タイトル → ガイド → 卒業 → フリー対戦まで途切れず進める。
2. `poker.html?selftest` が **T1〜T16 全件 PASS**(design.md §8.1)。
3. design.md §8.2 の手動チェックリスト全項目に通過印がつく。
4. フルコース(約37分)とショートコース(約15分)の**両方**を完走できる。
5. 360px幅でヘッダが折り返し、`📖 用語` ボタンが**画面内に存在する**(§9 の既知バグを必ず解消)。
6. 100ハンド自動プレイでチップ総和が常に一致し、メモリが増え続けない。
7. ファイルサイズ目安 **≤ 420KB**(JS約3,050行 + CSS約1,100行 + HTML約180行 + データ)。

---

## 3. フェーズとゲート

```
M1 遊べる核(1.8日) ──GATE1──┐
                            ├─ M2 見た目(1.5日) ──GATE2──┐
                            │                             ├─ M4a ガイド機構(1.5日) ──GATE4──┐
                            └─ M3 AI+ロボット(1.5日) ─────┘                                │
                                                        M4b 教材(1.7日) ─┐                  │
                                                        M4c クイズ(1.2日)┴──GATE3───────────┤
                                                                                           ├─ M5 仕上げ(1.3日) ──DONE
```

| ゲート | 通過条件(ここを通さないで次に行かない) |
|---|---|
| **GATE1** | `?selftest` の T1〜T7・T15 が全PASS。**素のDOM(無装飾)で1ハンド完遂**できる。チップ総和不変。`Eval.probTable()` が 2,598,960 と一致 |
| **GATE2** | トークン適用済み画面が `style-mockup.html` と**並べて見て区別つかない**。360pxで卓が切れない。`prefers-reduced-motion` 動作 |
| **GATE3** | 教材データ(用語40語/STEP1〜4/試対戦3/クイズ30問+転移問)が**すべてデータとして入り**、T9/T11 がPASS。両コースのシナリオ列が終端到達(T12) |
| **GATE4** | ガイドが暗幕で入力を本当に閉じている(`inert`)。STEP3を途中で閉じて同じ位置から再開。全 `target` が実DOMに存在 |
| **DONE** | §2 の 1〜7 |

**順序の固定事項**
- **M4a は GATE2 を越えてから**。抜き出し穴の位置検証に実画面が要るため、M2 完了前に着手しない(design.md §9)。
- **M4b/M4c はデータなので M2 と並行可**。UIが未確定でも用語辞書・STEP台本・クイズ30問は書ける。書いたら後から差し込む。
- M1 が壊れていると後続が全やり直し。**M1 の最後に必ず selftest を通す**(ゲートそのもの)。

---

## 4. 実装前に確定している設計判断(迷わないための表)

仕様書が「何をするか」は書いているが「どう書くか」は書いていない部分。**ここで決めてあるので議論しない。**

| # | 論点 | **確定した実装** | 理由 |
|---|---|---|---|
| D1 | 札の内部表現 | **`state` 内の札は design.md §7.2 と同じ `{r,s}` のまま**(そこが正典)。整数エンコード(`idx=(r-2)*4+s`)は **`Eval` の内部だけ**で使い、境界で `Cards.toIdx/toCard` 変換する。`state` を int に持ち替えない | §7.2 と View/Save が `{r,s}` に依存している。全体を持ち替えると差分が爆発する |
| D2 | 乱数 | **mulberry32**(32bit seed)。`Rng.seed(n)` で再現。全ランダムは `Rng.next()` を経由し `Math.random()` を直接使わない | T8/T10 の seed 固定再現に必須 |
| D3 | 役スコア | design.md §7.3 の整数1個。`score5(idxArr5) -> number`。**ロイヤルの category 9 を作らない**(8+頭14) | 比較が `a-b` だけになる |
| D4 | `probTable()` | C(52,5)=2,598,960 を**全列挙**。起動時に `requestIdleCallback` で**分割実行**(1チャンク 20万組合せ)、完了まで役一覧は「計算中…」 | 同期実行だと起動が1〜3秒止まる |
| D5 | `percentile(best5)` | D4の全列挙で得た**全5枚スコアをソート済み `Int32Array`(約10MB)にし、二分探索**でパーセンタイルを出す。仕様は「ランダムな7枚手」だが、**5枚分布で近似する(受容)**。誤差は T-PROBE で ±3 以内を検証し、コードコメントに「7枚定義の近似」と明記 | 7枚全列挙は133Mで重い。**決定論的+検証可能**を優先し、モンテカルロのノイズを避ける |
| D6 | `equityAllIn()` | 相手手札をサンプルして勝敗を数える。**表示用は難易度と無関係に 400 roll 固定**。AIの roll(60/200/600)とは別引数 | 難易度でヒントの数字が変わると不信 |
| D7 | rollの分割 | 1フレームで回す roll 数を上限(例 40 roll/フレーム)し、`requestAnimationFrame` で継続。途中結果でメーターを更新、完了で確定 | design.md §10 のカクつき対策 |
| D8 | `outs()` | 残り札を1枚ずつ総当たりし `best7` の改善を数える。**表引き・4/2則の逆算をしない**。確率表示は必ず `outs` から `2×`/`4×` を導出 | design.md §10「誤ったアウト=誤った助言」 |
| D9 | 強さ/勝率/アウトの供給 | **`Eval` の1つの関数だけが値を持ち、`Hint`/`View`/`Quiz` は必ずそこから読む**。表示箇所ごとに計算し直さない | 値のズレが教材としての致命的欠陥になる |
| D10 | 状態機械 | `Poker.step(state, action) -> {next, events[]}` の**純粋関数**。演出は `View.enqueue(events)` に流し、**演出は state を書き換えない** | ベットリングのバグ源を隔離 |
| D11 | ベットリング再クローズ | `lastAggressor` と `actedSinceLastAggression` の2個だけ持つ。ストリート終了条件は「全生存者同額 かつ 行動が2回連続クローズ」 | design.md §7.5。T5の専用ケースを先に書く |
| D12 | サイドポット | design.md §7.4 の層分解1本。他の分岐を作らない。毎回 `Σポット==Σcommitted` をアサート | 境界バグの集約 |
| D13 | コース | `const COURSES = { full:[...], short:[...] }` は**シナリオID配列のデータのみ**。`if (course==='short')` のような分岐を**作らない**(進行は配列を読むだけ) | design.md §10「テストマトリクス倍増」対策 |
| D14 | ガイドステップ | 宣言的データ `{ id, text, target, after, skip }`。進行は `Guide.advance()` 1本。暗幕は `#guide` の `clip-path`/4枚の幕、対象以外は `inert` | T12で機械検証できる形に固定 |
| D15 | クイズの出題状態 | `state.quiz` は **design.md §7.2 の形をそのまま使い**、`pendingTransfer:[qid]` と `lastSeen:{qid:date}` を**足すだけ**(`{ stage, asked:[], correct:[], wrongCounts:{}, order:[], startedAt, pendingTransfer:[], lastSeen:{} }`)。**誤答直後は同一問題を再サーブ**(design.md §3.4.4 の1本化)。進行ドットは正解時のみ進む | 旧「別問で差し替え」は概念を解かせず卒業させる。フィールド名を独自にすると §7.2/§7.7 とズレる |
| D16 | 転移問 | 問題データに `transferOf: qid`。通常プールから除外し、**全問正解の直前**にのみ出す。誤答なら元問を `pendingTransfer` から外して元問を再サーブ | T14が順序を検証する |
| D17 | 事後採点 | 専用採点器を作らない。**毎手番で `Hint.best()` の推奨と期待値を計算済みなので、その差分を実行行動について1件記録**する配列に積むだけ。マッチ後に「期待値差 ≤ -5 チップ」を降順で3件+最良1件 | design.md §3.5「専用の採点器は新設しない」 |
| D18 | 保存 | キー1個、`{v:2, progress, quiz, settings, stats}`(design.md §7.7)。読み込みは `try/catch` + `v` 判定でマイグレーション。失敗時は初期値で起動 | 壊れた保存データで起動不能にしない |
| D19 | 音 | WebAudio を1コンテキスト遅延生成(初回ユーザー操作時)。合成関数4種のみ | ファイル不要(C1) |
| D20 | 破産 | design.md §3.1 の3択画面。ガイド中は自動で全額復活(§3.5 の3段階) | 出口を必ず残す |

---

## 5. ファイル骨格(この順で並べる)

### 5.1 HTML

```html
<!doctype html><html lang="ja"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Golden Felt ポーカー道場</title>
<style>/* §5.2 のセクション順 */</style>
</head><body>
<svg id="defs" hidden><!-- 月桂枝・金飾り・チップ紋・ロボット部品 の symbol --></svg>
<div id="app">
  <header id="hud"><!-- 開閉ボタンは openGloss / openYaku を使う --></header>
  <main id="stage">
    <div id="tablewrap">
      <section id="table">
        <div class="seat cpu" data-seat="1"><div class="plate"></div><div class="robot" id="cpuRobot" data-model="brandy"></div></div>
        <div id="board"></div>
        <div id="pot"></div>
        <div class="seat you" data-seat="0"><div class="plate"></div><div id="hole"></div></div>
      </section>
    </div>
    <aside id="panel"><!-- strengthMeter / winDots / outsBox をここに --></aside>
  </main>
  <div id="hintbar"></div>
  <div id="actions"><!-- btn-fold btn-check btn-call btn-raise btn-allin raiseAmt --></div>
  <div id="log"></div>
  <div id="drawer"><h2 id="drawerTitle"></h2><div id="drawerBody"></div><button id="closeDrawer"></button></div>
  <div id="scrim"></div>
  <div id="quiz"></div>
  <div id="guide"></div>
</div>
<div id="selftest-result" hidden></div>
<script>/* §5.3 の名前空間順 */</script>
</body></html>
```

### 5.2 CSS セクション(このコメントマーカーを必ず入れる)

```
/* ===== [S1 tokens] ===== */      /* design.md §6.2 をコピー。値を作り替えない */
/* ===== [S2 base] ===== */        /* reset, 文字サイズ, フォーカスリング, 配色ユーティリティ */
/* ===== [S3 layout] ===== */      /* hud/stage/table/panel/hintbar/actions/log のグリッド */
/* ===== [S4 card] ===== */        /* 札3段階, スート, めくり */
/* ===== [S5 chip] ===== */        /* チップ, 投入, ポット */
/* ===== [S6 robot] ===== */       /* ロボット3体, 感情, --ds/--s スケール */
/* ===== [S7 panel] ===== */       /* サイドパネル, 強さメーター, 勝率ドット, アウト表示 */
/* ===== [S8 buttons] ===== */     /* アクション5種, スライダー, プリセット, 無効化 */
/* ===== [S9 guide] ===== */       /* 暗幕, 抜き出し穴, 指差し, 指示テロップ */
/* ===== [S10 quiz] ===== */       /* クイズ, ドット, 選択肢, 解説 */
/* ===== [S11 anim] ===== */       /* A1〜A16 の keyframes */
/* ===== [S12 responsive] ===== */ /* @media (max-width:900px) 以下 */
/* ===== [S13 a11y] ===== */       /* prefers-reduced-motion, 高コントラスト, フォーカス */
```

**レスポンシブの確定事項**
- `@media (max-width:900px)` で **ヘッダを折り返す**(`flex-wrap:wrap`)。モックアップでは544pxで `#openGloss` が x=914 に押し出され**画面外**になる。**`poker.html` では必ず直す**(ガイド STEP③ がこのボタンを指すため)。
- ロボットは `--ds`(設計サイズ)と `--s`(実スケール)を分離し、モバイルは `--s: calc(var(--ds) * .66)`。モックアップで実測済みの値: モバイル時 ミント 57×78 / ブランディ 67×92 / ヴィクター 70×96、CPU席の横並びは約236px幅。

### 5.3 JS 名前空間(この順で定義。依存は上方向のみ)

```js
(function(){
  'use strict';
  const GF = {};            // 全名前空間の入れ物
  GF.Rng = (function(){ ... })();      // 30行
  GF.Cards = ...                       // 80
  GF.Eval = ...                        // 220  score5/best7/outs/percentile/equityAllIn/probTable
  GF.Poker = ...                       // 320  状態機械
  GF.AI = ...                          // 220
  GF.Robot = ...                       // 200
  GF.Hint = ...                        // 130
  GF.Review = ...                      // 90
  GF.Guide = ...                       // 520(大半がデータ)
  GF.Tutorial = ...                    // 240  COURSES
  GF.Quiz = ...                        // 250(大半がデータ)
  GF.View = ...                        // 380
  GF.Audio = ...                       // 90
  GF.Store = ...                       // 60
  GF.SelfTest = ...                    // 200
  GF.Boot = function(){ ... };         // 起動
  if (location.search.includes('selftest')) GF.SelfTest.run(); else GF.Boot();
})();
```

**確定の公開シグネチャ**(名前を変えない。テストとViewがこれに依存する)

```js
// 札の引数はすべて design.md §7.2 の {r,s}。整数化は Eval の中で行う(D1)
Eval.score5(cards5) -> number
Eval.best7(cards7) -> { score, category, name, best5:[card], tiebreak:[..] }  // category 0..8
Eval.outs(hole2, board[]) -> { outs, perTurn, perRiver, reason }               // 正確値
Eval.percentile(best5) -> 0..100
Eval.equityAllIn(hole2, board[], rolls) -> 0..1
Eval.probTable() -> { [category]: {count, pct}, total: 2598960 }   // 非同期生成、完了まで null

Poker.newMatch(opts) -> state            // state の形は §7.2 と同一(D15 の2フィールドのみ追加)
Poker.step(state, action) -> { state, events[] }
Poker.legalActions(state) -> [{ type, min, max, label, disabledReason }]

AI.decide(state, me) -> { action, ev, equity, reason }
Hint.best(state) -> { action, label, why }            // 毎手番で必ず呼ぶ(表示ON/OFFと無関係)
Review.record(state, action, hint) -> void            // 手番の実行ごとに1件
Review.report() -> { bad:[{handNo, action, evDiff}], good:[...] }  // bad は最大3件

Guide.start(stepId) / Guide.advance() / Guide.current() -> step
Tutorial.course(id) -> string[]                        // COURSES[id]
Quiz.ask() -> question ; Quiz.judge(qid, choice) -> boolean
Store.load() -> save ; Store.save(save)
```

---

## 6. フェーズ別手順

### M1 遊べる核(1.8日)

作る: `Rng` `Cards` `Eval` `Poker` + `SelfTest` の T1〜T7/T15。**装飾なしの素のDOM**で対戦できる状態にする。

- [ ] `Rng`: mulberry32 + `seed()`。同じ seed で同じ列(D2)
- [ ] `Cards`: デック生成、`shuffle(rng)`、`toIdx/toCard`、表記(`AS`, `10H` …)
- [ ] `Eval.score5`: §7.3 の整数エンコード。**先に T1/T2/T3 を書いてから実装**(表引きテストを先に置く)
- [ ] `Eval.best7`: 21組合せを総当たり、最高スコアと `best5` を返す
- [ ] `Eval.outs`: 残り札総当たり(D8)。**T15 の既知値(9/8/8/6/15/0)を先に書く**
- [ ] `Eval.probTable`: 全列挙を分割実行(D4)。合計 2,598,960 を検証
- [ ] `Eval.percentile`: ソート済み `Int32Array` + 二分探索(D5)。**コメントに「7枚定義の近似」と明記**
- [ ] `Eval.equityAllIn`: サンプル対戦(D6)。表示用は400 roll
- [ ] `Poker`: ブラインド、行動順(ヘッズアップは**プリフロ=ボタン先、フロップ以降=BB先**)、ベットリング、サイドポット、配分、端数は `oddChipTo = 1 - button`
- [ ] 不変条件アサートを `Poker.step` の末尾に常設(C8)。違反は `throw` して黙らせない
- [ ] 素のDOM表示: 手札・場札・ポット・金額・ボタン5種。**CSSは tokens だけ**でよい

**検証**
```bash
cd docs && sed -n '/^<script>$/,/^<\/script>$/p' ../poker.html | sed '1d;$d' > _chk.js && node --check _chk.js && rm _chk.js
```
(パスは `poker.html` の場所に合わせる。構文エラーをここで必ず潰す)

ブラウザで `poker.html?selftest` → T1〜T7, T15 PASS。
**GATE1**: 素のDOMで1ハンド完遂 + 総和不変 + probTable 一致。

**失敗パターン**
- ストレートのA低順(`[14,5,4,3,2]`)を忘れて T1 が落ちる → 判定は「5枚が連続」+「A-5の特別ケース」の2本だけ。
- フラッシュ判定を「最初と最後の柄が同じ」で済ませると**誤検出で全分布が壊れる**。5枚すべて同じ柄を確認すること。
- フルハウスを「スリー+ペア」でなく「スリー+もう一組」で判定するとスリーカードと混ざる。**ランクの出現回数(run length)で数える**実装にすること。

---

### M2 見た目(1.5日)

作る: トークン、卓/札/チップ、アニメ A1〜A8、レスポンシブ。

- [ ] `:root` を **mockup からコピー**(C7)。値を1つでも変えたら diff を見せる
- [ ] 卓の楕円フェルト、2席、場札、ポット、投入チップ
- [ ] 札の描画(3段階サイズ)、**A2 場札オープン(3D flip)/ A5 ショーダウンめくり**
- [ ] チップ **A3 投入 / A4 ポット回収(金粒子) / A7 金額ロール**
- [ ] A8 手番ハイライト(自席の金縁が呼吸)
- [ ] `@media (max-width:900px)`: ヘッダ折り返し、パネルを卓下に折りたたみ、ロボット `--s` 縮小
- [ ] `prefers-reduced-motion`: 全アニメ80msフェード、指差しは点滅、ロボット浮遊/瞬きを停止

**検証**: `style-mockup.html` と並べて開き、**区別がつかないこと**を確認。360pxで卓が切れないこと。
**GATE2** 通過後、M4a に進む。

---

### M3 AI + ロボット(1.5日)

- [ ] `AI.estimateEquity`: プリフロップは表引き、フロップ以降はサンプル(D6/D7)
- [ ] `AI.decide`: 3性格(ミント=ルース/ブレ大、ブランディ=バランス、ヴィクター=タイト+読み)。**易しさは「強さ」でなく「ブレ」で作る**
- [ ] 非法な金額を返さない(常に `legalActions` の範囲内、オールイン超えなし)→ T8
- [ ] `Robot`: 3体の外見切替(`data-model`)、感情6状態キュー、`thinking` は**実計算時間と同期**、`bluff` はブラフ行動時に必ず出す
- [ ] `Hint.best`: 推奨1行+理由。**強さ/勝率/アウトは必ず `Eval` から**(D9)
- [ ] 推奨は**ヒント表示ON/OFFに関係なく毎手番計算**する(design.md §3.2)

**検証**: seed固定で10ハンド、全アクションが合法。ロボット3体の感情遷移(T13)。

---

### M4a ガイド機構(1.5日 / GATE2後)

- [ ] `#guide` の暗幕+抜き出し穴+指差し+指示テロップ
- [ ] ステップ進行は宣言的データ(D14)。**完了条件は「指定ボタンを押す」だけ**。判断を要求しない
- [ ] 対象以外は `inert`(**視覚だけ隠して押せる状態にしない**)
- [ ] 再計測: `ResizeObserver` + `scroll` + `transitionend`。対象が無かったら自動進行せず「続ける」を出す
- [ ] 途中復帰: `progress.step` から復元(STEP 3 の 4/12 など)
- [ ] 全STEPにスキップ
- [ ] `Guide` の `target` を**実DOMのIDで解決**する(セレクタ文字列を直書きせず、ID定数を使う)

**検証**: T12(全 target 存在・循環なし・到達不能なし・両コース終端到達)。キーボードのみで STEP 1 を通過。
**GATE4**。

---

### M4b 教材コンテンツ(1.7日 / M2と並行可)

- [ ] `GLOSSARY` 40語(design.md §4.1 のカテゴリ表を見ながら)。各語 `{ id, term, reading, en, level, short, body, example?, diagram? }`。**本文は必ず4文以内、数字は例を添える**
- [ ] 役データ(10役)。**確率は `Eval.probTable()` から取得し、手書き値を置かない**
- [ ] STEP 1〜4 のシナリオ。**順序は design.md §3.4.1 の入れ替え後**(STEP3 → 試対戦1 → STEP4 → 試対戦2/3)
- [ ] 試対戦3シーン(仕込み配牌)。試対戦2は**レイズ機会を仕込み配牌の追加で保証**(見送り回数に応じて最大+1ハンド)。**レイズをクリア条件にしない**
- [ ] `COURSES = { full:[...], short:[...] }`(D13)
- [ ] アウト/4/2則のライブ表示をサイドパネルに(§3.5)。**STEP 4 とクイズ「計算」はこの画面値を読む**(暗記を要求しない)
- [ ] 強さメーターと勝率10ドット(§3.5)。**ラベルに定義を書く**(「強さ=今の手」「勝率=ランダムな手に対する勝率(推定)」)

**検証**: T9(全用語に body、未登録リンク0)。画面の金色下線を5箇所タップして解説が出る。

---

### M4c 卒業クイズ(1.2日 / M2と並行可)

- [ ] 問題プール30問 + **転移問**(`transferOf`)。基準10問は design.md §4.2 の表を転用
- [ ] 配分検証: 10問=役2/強さ2/用語1/流れ2/計算2/判断1、5問=役1/強さ1/用語1/計算1/判断1(T11)
- [ ] 出題状態機械(D15/D16)。**誤答直後=同一問題を再サーブ / 正解で初めて正解済み / 全問正解の直前に転移問 / 転移問誤答で元問に戻る**
- [ ] 進行ドットは**出題数ぶん**(10問なら10個、ショート5個)。**誤答では進まない**
- [ ] 誤答2回で選択肢2つに削減(3回目ではなく**誤答が2回溜まった時点**で削減)
- [ ] `lastSeen` を保存(間隔反復)。復習は `wrongCounts` のある問+転移問を `lastSeen` 古い順
- [ ] 卒業演出(A16)、バッジ付与

**検証**: T11/T14。**意図的に1問間違えて、同一問題がそのまま再サーブされることを目視**すること(ここが最も実装されやすい欠落)。
**GATE3**。

---

### M5 仕上げ(1.3日)

- [ ] 音(D19)、設定(音量/アニメ強度/フォントサイズ/ヒント/金額の千区切り)
- [ ] `Store`(D18)。マイグレーションと破損時フォールバック
- [ ] 結果画面 + **事後採点 `Review`**(D17): 悪手3件+好手1件、金額で言い切る、0件なら出さない
- [ ] 破産画面の3択(§3.1)
- [ ] T10(seed固定で1マッチ自動完走)、T16
- [ ] §10 の手動チェックリスト全項目
- [ ] 100ハンド自動プレイでメモリと総和を確認

---

## 7. データスキーマ(この形で作る)

```js
// ガイドステップ
{ id:'s3-04', text:'コールを押してください', target:'btn-call',
  after:null, skip:true, glossary:['コール'], done:'click' }

// コース(design.md §3.4.1)
const COURSES = {
  full:  ['s1','s2','s3','trial-1','s4','trial-2','trial-3','quiz'],
  short: ['s1','s2','trial-1','s4','quiz-short']
};

// クイズ問題
{ id:'q-09', cat:'計算', level:4,
  q:'フラッシュ待ちでアウトが9枚。残り2枚で引ける概算は?',
  cards:null, choices:['約9%','約18%','約36%'], answer:2,
  why:'アウト×4 ≒ 残り2枚で引ける%。9×4=36%',
  whyWrong:['1枚あたりの概算を2枚ぶんとしていない','アウト枚数をそのまま%にしている'],
  transferOf:null }        // 転移問は 'q-09' を指す

// 事後採点の記録(毎手番1件)
{ handNo:12, street:'turn', action:'call', amount:100,
  best:{ action:'fold', ev:0 }, actualEv:-40, evDiff:-40 }

// 保存(design.md §7.7 と同一。v:2)
{ v:2, progress:{ step, stepDone, trialDone, course:'full', graduated, badges },
  quiz:{ best, wrongCounts, missed, lastSeen, lastScore },
  settings:{ sound, volume, hints, motion, fontScale, difficulty, robot },
  stats:{ hands, wins, bestHand, biggestPot } }
```

**DOM ID 定数**。**`style-mockup.html` にあるIDはそのまま使う**(ガイド/クイズのコードと検証ツールがID参照しているため、リネーム禁止)。

| 出所 | ID |
|---|---|
| mockup 既存(レイアウト) | `app` `hud` `stage` `tablewrap` `table` `board` `panel` `hintbar` `actions` `log` `drawer` `drawerTitle` `drawerBody` `closeDrawer` `scrim` |
| mockup 既存(アクション) | `btn-fold` `btn-check` `btn-call` `btn-raise` `btn-allin` `raiseAmt` |
| mockup 既存(ヘッダ) | `openGloss`(用語) `openYaku`(役レファレンス) |
| mockup 既存(CPU/ロボット) | `cpuRobot` |
| mockup 既存(ガイド) | `guide` `gdSay` `gdText` `gdHand` `gdHole` `gdNum` `gdProg` `gdSkip` |
| mockup 既存(クイズ) | `quiz` `qzQ` `qzCat` `qzNo` `qzCards` `qzOpts` `qzDots` `qzScore` `qzFb` `qzNext` `qzBody` `qzClose` |
| mockup 既存(採点/検証用) | `reviewbar` `rvGuide` `rvQuiz` `rvModel` `rvMood` |
| **新規に追加する** | `pot` `hole` `strengthMeter` `winDots` `outsBox` `selftest-result` |

`act-*` / `openHands` という名前は**使わない**(mockup に無い)。ガイドステップの `target` には必ず上のIDを書く。

**キーボード(design.md §5.4 と完全に同じ。不足を作らない)**

| キー | 動作 |
|---|---|
| `1`〜`5` | フォールド / チェック / コール / レイズ / オールイン |
| `←` `→` / `Shift+←→` | レイズ額 ±10 / ±100 |
| `H` / `?` / `R` / `L` / `M` | ヒント開閉 / 用語一覧 / 役レファレンス / ログ / ミュート |
| `Enter` | **対戦中=推奨アクション実行**、**クイズ中=次へ** |
| `Esc` | パネル閉 / 中断確認 |
| `Tab` | フォーカス移動(全ボタン到達可、フォーカスリングは金) |
| `1`〜`3`(クイズ中) | 選択肢を選択 |

`Enter` の意味が対戦中とクイズ中で**違う**ことに注意(実装で混同しやすい)。
**イベントは `window` で受ける**(`document` だと検証ツールから打てない)。

---

## 8. 検証コマンド集

```bash
# 1) JS構文チェック(毎回)
sed -n '/^<script>$/,/^<\/script>$/p' poker.html | sed '1d;$d' > _chk.js && node --check _chk.js && rm _chk.js

# 2) 外部依存ゼロ(C1)
grep -nE 'https?://|<img|<link|@import|fetch\(|XMLHttpRequest' poker.html

# 3) 型付きモジュール指定がない(C3)
grep -n 'type="module"' poker.html   # 何も出ないこと

# 4) ローカルサーバ(ブラウザ検証用)
python -m http.server 8731 --bind 127.0.0.1

# 5) セルフテスト
# http://127.0.0.1:8731/poker.html?selftest
```

**ブラウザ検証で既知の癖**(自動化する場合。手動なら読まなくてよい)
- キーボードイベントは **`window` に dispatch**(`document` では効かない)
- 評価コンテキストは**隔離ワールド**: ページ内の `const`/`function` は見えない。**DOM状態だけをアサートする**
- アニメーションフレームが来ない環境がある: 計測前に `.card` の animation を `none` にし、ガイドの `transition:none` を注入する
- スクリーンショットが撮れない環境がある: 見た目の最終確認は**人が目視**
- ビューポートは固定されうる(544×637 等)。**360px検証はCSSの幅指定で行う**

---

## 9. 既知の落とし穴と対処

| 落とし穴 | 症状 | 対処 |
|---|---|---|
| **ヘッダの折り返し未実装** | 544pxで `#openGloss` が x=914 = 画面外。ガイド STEP③ が**見えないボタンを指す** | `@media (max-width:900px)` で `flex-wrap:wrap`。**GATE2で必ず確認** |
| フラッシュ判定の甘さ | 役分布が崩れる(フラッシュが70%超になる) | 5枚すべて同柄を確認。T1で落ちるようにする |
| フルハウス/スリーカードの混同 | フルハウス0%・スリー0% | ランクの出現回数で数える(run length)。隣接比較でやらない |
| 確率の手書き | 合計が100%にならない、ロイヤル二重計上 | `Eval.probTable()` から表示。手書き値を置かない(T11) |
| 強さと勝率を同じ値にする | 「今強いのに勝てない」が説明できない | 別関数(D5/D6)。ラベルに定義を書く |
| アウトを表引きで出す | 重複したドローで二重計上、助言が嘘 | 残り札総当たり(D8)。T15 の 15枚ケースで検証 |
| 誤答後に別問を出すだけ | 間違えた概念を解かせずに卒業 | 同一問題の再サーブ→転移問(D15/D16)。T14 |
| 試対戦2でレイズを条件にする | プレイヤーが見送り続け**進行不能** | 完遂のみが条件。機会は仕込み配牌で保証 |
| 推奨をヒントON時のみ計算 | オートプレイが動かない | 毎手番で必ず計算(design.md §3.2) |
| 暗幕だけ入れて `inert` を忘れる | 「押せない」はずが誤操作で迷子 | 対象外に `inert`。GATE4で確認 |
| 演出が state を書き換える | 総和がズレる、再生不能 | `Poker.step` 純粋 + `View.enqueue` 分離(D10) |
| `probTable` を同期実行 | 起動が1〜3秒固まる | 分割実行(D4) |
| `Math.random()` を直接使う | seed固定テストが再現しない | 必ず `Rng.next()`(D2) |
| 全件を事後採点で出す | 情報過多で読まれず離脱 | 悪手3件+好手1件(D17) |

---

## 10. 手動チェックリストの実行手順

design.md §8.2 の項目を、**下の順で**実行する(依存順。上の失敗を直さないと次は無意味)。

1. `?selftest` 全PASS(自動)
2. 360px幅: ヘッダ折り返し / `📖 用語` が画面内 / ボタン押しやすさ / ロボット3体の判別
3. ガイド STEP 1 を**説明を読まずに**クリックだけで通過(未経験者想定。発話指示なしで成立すること)
4. ガイド中に指定以外のボタンが**本当に押せない**こと
5. STEP 3 の途中で閉じて再開 → 同じ位置から
6. ショートコースを完走(5問全正解で卒業)
7. フルコースを完走(10問全正解で卒業)
8. 1問あえて間違えて、**同一問題が再サーブ**され、正解後に**転移問**が出ることを目視
9. 誤答2回の問題で選択肢が2つになる
10. 場札の横のアウト表示がフラッシュドローで **9枚 / 約18% / 約36%**
11. マッチ後に事後採点が**悪手3件+好手1件**で出る(全件出ない)
12. 金色下線を5箇所タップして解説が出る
13. キーボードのみで1ハンド完遂、クイズ10問を解答
14. `prefers-reduced-motion` で演出が短縮(指差しは点滅)
15. 100ハンド自動プレイで総和一致・メモリ増加なし

---

## 11. 進捗台帳と最終報告

### 11.1 台帳(作業中に自分で追記する)

`docs/impl-progress.md` を1本作り、**フェーズ完了ごとに1行**だけ足す(長文禁止)。

```
| 日付 | フェーズ | 実行した検証 | 結果 | 次 |
|---|---|---|---|---|
| 12-12 | M1 | node --check / ?selftest T1-T7,T15 | PASS 12/12 | M2 |
```

### 11.2 完了時の報告に必ず含めるもの

1. 実行した検証コマンドと**その出力**(selftest の T1〜T16 の合否一覧)
2. §2 の完了条件 1〜7 の**各について、何を見て判断したか**
3. design.md と**食い違った点があれば明示**(勝手に仕様を変えていないか。例: D5 の近似)
4. 未実装・保留にしたもの(あれば。**「後で」で終わらせない**)
5. 手動チェックで**人が見る必要が残った項目**(見た目の豪華さ等)

### 11.3 立ち戻りのルール

- テストが通らないとき、**テストを直してよいのは「テスト自体が仕様と違う」ときだけ**。実装を都合よく合わせるために期待値を書き換えない。
- 実装中に仕様の矛盾を見つけたら、**design.md を直してから実装する**(コードだけ先に進ませない)。変更点は §11.2 の 3 に書く。
- 迷ったら §12。それでも迷ったら**より少ないコードで済む方**を選ぶ。

---

## 12. 仕様が曖昧なときの決定規則(上から順に適用)

1. **design.md に書いてある** → それに従う。
2. **mockup に実装がある** → mockup をコピーする(見た目は mockup が正典)。
3. **本書 §4 の確定表にある** → それに従う。再検討しない。
4. どれも無い → **不変条件(C8)を壊さない方**、**コードが少ない方**、**後から変えられる方**の順で選び、コードに `// DECISION: <内容> (<理由>)` を1行残して進む。止まらない。

---

## 付録A: 実装してはいけないもの(v1スコープ外)

3人卓 / Omaha / ハンド履歴リプレイ(コマ送り) / レンジ表13×13 / dead out 表示 / 今日の1手(日次1問) / 難易度の自動提案 / カスタム卓設定 / 80語の用語集。
→ これらは design.md §1.3 の **v1.1 候補**。**データ構造だけ空けて、実装しない。**

## 付録B: 見積(合計 約10.5人日)

| フェーズ | 日数 | ゲート |
|---|---|---|
| M1 遊べる核 | 1.8 | GATE1 |
| M2 見た目 | 1.5 | GATE2 |
| M3 AI+ロボット | 1.5 | — |
| M4a ガイド機構 | 1.5 | GATE4 |
| M4b 教材コンテンツ | 1.7 | GATE3 |
| M4c 卒業クイズ | 1.2 | GATE3 |
| M5 仕上げ | 1.3 | DONE |
