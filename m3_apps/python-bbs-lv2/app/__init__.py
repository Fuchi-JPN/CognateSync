"""Bulletin board application (standard level)."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Flask, redirect, render_template, request

from app.i18n import t


def create_app() -> Flask:
    """Create the bulletin board application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    threads: list[dict] = []
    replies: list[dict] = []
    next_thread_id = {"value": 1}
    next_reply_id = {"value": 1}

    def find_thread(thread_id: int) -> dict | None:
        return next((thread for thread in threads if thread["id"] == thread_id), None)

    @app.route("/")
    def index():
        """Render the thread list (newest first)."""
        created = request.args.get("created") == "1"
        return render_template(
            "index.html", threads=list(reversed(threads)), created=created
        )

    @app.route("/threads/new", methods=["GET", "POST"])
    def new_thread():
        """Create a new thread."""
        if request.method == "GET":
            return render_template("thread_new.html", error=None)
        title = (request.form.get("title") or "").strip()
        if not title:
            return render_template("thread_new.html", error=t("spec.message.m001")), 400
        if len(title) > 80:
            return render_template("thread_new.html", error=t("spec.message.m002")), 400
        threads.append(
            {
                "id": next_thread_id["value"],
                "title": title,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        next_thread_id["value"] += 1
        return redirect("/?created=1")

    @app.route("/threads/<int:thread_id>")
    def thread_detail(thread_id: int):
        """Render a thread with its replies (oldest first)."""
        thread = find_thread(thread_id)
        if thread is None:
            return t("message.not_found"), 404
        posted = request.args.get("posted") == "1"
        thread_replies = [reply for reply in replies if reply["thread_id"] == thread_id]
        return render_template(
            "thread.html",
            thread=thread,
            replies=thread_replies,
            posted=posted,
            error=None,
        )

    @app.route("/threads/<int:thread_id>/replies", methods=["POST"])
    def create_reply(thread_id: int):
        """Create a reply for a thread."""
        thread = find_thread(thread_id)
        if thread is None:
            return t("message.not_found"), 404
        name = (request.form.get("name") or "").strip()
        message = (request.form.get("message") or "").strip()
        thread_replies = [reply for reply in replies if reply["thread_id"] == thread_id]
        if not name:
            return render_template(
                "thread.html",
                thread=thread,
                replies=thread_replies,
                posted=False,
                error=t("spec.message.m003"),
            ), 400
        if not message:
            return render_template(
                "thread.html",
                thread=thread,
                replies=thread_replies,
                posted=False,
                error=t("spec.message.m004"),
            ), 400
        replies.append(
            {
                "id": next_reply_id["value"],
                "thread_id": thread_id,
                "name": name,
                "message": message,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        next_reply_id["value"] += 1
        return redirect(f"/threads/{thread_id}?posted=1")

    return app
