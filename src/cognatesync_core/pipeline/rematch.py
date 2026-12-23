"""Rematch current translation units to ledger entries (spec §3.5)."""

from __future__ import annotations

from dataclasses import dataclass, field

from cognatesync_core.ids import new_id
from cognatesync_core.models import Ledger, LedgerUnit
from cognatesync_core.pipeline.units import TranslatableUnit


@dataclass
class RematchOutcome:
    ledger: Ledger
    assignments: list[tuple[TranslatableUnit, LedgerUnit]]


@dataclass
class _RematchIndex:
    """Indexes over unmatched ledger entries for O(1) candidate lookup."""

    by_id: dict[str, LedgerUnit] = field(default_factory=dict)
    by_message_key: dict[str, set[str]] = field(default_factory=dict)
    by_path_structure: dict[tuple[str, str | None], set[str]] = field(default_factory=dict)
    by_source_structure: dict[tuple[str, str | None], set[str]] = field(default_factory=dict)
    by_source_kind: dict[tuple[str, str], set[str]] = field(default_factory=dict)

    @classmethod
    def build(cls, entries: list[LedgerUnit]) -> _RematchIndex:
        index = cls()
        for entry in entries:
            index.by_id[entry.id] = entry
            index.add(entry)
        return index

    def add(self, entry: LedgerUnit) -> None:
        if entry.message_key:
            self.by_message_key.setdefault(entry.message_key, set()).add(entry.id)
        self.by_path_structure.setdefault((entry.path, entry.structure_path), set()).add(entry.id)
        self.by_source_structure.setdefault(
            (entry.source_hash, entry.structure_path), set()
        ).add(entry.id)
        self.by_source_kind.setdefault((entry.source_hash, entry.kind), set()).add(entry.id)

    def remove(self, entry: LedgerUnit) -> None:
        if entry.message_key:
            self._discard(self.by_message_key, entry.message_key, entry.id)
        self._discard(
            self.by_path_structure, (entry.path, entry.structure_path), entry.id
        )
        self._discard(
            self.by_source_structure, (entry.source_hash, entry.structure_path), entry.id
        )
        self._discard(self.by_source_kind, (entry.source_hash, entry.kind), entry.id)

    @staticmethod
    def _discard(mapping: dict, key: object, entry_id: str) -> None:
        values = mapping.get(key)
        if values is not None:
            values.discard(entry_id)


def rematch(units: list[TranslatableUnit], existing: Ledger, project_id: str) -> RematchOutcome:
    """Match units to ledger entries in the five-step order defined by the spec."""
    entries: list[LedgerUnit] = [entry.model_copy(deep=True) for entry in existing.units]
    index = _RematchIndex.build(entries)
    by_id = index.by_id
    matched: set[str] = set()
    assignments: list[tuple[TranslatableUnit, LedgerUnit]] = []

    ordered = sorted(
        units, key=lambda unit: (unit.file, unit.line, unit.kind, unit.structure_path, unit.text)
    )
    for unit in ordered:
        entry: LedgerUnit | None = None
        ambiguous = False
        explicit_handled = False

        # 1. explicit Translation Unit ID annotation
        if unit.explicit_id:
            explicit_handled = True
            if unit.explicit_id in by_id:
                if unit.explicit_id in matched:
                    ambiguous = True
                else:
                    entry = by_id[unit.explicit_id]
            else:
                entry = LedgerUnit(
                    id=unit.explicit_id,
                    kind=unit.kind,
                    path=unit.file,
                    structure_path=unit.structure_path,
                    message_key=unit.message_key,
                    source_hash=unit.source_hash,
                    source_text=unit.text,
                    status="new",
                )
                entries.append(entry)
                by_id[entry.id] = entry

        if not explicit_handled:
            # 2. message key
            if unit.message_key:
                found = index.by_message_key.get(unit.message_key)
                if found and len(found) == 1:
                    entry = by_id[next(iter(found))]
                elif found and len(found) > 1:
                    ambiguous = True
            # 3. file path + structure path
            if entry is None and not ambiguous:
                found = index.by_path_structure.get((unit.file, unit.structure_path))
                if found and len(found) == 1:
                    entry = by_id[next(iter(found))]
                elif found and len(found) > 1:
                    ambiguous = True
            # 4. source text + surrounding structure
            if entry is None and not ambiguous:
                found = index.by_source_structure.get(
                    (unit.source_hash, unit.structure_path)
                )
                if found and len(found) == 1:
                    entry = by_id[next(iter(found))]
                elif found and len(found) > 1:
                    ambiguous = True
            if entry is None and not ambiguous:
                found = index.by_source_kind.get((unit.source_hash, unit.kind))
                if found and len(found) == 1:
                    entry = by_id[next(iter(found))]
                elif found and len(found) > 1:
                    ambiguous = True

        if entry is None:
            entry = LedgerUnit(
                id=new_id("translation_unit"),
                kind=unit.kind,
                path=unit.file,
                structure_path=unit.structure_path,
                message_key=unit.message_key,
                source_hash=unit.source_hash,
                source_text=unit.text,
                status="review-required" if ambiguous else "new",
            )
            entries.append(entry)
            by_id[entry.id] = entry

        matched.add(entry.id)
        index.remove(entry)

        if entry.source_hash != unit.source_hash:
            if entry.translations or entry.status != "new":
                entry.status = "changed"
            entry.translations = {}
            entry.translation_statuses = {}
            entry.origins = {}
        else:
            if entry.status in ("deleted", "changed"):
                entry.status = "new"

        entry.kind = unit.kind
        entry.path = unit.file
        entry.structure_path = unit.structure_path
        entry.message_key = unit.message_key
        entry.source_hash = unit.source_hash
        entry.source_text = unit.text
        assignments.append((unit, entry))

    for entry in entries:
        if entry.id not in matched and entry.status != "deleted":
            entry.status = "deleted"

    ledger = Ledger(project_id=project_id, units=sorted(entries, key=lambda e: e.id))
    return RematchOutcome(ledger=ledger, assignments=assignments)
