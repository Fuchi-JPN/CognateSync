"""Tests for i18n format interoperability and ICU placeholders."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from cognatesync_cli.main import cli
from cognatesync_core.assets.i18n import (
    I18nFormatError,
    detect_format,
    detect_language_from_content,
    export_catalog,
    import_catalog,
    normalize_format,
    normalize_message_key,
    parse_messages,
    render_messages,
)
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.models import MessageEntry
from cognatesync_core.placeholders import extract_placeholders
from cognatesync_core.translate.context import protected_tokens
from cognatesync_core.workspace import Workspace

ENTRIES = [
    ("inventory.title", "Equipment Inventory"),
    ("inventory.delete_confirm", "Delete {count} selected items?"),
    ("items.plural", "{count, plural, one {# item} other {# items}}"),
    ("guide.tip", "Use `code` and __COGNATESYNC_JINJA_1__."),
    ("text.quotes", 'He said "Hi" & <ok>;\nnext line'),
    ("text.unicode", "備品を管理する"),
]


@pytest.mark.parametrize(
    "fmt", ["gettext", "arb", "xliff", "i18next", "android", "ios"]
)
def test_format_roundtrip(fmt: str) -> None:
    rendered = render_messages(
        fmt, ENTRIES, language="ja", source_language="en"
    )
    assert parse_messages(fmt, rendered) == ENTRIES


def test_format_aliases_and_detection() -> None:
    assert normalize_format("po") == "gettext"
    assert normalize_format("xlf") == "xliff"
    assert normalize_format("strings-xml") == "android"
    assert normalize_format("apple-strings") == "ios"
    assert detect_format("messages.po") == "gettext"
    assert detect_format("app.arb") == "arb"
    assert detect_format("messages.xliff") == "xliff"
    assert detect_format("ja.json") == "i18next"
    assert detect_format("strings.xml") == "android"
    assert detect_format("Localizable.strings") == "ios"
    with pytest.raises(I18nFormatError):
        normalize_format("unknown")
    with pytest.raises(I18nFormatError):
        detect_format("messages.txt")


def test_key_normalization() -> None:
    assert normalize_message_key("inventory.title") == "inventory.title"
    assert normalize_message_key("inventory_title") == "inventory.title"
    assert normalize_message_key("appName") == "app.name"
    assert normalize_message_key("hello") == "import.hello"
    assert normalize_message_key("app_name") == "app.name"
    fallback = normalize_message_key("404")
    assert fallback.startswith("import.key_")


def test_arb_metadata_and_language() -> None:
    content = json.dumps(
        {
            "@@locale": "ja",
            "@inventory.title": {"description": "Title"},
            "inventory.title": "備品在庫管理",
            "inventory.empty": "表示する備品がありません。",
        },
        ensure_ascii=False,
    )
    assert detect_language_from_content("arb", content) == "ja"
    assert parse_messages("arb", content) == [
        ("inventory.title", "備品在庫管理"),
        ("inventory.empty", "表示する備品がありません。"),
    ]


def test_gettext_comments_multiline_and_msgctxt() -> None:
    content = (
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=UTF-8\\n"\n'
        '"Language: ja\\n"\n'
        "\n"
        "# comment\n"
        'msgid "inventory.title"\n'
        'msgstr ""\n'
        '"備品在庫管理"\n'
        "\n"
        'msgctxt "inventory.delete_confirm"\n'
        'msgid "Delete item"\n'
        'msgstr "削除しますか？"\n'
    )
    assert detect_language_from_content("gettext", content) == "ja"
    assert parse_messages("gettext", content) == [
        ("inventory.title", "備品在庫管理"),
        ("inventory.delete_confirm", "削除しますか？"),
    ]


def test_xliff_20_parse() -> None:
    content = (
        '<xliff version="2.0" trgLang="ja" '
        'xmlns="urn:oasis:names:tc:xliff:document:2.0">'
        '<file id="f1"><unit id="inventory.title"><segment>'
        "<source>Equipment Inventory</source>"
        "<target>備品在庫管理</target>"
        "</segment></unit></file></xliff>"
    )
    assert detect_language_from_content("xliff", content) == "ja"
    assert parse_messages("xliff", content) == [
        ("inventory.title", "備品在庫管理")
    ]


def test_i18next_nested_and_conflict_fallback() -> None:
    content = json.dumps(
        {"inventory": {"title": "備品在庫管理"}, "menu": {"save": "保存"}},
        ensure_ascii=False,
    )
    assert parse_messages("i18next", content) == [
        ("inventory.title", "備品在庫管理"),
        ("menu.save", "保存"),
    ]
    conflict_entries = [("a.b", "one"), ("a.b.c", "two")]
    rendered = render_messages(
        "i18next", conflict_entries, language="ja", source_language="en"
    )
    assert parse_messages("i18next", rendered) == conflict_entries


def test_android_entities_and_ios_comments() -> None:
    android = (
        '<resources><string name="inventory.title">'
        "Equipment &amp; Tools</string>"
        '<string name="inventory.hint">Use &lt;code&gt;</string>'
        "</resources>"
    )
    assert parse_messages("android", android) == [
        ("inventory.title", "Equipment & Tools"),
        ("inventory.hint", "Use <code>"),
    ]
    ios = (
        '/* comment */\n'
        '// line comment\n'
        '"inventory.title" = "備品 \\"管理\\"";\n'
        '"inventory.empty" = "Nothing";\n'
    )
    assert parse_messages("ios", ios) == [
        ("inventory.title", '備品 "管理"'),
        ("inventory.empty", "Nothing"),
    ]


def test_icu_placeholders_and_protected_tokens() -> None:
    text = "{count, plural, one {{name} has # item} other {{name} has # items}}"
    assert extract_placeholders(text) == ["count", "name"]
    entry = MessageEntry(
        key="items.count",
        text=text,
        placeholders=extract_placeholders(text),
    )
    assert entry.placeholders == ["count", "name"]
    tokens = protected_tokens(text)
    assert tokens["icu:count"] == 1
    assert tokens["{name}"] == 2
    assert extract_placeholders("{gender, select, male {He} female {She}}") == [
        "gender"
    ]


def test_import_catalog_merges_with_existing_yaml(
    sample_workspace: Path, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    source = tmp_path / "import.arb"
    source.write_text(
        json.dumps(
            {
                "inventory.title": "New Title {name}",
                "extra.added": "Additional message",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    summary = import_catalog(
        workspace, fmt="arb", input_path=source, language="ja"
    )
    assert summary.added == 1
    assert summary.updated == 1
    assert summary.unchanged == 0
    assert summary.retained == 3
    catalog = load_messages(workspace, "ja")
    by_key = {message.key: message for message in catalog.messages}
    assert set(by_key) == {
        "inventory.title",
        "inventory.search_placeholder",
        "inventory.empty_message",
        "inventory.delete_confirm",
        "extra.added",
    }
    assert by_key["inventory.title"].text == "New Title {name}"
    assert by_key["inventory.title"].placeholders == ["name"]
    assert by_key["inventory.title"].status == "draft"
    assert by_key["inventory.empty_message"].text == "表示する備品がありません。"
    assert by_key["inventory.empty_message"].status == "approved"
    assert by_key["extra.added"].status == "draft"


def test_export_catalog_roundtrip(
    sample_workspace: Path, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    output = tmp_path / "ja.arb"
    summary = export_catalog(
        workspace, fmt="arb", output_path=output, language="ja"
    )
    assert summary["messages"] == 4
    assert summary["language"] == "ja"
    imported = parse_messages("arb", output.read_text(encoding="utf-8"))
    assert imported[0] == ("inventory.title", "備品在庫管理")
    assert ("inventory.delete_confirm", "選択した{count}件の備品を削除します。よろしいですか？") in imported


def test_cli_i18n_export_and_import(
    sample_workspace: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sample_workspace)
    runner = CliRunner()
    exported = tmp_path / "ja.json"
    result = runner.invoke(
        cli,
        [
            "i18n",
            "export",
            "--format",
            "i18next",
            "--language",
            "ja",
            "--output",
            str(exported),
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["status"] == "ok"
    assert payload["summary"]["messages"] == 4
    assert exported.is_file()

    imported = runner.invoke(
        cli,
        [
            "i18n",
            "import",
            "--format",
            "i18next",
            "--language",
            "fr",
            "--input",
            str(exported),
            "--json",
        ],
    )
    assert imported.exit_code == 0, imported.output
    import_payload = json.loads(imported.output)
    assert import_payload["status"] == "ok"
    assert import_payload["summary"]["added"] == 4
    workspace = Workspace(sample_workspace)
    catalog = load_messages(workspace, "fr")
    assert {message.key for message in catalog.messages} == {
        "inventory.title",
        "inventory.search_placeholder",
        "inventory.empty_message",
        "inventory.delete_confirm",
    }
