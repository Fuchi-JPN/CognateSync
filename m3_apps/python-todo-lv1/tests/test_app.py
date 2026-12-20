"""Route tests for the task application."""

from __future__ import annotations

from app import create_app


def test_index() -> None:
    """The index page renders."""
    client = create_app().test_client()
    assert client.get("/").status_code == 200


def test_create_toggle_delete() -> None:
    """A task can be created, toggled, and deleted."""
    client = create_app().test_client()
    assert client.post("/tasks", data={"title": "sample-task"}).status_code == 302
    page = client.get("/").get_data(as_text=True)
    assert "sample-task" in page
    assert client.post("/tasks/1/toggle").status_code == 302
    assert client.post("/tasks/1/delete").status_code == 302
    assert "sample-task" not in client.get("/").get_data(as_text=True)


def test_empty_title_rejected() -> None:
    """An empty title is rejected."""
    client = create_app().test_client()
    assert client.post("/tasks", data={"title": "  "}).status_code == 400
