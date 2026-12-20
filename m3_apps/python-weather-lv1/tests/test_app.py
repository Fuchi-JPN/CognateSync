"""Route tests for the weather application."""

from __future__ import annotations

from app import create_app
from app.i18n import t


def test_index() -> None:
    """The index page renders."""
    client = create_app().test_client()
    assert client.get("/").status_code == 200


def test_show_weather() -> None:
    """A known city shows its weather."""
    client = create_app().test_client()
    response = client.post("/weather", data={"city": "Tokyo"})
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Sunny" in page
    assert "22" in page


def test_errors() -> None:
    """Empty and unknown cities are rejected."""
    client = create_app().test_client()
    assert client.post("/weather", data={"city": ""}).status_code == 400
    response = client.post("/weather", data={"city": "Atlantis"})
    assert response.status_code == 404
    assert t("spec.message.m002") in response.get_data(as_text=True)
