"""Nunjucks template extraction (Nunjucks syntax protection + shared HTML walker)."""

from __future__ import annotations

from cognatesync_core.audit.markers import parse_markers
from cognatesync_core.extract.base import ExtractionResult
from cognatesync_core.extract.template_html import (
    MarkerIndex,
    ProtectedTemplate,
    TemplateParser,
    TemplateSpan,
    collect_message_keys,
    structure_events,
    unprotect_template,
)
from cognatesync_core.models import MarkerError, Unsupported

_OPEN_CLOSE = {"{{": "}}", "{%": "%}", "{#": "#}"}


class NunjucksSyntaxError(Exception):
    def __init__(self, message: str, lineno: int):
        super().__init__(message)
        self.lineno = lineno


def _find_close(source: str, start: int, close: str, allow_quotes: bool) -> int:
    index = start
    length = len(source)
    quote: str | None = None
    while index < length:
        char = source[index]
        if quote is not None:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
            index += 1
            continue
        if allow_quotes and char in ("'", '"', "`"):
            quote = char
            index += 1
            continue
        if source.startswith(close, index):
            return index
        index += 1
    return -1


def protect_nunjucks(source: str) -> ProtectedTemplate:
    """Replace Nunjucks constructs ({{ }}, {% %}, {# #}) with placeholders."""
    parts: list[str] = []
    constructs: list[tuple[int, str]] = []
    comments: list[tuple[int, str]] = []
    replacements: list[tuple[str, str, int]] = []
    index = 0
    cursor = 0
    length = len(source)
    while cursor < length:
        candidates = [
            (position, opener)
            for opener in _OPEN_CLOSE
            if (position := source.find(opener, cursor)) != -1
        ]
        if not candidates:
            parts.append(source[cursor:])
            break
        position, opener = min(candidates)
        parts.append(source[cursor:position])
        close = _OPEN_CLOSE[opener]
        end = _find_close(source, position + 2, close, allow_quotes=(opener != "{#"))
        if end == -1:
            lineno = source.count("\n", 0, position) + 1
            raise NunjucksSyntaxError(f"unclosed template construct at line {lineno}", lineno)
        raw = source[position : end + 2]
        lineno = source.count("\n", 0, position) + 1
        if opener == "{#":
            comments.append((lineno, raw))
        else:
            constructs.append((lineno, raw))
        placeholder = f"__COGNATESYNC_JINJA_{index}__"
        newlines = raw.count("\n")
        replacements.append((placeholder, raw, newlines))
        parts.append(placeholder + ("\n" * newlines))
        index += 1
        cursor = end + 2
    return ProtectedTemplate(
        transformed="".join(parts),
        constructs=constructs,
        comments=comments,
        replacements=replacements,
    )


def unprotect_nunjucks(text: str, replacements: list[tuple[str, str, int]]) -> str:
    """Restore protected Nunjucks constructs after text replacement."""
    return unprotect_template(text, replacements)


def template_structure(source: str) -> list[tuple]:
    """Return a translation-insensitive structural skeleton of a template."""
    return structure_events(protect_nunjucks(source).transformed)


def template_spans(source: str) -> tuple[ProtectedTemplate, list[TemplateSpan]]:
    """Return protected template data and translatable spans."""
    protected = protect_nunjucks(source)
    parser = TemplateParser("<template>", MarkerIndex(), protected.transformed, True)
    parser.feed(protected.transformed)
    parser.close()
    return protected, parser.spans


def extract_template(source: str, file: str = "<string>") -> ExtractionResult:
    """Extract text nodes and translatable attributes from a Nunjucks template."""
    result = ExtractionResult()
    try:
        protected = protect_nunjucks(source)
    except NunjucksSyntaxError as exc:
        result.unsupported.append(
            Unsupported(
                file=file,
                line=exc.lineno,
                kind="template-syntax-error",
                message=str(exc),
            )
        )
        return result
    except Exception as exc:  # pragma: no cover - defensive
        result.unsupported.append(
            Unsupported(file=file, line=1, kind="template-lex-error", message=str(exc))
        )
        return result

    for lineno, raw in protected.constructs:
        collect_message_keys(raw, lineno, result)

    marker_index = MarkerIndex()
    source_lines = source.splitlines()
    for lineno, content in protected.comments:
        markers = parse_markers(content)
        for bad in markers.invalid:
            result.marker_errors.append(MarkerError(file=file, line=lineno, marker=bad))
        line_text = source_lines[lineno - 1].strip() if lineno - 1 < len(source_lines) else ""
        marker_index.add(lineno, markers, standalone=line_text.startswith("{#"))

    parser = TemplateParser(file, marker_index, protected.transformed)
    try:
        parser.feed(protected.transformed)
        parser.close()
    except Exception as exc:  # pragma: no cover - defensive
        result.unsupported.append(
            Unsupported(file=file, line=1, kind="template-parse-error", message=str(exc))
        )
        return result

    result.units.extend(parser.units)
    result.message_keys.extend(parser.message_keys)
    result.marker_errors.extend(parser.marker_errors)
    result.unsupported.extend(parser.unsupported)
    return result
