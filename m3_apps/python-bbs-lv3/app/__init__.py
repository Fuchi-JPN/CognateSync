"""Bulletin board application (extended level)."""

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

    def thread_replies(thread_id: int) -> list[dict]:
        return [reply for reply in replies if reply["thread_id"] == thread_id]

    @app.route("/")
    def index():
        """Render the thread list with status and reply counts."""
        rows = [
            {
                "id": thread["id"],
                "title": thread["title"],
                "status": thread["status"],
                "reply_count": len(thread_replies(thread["id"])),
            }
            for thread in reversed(threads)
        ]
        return render_template("index.html", threads=rows)

    @app.route("/threads/new", methods=["GET", "POST"])
    def new_thread():
        """Create a new thread."""
        if request.method == "GET":
            return render_template("thread_new.html", error=None)
        title = (request.form.get("title") or "").strip()
        if not title:
            return render_template("thread_new.html", error=t("message.title_required")), 400
        threads.append(
            {
                "id": next_thread_id["value"],
                "title": title,
                "status": "open",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        next_thread_id["value"] += 1
        return redirect("/")

    @app.route("/threads/<int:thread_id>")
    def detail(thread_id: int):
        """Render a thread detail page."""
        thread = find_thread(thread_id)
        if thread is None:
            return t("spec.message.m004"), 404
        items = thread_replies(thread_id)
        count_text = t("spec.message.m001", count=len(items))
        return render_template(
            "thread.html",
            thread=thread,
            replies=items,
            count_text=count_text,
            notice=None,
            error=None,
        )

    @app.route("/threads/<int:thread_id>/replies", methods=["POST"])
    def create_reply(thread_id: int):
        """Create a reply for an open thread."""
        thread = find_thread(thread_id)
        if thread is None:
            return t("spec.message.m004"), 404
        items = thread_replies(thread_id)
        count_text = t("spec.message.m001", count=len(items))
        if thread["status"] != "open":
            return render_template(
                "thread.html",
                thread=thread,
                replies=items,
                count_text=count_text,
                notice=None,
                error=t("spec.message.m002"),
            ), 400
        name = (request.form.get("name") or "").strip()
        message = (request.form.get("message") or "").strip()
        if not message:
            return render_template(
                "thread.html",
                thread=thread,
                replies=items,
                count_text=count_text,
                notice=None,
                error=t("spec.message.m003"),
            ), 400
        replies.append(
            {
                "id": next_reply_id["value"],
                "thread_id": thread_id,
                "name": name or "anonymous",
                "message": message,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        next_reply_id["value"] += 1
        return redirect(f"/threads/{thread_id}")

    @app.route("/threads/<int:thread_id>/close", methods=["POST"])
    def close_thread(thread_id: int):
        """Close a thread."""
        thread = find_thread(thread_id)
        if thread is None:
            return t("spec.message.m004"), 404
        thread["status"] = "closed"
        items = thread_replies(thread_id)
        count_text = t("spec.message.m001", count=len(items))
        return render_template(
            "thread.html",
            thread=thread,
            replies=items,
            count_text=count_text,
            notice=t("spec.message.m005"),
            error=None,
        )

    @app.route("/threads/<int:thread_id>/reopen", methods=["POST"])
    def reopen_thread(thread_id: int):
        """Reopen a closed thread."""
        thread = find_thread(thread_id)
        if thread is None:
            return t("spec.message.m004"), 404
        thread["status"] = "open"
        items = thread_replies(thread_id)
        count_text = t("spec.message.m001", count=len(items))
        return render_template(
            "thread.html",
            thread=thread,
            replies=items,
            count_text=count_text,
            notice=t("spec.message.m006"),
            error=None,
        )

    return app
