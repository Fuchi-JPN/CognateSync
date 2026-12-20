"""Weather viewer application (standard level)."""

from __future__ import annotations

from datetime import datetime, timezone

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
    history: list[dict] = []
    next_id = {"value": 1}

    @app.route("/")
    def index():
        """Render the search page."""
        return render_template("index.html", error=None)

    @app.route("/search", methods=["POST"])
    def search():
        """Search for a city and record the history entry."""
        city = (request.form.get("city") or "").strip()
        if not city:
            return render_template("index.html", error=t("spec.message.m001")), 400
        if len(city) > 30:
            return render_template("index.html", error=t("spec.message.m002")), 400
        if city not in WEATHER:
            return render_template("index.html", error=t("spec.message.m003")), 404
        history.append(
            {"id": next_id["value"], "city": city, "searched_at": datetime.now(timezone.utc).isoformat()}
        )
        next_id["value"] += 1
        return redirect(f"/weather/{city}")

    @app.route("/weather/<city>")
    def show_weather(city: str):
        """Render the weather for a city."""
        weather = WEATHER.get(city)
        if weather is None:
            return t("spec.message.m003"), 404
        return render_template("weather.html", weather=weather)

    @app.route("/history")
    def show_history():
        """Render the search history (newest first)."""
        deleted = request.args.get("deleted") == "1"
        return render_template("history.html", history=list(reversed(history)), deleted=deleted)

    @app.route("/history/<int:entry_id>/delete", methods=["POST"])
    def delete_history(entry_id: int):
        """Delete one history entry."""
        history[:] = [entry for entry in history if entry["id"] != entry_id]
        return redirect("/history?deleted=1")

    return app
