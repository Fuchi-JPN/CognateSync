"""Tests for translation context, prompt profiles, splitting, and TM keys."""

from __future__ import annotations

from cognatesync_core.models import TranslationConfig
from cognatesync_core.translate.context import (
    build_context,
    is_tm_eligible,
    join_chunks,
    prompt_instruction,
    split_text,
    surrounding_context,
    symbol_for,
    tm_key,
)

PY_SOURCE = """import os


def greet(name):
    # Say hello to the user.
    return f"Hello {name}"


class Greeter:
    def run(self):
        # Run the greeter.
        return greet("world")
"""


def test_symbol_for_python() -> None:
    lines = PY_SOURCE.splitlines()
    assert symbol_for(lines, 5) == "greet"
    assert symbol_for(lines, 11) == "run"
    assert symbol_for(lines, 1) is None


def test_symbol_for_typescript() -> None:
    lines = [
        "export function renderCard() {",
        "  // Render the card.",
        "}",
        "const handler = () => {",
        "  // Handle the click.",
        "};",
    ]
    assert symbol_for(lines, 2) == "renderCard"
    assert symbol_for(lines, 5) == "handler"


def test_surrounding_context() -> None:
    lines = PY_SOURCE.splitlines()
    snippet = surrounding_context(lines, 5, context_lines=1, max_chars=400)
    assert snippet is not None
    assert "def greet" in snippet
    assert "Say hello" in snippet
    assert "return f" in snippet
    assert surrounding_context(lines, 5, context_lines=0, max_chars=400) is None
    truncated = surrounding_context(lines, 5, context_lines=5, max_chars=20)
    assert truncated is not None
    assert len(truncated) <= 21


def test_build_context() -> None:
    context = build_context(
        file="app/routes.py",
        symbol="greet",
        surrounding="def greet():",
        base_context="Inventory app",
    )
    assert context is not None
    assert "Inventory app" in context
    assert "file: app/routes.py" in context
    assert "symbol: greet" in context
    assert "surrounding:" in context
    assert build_context(
        file="a.py", symbol=None, surrounding=None, base_context=None
    ) == "file: a.py"


def test_prompt_profiles() -> None:
    assert "Japanese" in prompt_instruction("default", "Japanese")
    assert "comment" in prompt_instruction("comment", "Japanese")
    assert "user-interface" in prompt_instruction("ui", "Japanese")
    assert "markdown" in prompt_instruction("document", "Japanese")
    assert prompt_instruction("unknown", "Japanese") == prompt_instruction(
        "default", "Japanese"
    )


def test_split_text_roundtrip() -> None:
    text = "First paragraph.\n\nSecond paragraph with more text.\n\nThird one."
    chunks = split_text(text, 30)
    assert len(chunks) > 1
    assert all(len(chunk) <= 30 for chunk in chunks)
    assert join_chunks(chunks) == text


def test_split_text_prefers_boundaries() -> None:
    text = "A" * 10 + ". " + "B" * 10 + ". " + "C" * 10
    chunks = split_text(text, 25)
    assert chunks[0].endswith(". ")
    assert join_chunks(chunks) == text


def test_split_text_hard_cut_and_short() -> None:
    text = "x" * 100
    chunks = split_text(text, 30)
    assert all(len(chunk) <= 30 for chunk in chunks)
    assert join_chunks(chunks) == text
    assert split_text("short", 30) == ["short"]


def test_split_text_keeps_protected_tokens_intact() -> None:
    tokens = ("{user_name}", "`run --flag`", "__COGNATESYNC_JINJA_7__")
    text = (
        "prefix "
        + "a" * 18
        + " {user_name} "
        + "b" * 18
        + " `run --flag` "
        + "c" * 18
        + " __COGNATESYNC_JINJA_7__"
    )
    chunks = split_text(text, 25)
    assert len(chunks) > 1
    assert join_chunks(chunks) == text
    for token in tokens:
        assert sum(chunk.count(token) for chunk in chunks) == 1
        assert any(token in chunk for chunk in chunks)


def test_tm_key_invalidated_by_configuration() -> None:
    base = TranslationConfig(model="m1")
    same = TranslationConfig(model="m1")
    other_model = TranslationConfig(model="m2")
    other_profile = TranslationConfig(model="m1", prompt_profile="comment")
    key = tm_key("Hello world", source_lang="en", target_lang="ja", config=base)
    assert key == tm_key(
        "Hello world", source_lang="en", target_lang="ja", config=same
    )
    assert key != tm_key(
        "Hello world", source_lang="en", target_lang="ja", config=other_model
    )
    assert key != tm_key(
        "Hello world", source_lang="en", target_lang="ja", config=other_profile
    )
    assert key != tm_key(
        "Hello world", source_lang="en", target_lang="fr", config=base
    )
    assert key != tm_key(
        "Hello there", source_lang="en", target_lang="ja", config=base
    )


def test_tm_key_invalidated_by_kind_and_glossary() -> None:
    config = TranslationConfig(model="m1")
    glossary = [{"source": "Hello", "target": "こんにちは"}]
    base = tm_key("Hello world", source_lang="en", target_lang="ja", config=config)
    comment = tm_key(
        "Hello world", source_lang="en", target_lang="ja", config=config, kind="comment"
    )
    ui = tm_key(
        "Hello world", source_lang="en", target_lang="ja", config=config, kind="ui"
    )
    assert len({base, comment, ui}) == 3
    assert tm_key(
        "Hello world", source_lang="en", target_lang="ja", config=config, glossary=glossary
    ) != base


def test_is_tm_eligible() -> None:
    assert is_tm_eligible("x" * 40, 40)
    assert not is_tm_eligible("x" * 39, 40)
    assert is_tm_eligible("anything", 0)
