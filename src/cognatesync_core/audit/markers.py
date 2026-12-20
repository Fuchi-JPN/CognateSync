"""CognateSync marker parsing (cognate:skip / cognate:translate / cognate:id=...)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from cognatesync_core.ids import is_valid_translation_unit_id

_MARKER_RE = re.compile(r"cognate\s*:\s*(skip|translate|id\s*=\s*([A-Za-z0-9_]+))")


@dataclass
class Markers:
    skip: bool = False
    translate: bool = False
    ids: list[str] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)

    @property
    def has_any(self) -> bool:
        return self.skip or self.translate or bool(self.ids) or bool(self.invalid)


def parse_markers(text: str) -> Markers:
    """Parse CognateSync markers from comment text."""
    markers = Markers()
    for match in _MARKER_RE.finditer(text):
        kind = match.group(1)
        if kind == "skip":
            markers.skip = True
        elif kind == "translate":
            markers.translate = True
        else:
            raw = match.group(2)
            if is_valid_translation_unit_id(raw):
                markers.ids.append(raw)
            else:
                markers.invalid.append(match.group(0))
    return markers


def strip_markers(text: str) -> str:
    """Remove marker expressions from a comment and return the remaining text."""
    return _MARKER_RE.sub("", text).strip()
