"""Route tests for the task application."""

from __future__ import annotations

from app import create_app


def test_create_and_list() -> None:
    """A task can be created and listed by due date."""
    client = create_app().test_client()
    data = {"title": "sample-task", "priority": "high", "due_date": "2999-01-01"}
    assert client.post("/tasks/new", data=data).status_code == 302
    page = client.get("/").get_data(as_text=True)
    assert "sample-task" in page


def test_validation() -> None:
    """Invalid input is rejected."""
    client = create_app().test_client()
    assert client.post("/tasks/new", data={"title": "", "due_date": "2999-01-01"}).status_code == 400
    long_title = "x" * 101
    assert client.post("/tasks/new", data={"title": long_title, "due_date": "2999-01-01"}).status_code == 400
    assert client.post("/tasks/new", data={"title": "sample-task", "due_date": "2000-01-01"}).status_code == 400


def test_edit_and_missing() -> None:
    """A task can be edited; a missing task returns 404."""
    client = create_app().test_client()
    client.post("/tasks/new", data={"title": "sample-task", "due_date": "2999-01-01"})
    assert client.get("/tasks/1/edit").status_code == 200
    updated = {"title": "new-task", "priority": "low", "due_date": "2999-02-02"}
    assert client.post("/tasks/1/edit", data=updated).status_code == 302
    assert "new-task" in client.get("/").get_data(as_text=True)
    assert client.get("/tasks/999/edit").status_code == 404
