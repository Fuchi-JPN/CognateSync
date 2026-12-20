"""Route tests for the bulletin board application."""

from __future__ import annotations

from app import create_app


def test_index() -> None:
    """The index page renders."""
    client = create_app().test_client()
    assert client.get("/").status_code == 200


def test_create_post() -> None:
    """A post can be created and listed."""
    client = create_app().test_client()
    data = {"name": "alice", "message": "sample-message"}
    assert client.post("/posts", data=data).status_code == 302
    page = client.get("/").get_data(as_text=True)
    assert "sample-message" in page


def test_validation() -> None:
    """Empty fields are rejected."""
    client = create_app().test_client()
    assert client.post("/posts", data={"name": "", "message": "sample-message"}).status_code == 400
    assert client.post("/posts", data={"name": "alice", "message": ""}).status_code == 400
