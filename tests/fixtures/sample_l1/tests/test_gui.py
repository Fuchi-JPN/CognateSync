"""Japanese GUI smoke tests (run when COGNATESYNC_LANG=ja)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from app import create_app


@pytest.mark.skipif(
    os.environ.get("COGNATESYNC_LANG") != "ja",
    reason="Japanese mirror only",  # cognate:skip
)
def test_index_renders_japanese_catalog() -> None:
    """The index page renders text from the Japanese catalog."""
    app = create_app()
    client = app.test_client()
    response = client.get("/")
    html = response.get_data(as_text=True)
    catalog = json.loads(Path("locales/ja.json").read_text(encoding="utf-8"))
    for item in catalog["messages"]:
        if item["key"] in ("inventory.title", "inventory.empty_message"):
            assert item["text"] in html
