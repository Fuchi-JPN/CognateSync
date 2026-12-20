"""Tests for the Jinja2/HTML template extraction adapter."""

from __future__ import annotations

from cognatesync_core.extract.jinja2_adapter import extract_template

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


def test_template_units() -> None:
    result = extract_template(TEMPLATE, file="index.html")
    texts = [unit.text for unit in result.units]
    assert "Hello world" in texts
    assert "Search items" in texts
    assert "Do not translate me" not in texts
    assert any(
        unit.kind == "template-attribute" and unit.text == "Search items" for unit in result.units
    )


def test_template_message_keys() -> None:
    result = extract_template(TEMPLATE, file="index.html")
    keys = [usage.key for usage in result.message_keys]
    assert "page.title" in keys
    assert "form.placeholder" in keys


def test_template_syntax_error() -> None:
    result = extract_template("{{ unclosed", file="bad.html")
    assert result.unsupported
