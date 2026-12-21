"""Tests for ledger rematching."""

from __future__ import annotations

from cognatesync_core.extract.base import text_hash
from cognatesync_core.models import Ledger, TranslationText
from cognatesync_core.pipeline.rematch import rematch
from cognatesync_core.pipeline.units import TranslatableUnit

PROJECT = "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W"


def make_unit(
    *,
    kind: str = "comment",
    file: str = "app/a.py",
    line: int = 1,
    text: str = "Hello world",
    structure_path: str = "module/comment/0",
    message_key: str | None = None,
    explicit_id: str | None = None,
) -> TranslatableUnit:
    return TranslatableUnit(
        kind=kind,
        file=file,
        line=line,
        column=0,
        text=text,
        source_hash=text_hash(text),
        structure_path=structure_path,
        message_key=message_key,
        explicit_id=explicit_id,
    )


def test_new_unit_gets_id() -> None:
    outcome = rematch([make_unit()], Ledger(project_id=PROJECT), PROJECT)
    assert len(outcome.assignments) == 1
    entry = outcome.assignments[0][1]
    assert entry.status == "new"
    assert entry.id.startswith("cs_")


def test_rerun_reuses_id_and_translation() -> None:
    first = rematch([make_unit()], Ledger(project_id=PROJECT), PROJECT)
    entry = first.assignments[0][1]
    entry.translations["ja"] = TranslationText(lang="ja", text="こんにちは世界")
    entry.translation_statuses["ja"] = "translated"
    second = rematch([make_unit()], first.ledger, PROJECT)
    entry2 = second.assignments[0][1]
    assert entry2.id == entry.id
    assert entry2.status == "new"
    assert entry2.translations["ja"].text == "こんにちは世界"
    assert entry2.translation_statuses["ja"] == "translated"


def test_changed_text_marks_changed() -> None:
    first = rematch([make_unit()], Ledger(project_id=PROJECT), PROJECT)
    entry = first.assignments[0][1]
    entry.translations["ja"] = TranslationText(lang="ja", text="旧訳")
    entry.translation_statuses["ja"] = "translated"
    second = rematch([make_unit(text="Hello world!")], first.ledger, PROJECT)
    entry2 = second.assignments[0][1]
    assert entry2.id == entry.id
    assert entry2.status == "changed"
    assert entry2.translations == {}
    assert entry2.translation_statuses == {}


def test_file_move_reuses_id_by_structure_and_hash() -> None:
    first = rematch([make_unit()], Ledger(project_id=PROJECT), PROJECT)
    entry = first.assignments[0][1]
    entry.translations["ja"] = TranslationText(lang="ja", text="訳")
    entry.translation_statuses["ja"] = "translated"
    second = rematch([make_unit(file="app/b.py")], first.ledger, PROJECT)
    entry2 = second.assignments[0][1]
    assert entry2.id == entry.id
    assert entry2.path == "app/b.py"
    assert entry2.translations["ja"].text == "訳"


def test_deleted_unit_marked_deleted() -> None:
    first = rematch([make_unit()], Ledger(project_id=PROJECT), PROJECT)
    second = rematch([], first.ledger, PROJECT)
    assert second.ledger.units[0].status == "deleted"


def test_ambiguous_match_marks_review_required() -> None:
    a = make_unit(structure_path="module/comment/0", text="Same text")
    b = make_unit(structure_path="module/comment/1", text="Same text")
    first = rematch([a, b], Ledger(project_id=PROJECT), PROJECT)
    third = make_unit(structure_path="module/comment/9", text="Same text")
    second = rematch([third], first.ledger, PROJECT)
    entry = second.assignments[0][1]
    assert entry.status == "review-required"


def test_message_key_match() -> None:
    message_unit = make_unit(
        kind="message",
        file=".cognatesync/messages/en.yaml",
        line=0,
        text="Title",
        structure_path="message/inventory.title",
        message_key="inventory.title",
    )
    first = rematch([message_unit], Ledger(project_id=PROJECT), PROJECT)
    entry = first.assignments[0][1]
    entry.translations["ja"] = TranslationText(lang="ja", text="タイトル")
    entry.translation_statuses["ja"] = "translated"
    second = rematch([message_unit], first.ledger, PROJECT)
    assert second.assignments[0][1].id == entry.id


def test_explicit_id_match() -> None:
    first = rematch([make_unit()], Ledger(project_id=PROJECT), PROJECT)
    entry = first.assignments[0][1]
    entry.translations["ja"] = TranslationText(lang="ja", text="旧訳")
    entry.translation_statuses["ja"] = "translated"
    explicit = make_unit(
        text="Different text",
        structure_path="module/comment/7",
        explicit_id=entry.id,
    )
    second = rematch([explicit], first.ledger, PROJECT)
    entry2 = second.assignments[0][1]
    assert entry2.id == entry.id
    assert entry2.status == "changed"
    assert entry2.translations == {}


def test_matched_entry_is_removed_from_source_kind_index() -> None:
    first = rematch(
        [
            make_unit(file="app/a.py", structure_path="module/comment/0", text="Same"),
            make_unit(file="app/b.py", structure_path="module/comment/1", text="Same"),
        ],
        Ledger(project_id=PROJECT),
        PROJECT,
    )
    entries = {entry.path: entry for entry in first.ledger.units}

    second = rematch(
        [
            make_unit(file="app/a.py", structure_path="module/comment/0", text="Same"),
            make_unit(file="app/c.py", structure_path="module/comment/9", text="Same"),
        ],
        first.ledger,
        PROJECT,
    )
    assert second.assignments[0][1].id == entries["app/a.py"].id
    assert second.assignments[1][1].id == entries["app/b.py"].id
    assert second.assignments[1][1].path == "app/c.py"


def test_explicit_id_match_removes_message_key_candidate() -> None:
    first = rematch(
        [
            make_unit(
                kind="message",
                file=".cognatesync/messages/en.yaml",
                line=0,
                text="Title",
                structure_path="message/inventory.title",
                message_key="inventory.title",
            ),
            make_unit(
                kind="message",
                file=".cognatesync/messages/en.yaml",
                line=0,
                text="Title 2",
                structure_path="message/inventory.title.2",
                message_key="inventory.title",
            ),
        ],
        Ledger(project_id=PROJECT),
        PROJECT,
    )
    entry_by_structure = {
        entry.structure_path: entry for entry in first.ledger.units
    }

    second = rematch(
        [
            make_unit(
                kind="message",
                file=".cognatesync/messages/en.yaml",
                line=0,
                text="Different",
                structure_path="message/inventory.title",
                message_key="inventory.title",
                explicit_id=entry_by_structure["message/inventory.title"].id,
            ),
            make_unit(
                kind="message",
                file=".cognatesync/messages/en.yaml",
                line=0,
                text="Title",
                structure_path="message/inventory.title.new",
                message_key="inventory.title",
            ),
        ],
        first.ledger,
        PROJECT,
    )
    assert (
        second.assignments[0][1].id
        == entry_by_structure["message/inventory.title"].id
    )
    assert (
        second.assignments[1][1].id
        == entry_by_structure["message/inventory.title.2"].id
    )


def test_reused_explicit_id_marks_review_required() -> None:
    first = rematch([make_unit()], Ledger(project_id=PROJECT), PROJECT)
    entry = first.assignments[0][1]
    second = rematch(
        [
            make_unit(
                text="A",
                structure_path="module/comment/1",
                explicit_id=entry.id,
            ),
            make_unit(
                text="B",
                structure_path="module/comment/2",
                explicit_id=entry.id,
            ),
        ],
        first.ledger,
        PROJECT,
    )
    assert second.assignments[0][1].id == entry.id
    assert second.assignments[1][1].id != entry.id
    assert second.assignments[1][1].status == "review-required"


def test_new_entries_are_not_reused_in_same_run() -> None:
    outcome = rematch(
        [
            make_unit(structure_path="module/comment/0", text="Same"),
            make_unit(structure_path="module/comment/1", text="Same"),
        ],
        Ledger(project_id=PROJECT),
        PROJECT,
    )
    ids = [entry.id for _, entry in outcome.assignments]
    assert len(set(ids)) == 2
