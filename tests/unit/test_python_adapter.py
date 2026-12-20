"""Tests for the Python extraction adapter."""

from __future__ import annotations

from cognatesync_core.extract.python_adapter import extract_python

SOURCE = '''
"""Module docstring."""

APP_TITLE = "Hello world"  # cognate:skip
GREETING = "Hello world"


def greet(name: str) -> str:
    """Return a greeting."""
    # Explain the greeting.
    # 日本語のコメント
    return t("greeting.hello", name=name)
'''


def test_extracts_units() -> None:
    result = extract_python(SOURCE, file="app.py")
    kinds = [unit.kind for unit in result.units]
    assert "docstring" in kinds
    assert "comment" in kinds
    assert "string" in kinds
    assert any(unit.text == "日本語のコメント" for unit in result.units)
    assert any(
        unit.kind == "docstring" and "Module docstring" in unit.text for unit in result.units
    )
    # The skipped string (line 4) is not extracted; the same text on line 5 is.
    hello_units = [unit for unit in result.units if unit.text == "Hello world"]
    assert [unit.line for unit in hello_units] == [5]


def test_message_keys() -> None:
    result = extract_python(SOURCE, file="app.py")
    assert [(usage.key, usage.dynamic) for usage in result.message_keys] == [
        ("greeting.hello", False)
    ]


def test_skip_marker() -> None:
    source = '# cognate:skip\nMSG = "Hello world"\n'
    result = extract_python(source, file="a.py")
    assert result.units == []


def test_invalid_marker() -> None:
    source = "# cognate:id=not-a-valid-id\n"
    result = extract_python(source, file="a.py")
    assert len(result.marker_errors) == 1


def test_dynamic_key() -> None:
    source = "def f(k):\n    return t(k)\n"
    result = extract_python(source, file="a.py")
    assert result.message_keys[0].dynamic is True


def test_parse_error() -> None:
    result = extract_python("def broken(:\n", file="a.py")
    assert result.unsupported
    assert result.unsupported[0].kind == "python-parse-error"
