"""Tests for ULID and prefixed ID generation."""

from __future__ import annotations

import pytest

from cognatesync_core.ids import (
    decode_timestamp,
    is_valid_id,
    is_valid_message_key,
    is_valid_ulid,
    new_id,
    new_ulid,
)

TS = 1700000000000
ZERO_RANDOM = bytes(10)


def test_ulid_format() -> None:
    ulid = new_ulid(timestamp_ms=TS, randomness=ZERO_RANDOM)
    assert len(ulid) == 26
    assert is_valid_ulid(ulid)
    assert ulid[0] in "01234567"
    assert "U" not in ulid


def test_ulid_timestamp_roundtrip() -> None:
    ulid = new_ulid(timestamp_ms=TS, randomness=ZERO_RANDOM)
    assert decode_timestamp(ulid) == TS


def test_prefixed_ids() -> None:
    for kind, prefix in [
        ("project", "proj"),
        ("term", "term"),
        ("translation_unit", "cs"),
        ("job", "job"),
        ("manifest", "man"),
    ]:
        value = new_id(kind, timestamp_ms=TS, randomness=ZERO_RANDOM)
        assert value.startswith(prefix + "_")
        assert is_valid_id(kind, value)


def test_invalid_ids() -> None:
    assert not is_valid_ulid("01JQ8Z6K7M9N2P3Q4R5S6T7U8V")  # contains U (not Crockford)
    assert not is_valid_ulid("short")
    assert not is_valid_id("term", "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W")
    with pytest.raises(ValueError):
        new_id("unknown")


def test_message_key() -> None:
    assert is_valid_message_key("item.validation.required")
    assert is_valid_message_key("a.b")
    assert not is_valid_message_key("single")
    assert not is_valid_message_key("Item.Required")
    assert not is_valid_message_key("item..required")
