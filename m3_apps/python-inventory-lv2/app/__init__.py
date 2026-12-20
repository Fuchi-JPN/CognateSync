"""Inventory management application (standard level)."""

from __future__ import annotations

from flask import Flask, abort, redirect, render_template, request

from app.i18n import t


def create_app() -> Flask:
    """Create the inventory management application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    items: list[dict] = []
    next_id = {"value": 1}

    def find(item_id: int) -> dict | None:
        return next((item for item in items if item["id"] == item_id), None)

    def validate(name: str, stock_text: str, threshold_text: str) -> str | None:
        if not name:
            return t("spec.message.m001")
        if len(name) > 50:
            return t("spec.message.m002")
        try:
            stock = int(stock_text)
        except ValueError:
            return t("spec.message.m003")
        if stock < 0:
            return t("spec.message.m003")
        try:
            threshold = int(threshold_text)
        except ValueError:
            return t("spec.message.m004")
        if threshold < 0:
            return t("spec.message.m004")
        return None

    @app.route("/")
    def index():
        """Render the equipment list with stock warnings."""
        saved = request.args.get("saved") == "1"
        rows = [
            {
                "id": item["id"],
                "name": item["name"],
                "stock": item["stock"],
                "threshold": item["threshold"],
                "warning": item["stock"] <= item["threshold"],
            }
            for item in items
        ]
        return render_template(
            "index.html", items=rows, saved=saved, warning_text=t("spec.message.m005")
        )

    @app.route("/items/new", methods=["GET", "POST"])
    def new_item():
        """Register a new equipment item."""
        if request.method == "GET":
            return render_template("form.html", item=None, action="/items/new", error=None)
        name = (request.form.get("name") or "").strip()
        stock_text = (request.form.get("stock") or "").strip()
        threshold_text = (request.form.get("threshold") or "").strip()
        error = validate(name, stock_text, threshold_text)
        if error:
            return render_template("form.html", item=None, action="/items/new", error=error), 400
        items.append(
            {
                "id": next_id["value"],
                "name": name,
                "stock": int(stock_text),
                "threshold": int(threshold_text),
            }
        )
        next_id["value"] += 1
        return redirect("/?saved=1")

    @app.route("/items/<int:item_id>/edit", methods=["GET", "POST"])
    def edit_item(item_id: int):
        """Edit an existing equipment item."""
        item = find(item_id)
        if item is None:
            abort(404)
        action = f"/items/{item_id}/edit"
        if request.method == "GET":
            return render_template("form.html", item=item, action=action, error=None)
        name = (request.form.get("name") or "").strip()
        stock_text = (request.form.get("stock") or "").strip()
        threshold_text = (request.form.get("threshold") or "").strip()
        error = validate(name, stock_text, threshold_text)
        if error:
            return render_template("form.html", item=item, action=action, error=error), 400
        item.update(
            {"name": name, "stock": int(stock_text), "threshold": int(threshold_text)}
        )
        return redirect("/?saved=1")

    @app.route("/items/<int:item_id>/delete", methods=["POST"])
    def delete_item(item_id: int):
        """Delete an equipment item."""
        items[:] = [item for item in items if item["id"] != item_id]
        return redirect("/")

    return app
