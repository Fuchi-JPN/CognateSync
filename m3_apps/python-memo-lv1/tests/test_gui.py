"""Japanese GUI smoke test (run when COGNATESYNC_LANG=ja)."""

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
def test_gui() -> None:
    """The index page renders text from the Japanese catalog."""
    client = create_app().test_client()
    html = client.get("/").get_data(as_text=True)
    catalog = json.loads(Path("locales/ja.json").read_text(encoding="utf-8"))
    keys = ["app.title", "spec.message.m001"]
    for item in catalog["messages"]:
        if item["key"] in keys and "{" not in item["text"]:
            assert item["text"] in html
