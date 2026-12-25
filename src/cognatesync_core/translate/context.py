"""Translation context, prompt profiles, long-text splitting, and TM keys."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from cognatesync_core.config import canonical_json
from cognatesync_core.models import PROMPT_PROFILES, TranslationConfig
from cognatesync_core.placeholders import placeholder_occurrences

_PLACEHOLDER_RE = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")
_ICU_ARG_RE = re.compile(r"\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*,")
_JINJA_PLACEHOLDER_RE = re.compile(r"__COGNATESYNC_JINJA_\d+__")
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_PROTECTED_PATTERNS = (
    _PLACEHOLDER_RE,
    _JINJA_PLACEHOLDER_RE,
    _BACKTICK_RE,
)

_SYMBOL_PATTERNS = (
    re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)"),
    re.compile(r"^\s*class\s+([A-Za-z_][A-Za-z0-9_]*)"),
    re.compile(
        r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][A-Za-z0-9_$]*)"
    ),
    re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)"),
    re.compile(r"^\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*[:=]\s*(?:async\s*)?\("),
)

PROMPT_INSTRUCTIONS = {
    "default": "Translate the text into {target_lang}.",
    "comment": (
        "Translate the code comment into {target_lang}. "
        "Keep it concise and do not add code."
    ),
    "ui": (
        "Translate the user-interface string into {target_lang}. "
        "Keep it short and natural for a UI label."
    ),
    "document": (
        "Translate the document text into {target_lang}. "
        "Preserve markdown structure."
    ),
}


def prompt_instruction(profile: str, target_lang: str) -> str:
    """Return the instruction line for a prompt profile."""
    template = PROMPT_INSTRUCTIONS.get(profile, PROMPT_INSTRUCTIONS["default"])
    return template.format(target_lang=target_lang)


def symbol_for(lines: list[str], line: int) -> str | None:
    """Return the nearest enclosing symbol name above ``line`` (1-based)."""
    if not lines or line < 1:
        return None
    for index in range(min(line, len(lines)) - 1, -1, -1):
        text = lines[index]
        for pattern in _SYMBOL_PATTERNS:
            match = pattern.match(text)
            if match:
                return match.group(1)
    return None


def surrounding_context(
    lines: list[str],
    line: int,
    *,
    context_lines: int,
    max_chars: int,
) -> str | None:
    """Return the surrounding source lines around ``line`` (1-based)."""
    if context_lines <= 0 or not lines or line < 1:
        return None
    start = max(0, line - 1 - context_lines)
    end = min(len(lines), line + context_lines)
    snippet = "\n".join(lines[start:end]).strip()
    if not snippet:
        return None
    if max_chars > 0 and len(snippet) > max_chars:
        snippet = snippet[:max_chars].rstrip() + "…"
    return snippet


def build_context(
    *,
    file: str,
    symbol: str | None,
    surrounding: str | None,
    base_context: str | None,
) -> str | None:
    """Compose the context string sent to the engine."""
    parts: list[str] = []
    if base_context:
        parts.append(base_context)
    parts.append(f"file: {file}")
    if symbol:
        parts.append(f"symbol: {symbol}")
    if surrounding:
        parts.append("surrounding:\n" + surrounding)
    return "\n".join(parts) if parts else None


def protected_tokens(text: str) -> Counter[str]:
    """Return placeholders, ICU arguments, Jinja placeholders, and code spans."""
    tokens: Counter[str] = Counter()
    for pattern in (_JINJA_PLACEHOLDER_RE, _BACKTICK_RE):
        tokens.update(pattern.findall(text))
    for kind, name in placeholder_occurrences(text):
        token = f"{{{name}}}" if kind == "simple" else f"icu:{name}"
        tokens[token] += 1
    return tokens


def _icu_span_end(text: str, start: int) -> int:
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index + 1
    return len(text)


def protected_token_spans(text: str) -> list[tuple[int, int]]:
    """Return ``(start, end)`` spans of protected tokens in ``text``."""
    spans: list[tuple[int, int]] = []
    for pattern in _PROTECTED_PATTERNS:
        spans.extend(match.span() for match in pattern.finditer(text))
    spans.extend(
        (match.start(), _icu_span_end(text, match.start()))
        for match in _ICU_ARG_RE.finditer(text)
    )
    spans.sort()
    return spans


def _avoid_protected_split(cut: int, spans: list[tuple[int, int]]) -> int:
    """Move ``cut`` so it never falls inside a protected token span."""
    while True:
        moved = False
        for start, end in spans:
            if start < cut < end:
                cut = start if start > 0 else end
                moved = True
                break
        if not moved:
            return cut


def split_text(text: str, threshold: int) -> list[str]:
    """Split long text into chunks of at most ``threshold`` characters.

    Splits prefer paragraph boundaries, then line boundaries, then sentence
    boundaries, and finally hard character cuts. Chunks concatenate back to
    the original text exactly and never split a protected token.
    """
    if threshold <= 0 or len(text) <= threshold:
        return [text]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > threshold:
        spans = protected_token_spans(remaining)
        window = remaining[:threshold]
        cut = -1
        for separator in ("\n\n", "\n", ". ", "。", "! ", "? ", "; ", ", "):
            index = window.rfind(separator)
            if index > 0:
                cut = index + len(separator)
                break
        if cut <= 0:
            cut = threshold
        cut = _avoid_protected_split(cut, spans)
        chunks.append(remaining[:cut])
        remaining = remaining[cut:]
    if remaining:
        chunks.append(remaining)
    return chunks


def join_chunks(chunks: list[str]) -> str:
    """Reassemble split chunks (they already contain their separators)."""
    return "".join(chunks)


def tm_key(
    text: str,
    *,
    source_lang: str,
    target_lang: str,
    config: TranslationConfig,
    kind: str | None = None,
    glossary: Sequence[dict[str, str]] | None = None,
) -> str:
    """Return the translation-memory key for a source text.

    The key covers the source text, the language pair, the model/engine, and
    the prompt profile, plus the unit kind and glossary when supplied, so
    configuration changes invalidate TM entries.
    """
    payload = {
        "text": text,
        "source_lang": source_lang,
        "target_lang": target_lang,
        "engine": config.engine,
        "model": config.model,
        "prompt_profile": config.prompt_profile,
    }
    if kind is not None:
        payload["kind"] = kind
    if glossary:
        payload["glossary"] = sorted(
            (item.get("source", ""), item.get("target", "")) for item in glossary
        )
    return "tm:" + hashlib.sha256(
        canonical_json(payload).encode("utf-8")
    ).hexdigest()


@dataclass(frozen=True)
class TranslationMemoryEntry:
    key: str
    source: str
    target: str
    source_lang: str
    target_lang: str


def is_tm_eligible(text: str, min_chars: int) -> bool:
    """Return True when a source text is long enough to be stored in the TM."""
    return len(text.strip()) >= max(0, min_chars)


__all__ = [
    "PROMPT_INSTRUCTIONS",
    "PROMPT_PROFILES",
    "TranslationMemoryEntry",
    "build_context",
    "is_tm_eligible",
    "join_chunks",
    "prompt_instruction",
    "protected_token_spans",
    "protected_tokens",
    "split_text",
    "surrounding_context",
    "symbol_for",
    "tm_key",
]
