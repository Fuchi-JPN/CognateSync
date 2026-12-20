"""Rematch current translation units to ledger entries (spec §3.5)."""

from __future__ import annotations

from dataclasses import dataclass

from cognatesync_core.ids import new_id
from cognatesync_core.models import Ledger, LedgerUnit
from cognatesync_core.pipeline.units import TranslatableUnit


@dataclass
class RematchOutcome:
    ledger: Ledger
    assignments: list[tuple[TranslatableUnit, LedgerUnit]]


def rematch(units: list[TranslatableUnit], existing: Ledger, project_id: str) -> RematchOutcome:
    """Match units to ledger entries in the five-step order defined by the spec."""
    entries: list[LedgerUnit] = [entry.model_copy(deep=True) for entry in existing.units]
    by_id: dict[str, LedgerUnit] = {entry.id: entry for entry in entries}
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
                    status="new",
                )
                entries.append(entry)
                by_id[entry.id] = entry

        if not explicit_handled:
            # 2. message key
            if unit.message_key:
                found = [
                    e for e in entries if e.id not in matched and e.message_key == unit.message_key
                ]
                if len(found) == 1:
                    entry = found[0]
                elif len(found) > 1:
                    ambiguous = True
            # 3. file path + structure path
            if entry is None and not ambiguous:
                found = [
                    e
                    for e in entries
                    if e.id not in matched
                    and e.path == unit.file
                    and e.structure_path == unit.structure_path
                ]
                if len(found) == 1:
                    entry = found[0]
                elif len(found) > 1:
                    ambiguous = True
            # 4. source text + surrounding structure
            if entry is None and not ambiguous:
                found = [
                    e
                    for e in entries
                    if e.id not in matched
                    and e.source_hash == unit.source_hash
                    and e.structure_path == unit.structure_path
                ]
                if len(found) == 1:
                    entry = found[0]
                elif len(found) > 1:
                    ambiguous = True
            if entry is None and not ambiguous:
                found = [
                    e
                    for e in entries
                    if e.id not in matched
                    and e.source_hash == unit.source_hash
                    and e.kind == unit.kind
                ]
                if len(found) == 1:
                    entry = found[0]
                elif len(found) > 1:
                    ambiguous = True

        if entry is None:
            entry = LedgerUnit(
                id=new_id("translation_unit"),
                kind=unit.kind,
                path=unit.file,
                structure_path=unit.structure_path,
                message_key=unit.message_key,
                source_hash=unit.source_hash,
                status="review-required" if ambiguous else "new",
            )
            entries.append(entry)
            by_id[entry.id] = entry

        matched.add(entry.id)

        if entry.source_hash != unit.source_hash:
            if entry.status != "new":
                entry.status = "changed"
            entry.current_translation = None
        else:
            if entry.status == "deleted":
                entry.status = "translated" if entry.current_translation is not None else "new"
            elif entry.status in ("new", "changed") and entry.current_translation is not None:
                entry.status = "translated"

        entry.kind = unit.kind
        entry.path = unit.file
        entry.structure_path = unit.structure_path
        entry.message_key = unit.message_key
        entry.source_hash = unit.source_hash
        assignments.append((unit, entry))

    for entry in entries:
        if entry.id not in matched and entry.status != "deleted":
            entry.status = "deleted"

    ledger = Ledger(project_id=project_id, units=sorted(entries, key=lambda e: e.id))
    return RematchOutcome(ledger=ledger, assignments=assignments)
