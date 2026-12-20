"""Othello (Reversi) application with a CPU opponent."""

from __future__ import annotations

import json
import os
import sqlite3
from typing import Any

from flask import Flask, jsonify, render_template, request

from app.i18n import t

SIZE = 8
EMPTY, BLACK, WHITE = 0, 1, 2
DIRECTIONS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
CORNERS = {(0, 0), (0, 7), (7, 0), (7, 7)}
ADJACENT = {
    (0, 1), (1, 0), (1, 1), (0, 6), (1, 6), (1, 7),
    (6, 0), (6, 1), (7, 1), (6, 6), (6, 7), (7, 6),
}
DIFFICULTY_DEPTH = {"easy": 1, "normal": 2, "hard": 3}
CORNER_WEIGHT, ADJACENT_WEIGHT, EDGE_WEIGHT, MOBILITY_WEIGHT = 100, -20, 5, 5
INFINITY = 10**9

State = dict[str, Any]


def new_board() -> list[list[int]]:
    """Return the standard opening board."""
    board = [[EMPTY] * SIZE for _ in range(SIZE)]
    board[3][3] = board[4][4] = WHITE
    board[3][4] = board[4][3] = BLACK
    return board


def new_state(difficulty: str) -> State:
    """Return a fresh game state for the given difficulty."""
    return {
        "board": new_board(),
        "turn": "black",
        "difficulty": difficulty,
        "history": [],
        "status": "playing",
        "hint": None,
    }


def inside(row: int, col: int) -> bool:
    """Return True when the coordinates are on the board."""
    return 0 <= row < SIZE and 0 <= col < SIZE


def flips_for(board: list[list[int]], row: int, col: int, player: int) -> list[tuple[int, int]]:
    """Return the opponent stones flipped by placing a stone at row, col."""
    if not inside(row, col) or board[row][col] != EMPTY:
        return []
    flips: list[tuple[int, int]] = []
    for dr, dc in DIRECTIONS:
        line: list[tuple[int, int]] = []
        r, c = row + dr, col + dc
        while inside(r, c) and board[r][c] == 3 - player:
            line.append((r, c))
            r += dr
            c += dc
        if line and inside(r, c) and board[r][c] == player:
            flips.extend(line)
    return flips


def legal_moves(board: list[list[int]], player: int) -> list[list[int]]:
    """Return the legal moves for player in row-major order."""
    return [
        [row, col]
        for row in range(SIZE)
        for col in range(SIZE)
        if flips_for(board, row, col, player)
    ]


def apply_move(board: list[list[int]], row: int, col: int, player: int) -> bool:
    """Place a stone and flip the bracketed stones; return False when illegal."""
    flips = flips_for(board, row, col, player)
    if not flips:
        return False
    board[row][col] = player
    for r, c in flips:
        board[r][c] = player
    return True


def stone_counts(board: list[list[int]]) -> tuple[int, int]:
    """Return the numbers of black and white stones."""
    black = sum(row.count(BLACK) for row in board)
    white = sum(row.count(WHITE) for row in board)
    return black, white


def final_status(board: list[list[int]]) -> str:
    """Return the game result for a finished board."""
    black, white = stone_counts(board)
    if black > white:
        return "black_win"
    if white > black:
        return "white_win"
    return "draw"


def evaluate(board: list[list[int]], player: int) -> int:
    """Evaluate the board from the given player's perspective."""
    opponent = 3 - player
    score = 0
    for row in range(SIZE):
        for col in range(SIZE):
            stone = board[row][col]
            if stone == EMPTY:
                continue
            weight = 1
            if (row, col) in CORNERS:
                weight += CORNER_WEIGHT
            elif (row, col) in ADJACENT:
                weight += ADJACENT_WEIGHT
            elif row in (0, SIZE - 1) or col in (0, SIZE - 1):
                weight += EDGE_WEIGHT
            score += weight if stone == player else -weight
    mobility = len(legal_moves(board, player)) - len(legal_moves(board, opponent))
    return score + mobility * MOBILITY_WEIGHT


def minimax(board: list[list[int]], player: int, depth: int, alpha: int, beta: int, cpu: int) -> int:
    """Return the minimax value with alpha-beta pruning."""
    opponent = 3 - player
    moves = legal_moves(board, player)
    if not moves:
        if not legal_moves(board, opponent):
            return evaluate(board, cpu)
        return minimax(board, opponent, depth, alpha, beta, cpu)
    if depth <= 0:
        return evaluate(board, cpu)
    best = -INFINITY if player == cpu else INFINITY
    for row, col in moves:
        child = [line[:] for line in board]
        apply_move(child, row, col, player)
        value = minimax(child, opponent, depth - 1, alpha, beta, cpu)
        if player == cpu:
            best = max(best, value)
            alpha = max(alpha, value)
        else:
            best = min(best, value)
            beta = min(beta, value)
        if alpha >= beta:
            break
    return best


def choose_cpu_move(board: list[list[int]], difficulty: str) -> tuple[int, int] | None:
    """Choose the CPU move with minimax and row-major tie-breaking."""
    depth = DIFFICULTY_DEPTH.get(difficulty, 2)
    best_move: tuple[int, int] | None = None
    best_value = -INFINITY
    for row, col in legal_moves(board, WHITE):
        child = [line[:] for line in board]
        apply_move(child, row, col, WHITE)
        value = minimax(child, BLACK, depth - 1, -INFINITY, INFINITY, WHITE)
        if best_move is None or value > best_value:
            best_value = value
            best_move = (row, col)
    return best_move


def play_cpu_turns(state: State) -> list[str]:
    """Run CPU turns until the player is to move or the game ends.

    Return the sequence of events ("move" or "pass") that occurred.
    """
    events: list[str] = []
    board = state["board"]
    while state["status"] == "playing" and state["turn"] == "white":
        if not legal_moves(board, WHITE):
            events.append("pass")
            state["turn"] = "black"
            if not legal_moves(board, BLACK):
                state["status"] = final_status(board)
            break
        move = choose_cpu_move(board, state["difficulty"])
        if move is None:
            break
        apply_move(board, move[0], move[1], WHITE)
        events.append("move")
        state["turn"] = "black"
        if not legal_moves(board, BLACK):
            if legal_moves(board, WHITE):
                events.append("pass")
                state["turn"] = "white"
            else:
                state["status"] = final_status(board)
    return events


def best_hint(board: list[list[int]]) -> list[int] | None:
    """Return the player move with the most flips, breaking ties row-major."""
    best: list[int] | None = None
    best_flips = -1
    for row, col in legal_moves(board, BLACK):
        count = len(flips_for(board, row, col, BLACK))
        if count > best_flips:
            best_flips = count
            best = [row, col]
    return best


def status_message(state: State) -> str:
    """Return the message for a finished game."""
    if state["status"] == "black_win":
        return t("spec.message.m005")
    if state["status"] == "white_win":
        return t("spec.message.m006")
    if state["status"] == "draw":
        return t("spec.message.m007")
    return t("spec.message.m001")


def turn_message(state: State) -> str:
    """Return the default message for the current state."""
    if state["status"] != "playing":
        return status_message(state)
    if state["hint"]:
        return t("spec.message.m008", row=state["hint"][0], col=state["hint"][1])
    return t("spec.message.m001")


def cpu_message(state: State, events: list[str]) -> str:
    """Return the message after the CPU responded to a player move."""
    if state["status"] != "playing":
        return status_message(state)
    if events and events[-1] == "move":
        return t("spec.message.m003")
    if events and events[-1] == "pass":
        return t("spec.message.m004")
    return t("spec.message.m001")


def state_values(state: State) -> tuple[str, ...]:
    """Return the stored column values for a state."""
    return (
        json.dumps(state["board"]), state["turn"], state["difficulty"],
        json.dumps(state["history"]), state["status"], json.dumps(state["hint"]),
    )


def init_db(path: str) -> None:
    """Create the schema and the initial game row when missing."""
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS games (id INTEGER PRIMARY KEY, board TEXT NOT NULL, "
            "turn TEXT NOT NULL, difficulty TEXT NOT NULL, history TEXT NOT NULL, "
            "status TEXT NOT NULL, hint TEXT NOT NULL)"
        )
        if conn.execute("SELECT id FROM games WHERE id = 1").fetchone() is None:
            conn.execute(
                "INSERT INTO games (id, board, turn, difficulty, history, status, hint) "
                "VALUES (1, ?, ?, ?, ?, ?, ?)",
                state_values(new_state("normal")),
            )
        conn.commit()
    finally:
        conn.close()


def load_state(conn: sqlite3.Connection) -> State:
    """Load the single stored game row."""
    row = conn.execute(
        "SELECT board, turn, difficulty, history, status, hint FROM games WHERE id = 1"
    ).fetchone()
    return {
        "board": json.loads(row[0]), "turn": row[1], "difficulty": row[2],
        "history": json.loads(row[3]), "status": row[4], "hint": json.loads(row[5]),
    }


def save_state(conn: sqlite3.Connection, state: State) -> None:
    """Persist the game state and commit."""
    conn.execute(
        "UPDATE games SET board = ?, turn = ?, difficulty = ?, history = ?, "
        "status = ?, hint = ? WHERE id = 1",
        state_values(state),
    )
    conn.commit()


def create_app(db_path: str | None = None) -> Flask:
    """Create the Othello application."""
    if db_path is None:
        db_path = os.environ.get("APP_DB", "app.db")
    init_db(db_path)
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t

    def connect() -> sqlite3.Connection:
        """Open a connection to the game database."""
        return sqlite3.connect(db_path)

    def render_game(state: State, message: str) -> str:
        """Render the game page for the given state and message."""
        black, white = stone_counts(state["board"])
        return render_template(
            "index.html", board=state["board"], turn=state["turn"],
            difficulty=state["difficulty"], status=state["status"], hint=state["hint"],
            message=message, score_text=t("label.score", black=black, white=white),
        )

    @app.get("/")
    def index() -> str:
        """Render the current game."""
        conn = connect()
        try:
            state = load_state(conn)
        finally:
            conn.close()
        return render_game(state, turn_message(state))

    @app.post("/new")
    def new_game():
        """Start a new game with the requested difficulty."""
        difficulty = request.form.get("difficulty", "normal")
        if difficulty not in DIFFICULTY_DEPTH:
            difficulty = "normal"
        state = new_state(difficulty)
        conn = connect()
        try:
            save_state(conn, state)
        finally:
            conn.close()
        return render_game(state, t("spec.message.m011"))

    @app.post("/move/<int:row>/<int:col>")
    def move(row: int, col: int):
        """Apply the player's move and let the CPU respond."""
        conn = connect()
        try:
            state = load_state(conn)
            legal = (
                state["status"] == "playing"
                and state["turn"] == "black"
                and inside(row, col)
                and bool(flips_for(state["board"], row, col, BLACK))
            )
            if not legal:
                return render_game(state, t("spec.message.m002")), 400
            state["history"].append(
                {"board": [line[:] for line in state["board"]], "turn": state["turn"],
                 "status": state["status"], "hint": state["hint"]}
            )
            apply_move(state["board"], row, col, BLACK)
            state["hint"] = None
            state["turn"] = "white"
            events = play_cpu_turns(state)
            save_state(conn, state)
            return render_game(state, cpu_message(state, events))
        finally:
            conn.close()

    @app.post("/undo")
    def undo():
        """Undo the last player move and the following CPU response."""
        conn = connect()
        try:
            state = load_state(conn)
            if not state["history"]:
                return render_game(state, t("spec.message.m010"))
            snapshot = state["history"].pop()
            state["board"] = snapshot["board"]
            state["turn"] = snapshot.get("turn", "black")
            state["status"] = snapshot.get("status", "playing")
            state["hint"] = None
            save_state(conn, state)
            return render_game(state, t("spec.message.m009"))
        finally:
            conn.close()

    @app.post("/hint")
    def hint():
        """Mark the best move for the player as a hint."""
        conn = connect()
        try:
            state = load_state(conn)
            if state["status"] != "playing":
                return render_game(state, status_message(state))
            hint_move = best_hint(state["board"])
            if hint_move is None:
                return render_game(state, t("spec.message.m002"))
            state["hint"] = hint_move
            save_state(conn, state)
            return render_game(
                state, t("spec.message.m008", row=hint_move[0], col=hint_move[1])
            )
        finally:
            conn.close()

    @app.get("/api/state")
    def api_state():
        """Return the current game state as JSON."""
        conn = connect()
        try:
            state = load_state(conn)
        finally:
            conn.close()
        moves = (
            legal_moves(state["board"], BLACK)
            if state["status"] == "playing" and state["turn"] == "black"
            else []
        )
        return jsonify(
            {
                "board": state["board"], "turn": state["turn"],
                "difficulty": state["difficulty"], "status": state["status"],
                "legal_moves": moves, "hint": state["hint"],
            }
        )

    return app
