"""Route tests for the weather application."""

from __future__ import annotations

from app import create_app


def test_search_and_history() -> None:
    """A search redirects to the result and is recorded in history."""
    client = create_app().test_client()
    response = client.post("/search", data={"city": "Tokyo"})
    assert response.status_code == 302
    detail = client.get("/weather/Tokyo").get_data(as_text=True)
    assert "Sunny" in detail
    history = client.get("/history").get_data(as_text=True)
    assert "Tokyo" in history
    assert client.post("/history/1/delete").status_code == 302


def test_errors() -> None:
    """Empty, too long, and unknown cities are rejected."""
    client = create_app().test_client()
    assert client.post("/search", data={"city": ""}).status_code == 400
    long_city = "x" * 31
    assert client.post("/search", data={"city": long_city}).status_code == 400
    assert client.post("/search", data={"city": "Atlantis"}).status_code == 404
    assert client.get("/weather/Atlantis").status_code == 404
