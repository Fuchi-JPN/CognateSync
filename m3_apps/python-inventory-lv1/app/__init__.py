"""Inventory management application (basic level)."""

from __future__ import annotations

from flask import Flask, redirect, render_template, request

from app.i18n import t


def create_app() -> Flask:
    """Create the inventory management application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    items: list[dict] = []
    next_id = {"value": 1}

    @app.route("/")
    def index():
        """Render the equipment list."""
        saved = request.args.get("saved") == "1"
        return render_template("index.html", items=items, saved=saved, error=None)

    @app.route("/items", methods=["POST"])
    def create_item():
        """Register a new equipment item."""
        name = (request.form.get("name") or "").strip()
        stock_text = (request.form.get("stock") or "").strip()
        if not name:
            return render_template(
                "index.html", items=items, saved=False, error=t("spec.message.m002")
            ), 400
        try:
            stock = int(stock_text)
        except ValueError:
            return render_template(
                "index.html", items=items, saved=False, error=t("spec.message.m003")
            ), 400
        if stock < 0:
            return render_template(
                "index.html", items=items, saved=False, error=t("spec.message.m003")
            ), 400
        items.append({"id": next_id["value"], "name": name, "stock": stock})
        next_id["value"] += 1
        return redirect("/?saved=1")

    @app.route("/items/<int:item_id>/delete", methods=["POST"])
    def delete_item(item_id: int):
        """Delete an equipment item."""
        items[:] = [item for item in items if item["id"] != item_id]
        return redirect("/")

    return app
