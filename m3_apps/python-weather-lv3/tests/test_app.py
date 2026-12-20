"""Route tests for the weather application."""

from __future__ import annotations

from app import create_app


def test_favorites() -> None:
    """Cities can be added to and removed from favorites."""
    client = create_app().test_client()
    assert client.post("/search", data={"city": "Tokyo"}).status_code == 302
    assert client.post("/weather/Tokyo/favorite").status_code == 302
    page = client.get("/favorites").get_data(as_text=True)
    assert "Tokyo" in page
    assert client.post("/weather/Tokyo/unfavorite").status_code == 302
    assert "Tokyo" not in client.get("/favorites").get_data(as_text=True)


def test_errors() -> None:
    """Empty and unknown cities are rejected."""
    client = create_app().test_client()
    assert client.post("/search", data={"city": ""}).status_code == 400
    assert client.post("/search", data={"city": "Atlantis"}).status_code == 404
    assert client.get("/weather/Atlantis").status_code == 404
    assert client.post("/weather/Atlantis/favorite").status_code == 404
