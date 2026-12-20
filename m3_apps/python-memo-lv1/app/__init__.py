"""Memo application (basic level)."""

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

    @app.route("/")
    def index():
        """Render the memo list (newest first)."""
        saved = request.args.get("saved") == "1"
        return render_template(
            "index.html", memos=list(reversed(memos)), saved=saved, error=None
        )

    @app.route("/memos", methods=["POST"])
    def create_memo():
        """Save a new memo."""
        title = (request.form.get("title") or "").strip()
        body = (request.form.get("body") or "").strip()
        if not title:
            return render_template(
                "index.html", memos=list(reversed(memos)), saved=False, error=t("spec.message.m002")
            ), 400
        if not body:
            return render_template(
                "index.html", memos=list(reversed(memos)), saved=False, error=t("spec.message.m003")
            ), 400
        memos.append(
            {
                "id": next_id["value"],
                "title": title,
                "body": body,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        next_id["value"] += 1
        return redirect("/?saved=1")

    return app
