"""Route tests for the meal planner application."""

from __future__ import annotations

import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from flask.testing import FlaskClient

from app import create_app
from app.i18n import t


def make_client(tmp_path: Path) -> FlaskClient:
    """Create a test client backed by a temporary database."""
    app = create_app(str(tmp_path / "test.db"))
    app.config["TESTING"] = True
    return app.test_client()


def _blocks(html: str, tag: str, testid: str) -> list[str]:
    """Return inner HTML for elements that carry the given test id."""
    pattern = rf'<{tag}\b[^>]*data-testid="{re.escape(testid)}"[^>]*>(.*?)</{tag}>'  # cognate:skip
    return re.findall(pattern, html, re.S)


def _texts(html: str, tag: str, testid: str) -> list[str]:
    """Return normalized text for elements that carry the given test id."""
    return [" ".join(re.sub(r"<[^>]+>", " ", block).split()) for block in _blocks(html, tag, testid)]


RECIPE_A = {
    "name": "recipe-a",
    "servings": "2",
    "tags": "quick,veg",
    "instructions": "",
    "ingredients": "tomato, 2, pcs\nonion, 1, pcs",  # cognate:skip
}

RECIPE_B = {
    "name": "recipe-b",
    "servings": "1",
    "tags": "veg",
    "instructions": "",
    "ingredients": "tomato, 3, pcs",  # cognate:skip
}


def esc(value: str) -> str:
    """Escape message text the same way Jinja autoescape does."""
    from markupsafe import escape

    return str(escape(value))


def test_create_recipe_and_detail(tmp_path: Path) -> None:
    """A valid recipe is saved and shown in the list and detail pages."""
    client = make_client(tmp_path)
    response = client.post("/recipes/new", data=RECIPE_A)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert esc(t("spec.message.m001")) in html
    assert "recipe-a" in html
    assert "tomato" in html
    detail = client.get("/recipes/1").get_data(as_text=True)
    assert "onion" in detail
    listing = client.get("/").get_data(as_text=True)
    rows = _texts(listing, "li", "recipe-row")
    assert len(rows) == 1
    assert "recipe-a" in rows[0]


def test_create_recipe_rejects_empty_name(tmp_path: Path) -> None:
    """An empty recipe name is rejected with m005 and nothing is stored."""
    client = make_client(tmp_path)
    response = client.post("/recipes/new", data={**RECIPE_A, "name": ""})
    assert response.status_code == 400
    assert esc(t("spec.message.m005")) in response.get_data(as_text=True)
    assert not _texts(client.get("/").get_data(as_text=True), "li", "recipe-row")


def test_create_recipe_rejects_bad_ingredient_line(tmp_path: Path) -> None:
    """Malformed or non-positive ingredient lines are rejected with m006."""
    client = make_client(tmp_path)
    for line in ("tomato, 0, pcs", "tomato, two, pcs", "tomato, 2"):  # cognate:skip
        response = client.post("/recipes/new", data={**RECIPE_A, "ingredients": line})
        assert response.status_code == 400
        assert esc(t("spec.message.m006")) in response.get_data(as_text=True)
    assert not _texts(client.get("/").get_data(as_text=True), "li", "recipe-row")


def test_servings_defaults_to_one(tmp_path: Path) -> None:
    """Servings below one fall back to one."""
    client = make_client(tmp_path)
    client.post("/recipes/new", data={**RECIPE_A, "servings": "0"})
    with sqlite3.connect(tmp_path / "test.db") as db:
        row = db.execute("SELECT servings FROM recipes WHERE name = ?", ("recipe-a",)).fetchone()
    assert row is not None
    assert row[0] == 1


def test_edit_and_delete_recipe(tmp_path: Path) -> None:
    """Editing updates the recipe; deleting removes it from the list."""
    client = make_client(tmp_path)
    client.post("/recipes/new", data=RECIPE_A)
    edit_page = client.get("/recipes/1/edit").get_data(as_text=True)
    assert "recipe-a" in edit_page
    assert "tomato" in edit_page
    updated = {**RECIPE_A, "name": "recipe-c", "tags": "quick", "ingredients": "tomato, 4, pcs"}  # cognate:skip
    response = client.post("/recipes/1/edit", data=updated)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert esc(t("spec.message.m001")) in html
    assert "recipe-c" in html
    assert "onion" not in html
    assert "recipe-c" in client.get("/recipes/1").get_data(as_text=True)
    assert _blocks(client.get("/recipes/1").get_data(as_text=True), "button", "delete-recipe")
    response = client.post("/recipes/1/delete")
    assert response.status_code == 200
    assert esc(t("spec.message.m002")) in response.get_data(as_text=True)
    assert client.get("/recipes/1").status_code == 404
    assert not _texts(client.get("/").get_data(as_text=True), "li", "recipe-row")


def test_edit_rejects_invalid_data(tmp_path: Path) -> None:
    """Invalid edit submissions leave the stored recipe unchanged."""
    client = make_client(tmp_path)
    client.post("/recipes/new", data=RECIPE_A)
    response = client.post("/recipes/1/edit", data={**RECIPE_A, "name": ""})
    assert response.status_code == 400
    assert esc(t("spec.message.m005")) in response.get_data(as_text=True)
    bad = {**RECIPE_A, "name": "recipe-x", "ingredients": "tomato, -1, pcs"}  # cognate:skip
    response = client.post("/recipes/1/edit", data=bad)
    assert response.status_code == 400
    assert esc(t("spec.message.m006")) in response.get_data(as_text=True)
    html = client.get("/recipes/1").get_data(as_text=True)
    assert "recipe-a" in html
    assert "recipe-x" not in html


def test_search_and_tag_filter(tmp_path: Path) -> None:
    """Name search and exact tag filtering return matching recipes."""
    client = make_client(tmp_path)
    client.post("/recipes/new", data=RECIPE_A)
    client.post("/recipes/new", data=RECIPE_B)
    client.post("/recipes/new", data={**RECIPE_A, "name": "pasta", "tags": "quick"})
    by_name = _texts(client.get("/?q=recipe-a").get_data(as_text=True), "li", "recipe-row")
    assert len(by_name) == 1
    assert "recipe-a" in by_name[0]
    by_tag = _texts(client.get("/?tag=veg").get_data(as_text=True), "li", "recipe-row")
    assert len(by_tag) == 2
    assert all("recipe-a" in row or "recipe-b" in row for row in by_tag)
    quick = _texts(client.get("/?tag=quick").get_data(as_text=True), "li", "recipe-row")
    assert len(quick) == 2
    partial = client.get("/?tag=ve").get_data(as_text=True)
    assert esc(t("spec.message.m008")) in partial
    assert not _texts(partial, "li", "recipe-row")
    missing = client.get("/?q=missing").get_data(as_text=True)
    assert esc(t("spec.message.m008")) in missing
    assert not _texts(missing, "li", "recipe-row")


def test_plan_assignment_and_shopping_aggregation(tmp_path: Path) -> None:
    """Plan slots store recipes and shopping sums matching name and unit."""
    client = make_client(tmp_path)
    client.post("/recipes/new", data=RECIPE_A)
    client.post("/recipes/new", data=RECIPE_B)
    today = date.today().isoformat()
    response = client.post("/plan", data={"date": today, "meal_type": "lunch", "recipe_id": "1"})
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert esc(t("spec.message.m003")) in html
    assert "selected" in _blocks(html, "select", f"plan-{today}-lunch")[0]
    response = client.post("/plan", data={"date": today, "meal_type": "dinner", "recipe_id": "2"})
    assert response.status_code == 200
    assert esc(t("spec.message.m003")) in response.get_data(as_text=True)
    plan_page = client.get("/plan").get_data(as_text=True)
    assert f'data-testid="plan-save-{today}-lunch"' in plan_page
    assert f'data-testid="plan-{today}-dinner"' in plan_page
    assert "selected" in _blocks(plan_page, "select", f"plan-{today}-dinner")[0]
    shopping = client.get("/shopping").get_data(as_text=True)
    assert esc(t("spec.message.m004")) in shopping
    rows = _texts(shopping, "tr", "shopping-row")
    tomato = next(row for row in rows if "tomato" in row)
    onion = next(row for row in rows if "onion" in row)
    assert "5" in tomato
    assert "pcs" in tomato
    assert "1" in onion


def test_plan_rejects_invalid_slots(tmp_path: Path) -> None:
    """Invalid meal types and missing recipes are rejected with m007."""
    client = make_client(tmp_path)
    client.post("/recipes/new", data=RECIPE_A)
    today = date.today().isoformat()
    missing = client.post("/plan", data={"date": today, "meal_type": "lunch", "recipe_id": "999"})
    assert missing.status_code == 400
    assert esc(t("spec.message.m007")) in missing.get_data(as_text=True)
    bad_meal = client.post("/plan", data={"date": today, "meal_type": "snack", "recipe_id": "1"})
    assert bad_meal.status_code == 400
    assert esc(t("spec.message.m007")) in bad_meal.get_data(as_text=True)
    plan_page = client.get("/plan").get_data(as_text=True)
    assert "selected" not in _blocks(plan_page, "select", f"plan-{today}-lunch")[0]


def test_clear_plan_slot(tmp_path: Path) -> None:
    """An empty recipe id clears the assigned slot."""
    client = make_client(tmp_path)
    client.post("/recipes/new", data=RECIPE_A)
    today = date.today().isoformat()
    client.post("/plan", data={"date": today, "meal_type": "lunch", "recipe_id": "1"})
    assert "selected" in _blocks(client.get("/plan").get_data(as_text=True), "select", f"plan-{today}-lunch")[0]
    response = client.post("/plan", data={"date": today, "meal_type": "lunch", "recipe_id": ""})
    assert response.status_code == 200
    plan_page = client.get("/plan").get_data(as_text=True)
    assert "selected" not in _blocks(plan_page, "select", f"plan-{today}-lunch")[0]
    assert not _texts(client.get("/shopping").get_data(as_text=True), "tr", "shopping-row")


def test_delete_recipe_removes_plan_and_shopping(tmp_path: Path) -> None:
    """Deleting a recipe removes it from plans and the shopping list."""
    client = make_client(tmp_path)
    client.post("/recipes/new", data=RECIPE_A)
    client.post("/recipes/new", data=RECIPE_B)
    today = date.today().isoformat()
    client.post("/plan", data={"date": today, "meal_type": "lunch", "recipe_id": "1"})
    client.post("/plan", data={"date": today, "meal_type": "dinner", "recipe_id": "2"})
    rows = _texts(client.get("/shopping").get_data(as_text=True), "tr", "shopping-row")
    assert "5" in next(row for row in rows if "tomato" in row)
    response = client.post("/recipes/1/delete")
    assert response.status_code == 200
    assert esc(t("spec.message.m002")) in response.get_data(as_text=True)
    plan_page = client.get("/plan").get_data(as_text=True)
    assert "selected" not in _blocks(plan_page, "select", f"plan-{today}-lunch")[0]
    rows = _texts(client.get("/shopping").get_data(as_text=True), "tr", "shopping-row")
    tomato = next(row for row in rows if "tomato" in row)
    assert "3" in tomato
    assert "5" not in tomato
    assert not any("onion" in row for row in rows)


def test_plan_start_query_selects_week(tmp_path: Path) -> None:
    """A valid start query selects its week; another week stays empty."""
    client = make_client(tmp_path)
    client.post("/recipes/new", data=RECIPE_A)
    monday = date.today() - timedelta(days=date.today().weekday())
    start = monday.isoformat()
    client.post("/plan", data={"date": start, "meal_type": "breakfast", "recipe_id": "1"})
    html = client.get(f"/plan?start={start}").get_data(as_text=True)
    assert "selected" in _blocks(html, "select", f"plan-{start}-breakfast")[0]
    assert client.get("/shopping?start=bad").status_code == 200
    rows = _texts(client.get(f"/shopping?start={start}").get_data(as_text=True), "tr", "shopping-row")
    assert any("tomato" in row for row in rows)
    future = (monday + timedelta(days=7)).isoformat()
    next_rows = _texts(client.get(f"/shopping?start={future}").get_data(as_text=True), "tr", "shopping-row")
    assert not next_rows


def test_missing_recipe_returns_404(tmp_path: Path) -> None:
    """Missing recipes return 404 for detail, edit, and delete."""
    client = make_client(tmp_path)
    assert client.get("/recipes/999").status_code == 404
    assert client.get("/recipes/999/edit").status_code == 404
    assert client.post("/recipes/999/delete").status_code == 404
    assert t("spec.message.m007") in client.get("/recipes/999").get_data(as_text=True)


def test_recipe_form_testids(tmp_path: Path) -> None:
    """The recipe form exposes the required test ids."""
    client = make_client(tmp_path)
    html = client.get("/recipes/new").get_data(as_text=True)
    assert 'data-testid="recipe-name"' in html
    assert 'data-testid="recipe-ingredients"' in html
