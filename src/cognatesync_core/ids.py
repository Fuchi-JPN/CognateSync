"""Stable identifier generation (ULID) and validation.

ID format fixed at M0 (2026-12-19):
- Generated IDs are ``prefix_`` + 26-character ULID (Crockford Base32).
- Message keys are semantic dot-separated keys instead.
"""

from __future__ import annotations

import os
import re
import time

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_ALPHABET_INDEX = {char: index for index, char in enumerate(_ALPHABET)}

_ULID_RE = re.compile(r"^[0-7][0-9A-HJKMNP-TV-Z]{25}$")
_PREFIXES = {
    "project": "proj",
    "term": "term",
    "translation_unit": "cs",
    "job": "job",
    "manifest": "man",
}
_PREFIXED_ID_RE = {
    name: re.compile(rf"^{prefix}_[0-7][0-9A-HJKMNP-TV-Z]{{25}}$")
    for name, prefix in _PREFIXES.items()
}
_MESSAGE_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")


def _encode(value: int, length: int) -> str:
    chars = ["0"] * length
    for index in range(length - 1, -1, -1):
        chars[index] = _ALPHABET[value & 31]
        value >>= 5
    return "".join(chars)


def new_ulid(timestamp_ms: int | None = None, randomness: bytes | None = None) -> str:
    """Return a new 26-character ULID.

    ``randomness`` may be supplied for deterministic tests (exactly 10 bytes).
    """
    if timestamp_ms is None:
        timestamp_ms = int(time.time() * 1000)
    if not 0 <= timestamp_ms < 1 << 48:
        raise ValueError("timestamp out of 48-bit range")
    if randomness is None:
        randomness = os.urandom(10)
    if len(randomness) != 10:
        raise ValueError("randomness must be exactly 10 bytes")
    return _encode(timestamp_ms, 10) + _encode(int.from_bytes(randomness, "big"), 16)


def decode_timestamp(ulid: str) -> int:
    """Decode the millisecond timestamp from a ULID."""
    if not _ULID_RE.match(ulid):
        raise ValueError(f"invalid ULID: {ulid!r}")
    value = 0
    for char in ulid[:10]:
        value = (value << 5) | _ALPHABET_INDEX[char]
    return value


def is_valid_ulid(value: str) -> bool:
    """Return True when ``value`` is a valid 26-character ULID."""
    return bool(isinstance(value, str) and _ULID_RE.match(value))


def new_id(kind: str, timestamp_ms: int | None = None, randomness: bytes | None = None) -> str:
    """Generate a prefixed ID for ``kind``."""
    try:
        prefix = _PREFIXES[kind]
    except KeyError as exc:
        raise ValueError(f"unknown id kind: {kind!r}") from exc
    return f"{prefix}_{new_ulid(timestamp_ms, randomness)}"


def is_valid_id(kind: str, value: str) -> bool:
    """Return True when ``value`` is a valid prefixed ID for ``kind``."""
    pattern = _PREFIXED_ID_RE.get(kind)
    if pattern is None:
        raise ValueError(f"unknown id kind: {kind!r}")
    return bool(isinstance(value, str) and pattern.match(value))


def is_valid_translation_unit_id(value: str) -> bool:
    """Return True when ``value`` is a valid Translation Unit ID."""
    return is_valid_id("translation_unit", value)


def is_valid_message_key(value: str) -> bool:
    """Return True when ``value`` is a valid Message Key."""
    return bool(isinstance(value, str) and _MESSAGE_KEY_RE.match(value))
