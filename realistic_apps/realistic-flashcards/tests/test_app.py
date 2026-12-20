"""Acceptance and end-to-end tests for the flashcards application."""

from __future__ import annotations

import re
import sqlite3
from datetime import date, timedelta

import pytest

from app import create_app
from app.i18n import t

TODAY = date.today().isoformat()
TOMORROW = (date.today() + timedelta(days=1)).isoformat()


@pytest.fixture()
def env(tmp_path):
    """Return a test client and its database path."""
    db_path = str(tmp_path / "test.db")
    app = create_app(db_path)
    return app.test_client(), db_path


def _query(db_path: str, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    """Run a SELECT against the test database and return all rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def _execute(db_path: str, sql: str, params: tuple = ()) -> None:
    """Run a mutation against the test database."""
    conn = sqlite3.connect(db_path)
    conn.execute(sql, params)
    conn.commit()
    conn.close()


def _first_deck_id(db_path: str) -> int:
    """Return the id of the first deck."""
    return _query(db_path, "SELECT id FROM decks ORDER BY id ASC")[0]["id"]


def _card(db_path: str, card_id: int) -> sqlite3.Row:
    """Return one card row."""
    return _query(db_path, "SELECT * FROM cards WHERE id = ?", (card_id,))[0]


def _make_deck(client, name: str = "deck1"):
    """Create a deck through the form."""
    return client.post("/decks", data={"name": name}, follow_redirects=True)


def _make_card(client, deck_id: int, front: str = "front1", back: str = "back1"):
    """Add a card through the form."""
    return client.post(
        f"/decks/{deck_id}/cards",
        data={"front": front, "back": back},
        follow_redirects=True,
    )


def _grade(client, deck_id: int, card_id: int, grade: str):
    """Grade a card through the form."""
    return client.post(
        f"/decks/{deck_id}/review/grade",
        data={"card_id": str(card_id), "grade": grade},
        follow_redirects=True,
    )


def _stat(html: str, testid: str) -> str:
    """Extract the rendered text of a stats element."""
    match = re.search(r'data-testid="' + testid + r'">([^<]*)<', html)
    assert match is not None
    return match.group(1)


def _due_card_id(db_path: str, deck_id: int) -> int:
    """Return the id of the next card due for review in a deck."""
    return _query(
        db_path,
        "SELECT id FROM cards WHERE deck_id = ? AND due <= ? ORDER BY due ASC, id ASC LIMIT 1",
        (deck_id, TODAY),
    )[0]["id"]


def esc(value: str) -> str:
    """Escape message text the same way Jinja autoescape does."""
    from markupsafe import escape

    return str(escape(value))


def test_deck_creation_is_listed(env):
    """A created deck appears in the list with the created message."""
    client, db_path = env
    resp = _make_deck(client)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'data-testid="deck-row"' in html
    assert "deck1" in html
    assert esc(t("spec.message.m001")) in html


def test_deck_creation_empty_name_rejected(env):
    """An empty deck name is rejected with the m005 message."""
    client, db_path = env
    resp = client.post("/decks", data={"name": "   "}, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert esc(t("spec.message.m005")) in html
    assert _query(db_path, "SELECT COUNT(*) AS n FROM decks")[0]["n"] == 0


def test_deck_delete_removes_cards_and_logs(env):
    """Deleting a deck removes its cards and review logs."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _card(db_path, _due_card_id(db_path, deck_id))["id"]
    _grade(client, deck_id, card_id, "good")
    resp = client.post(f"/decks/{deck_id}/delete", follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert esc(t("spec.message.m008")) in html
    assert 'data-testid="deck-row"' not in html
    assert _query(db_path, "SELECT COUNT(*) AS n FROM cards")[0]["n"] == 0
    assert _query(db_path, "SELECT COUNT(*) AS n FROM reviews")[0]["n"] == 0


def test_card_creation_is_listed_and_due_today(env):
    """A new card is listed and scheduled as due today with defaults."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    resp = _make_card(client, deck_id)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert esc(t("spec.message.m002")) in html
    assert 'data-testid="card-row"' in html
    assert "front1" in html
    row = _card(db_path, _due_card_id(db_path, deck_id))
    assert row["ease"] == pytest.approx(2.5)
    assert row["interval_days"] == 0
    assert row["repetitions"] == 0
    assert row["due"] == TODAY


def test_card_creation_empty_front_rejected(env):
    """An empty front or back is rejected with the m004 message."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    resp = client.post(
        f"/decks/{deck_id}/cards", data={"front": "", "back": "back1"}
    )
    html = resp.get_data(as_text=True)
    assert esc(t("spec.message.m004")) in html
    assert _query(db_path, "SELECT COUNT(*) AS n FROM cards")[0]["n"] == 0
    resp = client.post(
        f"/decks/{deck_id}/cards", data={"front": "front1", "back": " "}
    )
    assert esc(t("spec.message.m004")) in resp.get_data(as_text=True)
    assert _query(db_path, "SELECT COUNT(*) AS n FROM cards")[0]["n"] == 0


def test_card_delete(env):
    """Deleting a card removes it and its review logs."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _due_card_id(db_path, deck_id)
    _grade(client, deck_id, card_id, "again")
    resp = client.post(f"/cards/{card_id}/delete", follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert esc(t("spec.message.m003")) in html
    assert 'data-testid="card-row"' not in html
    assert _query(db_path, "SELECT COUNT(*) AS n FROM cards")[0]["n"] == 0
    assert _query(db_path, "SELECT COUNT(*) AS n FROM reviews")[0]["n"] == 0


def test_review_shows_front_then_back(env):
    """The review page shows the front, then the back after show."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    resp = client.get(f"/decks/{deck_id}/review")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'data-testid="review-front"' in html
    assert "front1" in html
    assert 'data-testid="review-back"' not in html
    card_id = _due_card_id(db_path, deck_id)
    resp = client.post(
        f"/decks/{deck_id}/review/show", data={"card_id": str(card_id)}
    )
    html = resp.get_data(as_text=True)
    assert 'data-testid="review-back"' in html
    assert "back1" in html
    for testid in ("grade-again", "grade-hard", "grade-good", "grade-easy"):
        assert f'data-testid="{testid}"' in html


def test_review_without_due_cards_shows_m006(env):
    """A deck without due cards shows the m006 message."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    resp = client.get(f"/decks/{deck_id}/review")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert esc(t("spec.message.m006")) in html
    assert 'data-testid="review-front"' not in html


def test_review_order_is_due_then_id(env):
    """The oldest due card is shown first, then the lowest id."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id, front="card-a", back="back-a")
    _make_card(client, deck_id, front="card-b", back="back-b")
    second_id = _query(
        db_path, "SELECT id FROM cards ORDER BY id ASC"
    )[1]["id"]
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    _execute(
        db_path, "UPDATE cards SET due = ? WHERE id = ?", (yesterday, second_id)
    )
    resp = client.get(f"/decks/{deck_id}/review")
    html = resp.get_data(as_text=True)
    match = re.search(r'data-testid="review-front">([^<]*)<', html)
    assert match is not None
    assert match.group(1) == "card-b"


def test_grade_good_first_card(env):
    """Good on a new card sets interval 1 and due tomorrow."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _due_card_id(db_path, deck_id)
    resp = _grade(client, deck_id, card_id, "good")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert esc(t("spec.message.m006")) in html
    row = _card(db_path, card_id)
    assert row["repetitions"] == 1
    assert row["interval_days"] == 1
    assert row["ease"] == pytest.approx(2.5)
    assert row["due"] == TOMORROW
    logs = _query(db_path, "SELECT * FROM reviews")
    assert len(logs) == 1
    assert logs[0]["grade"] == "good"
    assert logs[0]["reviewed_at"] == TODAY


def test_grade_again_resets_and_lowers_ease(env):
    """Again resets repetitions and interval and lowers ease to the floor."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _due_card_id(db_path, deck_id)
    for _ in range(7):
        resp = _grade(client, deck_id, card_id, "again")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert esc(t("spec.message.m007")) in html
    row = _card(db_path, card_id)
    assert row["repetitions"] == 0
    assert row["interval_days"] == 0
    assert row["ease"] == pytest.approx(1.3)
    assert row["due"] == TODAY
    assert _query(db_path, "SELECT COUNT(*) AS n FROM reviews")[0]["n"] == 7


def test_grade_hard_first_card(env):
    """Hard on a new card sets interval 1 without changing ease."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _due_card_id(db_path, deck_id)
    _grade(client, deck_id, card_id, "hard")
    row = _card(db_path, card_id)
    assert row["repetitions"] == 1
    assert row["interval_days"] == 1
    assert row["ease"] == pytest.approx(2.5)
    assert row["due"] == TOMORROW


def test_grade_easy_first_card(env):
    """Easy on a new card sets interval 4 and raises ease."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _due_card_id(db_path, deck_id)
    _grade(client, deck_id, card_id, "easy")
    row = _card(db_path, card_id)
    assert row["repetitions"] == 1
    assert row["interval_days"] == 4
    assert row["ease"] == pytest.approx(2.65)
    assert row["due"] == (date.today() + timedelta(days=4)).isoformat()


def test_grade_good_progression(env):
    """Good grows the interval 1, 6, then interval * ease."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _due_card_id(db_path, deck_id)
    _grade(client, deck_id, card_id, "good")
    row = _card(db_path, card_id)
    assert row["interval_days"] == 1
    _execute(db_path, "UPDATE cards SET due = ? WHERE id = ?", (TODAY, card_id))
    _grade(client, deck_id, card_id, "good")
    row = _card(db_path, card_id)
    assert row["repetitions"] == 2
    assert row["interval_days"] == 6
    assert row["due"] == (date.today() + timedelta(days=6)).isoformat()
    _execute(db_path, "UPDATE cards SET due = ? WHERE id = ?", (TODAY, card_id))
    _grade(client, deck_id, card_id, "good")
    row = _card(db_path, card_id)
    assert row["repetitions"] == 3
    assert row["interval_days"] == 15
    assert row["due"] == (date.today() + timedelta(days=15)).isoformat()


def test_grade_hard_and_easy_from_interval(env):
    """Hard multiplies by 1.2 and easy by ease * 1.3 from an interval."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _due_card_id(db_path, deck_id)
    _execute(
        db_path,
        "UPDATE cards SET interval_days = ?, repetitions = ? WHERE id = ?",
        (6, 2, card_id),
    )
    _grade(client, deck_id, card_id, "hard")
    row = _card(db_path, card_id)
    assert row["interval_days"] == 7
    assert row["ease"] == pytest.approx(2.5)
    _execute(
        db_path,
        "UPDATE cards SET interval_days = ?, repetitions = ?, due = ? WHERE id = ?",
        (6, 2, TODAY, card_id),
    )
    _grade(client, deck_id, card_id, "easy")
    row = _card(db_path, card_id)
    assert row["interval_days"] == 20
    assert row["ease"] == pytest.approx(2.65)


def test_grade_invalid_returns_400(env):
    """An invalid grade value is rejected with 400."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _due_card_id(db_path, deck_id)
    resp = client.post(
        f"/decks/{deck_id}/review/grade",
        data={"card_id": str(card_id), "grade": "perfect"},
    )
    assert resp.status_code == 400
    assert _query(db_path, "SELECT COUNT(*) AS n FROM reviews")[0]["n"] == 0


def test_grade_not_due_returns_400(env):
    """Grading when no card is due is rejected with 400."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id)
    card_id = _due_card_id(db_path, deck_id)
    _grade(client, deck_id, card_id, "good")
    resp = client.post(
        f"/decks/{deck_id}/review/grade",
        data={"card_id": str(card_id), "grade": "good"},
    )
    assert resp.status_code == 400


def test_stats_reflect_reviews(env):
    """Deck statistics show totals, due count, and today's reviews."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id, front="card-a", back="back-a")
    _make_card(client, deck_id, front="card-b", back="back-b")
    card_id = _due_card_id(db_path, deck_id)
    _grade(client, deck_id, card_id, "good")
    resp = client.get(f"/decks/{deck_id}")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "2" in _stat(html, "stat-total")
    assert "1" in _stat(html, "stat-due")
    assert "1" in _stat(html, "stat-reviews")


def test_deck_list_shows_counts(env):
    """The deck list shows card and due counts per deck."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    _make_card(client, deck_id, front="card-a", back="back-a")
    _make_card(client, deck_id, front="card-b", back="back-b")
    card_id = _due_card_id(db_path, deck_id)
    _grade(client, deck_id, card_id, "good")
    resp = client.get("/")
    html = resp.get_data(as_text=True)
    row = re.search(r'data-testid="deck-row".*?</tr>', html, re.S)
    assert row is not None
    assert ">2<" in row.group(0)
    assert ">1<" in row.group(0)


def test_missing_deck_returns_404(env):
    """Unknown deck ids return 404 on every deck route."""
    client, _ = env
    assert client.get("/decks/999").status_code == 404
    assert client.get("/decks/999/review").status_code == 404
    assert client.post("/decks/999/delete").status_code == 404
    assert client.post("/decks/999/cards", data={"front": "f", "back": "b"}).status_code == 404


def test_missing_card_returns_404(env):
    """Unknown card ids return 404 on card routes."""
    client, db_path = env
    _make_deck(client)
    deck_id = _first_deck_id(db_path)
    assert client.post("/cards/999/delete").status_code == 404
    resp = client.post(
        f"/decks/{deck_id}/review/show", data={"card_id": "999"}
    )
    assert resp.status_code == 404
    resp = client.post(
        f"/decks/{deck_id}/review/grade",
        data={"card_id": "999", "grade": "good"},
    )
    assert resp.status_code == 404


def test_card_from_other_deck_returns_404(env):
    """A card belonging to another deck is not found."""
    client, db_path = env
    _make_deck(client, "deck-a")
    _make_deck(client, "deck-b")
    deck_a = _query(db_path, "SELECT id FROM decks ORDER BY id ASC")[0]["id"]
    deck_b = _query(db_path, "SELECT id FROM decks ORDER BY id ASC")[1]["id"]
    _make_card(client, deck_a)
    card_id = _due_card_id(db_path, deck_a)
    resp = client.post(
        f"/decks/{deck_b}/review/show", data={"card_id": str(card_id)}
    )
    assert resp.status_code == 404
    resp = client.post(
        f"/decks/{deck_b}/review/grade",
        data={"card_id": str(card_id), "grade": "good"},
    )
    assert resp.status_code == 404


def test_e2e_scenario(env):
    """The full scenario: create, add, review, grade, then check stats."""
    client, db_path = env
    resp = _make_deck(client)
    assert 'data-testid="deck-row"' in resp.get_data(as_text=True)
    deck_id = _first_deck_id(db_path)
    resp = _make_card(client, deck_id)
    assert 'data-testid="card-row"' in resp.get_data(as_text=True)
    card_id = _due_card_id(db_path, deck_id)
    resp = client.get(f"/decks/{deck_id}/review")
    assert "front1" in resp.get_data(as_text=True)
    resp = client.post(
        f"/decks/{deck_id}/review/show", data={"card_id": str(card_id)}
    )
    assert "back1" in resp.get_data(as_text=True)
    resp = _grade(client, deck_id, card_id, "good")
    html = resp.get_data(as_text=True)
    assert esc(t("spec.message.m006")) in html
    resp = client.get(f"/decks/{deck_id}")
    html = resp.get_data(as_text=True)
    assert "1" in _stat(html, "stat-total")
    assert "0" in _stat(html, "stat-due")
    assert "1" in _stat(html, "stat-reviews")
