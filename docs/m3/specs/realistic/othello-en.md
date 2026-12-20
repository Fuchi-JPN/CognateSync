# Othello (Reversi) vs. CPU Specification

> English translation of the Japanese original: [othello.md](othello.md).

## 1. Purpose and Scope

A web application for playing Othello (Reversi) alone against a CPU. 8×8 board; the player is black (first), and the CPU is white. It provides legal-move detection, stone flipping, passes, end-of-game detection, CPU thinking, undo, and hints. The UI is Japanese (subject to translation); code and identifiers are English. No external services, external libraries, or images are used.

## 2. Screens

- Game screen `/`: 8×8 board, turn/status display, difficulty selection, and buttons for new game, undo, and hint.
- JSON API `/api/state`: returns the current state (for E2E tests and automation).

## 3. Data Model

- Board: 8×8. 0=empty, 1=black, 2=white. Initial placement is at the four center squares (white 4,4 / 3,3, black 3,4 / 4,3).
- State: board (8×8 array), turn (black/white), difficulty (easy/normal/hard), history (history of the board and turn before each move), status (playing/black_win/white_win/draw), hint (row,column or null).
- SQLite table `games`: id fixed at 1, board (JSON), turn, difficulty, history (JSON), status, hint (JSON). Stores one current game.

## 4. Rules and Algorithm

- Legal move: placing on an empty square requires, in one of the 8 directions, one or more consecutive opponent stones followed by one of your own. Placing flips all sandwiched opponent stones.
- Turn: after the player moves, it is the CPU's turn. If the CPU has no legal move, it passes and the turn returns to the player. If the player has no legal move, the CPU plays again. If neither has a legal move, the game ends.
- End of game: the side with more stones wins; equal counts are a draw.
- CPU: minimax. Search depth depends on difficulty: easy=1, normal=2, hard=3. The evaluation function considers stone count plus corners=100, squares adjacent to corners=-20, edges=5, and mobility (number of legal moves). Ties are broken by smaller row, then smaller column (deterministic).
- Hint: choose the player's legal move that flips the most stones, show the row and column in a hint message, and add `data-hint="1"` to that square.
- Undo: revert one full turn—the player's move and the subsequent CPU response (including a pass). If there is no move to undo, show a message.

## 5. Routes

- `GET /`: game screen.
- `POST /new`: start a new game with the specified difficulty (difficulty=easy|normal|hard, invalid values fall back to normal).
- `POST /move/<int:row>/<int:col>`: player move. If illegal, show an error message and do not change the board.
- `POST /undo`: undo.
- `POST /hint`: show a hint.
- `GET /api/state`: return JSON with board (8×8), turn, difficulty, status, legal_moves (array of [row,col] legal moves), and hint ([row,col] or null).

## 6. Validation

- Out-of-range squares, non-empty squares, and illegal moves are rejected, with an error message displayed. The state is not changed.
- Moves after the game ends are rejected.
- difficulty is one of easy / normal / hard. Invalid values are treated as normal.

## 7. Persistence

- Save all state changes in SQLite so the same game can be resumed after restart.
- The initial state is created automatically when no game exists.

## 8. Acceptance Criteria

- A new game starts with the initial placement (2 black, 2 white), and there are 4 legal moves for the player.
- Pressing hint shows one legal move, and that square has `data-hint="1"`.
- Playing a legal move flips stones, the CPU responds, and the board and turn are updated.
- An illegal move shows an error message and does not change the board.
- Undo returns to the state before the player's previous move.
- Playing through to the end displays a win/loss or draw message.

## 9. E2E Test Scenarios

1. Open `/` and press new game (easy). The board shows 2 black and 2 white, and a status message is displayed.
2. Press hint. Exactly one square has `data-hint="1"`, and it is included in legal_moves of `/api/state`.
3. Click a legal-move square. The board is updated, the CPU responds, and the turn returns to the player.
4. Press undo. The state returns to the previous state.
5. Pressing an illegal square (one that already has a stone) does not change the board.
6. Play automatically to the end, and a win/loss message is displayed.

## 10. Non-Functional Requirements

- The board and buttons fit within the screen even at 360px width. Buttons are large enough to press easily.
- Squares are button elements with `data-testid="cell-<row>-<col>"`.
- Operation results are displayed in the message area (`data-testid="message"`) on the screen.
- No external dependencies, CDNs, or external images are used. Do not convey state by color alone; stones must also be distinguishable by symbol or text.

## 11. Message List (register in this order)

1. "Your turn."
2. "That is not a legal move."
3. "CPU moved."
4. "No legal moves available, so CPU passed."
5. "You win."
6. "CPU wins."
7. "It's a draw."
8. "Hint: you can play at row {row}, column {col}."
9. "Undone."
10. "No moves to undo."
11. "New game started."
