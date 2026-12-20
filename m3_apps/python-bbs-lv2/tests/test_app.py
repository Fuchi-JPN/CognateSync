"""Route tests for the bulletin board application."""

from __future__ import annotations

from app import create_app


def test_thread_and_reply() -> None:
    """A thread and its reply can be created."""
    client = create_app().test_client()
    assert client.post("/threads/new", data={"title": "sample-thread"}).status_code == 302
    assert "sample-thread" in client.get("/").get_data(as_text=True)
    reply = {"name": "alice", "message": "sample-reply"}
    assert client.post("/threads/1/replies", data=reply).status_code == 302
    detail = client.get("/threads/1").get_data(as_text=True)
    assert "sample-reply" in detail


def test_validation() -> None:
    """Invalid input is rejected."""
    client = create_app().test_client()
    assert client.post("/threads/new", data={"title": ""}).status_code == 400
    long_title = "x" * 81
    assert client.post("/threads/new", data={"title": long_title}).status_code == 400
    client.post("/threads/new", data={"title": "sample-thread"})
    assert client.post("/threads/1/replies", data={"name": "", "message": "sample-reply"}).status_code == 400
    assert client.post("/threads/1/replies", data={"name": "alice", "message": ""}).status_code == 400
