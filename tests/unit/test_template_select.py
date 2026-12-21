"""Tests for per-file template engine selection."""

from __future__ import annotations

from cognatesync_core.extract.template_select import (
    template_engine_for,
    template_structure_for_stack,
)


def test_template_engine_selection() -> None:
    assert template_engine_for("templates/index.njk", "python-flask") == "nunjucks"
    assert template_engine_for("templates/index.jinja", "node-express") == "jinja2"
    assert template_engine_for("templates/index.j2", "node-express") == "jinja2"
    assert template_engine_for("templates/index.html", "python-flask") == "jinja2"
    assert template_engine_for("templates/index.html", "node-express") == "nunjucks"
    assert template_engine_for(None, "node-express") == "nunjucks"
    assert template_engine_for(None, "python-flask") == "jinja2"


def test_template_structure_uses_file_engine() -> None:
    source = "{% block content %}<p>Hello</p>{% endblock %}"
    assert template_structure_for_stack(
        source, "python-flask", file="templates/index.njk"
    )
    assert template_structure_for_stack(
        source, "node-express", file="templates/index.jinja"
    )
