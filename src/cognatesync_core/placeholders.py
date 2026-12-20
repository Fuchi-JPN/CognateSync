"""Placeholder helpers for message catalogs."""

from __future__ import annotations

import re

PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def extract_placeholders(text: str) -> list[str]:
    """Return placeholder names in first-occurrence order."""
    seen: list[str] = []
    for name in PLACEHOLDER_RE.findall(text):
        if name not in seen:
            seen.append(name)
    return seen
