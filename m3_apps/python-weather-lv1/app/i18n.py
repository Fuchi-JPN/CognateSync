"""Minimal message catalog lookup for the sample application."""

from __future__ import annotations

import json
import os
from pathlib import Path

_CATALOGS: dict[str, dict[str, str]] = {}


def current_language() -> str:
    """Return the active language code (default: en)."""
    return os.environ.get("COGNATESYNC_LANG", "en")


def load_catalog(lang: str | None = None) -> dict[str, str]:
    """Load a message catalog from locales/<lang>.json."""
    language = lang or current_language()
    if language not in _CATALOGS:
        base = Path(__file__).resolve().parent.parent / "locales"
        catalog_path = base / f"{language}.json"
        with catalog_path.open(encoding="utf-8") as handle:
            data = json.load(handle)
        _CATALOGS[language] = {item["key"]: item["text"] for item in data["messages"]}
    return _CATALOGS[language]


def t(key: str, **kwargs: object) -> str:
    """Resolve a message key and format its placeholders."""
    text = load_catalog()[key]
    if kwargs:
        return text.format(**kwargs)
    return text
