"""Tests for the tree-sitter TypeScript/TSX extraction adapter."""

from __future__ import annotations

from pathlib import Path

from cognatesync_core.extract.registry import REGISTRY
from cognatesync_core.extract.treesitter_typescript import (
    extract_typescript_treesitter,
)
from cognatesync_core.extract.typescript_adapter import (
    extract_typescript,
    strip_comments,
)
from cognatesync_core.mirror.source_edit import (
    apply_typescript_translations,
    apply_typescript_translations_treesitter,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
NODE_FIXTURE = REPO_ROOT / "tests" / "fixtures" / "sample_node"

SOURCE = """// Module comment.
import express from "express";

/**
 * Greet a user.
 */
export function greet(name: string): string {
  // Build the greeting.
  const label = "Hello world";
  const url = `https://example.com/${name}`;
  const escaped = "line\\nbreak";
  return t("greeting.hello", { name });
}
/* Block note. */
const dynamic = t(key);
"""

TSX_SOURCE = """// Header comment.
export const Card = ({ title }: { title: string }) => (
  <section className="card" title="Card title">
    <h1>{title}</h1>
    <p>Hello world</p>
  </section>
);
"""


def test_matches_lexical_scanner() -> None:
    via_treesitter = extract_typescript_treesitter(SOURCE, file="src/app.ts")
    lexical = extract_typescript(SOURCE, file="src/app.ts")
    assert via_treesitter.model_dump() == lexical.model_dump()
    assert via_treesitter.units
    assert not via_treesitter.unsupported


def test_matches_lexical_scanner_on_fixtures() -> None:
    files = [
        path
        for path in sorted(NODE_FIXTURE.rglob("*.ts"))
        if "node_modules" not in path.parts
    ]
    assert files
    for path in files:
        rel = path.relative_to(NODE_FIXTURE).as_posix()
        source = path.read_text(encoding="utf-8")
        via_treesitter = extract_typescript_treesitter(source, file=rel)
        lexical = extract_typescript(source, file=rel)
        assert via_treesitter.model_dump() == lexical.model_dump(), rel


def test_non_ascii_offsets_match() -> None:
    source = "// 日本語コメント\n// English comment\nconst s = \"テキスト\";\n"
    via_treesitter = extract_typescript_treesitter(source, file="src/a.ts")
    lexical = extract_typescript(source, file="src/a.ts")
    assert via_treesitter.model_dump() == lexical.model_dump()


def test_tsx_valid_file_has_no_unsupported() -> None:
    result = extract_typescript_treesitter(TSX_SOURCE, file="src/Card.tsx", tsx=True)
    assert result.unsupported == []
    kinds = [unit.kind for unit in result.units]
    assert "comment" in kinds
    assert "string" in kinds
    assert "jsx-text" in kinds
    lexical = extract_typescript(TSX_SOURCE, file="src/Card.tsx")
    without_jsx = [
        unit for unit in result.units if unit.kind != "jsx-text"
    ]
    assert [unit.model_dump() for unit in without_jsx] == [
        unit.model_dump() for unit in lexical.units
    ]


def test_syntax_error_becomes_unsupported() -> None:
    result = extract_typescript_treesitter(
        "const broken = ;\n", file="src/broken.ts"
    )
    assert result.units == []
    assert len(result.unsupported) == 1
    assert result.unsupported[0].kind == "script-parse-error"


def test_tsx_syntax_error_becomes_unsupported() -> None:
    result = extract_typescript_treesitter(
        "const broken = <div>;\n", file="src/broken.tsx", tsx=True
    )
    assert result.units == []
    assert result.unsupported[0].kind == "script-parse-error"


def test_mirror_application_keeps_structure() -> None:
    result = extract_typescript_treesitter(SOURCE, file="src/app.ts")
    edits = [
        (unit.kind, unit.line, unit.column, "訳: " + unit.text)
        for unit in result.units
        if unit.kind in ("comment", "docstring")
    ]
    updated = apply_typescript_translations_treesitter(SOURCE, edits)
    assert "訳: Module comment." in updated
    assert " * 訳: Greet a user." in updated
    assert "訳: Build the greeting." in updated
    assert "訳: Block note." in updated
    assert strip_comments(updated) == strip_comments(SOURCE)


def test_mirror_application_falls_back_on_syntax_error() -> None:
    source = "// Note.\nconst broken = ;\n"
    lexical_result = apply_typescript_translations(
        source, [("comment", 1, 0, "訳: Note.")]
    )
    result = apply_typescript_translations_treesitter(
        source, [("comment", 1, 0, "訳: Note.")]
    )
    assert result == lexical_result
    assert "訳: Note." in result


def test_registry_routes_scripts_through_treesitter() -> None:
    adapter = REGISTRY.adapter_for("src/app.ts")
    assert adapter is not None
    assert adapter.name == "typescript"
    via_registry = adapter.extract(SOURCE, "src/app.ts")
    lexical = extract_typescript(SOURCE, file="src/app.ts")
    assert via_registry.model_dump() == lexical.model_dump()

    tsx_adapter = REGISTRY.adapter_for("src/Card.tsx")
    assert tsx_adapter is not None
    tsx_result = tsx_adapter.extract(TSX_SOURCE, "src/Card.tsx")
    assert tsx_result.unsupported == []
