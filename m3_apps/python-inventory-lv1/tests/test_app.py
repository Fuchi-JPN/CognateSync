"""Route tests for the inventory application."""

from __future__ import annotations

from app import create_app


def test_index() -> None:
    """The index page renders."""
    client = create_app().test_client()
    assert client.get("/").status_code == 200


def test_create_and_delete() -> None:
    """An item can be created and deleted."""
    client = create_app().test_client()
    assert client.post("/items", data={"name": "sample-item", "stock": "5"}).status_code == 302
    assert "sample-item" in client.get("/").get_data(as_text=True)
    assert client.post("/items/1/delete").status_code == 302
    assert "sample-item" not in client.get("/").get_data(as_text=True)


def test_validation() -> None:
    """Invalid input is rejected."""
    client = create_app().test_client()
    assert client.post("/items", data={"name": "", "stock": "5"}).status_code == 400
    assert client.post("/items", data={"name": "sample-item", "stock": "abc"}).status_code == 400
    assert client.post("/items", data={"name": "sample-item", "stock": "-1"}).status_code == 400
