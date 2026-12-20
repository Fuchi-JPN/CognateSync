"""Flashcards application with SM-2 spaced repetition scheduling."""

from __future__ import annotations

import os
import sqlite3
from datetime import date, datetime, timedelta

from flask import Flask, abort, current_app, g, redirect, render_template, request

from app.i18n import t

GRADES = ("again", "hard", "good", "easy")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS decks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deck_id INTEGER NOT NULL REFERENCES decks(id),
    front TEXT NOT NULL,
    back TEXT NOT NULL,
    ease REAL NOT NULL DEFAULT 2.5,
    interval_days INTEGER NOT NULL DEFAULT 0,
    repetitions INTEGER NOT NULL DEFAULT 0,
    due TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id INTEGER NOT NULL REFERENCES cards(id),
    grade TEXT NOT NULL,
    reviewed_at TEXT NOT NULL
);
"""


def _msg_deck_created() -> str:
    """Return the deck-created message."""
    return t("spec.message.m001")


def _msg_card_added() -> str:
    """Return the card-added message."""
    return t("spec.message.m002")


def _msg_card_deleted() -> str:
    """Return the card-deleted message."""
    return t("spec.message.m003")


def _msg_empty_card() -> str:
    """Return the empty-card-side message."""
    return t("spec.message.m004")


def _msg_empty_deck() -> str:
    """Return the empty-deck-name message."""
    return t("spec.message.m005")


def _msg_no_due() -> str:
    """Return the no-due-cards message."""
    return t("spec.message.m006")


def _msg_graded() -> str:
    """Return the graded message."""
    return t("spec.message.m007")


def _msg_deck_deleted() -> str:
    """Return the deck-deleted message."""
    return t("spec.message.m008")


_FLASH_MESSAGES = {
    "deck_created": _msg_deck_created,
    "card_added": _msg_card_added,
    "card_deleted": _msg_card_deleted,
    "finished": _msg_no_due,
    "graded": _msg_graded,
    "deck_deleted": _msg_deck_deleted,
}


def _today() -> str:
    """Return today's date as an ISO string."""
    return date.today().isoformat()


def _add_days(day: str, days: int) -> str:
    """Return an ISO date shifted by the given number of days."""
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _get_db() -> sqlite3.Connection:
    """Return the per-request SQLite connection."""
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DB_PATH"])
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")  # cognate:skip
        g.db = conn
    return g.db


def _fetch_deck(db: sqlite3.Connection, deck_id: int) -> sqlite3.Row | None:
    """Return one deck row, or None when it does not exist."""
    return db.execute("SELECT * FROM decks WHERE id = ?", (deck_id,)).fetchone()


def _fetch_card(db: sqlite3.Connection, card_id: str) -> sqlite3.Row | None:
    """Return one card row for a numeric id, or None."""
    if not card_id.isdigit():
        return None
    return db.execute("SELECT * FROM cards WHERE id = ?", (int(card_id),)).fetchone()


def _list_decks(db: sqlite3.Connection, today: str) -> list[sqlite3.Row]:
    """Return decks with their card and due counts."""
    return db.execute(
        """
        SELECT d.id AS id, d.name AS name,
               (SELECT COUNT(*) FROM cards c WHERE c.deck_id = d.id) AS card_count,
               (SELECT COUNT(*) FROM cards c WHERE c.deck_id = d.id AND c.due <= ?) AS due_count
        FROM decks d ORDER BY d.id ASC
        """,
        (today,),
    ).fetchall()


def _deck_cards(db: sqlite3.Connection, deck_id: int) -> list[sqlite3.Row]:
    """Return all cards of a deck in id order."""
    return db.execute(
        "SELECT * FROM cards WHERE deck_id = ? ORDER BY id ASC", (deck_id,)
    ).fetchall()


def _deck_stats(db: sqlite3.Connection, deck_id: int, today: str) -> tuple[int, int, int]:
    """Return (total cards, due today, reviews today) for a deck."""
    total = db.execute(
        "SELECT COUNT(*) FROM cards WHERE deck_id = ?", (deck_id,)
    ).fetchone()[0]
    due = db.execute(
        "SELECT COUNT(*) FROM cards WHERE deck_id = ? AND due <= ?", (deck_id, today)
    ).fetchone()[0]
    reviews = db.execute(
        """
        SELECT COUNT(*) FROM reviews r JOIN cards c ON r.card_id = c.id
        WHERE c.deck_id = ? AND r.reviewed_at = ?
        """,
        (deck_id, today),
    ).fetchone()[0]
    return total, due, reviews


def _due_card(db: sqlite3.Connection, deck_id: int, today: str) -> sqlite3.Row | None:
    """Return the next card due for review (due ascending, then id ascending)."""
    return db.execute(
        """
        SELECT * FROM cards WHERE deck_id = ? AND due <= ?
        ORDER BY due ASC, id ASC LIMIT 1
        """,
        (deck_id, today),
    ).fetchone()


def _scheduled(
    card: sqlite3.Row, grade: str, today: str
) -> tuple[float, int, int, str]:
    """Apply the SM-2 rules and return (ease, interval_days, repetitions, due)."""
    ease = float(card["ease"])
    interval = int(card["interval_days"])
    repetitions = int(card["repetitions"])
    if grade == "again":
        repetitions = 0
        interval = 0
        ease = max(1.3, ease - 0.2)
        due = today
    elif grade == "hard":
        repetitions += 1
        interval = max(1, round(interval * 1.2)) if interval else 1
        due = _add_days(today, interval)
    elif grade == "good":
        repetitions += 1
        if repetitions == 1:
            interval = 1
        elif repetitions == 2:
            interval = 6
        else:
            interval = round(interval * ease)
        due = _add_days(today, interval)
    else:
        repetitions += 1
        interval = 4 if interval == 0 else max(1, round(interval * ease * 1.3))
        ease += 0.15
        due = _add_days(today, interval)
    return ease, interval, repetitions, due


def _message_for_request() -> str | None:
    """Return the translated message for the current msg query code."""
    code = request.args.get("msg", "")
    builder = _FLASH_MESSAGES.get(code)
    return builder() if builder else None


def create_app(db_path: str | None = None) -> Flask:
    """Create the Flask application and ensure the schema exists."""
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or os.environ.get("APP_DB", "app.db")
    app.jinja_env.globals["t"] = t

    conn = sqlite3.connect(app.config["DB_PATH"])
    conn.executescript(_SCHEMA)
    conn.commit()
    conn.close()

    @app.teardown_appcontext
    def close_db(exc: BaseException | None) -> None:
        """Close the per-request database connection."""
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.route("/")
    def deck_list():
        """Render the deck list with card and due counts."""
        db = _get_db()
        return render_template(
            "deck_list.html",
            decks=_list_decks(db, _today()),
            message=_message_for_request(),
        )

    @app.route("/decks", methods=["POST"])
    def create_deck():
        """Create a deck, or reject an empty name."""
        db = _get_db()
        name = (request.form.get("name") or "").strip()
        if not name:
            return render_template(
                "deck_list.html",
                decks=_list_decks(db, _today()),
                message=_msg_empty_deck(),
            )
        db.execute("INSERT INTO decks (name) VALUES (?)", (name,))
        db.commit()
        return redirect("/?msg=deck_created")

    @app.route("/decks/<int:deck_id>/delete", methods=["POST"])
    def delete_deck(deck_id: int):
        """Delete a deck together with its cards and review logs."""
        db = _get_db()
        if _fetch_deck(db, deck_id) is None:
            abort(404)
        db.execute(
            "DELETE FROM reviews WHERE card_id IN (SELECT id FROM cards WHERE deck_id = ?)",
            (deck_id,),
        )
        db.execute("DELETE FROM cards WHERE deck_id = ?", (deck_id,))
        db.execute("DELETE FROM decks WHERE id = ?", (deck_id,))
        db.commit()
        return redirect("/?msg=deck_deleted")

    @app.route("/decks/<int:deck_id>")
    def deck_detail(deck_id: int):
        """Render the deck detail page with cards and statistics."""
        db = _get_db()
        deck = _fetch_deck(db, deck_id)
        if deck is None:
            abort(404)
        total, due, reviews = _deck_stats(db, deck_id, _today())
        return render_template(
            "deck_detail.html",
            deck=deck,
            cards=_deck_cards(db, deck_id),
            total=total,
            due=due,
            reviews=reviews,
            message=_message_for_request(),
        )

    @app.route("/decks/<int:deck_id>/cards", methods=["POST"])
    def add_card(deck_id: int):
        """Add a card, or reject an empty front or back."""
        db = _get_db()
        deck = _fetch_deck(db, deck_id)
        if deck is None:
            abort(404)
        front = (request.form.get("front") or "").strip()
        back = (request.form.get("back") or "").strip()
        if not front or not back:
            total, due, reviews = _deck_stats(db, deck_id, _today())
            return render_template(
                "deck_detail.html",
                deck=deck,
                cards=_deck_cards(db, deck_id),
                total=total,
                due=due,
                reviews=reviews,
                message=_msg_empty_card(),
            )
        today = _today()
        db.execute(
            "INSERT INTO cards (deck_id, front, back, due, created_at) VALUES (?, ?, ?, ?, ?)",
            (deck_id, front, back, today, datetime.now().isoformat(timespec="seconds")),
        )
        db.commit()
        return redirect(f"/decks/{deck_id}?msg=card_added")

    @app.route("/cards/<int:card_id>/delete", methods=["POST"])
    def delete_card(card_id: int):
        """Delete a card together with its review logs."""
        db = _get_db()
        card = _fetch_card(db, str(card_id))
        if card is None:
            abort(404)
        deck_id = card["deck_id"]
        db.execute("DELETE FROM reviews WHERE card_id = ?", (card_id,))
        db.execute("DELETE FROM cards WHERE id = ?", (card_id,))
        db.commit()
        return redirect(f"/decks/{deck_id}?msg=card_deleted")

    @app.route("/decks/<int:deck_id>/review")
    def review(deck_id: int):
        """Show the next due card's front, or the no-due message."""
        db = _get_db()
        deck = _fetch_deck(db, deck_id)
        if deck is None:
            abort(404)
        card = _due_card(db, deck_id, _today())
        message = _message_for_request()
        if card is None and message is None:
            message = _msg_no_due()
        return render_template(
            "review.html", deck=deck, card=card, show_back=False, message=message
        )

    @app.route("/decks/<int:deck_id>/review/show", methods=["POST"])
    def show_answer(deck_id: int):
        """Show the back of the chosen card with the grade buttons."""
        db = _get_db()
        deck = _fetch_deck(db, deck_id)
        if deck is None:
            abort(404)
        card = _fetch_card(db, request.form.get("card_id", ""))
        if card is None or card["deck_id"] != deck_id:
            abort(404)
        return render_template(
            "review.html", deck=deck, card=card, show_back=True, message=None
        )

    @app.route("/decks/<int:deck_id>/review/grade", methods=["POST"])
    def grade_card(deck_id: int):
        """Grade a due card, update its schedule, and log the review."""
        db = _get_db()
        if _fetch_deck(db, deck_id) is None:
            abort(404)
        card = _fetch_card(db, request.form.get("card_id", ""))
        if card is None or card["deck_id"] != deck_id:
            abort(404)
        grade = request.form.get("grade", "")
        if grade not in GRADES:
            abort(400)
        today = _today()
        if card["due"] > today:
            abort(400)
        ease, interval, repetitions, due = _scheduled(card, grade, today)
        db.execute(
            "UPDATE cards SET ease = ?, interval_days = ?, repetitions = ?, due = ? WHERE id = ?",
            (ease, interval, repetitions, due, card["id"]),
        )
        db.execute(
            "INSERT INTO reviews (card_id, grade, reviewed_at) VALUES (?, ?, ?)",
            (card["id"], grade, today),
        )
        db.commit()
        remaining = db.execute(
            "SELECT COUNT(*) FROM cards WHERE deck_id = ? AND due <= ?", (deck_id, today)
        ).fetchone()[0]
        code = "finished" if remaining == 0 else "graded"
        return redirect(f"/decks/{deck_id}/review?msg={code}")

    return app


__all__ = ["create_app"]
