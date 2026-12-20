# Single-Player CPU Poker Game Design Document

> English translation of the Japanese original: [poker-design.md](poker-design.md).

- Version: v0.9 (pre-review draft)
- Date: 2026-12-10
- Deliverable: one `poker.html` file (single HTML / zero external dependencies / works offline)
- For visual review: `docs/style-mockup.html` (static mockup with no real data; open in a browser to inspect the table, cards, chips, glossary drawer, and hand ranking list)
- Purpose of this document: finalize **game design, learning flow, and visual design** before implementation

---

## 0. One-Page Summary

| Item | Content |
|---|---|
| Title (working) | **Golden Felt Poker Dojo** |
| Logline | A poker game where beginners who are "still unsure about hand rankings" can play alone against the CPU and learn terminology and how to think about bets by feel |
| Genre | Single-player card game / Texas Hold'em with learning support |
| Matchup | 1 player vs 1 **casino clerk robot**. Mint MR-01 / Brandy BD-22 / Victor VC-77. Drawn with CSS+SVG only |
| Platform | Latest browsers (Chrome / Edge / Safari / Firefox). PC recommended, tablet/smartphone supported |
| Technology | Single HTML + inline CSS/JS (ES2020). No build, no CDN, no image files (everything drawn with CSS/SVG) |
| Learning pillars | ① **Click guidance**: at first, advance just by pressing the button the screen points to ② **3 trial matches** in various scenes ③ **Graduation quiz: 10 three-choice questions; graduate by answering all correctly** ④ Glossary that can be opened from anywhere on the screen ⑤ **Count numbers on screen**: outs count, 4/2 rule, and win rate always visible at the table ⑥ **Post-hand action grading**: after a match, point out only your own bad plays, up to 3 |
| Visual pillars | Emerald felt + gold trim + mahogany + ivory. The opponent is a **clerk robot with glowing eyes** wearing a bow tie and nameplate. Creating "luxury" with zero images |
| Estimated play time | Full course about 37 minutes / **Short course about 15 minutes** (both selectable from v1). Subsequent sessions 10–20 minutes each |
| Core acceptance criterion | A person with no poker experience can **get through STEP 1 with clicks alone without reading explanations**, complete 3 trial matches, and **graduate by answering all 10 graduation quiz questions correctly**. In addition, they can **explain "should I call?" with numbers by looking at the outs count and win rate displayed on the table** |

### The Five Pillars of Experience (Decision Criteria)
1. **Don't make them think (at first)**: Progress just by pressing what the screen points to. Judgment is only required from the graduation exam onward.
2. **Don't let them get lost**: Only legal options can be pressed. Reasons why something can't be pressed are shown in text.
3. **Don't leave them stuck**: Every technical term on screen can be explained with one tap.
4. **Don't compromise on looks**: Spend time on cards, chips, the table, and the **clerk robots' emotional expressions** (about 35% of implementation effort allocated to presentation).
5. **Make numbers countable on fingers**: Outs count, 4/2 rule, and win rate always visible at the table. Not memorization but **reading from the screen**. Only this game, which has the hand evaluator `Eval`, can calculate these values accurately, and this is the biggest differentiator from explanation sites.

---

## 1. Project Overview

### 1.1 Why Build It / The Problem
- Existing online poker has an **expert-oriented UI** (terms exposed, only numbers, no teaching), so beginners cannot learn "why calling is bad right now".
- Meanwhile, rules explanation sites are read-only and offer no **hands-on practice**.
- Complete the loop "read → touch → get corrected" in one file requiring no installation.

### 1.2 Target Audience
| Persona | State | Offering |
|---|---|---|
| A. Complete beginner | Doesn't know the rules | Click-guided tutorial (STEP 1–4), hand ranking quiz, 3 trial match scenes, graduation quiz |
| B. Knows the rules but can't win | Bet reasoning is guesswork | Pot odds visualization, EV hints, strength meter |
| C. Casual player | Little interest in learning | Free play (hints can be turned OFF), fast animations, difficulty |

The main target is **A**. B/C are secondary experiences with A's guidance flow turned OFF.

### 1.3 Scope
**Included in v1 (fixed)**
- Texas Hold'em No Limit, heads-up (1 vs 1), blinds, check/bet/call/raise/all-in/fold
- Hand evaluator (best 5 of 7), tie-breaking, side pots
- Tutorial (STEP 1–4 / click guidance) + hand ranking quiz + glossary (about 40 terms) + real-time hints
- **3 trial match scenes** (Beginner Table / Crowded Table / Late-night VIP Table) and **graduation quiz: 10 three-choice questions (graduate by answering all correctly)**
- **Live display of outs count and 4/2 rule** (next to the board: "9 outs to a flush → about 36% by the river"), **win-rate 10-dot display**, **post-match action grading (3 bad plays)**
- **Tutorial 2 courses** (full about 37 min / short about 15 min), selectable via course definition data
- **Drawing of 3 clerk robots and emotional presentation** (glowing eyes, antennae, bow ties, nameplates)
- CPU 3 difficulties × 3 robots, thinking time, dialogue/emotion bubbles
- Luxurious visuals, animation, sound effects (WebAudio synthesis), saving (localStorage)
- Built-in self-test (`?selftest`)

**Not in v1 (explicitly cut)**
- Online play, accounts, billing, app integration
- Games other than poker (Omaha / 5-card draw / blackjack)
- Tournament mode, rankings, achievement system (simple badges only)
- Loading external fonts/images/audio files
- i18n (Japanese only. English UI not supported)

**v1.1 candidates (design prepared in advance)**
- 3-player table (2 CPUs), Omaha, hand history replay, custom table settings
- **1-hand replay (frame-by-frame)**: visualization of v1's hand log (text). Rewind and review your own actions
- **Range chart (13×13)**: v1 only shows two words, "play / fold". Showing the chart itself is for intermediate players
- **Dead out display**: subtract outs the opponent can also use and show them faded (for advanced players, OFF by default)
- **"Today's Hand" daily question**: a recurring touchpoint after graduation. Only daily check of `lastSeen`
- **Automatic difficulty suggestion**: recommend challenging a higher robot based on win rate and call rate over the last 10 hands

---

## 2. Platform / Technical Constraints

| Constraint | Policy |
|---|---|
| Single HTML | Put HTML/CSS/JS/content/tests all in one file. Works immediately when opened via `file://` |
| Zero external dependencies | No CDN, npm, or fetch. Fonts use the system font stack; icons/cards/chips are CSS + inline SVG |
| File size | Target under 300KB (raw). The guide text is the largest consumer, so readability takes priority over compression |
| Runtime | ES2020 assumed. One `<script type="module">`. No transpilation |
| Persistence | `localStorage` key `gfpoker:v1`. One JSON. If corrupted, initialize and resume |
| Screen | Minimum 360×640 to 2560×1440. The table must "hold up" in both 16:9 and 9:16 |
| Performance | Always 60fps during normal operation. CPU thinking (Monte Carlo) within 16ms, split across 2 frames if needed |
| Input | Mouse/tap + full keyboard operation. No dependence on hover-only information |
| Low-level environments | Shorten animation with `prefers-reduced-motion`, increase contrast with `prefers-contrast` |

---

## 3. Game Design

### 3.1 Rules: Texas Hold'em No Limit (Heads-Up)

**Flow of one hand**

```
[配牌前] ボタン(親)交替 → SB/BB 強制ベット
   ↓
[プリフロップ] 2枚のホールカードを配布。行動: SB(=ボタン)から
   ↓ ベットが揃うか全員フォールド
[フロップ] 場札3枚 → 行動: BBから
   ↓
[ターン] 場札4枚目 → 行動: BBから
   ↓
[リバー] 場札5枚目 → 行動: BBから
   ↓
[ショーダウン] 手札2枚+場札5枚の7枚からベスト5枚を比較
   ↓
[配分] 勝者にポット → 次ハンドへ
```

- Heads-up action order **follows official rules**: preflop the button (SB) acts first; from the flop onward the BB acts first.
- No suit strength (no "spades are stronger"). Equal hands split the pot completely. The destination of an odd chip is **the other seat (BB) even in heads-up**. The official rule's "first pot left of the button" points to the BB at a 2-player table, so the implementation explicitly states `oddChipTo = 1 - button`.
- Ace works both high (10-J-Q-K-A) and low (A-2-3-4-5).
- Minimum bet unit is 1× BB. A raise is "an increase of at least the opponent's bet amount". All-in is an exception (odd amounts OK).

**Match structure**

| Mode | Starting chips | Blinds | End condition |
|---|---|---|---|
| Tutorial | Fixed (e.g., 1,000 each) | Fixed (50/100) | Ends when the task is completed |
| Dojo (guide/trial matches) | 1,500 each | Increases per scene 50/100 → 100/200 → 200/400 | Take all of the opponent's chips |
| Free play | Selectable (1,000/2,000/5,000) | Selectable | Until one side reaches 0 / can be interrupted at any time |

- The guide (STEP 1–4) advances with click guidance, and **even if chips decrease along the way, the full amount is restored** (no cost for losing). Only the record remains.
- The Dojo is STEP 1–4 + 3 trial matches + graduation quiz (→ 3.4). Graduate by answering all questions correctly, and free play is unlocked.
- **When chips reach 0 (bankruptcy)**: The result screen offers 3 choices: "Retry the same STEP/trial match / Retry at a lower difficulty / Proceed to free play", guaranteeing an exit that always lets you move forward. Save data is not reduced.

### 3.2 Player Actions

| Action | Condition | UI |
|---|---|---|
| Fold | Always available (shown as not recommended when check is possible) | Red button |
| Check | Only when additional payment is 0 | Green button |
| Call | Required amount = opponent's bet − your own contribution | Blue button (amount shown automatically) |
| Bet / Raise | Remaining chips > 0 | Gold button + slider + presets (min/1/3 pot/1/2 pot/pot/all-in) |
| All-in | All remaining chips | Separate button. **Confirmed with 2 taps** (first tap changes text to "Are you sure?"; second tap executes. Reverts after 3 seconds). Long-press is not adopted because feedback is weak in `prefers-reduced-motion` environments and it can misfire on mobile |

- Illegal options are **grayed out + reason tooltip** (e.g., "Cannot check: you must pay 100 to match").
- Raise amount via slider + presets + direct input. Amounts always show "chips behind", "pot", and "amount to call" simultaneously.
- No time limit (no time pressure on beginners). Auto-play (automatically chooses the hint recommendation) available.
- **The recommended action is always calculated regardless of whether hints are ON/OFF** (`Hint.best(state)` is always called on every turn). Auto-play uses only this computed value and operates independently of display settings. Turning display OFF means "don't show", not "don't compute".

### 3.3 CPU (Opponent)

**Principle: Don't cheat.** The CPU decides using only its own hole cards and public information (board, betting history, pot). Difficulty is expressed through "reading accuracy" and "variance".

**Decision skeleton**
1. **Hand strength** = estimated win rate (equity)
   - Preflop: look up from a table (corrected based on the Chen formula) for speed
   - Flop onward: Monte Carlo rollout (60 / 200 / 600 runs by difficulty)
2. **Pot odds** = amount to call ÷ (pot + amount to call)
3. **EV comparison**: fold=0, call=equity×pot−amount to call, raise=weighted by opponent's fold rate
4. **Robot personality correction**: perturb the final choice with aggression, tightness, bluff rate, and call propensity
5. **Timer**: 0.6–2.2 second "thinking" presentation (shorter at higher difficulty)

**The CPU is a casino clerk robot (3 units)**

All opponents are **clerk robots** at a members-only casino. Drawn with CSS/SVG only (no image files) as mechanical dolls dressed as dealers (tailored vest + bow tie + nameplate + armband).

| Name | Model | Role | Playing style | Appearance summary | Eye glow color | Sample dialogue |
|---|---|---|---|---|---|---|
| **Mint** | MR-01 | Apprentice dealer | Loose-passive. Calls often, doesn't attack much. Doesn't notice bluffs | Small build with an oversized vest, crooked bow tie, one bent antenna, tends to drop the chip tray | Light blue `#7fd8ff` | "Oh, is it strong!?" |
| **Brandy** | BD-22 | Table manager | Tight-aggressive. Attacks properly with strong hands, reads beginners' bluffs | Tall, well-tailored black vest, gold-rimmed monocle (for scanning cards), armband "MANAGER" | Amber `#ffb545` | "Isn't that bet a bit thin?" |
| **Victor** | VC-77 | Director | Balanced / mind-reading. Uses pot odds accurately, finishes with precision | Platinum body with tailcoat, pocket watch chain, manipulator fingers tracing his chin | Purple `#b48cff` | "We should speak in probabilities." |

- The 3 share **the same structure**; only colors, accessories, and body scale are switched via `data-model="mint|brandy|victor"` (balancing implementation cost and quality).
- All class names in the mockup use the `rb-` prefix (`.rb-head` `.rb-visor` `.rb-eye` `.rb-ear` `.rb-collar` …). The tree above uses role names, so at implementation use the mockup's `rb-` names as-is.
- **The CPU seat cannot be stacked vertically**. Robot + nameplate + thinking indicator stacked vertically needs 144px, but from the top of the table to the board there is only 73px (the board 78px + pot 33px + margins fill the table). Therefore **the CPU seat is arranged horizontally**, with the nameplate on the left (name + stack / difficulty tag / thinking…) and the robot on the right. Measured, the whole seat fits in x153..390, y79..171, never overlapping the board (y187~).
- The robots are not mere decoration. Being able to **read thinking state from eye shape** directly becomes learning to "read the opponent's habits".

#### 3.3.1 Robot Drawing Specification (Zero Images)

```
.robot                      基準ボックス 96x132px。倍率は --ds(機種基準)→ --s(実倍率)で駆動
                              mint --ds:.9 / brandy 1.06 / victor 1.1
                              PC 全高 119 / 140 / 145px
                              モバイル --s:calc(var(--ds)*.66) → 78 / 92 / 96px
                            scale は見た目の大きさだけを変え、レイアウトには実寸が乗らない。
                            そこで margin:calc((var(--s) - 1)*66px) calc((var(--s) - 1)*48px)
                            で上下左右の余白を差し引き、席組みが実寸どおりになるようにする
                            (モックアップの実測: brandy 67x92 / mint 57x78 / victor 70x96)
 ├ .antenna                 天线(感情で角度が変わる)
 ├ .head                    角丸モニター型の頭
 │   ├ .visor               めがね画面。ここが発光して感情を表す
 │   │   ├ .eye.l / .eye.r  目の形を状態で切替(丸/細/三日月/渦/大玉)
 │   │   └ .scan            スキャン走査線(thinking中のみ)
 │   └ .earpod.l/.earpod.r  可動イヤーパネル
 ├ .neck                    首(傾きで感情を補強)
 ├ .torso                   胴体
 │   ├ .vest                テーラーベスト(金ボタン3列)
 │   ├ .bowtie              蝶ネクタイ
 │   ├ .badge               ネームプレート(型番と役職を表示)
 │   ├ .armband             腕章(MANAGER 等)
 │   └ .chain               懐中時計チェーン
 ├ .arm.l / .arm.r          腕(チップを打つ・札を配る・肩をすくめる)
 ├ .tray                    チップトレイ(卓上に置く)
 └ .base                    台座。車輪は描かず、影で浮遊感を出す
```

| Element | Implementation |
|---|---|
| Metal body | `linear-gradient(155deg, light, dark 62%, light)` + top-edge highlight `inset 0 1px 0 rgba(255,255,255,.5)` + bottom shadow `inset 0 -8px 16px` for volume |
| 3 materials | Matte steel `#8d97a3→#4a525c` / brass `#d9b26a→#8a6d1f` / platinum `#e8ecf1→#9aa6b3` |
| Glowing eyes | Place the eye shape on a dark glass surface `#0a1218`, overlay a duplicate with `box-shadow:0 0 18px <eye>` and `filter:blur(6px)` for bleed |
| Vest | Use the torso's `::before/::after` to form the V of the lapels, and line up 3 gold buttons with `radial-gradient` |
| Bow tie | Two trapezoids (`clip-path`) + central knot (oval) |
| Nameplate | Gold-rimmed oval. Model number in `content`. Font is monospace 11px |
| Shadow | Elliptical shadow with `radial-gradient` on the table surface. Breathe the `scale` in sync with the float |

#### 3.3.2 Emotion States (Visualize Thinking Through Eye Shape)

| State | Eyes | Antenna | Body | Trigger |
|---|---|---|---|---|
| `idle` | Round, slow blink | Swaying | 2px vertical float | Always |
| `thinking` | Narrowed squint + scanning line | Leaning forward | Still | While deciding (synced with computation time) |
| `happy` | Crescent + light dots | Perks up | Small jump | Victory / strong cards |
| `bluff` | Only one eye narrowed | Trembles slightly | Shoulders shrug | When bluffing |
| `sad` | Half-lidded + teardrop bubble | Droops | Sinks | Fold / defeat |
| `shocked` | Wide + ripples | Sparks | Recoils | Unexpected raise |

- Switching is `Robot.setState(name, ms)`. Because it is queued in the same queue as presentation effects, the order "**the eyes change before acting**" is guaranteed.
- The emotion bubble above the head (💧❗✨❓) appears simultaneously with dialogue. It is decorative, so mark it `aria-hidden`, and always output the same content as text in the log.

**Difficulty**

| Difficulty | Rollouts | Variance | Assigned robot | Notes |
|---|---|---|---|---|
| Easy | 60 | Large (overestimates good hands) | Mint MR-01 | Misplays about 25% of the time |
| Normal | 200 | Medium | Brandy BD-22 | Mostly sensible actions |
| Hard | 600 | Small | Victor VC-77 | Strictly follows pot odds |

- The CPU **leaves the reason for its action in one line** (in the log: "Pot odds 18% < estimated win rate 31%, so call"). Hidden when the hint feature is OFF.

### 3.4 Tutorial (Click-Guided)

**Principle: At first, advance just by "clicking what the screen points to", without requiring any judgment.**

#### 3.4.1 Overall Flow

```
タイトル → [ガイドを始める]
  ↓
STEP 1 卓に着く            挨拶 → 言われたボタンを押すだけ        (約2分)
  ↓
STEP 2 役を覚える          札をめくって10役を並べ替え              (約6分)
  ↓
STEP 3 用語をつかむ        デモ1ハンドを「指示どおり」クリックで進行 (約6分)
  ↓
★ 試対戦1 入門卓           チップを自分で動かす最初の3ハンド        (約4分)
  ↓
STEP 4 ベットの道場        ポットオッズを3択で当てる               (約6分)
  ↓
★ 試対戦2 混雑卓 → 試対戦3 深夜のVIP卓                            (約8分)
  ↓
★ 卒業試験: ポーカークイズ 3択 10問                                (約5分)
   全問正解で卒業
  ↓
卒業演出 → フリー対戦(難易度選択)が解放
```

**Reason for the order (putting Trial Match 1 before STEP 4)**: Teaching proportions before a single chip has moved won't stick. **First let them experience "pay / don't pay" with their own hands**, and then STEP 4's role is to back that judgment with numbers. The version with STEP 4 earlier was a flow that pushed abstract proportions without actual play.

**2 courses (both selectable from v1)**

| Course | Contents | Time | Target |
|---|---|---|---|
| **Full course** (default) | STEP 1–4 + 3 trial matches + 10 graduation quiz questions | About 37 min | Persona A (complete beginner) |
| **Short course** | STEP 1 + STEP 2 + Trial Match 1 + STEP 4 + 5 graduation quiz questions | About 15 min | Persona B/C, people short on time, retries |

- Courses are expressed **only as scenario ID array data** (`COURSES = {full:[...], short:[...]}`). STEPs, trial matches, and quizzes are all independently launchable, so no extra course-side code is needed.
- Even in the short course, **the graduation condition is the same: "answer all questions correctly"** (5 questions means 5). Not relaxed.
- Both are always shown on the title screen. "Continue" allows **switching courses while keeping the in-progress course** (completed STEPs carry over; only the incomplete part adapts to the short course).
- Each STEP/trial match can be launched independently, and mid-way resume restores e.g. "STEP 3, 4/12".
- For existing players, "Skip guide and play free" is always available on the title screen.

#### 3.4.2 How Click Guidance Works (The Heart of This Game)

The player does not think about what to do. **The screen physically points** is enforced throughout.

| Mechanism | Specification |
|---|---|
| Dim spotlight | Cover the whole screen with `rgba(0,0,0,.72)` + `backdrop-filter:blur(2px)`, and **cut out only the element to click with a `clip-path` hole to show it brightly**. The hole is computed from the target's `getBoundingClientRect()` and follows the target's rounded corners and size |
| Pointing animation | From the lower right of the cut-out element, a finger icon (`👆`) taps up and down on a 0.9s cycle. Replaced by blinking under `prefers-reduced-motion` |
| Gold pulse ring | A 2px gold ring around the target + an outward-spreading pulse (2-stage `box-shadow`). 1.2s cycle |
| Instruction telop | In a fixed band at the bottom: "**① Click Call 100**". The number is linked to the step progress `3/12`. If a robot speaks, its line is shown first as dialogue |
| Input restriction | During the guide, **`pointer-events:none` on everything except the specified element**. No getting lost from mis-taps. Pressing a non-pressable spot shakes the telop with "Press here now" |
| No auto-advance | The advance condition is always "click the specified element" only. No timer; it waits even if left alone |
| Card click targeting | When specifying a board card or hole card, raise only that card with `z-index`, enlarge it, and point at it. Other cards stay dark |
| Leaving prevention | "Continue later" is always shown. Leaving mid-STEP is also saved |
| Skip | Each STEP has "I already know this". Two options: (a) open the glossary (b) skip this STEP. Even after skipping, glossary contents can be read |
| Completion condition | All STEP completion conditions are only "perform all specified clicks". **No accuracy rate required** (judgment is required only in the graduation exam) |

**Data definition for guide steps**

```js
{ id:'s3-07',
  text:'コール 100 をクリックしてください',
  target:'#btn-call',            // CSSセレクタ。抜き出し対象
  action:'click',                // click | hover | none(読み取り専用)
  expect:null,                   // 判定不要。卒業試験のみ 'choice'
  say:{robot:'brandy', line:'見合いは100ですよ。'},
  after:{deal:'A♠ K♣', street:'preflop'},   // 進行後の盤面を宣言的に指定
  glossary:['コール','見合い額'],            // このステップで解禁する用語
  skip:'allowed' }
```
- Because the board is held declaratively (`after`), guide progression does not add branches to the state machine. **The guide is not a separate engine but script input to the same state machine.**

#### 3.4.3 Trial Matches ×3 (Various Scenes)

Corresponds to "play the game about 3 times". Deals are **staged (fixed seed)** so that the intended learning situations always occur.

| # | Scene | Opponent | Table atmosphere | Staged situation | Clear condition |
|---|---|---|---|---|---|
| Trial Match 1 | **Beginner Table** | Mint MR-01 | Bright interior, light BGM, soft table light | The thrill of making a middle pair and winning. Check/call/fold once each | Complete 3 hands (win/loss irrelevant) |
| Trial Match 2 | **Crowded Table** | Brandy BD-22 | Shadows of spectators, murmurs, hard table light | Facing a raise. A spot to call "because it's cheap" using pot odds | Complete 3 hands (win/loss irrelevant). **Always give at least 1 chance to practice raising** (below) |
| Trial Match 3 | **Late-night VIP Table** | Victor VC-77 | Dark, emphasized gold trim, silence, spotlight | Having bluffs read / bluffing. All-in decisions | Complete 3 hands (win/loss irrelevant) |

- Before each trial match, show a **one-line objective**; after it ends, show a **three-line reflection** (what you did / why it was good / what to do next).
- **"Use a raise" in Trial Match 2 is not a condition**. If the player declines 3 hands in a row, the game cannot progress, so the clear condition is completion only; instead, **staged deals where raising is advantageous are added up to a maximum of 1 hand depending on the number of passes**, guaranteeing the opportunity. Only the opportunity is provided; judgment is not forced (strictly maintaining 3.4.2's "completion condition is specified clicks only").
- Retry freely even after losing. Chips reset every time.
- In all 3, **the guide's dim overlay is not shown** (click guidance only until graduation; judgment practice starts here). However, the hint bar stays ON.

#### 3.4.4 Graduation Exam: Poker Quiz (3 Choices / Full 10 Questions, Short 5 Questions)

| Item | Specification |
|---|---|
| Number of questions | **10 questions** (5 for the short course). Drawn from a pool of about 30, prioritizing questions not yet asked |
| Format | Choose one of 3 options. For questions with card diagrams, cards are drawn inside the diagram (auto-generated by `Eval`, so wrong hand names are never mixed in) |
| Pass condition | **Graduate by answering all questions correctly** (10 for the 10-question course, 5 for the 5-question course). Even one wrong answer means no graduation |
| Repetition until all correct | Failing does not reduce anything. No limit. How to re-ask is **unified into the "Re-asking policy" below** |
| Immediate feedback per question | Correct: green check + robot `happy`. Incorrect: red + **one sentence on why it's wrong** + two sentences explaining the correct answer. Maintain question history (`asked[]`, `wrongCounts{}`), and do not ask the **same question consecutively** |
| Progress display | **Dots equal to the number of questions** at the top (10 for the 10-question course, 5 for short. Correct=gold / incorrect=red / unanswered=gray). "Currently 4/10, correct 4" |
| Rescue for hard questions | Once **2 wrong answers** accumulate for the same question, on the 3rd asking **reduce the choices to 2** (remove one wrong option) + make the "Read explanation" button automatically easy to press |
| Score storage | Save time taken, missed question IDs, accuracy by category, and **per-question `lastSeen` (last asked date)**. After graduation, a "Review quiz" can be given |
| Graduation presentation | 3 robots line up and bow, gold particles, badge "POKER GRADUATE" attached to the nameplate |
| Judging logic | Scoring is the pure function `Quiz.judge(questionId, choice)`. `?selftest` verifies that every question has exactly one correct answer and the **re-asking order below** |

**Re-asking policy (unified)** — Previously, three things coexisted: "re-ask with a similar but different question" (3.4.4) / "wrong questions are re-asked, but the same question is not immediately re-asked" (T14) / the mockup implementation re-served the same question. Because **swapping in a different question could let someone graduate without solving the concept they got wrong**, unify as follows.

1. **Immediately after a wrong answer**: Show the explanation and **re-serve the same question as-is** (confirm retention). Progress dots do not advance.
2. **Once that same question is answered correctly**, only then mark the question as "correct".
3. **Transfer check**: For a question with a wrong-answer history, **immediately before all questions are correct, ask one similar but different question (same `cat`, different data for the same concept)**. If answered wrong here, return to the original same question.
4. Questions with 2 wrong answers have their choices reduced to 2 on the 3rd asking.
5. The post-graduation "Review quiz" is assembled from **questions with `wrongCounts` + their transfer questions**, not from `missed[]`, and asked **oldest `lastSeen` first** (spaced repetition).

This structurally prevents "graduated without ever solving the question they got wrong". T14 verifies this order.


### 3.5 Guide Features (The Highlight of This Game)

| Feature | Specification |
|---|---|
| Term hover dictionary | Gold underlines on dictionary-registered words (about 40) on screen. Click/tap for explanation + diagram in the right drawer. Keyboard `?` shows the term list for the current screen |
| Hand reference | Always-available panel "Hands" tab. Lists the 10 hands in strength order with card diagrams. When your current hole cards are applied, the matching hand lights up |
| Strength meter | "Hand name + strength 0–100". **Definition of strength = what percentile the current best 5 cards are against a random 7-card hand** (`Eval.percentile(best5)`). The meter, hints, and quiz always take from this same function, preventing different values in different places |
| Win rate (10-dot display) | Win rate is defined as **all-in equity against a random hand**, and the label explicitly says "Win rate against a random hand (estimated)" (so the number doesn't lie against a tight opponent's bet). Display is not the number alone but **10 dots** (how many times you win out of 10). Let them feel "I lost despite 61%" in units of dots. When you lose, add "With 61%, you lose 4 out of 10 times". Can be turned OFF in settings |
| **Live outs / 4/2 rule display** | Always show **the number of outs needed to improve and the probability** next to the board: "9 outs to a flush → turn about 18% / river about 36%". `Eval.outs(hand, board)` computes it **exactly by brute-forcing every remaining card one by one** (not an estimate or table lookup). Only by lining up "strength (am I strong now)", "win rate (will I win in the end)", and "outs (how many cards change it)" can a beginner understand **the value of a draw**. STEP 4 and the quiz "Calculation" category use the values on this screen, so practice is **reading**, not memorization |
| Hand comparison demo | Inside the hand reference, a practice tool that lines up "Hand A vs Hand B", showing each best 5 cards and the deciding point with a line. Tap a card to replace it |
| Action advice | On each turn, show one line: "Recommended: Call 100" "Reason: 34% win rate against 100 to call". Toggle with `H` |
| Showdown explanation | After win/loss, **actually line up both players' best 5 cards** and draw a line saying "the outcome was decided here" |
| Hand log | Chronological log. Each action with amount and (optionally) reason. Readable as "reflection" after STEP/trial match completion |
| **Post-hand action grading** | At the end of a match/trial match, point out **only up to 3 of your own bad plays**. "① Hand #7's fold was correct (EV +0) ② Hand #12's call was about −40 chips ③ Hand #19's raise was too large". **The key point is the cap of 3, not all of them** (listing all causes information overload and won't be read). Evaluation just compares the recommendation `AI.decide` computed each turn with the actual action; no dedicated grader is added. Always include at least 1 good play (bad plays alone are discouraging) |
| Handling mistakes | **Clearly separated into 3 levels**. ① **Guide (STEP 1–4)**: even if chips decrease, automatically restore the full amount; action retries are also automatic ② **Trial matches**: chips reset each time. "Retry" button can be pressed manually ③ **Free play**: no retry (chips reflect actual results). In all cases, **save data and graduation progress are not reduced** |

### 3.6 Hand List (Reference Data for the Guide Text)

In strength order. **Probabilities are "the fraction of 7-card hands that end up making that hand"** (values close to real-game experience). The numbers in the table below are **measured values from 2 million trials with an evaluator equivalent to `Eval` for this specification, confirming a total of 100.000%**. At implementation, replace them with values auto-generated by full enumeration in `?selftest` (**don't make handwritten numbers canonical**). Royal is counted as part of straight flush, so **adding row 1 and row 2 gives 0.031%** correctly; adding each as an independent probability would double-count.

| Display rank | Hand | English | Internal category | Example | Probability in 7 cards (measured) |
|---|---|---|---|---|---|
| 1 | Royal Flush | Royal Flush | 8 (A-high straight flush) | A♠K♠Q♠J♠10♠ | 0.003% |
| 2 | Straight Flush | Straight Flush | 8 | 8♥7♥6♥5♥4♥ | 0.028% (excluding royal) |
| 3 | Four of a Kind | Four of a Kind | 7 | 9♠9♥9♦9♣ + any | 0.16% |
| 4 | Full House | Full House | 6 | K♠K♥K♦+4♣4♠ | 2.59% |
| 5 | Flush | Flush | 5 | 5 cards of the same suit | 3.02% |
| 6 | Straight | Straight | 4 | 9-8-7-6-5 | 4.62% |
| 7 | Three of a Kind | Three of a Kind | 3 | 7♠7♥7♦ + any 2 | 4.83% |
| 8 | Two Pair | Two Pair | 2 | Q♠Q♥+6♦6♣ + any | 23.52% |
| 9 | One Pair | One Pair | 1 | A♠A♥ + any 3 | 43.83% |
| 10 | High Card | High Card | 0 | No pair, no sequence | 17.40% |

**"Display rank" and "internal category" are different things** — state this explicitly in the table. The evaluator `Eval` does not treat royal as an independent hand; it treats it as **A-high straight flush (category 8, tiebreak 14)** (7.3). Therefore category has **9 values 0–8**, and only the guide display has "10 hands, ranks 1–10". Without separating these two columns, comparisons like `category === 9` that don't exist would arise.

**Supplementary points the guide must explain**
- Kickers: if hands are the same, the remaining 5 cards' ranks decide (for one pair vs one pair: pair value → remaining 3 in order)
- Suits have no strength / an Ace can be both low and high in a straight
- "Outs" = the number of remaining cards that complete your hand. Outs×4 ≈ % to hit with 2 cards to come, Outs×2 ≈ with 1 card to come
- Probability hole cards are a pair 5.9%, suited 23.5%, completing a flush by the river from suited cards about 6.5%

---

## 4. Guide Content Design

### 4.1 Glossary (About 40 Terms)

The dictionary is held as `GLOSSARY` data (a JS object), and all body text is generated from it. Each term: `{ id, term, reading, en, level(reveal STEP), short(1 line), body(2–4 sentences), example?, diagram? }`

| Category | Terms |
|---|---|
| Basics | Poker / Hole cards / Board (community cards) / Button (dealer) / Deck / Shuffle / 5-card hand |
| Forced bets | Blind / Small blind / Big blind / Ante / Ante increase |
| Actions | Check / Bet / Call / Raise / Reraise (3-bet) / Fold / All-in / Meet |
| Progression | Preflop / Flop / Turn / River / Showdown / Pot / Side pot / Split |
| Strength | Kicker / Outs / Gutshot / Open-ended / Nuts / Monster / Draw / Blank (unhelpful board card) / Board |
| Strategy | Pot odds / Equity (win rate) / EV (expected value) / Bluff / Semi-bluff / Position / Tight / Loose / Aggressive / Passive |
| Play and bankroll | Stack / Short stack / Buy-in / Bankruptcy / Dojo / STEP |

**Writing rules**
- Each term's explanation must be **readable by a junior high school student**. When using a technical term in an explanation, register that term in the dictionary too and link it in the UI (cycles OK, reachable in at most 2 taps).
- Always attach an "example" to numbers ("Pot odds = 100 ÷ (300+100) = 25%").
- Give each term one mini-diagram (3–5 cards or a formula).

### 4.2 Graduation Quiz Question Set (Pool of 30 / 10 Asked, 5 for the Short Course)

Question data: `{ id, cat:'役'|'強さ比較'|'流れ'|'用語'|'計算'|'判断', q, cards?:[card], choices:[3], answer:0|1|2, why(why that choice), whyWrong:[2 items], level, transferOf?:qid }`

- **`transferOf`**: A field indicating "which question this question is a transfer check for". For questions with wrong-answer history, have at least one **different question with the same `cat` but different data** (e.g., if `q-09` is "rough estimate with 9 outs and 2 cards to come", the transfer question is "rough estimate with 8 outs and 1 card to come"). Transfer questions are kept separate from the normal question pool and **asked only immediately before all questions are correct** (3.4.4).

**Creation rules**
- For questions with card diagrams, auto-determine the hand name from `cards` with `Eval.best7`, and self-test guarantees **no wrong hand name is mixed in as a wrong answer**.
- Wrong answers are made from "misconceptions beginners actually tend to have" (e.g., suits decide strength, an Ace is always strongest, pairs always tie).
- Each question's explanation is "one sentence on why the correct answer is correct + one sentence each on why each wrong answer is wrong".

**The 10 questions on the graduation exam (baseline set)**

| # | Category | Question | Choices | Correct | Explanation |
|---|---|---|---|---|---|
| 1 | Hand rankings | All 5 cards are hearts and the ranks are not connected. What is this hand? | Flush / Straight / Straight Flush | 0 | Same suit makes a flush. Not connected, so not a straight |
| 2 | Hand rankings | What is A♠K♠Q♠J♠10♠ called? | Straight Flush / Royal Flush / Straight | 1 | An A-high straight of the same suit has the special name "Royal Flush" and is the strongest |
| 3 | Strength comparison | Which is stronger, a flush or a full house? | Flush / Full House / Depends on the suit | 1 | Full House > Flush. Suits have no strength |
| 4 | Strength comparison | Both are one pair (A). Who wins: A♠K♣9♦3♥2♠ vs A♦Q♣J♦7♥4♣? | The former / The latter / Tie | 0 | With the same pair, compare kickers. K > Q, so the former wins |
| 5 | Terminology | What does "Big Blind" mean? | A large forced chip payment before the deal / Prize money the winner receives / The strongest board card | 0 | A forced stake. There is no choice to not pay |
| 6 | Flow | After the 4th board card (turn) is revealed, what is the 5th and final card called? | Turn / River / Showdown | 1 | 3 cards = flop, 4 = turn, 5 = river. Showdown is the name of the step where cards are compared |
| 7 | Flow | On your turn, when no one has bet, the option to "see the next card for free" is? | Check / Call / Fold | 0 | When the amount to call is 0, the action is check |
| 8 | Calculation | Pot 300, amount to call 100. What win rate (pot odds) is needed to call? | 10% / 25% / 33% | 1 | 100 ÷ (300+100) = 25% |
| 9 | Calculation | Waiting for a flush with 9 outs. What is the rough chance to hit with 2 cards to come? | About 9% / About 18% / About 36% | 2 | Outs×4 ≈ % to hit with 2 cards to come. 9×4=36% |
| 10 | Judgment | Hole cards 7♠2♦, board A♥K♦9♣. Opponent bets big. Best action? | Fold / All-in / Raise | 0 | A thin 7-2 with no pair and no draw is no reason to chase a big bet |

- The **10 questions** must **always satisfy** the distribution "hand rankings 2 / strength comparison 2 / terminology 1 / flow 2 / calculation 2 / judgment 1" when selected from the pool (to prevent category bias).
- The **5 questions (short course)** are "hand rankings 1 / strength comparison 1 / terminology 1 / calculation 1 / judgment 1". Drop the 2 flow questions and add 1 judgment question instead (the short course has one fewer trial match, so compensate with in-play judgment). T11 mechanically verifies both distributions.
- The remaining 20 pool questions are variations of the same 6 categories. From the 2nd round onward, don't ask the same questions.

---

## 5. Screen Design

### 5.1 Screen List and Transitions

```
[タイトル]
  ├─ コース選択: フルコース(約37分・既定) / ショートコース(約15分)
  ├─ ガイドを始める ─→ [STEP 1 卓に着く] → [STEP 2 役] → [STEP 3 流れ]
  │        ↑                    (クリック誘導オーバーレイ常時)
  │        └→ [試対戦1 入門卓]
  │                     ↓
  │              [STEP 4 ベット] ──→ ショートコースはここから [卒業クイズ 5問]
  │                     ↓
  │        [試対戦2 混雑卓] → [試対戦3 VIP卓]
  │                     → [卒業クイズ 3択10問] ─全問正解→ [卒業演出] → フリー対戦解放
  │                          └─不正解→ [解説] → 同一問題を再サーブ → 正解後に転移問(ループ)
  ├─ 続きから ────────┘
  ├─ フリー対戦(ロボット/難易度/チップ選択) ─→ [対戦卓] ─→ [マッチ結果]
  └─ 設定 / 用語辞書 / 役レファレンス / 復習クイズ(全画面から常設アクセス)
```

### 5.2 Match Table Wireframe (PC 16:9)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ⛨ Golden Felt 道場  STEP 3  4/12   BB100/SB50  ハンド#12    🔊 📖用語 🎓役 ⚙ │ ← ヘッダ(金縁)
├──────────────────────────────────────────────────────────────────────────────┤
│                    ╔══════════ 卓(楕円フェルト)══════════╗                    │
│                    ║        ╭─────╮ 店長 ブランディ       ║                    │
│                    ║        │ ◉ ◉ │ BD-22  ♥ 1,420       ║  ← 店員ロボット    │
│                    ║        ╰──┬──╯ ▓▓ ▓▓  考えてます…   ║    (発光する目)   │
│                    ║        ▄█▄█▄█▄█ 蝶ネクタイ/腕章      ║                    │
│                    ║           ●●● 投入300                ║                    │
│                    ║                                       ║                    │
│                    ║      場札:  ▢ ▢ ▢  ▢ ▢   ← フロップ   ║   ┌──────────────────┐  │
│                    ║                                       ║   │ ポット 600        │  │
│                    ║        ♠A ♠K  (あなた)  ●●● 投入300   ║   │ 強さ 74 ▓▓▓▓▓▓▓░  │  │
│                    ║   [あなた]  ♥ 1,580   ボタン🄱         ║   │ 勝率 61%          │  │
│                    ║                                       ║   │  ●●●●●●●○○○       │  │
│                    ║                                       ║   │ アウト 9枚 →      │  │
│                    ╚═══════════════════════════════════════╝   │ ターン18%/リバー36%│  │
│                                                                │ ヒント ▶          │  │
│                                                                └──────────────────┘  │
├──────────────────────────────────────────────────────────────────────────────┤
│  💡 ヒント: ペアA + キッカーK。見合い100に対し勝率61% → レイズで価値を奪えます │ ← ヒント帯
├──────────────────────────────────────────────────────────────────────────────┤
│  [フォールド]  [チェック]  [コール 100]  [レイズ ▲▲▲▲ 250]  [オールイン 1,580] │ ← アクションバー
│  手残り 1,580 / 見合い 100 / ポット 600            ──●────── スライダー        │
├──────────────────────────────────────────────────────────────────────────────┤
│ ログ: ブランディが300にベット。あなたは?  /  12:34 ハンド開始、あなたがボタン   │ ← ログ(2〜4行)
└──────────────────────────────────────────────────────────────────────────────┘
```

### 5.2a Guide Overlay (During Click Guidance)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │
│ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ 暗幕 rgba(0,0,0,.72)+blur ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │
│ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │
│ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓╔══════════════╗▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │
│ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓║  コール 100  ║ ◀━━ 金パルスリング+指差し 👆  │
│ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓╚══════════════╝▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │
│ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │
│ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │
├──────────────────────────────────────────────────────────────────────────────┤
│ 🤖 ブランディ「見合いは100ですよ。」                                            │ ← 台詞帯
│ ① コール 100 をクリックしてください                        進行 4/12  [後で続ける]│ ← 指示テロップ
└──────────────────────────────────────────────────────────────────────────────┘
```

- The cut-out hole is opened in the dim overlay with `clip-path: polygon()` (target rectangle + rounded corners + 12px margin).
- If the target is off-screen, **scroll first** and then open the hole (measure → scroll → measure again).

### 5.2b Graduation Quiz Screen

```
┌──────────────────────────────────────────────────────────────────────────────┐
│              卒 業 試 験   ポ ー カ ー ク イ ズ            ● ● ● ○ ○ ○ ○ ○ ○ ○ │ ← 進捗ドット
├──────────────────────────────────────────────────────────────────────────────┤
│                        ╭─────╮  ミント MR-01「いけますよ、たぶん!」            │
│                        │ ◕ ◕ │                                                 │
│                        ╰──┬──╯                                                 │
│  Q4 / 10   分類: 強さ比較                                                      │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │  どちらもワンペア(A)です。勝者はどちら?                                 │  │
│  │      [A♠ K♣ 9♦ 3♥ 2♠]      vs      [A♦ Q♣ J♦ 7♥ 4♣]                    │  │
│  └────────────────────────────────────────────────────────────────────────┘  │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                       │
│   │ ① 前者        │  │ ② 後者        │  │ ③ 引き分け    │  ← 3択(1つ選択)     │
│   └──────────────┘  └──────────────┘  └──────────────┘                       │
│   ✔ 正解! ペアが同じならキッカーを比べます。K > Q で前者の勝ちです。            │ ← 即時フィードバック
├──────────────────────────────────────────────────────────────────────────────┤
│  現在 4/10 正解 4    所要 02:14                     [用語辞書を開く] [次へ ▶]  │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 5.3 Layout Specification

| Area | Height | Content | Notes |
|---|---|---|---|
| Header | 56px | Title, STEP/progress, blinds, hand count, settings buttons | Common to all screens. `📖 Terms` `🎓 Hands` always present |
| Table | Flexible (flex) | Oval felt, 2 seats (**the opposite side is a clerk robot**), board, pot, committed chips | Scales around a 16:7 aspect ratio |
| Side panel | 280px (PC) | Pot/strength meter/**win-rate 10 dots**/**outs count and 4/2 rule probability**/hints. Collapses below the table on mobile | Collapsible |
| Hint bar | 48px | One-line advice + "Why?" to expand | During the guide, the instruction telop occupies the same position |
| Action bar | 96px | 5 buttons + amount slider + situation numbers | Disabled when it is not your turn + "It's the robot's turn" |
| Log | 72px | 2–4 chronological lines, auto-scroll | Expand for full history |
| Guide overlay | Full screen | Dim overlay + cut-out hole + pointing + telop | Only during the guide. `z-index` below the glossary drawer |

**Mobile (360–740px)**: Make the table vertical. The robot seat is fixed at the top and **arranged horizontally** (plate on the left, robot on the right. Total height 92px = reduced to Brandy standard; antennae and eyes must remain), board centered, your hole cards fixed at the bottom, action bar placed flat at the very bottom (thumb zone). The side panel becomes a sheet opened by the "Situation" tab. Guide cut-out hole margins are reduced to 8px to fit the screen width.

### 5.4 Keyboard Operation

| Key | Action |
|---|---|
| `1`–`5` | Fold/check/call/raise/all-in |
| `←` `→` / `Shift+←→` | Raise amount ±10 / ±100 |
| `H` | Toggle hints; `?` term list; `R` hand reference; `L` log; `M` mute |
| `Enter` | Execute recommended action; `Esc` close panel / interrupt confirmation |
| `Tab` | Move focus (all buttons reachable, focus ring gold) |
| `1`–`3` (during quiz) | Select a choice; `Enter` next |

---

## 6. Visual Design (How to Create Luxury)

### 6.1 Art Direction
**Keywords: "Night at a members-only club".** Dark room, green felt, brass and gold trim, ivory cards. Decoration is produced with **straight lines and thin double rules, a laurel branch SVG, and subtle grain noise** (no reliance on photographic material).

### 6.2 Design Tokens (CSS Custom Properties)

```css
:root{
  /* 下地 */
  --felt-1:#0d3b2e; --felt-2:#072620; --felt-rim:#0a1f1a;
  --rail-1:#4a2417; --rail-2:#2a1109;          /* マホガニー手すり */
  --room-1:#0b0f14; --room-2:#141a22;          /* 背景(部屋) */
  /* 金 */
  --gold-1:#f7e7a8; --gold-2:#d4af37; --gold-3:#8a6d1f;
  --gold-line:linear-gradient(135deg,var(--gold-1),var(--gold-2) 45%,var(--gold-3) 70%,var(--gold-1));
  /* 紙・札 */
  --card-face:#fbf7ee; --card-edge:#d9d2c2; --ink:#1b1b1b;
  --suit-red:#b3121f; --suit-black:#15181c;
  /* 状態色 */
  --ok:#3fbf7f; --warn:#e8b13c; --bad:#d94a4a; --info:#5aa9e6;
  /* 店員ロボット(金属と発光目) */
  --steel-1:#8d97a3; --steel-2:#4a525c;         /* マットスチール */
  --brass-1:#d9b26a; --brass-2:#8a6d1f;         /* 真鍮(ボタン・縁) */
  --platinum-1:#e8ecf1; --platinum-2:#9aa6b3;   /* 白金(ヴィクター) */
  --glass:#0a1218;                              /* バイザー(暗いガラス) */
  --eye-mint:#7fd8ff; --eye-brandy:#ffb545; --eye-victor:#b48cff;
  --vest:#141b24; --bowtie:#b3121f;             /* 店員服 */
  /* 文字 */
  --text:#f2ede1; --text-dim:#b9b3a4; --text-ink:#1b1b1b;
  /* タイポ */
  --font-display:"Playfair Display",Georgia,"Times New Roman","Hiragino Mincho ProN","Yu Mincho",serif;
  --font-ui:"Segoe UI","Hiragino Sans","Noto Sans JP","Yu Gothic UI",system-ui,sans-serif;
  --font-num:"SF Mono",Consolas,"Yu Gothic UI",monospace; /* 金額は等幅 */
  /* 寸法・影 */
  --r-sm:6px; --r-md:12px; --r-lg:20px; --r-card:8px;
  --sp-1:4px; --sp-2:8px; --sp-3:16px; --sp-4:24px; --sp-5:40px;
  --sh-1:0 1px 2px rgba(0,0,0,.4);
  --sh-2:0 8px 24px rgba(0,0,0,.45);
  --sh-3:0 24px 60px rgba(0,0,0,.6);
  --sh-gold:0 0 0 1px rgba(212,175,55,.5),0 0 24px rgba(212,175,55,.18);
}
```

- Headings use a Mincho serif (Playfair/Mincho), body uses sans-serif, amounts use monospace. Fixing these 3 layers is the key to "luxury".
- Use gold for **lines and edges, not fills** (filling surfaces looks cheap).
- Background uses a `radial-gradient` vignette + grain noise (SVG `feTurbulence` as a data URI).

### 6.3 Material Drawing Specification (Zero Images)

| Material | Implementation |
|---|---|
| Table | Oval `border-radius:50%/50%`, inner `radial-gradient` felt + outer `conic-gradient` wood-grain rail + gold double rule (`::before/::after`) + laurel branch SVG watermark in the center |
| Cards | `div` + rank/suit in the corners, large suit in the center. Back uses `repeating-linear-gradient` diamond pattern + gold frame. Shadow is `--sh-2`. Size 72×100 (PC)/56×78 (mobile) |
| Suit symbols | Unicode ♠♥♦♣ outlined with `text-shadow`. Colors are `--suit-*` |
| Chips | `border-radius:50%` + `repeating-conic-gradient` 8-part white edge + inner `radial-gradient` + denomination in the center. Denomination colors: 10=green / 50=blue / 100=black / 500=purple / 1000=gold |
| Chip stacks | Stack same-color chips at `translateY(-3px)` intervals, with a sideways shadow for thickness |
| Buttons | 1px gold highlight at the top edge, `translateY(1px)` + shadow reduction on press. Only the primary button (raise) has a `--gold-line` border |
| Decorative rules | Double thin rules + 8px gold ornament in the corners (SVG path as `background-image`) |
| **Clerk robots** | See **3.3.1** for structure and materials. Head and torso use metal gradients + inner shadow, eyes glow in `--eye-*` on the `--glass` surface, bow tie is 2 `clip-path` trapezoids, nameplate is a gold-rimmed oval |
| Robot shadows | Elliptical shadow with `radial-gradient` on the table surface. Breathe `scale(1↔.94)` and `opacity(.5↔.35)` in sync with the floating animation |
| Victory presentation | Scatter 20 gold particles with CSS keyframes + 3D card flips + light rays (`linear-gradient` masked) |

### 6.4 Animation List

| ID | Content | Duration | Easing |
|---|---|---|---|
| A1 | Shuffle → deal (cards arc from the table center to the seats) | 260ms each, second card delayed 120ms | `cubic-bezier(.2,.8,.2,1)` |
| A2 | Board card open (back→front 3D flip) | 320ms/card, 100ms delay | `ease-out` |
| A3 | Chip commit (seat→pot) | 380ms | `cubic-bezier(.4,0,.2,1)` |
| A4 | Pot collection (pot→winner's seat, cards enlarged + gold particles) | 700ms | `ease-in-out` |
| A5 | Showdown flip | 320ms | `ease-out` |
| A6 | Hint bar slide-in | 200ms | `ease-out` |
| A7 | Amount roll (numbers spinning) | 400ms | `ease-out` |
| A8 | Turn highlight (your seat's gold rim breathes) | 1.6s loop | `ease-in-out` |
| A9 | Robot float (2px up/down + shadow breathing. Blink randomly every 4–7 seconds) | 3.2s loop | `ease-in-out` |
| A10 | Robot emotion switch (eye shape morph + antenna angle + body tilt) | 260ms | `cubic-bezier(.3,1.4,.4,1)` |
| A11 | Robot thinking (scan line traverses the visor once, eyes narrowed) | According to computation time | `linear` |
| A12 | Guide cut-out hole slides/enlarges to the next target | 320ms | `cubic-bezier(.2,.8,.2,1)` |
| A13 | Pointing finger 👆 taps the target | 0.9s loop | `ease-in-out` |
| A14 | Gold pulse ring (spreads from the target's perimeter) | 1.2s loop | `ease-out` |
| A15 | Quiz correct (dot lights gold + cards bounce) / incorrect (horizontal shake + red border) | 320ms / 400ms | `cubic-bezier(.3,1.5,.4,1)` |
| A16 | Graduation presentation (3 robots bow → gold particles → badge engraved) | 2.4s | `ease-in-out` |

- `prefers-reduced-motion: reduce` → all animations become an 80ms fade only.
- Input is locked during animation (but if it will exceed 1.2s, show a skip button).

### 6.5 Sound (WebAudio Synthesis, No Files)
Chip clack (short noise + high band), card slide (band noise), victory (3-chord arpeggio), defeat (2-note minor), button (very short click). ON by default, `M` mutes, volume in settings.

### 6.6 Accessibility
- Body text 16px or larger, amounts 18px or larger. Contrast ratio 4.5:1 or higher for all text (gold is only for outlines, not body text).
- Don't rely on color alone: suits are distinguished by shape too; states include icons + text.
- Focus ring is 2px gold + outer 2px dark (double for visibility).
- `aria-label` on all buttons, turn changes announced with `aria-live="polite"`.
- Robots use `role="img"` + `aria-label="Manager Brandy, thinking"`. Emotional **expression through shape is decoration**, so always output the same content in log text too.
- Guide overlay uses `aria-live="polite"` to read the instruction telop. Make everything except the cut-out target `inert` to truly close interaction (don't just hide visually while still operable).
- Settings: font size 100/125/150%, animation intensity (standard/reduced/off), hints always shown, thousands separator for amounts.

---

## 7. Implementation Design

### 7.1 Structure Within the Single HTML

```html
<!doctype html><html lang="ja"><head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Golden Felt ポーカー道場</title>
  <style>/* tokens / base / table / card / chip / robot / panel / buttons / guide / quiz / anim / responsive / a11y */</style>
</head><body>
  <svg id="defs" hidden>…月桂枝・金飾り・チップ紋・ロボットの部品symbol…</svg>
  <div id="app">
    <header id="hud">…</header>
    <main id="stage">…<section id="table">…<div class="seat cpu"><div class="robot" data-model="brandy">…</div></div>…</section><aside id="panel">…</aside>…</main>
    <div id="hintbar">…</div><div id="actions">…</div><div id="log">…</div>
    <div id="drawer">…用語辞書/役レファレンス…</div>
    <div id="guide">…暗幕+抜き出し穴+指差し+指示テロップ…</div>
    <div id="overlay">…タイトル/STEPクリア/結果/卒業クイズ/モーダル…</div>
  </div>
  <script>/* 下記モジュールを1本のIIFE内に namespace として並べる(type="module" にしない: 11章 Q4) */</script>
</body></html>
```

**JS module structure (namespaces within one file)**

| Namespace | Responsibility | Approx. lines |
|---|---|---|
| `Rng` | Random numbers (seedable, test reproducible) | 30 |
| `Cards` | Card type, deck, shuffle, notation | 80 |
| `Eval` | 5/7-card hand evaluation, score comparison, card decomposition, **`outs(hand,board)` (exact outs count and 4/2 rule probability by brute-forcing remaining cards), `percentile(best5)` (strength 0–100), `equityAllIn()` (win rate), `probTable()` (generate hand list probabilities by full enumeration)** | 220 |
| `Poker` | State machine, betting rounds, pot/side pots, progression | 320 |
| `AI` | Strength estimation, Monte Carlo, robot personality, difficulty | 220 |
| `Robot` | **Robot drawing generation, emotion state queue, appearance switching for 3 robots** | 200 |
| `Hint` | Recommended action generation + reason text. **Strength, win rate, and outs are supplied from one `Eval` function so values don't drift between display locations** | 130 |
| `Review` | **Post-hand action grading**. On each turn, compare `AI`/`Hint` recommendations with actual actions and accumulate; after a match, format up to 3 bad plays + 1 good play | 90 |
| `Guide` | **Click guidance mechanism (dim overlay, cut-out hole, pointing, step progression)**, glossary data, hand data | 520 (mostly data) |
| `Tutorial` | Scenario definitions for STEPs/3 trial match scenes, **2 courses (`COURSES = {full, short}`)**, scene settings, progress restore | 240 |
| `Quiz` | **Graduation quiz question pool, asking, scoring, re-serving the same question → transfer question, review (spaced repetition)** | 250 (mostly data) |
| `View` | DOM generation/update, FLIP animation, card/chip drawing | 380 |
| `Audio` | WebAudio synthesis | 90 |
| `Store` | localStorage I/O, migration | 60 |
| `SelfTest` | Built-in tests (`?selftest`) | 200 |

Total **about 3,050 lines** (JS) + CSS about 1,100 lines + HTML about 180 lines.

### 7.2 Data Model

```js
// 札: rank 2..14 (14=A), suit 0♠1♥2♦3♣
const card = { r: 14, s: 0 };            // 表記は "AS" 等の文字列化も可
const deck = [card, ...];                 // 52枚

const player = {
  id: 'you' | 'cpu1', name: 'あなた', seat: 0, isCPU: false,
  stack: 1500, bet: 0, committed: 0,      // bet=このストリートの投入, committed=ハンド累計
  hole: [card, card], folded: false, allIn: false,
  robot: null | 'mint' | 'brandy' | 'victor',   // CPUのみ。外見と性格のキー
  mood: 'idle'|'thinking'|'happy'|'bluff'|'sad'|'shocked', // 演出状態
};

const state = {
  phase: 'idle'|'deal'|'preflop'|'flop'|'turn'|'river'|'showdown'|'payout'|'matchOver',
  deck, board: [card], players: [player, player],
  pot: 0, toCall: 0, actor: 'you',        // 行動者
  button: 0, sb: 50, bb: 100, handNo: 1,
  lastAggressor: null, minRaise: 100,
  log: [{ t, text, glossaryIds: [] }],
  mode: { kind:'guide'|'trial'|'free', step:'s3-07', scene:'entry'|'crowd'|'vip',
          difficulty:'easy'|'normal'|'hard', hints:true },
  guide: { active:true, stepIndex:6, done:['s3-01','s3-02'], skipped:[] },
  quiz:  { stage:'none'|'running'|'graduated', asked:[qid], correct:[qid],
           wrongCounts:{qid:n}, order:[qid], startedAt:ts },
};
```

### 7.3 Hand Evaluator `Eval`

**Policy: brute-force all 7C5 = 21 combinations** to choose the strongest 5 cards. Prioritize **verifiability of correctness** over speed. Cost estimate is about 0.05ms per evaluation (benchmarked in M1; if 600 rollouts exceed 16ms, add early-exit optimization for 5-card evaluation).

```
score5(cards) -> 整数
  1. rank を降順ソート、suit でグループ化
  2. category 決定: 8=ストレートフラッシュ 7=フォーカード 6=フルハウス 5=フラッシュ
     4=ストレート 3=スリーカード 2=ツーペア 1=ワンペア 0=ハイカード
     ※ロイヤルフラッシュは専用の9を作らない。Aハイのストレートフラッシュとして
       category 8 + タイブレーク先頭14 になり、自然に全手の最上位になる
  3. タイブレーク値を5つ並べる(例: ツーペアなら [高ペア, 低ペア, キッカー, 0, 0])
  4. score = category*16^5 + t1*16^4 + t2*16^3 + t3*16^2 + t4*16 + t5
     (単調比較できる整数。値が大きいほど強い)
best7(cards7) -> { score, category, name, best5: [card], tiebreak: [..] }
```

- Straight detection handles the A-low order separately (treat `[14,5,4,3,2]` as a 5-high straight).
- Same score means a complete tie = split pot (no suit comparison).
- Returning `best5` lets the showdown explanation actually draw "these 5 cards decide it".
- **`category` has 9 values 0–8**. Royal flush does not create a new category 9; it is treated as **8 (A-high straight flush, tiebreak first 14)**. The guide display's "10 hands, ranks 1–10" is converted by the display layer from `category` + tiebreak (3.6). `category === 9` never occurs.
- **The hand list probabilities are generated by `Eval.probTable()` enumerating all C(52,5)=2,598,960 combinations** and displayed. Do not put handwritten probabilities in code. `?selftest` verifies "sum of all categories = 2,598,960".
- **`Eval.outs(hand, board)`**: Brute-force each of the remaining 52−7 cards one at a time and count cards that improve `best7`'s category or tiebreak. **Exact values, not table lookup or estimation**. Even if flush, straight, and overcards overlap, they are not double-counted (it's the "number of cards" that improve, so deduplication is inherent). The 4/2 rule probability display derives `2× outs` / `4× outs` from this count.
- **`Eval.percentile(best5)`**: Strength 0–100. "What percentile the current 5 cards are against a random 7-card hand". **Different from win rate (`equityAllIn`)**; strength is the current hand's position, win rate is the final win percentage including the future value of draws. Mixing these two makes it impossible to explain a beginner's "I'm strong now but I can't win".

### 7.4 Pot and Side Pots

```
allInLevels = 各プレイヤーの committed を昇順で重複除去
for level in allInLevels:
    amount = (level - prevLevel) * (その区間に払った人数)
    eligible = committed >= level かつ 非フォールド のプレイヤー
    pots.push({ amount, eligible })
```
- Folded players' payments "participate in that segment's funds but are not eligible to receive" = naturally absorbed by the formula above.
- Payout goes to the highest score among eligible players for each pot. If multiple tie, split; odd chips go to the left of the button.
- If everyone is all-in and folds cascade, verify in self-test that total pot = sum of all `committed`.

### 7.5 State Machine

```
idle → deal(ブラインド) → preflop → [フォールド勝者あり → payout]
                                   → flop → turn → river → showdown → payout
payout → (マッチ終了判定) → deal | matchOver
```
- End condition for each street: "all survivors have contributed the same amount" and "action has closed twice in a row (check/call)".
- All-in players skip action. If only 1 player remains, payout immediately.
- **Re-closing the betting ring** (requiring a call after a raise) is managed by `lastAggressor` and `actedSinceLastAggression`. This is a bug magnet, so put a dedicated case in self-test.
- Progression is separated into the pure function `step()` + presentation queue (`View.enqueue`). Presentation does not modify state.

### 7.6 AI Implementation

```js
estimateEquity(self, board, phase, rolls) {
  // プリフロップ: 表引き。フロップ以降: 残り札から相手手札をrolls枚サンプルし
  // Eval.best7 で勝ち/引き分けを数える。board が5枚未満なら必要な枚数まで補完。
}
decide(state, me) {
  const eq = estimateEquity(...);
  const potOdds = toCall / (pot + toCall);
  const ev = { fold: 0, call: eq*pot - toCall, raise: ... };
  return argmax(ev + robotBias + noise(difficulty));
}
```
- Opponent fold rate is estimated from "robot personality + action history so far (last N hands)".
- Computation is split over 2 frames in a `requestIdleCallback`-like way. While thinking, `Robot.setState('thinking')` (scan line runs across the visor) + "Thinking…".
- Raise sizes are chosen by personality from `{minimum, 1/3 pot, 1/2 pot, pot, all-in}`, rounding odd amounts to 10.
- When bluffing, always emit `Robot.setState('bluff')`. **Eye wobble becomes reading material** — that's the aim of this game.

### 7.7 Persistence

```js
{ v:2,
  progress:{ step:'trial-2', stepDone:['s1','s2','s3','s4'], trialDone:['entry'],
             course:'full', graduated:false, badges:[] },
  quiz:{ best:0, wrongCounts:{ 'q-13':2 }, missed:['q-04','q-13'],
         lastSeen:{ 'q-13':'2026-12-02', 'q-04':'2026-11-28' },
         lastScore:{ score:7, ms:312000 } },
  settings:{ sound:true, volume:.6, hints:true, motion:'std', fontScale:1,
             difficulty:'normal', robot:'brandy' },
  stats:{ hands:134, wins:61, bestHand:'フルハウス', biggestPot:1240 } }
```
- On load, check `v` and migrate; on parse failure, start with initial values (no crash).
- `progress.step` is used for resuming the guide mid-way (resume from STEP 3, 4/12). `progress.course` is `'full' | 'short'`.
- The post-graduation "Review quiz" presents **questions with `wrongCounts` + their transfer questions** in **oldest `lastSeen` order** (spaced repetition). Don't build review from `missed` (questions missed in the last round) alone.

### 7.8 Constants Table (Balance Baseline)

| Constant | Value |
|---|---|
| Starting chips (guide/trial matches) | 1,500 each (reset every time) |
| Blinds (Trial Matches 1–3) | 50/100, 100/200, 200/400 |
| Starting chips (free) | 1,000 / 2,000 / 5,000 |
| Minimum raise | BB equivalent |
| Presets | Min / 1/3 pot / 1/2 / pot / all-in |
| CPU thinking | 600–2,200ms (inversely correlated with difficulty) |
| Rollouts | 60 / 200 / 600 |
| Hint update | At turn start + at board update |
| Trial match hand count | 3 hands each (staged deals with fixed seed). Trial Match 2 up to +1 hand for a raise opportunity |
| Graduation quiz | Full=10 asked / short=5 / pool 30 / pass=all asked correct / 2 wrong → 2 choices |
| Transfer question | 1 per question with a wrong-answer history (different data with the same `cat`) |
| Courses | `full` (about 37 min) / `short` (about 15 min), default full |
| Outs display | Recalculated on each board update. Turn=2×outs%, river=4×outs% (rounded to integer) |
| Post-hand grading | Bad plays up to 3 + 1 good play. Hands with EV difference under 5 chips are excluded (noise) |
| Win-rate dots | 10 (1 dot = 10%) |

---

## 8. Test Design

### 8.1 Built-in Self-Test (`poker.html?selftest`)
After all screens start, render pass/fail to `#selftest-result`. The purpose is to **verify just by opening in a browser** even without CI.

| # | Target | Case |
|---|---|---|
| T1 | `Eval` hand evaluation | Each of the 10 hands + royal/straight flush distinction + A-low straight + A-high straight (at least 20 cases, expected category/score written directly) |
| T2 | `Eval` tie-break | Kicker showdown for one pair vs one pair, 3rd kicker for two pair, 5th card comparison for flush, complete tie |
| T3 | `best7` | Hand completed on the board / completed in the hole cards / uses both / best 5 selection is correct |
| T4 | Side pots | 2-player all-in equal / differing / mixed folds / 3-player assumption. Verify Σpot = Σcommitted |
| T5 | Betting rounds | Re-action required after a raise, street ends with check→check, skip when all-in, odd raise |
| T6 | Action order | Heads-up preflop = button first, flop onward = BB first |
| T7 | Payout | Full transfer to the winner, odd split chips, immediate end when the winner is decided by fold |
| T8 | AI | Never proposes an illegal amount (always legal), never exceeds all-in, reproducible with a fixed seed |
| T9 | Glossary | Every `GLOSSARY` term has `body`; all technical terms in body text are registered in the dictionary (0 unregistered links) |
| T10 | Progression | Auto-complete 1 match with a fixed seed (player always takes the recommended action), no exceptions, chip total invariant |
| T11 | **Quiz data** | All 30 questions have `choices.length===3`, `answer` in range 0..2, `whyWrong` with 2 items, and for questions with `cards`, `Eval.best7`'s hand name matches `choices[answer]`. **Both course distributions** are satisfied (10 questions = hand rankings 2/strength 2/terminology 1/flow 2/calculation 2/judgment 1; 5 = hand rankings 1/strength 1/terminology 1/calculation 1/judgment 1). **For every question with wrong-answer history, at least 1 transfer question with `transferOf` exists**. `Eval.probTable()` total matches C(52,5)=2,598,960 and does not drift from the hand list display values |
| T12 | **Guide steps** | Every step's `target` selector exists in the real DOM, invariants don't break with the `after` specification, the dependency graph has no cycles/unreachable/dead ends, all STEPs can be skipped. **The scenario sequences of both courses (`full`/`short`) reach the end** |
| T13 | **Robots** | All 3 can transition to every emotion state (apply `Robot.setState` in order across 6 states with no exception), the state queue appears before the presentation queue, switching `data-model` doesn't change DOM structure |
| T14 | **Graduation judgment and re-asking order** | 9 correct + 1 wrong does not graduate; all correct sets `graduated:true`. **Immediately after a wrong answer, the same question is re-served as-is** (progress dots don't advance), **only after answering that same question correctly is it marked correct**; a wrong-history question marked correct gets **one transfer question immediately before all questions are correct**; a wrong transfer question returns to the original question; the same question is not asked **consecutively**; 2 wrong answers reduce the choices to 2 |
| T15 | **Outs calculation `Eval.outs`** | Flush draw=9, gutshot=**4**, open-ended=8, 2 overcards=6, **flush+open-ended overlap=15** (**no double counting**), made hand=0, 5-card board=0. The 2×/4× probability display derived from `outs` is rounded to integers. *A gutshot is 4 cards (1 rank × 4 suits). 15 is flush 9 + open-ended 8 minus 2 overlapping cards |
| T16 | **Post-hand grading `Review`** | Hands matching the recommendation aren't bad plays, EV differences under 5 chips are excluded, **at most 3 bad plays**, at least 1 good play, not all plays demanded (even with 4+ bad plays, cut at 3), the display doesn't break when the count is 0 |

**Invariants (asserted every time in all tests)**: `Σ(stack + committed) == starting total`, `deck + board + holes == 52 cards`.

### 8.2 Manual Checklist (Acceptance)
- [ ] **Hand the screen to a beginner: they can get through STEP 1 with clicks alone without reading explanations** (must work without spoken instructions)
- [ ] During the guide, buttons other than the specified one are **truly not pressable** (not just visually, but interaction is closed)
- [ ] Closing the guide mid-STEP 3 and resuming starts from the same step
- [ ] Complete trial matches for 3 scenes, each showing a start objective and an end reflection
- [ ] **In the graduation quiz, even 1 wrong answer means no graduation; it proceeds in the order explanation → re-serve the same question → correct → transfer question**. All correct shows the graduation presentation
- [ ] The same question does not appear consecutively in the quiz. Questions with 2 wrong answers have 2 choices
- [ ] **Complete the short course (about 15 min) from start to finish, with the graduation condition being 5/5 correct**
- [ ] **The outs count and turn/river probabilities keep showing next to the board, and a flush draw shows 9 / about 18% / about 36%**
- [ ] **After a match, post-hand grading shows "up to 3 bad plays + 1 good play"** (not all). Hands with small EV differences don't appear
- [ ] The 3 robots' appearances are distinguishable at a glance, and eye shapes change for thinking/victory/defeat/bluff
- [ ] Tap 5 gold-underlined spots on screen and all show explanations
- [ ] At 360px width, buttons are easy to press and the table isn't cut off. **Robots are also readable at 92px (Brandy standard. Mint 78 / Victor 96), with eyes and antennae legible**. The CPU seat's horizontal layout (plate + robot = about 236px) fits in the 360px table. **The header wraps and the `📖 Terms` button doesn't go off-screen** (because guide STEP 3 points there)
- [ ] Complete 1 hand and answer 10 quiz questions using only the keyboard
- [ ] Presentation is shortened under `prefers-reduced-motion` (pointing becomes blinking)
- [ ] In 100 hands of auto-play, chip total always matches and memory doesn't grow

---

## 9. Milestones

| # | Deliverable | Contents | Estimate |
|---|---|---|---|
| M1 | Playable core | `Cards`/`Eval`/`Poker` + T1–T7 pass + playable with plain DOM. **`Eval.outs` / `percentile` / `probTable` (full enumeration) and T15 are locked in here** | 1.8 days |
| M2 | Visuals | Tokens, table/cards/chips, A1–A8, responsive | 1.5 days |
| M3 | AI + robots | `AI`/`Hint`, difficulty, **`Robot` drawing and emotion states (3 robots)**, T8/T13 | 1.5 days |
| M4a | **Guide mechanism** | Dim overlay + cut-out hole + pointing + instruction telop, step progression, input restriction (`inert`), mid-way resume, T12 | 1.5 days |
| M4b | Teaching content | Glossary 40 terms, hand data, **STEP 1–4 scenarios, 3 trial match scenes (staged deals), 2 courses (`COURSES`)** | 1.7 days |
| M4c | **Graduation quiz** | Question pool 30, asking/scoring, **re-serve same question → transfer question**, choice reduction, quiz screen, graduation presentation, T11/T14 | 1.2 days |
| M5 | Polish | Sound, settings, saving, result screen, **outs/win-rate dot display, `Review` post-hand grading (T16)**, T10, manual checks, tuning | 1.3 days |

Total **about 10.5 person-days** (previous about 9.5 → outs calculation and full enumeration of probability table +0.3, 2 courses +0.2, transfer questions and re-asking order +0.2, post-hand grading and dot display +0.3). **The tutorial is the main body** in the estimate allocation (M4 series about 40%). If M1 is broken, everything after has to be redone, so **always pass selftest at the end of M1** (gate). M4a can't verify cut-out positions until the M2 screen is settled, so don't start before M2 is complete.

---

## 10. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Bug in re-closing the betting ring | Cannot progress / chips lost | Make state machine pure functions, assert invariants in T5/T10, separate presentation and state |
| Side pot boundaries | Wrong payout | Consolidate into one layer-decomposition algorithm, run Σ verification every time |
| Guide text bloats and makes the look heavy | Luxury damaged | Consolidate data at the end, lazy-render the drawer, body text max 4 sentences per term |
| AI too strong and beginners quit | Churn | Create easiness with "variance", chip restore in Dojo. Design so you can progress even if you lose |
| Monte Carlo stuttering | Stutters on low-spec machines | Rollout cap + 2-frame split + integer comparison in `Eval` for speed |
| Editability of single HTML | Development efficiency | Clearly split CSS/JS with section comments, fix module responsibilities in 7.1 |
| Environment where module doesn't work on `file://` | Can't start | Consider fallback on startup failure (plain script). *Review decision Q4 |
| Card readability fails on small screens | Misreading | 3-step card sizes + tap to enlarge |
| **Guide cut-out hole drifts from the target** (resize, scroll, layout change) | Guidance breaks, beginner gets stuck | Re-measure with `ResizeObserver` + `scroll` + `transitionend`. If the target disappears, don't auto-advance; show "Continue". T12 guarantees existence of all `target`s |
| **Guide step design breaks** (dead ends, unpressable instructions) | Can't clear | Make steps declarative data, mechanically verify unreachable/cycles/skippability in T12. Provide skip for all STEPs |
| **Writing and quality of 30 quiz questions** | Padding questions reduce learning effectiveness | Fix the baseline 10 questions first (4.2). Remaining 20 are template expansions of the same categories. T11 mechanically verifies "exactly one correct answer" and "card diagram matches hand name" |
| **All-correct condition traps beginners** | Churn | No limit on repetitions (no penalty for failing). 2 wrong answers reduce choices to 2, provide thicker explanations, and prepare a post-graduation "Review quiz" with `wrongCounts` questions + transfer questions |
| **Always-on robot animation causes stutter** | Operation feels bad on low-spec | Only `transform`/`opacity`, one shadow, `content-visibility:auto`, stop when seat is off-screen, stop float and blink under `prefers-reduced-motion` |
| **Wrong outs calculation makes all advice a lie** (4/2 rule and display depend on outs count) | Teaches wrong probabilities, fails as teaching material | `Eval.outs` brute-forces remaining cards without table lookup. **T15 directly verifies known draws (flush 9 / gutshot 8 / OE 8 / overcards 6 / overlap 15)**. Display always derives from `outs`; never write percentages directly |
| **Post-hand grading too harsh discourages beginners** | Churn before graduation | **At most 3 bad plays** + **always 1 good play**. Say "about −40 chips" with just the amount, not a definitive "bad play". Don't grade everything. If count is 0, don't show |
| **2 courses doubles the test matrix** | Verification gaps | Courses are only scenario ID array data; create no code branches. T12 mechanically verifies **both courses reach the end**. Short stays a "subset of full"; no unique STEPs |
| **Two numbers, strength and win rate, confuse beginners more** | Concept confusion | Fix definitions (strength = percentile of the current hand, win rate = all-in equity), write meaning in parentheses in labels. Both come from the same `Eval` function so values don't drift between locations |

---

## 11. Review Points / Open Questions (Decisions Needed)

Things to decide before implementation. If it's OK to proceed with the default proposals, "all defaults" will finalize.

| # | Topic | Options | Recommendation |
|---|---|---|---|
| Q1 | Variant | (a) Texas Hold'em only (b) Include 5-card draw (c) Add Omaha | **(a)**. Learning flow stays single-track and hand explanations aren't duplicated |
| Q2 | Seat count | (a) 1vs1 only (b) 3-player table from v1 | **(a)**. Beginners drown in too much information. Seats are already arrayed and extensible |
| Q3 | Progression shape | (a) STEP 1–4 + 3 trial matches + graduation quiz (b) Single-elimination tournament | **(a)**. For learning, "progress even if you lose" is correct |
| Q4 | Startup method | (a) `<script type="module">` (b) plain `<script>` | **(b)** is the safer side (no CORS warning on `file://`). However, namespaces are maintained by hand |
| Q5 | Initial hint state | (a) Always ON (b) ON only during tutorial, OFF after | **(a)**. Make it possible to turn off in settings |
| Q6 | Always show strength meter | (a) ON (b) Automatic by difficulty | **(a)**, but can be turned OFF in "advanced mode" |
| Q7 | Sound effects | (a) Include with WebAudio synthesis (b) Omit | **(a)**. No files needed and perceived luxury increases greatly |
| Q8 | Tutorial volume | (a) STEP4 + 3 trial matches + 10 quiz questions (about 37 min) (b) Shortened version (STEP2 + 1 trial match + 5 quiz questions, about 15 min) | **Resolved: put both in v1.** (a) default, (b) selectable from the title as "Short course" (3.4.1). Courses are only scenario array data; no code branches |
| Q9 | Glossary volume | About 40 terms / about 80 terms | **40 terms**. First thicken frequent ones. 80 terms in v1.1 |
| Q10 | Name / worldview | "Golden Felt Poker Dojo" / members-only club style + **3 clerk robots** | As is. Opponents are CSS/SVG robots (Mint MR-01 / Brandy BD-22 / Victor VC-77). Don't draw human characters |
| Q11 | Hand comparison demo | (a) Include in v1 (b) v1.1 | **(a)**. The only feature that properly explains "how you lose with the same hand", where beginners get stuck most. Effort is mostly covered by existing `Eval` output |
| Q12 | External fonts | (a) Fully offline (system fonts only) (b) Allow Google Fonts (fall back if it fails) | Default **(a)**. However, the Latin heading font Playfair Display won't be available, so on Windows it becomes Georgia + Yu Mincho. That is exactly how the mockup looks. To raise luxury one notch, allow (b) (requires internet connection) |
| Q13 | **Strictness of graduation condition** | (a) Infinite repetition until all asked questions are correct (b) Graduate at 70%+ and move wrong questions to review | **(a)** as specified (10 means 10; short 5 means 5). Always attach rescue measures "2 wrong answers → 2 choices" and "thicker explanations". If changing to (b), replace 3.4.4 and T14 |
| Q14 | **Quiz question pool** | (a) Write 30 questions in v1 (b) Baseline 10 only, remaining 20 in v1.1 | **(a)** recommended. Because the design avoids repeating the same question in repeated asking, with only 10 questions the 2nd round will always repeat. Effort about 0.5 days |
| Q15 | **Strength of guide input restriction** | (a) Completely prevent pressing anything but the specified element (`inert`) (b) Allow pressing anything but show instructions | **(a)**. Only (a) guarantees "advance with clicks alone". (b) lets beginners get lost from misoperation |
| Q16 | **Post-hand grading count and tone** | (a) 3 bad plays + 1 good play, amounts only (b) List all plays (c) 3 bad plays only | **(a)**. (b) is too much information and won't be read, leaving beginners only with "I'm bad". (c) is discouraging in matches with zero good plays, so **always include 1 good play**. If you want to change the count, change only the constants in 3.5 and T16 |
| Q17 | **The two numbers strength and win rate** | (a) Show both (state definitions separately) (b) Win rate only (c) Strength only | **(a)**. Showing "am I strong now" and "will I win in the end" separately is itself teaching material. However, **taking from the same function** is mandatory (3.5 / 7.3) |

### Weaknesses Found in Self-Review (Fix Before Implementation)
1. **Trial match clear condition "win at least once" depends on luck** → Resolved (3.4.3 is "complete 3 hands, win/loss irrelevant"; only the graduation quiz requires winning).
2. **Hand ranking quiz alone doesn't develop "a feel for hand strength when betting"** → Resolved. Always **live-display** outs count and 4/2 rule (exact values from `Eval.outs`), and make STEP 4 and quiz "Calculation" read the on-screen values (3.5 / 7.3). Have them read measurements, not memorized facts.
3. **The strength meter's "estimated win rate" is an estimate with unknown opponent hole cards**, and beginners may misunderstand "I lost despite 61%" → Resolved. Fix the win-rate definition as "all-in equity against a random hand" and write that on the label too. **Show counts not just numbers, but 10 dots** ("6 out of 10") so the existence of losing runs becomes visible. The one-liner when losing is also fixed (3.5 / 7.3).
4. **Allowing 3-player tables in the design makes the UI halfway generic and lowers luxury** → v1 fixes 2 seats and optimizes drawing; discard generalization to v1.1 (= consistent with Q2 recommendation).
5. **The quality of guide text is the value of this game itself**, yet if left to the latter half of implementation it gets rough → Guide text and quiz are data, so UI dependence is thin. Start writing M4b/M4c data in parallel with M2.
6. **STEP 3's demo tends to end with "just watching"** → Click guidance forces "pressing yourself", so it's structurally resolved. However, the risk of **pressing without understanding** remains, so always show a one-line summary at the end of each STEP before moving on.
7. **Graduating while misunderstanding hand strength comparison means the reason for win/loss can't be understood** → Add a comparison demo to the hand reference that "lines up 2 hands and shows the winner and deciding point" (Q11). The 2 "strength comparison" graduation quiz questions test this.
8. **EV-based recommendations almost never choose bluffs**, so players may feel "following recommendations means you can't attack" → State that recommendations are a safe strategy, and explicitly teach in STEP 4 and Trial Match 3 (VIP Table) that "the CPU bluffs".
9. **The flow after chips reach 0 is undefined** → The bankruptcy screen offers 3 choices: "Retry the same STEP / Lower difficulty / Go to free play", always providing an exit forward (already reflected in 3.1).
10. **Click guidance "doesn't think", so suddenly choosing by yourself after graduation can break** → Remove the dim overlay across 3 trial matches to let them judge gradually, keeping the hint bar (3.4.3). After graduation, hints remain ON by default (Q5).
11. **If robot emotional expression becomes an "extra", it's meaningless** → Sync `thinking` with actual computation time, and always emit `bluff` on bluff actions (T13 guarantees order). Keep the design promise: eyes = information.
12. **Graduation quiz might be "passed by luck"** → Resolved. Re-asking was unified into 2 stages: "**re-serve the same question → transfer question after correct**", so there is structurally no path to graduate without solving the concept you got wrong. Luck can only carry the first round (T14 verifies order).
13. **Proportions were taught before chips moved** → Resolved. Swapped the flow: experience "pay/don't pay" in Trial Match 1, then back it with numbers in STEP 4 (3.4.1).
14. **If "use a raise" is a condition in Trial Match 2, continuing to pass makes progression impossible** → Resolved. Clear condition is completion only; raise opportunities are guaranteed by adding staged deals; judgment isn't forced (3.4.3).
15. **Hand list probabilities were handwritten** (writing "includes royal" on a separate royal row while the total didn't reach 100%) → Resolved. Replaced with full enumeration generation by `Eval.probTable()`, and state the measured values for this spec (total 100.000%) as provisional (3.6 / 7.3 / T11).
16. **"Display ranks 1–10" and evaluator category disagreed** (the evaluator doesn't create royal, yet the table listed it as strength 9) → Resolved. Separated the table into 2 columns: **display rank** and **internal category (0–8)** (3.6 / 7.3).
17. **Guide/trial/free retry handling was only one sentence, ambiguous at implementation** → Separated into 3 levels and stated explicitly (3.5).
18. **Recommended actions weren't calculated when hints display OFF, making auto-play behavior unclear** → State that recommendations are always calculated (3.2).
19. **Heads-up odd chip destination was written as 3-player table behavior** → Explicitly state `oddChipTo = 1 - button` (3.1).

