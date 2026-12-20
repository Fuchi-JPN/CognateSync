"""Route tests for the task application."""

from __future__ import annotations

from app import create_app


def test_create_filter_detail() -> None:
    """A task can be created, filtered, and shown in detail."""
    client = create_app().test_client()
    assert client.post("/tasks", data={"title": "sample-task"}).status_code == 302
    page = client.get("/?status=open").get_data(as_text=True)
    assert "sample-task" in page
    assert client.get("/tasks/1").status_code == 200


def test_transition_rules() -> None:
    """Only allowed status transitions succeed."""
    client = create_app().test_client()
    client.post("/tasks", data={"title": "sample-task"})
    assert client.post("/tasks/1/status", data={"new_status": "in_progress"}).status_code == 200
    assert client.post("/tasks/1/status", data={"new_status": "archived"}).status_code == 400
    assert client.post("/tasks/1/status", data={"new_status": "done"}).status_code == 200


def test_empty_title_and_missing() -> None:
    """Empty title is rejected; missing task returns 404."""
    client = create_app().test_client()
    assert client.post("/tasks", data={"title": ""}).status_code == 400
    assert client.get("/tasks/999").status_code == 404
