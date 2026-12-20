"""Memo application (extended level)."""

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

    def parse_tags(value: str) -> list[str]:
        return [tag.strip() for tag in value.split(",") if tag.strip()]

    @app.route("/")
    def index():
        """Render published memos with an optional tag filter."""
        tag = (request.args.get("tag") or "").strip()
        rows = [
            memo
            for memo in memos
            if memo["status"] == "published" and (not tag or tag in memo["tags"])
        ]
        rows.sort(key=lambda memo: memo["updated_at"], reverse=True)
        return render_template(
            "index.html", memos=rows, tag=tag, count_text=t("spec.message.m001", count=len(rows))
        )

    @app.route("/memos/new", methods=["GET", "POST"])
    def new_memo():
        """Create a draft memo."""
        if request.method == "GET":
            return render_template("form.html", memo=None, action="/memos/new", error=None)
        title = (request.form.get("title") or "").strip()
        body = (request.form.get("body") or "").strip()
        if not title:
            return render_template("form.html", memo=None, action="/memos/new", error=t("spec.message.m002")), 400
        now = datetime.now(timezone.utc).isoformat()
        memos.append(
            {
                "id": next_id["value"],
                "title": title,
                "body": body,
                "status": "draft",
                "tags": parse_tags(request.form.get("tags") or ""),
                "created_at": now,
                "updated_at": now,
            }
        )
        next_id["value"] += 1
        return redirect("/")

    @app.route("/memos/<int:memo_id>")
    def detail(memo_id: int):
        """Render a memo detail page."""
        memo = find(memo_id)
        if memo is None:
            return t("spec.message.m005"), 404
        return render_template("detail.html", memo=memo, notice=None, error=None)

    @app.route("/memos/<int:memo_id>/edit", methods=["GET", "POST"])
    def edit_memo(memo_id: int):
        """Edit a memo."""
        memo = find(memo_id)
        if memo is None:
            return t("spec.message.m005"), 404
        action = f"/memos/{memo_id}/edit"
        if request.method == "GET":
            return render_template("form.html", memo=memo, action=action, error=None)
        title = (request.form.get("title") or "").strip()
        body = (request.form.get("body") or "").strip()
        if not title:
            return render_template("form.html", memo=memo, action=action, error=t("spec.message.m002")), 400
        memo.update(
            {
                "title": title,
                "body": body,
                "tags": parse_tags(request.form.get("tags") or ""),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        return redirect(f"/memos/{memo_id}")

    @app.route("/memos/<int:memo_id>/publish", methods=["POST"])
    def publish_memo(memo_id: int):
        """Publish a memo."""
        memo = find(memo_id)
        if memo is None:
            return t("spec.message.m005"), 404
        memo["status"] = "published"
        return render_template(
            "detail.html", memo=memo, notice=t("spec.message.m003"), error=None
        )

    @app.route("/memos/<int:memo_id>/unpublish", methods=["POST"])
    def unpublish_memo(memo_id: int):
        """Return a memo to draft."""
        memo = find(memo_id)
        if memo is None:
            return t("spec.message.m005"), 404
        memo["status"] = "draft"
        return render_template(
            "detail.html", memo=memo, notice=t("spec.message.m004"), error=None
        )

    return app
