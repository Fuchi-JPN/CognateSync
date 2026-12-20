"""Route tests for the memo application."""

from __future__ import annotations

from app import create_app


def test_draft_publish_unpublish() -> None:
    """Drafts are hidden until published; publishing can be reverted."""
    client = create_app().test_client()
    data = {"title": "sample-memo", "body": "sample-body", "tags": "alpha,beta"}
    assert client.post("/memos/new", data=data).status_code == 302
    assert "sample-memo" not in client.get("/").get_data(as_text=True)
    assert client.post("/memos/1/publish").status_code == 200
    page = client.get("/").get_data(as_text=True)
    assert "sample-memo" in page
    assert client.post("/memos/1/unpublish").status_code == 200
    assert "sample-memo" not in client.get("/").get_data(as_text=True)


def test_tag_filter_and_errors() -> None:
    """Tag filtering and validation work."""
    client = create_app().test_client()
    client.post("/memos/new", data={"title": "sample-memo", "body": "sample-body", "tags": "alpha"})
    client.post("/memos/1/publish")
    assert "sample-memo" in client.get("/?tag=alpha").get_data(as_text=True)
    assert "sample-memo" not in client.get("/?tag=other").get_data(as_text=True)
    assert client.post("/memos/new", data={"title": "", "body": "sample-body"}).status_code == 400
    assert client.get("/memos/999").status_code == 404
