"""Sudoku web application with a single persisted game."""

from __future__ import annotations

import json
import os
import random
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from flask import Flask, Response, abort, jsonify, render_template, request

from app.i18n import t

SIZE = 81
ALL_DIGITS = 0x3FE
DEFAULT_DIFFICULTY = "easy"
DIFFICULTY_CLUES = {"easy": 40, "normal": 32, "hard": 26}
GENERATION_ATTEMPTS = 25
SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    puzzle TEXT NOT NULL,
    solution TEXT NOT NULL,
    cell_values TEXT NOT NULL,
    givens TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    show_candidates INTEGER NOT NULL,
    status TEXT NOT NULL
)
"""


def _is_valid(grid: list[int], idx: int, value: int) -> bool:
    """Check whether a value fits the row, column, and box of a cell."""
    row, col = divmod(idx, 9)
    for i in range(9):
        if grid[row * 9 + i] == value or grid[i * 9 + col] == value:
            return False
    box_row, box_col = row - row % 3, col - col % 3
    for r in range(box_row, box_row + 3):
        for c in range(box_col, box_col + 3):
            if grid[r * 9 + c] == value:
                return False
    return True


def _fill_grid(grid: list[int], idx: int = 0) -> bool:
    """Fill a grid with a random valid completed board."""
    if idx == SIZE:
        return True
    if grid[idx]:
        return _fill_grid(grid, idx + 1)
    for value in random.sample(range(1, 10), 9):
        if _is_valid(grid, idx, value):
            grid[idx] = value
            if _fill_grid(grid, idx + 1):
                return True
            grid[idx] = 0
    return False


def _count_solutions(grid: list[int], limit: int = 2) -> int:
    """Count solutions with backtracking, stopping at the given limit."""
    rows = [0] * 9
    cols = [0] * 9
    boxes = [0] * 9
    empties: list[int] = []
    for idx, value in enumerate(grid):
        if value:
            bit = 1 << value
            rows[idx // 9] |= bit
            cols[idx % 9] |= bit
            boxes[(idx // 27) * 3 + (idx % 9) // 3] |= bit
        else:
            empties.append(idx)
    total = 0

    def search() -> None:
        nonlocal total
        if not empties:
            total += 1
            return
        best_pos = -1
        best_mask = 0
        best_options = 10
        for pos, idx in enumerate(empties):
            row, col = divmod(idx, 9)
            box = (row // 3) * 3 + col // 3
            mask = ALL_DIGITS & ~(rows[row] | cols[col] | boxes[box])
            options = mask.bit_count()
            if options < best_options:
                best_pos, best_mask, best_options = pos, mask, options
                if options == 0:
                    break
        if best_options == 0:
            return
        idx = empties.pop(best_pos)
        row, col = divmod(idx, 9)
        box = (row // 3) * 3 + col // 3
        mask = best_mask
        while mask and total < limit:
            bit = mask & -mask
            mask ^= bit
            rows[row] |= bit
            cols[col] |= bit
            boxes[box] |= bit
            search()
            rows[row] ^= bit
            cols[col] ^= bit
            boxes[box] ^= bit
        empties.insert(best_pos, idx)

    search()
    return total


def _generate_puzzle(difficulty: str) -> tuple[list[int], list[int]]:
    """Generate a puzzle with one solution and its completed grid."""
    target = DIFFICULTY_CLUES.get(difficulty, DIFFICULTY_CLUES[DEFAULT_DIFFICULTY])
    best: tuple[int, list[int], list[int]] | None = None
    for _ in range(GENERATION_ATTEMPTS):
        grid = [0] * SIZE
        _fill_grid(grid)
        solution = list(grid)
        puzzle = list(grid)
        order = list(range(SIZE))
        random.shuffle(order)
        clues = SIZE
        for idx in order:
            if clues <= target:
                break
            value = puzzle[idx]
            puzzle[idx] = 0
            if _count_solutions(puzzle) == 1:
                clues -= 1
            else:
                puzzle[idx] = value
        if clues == target:
            return puzzle, solution
        if best is None or clues < best[0]:
            best = (clues, puzzle, solution)
    assert best is not None
    return best[1], best[2]


def _candidates(values: list[int]) -> list[list[int]]:
    """Return candidate digits per cell, empty for filled cells."""
    result: list[list[int]] = []
    for idx, value in enumerate(values):
        if value:
            result.append([])
            continue
        row, col = divmod(idx, 9)
        used = set(values[row * 9: row * 9 + 9])
        used.update(values[col::9])
        box_row, box_col = row - row % 3, col - col % 3
        for r in range(box_row, box_row + 3):
            used.update(values[r * 9 + box_col: r * 9 + box_col + 3])
        result.append([digit for digit in range(1, 10) if digit not in used])
    return result


def _new_game_state(puzzle: list[int], solution: list[int], difficulty: str) -> dict:
    """Build the initial state for a freshly generated puzzle."""
    return {
        "puzzle": puzzle,
        "solution": solution,
        "values": list(puzzle),
        "givens": [value != 0 for value in puzzle],
        "difficulty": difficulty,
        "show_candidates": False,
        "status": "playing",
    }


def _load_game(connection: sqlite3.Connection) -> dict:
    """Read the stored game row."""
    row = connection.execute("SELECT * FROM games WHERE id = 1").fetchone()
    return {
        "puzzle": json.loads(row["puzzle"]),
        "solution": json.loads(row["solution"]),
        "values": json.loads(row["cell_values"]),
        "givens": json.loads(row["givens"]),
        "difficulty": row["difficulty"],
        "show_candidates": bool(row["show_candidates"]),
        "status": row["status"],
    }


def _save_game(connection: sqlite3.Connection, game: dict) -> None:
    """Write the game row with id 1."""
    connection.execute(
        """
        INSERT OR REPLACE INTO games
            (id, puzzle, solution, cell_values, givens, difficulty, show_candidates, status)
        VALUES (1, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            json.dumps(game["puzzle"]),
            json.dumps(game["solution"]),
            json.dumps(game["values"]),
            json.dumps(game["givens"]),
            game["difficulty"],
            int(game["show_candidates"]),
            game["status"],
        ),
    )


def create_app(db_path: str | None = None) -> Flask:
    """Create the Sudoku application backed by SQLite."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    database = db_path or os.environ.get("APP_DB", "app.db")

    @contextmanager
    def connection() -> Iterator[sqlite3.Connection]:
        """Open a short-lived database connection."""
        conn = sqlite3.connect(database)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    with connection() as conn:
        conn.execute(SCHEMA)
        if conn.execute("SELECT id FROM games WHERE id = 1").fetchone() is None:
            puzzle, solution = _generate_puzzle(DEFAULT_DIFFICULTY)
            _save_game(conn, _new_game_state(puzzle, solution, DEFAULT_DIFFICULTY))

    def render(game: dict, message: str | None = None) -> str:
        """Render the board page for a game state."""
        return render_template(
            "index.html",
            values=game["values"],
            givens=game["givens"],
            difficulty=game["difficulty"],
            show_candidates=game["show_candidates"],
            candidates=_candidates(game["values"]),
            message=message,
        )

    @app.get("/")
    def index() -> str:
        """Render the board page."""
        with connection() as conn:
            game = _load_game(conn)
        return render(game)

    @app.post("/new")
    def new_game() -> str:
        """Generate and store a new puzzle for the requested difficulty."""
        difficulty = request.form.get("difficulty") or DEFAULT_DIFFICULTY
        if difficulty not in DIFFICULTY_CLUES:
            difficulty = DEFAULT_DIFFICULTY
        puzzle, solution = _generate_puzzle(difficulty)
        game = _new_game_state(puzzle, solution, difficulty)
        with connection() as conn:
            _save_game(conn, game)
        return render(game, t("spec.message.m001"))

    @app.post("/cell/<int:idx>")
    def set_cell(idx: int) -> str:
        """Store one entered value or clear an editable cell."""
        if idx < 0 or idx >= SIZE:
            abort(404)
        message: str | None = None
        with connection() as conn:
            game = _load_game(conn)
            if not game["givens"][idx]:
                raw = (request.form.get("value") or "").strip()
                if raw == "":
                    game["values"][idx] = 0
                    _save_game(conn, game)
                else:
                    try:
                        number = int(raw)
                    except ValueError:
                        number = 0
                    if 1 <= number <= 9:
                        game["values"][idx] = number
                        _save_game(conn, game)
                    else:
                        message = t("spec.message.m002")
        return render(game, message)

    @app.post("/check")
    def check() -> str:
        """Validate the board against the stored solution."""
        with connection() as conn:
            game = _load_game(conn)
            if 0 in game["values"]:
                message = t("spec.message.m004")
            elif game["values"] != game["solution"]:
                message = t("spec.message.m005")
            else:
                game["status"] = "completed"
                _save_game(conn, game)
                message = t("spec.message.m003")
        return render(game, message)

    @app.post("/hint")
    def hint() -> str:
        """Fill the first empty cell with its solution value."""
        message: str | None = None
        with connection() as conn:
            game = _load_game(conn)
            for idx, value in enumerate(game["values"]):
                if value == 0:
                    game["values"][idx] = game["solution"][idx]
                    _save_game(conn, game)
                    message = t("spec.message.m006")
                    break
        return render(game, message)

    @app.post("/candidates")
    def toggle_candidates() -> str:
        """Toggle the candidate display."""
        with connection() as conn:
            game = _load_game(conn)
            game["show_candidates"] = not game["show_candidates"]
            _save_game(conn, game)
        message = t("spec.message.m007") if game["show_candidates"] else None
        return render(game, message)

    @app.post("/reset")
    def reset() -> str:
        """Clear every non-given cell and resume play."""
        with connection() as conn:
            game = _load_game(conn)
            game["values"] = list(game["puzzle"])
            game["status"] = "playing"
            _save_game(conn, game)
        return render(game, t("spec.message.m008"))

    @app.get("/api/state")
    def api_state() -> Response:
        """Return the current game state as JSON."""
        with connection() as conn:
            game = _load_game(conn)
        return jsonify(
            puzzle=game["puzzle"],
            values=game["values"],
            givens=game["givens"],
            solution=game["solution"],
            difficulty=game["difficulty"],
            status=game["status"],
            candidates=_candidates(game["values"]),
        )

    return app
