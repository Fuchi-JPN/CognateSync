"""Route tests for the inventory application."""

from __future__ import annotations

from app import create_app
from app.i18n import t


def test_stock_operations() -> None:
    """Receiving and shipping change the stock."""
    client = create_app().test_client()
    data = {"name": "sample-item", "stock": "5", "threshold": "3"}
    assert client.post("/items", data=data).status_code == 302
    assert "sample-item" in client.get("/").get_data(as_text=True)
    received = client.post("/items/1/stock", data={"action": "in", "quantity": "4"})
    assert received.status_code == 200
    assert "9" in received.get_data(as_text=True)
    shipped = client.post("/items/1/stock", data={"action": "out", "quantity": "2"})
    assert shipped.status_code == 200
    assert "7" in shipped.get_data(as_text=True)


def test_errors() -> None:
    """Invalid quantities, insufficient stock, and missing items are rejected."""
    client = create_app().test_client()
    client.post("/items", data={"name": "sample-item", "stock": "2", "threshold": "3"})
    assert client.post("/items/1/stock", data={"action": "out", "quantity": "5"}).status_code == 400
    assert client.post("/items/1/stock", data={"action": "in", "quantity": "0"}).status_code == 400
    assert client.get("/items/999").status_code == 404


def test_out_of_stock_message() -> None:
    """Zero stock shows the out-of-stock message."""
    client = create_app().test_client()
    client.post("/items", data={"name": "sample-item", "stock": "0", "threshold": "3"})
    page = client.get("/").get_data(as_text=True)
    assert t("spec.message.m002") in page
