"""Task management application (basic level)."""

from __future__ import annotations

from flask import Flask, redirect, render_template, request

from app.i18n import t


def create_app() -> Flask:
    """Create the task management application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    tasks: list[dict] = []
    next_id = {"value": 1}

    @app.route("/")
    def index():
        """Render the task list."""
        return render_template("index.html", tasks=tasks, error=None)

    @app.route("/tasks", methods=["POST"])
    def add_task():
        """Add a task from the form."""
        title = (request.form.get("title") or "").strip()
        if not title or len(title) > 100:
            return render_template("index.html", tasks=tasks, error=t("spec.message.m002")), 400
        tasks.append({"id": next_id["value"], "title": title, "done": False})
        next_id["value"] += 1
        return redirect("/")

    @app.route("/tasks/<int:task_id>/toggle", methods=["POST"])
    def toggle_task(task_id: int):
        """Toggle the completion state of a task."""
        for task in tasks:
            if task["id"] == task_id:
                task["done"] = not task["done"]
        return redirect("/")

    @app.route("/tasks/<int:task_id>/delete", methods=["POST"])
    def delete_task(task_id: int):
        """Delete a task."""
        tasks[:] = [task for task in tasks if task["id"] != task_id]
        return redirect("/")

    return app
