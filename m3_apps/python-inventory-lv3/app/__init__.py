"""Inventory management application (extended level)."""

from __future__ import annotations

from flask import Flask, redirect, render_template, request

from app.i18n import t


def create_app() -> Flask:
    """Create the inventory management application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    items: list[dict] = []
    next_id = {"value": 1}

    def find(item_id: int) -> dict | None:
        return next((item for item in items if item["id"] == item_id), None)

    def render_detail(item: dict, notice: str | None = None, error: str | None = None, status: int = 200):
        return render_template(
            "detail.html", item=item, notice=notice, error=error
        ), status

    @app.route("/")
    def index():
        """Render the equipment list with stock status."""
        count_text = t("spec.message.m001", count=len(items))
        out_of_stock_text = t("spec.message.m002")
        return render_template(
            "index.html",
            items=items,
            count_text=count_text,
            out_of_stock_text=out_of_stock_text,
            error=None,
        )

    @app.route("/items", methods=["POST"])
    def create_item():
        """Register a new equipment item."""
        name = (request.form.get("name") or "").strip()
        stock_text = (request.form.get("stock") or "").strip()
        threshold_text = (request.form.get("threshold") or "").strip()
        error = None
        if not name:
            error = t("message.name_required")
        else:
            try:
                stock = int(stock_text)
            except ValueError:
                stock = -1
            try:
                threshold = int(threshold_text)
            except ValueError:
                threshold = -1
            if stock < 0:
                error = t("message.stock_invalid")
            elif threshold < 0:
                error = t("message.threshold_invalid")
        if error:
            count_text = t("spec.message.m001", count=len(items))
            return render_template(
                "index.html",
                items=items,
                count_text=count_text,
                out_of_stock_text=t("spec.message.m002"),
                error=error,
            ), 400
        items.append(
            {"id": next_id["value"], "name": name, "stock": stock, "threshold": threshold}
        )
        next_id["value"] += 1
        return redirect("/")

    @app.route("/items/<int:item_id>")
    def detail(item_id: int):
        """Render the equipment detail page."""
        item = find(item_id)
        if item is None:
            return t("spec.message.m005"), 404
        return render_detail(item)

    @app.route("/items/<int:item_id>/stock", methods=["POST"])
    def change_stock(item_id: int):
        """Receive or ship a quantity of an item."""
        item = find(item_id)
        if item is None:
            return t("spec.message.m005"), 404
        quantity_text = (request.form.get("quantity") or "").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            quantity = 0
        if quantity < 1:
            return render_detail(item, error=t("spec.message.m003"), status=400)
        action = request.form.get("action") or ""
        if action == "in":
            item["stock"] += quantity
            return render_detail(item, notice=t("spec.message.m006"))
        if item["stock"] < quantity:
            return render_detail(item, error=t("spec.message.m004"), status=400)
        item["stock"] -= quantity
        return render_detail(item, notice=t("spec.message.m007"))

    return app
