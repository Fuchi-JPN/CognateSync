"""Tests for asset models and loaders."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from cognatesync_core.assets.glossary import glossary_hash, load_glossary, lookup
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.config import config_hash, load_config
from cognatesync_core.models import Config, Glossary, MessageEntry, Term
from cognatesync_core.placeholders import extract_placeholders
from cognatesync_core.workspace import Workspace

VALID_PROJECT = "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W"
VALID_TERM = "term_01JQ8Z6K7M9N2P3Q4R5S6T7V8X"


def test_placeholders() -> None:
    assert extract_placeholders("Delete {count} of {total}") == ["count", "total"]
    assert extract_placeholders("no placeholders") == []


def test_config_validation() -> None:
    config = Config(project_id=VALID_PROJECT, name="demo")
    assert config.reference_stack == "python-flask"
    with pytest.raises(ValidationError):
        Config(project_id="proj_invalid", name="demo")
    with pytest.raises(ValidationError):
        Config(project_id=VALID_PROJECT, name="demo", reference_stack="react")


def test_message_placeholder_mismatch() -> None:
    with pytest.raises(ValidationError):
        MessageEntry(key="a.b", text="Hello {name}", placeholders=[])


def test_glossary_duplicate_ids() -> None:
    term = Term(id=VALID_TERM, source={"en": "stock"})
    with pytest.raises(ValidationError):
        Glossary(project_id=VALID_PROJECT, terms=[term, term])


def test_load_save_roundtrip(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    config = load_config(workspace)
    assert config.name == "sample-inventory"
    assert config_hash(config)

    glossary = load_glossary(workspace)
    assert glossary_hash(glossary)
    assert len(lookup(glossary, "stock")) == 1
    assert len(lookup(glossary, "在庫")) == 1

    catalog = load_messages(workspace, "en")
    assert len(catalog.messages) == 4
