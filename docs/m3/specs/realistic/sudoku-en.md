# Sudoku Specification

> English translation of the Japanese original: [sudoku.md](sudoku.md).

## 1. Purpose and Scope

A web application for generating and solving 9×9 Sudoku. It provides puzzle generation (unique solution), difficulty selection, input, checking, hints, candidate display, reset, and persistence. The UI is Japanese (subject to translation); code and identifiers are English. No external services or external libraries are used.

## 2. Screens

- Board screen `/`: 9×9 input cells, difficulty selection, buttons for new puzzle, check, hint, show candidates, and reset, and a message area.
- JSON API `/api/state`: returns the current puzzle and state (for E2E tests and automation).

## 3. Data Model

- Puzzle: 81 cells (0=empty, 1–9). solution is the completed board, puzzle is the initial layout, values are the current input values, and givens is a boolean array of cells fixed in the initial layout.
- State: difficulty (easy/normal/hard), show_candidates (boolean), status (playing/completed).
- SQLite table `games`: id fixed at 1, puzzle (JSON 81), solution (JSON 81), values (JSON 81), givens (JSON 81 booleans), difficulty, show_candidates, status.

## 4. Algorithm

- Generation: build a random completed board on an empty grid using backtracking. Then clear cells one at a time in random order, counting the number of solutions and clearing a cell only when a unique solution is preserved. Stop when the number of empty cells reaches the difficulty target. Target hint counts (initial givens) are roughly easy=40, normal=32, hard=26.
- Solving: backtracking (row, column, and 3×3 block constraints). A function that counts solutions up to 2 is used for the uniqueness check.
- Check: if there are empty cells, show an incomplete message. If any cell's input differs from solution, show an incorrect message. If all match, mark it correct and set status to completed.
- Hint: fill the first empty cell in row-major order with the solution value and show a hint message.
- Candidate display: for empty cells, show digits that do not appear in the row, column, or 3×3 block as candidates (toggle).
- Reset: clear input in non-fixed cells and return status to playing.

## 5. Routes

- `GET /`: board screen.
- `POST /new`: generate a new puzzle with the specified difficulty.
- `POST /cell/<int:idx>`: enter value (1–9 or empty) into cell idx (0–80).
- `POST /check`: check the board.
- `POST /hint`: fill one cell with a hint.
- `POST /candidates`: toggle candidate display.
- `POST /reset`: reset input.
- `GET /api/state`: return JSON with puzzle, values, givens, solution, difficulty, status, and candidates (candidate array for each empty cell).

## 6. Validation

- Input must be an integer from 1 to 9. Otherwise show an error message and do not change the value.
- Fixed cells (givens) cannot be changed.
- An out-of-range idx returns 404.

## 7. Persistence

- Save the puzzle and input state in SQLite so it can be resumed after restart. If no puzzle exists, automatically generate one with easy.

## 8. Acceptance Criteria

- A new puzzle has a number of initial givens determined by difficulty and has empty cells.
- Entering correct values and checking shows a correct message. Wrong values show an incorrect message. Empty cells show an incomplete message.
- A hint fills one empty cell with the correct value and shows a hint message.
- Candidate display shows only digits that do not appear in the row, column, or block as candidates.
- Reset clears everything except fixed cells.

## 9. E2E Test Scenarios

1. Open `/` and press new puzzle (easy). A 9×9 grid of input cells is displayed, and empty cells exist.
2. From `/api/state`, choose one empty cell and its correct value, enter the correct value into that cell, and check. The correct message does not appear (the incomplete message appears).
3. Press hint. The number of empty cells decreases by one and a hint message is displayed.
4. Press show candidates. Candidate digits appear in empty cells.
5. Change a value in a non-fixed cell and press reset. Everything except fixed cells becomes empty.
6. Enter all correct values and check; the correct message appears (use solution from `/api/state` for automation).

## 10. Non-Functional Requirements

- The 9×9 board fits even at 360px width. Input cells have `data-testid="cell-<idx>"`.
- Buttons have `data-testid`, and the message area is `data-testid="message"`.
- No external dependencies, CDNs, or external images are used.

## 11. Message List (register in this order)

1. "New puzzle started."
2. "Enter a digit from 1 to 9."
3. "Correct."
4. "There are still empty cells."
5. "There are mistakes."
6. "Hint filled in."
7. "Candidates shown."
8. "Board reset."
