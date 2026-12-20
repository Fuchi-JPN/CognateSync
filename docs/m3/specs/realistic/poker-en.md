# Heads-Up Texas Hold'em (vs. CPU) Specification

> English translation of the Japanese original: [poker.md](poker.md).

## 1. Purpose and Scope

A web application in which one player plays heads-up Texas Hold'em against a CPU. It is implemented with the CognateSync reference stack (Flask + Jinja2), and the UI provides both English (L1) and Japanese (L3) via the message catalog. Tutorials, quizzes, a glossary, robot effects, audio, and animation are out of scope for this version (non-goals).

In scope:
- 52-card deck, heads-up play, blinds, and bet/raise/call/check/fold/all-in
- Hand evaluation that chooses the strongest 5 of 7 cards, tiebreakers, showdown, and chip distribution
- CPU Monte Carlo equity estimation and difficulty (easy/normal/hard)
- Hints (equity and recommended action), and a rules screen listing the hand categories
- Game state persistence in SQLite and a JSON state API

Non-goals: tables with 3 or more players, Omaha, tournaments, rankings, accounts, online multiplayer, effects/audio, tutorials, and a graduation quiz.

## 2. Screens

- Game screen `/`: stacks, pot, phase, hand number, board, own hole cards, CPU hole cards (hidden until showdown), message, hint, action buttons, log, difficulty selection and new game, next hand, and a link to the rules.
- Rules screen `/rules`: names and descriptions of the 10 hand categories, and basic betting rules.
- JSON API `GET /api/state`: current state (for E2E tests and automation).

## 3. State Model

SQLite table `games`: id fixed at 1, state (JSON). state has the following keys.

- `stacks`: [player, cpu] chips (initial 1500). `button`: 0 or 1 (0=player). `hand_no`: starting at 1. `difficulty`: easy/normal/hard (initial normal).
- `phase`: preflop/flop/turn/river/showdown/payout. `board`: community cards (strings, e.g. "AS"). `holes`: 2 cards for each player. `deck`: remaining deck.
- `pot`: the pot. `street_bets`: [player, cpu] amounts committed on this street. `committed`: total amount committed in this hand.
- `actor`: the next player to act (0/1). `pending`: array of players who still need to act on this street. `last_raise_size`: minimum raise size (initial 100).
- `hand_over`: whether the hand has ended. `match_over`: whether the match has ended. `winner`: match winner (0/1/null). `showdown`: whether the hand went to showdown. `folded`: [bool, bool]. `all_in`: [bool, bool].
- `log`: array of translated log strings for display. `message`: translated message for display. `hint`: hint (array of translated strings) or null.

Cards are represented as two-character strings with rank 2–10, J, Q, K, A and suit S/H/D/C (e.g. "AS", "TH", "2D"). The internal evaluator converts them to (rank, suit).

## 4. Rules and Algorithm

### 4.1 Hand Flow

1. Alternate the button each hand (player=0 on the first hand). SB=button, BB=1-button. Post SB 50 and BB 100 (if the stack is insufficient, go all-in for the full amount).
2. Deal 2 hole cards to each player. The preflop actor is the SB (button). The postflop actor is the BB (1-button).
3. Reveal 3 flop cards, 1 turn card, and 1 river card in order, with betting on each street.
4. Showdown: compare the strongest 5 cards from each player's 7 (2 hole + 5 board) and award the pot to the winner. Equal hands split the pot (an odd chip goes to the BB, i.e. 1-button).
5. When either stack reaches 0, the match ends (match_over). Start the next hand at `/next`, and a new match at `/new`.

### 4.2 Betting

- `to_call` = the difference from the maximum street_bet excluding that player's `street_bets`.
- Fold is always allowed. Check only when to_call=0. Call when to_call>0 (if the remaining stack is insufficient, call all-in).
- Bet/raise specifies the new total street_bet X. X must be greater than the current maximum street_bet and satisfy the minimum raise size. The minimum raise size starts at BB=100, and after a raise it is updated to the difference between the new maximum and the previous maximum. At the start of a street (maximum street_bet is 0), the minimum bet is 100. All-in is allowed even below the minimum raise.
- Round end: ends when `pending` becomes empty. At the start of a street, everyone (excluding all-in players) is pending. After acting, the player is removed from pending; a bet/raise adds the opponent to pending. When everyone has matched the amount, move to the next street.
- All-in handling: if one player is all-in and the other's to_call becomes 0, automatically reveal the remaining board and proceed to showdown. If to_call>0, the other player chooses call/fold.
- Committed amount difference: if `committed` differs before showdown, return the excess to the larger side and make the pot equal to the sum of both players' smaller committed amount (the heads-up equivalent of a side pot).

### 4.3 Hand Evaluation

- Brute-force all 21 combinations of 5 cards from 7 and choose the strongest 5.
- Categories: 0=high card, 1=one pair, 2=two pair, 3=three of a kind, 4=straight, 5=flush, 6=full house, 7=four of a kind, 8=straight flush. A royal flush is treated as category 8 with A high.
- Straights detect both A-2-3-4-5 (wheel, 5 high) and 10-J-Q-K-A (A high). Suits have no ranking.
- Comparison uses a tuple of category and tiebreakers (pair rank, kickers, etc.). Exact ties are a draw.

### 4.4 CPU

- The CPU decides using only its own hole cards and public information (it does not see the opponent's hole cards).
- Estimate equity (win probability) by Monte Carlo. Randomly fill 2 opponent hole cards and the missing board from the undealt deck, evaluate its own 7 and the opponent's 7, and average win=1, draw=0.5. Trial counts are easy=60, normal=150, hard=300.
- Pot odds = to_call ÷ (pot + to_call).
- Difficulty: easy adds ±0.10 noise to equity, with fold threshold = pot odds × 0.8, raise threshold = 0.75, and bluff rate = 0.15. normal uses ±0.05, thresholds = pot odds and 0.65, and bluff rate 0.08. hard has no noise, thresholds = pot odds × 1.1 and 0.60, and bluff rate 0.04.
- When to_call=0: bet if equity exceeds the raise threshold or if the bluff rate is rolled (amount is max(100, pot×0.5 rounded to 10)); otherwise check.
- When to_call>0: fold if equity is below the fold threshold. If equity exceeds the raise threshold and there is stack room, raise (size is max(minimum raise size, pot×0.5 rounded to 10)); otherwise call. All-in is chosen when the remaining stack is less than or equal to the required amount.
- The CPU acts automatically after the player's action (and immediately after the hand starts when the CPU is the preflop SB). CPU actions are also recorded in the log.

### 4.5 Hint

- Pressing `POST /hint` on the player's turn estimates equity from the player's hole cards and the board (150 trials) and compares it with pot odds to give a recommended action.
- to_call=0: check if equity is below 0.55, otherwise bet. to_call>0: fold if equity is below pot odds, raise if above 0.7, otherwise call.
- The display uses message m014 (equity) and m015 (recommended action). The recommended action name is displayed using the action-name message.
- The hint is kept until the next action and cleared when the player acts.

### 4.6 End of Match

- After the hand is awarded, if either stack is 0, set match_over=true and set winner. Show the end-of-match message (m017) and accept nothing but a new match.

## 5. Routes

- `GET /`: game screen. If there is no state, create a new match with normal and start a hand.
- `POST /new`: start a new match with a difficulty (difficulty=easy|normal|hard, invalid values fall back to normal).
- `POST /action`: player action. Form field `action` (fold|check|call|raise|allin) and, only for raise, `amount` (the new total street_bet, integer). After processing, run the CPU automatically and redirect to `/`.
- `POST /next`: start the next hand after the hand ends (alternate the button).
- `POST /hint`: calculate a hint (player's turn only).
- `GET /rules`: display the hand list and betting rules.
- `GET /api/state`: return JSON with `stacks`, `pot`, `board`, `holes` (player always; cpu only at showdown/end of hand), `hand_no`, `button`, `difficulty`, `phase`, `actor`, `to_call`, `legal_actions`, `min_raise_to`, `max_raise_to`, `street_bets`, `hand_over`, `match_over`, `winner`, `showdown`, `message`, `log`, `hint`, and `result` (winner and payout). `legal_actions` includes fold and, if to_call=0 then check, if to_call>0 then call, and raise and allin if raising is possible.

## 6. Validation

- Reject `/action`, `/next`, and `/hint` when it is not the player's turn or after the match has ended, and do not change state.
- check only when to_call=0. call only when to_call>0. raise amount must be an integer, at least the minimum raise amount, and within the player's remaining stack. All-in is always allowed (not with stack 0).
- Invalid actions show message m008, invalid raise amounts m018, and insufficient chips m019, without changing state.
- Nonexistent action names, out-of-range amounts, and non-numeric amounts are also rejected.

## 7. Persistence

- All state is stored in SQLite so the same match can be resumed after restart. `/new` initializes it.
- `create_app(db_path=None)` uses the `APP_DB` environment variable, or `app.db` if absent.

## 8. Acceptance Criteria

- A new match starts with 1500 chips each, SB 50/BB 100 posted, pot 150, 2 player hole cards, and 0 board cards.
- Preflop acts from the SB, and postflop from the BB. The button alternates each hand.
- Check/call/bet/raise/fold/all-in are processed according to the rules, and minimum raises and invalid actions are rejected.
- The hand evaluator correctly identifies the 10 hand categories (including royal), tiebreakers, and the wheel, and chooses the strongest 5 of 7.
- At showdown the pot is awarded to the winner; ties split the pot (odd chip to the BB). Excess is returned on all-in.
- The CPU acts legally based on equity estimation, and its behavior varies with difficulty. Hints display equity and a recommended action.
- When a stack reaches 0, the match ends and only a new match is accepted.
- State is saved in SQLite and `/api/state` returns correct JSON. The game can be played in both English (L1) and Japanese (L3).

## 9. E2E Test Scenarios

1. Open `/` and press new game (normal). Verify stacks 1500/1500, pot 150, 2 own hole cards, 0 board cards, and message m001.
2. Press hint. Equity (m014) and recommended action (m015) are displayed.
3. Check to_call in `/api/state` and press call or check. The CPU responds and the state updates.
4. If needed, enter a raise (minimum raise amount) and execute it, confirming that the pot and street bets increase.
5. Advance the streets and confirm that the board has 3/4/5 cards on the flop/turn/river, then continue to the end of the hand.
6. After the hand ends, press next hand and confirm that the button alternates and cards are dealt for the new hand.
7. Fold in another hand and confirm CPU wins (m010) and the hand ends.
8. Confirm that the 10 hand names are displayed at `/rules`.
9. Confirm that the same operations work in the Japanese version (L3) and that messages m001/m014/m015, etc., are displayed in Japanese.

## 10. Non-Functional Requirements

- The board, cards, and buttons fit within the screen even at 360px width. Buttons are easy to press.
- Add `data-testid` to controls and status displays: `stacks-player`, `stacks-cpu`, `pot`, `phase`, `hand-no`, `board`, `hole-player`, `hole-cpu`, `message`, `hint`, `equity`, `hint-action`, `log`, `button-new`, `difficulty`, `button-fold`, `button-check`, `button-call`, `button-raise`, `raise-amount`, `button-allin`, `button-hint`, `button-next`, `button-rules`.
- Cards can also be distinguished as text (e.g. A♠). Do not rely on color alone.
- No external dependencies, CDNs, external images, or inline scripts are used. Jinja2 templates may use inline CSS only.
- All on-screen text goes through t("key"). Card ranks/suits and identifiers are treated as data.

## 11. Message List (register in this order)

1. "Your turn."
2. "Folded."
3. "Checked."
4. "Called."
5. "Bet."
6. "Raised."
7. "Went all-in."
8. "This action is not available."
9. "You win."
10. "CPU wins."
11. "It's a draw."
12. "New hand started."
13. "New match started."
14. "Your equity is approximately {percent}%."
15. "Recommended action: {action}"
16. "Showdown."
17. "Match over."
18. "Invalid raise amount."
19. "Insufficient chips."
