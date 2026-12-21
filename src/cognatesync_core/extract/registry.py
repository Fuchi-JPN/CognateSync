"""Pluggable registry for language and template extraction adapters."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from cognatesync_core.discovery import SCRIPT_SUFFIXES
from cognatesync_core.extract import (
    jinja2_adapter,
    nunjucks_adapter,
    python_adapter,
)
from cognatesync_core.extract.base import ExtractionResult
from cognatesync_core.extract.template_html import ProtectedTemplate, TemplateSpan
from cognatesync_core.extract.template_select import (
    JINJA2_SUFFIXES,
    NUNJUCKS_SUFFIXES,
    template_engine_for,
)
from cognatesync_core.extract.treesitter_typescript import (
    TSX_SUFFIXES,
    extract_typescript_treesitter,
)

ExtractFunction = Callable[..., ExtractionResult]
StructureFunction = Callable[[str], list[tuple]]
SpansFunction = Callable[[str], tuple[ProtectedTemplate, list[TemplateSpan]]]
DetectFunction = Callable[[str], bool]


@dataclass(frozen=True)
class LanguageAdapter:
    """One extraction adapter and the file extensions it handles."""

    name: str
    kind: str
    extensions: frozenset[str]
    extract: ExtractFunction
    structure: StructureFunction | None = None
    spans: SpansFunction | None = None
    detect: DetectFunction | None = None


class AdapterRegistry:
    """Registry of extraction adapters selected per file."""

    def __init__(self) -> None:
        self._adapters: list[LanguageAdapter] = []

    def register(self, adapter: LanguageAdapter) -> None:
        """Register ``adapter``; a later registration with the same name replaces it."""
        self.unregister(adapter.name)
        self._adapters.append(adapter)

    def unregister(self, name: str) -> None:
        """Remove the adapter registered under ``name`` if present."""
        self._adapters = [adapter for adapter in self._adapters if adapter.name != name]

    def adapters(self) -> tuple[LanguageAdapter, ...]:
        return tuple(self._adapters)

    def adapter_for(
        self,
        path: str | Path,
        *,
        reference_stack: str = "python-flask",
        source: str | None = None,
    ) -> LanguageAdapter | None:
        """Select the adapter for one file.

        Selection is by file extension. When several template adapters claim
        the extension (``.html``/``.htm``), optional content detection wins,
        then the project reference stack is used as a fallback.
        """
        suffix = Path(path).suffix.lower()
        candidates = [
            adapter for adapter in self._adapters if suffix in adapter.extensions
        ]
        if not candidates:
            return None
        if len(candidates) > 1 and source is not None:
            detected = [
                adapter
                for adapter in candidates
                if adapter.detect is not None and adapter.detect(source)
            ]
            if detected:
                candidates = detected
        if len(candidates) > 1:
            engine = template_engine_for(str(path), reference_stack)
            for adapter in candidates:
                if adapter.kind == "template" and adapter.name == engine:
                    return adapter
        return candidates[0]


def _extract_python(
    source: str, file: str, *, i18n_function: str = "t"
) -> ExtractionResult:
    return python_adapter.extract_python(
        source, file=file, i18n_function=i18n_function
    )


def _extract_typescript(
    source: str, file: str, *, i18n_function: str = "t"
) -> ExtractionResult:
    tsx = Path(file).suffix.lower() in TSX_SUFFIXES
    return extract_typescript_treesitter(
        source, file, i18n_function=i18n_function, tsx=tsx
    )


def _extract_jinja2(
    source: str, file: str, *, i18n_function: str = "t"
) -> ExtractionResult:
    return jinja2_adapter.extract_template(source, file)


def _extract_nunjucks(
    source: str, file: str, *, i18n_function: str = "t"
) -> ExtractionResult:
    return nunjucks_adapter.extract_template(source, file)


def default_registry() -> AdapterRegistry:
    """Build a registry with the built-in Python/TypeScript/Jinja2/Nunjucks adapters."""
    registry = AdapterRegistry()
    registry.register(
        LanguageAdapter(
            name="python",
            kind="language",
            extensions=frozenset({".py"}),
            extract=_extract_python,
        )
    )
    registry.register(
        LanguageAdapter(
            name="typescript",
            kind="language",
            extensions=frozenset(SCRIPT_SUFFIXES),
            extract=_extract_typescript,
        )
    )
    registry.register(
        LanguageAdapter(
            name="jinja2",
            kind="template",
            extensions=frozenset({".html", ".htm"}) | frozenset(JINJA2_SUFFIXES),
            extract=_extract_jinja2,
            structure=jinja2_adapter.template_structure,
            spans=jinja2_adapter.template_spans,
        )
    )
    registry.register(
        LanguageAdapter(
            name="nunjucks",
            kind="template",
            extensions=frozenset({".html", ".htm"}) | frozenset(NUNJUCKS_SUFFIXES),
            extract=_extract_nunjucks,
            structure=nunjucks_adapter.template_structure,
            spans=nunjucks_adapter.template_spans,
        )
    )
    return registry


REGISTRY: AdapterRegistry = default_registry()
