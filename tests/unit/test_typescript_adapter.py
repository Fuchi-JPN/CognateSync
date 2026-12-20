"""Tests for the TypeScript/JavaScript extraction adapter."""

from __future__ import annotations

from cognatesync_core.extract.typescript_adapter import (
    extract_typescript,
    strip_comments,
)
from cognatesync_core.mirror.source_edit import apply_typescript_translations

SOURCE = """// Module comment.
import express from "express";

/**
 * Greet a user.
 */
export function greet(name: string): string {
  // Build the greeting.
  const label = "Hello world";
  const url = `https://example.com/${name}`;
  return t("greeting.hello", { name });
}
"""


def test_extracts_units() -> None:
    result = extract_typescript(SOURCE, file="src/app.ts")
    kinds = [unit.kind for unit in result.units]
    assert "comment" in kinds
    assert "docstring" in kinds
    assert "string" in kinds
    texts = [unit.text for unit in result.units]
    assert "Module comment." in texts
    assert "Greet a user." in texts
    assert "Build the greeting." in texts
    assert "Hello world" in texts
    assert any(unit.structure_path == "docstring/0" for unit in result.units)


def test_message_keys() -> None:
    result = extract_typescript(SOURCE, file="src/app.ts")
    assert [(usage.key, usage.dynamic) for usage in result.message_keys] == [
        ("greeting.hello", False)
    ]


def test_dynamic_key() -> None:
    result = extract_typescript("const x = t(key);\n", file="src/a.ts")
    assert result.message_keys[0].dynamic is True


def test_skip_marker() -> None:
    source = 'const label = "Hello world";  // cognate:skip\n'
    result = extract_typescript(source, file="src/a.ts")
    assert result.units == []


def test_strip_comments() -> None:
    stripped = strip_comments(SOURCE)
    assert "Module comment" not in stripped
    assert "Greet a user" not in stripped
    assert "Hello world" in stripped
    assert "export function greet" in stripped


def test_apply_translations() -> None:
    result = extract_typescript(SOURCE, file="src/app.ts")
    edits = []
    for unit in result.units:
        if unit.kind in ("comment", "docstring"):
            edits.append((unit.kind, unit.line, unit.column, "訳: " + unit.text))
    updated = apply_typescript_translations(SOURCE, edits)
    assert "訳: Module comment." in updated
    assert " * 訳: Greet a user." in updated
    assert " * Greet a user." not in updated
    assert "訳: Build the greeting." in updated
    assert "Hello world" in updated
    assert "export function greet" in updated
