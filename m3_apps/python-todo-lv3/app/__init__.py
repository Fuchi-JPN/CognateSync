"""Task management application (extended level)."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Flask, redirect, render_template, request

from app.i18n import t

NEXT_STATUS = {"open": "in_progress", "in_progress": "done", "done": "archived"}


def create_app() -> Flask:
    """Create the task management application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    tasks: list[dict] = []
    next_id = {"value": 1}
    notices = {
        "in_progress": t("spec.message.m005"),
        "done": t("spec.message.m006"),
        "archived": t("spec.message.m007"),
    }

    def find(task_id: int) -> dict | None:
        return next((task for task in tasks if task["id"] == task_id), None)

    def actions() -> list[dict]:
        return [
            {"target": "in_progress", "label": t("button.start")},
            {"target": "done", "label": t("button.complete")},
            {"target": "archived", "label": t("button.archive")},
        ]

    @app.route("/")
    def index():
        """Render the task list filtered by status."""
        status_filter = request.args.get("status", "all")
        shown = tasks if status_filter == "all" else [task for task in tasks if task["status"] == status_filter]
        count_text = t("spec.message.m001", count=len(shown))
        return render_template(
            "index.html", tasks=shown, filter=status_filter, count_text=count_text, error=None
        )

    @app.route("/tasks", methods=["POST"])
    def create_task():
        """Create a task."""
        title = (request.form.get("title") or "").strip()
        if not title:
            count_text = t("spec.message.m001", count=len(tasks))
            return render_template(
                "index.html",
                tasks=tasks,
                filter="all",
                count_text=count_text,
                error=t("spec.message.m002"),
            ), 400
        tasks.append(
            {
                "id": next_id["value"],
                "title": title,
                "status": "open",
                "priority": request.form.get("priority") or "medium",
                "due_date": request.form.get("due_date") or "",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        next_id["value"] += 1
        return redirect("/")

    @app.route("/tasks/<int:task_id>")
    def detail(task_id: int):
        """Render a task detail page."""
        task = find(task_id)
        if task is None:
            return t("spec.message.m004"), 404
        return render_template(
            "detail.html", task=task, actions=actions(), notice=None, error=None
        )

    @app.route("/tasks/<int:task_id>/status", methods=["POST"])
    def change_status(task_id: int):
        """Change the task status when the transition is allowed."""
        task = find(task_id)
        if task is None:
            return t("spec.message.m004"), 404
        new_status = request.form.get("new_status") or ""
        if NEXT_STATUS.get(task["status"]) != new_status:
            return render_template(
                "detail.html",
                task=task,
                actions=actions(),
                notice=None,
                error=t("spec.message.m003"),
            ), 400
        task["status"] = new_status
        return render_template(
            "detail.html",
            task=task,
            actions=actions(),
            notice=notices[new_status],
            error=None,
        )

    return app
