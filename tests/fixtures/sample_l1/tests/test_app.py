"""Smoke tests for the sample application."""

from __future__ import annotations

from app.i18n import t


def test_title_is_translated() -> None:
    """The title message resolves from the catalog."""
    assert t("inventory.title")


def test_delete_confirmation_formats_count() -> None:
    """The confirmation message formats its placeholder."""
    assert t("inventory.delete_confirm", count=2)
