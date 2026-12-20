"""Audit rule codes and text classification helpers."""

from __future__ import annotations

import re

CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_PLACEHOLDER_RE = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")
_JINJA_PLACEHOLDER_RE = re.compile(r"__COGNATESYNC_JINJA_\d+__")
_URL_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://")
_PATH_PREFIXES = ("/", "./", "../", "~/", "\\")
_SQL_RE = re.compile(
    r"^(SELECT|INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|WITH|PRAGMA|VACUUM|ATTACH|DETACH"
    r"|BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE|EXPLAIN|REINDEX|ANALYZE|VALUES|REPLACE"
    r"|TRUNCATE|SET|SHOW|DESCRIBE|USE|CALL|GRANT|REVOKE)\b",
    re.IGNORECASE,
)
_MIME_RE = re.compile(r"^[a-z]+/[a-z0-9.+\-]+")
_TECHNICAL_WITH_PARAMS_RE = re.compile(r"^[a-z][a-z0-9_\-]*=[^\s]+")

CODE_HARDCODED_STRING = "CS-A001"
CODE_NON_ENGLISH_TEXT = "CS-A002"
CODE_UNRESOLVED_KEY = "CS-A003"
CODE_INVALID_MARKER = "CS-A004"
CODE_DYNAMIC_KEY = "CS-A005"
CODE_AGENTS_MD_STALE = "CS-A006"
CODE_UNSUPPORTED = "CS-A101"


def contains_cjk(text: str) -> bool:
    """Return True when the text contains Japanese/CJK characters."""
    return bool(CJK_RE.search(text))


def is_natural_language(text: str, *, strict: bool = False) -> bool:
    """Heuristic: does this string look like natural-language text?

    In strict mode (template text/attributes), any Latin word of two or more
    letters counts as natural language, so single-word UI labels such as
    "Add" or "Save" are also flagged. Single-letter symbols (e.g. B/W) and
    punctuation-only fragments remain allowed.
    """
    t = text.strip()
    if not t:
        return False
    if contains_cjk(t):
        return True
    if _URL_RE.match(t) or _MIME_RE.match(t) or _SQL_RE.match(t):
        return False
    if t.startswith(_PATH_PREFIXES):
        return False
    visible = _JINJA_PLACEHOLDER_RE.sub("", t)
    stripped = _PLACEHOLDER_RE.sub("", visible).strip()
    if not stripped:
        return False
    if strict:
        return bool(re.search(r"[A-Za-z]{2,}", stripped))
    if _JINJA_PLACEHOLDER_RE.search(t) and re.search(r"[A-Za-z]{2,}", stripped):
        return True
    if _PLACEHOLDER_RE.search(visible) and re.search(r"[A-Za-z]{2,}", stripped):
        return True
    if _MIME_RE.match(stripped) or _TECHNICAL_WITH_PARAMS_RE.match(stripped):
        return False
    if not re.search(r"\s", stripped):
        return bool(re.search(r"[.!?]$", stripped)) and bool(re.search(r"[A-Za-z]", stripped))
    words = re.findall(r"[A-Za-z]{2,}", stripped)
    return bool(words)
