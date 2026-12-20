"""Weather viewer application (basic level)."""

from __future__ import annotations

from flask import Flask, render_template, request

from app.i18n import t

WEATHER = {
    "Tokyo": {"city": "Tokyo", "condition": "Sunny", "temperature": 22},
    "Osaka": {"city": "Osaka", "condition": "Cloudy", "temperature": 24},
    "Sapporo": {"city": "Sapporo", "condition": "Rainy", "temperature": 15},
}


def create_app() -> Flask:
    """Create the weather viewer application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t

    @app.route("/")
    def index():
        """Render the weather search page."""
        return render_template("index.html", weather=None, notice=None, error=None)

    @app.route("/weather", methods=["POST"])
    def show_weather():
        """Show the weather for the requested city."""
        city = (request.form.get("city") or "").strip()
        if not city:
            return render_template(
                "index.html", weather=None, notice=None, error=t("spec.message.m001")
            ), 400
        weather = WEATHER.get(city)
        if weather is None:
            return render_template(
                "index.html", weather=None, notice=None, error=t("spec.message.m002")
            ), 404
        return render_template(
            "index.html", weather=weather, notice=t("spec.message.m003"), error=None
        )

    return app
