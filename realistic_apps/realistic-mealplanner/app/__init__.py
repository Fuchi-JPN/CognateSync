"""Recipe and weekly meal planner application."""

from __future__ import annotations

import math
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta

from flask import Flask, render_template, request

from app.i18n import t

MEAL_TYPES = ("breakfast", "lunch", "dinner")

SCHEMA = """
CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    servings INTEGER NOT NULL DEFAULT 1,
    tags TEXT NOT NULL DEFAULT '',
    instructions TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS ingredients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    quantity REAL NOT NULL,
    unit TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plan (
    date TEXT NOT NULL,
    meal_type TEXT NOT NULL,
    recipe_id INTEGER NOT NULL,
    UNIQUE (date, meal_type)
);
"""


def _week_start(value: str | None) -> date:
    """Resolve a start date, defaulting to the Monday of the current week."""
    if value:
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    today = date.today()
    return today - timedelta(days=today.weekday())


def _format_quantity(value: float) -> str:
    """Format a quantity without trailing zeros."""
    rounded = round(float(value), 6)
    if rounded == int(rounded):
        return str(int(rounded))
    return f"{rounded:g}"


def _parse_servings(raw: str) -> int:
    """Parse servings, falling back to one for invalid values."""
    try:
        value = int(raw.strip())
    except ValueError:
        return 1
    return value if value >= 1 else 1


def _normalize_tags(raw: str) -> str:
    """Normalize a comma-separated tag list."""
    return ",".join(tag.strip() for tag in raw.split(",") if tag.strip())


def _parse_ingredients(raw: str) -> list[tuple[str, float, str]] | None:
    """Parse ingredient lines, returning None when a line is malformed."""
    parsed: list[tuple[str, float, str]] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = line.split(",")
        if len(parts) != 3:
            return None
        name, quantity_text, unit = (part.strip() for part in parts)
        if not name or not unit:
            return None
        try:
            quantity = float(quantity_text)
        except ValueError:
            return None
        if not math.isfinite(quantity) or quantity <= 0:
            return None
        parsed.append((name, quantity, unit))
    return parsed


def _empty_form() -> dict[str, str]:
    """Return blank recipe form values."""
    return {"name": "", "servings": "", "tags": "", "instructions": "", "ingredients_text": ""}


def _form_values() -> dict[str, str]:
    """Return recipe form values from the current request."""
    return {
        "name": (request.form.get("name") or "").strip(),
        "servings": request.form.get("servings") or "",
        "tags": request.form.get("tags") or "",
        "instructions": request.form.get("instructions") or "",
        "ingredients_text": request.form.get("ingredients") or "",
    }


def _validate_recipe_form(form: dict[str, str]) -> tuple[str | None, list[tuple[str, float, str]] | None]:
    """Validate recipe form values and return an error message or parsed ingredients."""
    if not form["name"]:
        return t("spec.message.m005"), None
    ingredients = _parse_ingredients(form["ingredients_text"])
    if ingredients is None:
        return t("spec.message.m006"), None
    return None, ingredients


def create_app(db_path: str | None = None) -> Flask:
    """Create the meal planner application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    app.config["DATABASE"] = db_path or os.environ.get("APP_DB", "app.db")

    @contextmanager
    def open_db() -> Iterator[sqlite3.Connection]:
        """Open a connection that commits on success and always closes."""
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    with open_db() as db:
        db.executescript(SCHEMA)

    def load_recipes(q: str, tag: str) -> list[sqlite3.Row]:
        """Return recipes filtered by name substring and exact tag, sorted by name."""
        if tag:
            query = (
                "SELECT id, name, servings, tags FROM recipes WHERE name LIKE ? "
                "AND instr(',' || tags || ',', ',' || ? || ',') > 0 ORDER BY name"
            )
            params: list[object] = [f"%{q}%", tag]
        else:
            query = "SELECT id, name, servings, tags FROM recipes WHERE name LIKE ? ORDER BY name"
            params = [f"%{q}%"]
        with open_db() as db:
            return db.execute(query, params).fetchall()

    def render_detail(recipe_id: int, message: str | None):
        """Render a recipe detail page, or None when the recipe is missing."""
        with open_db() as db:
            recipe = db.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
            if recipe is None:
                return None
            rows = db.execute(
                "SELECT name, quantity, unit FROM ingredients WHERE recipe_id = ? ORDER BY id",
                (recipe_id,),
            ).fetchall()
        ingredients = [
            {"name": row["name"], "quantity_text": _format_quantity(row["quantity"]), "unit": row["unit"]}
            for row in rows
        ]
        return render_template("recipe_detail.html", recipe=recipe, ingredients=ingredients, message=message)

    def plan_context(start: date) -> dict[str, object]:
        """Build the seven-day plan table context."""
        days = [start + timedelta(days=offset) for offset in range(7)]
        with open_db() as db:
            recipes = db.execute("SELECT id, name FROM recipes ORDER BY name").fetchall()
            rows = db.execute(
                "SELECT date, meal_type, recipe_id FROM plan WHERE date BETWEEN ? AND ?",
                (days[0].isoformat(), days[-1].isoformat()),
            ).fetchall()
        assigned = {(row["date"], row["meal_type"]): row["recipe_id"] for row in rows}
        table = [
            {
                "date": day.isoformat(),
                "plan": {meal: assigned.get((day.isoformat(), meal)) for meal in MEAL_TYPES},
            }
            for day in days
        ]
        meals = [
            {"key": "breakfast", "label": t("meal.breakfast")},
            {"key": "lunch", "label": t("meal.lunch")},
            {"key": "dinner", "label": t("meal.dinner")},
        ]
        return {"start": start.isoformat(), "days": table, "meals": meals, "recipes": recipes}

    @app.route("/")
    def index():
        """Render the recipe list with optional name and tag filters."""
        q = (request.args.get("q") or "").strip()
        tag = (request.args.get("tag") or "").strip()
        recipes = load_recipes(q, tag)
        message = None if recipes else t("spec.message.m008")
        return render_template("index.html", recipes=recipes, q=q, tag=tag, message=message)

    @app.route("/recipes/new", methods=["GET", "POST"])
    def recipe_new():
        """Render the recipe creation form and save a valid submission."""
        if request.method == "GET":
            return render_template(
                "recipe_form.html",
                action="/recipes/new",
                heading=t("nav.new_recipe"),
                form=_empty_form(),
                message=None,
            )
        form = _form_values()
        message, ingredients = _validate_recipe_form(form)
        if message is not None:
            return (
                render_template(
                    "recipe_form.html",
                    action="/recipes/new",
                    heading=t("nav.new_recipe"),
                    form=form,
                    message=message,
                ),
                400,
            )
        with open_db() as db:
            cursor = db.execute(
                "INSERT INTO recipes (name, servings, tags, instructions) VALUES (?, ?, ?, ?)",
                (
                    form["name"],
                    _parse_servings(form["servings"]),
                    _normalize_tags(form["tags"]),
                    form["instructions"],
                ),
            )
            recipe_id = int(cursor.lastrowid)
            db.executemany(
                "INSERT INTO ingredients (recipe_id, name, quantity, unit) VALUES (?, ?, ?, ?)",
                [(recipe_id, name, quantity, unit) for name, quantity, unit in ingredients],
            )
        page = render_detail(recipe_id, t("spec.message.m001"))
        return page if page is not None else (t("spec.message.m007"), 404)

    @app.route("/recipes/<int:recipe_id>")
    def recipe_detail(recipe_id: int):
        """Render a recipe detail page."""
        page = render_detail(recipe_id, None)
        if page is None:
            return t("spec.message.m007"), 404
        return page

    @app.route("/recipes/<int:recipe_id>/edit", methods=["GET", "POST"])
    def recipe_edit(recipe_id: int):
        """Render the recipe edit form and save a valid submission."""
        with open_db() as db:
            recipe = db.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
            if recipe is None:
                return t("spec.message.m007"), 404
            rows = db.execute(
                "SELECT name, quantity, unit FROM ingredients WHERE recipe_id = ? ORDER BY id",
                (recipe_id,),
            ).fetchall()
        action = f"/recipes/{recipe_id}/edit"
        if request.method == "GET":
            form = {
                "name": recipe["name"],
                "servings": str(recipe["servings"]),
                "tags": recipe["tags"],
                "instructions": recipe["instructions"],
                "ingredients_text": "\n".join(
                    f"{row['name']}, {_format_quantity(row['quantity'])}, {row['unit']}" for row in rows
                ),
            }
            return render_template(
                "recipe_form.html", action=action, heading=t("title.recipe_edit"), form=form, message=None
            )
        form = _form_values()
        message, ingredients = _validate_recipe_form(form)
        if message is not None:
            return (
                render_template(
                    "recipe_form.html", action=action, heading=t("title.recipe_edit"), form=form, message=message
                ),
                400,
            )
        with open_db() as db:
            db.execute(
                "UPDATE recipes SET name = ?, servings = ?, tags = ?, instructions = ? WHERE id = ?",
                (
                    form["name"],
                    _parse_servings(form["servings"]),
                    _normalize_tags(form["tags"]),
                    form["instructions"],
                    recipe_id,
                ),
            )
            db.execute("DELETE FROM ingredients WHERE recipe_id = ?", (recipe_id,))
            db.executemany(
                "INSERT INTO ingredients (recipe_id, name, quantity, unit) VALUES (?, ?, ?, ?)",
                [(recipe_id, name, quantity, unit) for name, quantity, unit in ingredients],
            )
        page = render_detail(recipe_id, t("spec.message.m001"))
        return page if page is not None else (t("spec.message.m007"), 404)

    @app.route("/recipes/<int:recipe_id>/delete", methods=["POST"])
    def recipe_delete(recipe_id: int):
        """Delete a recipe together with its ingredients and plan entries."""
        with open_db() as db:
            recipe = db.execute("SELECT id FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
            if recipe is None:
                return t("spec.message.m007"), 404
            db.execute("DELETE FROM ingredients WHERE recipe_id = ?", (recipe_id,))
            db.execute("DELETE FROM plan WHERE recipe_id = ?", (recipe_id,))
            db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
        recipes = load_recipes("", "")
        return render_template("index.html", recipes=recipes, q="", tag="", message=t("spec.message.m002"))

    @app.route("/plan", methods=["GET", "POST"])
    def plan():
        """Render the weekly plan and save or clear a slot."""
        if request.method == "GET":
            start = _week_start(request.args.get("start"))
            return render_template("plan.html", message=None, **plan_context(start))
        date_text = (request.form.get("date") or "").strip()
        meal_type = (request.form.get("meal_type") or "").strip()
        recipe_text = (request.form.get("recipe_id") or "").strip()
        try:
            day = date.fromisoformat(date_text)
        except ValueError:
            day = None
        recipe_id: int | None = None
        recipe_ok = True
        if recipe_text:
            try:
                recipe_id = int(recipe_text)
            except ValueError:
                recipe_ok = False
        valid = day is not None and meal_type in MEAL_TYPES and recipe_ok
        if valid and recipe_id is not None:
            with open_db() as db:
                exists = db.execute("SELECT id FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
            valid = exists is not None
        if not valid or day is None:
            context = plan_context(_week_start(date_text))
            return render_template("plan.html", message=t("spec.message.m007"), **context), 400
        with open_db() as db:
            if recipe_id is None:
                db.execute("DELETE FROM plan WHERE date = ? AND meal_type = ?", (day.isoformat(), meal_type))
            else:
                db.execute(
                    "INSERT INTO plan (date, meal_type, recipe_id) VALUES (?, ?, ?) "
                    "ON CONFLICT(date, meal_type) DO UPDATE SET recipe_id = excluded.recipe_id",
                    (day.isoformat(), meal_type, recipe_id),
                )
        return render_template("plan.html", message=t("spec.message.m003"), **plan_context(day))

    @app.route("/shopping")
    def shopping():
        """Render the aggregated shopping list for the selected week."""
        start = _week_start(request.args.get("start"))
        end = start + timedelta(days=6)
        with open_db() as db:
            rows = db.execute(
                "SELECT i.name AS name, i.unit AS unit, SUM(i.quantity) AS total "
                "FROM plan p JOIN ingredients i ON i.recipe_id = p.recipe_id "
                "WHERE p.date BETWEEN ? AND ? "
                "GROUP BY i.name, i.unit HAVING SUM(i.quantity) > 0 "
                "ORDER BY i.name, i.unit",
                (start.isoformat(), end.isoformat()),
            ).fetchall()
        items = [
            {"name": row["name"], "unit": row["unit"], "quantity_text": _format_quantity(row["total"])}
            for row in rows
        ]
        return render_template(
            "shopping.html", items=items, start=start.isoformat(), message=t("spec.message.m004")
        )

    return app
