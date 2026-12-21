"""Template adapter selection by file extension, with stack fallback."""

from __future__ import annotations

from pathlib import Path

from cognatesync_core.extract import jinja2_adapter, nunjucks_adapter
from cognatesync_core.extract.base import ExtractionResult
from cognatesync_core.extract.template_html import ProtectedTemplate, TemplateSpan

JINJA2_SUFFIXES = {".jinja", ".jinja2", ".j2"}
NUNJUCKS_SUFFIXES = {".njk"}


def template_engine_for(file: str | None, reference_stack: str) -> str:
    """Select a template engine for one file.

    Explicit extensions win; ``.html``/``.htm`` and unknown extensions fall
    back to the project reference stack.
    """
    if file:
        suffix = Path(file).suffix.lower()
        if suffix in NUNJUCKS_SUFFIXES:
            return "nunjucks"
        if suffix in JINJA2_SUFFIXES:
            return "jinja2"
    return "nunjucks" if reference_stack == "node-express" else "jinja2"


def extract_template_for_stack(source: str, file: str, reference_stack: str) -> ExtractionResult:
    if template_engine_for(file, reference_stack) == "nunjucks":
        return nunjucks_adapter.extract_template(source, file)
    return jinja2_adapter.extract_template(source, file)


def template_structure_for_stack(
    source: str, reference_stack: str, file: str | None = None
) -> list[tuple]:
    if template_engine_for(file, reference_stack) == "nunjucks":
        return nunjucks_adapter.template_structure(source)
    return jinja2_adapter.template_structure(source)


def template_spans_for_stack(
    source: str, reference_stack: str, file: str | None = None
) -> tuple[ProtectedTemplate, list[TemplateSpan]]:
    if template_engine_for(file, reference_stack) == "nunjucks":
        return nunjucks_adapter.template_spans(source)
    return jinja2_adapter.template_spans(source)
