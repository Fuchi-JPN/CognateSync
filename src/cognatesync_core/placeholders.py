"""Placeholder helpers for message catalogs, including ICU MessageFormat."""

from __future__ import annotations

import re

PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _matching_brace(text: str, start: int) -> int:
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
    return -1


def _scan_icu_branches(content: str, out: list[tuple[str, str]]) -> None:
    index = 0
    end = len(content)
    while index < end:
        while index < end and content[index].isspace():
            index += 1
        if index >= end:
            return
        if content.startswith("offset:", index):
            end_offset = index + len("offset:")
            while end_offset < end and not content[end_offset].isspace():
                end_offset += 1
            index = end_offset
            continue
        while index < end and not content[index].isspace() and content[index] != "{":
            index += 1
        while index < end and content[index].isspace():
            index += 1
        if index >= end or content[index] != "{":
            return
        close = _matching_brace(content, index)
        if close == -1 or close >= end:
            return
        _scan_message(content, index + 1, close, out)
        index = close + 1


def _scan_message(
    text: str, start: int, end: int, out: list[tuple[str, str]]
) -> None:
    index = start
    while index < end:
        if text[index] != "{":
            index += 1
            continue
        close = _matching_brace(text, index)
        if close == -1 or close >= end:
            index += 1
            continue
        content = text[index + 1 : close]
        match = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*", content)
        if match is None:
            _scan_message(text, index + 1, close, out)
            index = close + 1
            continue
        name = match.group(1)
        rest = content[match.end() :]
        if not rest:
            out.append(("simple", name))
            index = close + 1
            continue
        if rest.startswith(","):
            out.append(("icu", name))
            after = rest[1:].lstrip()
            type_match = re.match(r"([A-Za-z_][A-Za-z0-9_]*)", after)
            if type_match is not None:
                argument_type = type_match.group(1)
                remainder = after[type_match.end() :].lstrip()
                if remainder.startswith(","):
                    remainder = remainder[1:].lstrip()
                    if argument_type in ("plural", "select", "selectordinal"):
                        _scan_icu_branches(remainder, out)
            index = close + 1
            continue
        index = close + 1


def placeholder_occurrences(text: str) -> list[tuple[str, str]]:
    """Return ``(kind, name)`` occurrences; kind is ``simple`` or ``icu``."""
    occurrences: list[tuple[str, str]] = []
    _scan_message(text, 0, len(text), occurrences)
    return occurrences


def extract_placeholders(text: str) -> list[str]:
    """Return placeholder and ICU argument names in first-occurrence order."""
    seen: list[str] = []
    for _, name in placeholder_occurrences(text):
        if name not in seen:
            seen.append(name)
    return seen
