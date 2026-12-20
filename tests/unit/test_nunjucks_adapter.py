"""Tests for the Nunjucks template extraction adapter."""

from __future__ import annotations

from cognatesync_core.extract.nunjucks_adapter import (
    extract_template,
    template_structure,
)

TEMPLATE = """<!doctype html>
<html>
<head><title>{{ t("page.title") }}</title></head>
<body>
{# cognate:skip #}
<p>Do not translate me</p>
<p>Hello world</p>
<input placeholder="{{ t('form.placeholder') }}" aria-label="Search items">
</body>
</html>
"""


def test_nunjucks_units() -> None:
    result = extract_template(TEMPLATE, file="index.njk")
    texts = [unit.text for unit in result.units]
    assert "Hello world" in texts
    assert "Search items" in texts
    assert "Do not translate me" not in texts
    assert any(
        unit.kind == "template-attribute" and unit.text == "Search items" for unit in result.units
    )


def test_nunjucks_message_keys() -> None:
    result = extract_template(TEMPLATE, file="index.njk")
    keys = [usage.key for usage in result.message_keys]
    assert "page.title" in keys
    assert "form.placeholder" in keys


def test_nunjucks_syntax_error() -> None:
    result = extract_template("{{ unclosed", file="bad.njk")
    assert result.unsupported


def test_nunjucks_structure_ignores_text() -> None:
    left = template_structure("<p>Hello world</p>")
    right = template_structure("<p>こんにちは世界</p>")
    assert left == right
    assert template_structure("<p>Hello</p>") != template_structure("<div>Hello</div>")
