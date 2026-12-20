"""Routes for the sample inventory application."""

from __future__ import annotations

from flask import Flask, render_template

from app.i18n import t


def create_app() -> Flask:
    """Create the Flask application."""
    app = Flask(__name__)
    app.jinja_env.globals["t"] = t

    @app.route("/")
    def index() -> str:
        """Render the inventory overview page."""
        # The title is resolved through the message catalog.
        return render_template("index.html", title=t("inventory.title"))

    @app.route("/health")
    def health() -> dict[str, str]:
        """Report the application health status."""
        return {"status": "ok"}

    return app
