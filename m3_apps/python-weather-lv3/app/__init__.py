"""Weather viewer application (extended level)."""

from __future__ import annotations

from flask import Flask, redirect, render_template, request

from app.i18n import t

WEATHER = {
    "Tokyo": {"city": "Tokyo", "condition": "Sunny", "temperature": 22, "humidity": 50},
    "Osaka": {"city": "Osaka", "condition": "Cloudy", "temperature": 24, "humidity": 60},
    "Sapporo": {"city": "Sapporo", "condition": "Rainy", "temperature": 15, "humidity": 80},
}


def create_app() -> Flask:
    """Create the weather viewer application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t
    favorites: list[str] = []

    @app.route("/")
    def index():
        """Render the search page with the favorite list."""
        return render_template(
            "index.html",
            favorites=favorites,
            count_text=t("spec.message.m001", count=len(favorites)),
            empty_text=t("spec.message.m002"),
            error=None,
        )

    @app.route("/search", methods=["POST"])
    def search():
        """Search for a city."""
        city = (request.form.get("city") or "").strip()
        if not city:
            return render_template(
                "index.html",
                favorites=favorites,
                count_text=t("spec.message.m001", count=len(favorites)),
                empty_text=t("spec.message.m002"),
                error=t("spec.message.m003"),
            ), 400
        if city not in WEATHER:
            return render_template(
                "index.html",
                favorites=favorites,
                count_text=t("spec.message.m001", count=len(favorites)),
                empty_text=t("spec.message.m002"),
                error=t("spec.message.m004"),
            ), 404
        return redirect(f"/weather/{city}")

    @app.route("/weather/<city>")
    def show_weather(city: str):
        """Render the weather and favorite controls."""
        weather = WEATHER.get(city)
        if weather is None:
            return t("spec.message.m004"), 404
        favorite = city in favorites
        notice = None
        if request.args.get("added") == "1":
            notice = t("spec.message.m005")
        elif request.args.get("removed") == "1":
            notice = t("spec.message.m006")
        return render_template(
            "weather.html", weather=weather, favorite=favorite, notice=notice
        )

    @app.route("/weather/<city>/favorite", methods=["POST"])
    def add_favorite(city: str):
        """Add a city to the favorites."""
        if city not in WEATHER:
            return t("spec.message.m004"), 404
        if city not in favorites:
            favorites.append(city)
        return redirect(f"/weather/{city}?added=1")

    @app.route("/weather/<city>/unfavorite", methods=["POST"])
    def remove_favorite(city: str):
        """Remove a city from the favorites."""
        if city not in WEATHER:
            return t("spec.message.m004"), 404
        if city in favorites:
            favorites.remove(city)
        return redirect(f"/weather/{city}?removed=1")

    @app.route("/favorites")
    def show_favorites():
        """Render the favorites page."""
        return render_template(
            "favorites.html",
            favorites=favorites,
            count_text=t("spec.message.m001", count=len(favorites)),
            empty_text=t("spec.message.m002"),
        )

    return app
