# CognateSync Implementation Report for a Poker Game

> English translation of the Japanese original: [poker_cognatesync_report.md](poker_cognatesync_report.md).

- **Date**: 2026-12-20
- **Purpose**: Based on the design documents in `docs/m3/specs/poker/` (Poker Dojo), create a detailed specification for CognateSync and implement a playable poker game in English (L1) and Japanese (L3) from that specification
- **Result**: Completed from specification creation → L1 implementation → audit → Japanese mirror → V0–V8 verification → L3 package → English/Japanese Playwright E2E (all passed)

## 1. Specification

- `docs/m3/specs/realistic/poker.md` (155 lines, Japanese)
- References: `docs/m3/specs/poker/poker-design.md` (990 lines), `poker-implementation-guide.md` (531 lines), `style-mockup.html` (1,047 lines)
- Scope: heads-up Texas Hold'em; blinds (SB 50 / BB 100, button alternates each hand); check/call/bet/raise/fold/all-in; minimum raise and all-in exception; evaluation of the best 5 of 7 cards (10 hand ranks, wheel, tie-breaks, royal flush as an A-high straight flush); showdown; split pot on ties (odd chip to the BB); refund of excess when all-in; CPU Monte Carlo win-rate estimation and 3 difficulty levels; hints (win rate and recommended action); rules screen with hand rankings; SQLite persistence; `/api/state`; `data-testid`
- Non-goals: tutorial, graduation quiz, glossary, presentation of 3 robots, audio, animations, tables of 3 or more players, Omaha, online multiplayer, rankings
- The message list defines 19 messages in 「」 (registered as `spec.message.m001`–`m019` by the `spec` command)

## 2. Implementation (L1: English version)

Structure of `realistic_apps/realistic-poker/`:

| File | Contents |
|---|---|
| `app/__init__.py` | 918 lines. Hand evaluator, game state machine, betting, CPU AI, hints, SQLite, routes, JSON API |
| `app/templates/index.html` | 149 lines. Game screen (server-rendered, inline CSS, full `data-testid` coverage) |
| `app/templates/rules.html` | 42 lines. List of the 10 hand ranks and betting rules |
| `tests/test_app.py` | 968 lines, 29 tests. Evaluator, state transitions, AI, hints, API, persistence |
| `extra_messages.yaml` | 95 keys (labels, buttons, CPU logs, hand names, rules text) |
| `extra_ja.yaml` | 30 keys (reviewed Japanese translations; see 4 below) |

- Reference stack: Python 3.12 + Flask 3 + Jinja2 3 + SQLite (standard library only, no external dependencies)
- CPU AI: decides using only its own hole cards and public information. Monte Carlo win rate sampling the opponent's hand and missing board cards from undealt cards (easy 60 / normal 150 / hard 300 iterations). Chooses actions based on pot odds and difficulty-specific thresholds, noise, and bluff rate
- Hints: recommends check/call/fold/bet/raise from the player's win rate (150 iterations) and pot odds
- Persistence: `games` table (id=1, state JSON). The same game resumes after a restart

## 3. CognateSync pipeline results

- Run with `experiments/realistic_run.py --case-ids realistic-poker`
- `spec`: **118 blocks / 19 messages / 95 additional messages**
- `audit`: violations 0 / unsupported 0
- `mirror`: Japanese mirror generated (translation of comments, docstrings, and messages)
- `verify`: **all V0–V8 passed**
- `package`: L3 (Japanese deployment) generated, V7 and V8 passed
- Result: `docs/m3/results_realistic/realistic-poker.json`
  - `l1_valid=true`, `final_completion=true`, V0–V8 in `checks` are all true, `l1_audit={violations:0, unsupported:0}`

## 4. Translation review (Japanese quality)

Because machine translation by PLaMo produced mistranslations of poker terms, reviewed Japanese translations were added as an approved catalog (`extra_ja.yaml`). `experiments/realistic_run.py` was extended to merge entries from `extra_ja.yaml` into `.cognatesync/messages/ja.yaml` with `status: approved` before mirroring (mirror prioritizes approved catalogs).

Correction examples:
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

Also fixed the error in the English `rules.hand_10_desc` ("No pair or better").

## 5. E2E tests (English L1 / Japanese L3)

`e2e/poker_e2e.py` launches L1 (English, `cases/realistic-poker`) and L3 (Japanese, `cases/realistic-poker-ja-deploy`) separately and operates them with Playwright Chromium.

Verified flow (common to both languages):
1. New game: stacks 1450/1400, pot 150, 2 hole cards, 0 board cards, message m001
2. Hint: win rate (m014) and recommended action (m015) are displayed
3. Enter the minimum raise amount and raise → the pot increases
4. Play the hand to the end with call/check (verify 3 flop, 4 turn, and 5 river cards)
5. Check the hand result (m009/m010/m011); the button alternates and cards are dealt for the next hand
6. Fold → CPU wins (m010), stack decreases
7. Initialize with a new game (easy)
8. All-in → CPU calls/folds and the hand ends
9. The rules screen displays the names of the 10 hand ranks
10. Confirm that the English version's messages are ASCII and the Japanese version's are Japanese

Result (`docs/m3/results_realistic/poker_e2e.json`):

```json
{"cases": [
  {"case_id": "realistic-poker", "language": "en", "passed": true},
  {"case_id": "realistic-poker", "language": "ja", "passed": true}
]}
```

## 6. How to play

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

- On the game screen, select a difficulty and press "New Game". Preflop action starts with the SB (button); from the flop onward, it starts with the BB
- You can use fold/check/call/raise (enter an amount)/all-in, hints, and the rules screen
- After a hand ends, continue with "Next Hand". The game ends when a stack reaches 0

## 7. Constraints and notes

- The reference stack is server-rendered Flask + Jinja2. This implementation is not on the same scale as the single-HTML client implementation in the poker design document (approx. 4,300 lines, robots, presentation, audio, tutorial, quiz, glossary, 220 self-tests), and is focused on the **core gameplay, evaluator, AI, hints, and rules screen**
- Of the Japanese translations, 30 keys with unnatural machine translations were replaced with reviewed approved translations. The remaining keys remain machine-translated (no full human review has been performed)
- The L1 implementation was created by an AI agent in the same session as the specification (an independent replication must be performed by a separate agent)
- E2E consists of scripted main scenarios (not exploratory testing)
- Case working directories and L2/L3 are outside the repository (`~/src/cognatesync-m3-realistic/`)

## 8. Reproduction steps

```sh
export PATH="$HOME/opt/node-v26.13.0-linux-x64/bin:$PATH"
export PLAMO_API_KEY=...
cd ~/src/CognateSync
. .venv/bin/activate

python experiments/realistic_run.py --case-ids realistic-poker
python e2e/poker_e2e.py
```
