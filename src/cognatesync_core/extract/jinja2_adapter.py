"""Jinja2 template extraction (Jinja2 syntax protection + shared HTML walker)."""

from __future__ import annotations

from jinja2 import Environment, TemplateSyntaxError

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


def protect_jinja(source: str) -> ProtectedTemplate:
    """Replace Jinja constructs with placeholders."""
    env = Environment()
    tokens = list(env.lex(source))
    parts: list[str] = []
    constructs: list[tuple[int, str]] = []
    comments: list[tuple[int, str]] = []
    replacements: list[tuple[str, str, int]] = []
    index = 0
    i = 0
    while i < len(tokens):
        lineno, token, value = tokens[i]
        if token == "data":
            parts.append(value)
            i += 1
            continue
        if token == "variable_begin":
            end_token = "variable_end"
        elif token == "block_begin":
            end_token = "block_end"
        elif token == "comment_begin":
            end_token = "comment_end"
        else:
            parts.append(value)
            i += 1
            continue
        j = i + 1
        newlines = value.count("\n")
        raw_parts = [value]
        while j < len(tokens) and tokens[j][1] != end_token:
            newlines += tokens[j][2].count("\n")
            raw_parts.append(tokens[j][2])
            j += 1
        if j >= len(tokens):
            raise TemplateSyntaxError(f"unclosed template construct at line {lineno}", lineno)
        newlines += tokens[j][2].count("\n")
        raw_parts.append(tokens[j][2])
        raw = "".join(raw_parts)
        if token == "comment_begin":
            comments.append((lineno, raw))
        else:
            constructs.append((lineno, raw))
        placeholder = f"__COGNATESYNC_JINJA_{index}__"
        replacements.append((placeholder, raw, newlines))
        parts.append(placeholder + ("\n" * newlines))
        index += 1
        i = j + 1
    return ProtectedTemplate(
        transformed="".join(parts),
        constructs=constructs,
        comments=comments,
        replacements=replacements,
    )


def unprotect_jinja(text: str, replacements: list[tuple[str, str, int]]) -> str:
    """Restore protected Jinja constructs after text replacement."""
    return unprotect_template(text, replacements)


def template_structure(source: str) -> list[tuple]:
    """Return a translation-insensitive structural skeleton of a template."""
    return structure_events(protect_jinja(source).transformed)


def template_spans(source: str) -> tuple[ProtectedTemplate, list[TemplateSpan]]:
    """Return protected template data and translatable spans."""
    protected = protect_jinja(source)
    parser = TemplateParser("<template>", MarkerIndex(), protected.transformed, True)
    parser.feed(protected.transformed)
    parser.close()
    return protected, parser.spans


def extract_template(source: str, file: str = "<string>") -> ExtractionResult:
    """Extract text nodes and translatable attributes from a Jinja2 template."""
    result = ExtractionResult()
    try:
        protected = protect_jinja(source)
    except TemplateSyntaxError as exc:
        result.unsupported.append(
            Unsupported(
                file=file,
                line=exc.lineno or 1,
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
