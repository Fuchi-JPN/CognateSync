"""Task management application (standard level)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from flask import Flask, abort, redirect, render_template, request

from app.i18n import t


def create_app() -> Flask:
    """Create the task management application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    tasks: list[dict] = []
    next_id = {"value": 1}

    def find(task_id: int) -> dict | None:
        return next((task for task in tasks if task["id"] == task_id), None)

    def validate(title: str, due_date: str) -> str | None:
        if not title:
            return t("spec.message.m001")
        if len(title) > 100:
            return t("spec.message.m002")
        if not due_date:
            return t("spec.message.m003")
        try:
            parsed = date.fromisoformat(due_date)
        except ValueError:
            return t("spec.message.m003")
        if parsed < date.today():
            return t("spec.message.m003")
        return None

    @app.route("/")
    def index():
        """Render the task list ordered by due date."""
        saved = request.args.get("saved") == "1"
        ordered = sorted(tasks, key=lambda task: task["due_date"])
        return render_template("index.html", tasks=ordered, saved=saved)

    @app.route("/tasks/new", methods=["GET", "POST"])
    def new_task():
        """Create a new task."""
        if request.method == "GET":
            return render_template("form.html", task=None, action="/tasks/new", error=None)
        title = (request.form.get("title") or "").strip()
        due_date = (request.form.get("due_date") or "").strip()
        error = validate(title, due_date)
        if error:
            return render_template("form.html", task=None, action="/tasks/new", error=error), 400
        tasks.append(
            {
                "id": next_id["value"],
                "title": title,
                "priority": request.form.get("priority") or "medium",
                "due_date": due_date,
                "done": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        next_id["value"] += 1
        return redirect("/?saved=1")

    @app.route("/tasks/<int:task_id>/edit", methods=["GET", "POST"])
    def edit_task(task_id: int):
        """Edit an existing task."""
        task = find(task_id)
        if task is None:
            abort(404, description=t("spec.message.m005"))
        action = f"/tasks/{task_id}/edit"
        if request.method == "GET":
            return render_template("form.html", task=task, action=action, error=None)
        title = (request.form.get("title") or "").strip()
        due_date = (request.form.get("due_date") or "").strip()
        error = validate(title, due_date)
        if error:
            return render_template("form.html", task=task, action=action, error=error), 400
        task.update(
            {
                "title": title,
                "priority": request.form.get("priority") or "medium",
                "due_date": due_date,
            }
        )
        return redirect("/?saved=1")

    @app.route("/tasks/<int:task_id>/delete", methods=["POST"])
    def delete_task(task_id: int):
        """Delete a task."""
        tasks[:] = [task for task in tasks if task["id"] != task_id]
        return redirect("/")

    return app
