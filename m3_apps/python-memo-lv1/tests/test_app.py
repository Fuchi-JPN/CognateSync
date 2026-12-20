"""Route tests for the memo application."""

from __future__ import annotations

from app import create_app


def test_index() -> None:
    """The index page renders."""
    client = create_app().test_client()
    assert client.get("/").status_code == 200


def test_save_memo() -> None:
    """A memo can be saved and listed."""
    client = create_app().test_client()
    data = {"title": "sample-memo", "body": "sample-body"}
    assert client.post("/memos", data=data).status_code == 302
    page = client.get("/").get_data(as_text=True)
    assert "sample-memo" in page
    assert "sample-body" in page


def test_validation() -> None:
    """Empty title or body is rejected."""
    client = create_app().test_client()
    assert client.post("/memos", data={"title": "", "body": "sample-body"}).status_code == 400
    assert client.post("/memos", data={"title": "sample-memo", "body": ""}).status_code == 400
