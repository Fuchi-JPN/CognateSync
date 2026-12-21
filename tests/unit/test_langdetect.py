"""Tests for Unicode script detection and language profiles."""

from __future__ import annotations

import pytest

from cognatesync_core.langdetect import (
    contains_target_language,
    detect_scripts,
    distinctive_scripts,
    has_non_ascii_letters,
    is_source_language_text,
    profile_for,
    script_present,
)


def test_detect_scripts() -> None:
    assert detect_scripts("Hello world") == {"Latin"}
    assert detect_scripts("在庫を管理する") == {"Han", "Hiragana"}
    assert detect_scripts("カタカナとひらがな") == {"Katakana", "Hiragana"}
    assert detect_scripts("재고 관리") == {"Hangul"}
    assert detect_scripts("Gestion des équipements") == {"Latin"}
    assert detect_scripts("Привет мир") == {"Cyrillic"}
    assert detect_scripts("123 !? ->") == set()


def test_profiles() -> None:
    assert profile_for("ja") == frozenset(
        {"Hiragana", "Katakana", "Han", "Latin"}
    )
    assert profile_for("ko") == frozenset({"Hangul", "Han", "Latin"})
    assert profile_for("fr") == frozenset({"Latin"})
    assert profile_for("xx") == frozenset({"Latin"})
    assert distinctive_scripts("ja") == ["Han", "Hiragana", "Katakana"]
    assert distinctive_scripts("ko") == ["Hangul"]
    assert distinctive_scripts("fr") == []


def test_is_source_language_text() -> None:
    assert is_source_language_text("Hello world", "en")
    assert is_source_language_text("Gestion des équipements", "en")
    assert not is_source_language_text("在庫を管理する", "en")
    assert not is_source_language_text("재고 관리", "en")
    assert not is_source_language_text("Привет мир", "en")
    assert is_source_language_text("在庫を管理する", "ja")
    assert is_source_language_text("재고 관리", "ko")


def test_contains_target_language() -> None:
    assert contains_target_language("在庫を管理する", "ja")
    assert contains_target_language("재고 관리", "ko")
    assert contains_target_language("Gestion des équipements", "fr")
    assert not contains_target_language("Hello world", "ja")
    assert not contains_target_language("Hello world", "ko")
    assert not contains_target_language("plain ascii only", "fr")
    assert not contains_target_language("在庫", "ko")


def test_has_non_ascii_letters() -> None:
    assert has_non_ascii_letters("café")
    assert has_non_ascii_letters("在庫")
    assert has_non_ascii_letters("재고")
    assert not has_non_ascii_letters("plain ascii 123 !?")
    assert not has_non_ascii_letters("→ ✓")


def test_script_present() -> None:
    assert script_present("在庫", "Han")
    assert not script_present("在庫", "Hangul")
    with pytest.raises(ValueError, match="unknown script"):
        script_present("text", "Klingon")
