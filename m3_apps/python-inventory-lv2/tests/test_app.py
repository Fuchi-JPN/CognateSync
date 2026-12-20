"""Route tests for the inventory application."""

from __future__ import annotations

from app import create_app
from app.i18n import t


def test_create_and_warning() -> None:
    """A low-stock item shows a warning."""
    client = create_app().test_client()
    data = {"name": "sample-item", "stock": "3", "threshold": "5"}
    assert client.post("/items/new", data=data).status_code == 302
    page = client.get("/").get_data(as_text=True)
    assert "sample-item" in page
    assert t("spec.message.m005") in page


def test_validation_and_edit() -> None:
    """Invalid input is rejected; items can be edited."""
    client = create_app().test_client()
    assert client.post("/items/new", data={"name": "", "stock": "3", "threshold": "5"}).status_code == 400
    long_name = "x" * 51
    assert client.post("/items/new", data={"name": long_name, "stock": "3", "threshold": "5"}).status_code == 400
    assert client.post("/items/new", data={"name": "sample-item", "stock": "3", "threshold": "-1"}).status_code == 400
    client.post("/items/new", data={"name": "sample-item", "stock": "3", "threshold": "5"})
    updated = {"name": "new-item", "stock": "8", "threshold": "5"}
    assert client.post("/items/1/edit", data=updated).status_code == 302
    assert "new-item" in client.get("/").get_data(as_text=True)
    assert client.get("/items/999/edit").status_code == 404
