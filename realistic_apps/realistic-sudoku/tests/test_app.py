"""Acceptance and end-to-end tests for the Sudoku application."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from flask import Response
from flask.testing import FlaskClient

from app import _candidates, _count_solutions, create_app
from app.i18n import t

TARGETS = {"easy": 40, "normal": 32, "hard": 26}


@pytest.fixture()
def client(tmp_path: Path) -> FlaskClient:
    """Return a test client backed by a temporary database."""
    return create_app(str(tmp_path / "test.db")).test_client()


def _state(client: FlaskClient) -> dict:
    """Return the JSON state of the current game."""
    response = client.get("/api/state")
    assert response.status_code == 200
    return response.get_json()


def _page(response: Response) -> str:
    """Return the decoded HTML of a response."""
    return response.get_data(as_text=True)


def _empty_cells(state: dict) -> list[int]:
    """Return the indexes of the empty cells."""
    return [idx for idx, value in enumerate(state["values"]) if value == 0]


def _testids(html: str) -> set[str]:
    """Return the data-testid values present in the HTML."""
    return set(re.findall(r'data-testid="([^"]+)"', html))


def _fill_solution(client: FlaskClient, state: dict, skip: int | None = None) -> None:
    """Enter the solution into every empty cell except the skipped one."""
    for idx in _empty_cells(state):
        if idx == skip:
            continue
        client.post(f"/cell/{idx}", data={"value": str(state["solution"][idx])})


def esc(value: str) -> str:
    """Escape message text the same way Jinja autoescape does."""
    from markupsafe import escape

    return str(escape(value))


def test_index_renders_board_and_controls(client: FlaskClient) -> None:
    """The board page exposes the required test ids and viewport."""
    response = client.get("/")
    assert response.status_code == 200
    html = _page(response)
    ids = _testids(html)
    for name in (
        "message",
        "button-new",
        "difficulty",
        "button-check",
        "button-hint",
        "button-candidates",
        "button-reset",
    ):
        assert name in ids
    assert 'name="viewport"' in html
    assert t("app.title") in html
    state = _state(client)
    editable = [idx for idx in range(81) if not state["givens"][idx]]
    fixed = [idx for idx in range(81) if state["givens"][idx]]
    assert editable
    assert all(f"cell-{idx}" in ids for idx in editable)
    assert all(f"given-{idx}" in ids for idx in fixed)
    assert all(f"cell-{idx}" not in ids for idx in fixed)
    idx = editable[0]
    assert f'action="/cell/{idx}"' in html
    assert 'name="value"' in html
    given_idx = fixed[0]
    assert f'data-testid="given-{given_idx}">{state["values"][given_idx]}<' in html


def test_first_launch_creates_easy_game(client: FlaskClient) -> None:
    """A missing game row is filled with a generated easy puzzle."""
    state = _state(client)
    assert state["difficulty"] == "easy"
    assert sum(state["givens"]) == TARGETS["easy"]
    assert _empty_cells(state)


@pytest.mark.parametrize(
    ("difficulty", "clues"),
    [("easy", 40), ("normal", 32), ("hard", 26)],
)
def test_new_game_sets_clue_count(
    client: FlaskClient, difficulty: str, clues: int
) -> None:
    """A new game stores the requested difficulty and clue count."""
    response = client.post("/new", data={"difficulty": difficulty})
    assert response.status_code == 200
    assert esc(t("spec.message.m001")) in _page(response)
    state = _state(client)
    assert state["difficulty"] == difficulty
    assert sum(state["givens"]) == clues
    assert len(_empty_cells(state)) == 81 - clues
    assert state["values"] == state["puzzle"]
    assert state["status"] == "playing"
    assert state["candidates"] == _candidates(state["values"])


@pytest.mark.parametrize("difficulty", ["easy", "normal", "hard"])
def test_generated_puzzle_has_one_solution(
    client: FlaskClient, difficulty: str
) -> None:
    """Generated puzzles are unique and match a completed grid."""
    assert client.post("/new", data={"difficulty": difficulty}).status_code == 200
    state = _state(client)
    puzzle = state["puzzle"]
    solution = state["solution"]
    assert _count_solutions(puzzle) == 1
    assert sorted(solution) == sorted(list(range(1, 10)) * 9)
    for row in range(9):
        assert sorted(solution[row * 9: row * 9 + 9]) == list(range(1, 10))
    for col in range(9):
        assert sorted(solution[col::9]) == list(range(1, 10))
    for box in range(9):
        cells = [
            (box // 3 * 3 + r) * 9 + box % 3 * 3 + c
            for r in range(3)
            for c in range(3)
        ]
        assert sorted(solution[cell] for cell in cells) == list(range(1, 10))
    for idx in range(81):
        assert puzzle[idx] in (0, solution[idx])
        assert state["givens"][idx] == (puzzle[idx] != 0)


def test_check_reports_empty_wrong_and_correct(client: FlaskClient) -> None:
    """Check reports empty cells, mistakes, and the completed board."""
    client.post("/new", data={"difficulty": "easy"})
    state = _state(client)
    response = client.post("/check")
    assert response.status_code == 200
    assert esc(t("spec.message.m004")) in _page(response)
    assert _state(client)["status"] == "playing"

    solution = state["solution"]
    empties = _empty_cells(state)
    first = empties[0]
    response = client.post(f"/cell/{first}", data={"value": str(solution[first])})
    assert response.status_code == 200
    assert esc(t("spec.message.m004")) in _page(client.post("/check"))

    _fill_solution(client, state)
    wrong_idx = empties[0]
    wrong = (solution[wrong_idx] % 9) + 1
    response = client.post(f"/cell/{wrong_idx}", data={"value": str(wrong)})
    assert response.status_code == 200
    response = client.post("/check")
    assert esc(t("spec.message.m005")) in _page(response)
    assert _state(client)["status"] == "playing"

    client.post(f"/cell/{wrong_idx}", data={"value": str(solution[wrong_idx])})
    response = client.post("/check")
    assert esc(t("spec.message.m003")) in _page(response)
    assert _state(client)["status"] == "completed"


def test_hint_fills_first_empty_cell(client: FlaskClient) -> None:
    """Hint fills the first empty cell with the solution value."""
    client.post("/new", data={"difficulty": "easy"})
    before = _state(client)
    empties = _empty_cells(before)
    response = client.post("/hint")
    assert response.status_code == 200
    assert esc(t("spec.message.m006")) in _page(response)
    after = _state(client)
    first = empties[0]
    assert after["values"][first] == before["solution"][first]
    assert _empty_cells(after) == empties[1:]
    assert after["status"] == "playing"


def test_candidates_exclude_row_column_and_box(client: FlaskClient) -> None:
    """Candidates omit digits already used in the row, column, and box."""
    client.post("/new", data={"difficulty": "easy"})
    state = _state(client)
    values = state["values"]
    computed = _candidates(values)
    assert len(computed) == 81
    for idx, options in enumerate(computed):
        if values[idx]:
            assert options == []
            continue
        row, col = divmod(idx, 9)
        used = set(values[row * 9: row * 9 + 9]) | set(values[col::9])
        for r in range(row - row % 3, row - row % 3 + 3):
            start = r * 9 + col - col % 3
            used |= set(values[start: start + 3])
        assert options == [digit for digit in range(1, 10) if digit not in used]

    solution = state["solution"]
    idx = _empty_cells(state)[0]
    filled = list(solution)
    filled[idx] = 0
    assert _candidates(filled)[idx] == [solution[idx]]
    assert all(
        _candidates(filled)[cell] == [] for cell in range(81) if cell != idx
    )

    response = client.post("/candidates")
    assert response.status_code == 200
    assert esc(t("spec.message.m007")) in _page(response)
    html = _page(client.get("/"))
    ids = _testids(html)
    empty = _empty_cells(state)
    assert all(f"candidates-{cell}" in ids for cell in empty)
    match = re.search(rf'data-testid="candidates-{idx}"[^>]*>([^<]*)<', html)
    assert match is not None
    assert match.group(1).split() == [str(digit) for digit in computed[idx]]

    response = client.post("/candidates")
    assert response.status_code == 200
    assert "candidates-" not in _page(client.get("/"))


def test_reset_clears_non_givens_and_resumes(client: FlaskClient) -> None:
    """Reset restores the initial puzzle and returns to playing."""
    client.post("/new", data={"difficulty": "easy"})
    state = _state(client)
    _fill_solution(client, state)
    assert esc(t("spec.message.m003")) in _page(client.post("/check"))
    assert _state(client)["status"] == "completed"

    response = client.post("/reset")
    assert response.status_code == 200
    assert esc(t("spec.message.m008")) in _page(response)
    after = _state(client)
    assert after["values"] == after["puzzle"]
    assert after["status"] == "playing"
    assert after["givens"] == state["givens"]


def test_invalid_values_are_rejected(client: FlaskClient) -> None:
    """Values outside 1-9 are rejected without changing the cell."""
    client.post("/new", data={"difficulty": "easy"})
    state = _state(client)
    idx = _empty_cells(state)[0]
    for raw in ("0", "10", "abc"):
        response = client.post(f"/cell/{idx}", data={"value": raw})
        assert response.status_code == 200
        assert esc(t("spec.message.m002")) in _page(response)
        assert _state(client)["values"][idx] == 0

    response = client.post(f"/cell/{idx}", data={"value": "5"})
    assert response.status_code == 200
    assert _state(client)["values"][idx] == 5
    html = _page(client.get("/"))
    assert f'name="value" value="5" data-testid="cell-{idx}"' in html
    response = client.post(f"/cell/{idx}", data={"value": "10"})
    assert esc(t("spec.message.m002")) in _page(response)
    assert _state(client)["values"][idx] == 5
    response = client.post(f"/cell/{idx}", data={"value": ""})
    assert response.status_code == 200
    assert _state(client)["values"][idx] == 0
    html = _page(client.get("/"))
    assert f'name="value" value="" data-testid="cell-{idx}"' in html


def test_given_cells_cannot_be_changed(client: FlaskClient) -> None:
    """Posting to a given cell leaves it unchanged."""
    client.post("/new", data={"difficulty": "easy"})
    state = _state(client)
    idx = next(cell for cell in range(81) if state["givens"][cell])
    original = state["values"][idx]
    other = (original % 9) + 1
    response = client.post(f"/cell/{idx}", data={"value": str(other)})
    assert response.status_code == 200
    after = _state(client)
    assert after["values"][idx] == original
    assert f"given-{idx}" in _testids(_page(client.get("/")))


def test_out_of_range_cell_returns_404(client: FlaskClient) -> None:
    """Cell indexes outside the board return 404."""
    client.post("/new", data={"difficulty": "easy"})
    before = _state(client)
    for path in ("/cell/81", "/cell/999", "/cell/-1", "/cell/abc"):
        assert client.post(path, data={"value": "1"}).status_code == 404
    assert _state(client) == before


def test_api_state_shape(client: FlaskClient) -> None:
    """The state API returns the documented structure."""
    state = _state(client)
    assert set(state) == {
        "puzzle",
        "values",
        "givens",
        "solution",
        "difficulty",
        "status",
        "candidates",
    }
    for key in ("puzzle", "values", "givens", "solution", "candidates"):
        assert len(state[key]) == 81
    assert all(isinstance(value, int) for value in state["puzzle"])
    assert all(isinstance(value, int) for value in state["values"])
    assert all(isinstance(value, int) for value in state["solution"])
    assert all(isinstance(value, bool) for value in state["givens"])
    assert all(isinstance(options, list) for options in state["candidates"])
    assert state["difficulty"] in TARGETS
    assert state["status"] in ("playing", "completed")
    for idx, options in enumerate(state["candidates"]):
        if state["values"][idx]:
            assert options == []
        else:
            assert all(1 <= digit <= 9 for digit in options)


def test_game_persists_across_app_instances(tmp_path: Path) -> None:
    """A stored game survives a new application instance."""
    database = str(tmp_path / "persist.db")
    first = create_app(database).test_client()
    first.post("/new", data={"difficulty": "normal"})
    first.post("/hint")
    before = first.get("/api/state").get_json()
    second = create_app(database).test_client()
    after = second.get("/api/state").get_json()
    assert after == before


def test_full_game_flow(client: FlaskClient) -> None:
    """The browser scenario can be replayed through the routes."""
    assert client.post("/new", data={"difficulty": "easy"}).status_code == 200
    state = _state(client)
    empties = _empty_cells(state)
    assert empties
    idx = empties[0]
    response = client.post(
        f"/cell/{idx}", data={"value": str(state["solution"][idx])}
    )
    assert response.status_code == 200
    assert esc(t("spec.message.m004")) in _page(client.post("/check"))
    remaining = _empty_cells(_state(client))

    response = client.post("/hint")
    assert esc(t("spec.message.m006")) in _page(response)
    after_hint = _state(client)
    assert sum(1 for value in after_hint["values"] if value == 0) == len(remaining) - 1

    response = client.post("/candidates")
    assert esc(t("spec.message.m007")) in _page(response)
    state = _state(client)
    assert any(state["candidates"][cell] for cell in _empty_cells(state))

    response = client.post("/reset")
    assert esc(t("spec.message.m008")) in _page(response)
    state = _state(client)
    assert state["values"] == state["puzzle"]

    empties = _empty_cells(state)
    wrong_idx = empties[0]
    for cell in empties:
        value = state["solution"][cell]
        if cell == wrong_idx:
            value = (value % 9) + 1
        client.post(f"/cell/{cell}", data={"value": str(value)})
    response = client.post("/check")
    assert esc(t("spec.message.m005")) in _page(response)

    solution = state["solution"]
    client.post(
        f"/cell/{wrong_idx}", data={"value": str(solution[wrong_idx])}
    )
    response = client.post("/check")
    assert esc(t("spec.message.m003")) in _page(response)
    assert _state(client)["status"] == "completed"
