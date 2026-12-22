"""Unicode script detection and language profiles.

Replaces the earlier CJK-only detection so target languages other than
Japanese (for example Korean and French) are handled uniformly.
"""

from __future__ import annotations

import re

# Inclusive BMP code point ranges per script. Only letter ranges are listed,
# so punctuation and symbols never count as a script.
_SCRIPT_RANGES: dict[str, list[tuple[int, int]]] = {
    "Latin": [
        (0x41, 0x5A),
        (0x61, 0x7A),
        (0xC0, 0x24F),
        (0x1E00, 0x1EFF),
        (0x2C60, 0x2C7F),
    ],
    "Greek": [(0x370, 0x3FF), (0x1F00, 0x1FFF)],
    "Cyrillic": [(0x400, 0x52F)],
    "Armenian": [(0x531, 0x58F)],
    "Hebrew": [(0x5D0, 0x5EA)],
    "Arabic": [(0x620, 0x64A), (0x671, 0x6D3)],
    "Devanagari": [(0x904, 0x939), (0x93D, 0x94F)],
    "Thai": [(0xE01, 0xE3A), (0xE40, 0xE4E)],
    "Hiragana": [(0x3041, 0x309F)],
    "Katakana": [(0x30A0, 0x30FF), (0x31F0, 0x31FF)],
    "Han": [(0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF)],
    "Hangul": [(0x1100, 0x11FF), (0x3130, 0x318F), (0xAC00, 0xD7A3)],
}

def _class_for(ranges: list[tuple[int, int]]) -> str:
    """Build one character class covering all ranges."""
    return "[" + "".join(f"{chr(low)}-{chr(high)}" for low, high in ranges) + "]"


_SCRIPT_PATTERNS: dict[str, re.Pattern[str]] = {
    name: re.compile(_class_for(ranges)) for name, ranges in _SCRIPT_RANGES.items()
}

# Letters (Unicode category L*) that are not ASCII; used as the fallback
# signal for Latin-script target languages such as French.
_LETTER_RE = re.compile(r"[^\W\d_]")

LANGUAGE_PROFILES: dict[str, frozenset[str]] = {
    "en": frozenset({"Latin"}),
    "fr": frozenset({"Latin"}),
    "de": frozenset({"Latin"}),
    "es": frozenset({"Latin"}),
    "it": frozenset({"Latin"}),
    "pt": frozenset({"Latin"}),
    "nl": frozenset({"Latin"}),
    "ja": frozenset({"Hiragana", "Katakana", "Han", "Latin"}),
    "ko": frozenset({"Hangul", "Han", "Latin"}),
    "zh": frozenset({"Han", "Latin"}),
    "ru": frozenset({"Cyrillic", "Latin"}),
    "el": frozenset({"Greek", "Latin"}),
    "th": frozenset({"Thai", "Latin"}),
    "ar": frozenset({"Arabic", "Latin"}),
    "he": frozenset({"Hebrew", "Latin"}),
    "hi": frozenset({"Devanagari", "Latin"}),
}

KNOWN_SCRIPTS = frozenset(_SCRIPT_RANGES)

# Scripts that signal a target language in page content. Han is shared by
# Japanese, Korean, and Chinese, so Korean is signaled by Hangul only.
_TARGET_SCRIPTS: dict[str, frozenset[str]] = {
    "ja": frozenset({"Hiragana", "Katakana", "Han"}),
    "ko": frozenset({"Hangul"}),
    "zh": frozenset({"Han"}),
    "ru": frozenset({"Cyrillic"}),
    "el": frozenset({"Greek"}),
    "th": frozenset({"Thai"}),
    "ar": frozenset({"Arabic"}),
    "he": frozenset({"Hebrew"}),
    "hi": frozenset({"Devanagari"}),
}


def _combined_pattern(scripts: set[str] | frozenset[str]) -> re.Pattern[str] | None:
    classes = [_class_for(_SCRIPT_RANGES[name]) for name in sorted(scripts)]
    if not classes:
        return None
    if len(classes) == 1:
        return re.compile(classes[0])
    return re.compile("(?:" + "|".join(classes) + ")")


def has_non_ascii_letters(text: str) -> bool:
    """Return True when ``text`` contains letters outside ASCII."""
    for match in _LETTER_RE.finditer(text):
        if not match.group().isascii():
            return True
    return False


def detect_scripts(text: str) -> set[str]:
    """Return the set of letter scripts appearing in ``text``."""
    return {
        name for name, pattern in _SCRIPT_PATTERNS.items() if pattern.search(text)
    }


def script_present(text: str, script: str) -> bool:
    """Return True when ``script`` (a known script name) appears in ``text``."""
    pattern = _SCRIPT_PATTERNS.get(script)
    if pattern is None:
        raise ValueError(f"unknown script: {script!r}")
    return bool(pattern.search(text))


def profile_for(language: str) -> frozenset[str]:
    """Scripts expected for a language code (defaults to Latin)."""
    return LANGUAGE_PROFILES.get(language, frozenset({"Latin"}))


def is_source_language_text(text: str, language: str) -> bool:
    """True when every letter script in ``text`` fits the language profile."""
    profile = profile_for(language)
    if text.isascii():
        return "Latin" in profile
    return detect_scripts(text) <= profile


def distinctive_scripts(language: str) -> list[str]:
    """Scripts that signal ``language`` in page content."""
    scripts = _TARGET_SCRIPTS.get(language)
    if scripts is None:
        scripts = profile_for(language) - {"Latin"}
    return sorted(scripts)


_DISTINCTIVE_PATTERNS: dict[str, re.Pattern[str] | None] = {
    language: _combined_pattern(distinctive_scripts(language))
    for language in LANGUAGE_PROFILES
}


def contains_target_language(text: str, language: str) -> bool:
    """Return True when the text shows characters of ``language``.

    For non-Latin languages any distinctive script counts. Latin-script
    languages fall back to non-ASCII Latin letters (for example accents),
    so explicit ``expect_scripts`` / ``expect_text`` configuration is
    recommended when precision matters.
    """
    pattern = _DISTINCTIVE_PATTERNS.get(language)
    if pattern is not None:
        return bool(pattern.search(text))
    return has_non_ascii_letters(text)
