"""Tests for inline <script> extraction and JSX/TSX text support."""

from __future__ import annotations

from pathlib import Path

from cognatesync_core.audit.runner import run_audit
from cognatesync_core.config import write_config
from cognatesync_core.extract.jinja2_adapter import extract_template, template_structure
from cognatesync_core.extract.treesitter_typescript import (
    extract_typescript_treesitter,
    normalize_script,
)
from cognatesync_core.mirror.source_edit import (
    apply_template_translations,
    apply_typescript_translations_treesitter,
)
from cognatesync_core.models import Config
from cognatesync_core.pipeline.units import collect_units
from cognatesync_core.verify.runner import check_v4
from cognatesync_core.workspace import Workspace

PROJECT_ID = "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8X"

INLINE = """<!doctype html>
<html>
<body>
<h1>{{ t("poker.title") }}</h1>
<script>
// Deal a new hand.
const label = "Deal cards";
const status = t("poker.status", { count: 2 });
function render() {
  return label + " - " + status;
}
</script>
<style>.card { color: red; }</style>
</body>
</html>
"""

TSX = """// Header comment.
export function Card({ title }: { title: string }) {
  return (
    <section title="Card title">
      <h1>{title}</h1>
      <p>Hello world</p>
      <span>OK</span>
    </section>
  );
}
"""


def make_workspace(tmp_path: Path) -> Workspace:
    root = tmp_path / "ws"
    root.mkdir()
    workspace = Workspace(root)
    write_config(
        workspace,
        Config(project_id=PROJECT_ID, name="inline-script-jsx"),
    )
    return workspace


def test_inline_script_units_and_message_keys() -> None:
    result = extract_template(INLINE, file="index.html")
    assert not result.unsupported
    kinds = {unit.kind for unit in result.units}
    assert "script-comment" in kinds
    assert "script-string" in kinds

    comment = next(unit for unit in result.units if unit.kind == "script-comment")
    assert comment.text == "Deal a new hand."
    assert comment.line == 6
    assert comment.structure_path.startswith(
        "root/html[0]/body[0]/script[0]/"
    )
    label = next(
        unit
        for unit in result.units
        if unit.kind == "script-string" and unit.text == "Deal cards"
    )
    assert label.line == 7

    status = next(
        usage for usage in result.message_keys if usage.key == "poker.status"
    )
    assert status.line == 8


def test_inline_script_syntax_error_is_unsupported() -> None:
    source = "<html><body><script>const broken = ;</script></body></html>\n"
    result = extract_template(source, file="bad.html")
    assert any(
        entry.kind == "script-parse-error" for entry in result.unsupported
    )


def test_inline_script_placeholder_is_preserved() -> None:
    source = '<script>\nconst msg = "{{ greeting }}";\n</script>\n'
    result = extract_template(source, file="index.html")
    texts = [
        unit.text for unit in result.units if unit.kind == "script-string"
    ]
    assert any("__COGNATESYNC_JINJA_" in text for text in texts)


def test_mirror_applies_inline_script_translations() -> None:
    result = extract_template(INLINE, file="index.html")
    translations = {
        unit.structure_path: "訳: " + unit.text
        for unit in result.units
        if unit.kind in ("script-comment", "script-string")
    }
    updated = apply_template_translations(
        INLINE, translations, "python-flask", file="index.html"
    )
    assert "// 訳: Deal a new hand." in updated
    assert '"訳: Deal cards"' in updated
    assert '{{ t("poker.title") }}' in updated
    assert template_structure(INLINE) == template_structure(updated)


def test_style_content_is_not_translated() -> None:
    result = extract_template(INLINE, file="index.html")
    assert not any(".card" in unit.text for unit in result.units)
    assert ("style", ".card { color: red; }") in template_structure(INLINE)


def test_jsx_text_units() -> None:
    result = extract_typescript_treesitter(TSX, file="src/Card.tsx", tsx=True)
    assert not result.unsupported
    jsx = [unit for unit in result.units if unit.kind == "jsx-text"]
    assert [unit.text for unit in jsx] == ["Hello world", "OK"]
    assert all(unit.structure_path.startswith("jsx-text/") for unit in jsx)


def test_jsx_text_mirror_application_and_v4_normalization() -> None:
    result = extract_typescript_treesitter(TSX, file="src/Card.tsx", tsx=True)
    edits = [
        (unit.kind, unit.line, unit.column, "訳: " + unit.text)
        for unit in result.units
        if unit.kind in ("comment", "jsx-text")
    ]
    updated = apply_typescript_translations_treesitter(TSX, edits, tsx=True)
    assert "訳: Hello world" in updated
    assert "訳: OK" in updated
    assert normalize_script(TSX, tsx=True) == normalize_script(updated, tsx=True)


def test_collect_units_includes_inline_script_and_jsx_text(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    (workspace.root / "index.html").write_text(INLINE, encoding="utf-8")
    (workspace.root / "Card.tsx").write_text(TSX, encoding="utf-8")

    units = collect_units(workspace)
    kinds = {(unit.file, unit.kind) for unit in units}
    assert ("index.html", "script-comment") in kinds
    assert ("index.html", "script-string") in kinds
    assert ("Card.tsx", "jsx-text") in kinds


def test_audit_allows_inline_script_ui_strings(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    source = (
        "<html><body><script>\n"
        "// Deal cards to every player.\n"
        'const label = "Deal cards";\n'
        "</script></body></html>\n"
    )
    (workspace.root / "index.html").write_text(source, encoding="utf-8")
    result = run_audit(workspace)
    assert not result.unsupported
    assert not result.violations
    assert result.unit_count >= 2


def test_v4_template_with_inline_script(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    (workspace.root / "index.html").write_text(INLINE, encoding="utf-8")
    mirror = tmp_path / "mirror"
    mirror.mkdir()
    result = extract_template(INLINE, file="index.html")
    translations = {
        unit.structure_path: "訳: " + unit.text
        for unit in result.units
        if unit.kind in ("script-comment", "script-string")
    }
    updated = apply_template_translations(
        INLINE, translations, "python-flask", file="index.html"
    )
    (mirror / "index.html").write_text(updated, encoding="utf-8")

    check = check_v4(workspace, mirror)
    assert check.passed, check.details
