"""Memo application (standard level)."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Flask, redirect, render_template, request

from app.i18n import t


def create_app() -> Flask:
    """Create the memo application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    memos: list[dict] = []
    next_id = {"value": 1}

    def find(memo_id: int) -> dict | None:
        return next((memo for memo in memos if memo["id"] == memo_id), None)

    def validate(title: str, body: str) -> str | None:
        if not title:
            return t("spec.message.m001")
        if len(title) > 60:
            return t("spec.message.m002")
        if not body:
            return t("spec.message.m003")
        if len(body) > 5000:
            return t("spec.message.m004")
        return None

    @app.route("/")
    def index():
        """Render the memo list with optional title search."""
        query = (request.args.get("q") or "").strip()
        updated = request.args.get("updated") == "1"
        rows = [memo for memo in memos if query.lower() in memo["title"].lower()]
        rows.sort(key=lambda memo: memo["updated_at"], reverse=True)
        return render_template("index.html", memos=rows, query=query, updated=updated)

    @app.route("/memos/new", methods=["GET", "POST"])
    def new_memo():
        """Create a new memo."""
        if request.method == "GET":
            return render_template("form.html", memo=None, action="/memos/new", error=None)
        title = (request.form.get("title") or "").strip()
        body = (request.form.get("body") or "").strip()
        error = validate(title, body)
        if error:
            return render_template("form.html", memo=None, action="/memos/new", error=error), 400
        now = datetime.now(timezone.utc).isoformat()
        memos.append(
            {"id": next_id["value"], "title": title, "body": body, "created_at": now, "updated_at": now}
        )
        next_id["value"] += 1
        return redirect("/?updated=1")

    @app.route("/memos/<int:memo_id>")
    def detail(memo_id: int):
        """Render a memo detail page."""
        memo = find(memo_id)
        if memo is None:
            return t("spec.message.m006"), 404
        return render_template("detail.html", memo=memo)

    @app.route("/memos/<int:memo_id>/edit", methods=["GET", "POST"])
    def edit_memo(memo_id: int):
        """Edit an existing memo."""
        memo = find(memo_id)
        if memo is None:
            return t("spec.message.m006"), 404
        action = f"/memos/{memo_id}/edit"
        if request.method == "GET":
            return render_template("form.html", memo=memo, action=action, error=None)
        title = (request.form.get("title") or "").strip()
        body = (request.form.get("body") or "").strip()
        error = validate(title, body)
        if error:
            return render_template("form.html", memo=memo, action=action, error=error), 400
        memo.update(
            {"title": title, "body": body, "updated_at": datetime.now(timezone.utc).isoformat()}
        )
        return redirect("/?updated=1")

    return app
