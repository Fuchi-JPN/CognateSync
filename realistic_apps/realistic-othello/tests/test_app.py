"""Acceptance tests for the Othello application."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from flask.testing import FlaskClient

import app as othello
from app import create_app
from app.i18n import t


def make_client(tmp_path: Path) -> FlaskClient:
    """Create a test client backed by an isolated database."""
    return create_app(str(tmp_path / "test.db")).test_client()


def state_of(client: FlaskClient) -> dict:
    """Return the current state from the JSON API."""
    return client.get("/api/state").get_json()


def stone_total(board: list[list[int]]) -> int:
    """Return the number of stones on the board."""
    return sum(1 for row in board for stone in row if stone != 0)


def write_state(
    db_path: str,
    board: list[list[int]],
    turn: str = "black",
    difficulty: str = "easy",
    status: str = "playing",
    hint: list[int] | None = None,
    history: list[dict] | None = None,
) -> None:
    """Replace the stored game state for scenario setup."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE games SET board=?, turn=?, difficulty=?, history=?, status=?, "
            "hint=? WHERE id=1",
            (
                json.dumps(board),
                turn,
                difficulty,
                json.dumps(history or []),
                status,
                json.dumps(hint),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def esc(value: str) -> str:
    """Escape message text the same way Jinja autoescape does."""
    from markupsafe import escape

    return str(escape(value))


def test_new_game_initial_state(tmp_path: Path) -> None:
    """A new game shows the standard opening position."""
    client = make_client(tmp_path)
    response = client.post("/new", data={"difficulty": "easy"})
    assert response.status_code == 200
    assert esc(t("spec.message.m011")) in response.get_data(as_text=True)
    state = state_of(client)
    board = state["board"]
    assert len(board) == 8
    assert all(len(row) == 8 for row in board)
    assert sum(row.count(1) for row in board) == 2
    assert sum(row.count(2) for row in board) == 2
    assert board[3][3] == 2
    assert board[4][4] == 2
    assert board[3][4] == 1
    assert board[4][3] == 1
    assert state["turn"] == "black"
    assert state["difficulty"] == "easy"
    assert state["status"] == "playing"
    assert state["hint"] is None
    assert len(state["legal_moves"]) == 4
    assert esc(t("spec.message.m001")) in client.get("/").get_data(as_text=True)


def test_invalid_difficulty_falls_back_to_normal(tmp_path: Path) -> None:
    """An unknown difficulty is treated as normal."""
    client = make_client(tmp_path)
    client.post("/new", data={"difficulty": "impossible"})
    assert state_of(client)["difficulty"] == "normal"


def test_hint_marks_a_legal_cell(tmp_path: Path) -> None:
    """The hint marks one legal cell and is exposed by the API."""
    client = make_client(tmp_path)
    client.post("/new", data={"difficulty": "normal"})
    response = client.post("/hint")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    state = state_of(client)
    hint = state["hint"]
    assert hint == [2, 3]
    assert hint in state["legal_moves"]
    assert esc(t("spec.message.m008", row=hint[0], col=hint[1])) in page
    assert page.count('data-hint="1"') == 1
    marker = f'data-testid="cell-{hint[0]}-{hint[1]}"'
    start = page.index(marker)
    tag_start = page.rfind("<button", 0, start)
    tag_end = page.index(">", start)
    assert 'data-hint="1"' in page[tag_start:tag_end]


def test_legal_move_flips_stones_and_cpu_responds(tmp_path: Path) -> None:
    """A legal move flips stones and the CPU answers immediately."""
    client = make_client(tmp_path)
    client.post("/new", data={"difficulty": "easy"})
    before = state_of(client)
    row, col = before["legal_moves"][0]
    response = client.post(f"/move/{row}/{col}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    after = state_of(client)
    assert after["board"] != before["board"]
    assert after["turn"] == "black"
    assert after["status"] == "playing"
    assert stone_total(after["board"]) == stone_total(before["board"]) + 2
    assert esc(t("spec.message.m003")) in page


def test_invalid_move_is_rejected(tmp_path: Path) -> None:
    """Illegal and occupied cells are rejected without changing the state."""
    client = make_client(tmp_path)
    client.post("/new", data={"difficulty": "easy"})
    before = state_of(client)
    illegal = client.post("/move/0/0")
    assert illegal.status_code == 400
    assert esc(t("spec.message.m002")) in illegal.get_data(as_text=True)
    assert state_of(client) == before
    occupied = client.post("/move/3/3")
    assert occupied.status_code == 400
    assert state_of(client) == before


def test_undo_restores_previous_state(tmp_path: Path) -> None:
    """Undo restores the position before the last player move."""
    client = make_client(tmp_path)
    client.post("/new", data={"difficulty": "easy"})
    before = state_of(client)
    row, col = before["legal_moves"][0]
    client.post(f"/move/{row}/{col}")
    moved = state_of(client)
    assert moved["board"] != before["board"]
    response = client.post("/undo")
    assert response.status_code == 200
    assert esc(t("spec.message.m009")) in response.get_data(as_text=True)
    assert state_of(client) == before


def test_undo_without_history_shows_message(tmp_path: Path) -> None:
    """Undo without a previous move reports that nothing can be undone."""
    client = make_client(tmp_path)
    client.post("/new", data={"difficulty": "easy"})
    before = state_of(client)
    response = client.post("/undo")
    assert response.status_code == 200
    assert esc(t("spec.message.m010")) in response.get_data(as_text=True)
    assert state_of(client) == before


def test_final_move_black_win(tmp_path: Path) -> None:
    """Filling the board with more black stones shows the win message."""
    db_path = str(tmp_path / "test.db")
    client = create_app(db_path).test_client()
    board = [[1] * 8 for _ in range(8)]
    board[0][1] = 2
    board[0][2] = 0
    write_state(db_path, board)
    response = client.post("/move/0/2")
    assert response.status_code == 200
    state = state_of(client)
    assert state["status"] == "black_win"
    assert state["legal_moves"] == []
    assert esc(t("spec.message.m005")) in response.get_data(as_text=True)


def test_final_move_white_win(tmp_path: Path) -> None:
    """A final move that leaves fewer black stones shows the CPU win message."""
    db_path = str(tmp_path / "test.db")
    client = create_app(db_path).test_client()
    board = [[2] * 8 for _ in range(8)]
    board[0][0] = 1
    board[0][2] = 0
    write_state(db_path, board)
    response = client.post("/move/0/2")
    assert response.status_code == 200
    state = state_of(client)
    assert state["status"] == "white_win"
    assert esc(t("spec.message.m006")) in response.get_data(as_text=True)


def test_final_move_draw(tmp_path: Path) -> None:
    """A final move that equalizes the stone counts shows the draw message."""
    db_path = str(tmp_path / "test.db")
    client = create_app(db_path).test_client()
    board = [[2] * 8 for _ in range(8)]
    cells = {(0, 0), (0, 3), (1, 1), (1, 2), (1, 3)}
    for row in range(2, 8):
        for col in range(8):
            if len(cells) < 30:
                cells.add((row, col))
    for row, col in cells:
        board[row][col] = 1
    board[0][2] = 0
    write_state(db_path, board)
    response = client.post("/move/0/2")
    assert response.status_code == 200
    state = state_of(client)
    assert state["status"] == "draw"
    assert esc(t("spec.message.m007")) in response.get_data(as_text=True)


def test_cpu_passes_without_legal_move() -> None:
    """The CPU passes and returns the turn when it has no legal move."""
    board = [[0] * 8 for _ in range(8)]
    board[0][0] = 1
    board[0][1] = 2
    state = {
        "board": board,
        "turn": "white",
        "difficulty": "easy",
        "history": [],
        "status": "playing",
        "hint": None,
    }
    events = othello.play_cpu_turns(state)
    assert events == ["pass"]
    assert state["turn"] == "black"
    assert state["status"] == "playing"
    assert othello.cpu_message(state, events) == t("spec.message.m004")


def test_game_runs_to_completion(tmp_path: Path) -> None:
    """Repeated legal moves drive the game to a final result."""
    client = make_client(tmp_path)
    client.post("/new", data={"difficulty": "easy"})
    page = ""
    for _ in range(80):
        state = state_of(client)
        if state["status"] != "playing":
            break
        assert state["legal_moves"]
        row, col = state["legal_moves"][0]
        page = client.post(f"/move/{row}/{col}").get_data(as_text=True)
    final = state_of(client)
    assert final["status"] != "playing"
    assert final["legal_moves"] == []
    if final["status"] == "black_win":
        expected = t("spec.message.m005")
    elif final["status"] == "white_win":
        expected = t("spec.message.m006")
    else:
        expected = t("spec.message.m007")
    assert expected in page
