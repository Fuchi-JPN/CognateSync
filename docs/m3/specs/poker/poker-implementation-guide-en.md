# Golden Felt Poker Dojo Implementation Procedure Manual

> English translation of the Japanese original: [poker-implementation-guide.md](poker-implementation-guide.md).

Target: **A single AI agent completes `poker.html` alone**.
Canonical: `docs/poker-design.md` (specification) and `docs/style-mockup.html` (visual baseline).
This book defines only "in what order to build, where to verify, and where not to get lost". **For spec values, see design.md** (don't duplicate them here).

---

## 0. How to Use This Manual

- Work in chapter-number order. **Don't start the next phase before passing the gate (§3).**
- Items marked "**Fixed**" are **decided. Don't revisit them**. Deciding and moving on is cheaper than spending time being unsure.
- "**Needs confirmation**" items are decided by looking at the target during implementation. However, follow the decision rules in §12.
- At the end of each phase, run the **verification commands in §8** and write one row of results in the **ledger in §11**. Phases that haven't been verified are treated as incomplete.

---

## 1. Prerequisites and Constraints (Never Violate)

| # | Constraint | Verification method |
|---|---|---|
| C1 | The deliverable is **only one `poker.html` file**. Zero external dependencies (no CDN/fonts/images/audio/API at all) | `grep -n "https\?://\|src=\|@import\|fetch(" poker.html` returns zero except comments |
| C2 | Works when opened directly via `file://` | Open `file:///.../poker.html` in a browser and launch |
| C3 | `<script>` is a **plain `<script>`** (not `type="module"`). Namespaces lined up in one IIFE | No CORS warning at startup |
| C4 | ES2020 equivalent. No transpile, bundle, or build step | Don't create a build script |
| C5 | Persistence is `localStorage` only. One key, `gfpoker.save.v2` | Save/restore works even on `file://` |
| C6 | All UI text is **Japanese**. Code and identifiers are English | No non-Japanese on screen (card A/K/Q/J and S/H/D/C symbols are OK) |
| C7 | CSS `:root` tokens are **character-for-character identical to design.md §6.2**. **Copy** the mockup's `:root` | Visual diff. Don't recreate values |
| C8 | Assert invariants every hand: `Σ(stack+committed)==starting total`, `deck+board+holes==52 cards` | Verify with `?selftest` and full auto-play |
| C9 | Minimum font 16px, amounts 18px, contrast 4.5:1. Gold for outlines only (not body text) | §10 check |
| C10 | Under `prefers-reduced-motion: reduce`, all animation is 80ms fade only | Emulate the setting and check |

**What not to do (don't add scope yourself)**
- 3-player table, Omaha, range chart, 1-hand replay, dead out, today's hand, automatic difficulty suggestion → **design.md §1.3 v1.1 candidates. Don't implement in v1** (just leave data structures empty in advance).
- Build tools, test frameworks, lint config, package manifests → **Don't create them**. Verification is only built-in `?selftest` and manual checks.
- Compression/minification → No (prioritize editability).

---

## 2. Deliverables and Definition of Done

Complete when **all** of the following hold.

1. `poker.html` starts standalone and progresses seamlessly from title → guide → graduation → free play.
2. `poker.html?selftest` has **all T1–T16 PASS** (design.md §8.1).
3. All items in design.md §8.2 manual checklist are checked.
4. Both the full course (about 37 min) and the short course (about 15 min) can be completed.
5. At 360px width the header wraps and the `📖 Terms` button **exists on screen** (always fix the known bug in §9).
6. 100 hands of auto-play keep chip total consistent and memory doesn't keep growing.
7. File size guide **≤ 420KB** (JS about 3,050 lines + CSS about 1,100 lines + HTML about 180 lines + data).

---

## 3. Phases and Gates

```
M1 遊べる核(1.8日) ──GATE1──┐
                            ├─ M2 見た目(1.5日) ──GATE2──┐
                            │                             ├─ M4a ガイド機構(1.5日) ──GATE4──┐
                            └─ M3 AI+ロボット(1.5日) ─────┘                                │
                                                        M4b 教材(1.7日) ─┐                  │
                                                        M4c クイズ(1.2日)┴──GATE3───────────┤
                                                                                           ├─ M5 仕上げ(1.3日) ──DONE
```

| Gate | Passage condition (don't proceed without passing) |
|---|---|
| **GATE1** | `?selftest` T1–T7 and T15 all PASS. **Complete 1 hand with plain DOM (unstyled)**. Chip total invariant. `Eval.probTable()` matches 2,598,960 |
| **GATE2** | Screen with tokens applied is **indistinguishable when viewed side by side** with `style-mockup.html`. Table doesn't cut off at 360px. `prefers-reduced-motion` works |
| **GATE3** | Teaching data (40 glossary terms/STEP1–4/3 trial matches/30 quiz questions + transfer questions) **all included as data**, T9/T11 PASS. Both course scenario sequences reach the end (T12) |
| **GATE4** | Guide truly closes input with the dim overlay (`inert`). Close STEP3 mid-way and resume from the same position. All `target`s exist in the real DOM |
| **DONE** | §2 items 1–7 |

**Order constraints**
- **M4a after passing GATE2**. Since verifying cut-out hole positions needs the real screen, don't start before M2 is complete (design.md §9).
- **M4b/M4c are data, so can run in parallel with M2**. Even if the UI isn't settled, glossary, STEP scripts, and 30 quiz questions can be written. Insert them later.
- If M1 is broken, everything after must be redone. **Always pass selftest at the end of M1** (the gate itself).

---

## 4. Design Decisions Fixed Before Implementation (A Table to Avoid Getting Lost)

Parts where the specification says "what to do" but not "how to write it". **These are decided here, so don't debate them.**

| # | Topic | **Fixed implementation** | Reason |
|---|---|---|---|
| D1 | Card internal representation | **Cards in `state` stay `{r,s}` as in design.md §7.2** (that's canonical). Integer encoding (`idx=(r-2)*4+s`) is used **only inside `Eval`**, converting at the boundary with `Cards.toIdx/toCard`. Don't switch `state` to int | §7.2 and View/Save depend on `{r,s}`. Switching everything would explode the diff |
| D2 | Random numbers | **mulberry32** (32-bit seed). Reproduce with `Rng.seed(n)`. All randomness goes through `Rng.next()`, never use `Math.random()` directly | Required for fixed-seed reproduction in T8/T10 |
| D3 | Hand score | Single integer from design.md §7.3. `score5(idxArr5) -> number`. **Don't create royal category 9** (8 + first 14) | Comparison is just `a-b` |
| D4 | `probTable()` | **Full enumeration** of C(52,5)=2,598,960. **Split execution** at startup with `requestIdleCallback` (200,000 combinations per chunk), hand list shows "Calculating…" until complete | Synchronous execution freezes startup for 1–3 seconds |
| D5 | `percentile(best5)` | Take **all 5-card scores from D4's full enumeration into a sorted `Int32Array` (about 10MB) and binary search** for the percentile. The spec says "random 7-card hand", but **approximate with the 5-card distribution (accepted)**. Verify error within ±3 with T-PROBE, and note "approximation of the 7-card definition" in a code comment | Full 7-card enumeration is 133M and heavy. Prioritize **deterministic + verifiable** and avoid Monte Carlo noise |
| D6 | `equityAllIn()` | Sample opponent hole cards and count wins/losses. **Display uses fixed 400 rolls regardless of difficulty**. Separate parameter from AI's rolls (60/200/600) | If hint numbers change with difficulty, trust is lost |
| D7 | Roll splitting | Cap rolls per frame (e.g., 40 rolls/frame) and continue with `requestAnimationFrame`. Update the meter with intermediate results, finalize on completion | Mitigates stutter in design.md §10 |
| D8 | `outs()` | Brute-force remaining cards one by one and count improvements to `best7`. **No table lookup or reverse-engineering from the 4/2 rule**. Probability display always derives `2×`/`4×` from `outs` | design.md §10 "wrong outs = wrong advice" |
| D9 | Supply of strength/win rate/outs | **Only one `Eval` function holds the values, and `Hint`/`View`/`Quiz` always read from it**. Don't recalculate at each display location | Value drift is a fatal defect for teaching material |
| D10 | State machine | `Poker.step(state, action) -> {next, events[]}` as a **pure function**. Send presentation to `View.enqueue(events)`; **presentation doesn't modify state** | Isolate the betting-ring bug source |
| D11 | Betting ring re-close | Hold only 2 fields: `lastAggressor` and `actedSinceLastAggression`. Street end condition: "all survivors equal AND action closed twice in a row" | design.md §7.5. Write T5's dedicated case first |
| D12 | Side pots | Single layer decomposition from design.md §7.4. Create no other branches. Assert `Σpot==Σcommitted` every time | Consolidate boundary bugs |
| D13 | Courses | `const COURSES = { full:[...], short:[...] }` is **only scenario ID array data**. **Don't create branches like `if (course==='short')`** (progression just reads the array) | design.md §10 "doubling test matrix" mitigation |
| D14 | Guide steps | Declarative data `{ id, text, target, after, skip }`. Progression via one `Guide.advance()`. Dim overlay is `#guide`'s `clip-path`/4 curtains, everything except target is `inert` | Fix into a form mechanically verifiable by T12 |
| D15 | Quiz asking state | `state.quiz` **uses design.md §7.2's shape as-is**, just **add** `pendingTransfer:[qid]` and `lastSeen:{qid:date}` (`{ stage, asked:[], correct:[], wrongCounts:{}, order:[], startedAt, pendingTransfer:[], lastSeen:{} }`). **Immediately after wrong, re-serve the same question** (unified in design.md §3.4.4). Progress dots advance only on correct | Old "swap with a different question" lets graduation without solving the concept. Custom field names would drift from §7.2/§7.7 |
| D16 | Transfer questions | `transferOf: qid` in question data. Exclude from the normal pool and show **only immediately before all questions are correct**. If wrong, remove the original from `pendingTransfer` and re-serve the original | T14 verifies order |
| D17 | Post-hand grading | No dedicated grader. **Each turn already computes `Hint.best()` recommendation and expected value, so just push the difference for the executed action into a recording array** (1 item). After the match, "EV difference ≤ -5 chips" descending 3 items + best 1 | design.md §3.5 "no dedicated grader" |
| D18 | Saving | One key, `{v:2, progress, quiz, settings, stats}` (design.md §7.7). Load with `try/catch` + `v` check migration. On failure start with initial values | Don't make corrupted save data prevent startup |
| D19 | Sound | Lazily create one WebAudio context (on first user action). Only 4 synthesis functions | No files needed (C1) |
| D20 | Bankruptcy | 3-choice screen from design.md §3.1. During the guide, automatically restore the full amount (§3.5's 3 levels) | Always leave an exit |

---

## 5. File Skeleton (Arrange in This Order)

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

### 5.2 CSS Sections (Always Include These Comment Markers)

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

**Responsive fixed items**
- **Wrap the header** at `@media (max-width:900px)` (`flex-wrap:wrap`). In the mockup, at 544px `#openGloss` is pushed to x=914 and goes **off-screen**. **Always fix this in `poker.html`** (because guide STEP③ points to this button).
- Separate robot `--ds` (design size) and `--s` (actual scale); on mobile `--s: calc(var(--ds) * .66)`. Values measured in the mockup: mobile Mint 57×78 / Brandy 67×92 / Victor 70×96, CPU seat horizontal layout about 236px wide.

### 5.3 JS Namespaces (Define in This Order. Dependencies Only Upward)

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

**Fixed public signatures** (don't change names. Tests and View depend on these)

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

## 6. Phase-by-Phase Procedure

### M1 Playable Core (1.8 days)

Build: `Rng` `Cards` `Eval` `Poker` + `SelfTest` T1–T7/T15. Make it playable **with plain DOM without decoration**.

- [ ] `Rng`: mulberry32 + `seed()`. Same seed gives same sequence (D2)
- [ ] `Cards`: deck generation, `shuffle(rng)`, `toIdx/toCard`, notation (`AS`, `10H` …)
- [ ] `Eval.score5`: integer encoding from §7.3. **Write T1/T2/T3 before implementing** (put lookup tests first)
- [ ] `Eval.best7`: brute-force 21 combinations, return highest score and `best5`
- [ ] `Eval.outs`: brute-force remaining cards (D8). **Write T15's known values (9/8/8/6/15/0) first**
- [ ] `Eval.probTable`: split execution of full enumeration (D4). Verify total 2,598,960
- [ ] `Eval.percentile`: sorted `Int32Array` + binary search (D5). **Explicitly note "approximation of the 7-card definition" in a comment**
- [ ] `Eval.equityAllIn`: sample battles (D6). Display uses 400 rolls
- [ ] `Poker`: blinds, action order (heads-up **preflop = button first, flop onward = BB first**), betting rounds, side pots, payout, odd chips `oddChipTo = 1 - button`
- [ ] Always keep invariant assertions at the end of `Poker.step` (C8). On violation `throw`, don't silence
- [ ] Plain DOM display: hole cards, board, pot, amounts, 5 buttons. **CSS can be tokens only**

**Verification**
```bash
cd docs && sed -n '/^<script>$/,/^<\/script>$/p' ../poker.html | sed '1d;$d' > _chk.js && node --check _chk.js && rm _chk.js
```
(Adjust paths to where `poker.html` is. Always squash syntax errors here.)

In the browser, `poker.html?selftest` → T1–T7, T15 PASS.
**GATE1**: complete 1 hand with plain DOM + total sum invariant + probTable match.

**Failure patterns**
- Forgetting the A-low straight (`[14,5,4,3,2]`) makes T1 fail → detection is just 2 branches: "5 cards consecutive" + "A-5 special case".
- If flush detection is "first and last suit are the same", **false positives break the whole distribution**. Confirm all 5 cards have the same suit.
- Detecting full house as "three + another group" instead of "three + pair" mixes with three of a kind. **Implement by counting rank occurrences (run length)**.

---

### M2 Visuals (1.5 days)

Build: tokens, table/cards/chips, animation A1–A8, responsive.

- [ ] **Copy `:root` from the mockup** (C7). If you change even one value, show the diff
- [ ] Oval felt table, 2 seats, board, pot, committed chips
- [ ] Card drawing (3 size steps), **A2 board open (3D flip) / A5 showdown flip**
- [ ] Chips **A3 commit / A4 pot collection (gold particles) / A7 amount roll**
- [ ] A8 turn highlight (your seat's gold rim breathes)
- [ ] `@media (max-width:900px)`: header wraps, panel collapses below table, robot `--s` shrinks
- [ ] `prefers-reduced-motion`: all animation 80ms fade, pointing blinks, robot float/blink stopped

**Verification**: Open side by side with `style-mockup.html` and confirm **they are indistinguishable**. Table doesn't cut off at 360px.
After passing **GATE2**, proceed to M4a.

---

### M3 AI + Robots (1.5 days)

- [ ] `AI.estimateEquity`: preflop table lookup, flop onward sampling (D6/D7)
- [ ] `AI.decide`: 3 personalities (Mint=loose/large variance, Brandy=balanced, Victor=tight+reading). **Create easiness with "variance", not "weakness"**
- [ ] Don't return illegal amounts (always within `legalActions`, never exceed all-in) → T8
- [ ] `Robot`: appearance switching for 3 (`data-model`), 6-state emotion queue, `thinking` **synced with actual computation time**, `bluff` always emitted on bluff actions
- [ ] `Hint.best`: 1-line recommendation + reason. **Strength/win rate/outs always from `Eval`** (D9)
- [ ] Recommendations are **calculated every turn regardless of hint display ON/OFF** (design.md §3.2)

**Verification**: 10 hands with fixed seed, all actions legal. Emotion transitions of the 3 robots (T13).

---

### M4a Guide Mechanism (1.5 days / after GATE2)

- [ ] `#guide` dim overlay + cut-out hole + pointing + instruction telop
- [ ] Step progression is declarative data (D14). **Completion condition is only "press the specified button"**. Don't require judgment
- [ ] Everything except the target is `inert` (**don't leave it pressable while only visually hidden**)
- [ ] Re-measure: `ResizeObserver` + `scroll` + `transitionend`. If the target is missing, don't auto-advance; show "Continue"
- [ ] Mid-way resume: restore from `progress.step` (e.g., STEP 3, 4/12)
- [ ] Skip on all STEPs
- [ ] Resolve `Guide`'s `target` **by real DOM IDs** (don't hardcode selector strings; use ID constants)

**Verification**: T12 (all targets exist, no cycles, no unreachable, both courses reach the end). Pass STEP 1 with keyboard only.
**GATE4**.

---

### M4b Teaching Content (1.7 days / can run parallel with M2)

- [ ] `GLOSSARY` 40 terms (looking at design.md §4.1 category table). Each term `{ id, term, reading, en, level, short, body, example?, diagram? }`. **Body always within 4 sentences, attach examples to numbers**
- [ ] Hand data (10 hands). **Get probabilities from `Eval.probTable()`, don't place handwritten values**
- [ ] STEP 1–4 scenarios. **Order follows design.md §3.4.1 after the swap** (STEP3 → Trial Match 1 → STEP4 → Trial Matches 2/3)
- [ ] 3 trial match scenes (staged deals). Trial Match 2 **guarantees raise opportunities by adding staged deals** (up to +1 hand depending on passes). **Don't make raising a clear condition**
- [ ] `COURSES = { full:[...], short:[...] }` (D13)
- [ ] Live outs/4/2 rule display in the side panel (§3.5). **STEP 4 and quiz "Calculation" read this screen value** (don't require memorization)
- [ ] Strength meter and win-rate 10 dots (§3.5). **Write definitions in labels** ("Strength=current hand", "Win rate=win rate against a random hand (estimated)")

**Verification**: T9 (every term has body, 0 unregistered links). Tap 5 gold underlines on screen and explanations appear.

---

### M4c Graduation Quiz (1.2 days / can run parallel with M2)

- [ ] Question pool 30 + **transfer questions** (`transferOf`). Reuse design.md §4.2 table for the baseline 10
- [ ] Distribution verification: 10 questions = hand rankings 2/strength 2/terminology 1/flow 2/calculation 2/judgment 1, 5 = hand rankings 1/strength 1/terminology 1/calculation 1/judgment 1 (T11)
- [ ] Asking state machine (D15/D16). **Immediately after wrong = re-serve same question / only correct marks correct / transfer question immediately before all correct / wrong transfer returns to original**
- [ ] Progress dots **equal to the number of questions** (10 for 10 questions, 5 for short). **Don't advance on wrong answers**
- [ ] 2 wrong answers reduce choices to 2 (not on the 3rd asking, but **at the point 2 wrong answers accumulate**)
- [ ] Save `lastSeen` (spaced repetition). Review uses `wrongCounts` questions + transfer questions in oldest `lastSeen` order
- [ ] Graduation presentation (A16), badge award

**Verification**: T11/T14. **Intentionally get 1 question wrong and visually confirm the same question is re-served as-is** (this is the most easily omitted implementation).
**GATE3**.

---

### M5 Polish (1.3 days)

- [ ] Sound (D19), settings (volume/animation intensity/font size/hints/thousands separator)
- [ ] `Store` (D18). Migration and fallback on corruption
- [ ] Result screen + **post-hand grading `Review`** (D17): 3 bad plays + 1 good play, say it with amounts, don't show if 0
- [ ] Bankruptcy screen's 3 choices (§3.1)
- [ ] T10 (auto-complete 1 match with fixed seed), T16
- [ ] All items of §10 manual checklist
- [ ] Check memory and total sum with 100 hands auto-play

---

## 7. Data Schema (Build in This Shape)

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

**DOM ID constants**. **Use IDs in `style-mockup.html` as-is** (guide/quiz code and verification tools reference IDs, so renaming is forbidden).

| Source | ID |
|---|---|
| mockup existing (layout) | `app` `hud` `stage` `tablewrap` `table` `board` `panel` `hintbar` `actions` `log` `drawer` `drawerTitle` `drawerBody` `closeDrawer` `scrim` |
| mockup existing (actions) | `btn-fold` `btn-check` `btn-call` `btn-raise` `btn-allin` `raiseAmt` |
| mockup existing (header) | `openGloss` (terms) `openYaku` (hand reference) |
| mockup existing (CPU/robot) | `cpuRobot` |
| mockup existing (guide) | `guide` `gdSay` `gdText` `gdHand` `gdHole` `gdNum` `gdProg` `gdSkip` |
| mockup existing (quiz) | `quiz` `qzQ` `qzCat` `qzNo` `qzCards` `qzOpts` `qzDots` `qzScore` `qzFb` `qzNext` `qzBody` `qzClose` |
| mockup existing (grading/verification) | `reviewbar` `rvGuide` `rvQuiz` `rvModel` `rvMood` |
| **Newly added** | `pot` `hole` `strengthMeter` `winDots` `outsBox` `selftest-result` |

Don't use names `act-*` / `openHands` (not in the mockup). Always write the above IDs in guide step `target`.

**Keyboard (exactly the same as design.md §5.4. Don't create omissions)**

| Key | Action |
|---|---|
| `1`–`5` | Fold / check / call / raise / all-in |
| `←` `→` / `Shift+←→` | Raise amount ±10 / ±100 |
| `H` / `?` / `R` / `L` / `M` | Toggle hints / term list / hand reference / log / mute |
| `Enter` | **During a match = execute recommended action**, **during quiz = next** |
| `Esc` | Close panel / interrupt confirmation |
| `Tab` | Move focus (all buttons reachable, focus ring gold) |
| `1`–`3` (during quiz) | Select a choice |

Note that `Enter` means **different things during a match and during the quiz** (easy to confuse in implementation).
**Receive events on `window`** (`document` can't be driven by verification tools).

---

## 8. Verification Commands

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

**Known browser verification quirks** (if automating. No need to read if manual)
- Dispatch keyboard events on **`window`** (doesn't work on `document`)
- Evaluation context is an **isolated world**: page `const`/`function` are invisible. **Assert only DOM state**
- Some environments don't deliver animation frames: before measuring, set `.card` animation to `none` and inject `transition:none` for the guide
- Some environments can't take screenshots: final visual confirmation is **human visual inspection**
- Viewport may be fixed (544×637 etc.). **Do 360px verification with CSS width specification**

---

## 9. Known Pitfalls and Countermeasures

| Pitfall | Symptom | Countermeasure |
|---|---|---|
| **Header wrapping not implemented** | At 544px `#openGloss` is at x=914 = off-screen. Guide STEP③ **points to an invisible button** | `flex-wrap:wrap` at `@media (max-width:900px)`. **Always check at GATE2** |
| Loose flush detection | Hand distribution breaks (flush exceeds 70%) | Confirm all 5 same suit. Make T1 fail |
| Full house/three of a kind confusion | Full house 0% / trips 0% | Count rank occurrences (run length). Don't compare adjacent |
| Handwritten probabilities | Total doesn't reach 100%, royal double-counted | Display from `Eval.probTable()`. Don't place handwritten values (T11) |
| Strength and win rate same value | Can't explain "strong now but can't win" | Separate functions (D5/D6). Write definitions in labels |
| Outs via table lookup | Overlapping draws double-counted, advice lies | Brute-force remaining cards (D8). Verify with T15's 15-card case |
| Just asking a different question after wrong | Graduate without solving the wrong concept | Re-serve same question → transfer question (D15/D16). T14 |
| Making raise a condition in Trial Match 2 | Player keeps passing, **can't progress** | Only completion is the condition. Opportunities guaranteed by staged deals |
| Compute recommendation only when hints ON | Auto-play doesn't work | Always compute every turn (design.md §3.2) |
| Add dim overlay but forget `inert` | Supposed to be "can't press" but misoperation loses them | `inert` on non-targets. Check at GATE4 |
| Presentation rewrites state | Total sum drifts, can't replay | `Poker.step` pure + `View.enqueue` separation (D10) |
| Synchronous `probTable` | Startup freezes 1–3 seconds | Split execution (D4) |
| Directly using `Math.random()` | Fixed-seed tests not reproducible | Always `Rng.next()` (D2) |
| Showing all items in post-hand grading | Information overload, not read, churn | 3 bad plays + 1 good play (D17) |

---

## 10. How to Run the Manual Checklist

Run design.md §8.2 items **in the order below** (dependency order. Fixing an upper failure is meaningless if not done).

1. `?selftest` all PASS (automatic)
2. 360px width: header wrapping / `📖 Terms` on screen / button ease / distinguish 3 robots
3. Pass guide STEP 1 **without reading explanations**, with clicks only (assume a beginner. Must work without spoken instructions)
4. During the guide, buttons other than the specified one are **truly not pressable**
5. Close mid-STEP 3 and resume → same position
6. Complete the short course (graduate with 5/5 correct)
7. Complete the full course (graduate with 10/10 correct)
8. Intentionally get 1 question wrong, visually confirm **same question re-served**, and **transfer question** after correct
9. Choices reduce to 2 for questions with 2 wrong answers
10. Outs display next to the board shows **9 / about 18% / about 36%** for a flush draw
11. After a match, post-hand grading shows **3 bad plays + 1 good play** (not all)
12. Tap 5 gold underlines and explanations appear
13. Complete 1 hand and answer 10 quiz questions with keyboard only
14. Presentation shortened under `prefers-reduced-motion` (pointing blinks)
15. 100 hands auto-play: total sum matches, no memory growth

---

## 11. Progress Ledger and Final Report

### 11.1 Ledger (Append Yourself During Work)

Create one `docs/impl-progress.md` and add **one row per phase completion** (no long text).

```
| 日付 | フェーズ | 実行した検証 | 結果 | 次 |
|---|---|---|---|---|
| 12-12 | M1 | node --check / ?selftest T1-T7,T15 | PASS 12/12 | M2 |
```

### 11.2 What Must Be Included in the Completion Report

1. Verification commands run and **their output** (pass/fail list of selftest T1–T16)
2. For each of §2 completion conditions 1–7, **what you looked at to judge**
3. **Explicitly state any discrepancies with design.md** (did you change specs on your own? e.g., D5 approximation)
4. Anything unimplemented or deferred (if any. **Don't end with "later"**)
5. Items in manual checks that **still require human eyes** (visual luxury, etc.)

### 11.3 Rules for Going Back

- When tests fail, **you may fix the test only when "the test itself differs from the spec"**. Don't rewrite expected values to conveniently match the implementation.
- If you find a spec contradiction during implementation, **fix design.md before implementing** (don't let code move ahead alone). Write changes in §11.2 item 3.
- If unsure, §12. If still unsure, choose **the one requiring less code**.

---

## 12. Decision Rules When the Spec Is Ambiguous (Apply Top to Bottom)

1. **It's written in design.md** → follow it.
2. **It's implemented in the mockup** → copy the mockup (visuals: mockup is canonical).
3. **It's in the fixed table in §4 of this book** → follow it. Don't revisit.
4. None of the above → choose in order: **the one that doesn't break invariants (C8)**, **the one with less code**, **the one that can be changed later**, leave one line `// DECISION: <content> (<reason>)` in the code and move on. Don't stop.

---

## Appendix A: Things You Must Not Implement (Out of v1 Scope)

3-player table / Omaha / hand history replay (frame-by-frame) / range chart 13×13 / dead out display / today's hand (daily question) / automatic difficulty suggestion / custom table settings / 80-term glossary.
→ These are **v1.1 candidates** in design.md §1.3. **Leave only the data structures empty; don't implement.**

## Appendix B: Estimate (Total About 10.5 Person-Days)

| Phase | Days | Gate |
|---|---|---|
| M1 Playable core | 1.8 | GATE1 |
| M2 Visuals | 1.5 | GATE2 |
| M3 AI + robots | 1.5 | — |
| M4a Guide mechanism | 1.5 | GATE4 |
| M4b Teaching content | 1.7 | GATE3 |
| M4c Graduation quiz | 1.2 | GATE3 |
| M5 Polish | 1.3 | DONE |
