"""Tests for the extraction adapter registry."""

from __future__ import annotations

from cognatesync_core.extract.base import ExtractionResult
from cognatesync_core.extract.python_adapter import extract_python
from cognatesync_core.extract.registry import (
    REGISTRY,
    LanguageAdapter,
    default_registry,
)


def test_default_registry_selects_built_in_adapters() -> None:
    registry = default_registry()
    assert registry.adapter_for("app/routes.py").name == "python"
    assert registry.adapter_for("src/app.ts").name == "typescript"
    assert registry.adapter_for("src/app.jsx").name == "typescript"
    assert registry.adapter_for("templates/index.njk").name == "nunjucks"
    assert registry.adapter_for("templates/index.jinja").name == "jinja2"
    assert (
        registry.adapter_for(
            "templates/index.html", reference_stack="python-flask"
        ).name
        == "jinja2"
    )
    assert (
        registry.adapter_for(
            "templates/index.html", reference_stack="node-express"
        ).name
        == "nunjucks"
    )


def test_unknown_extension_returns_none() -> None:
    registry = default_registry()
    assert registry.adapter_for("data/config.json") is None


def test_register_and_unregister_dummy_adapter() -> None:
    calls: list[str] = []

    def extract(
        source: str, file: str, *, i18n_function: str = "t"
    ) -> ExtractionResult:
        calls.append(file)
        return ExtractionResult()

    registry = default_registry()
    registry.register(
        LanguageAdapter(
            name="dummy",
            kind="language",
            extensions=frozenset({".dummy"}),
            extract=extract,
        )
    )
    adapter = registry.adapter_for("notes/thing.dummy")
    assert adapter is not None
    assert adapter.name == "dummy"
    assert isinstance(adapter.extract("hello", "notes/thing.dummy"), ExtractionResult)
    assert calls == ["notes/thing.dummy"]

    registry.unregister("dummy")
    assert registry.adapter_for("notes/thing.dummy") is None


def test_multiple_adapters_coexist_in_one_project() -> None:
    registry = default_registry()
    files = [
        "app/routes.py",
        "static/app.ts",
        "templates/index.njk",
        "templates/legacy.jinja",
    ]
    names = [registry.adapter_for(file).name for file in files]
    assert names == ["python", "typescript", "nunjucks", "jinja2"]


def test_global_registry_can_host_custom_adapters() -> None:
    def extract(
        source: str, file: str, *, i18n_function: str = "t"
    ) -> ExtractionResult:
        return ExtractionResult()

    REGISTRY.register(
        LanguageAdapter(
            name="test-custom",
            kind="language",
            extensions=frozenset({".custom"}),
            extract=extract,
        )
    )
    try:
        adapter = REGISTRY.adapter_for("x.custom")
        assert adapter is not None
        assert adapter.name == "test-custom"
    finally:
        REGISTRY.unregister("test-custom")
    assert REGISTRY.adapter_for("x.custom") is None


def test_detection_beats_reference_stack_fallback() -> None:
    def extract(
        source: str, file: str, *, i18n_function: str = "t"
    ) -> ExtractionResult:
        return ExtractionResult()

    def detect_jinja(source: str) -> bool:
        return "{% jinja" in source

    registry = default_registry()
    registry.register(
        LanguageAdapter(
            name="jinja2",
            kind="template",
            extensions=frozenset(
                {".html", ".htm", ".jinja", ".jinja2", ".j2"}
            ),
            extract=extract,
            detect=detect_jinja,
        )
    )
    adapter = registry.adapter_for(
        "templates/index.html",
        reference_stack="node-express",
        source="{% jinja something %}",
    )
    assert adapter is not None
    assert adapter.name == "jinja2"


def test_registry_extraction_matches_direct_call() -> None:
    source = 'def greet():\n    """Docstring."""\n    # Comment\n    return "Text"\n'
    registry = default_registry()
    adapter = registry.adapter_for("app/sample.py")
    assert adapter is not None
    via_registry = adapter.extract(source, "app/sample.py", i18n_function="t")
    direct = extract_python(source, file="app/sample.py", i18n_function="t")
    assert via_registry.model_dump() == direct.model_dump()
