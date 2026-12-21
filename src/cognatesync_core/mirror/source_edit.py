"""Apply translations to source files and strip tracking markers."""

from __future__ import annotations

import ast
import html
import io
import re
import tokenize

from cognatesync_core.extract.template_html import unprotect_template
from cognatesync_core.extract.template_select import template_spans_for_stack
from cognatesync_core.extract.treesitter_typescript import (
    collect_comments,
    collect_jsx_text,
)
from cognatesync_core.extract.typescript_adapter import _line_offsets, _position, _scan

_STRING_PREFIX_RE = re.compile(r'^([rRbBuUfF]{0,2})("""|\'\'\'|"|\')')
_TRACKING_RE = re.compile(r"cognate\s*:\s*id\s*=\s*[A-Za-z0-9_]+")
_JINJA_TRACKING_RE = re.compile(r"\{#\s*cognate\s*:\s*id\s*=\s*[A-Za-z0-9_]+\s*#\}")


def _char_offset(line_text: str, byte_offset: int) -> int:
    return len(line_text.encode("utf-8")[:byte_offset].decode("utf-8", errors="ignore"))


def make_string_literal(text: str, original: str) -> str:
    """Create a Python string literal with the same quote style as ``original``."""
    match = _STRING_PREFIX_RE.match(original)
    quote = match.group(2) if match else '"'
    escaped = text.replace("\\", "\\\\").replace(quote, "\\" + quote)
    if quote in ('"', "'"):
        escaped = escaped.replace("\n", "\\n").replace("\r", "\\r")
    return quote + escaped + quote


def apply_python_translations(source: str, edits_in: list[tuple[str, int, int, str]]) -> str:
    """Apply (kind, line, column, translation) edits to a Python source file."""
    offsets = _line_offsets(source)
    lines = source.splitlines()
    edits: list[tuple[int, int, str]] = []

    comment_tokens: list[tuple[int, int, int, int]] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                comment_tokens.append((tok.start[0], tok.start[1], tok.end[0], tok.end[1]))
    except (tokenize.TokenError, IndentationError):
        pass

    tree = ast.parse(source)
    doc_nodes: dict[int, ast.Constant] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None)
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                doc_nodes[body[0].value.lineno] = body[0].value

    for kind, line, column, translation in edits_in:
        if kind == "comment":
            for start_row, start_col, end_row, end_col in comment_tokens:
                if start_row == line and start_col == column:
                    start = offsets[start_row - 1] + start_col
                    end = offsets[end_row - 1] + end_col
                    edits.append((start, end, "# " + translation.replace("\n", " ")))
                    break
        elif kind == "docstring":
            const = doc_nodes.get(line)
            if const is None:
                continue
            end_lineno = const.end_lineno or const.lineno
            start = offsets[const.lineno - 1] + _char_offset(
                lines[const.lineno - 1], const.col_offset
            )
            end = offsets[end_lineno - 1] + _char_offset(
                lines[end_lineno - 1], const.end_col_offset or 0
            )
            original = source[start:end]
            edits.append((start, end, make_string_literal(translation, original)))

    for start, end, replacement in sorted(edits, key=lambda item: item[0], reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def _comment_replacement(kind: str, raw: str, translation: str) -> str:
    if kind == "docstring" and raw.startswith("/**"):
        body_lines = translation.splitlines() or [""]
        body = "\n".join(" * " + body_line for body_line in body_lines)
        return "/**\n" + body + "\n */"
    if raw.startswith("//"):
        return "// " + translation.replace("\n", " ")
    return "/* " + translation + " */"


def _apply_comment_edits(
    source: str, edits_in: list[tuple[str, int, int, str]], comments: list[tuple[int, int, str]]
) -> str:
    offsets = _line_offsets(source)
    edits: list[tuple[int, int, str]] = []
    for kind, line, column, translation in edits_in:
        for start, end, raw in comments:
            start_line, start_column = _position(offsets, start)
            if start_line != line or start_column != column:
                continue
            edits.append(
                (start, end, _comment_replacement(kind, raw, translation))
            )
            break
    for start, end, replacement in sorted(edits, key=lambda item: item[0], reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def apply_typescript_translations(source: str, edits_in: list[tuple[str, int, int, str]]) -> str:
    """Apply (kind, line, column, translation) edits to a TypeScript/JS source file (lexical)."""
    comments, _ = _scan(source)
    return _apply_comment_edits(
        source, edits_in, [(comment.start, comment.end, comment.raw) for comment in comments]
    )


def apply_typescript_translations_treesitter(
    source: str, edits_in: list[tuple[str, int, int, str]], *, tsx: bool = False
) -> str:
    """Apply edits to a TypeScript/JS source file using tree-sitter byte ranges.

    Falls back to the lexical implementation when tree-sitter reports syntax
    errors, so mirror generation never breaks on unusual sources. ``jsx-text``
    edits are only applied on the tree-sitter path.
    """
    comments = collect_comments(source, tsx=tsx)
    if comments is None:
        return apply_typescript_translations(source, edits_in)
    edits: list[tuple[int, int, str]] = []
    offsets = _line_offsets(source)
    jsx_texts = collect_jsx_text(source, tsx=tsx) if tsx else []
    for kind, line, column, translation in edits_in:
        if kind == "jsx-text":
            for _line2, _column2, start, end, raw in jsx_texts:
                if _line2 != line or _column2 != column:
                    continue
                leading = raw[: len(raw) - len(raw.lstrip())]
                trailing = raw[len(raw.rstrip()) :]
                edits.append(
                    (start, end, leading + translation + trailing)
                )
                break
            continue
        for start, end, raw in comments:
            start_line, start_column = _position(offsets, start)
            if start_line != line or start_column != column:
                continue
            edits.append(
                (start, end, _comment_replacement(kind, raw, translation))
            )
            break
    for start, end, replacement in sorted(edits, key=lambda item: item[0], reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def apply_template_translations(
    source: str,
    translations: dict[str, str],
    reference_stack: str = "python-flask",
    file: str | None = None,
) -> str:
    """Apply structure-path keyed translations to a template."""
    protected, spans = template_spans_for_stack(
        source, reference_stack, file=file
    )
    text = protected.transformed
    edits: list[tuple[int, int, str]] = []
    for span in spans:
        if span.structure_path not in translations:
            continue
        translated = translations[span.structure_path]
        if span.kind == "template-attribute":
            replacement = html.escape(translated, quote=True)
        elif span.kind in ("script-comment", "script-docstring"):
            replacement = _comment_replacement(
                "docstring" if span.kind == "script-docstring" else "comment",
                span.text,
                translated,
            )
        elif span.kind == "script-string":
            replacement = make_string_literal(translated, span.text)
        else:
            raw = span.text
            leading = raw[: len(raw) - len(raw.lstrip())]
            trailing = raw[len(raw.rstrip()) :]
            replacement = leading + html.escape(translated, quote=False) + trailing
        edits.append((span.start, span.end, replacement))
    for start, end, replacement in sorted(edits, key=lambda item: item[0], reverse=True):
        text = text[:start] + replacement + text[end:]
    return unprotect_template(text, protected.replacements)


def strip_tracking_markers(text: str) -> str:
    """Remove translation tracking annotations from source text."""
    text = _JINJA_TRACKING_RE.sub("", text)
    out_lines: list[str] = []
    for line in text.splitlines(keepends=True):
        if "cognate" in line and "id=" in line:
            new_line = _TRACKING_RE.sub("", line)
            stripped = new_line.strip()
            if stripped in ("", "#", "//", "// ", "/*", "*/"):
                continue
            if "#" in new_line and new_line.split("#", 1)[1].strip() == "":
                new_line = new_line.split("#", 1)[0].rstrip()
                if line.endswith("\n"):
                    new_line += "\n"
            out_lines.append(new_line)
        else:
            out_lines.append(line)
    return "".join(out_lines)
