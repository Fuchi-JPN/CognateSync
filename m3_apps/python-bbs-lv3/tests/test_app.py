"""Route tests for the bulletin board application."""

from __future__ import annotations

from app import create_app


def test_close_and_reopen() -> None:
    """Closed threads reject replies; reopened threads accept them."""
    client = create_app().test_client()
    assert client.post("/threads/new", data={"title": "sample-thread"}).status_code == 302
    reply = {"name": "alice", "message": "sample-reply"}
    assert client.post("/threads/1/replies", data=reply).status_code == 302
    assert client.post("/threads/1/close").status_code == 200
    assert client.post("/threads/1/replies", data=reply).status_code == 400
    assert client.post("/threads/1/reopen").status_code == 200
    assert client.post("/threads/1/replies", data=reply).status_code == 302
    assert "sample-reply" in client.get("/threads/1").get_data(as_text=True)


def test_missing_and_empty() -> None:
    """Missing threads return 404; empty replies are rejected."""
    client = create_app().test_client()
    assert client.get("/threads/999").status_code == 404
    client.post("/threads/new", data={"title": "sample-thread"})
    assert client.post("/threads/1/replies", data={"name": "alice", "message": ""}).status_code == 400
    assert client.post("/threads/new", data={"title": ""}).status_code == 400
