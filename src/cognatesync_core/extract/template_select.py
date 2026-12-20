"""Template adapter selection by reference stack."""

from __future__ import annotations

from cognatesync_core.extract import jinja2_adapter, nunjucks_adapter
from cognatesync_core.extract.base import ExtractionResult
from cognatesync_core.extract.template_html import ProtectedTemplate, TemplateSpan


def extract_template_for_stack(source: str, file: str, reference_stack: str) -> ExtractionResult:
    if reference_stack == "node-express":
        return nunjucks_adapter.extract_template(source, file)
    return jinja2_adapter.extract_template(source, file)


def template_structure_for_stack(source: str, reference_stack: str) -> list[tuple]:
    if reference_stack == "node-express":
        return nunjucks_adapter.template_structure(source)
    return jinja2_adapter.template_structure(source)


def template_spans_for_stack(
    source: str, reference_stack: str
) -> tuple[ProtectedTemplate, list[TemplateSpan]]:
    if reference_stack == "node-express":
        return nunjucks_adapter.template_spans(source)
    return jinja2_adapter.template_spans(source)
