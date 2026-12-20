"""Bulletin board application (basic level)."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Flask, redirect, render_template, request

from app.i18n import t


def create_app() -> Flask:
    """Create the bulletin board application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    posts: list[dict] = []
    next_id = {"value": 1}

    @app.route("/")
    def index():
        """Render the post list (newest first)."""
        posted = request.args.get("posted") == "1"
        return render_template(
            "index.html", posts=list(reversed(posts)), posted=posted, error=None
        )

    @app.route("/posts", methods=["POST"])
    def create_post():
        """Create a post from the form."""
        name = (request.form.get("name") or "").strip()
        message = (request.form.get("message") or "").strip()
        if not name:
            return render_template(
                "index.html",
                posts=list(reversed(posts)),
                posted=False,
                error=t("spec.message.m003"),
            ), 400
        if not message:
            return render_template(
                "index.html",
                posts=list(reversed(posts)),
                posted=False,
                error=t("spec.message.m004"),
            ), 400
        posts.append(
            {
                "id": next_id["value"],
                "name": name,
                "message": message,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        next_id["value"] += 1
        return redirect("/?posted=1")

    return app
