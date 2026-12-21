"""Tests for the ``cognatesync spec`` document translation."""

from __future__ import annotations

from pathlib import Path

import yaml

from cognatesync_core.assets.glossary import load_glossary
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.spec.runner import run_spec
from cognatesync_core.translate.engine import TranslationResponse
from cognatesync_core.workspace import Workspace

SPEC = """# 在庫管理アプリ

## スコープ

このアプリは備品の在庫を管理する。

## 機能要件

- 備品の一覧を表示する。
- 在庫検索の入力欄を表示する。

「表示する備品がありません。」と表示する。「在庫検索」というラベルを使う。

- `t("key")` を使って文言を解決する。

```text
code block stays unchanged
```
"""


class SpecEngine:
    def __init__(self) -> None:
        self.calls: list = []
        self.mapping = {
            "在庫管理アプリ": "Inventory Management App",
            "スコープ": "Scope",
            "このアプリは備品の在庫を管理する。": "This app manages equipment stock.",
            "機能要件": "Functional Requirements",
            "備品の一覧を表示する。": "Show the list of equipment.",
            "在庫検索の入力欄を表示する。": "Show the inventory search input.",
            "「表示する備品がありません。」と表示する。「在庫検索」というラベルを使う。": (
                'Display "No equipment to display." and use "Search inventory" as the label.'
            ),
            " を使って文言を解決する。": "Resolve messages with t().",
            "表示する備品がありません。": "No equipment to display.",
            "在庫検索": "Search inventory",
        }

    def config_hash(self) -> str:
        return "spec-fake"

    def translate(self, request):
        self.calls.append(request)
        text = self.mapping.get(request.text, "EN: " + request.text)
        return TranslationResponse(text=text, finish_reason="stop", model="fake")


def test_spec_generates_instructions_and_assets(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    spec_path = sample_workspace / "spec_ja.md"
    spec_path.write_text(SPEC, encoding="utf-8")
    terms_path = sample_workspace / "terms.yaml"
    terms_path.write_text(
        yaml.safe_dump(
            {"terms": [{"ja": "品目", "en": "item", "identifier": "item"}]},
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    engine = SpecEngine()
    result = run_spec(workspace, spec_path, terms_path=terms_path, engine=engine)
    output = result.output_path.read_text(encoding="utf-8")
    assert "# Implementation Instructions (English)" in output
    for heading in (
        "## Scope and non-goals",
        "## Functional requirements",
        "## Screens and navigation",
        "## Data model",
        "## Application structure",
        "## Localization architecture",
        "## Message catalog references",
        "## Comment and docstring rules",
        "## Validation and error handling",
        "## Tests and acceptance checks",
        "## CognateSync packaging requirements",
    ):
        assert heading in output
    assert "Inventory Management App" in output
    assert "This app manages equipment stock." in output
    assert "code block stays unchanged" in output
    # Inline code spans are preserved verbatim (not translated).
    assert '`t("key")`' in output
    # Testability / robustness guidance is included.
    assert "COGNATESYNC_LANG=en and COGNATESYNC_LANG=ja" in output
    assert "markupsafe.escape" in output
    assert "data-testid" in output

    en_catalog = load_messages(workspace, "en")
    ja_catalog = load_messages(workspace, "ja")
    en_keys = {message.key for message in en_catalog.messages}
    ja_keys = {message.key for message in ja_catalog.messages}
    new_keys = {item["key"] for item in result.messages}
    assert new_keys <= en_keys
    assert new_keys <= ja_keys
    # "表示する備品がありません。" already exists in the fixture ja catalog and is reused.
    assert result.messages_added == 1
    assert any(
        item["key"] == "inventory.empty_message" and item["ja"] == "表示する備品がありません。"
        for item in result.messages
    )
    assert any(message.text == "No equipment to display." for message in en_catalog.messages)
    assert any(message.text == "Search inventory" for message in en_catalog.messages)

    glossary = load_glossary(workspace)
    assert any(
        term.source.get("en") == "item" and term.target.get("ja") == "品目"
        for term in glossary.terms
    )
    assert result.terms_added == 1


def test_spec_is_idempotent(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    spec_path = sample_workspace / "spec_ja.md"
    spec_path.write_text(SPEC, encoding="utf-8")
    first = run_spec(workspace, spec_path, engine=SpecEngine())
    second = run_spec(workspace, spec_path, engine=SpecEngine())
    assert first.messages_added == 1
    assert second.messages_added == 0
    assert second.translated_blocks > 0


def test_backtick_japanese_is_not_a_message(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    spec_path = sample_workspace / "spec_ja.md"
    spec_path.write_text(
        "# 題名\n\n`在庫検索` はコードではなく日本語だが、バッククォートはコードとして扱う。\n",
        encoding="utf-8",
    )
    result = run_spec(workspace, spec_path, engine=SpecEngine())
    assert result.messages_added == 0
    assert result.messages == []


def test_spec_prune_removes_stale_messages(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    spec_path = sample_workspace / "spec_ja.md"
    spec_path.write_text(SPEC, encoding="utf-8")
    run_spec(workspace, spec_path, engine=SpecEngine())
    en_catalog = load_messages(workspace, "en")
    assert any(message.key.startswith("spec.message.") for message in en_catalog.messages)

    spec_path.write_text("# 題名\n\nメッセージなし。\n", encoding="utf-8")
    result = run_spec(workspace, spec_path, engine=SpecEngine(), prune=True)
    assert result.pruned >= 1
    en_catalog = load_messages(workspace, "en")
    ja_catalog = load_messages(workspace, "ja")
    assert not any(message.key.startswith("spec.message.") for message in en_catalog.messages)
    assert not any(message.key.startswith("spec.message.") for message in ja_catalog.messages)


FRENCH_SPEC = """# Gestion des équipements

## Périmètre

Cette application gère les équipements.

Afficher “Aucun équipement à afficher.” et utiliser “Rechercher l'équipement”.
"""


class FrenchEngine:
    def __init__(self) -> None:
        self.calls: list = []
        self.mapping = {
            "Gestion des équipements": "Equipment Management",
            "Périmètre": "Scope",
            "Cette application gère les équipements.": (
                "This application manages equipment."
            ),
            "Aucun équipement à afficher.": "No equipment to display.",
            "Rechercher l'équipement": "Search equipment",
            (
                "Afficher “Aucun équipement à afficher.” et utiliser "
                "“Rechercher l'équipement”."
            ): (
                'Show "No equipment to display." and use "Search equipment".'
            ),
        }

    def config_hash(self) -> str:
        return "french-fake"

    def translate(self, request):
        self.calls.append(request)
        text = self.mapping.get(request.text, "EN: " + request.text)
        return TranslationResponse(text=text, finish_reason="stop", model="fake")


def test_spec_french_language(sample_workspace: Path) -> None:
    workspace = Workspace(sample_workspace)
    spec_path = sample_workspace / "spec_fr.md"
    spec_path.write_text(FRENCH_SPEC, encoding="utf-8")
    engine = FrenchEngine()
    result = run_spec(workspace, spec_path, language="fr", engine=engine)
    output = result.output_path.read_text(encoding="utf-8")

    assert "# Implementation Instructions (English)" in output
    assert "Equipment Management" in output
    assert "This application manages equipment." in output
    assert result.messages_added == 2
    assert any(
        item["fr"] == "Aucun équipement à afficher."
        and item["en"] == "No equipment to display."
        for item in result.messages
    )
    assert any(
        item["fr"] == "Rechercher l'équipement"
        and item["en"] == "Search equipment"
        for item in result.messages
    )

    en_catalog = load_messages(workspace, "en")
    fr_catalog = load_messages(workspace, "fr")
    assert any(
        message.text == "No equipment to display." for message in en_catalog.messages
    )
    assert any(
        message.text == "Aucun équipement à afficher."
        for message in fr_catalog.messages
    )
