"""Route tests for the memo application."""

from __future__ import annotations

from app import create_app


def test_create_detail_edit() -> None:
    """A memo can be created, viewed, and edited."""
    client = create_app().test_client()
    data = {"title": "sample-memo", "body": "sample-body"}
    assert client.post("/memos/new", data=data).status_code == 302
    assert "sample-memo" in client.get("/").get_data(as_text=True)
    assert "sample-body" in client.get("/memos/1").get_data(as_text=True)
    updated = {"title": "new-memo", "body": "new-body"}
    assert client.post("/memos/1/edit", data=updated).status_code == 302
    assert "new-memo" in client.get("/").get_data(as_text=True)


def test_search_and_errors() -> None:
    """Title search and validation work."""
    client = create_app().test_client()
    assert client.post("/memos/new", data={"title": "", "body": "sample-body"}).status_code == 400
    long_title = "x" * 61
    assert client.post("/memos/new", data={"title": long_title, "body": "sample-body"}).status_code == 400
    client.post("/memos/new", data={"title": "sample-memo", "body": "sample-body"})
    assert "sample-memo" in client.get("/?q=sample").get_data(as_text=True)
    assert "sample-memo" not in client.get("/?q=other").get_data(as_text=True)
    assert client.get("/memos/999").status_code == 404
