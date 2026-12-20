"""Benchmark PR-02 indexed rematch against the old O(N^2) implementation."""

from __future__ import annotations

import argparse
import gc
import json
import platform
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.extract.base import text_hash
from cognatesync_core.ids import new_id
from cognatesync_core.models import Ledger, LedgerUnit
from cognatesync_core.pipeline.rematch import rematch
from cognatesync_core.pipeline.units import TranslatableUnit


def make_case(count: int) -> tuple[list[TranslatableUnit], Ledger]:
    units: list[TranslatableUnit] = []
    entries: list[LedgerUnit] = []
    for index in range(count):
        text = f"comment number {index}"
        path = f"src/file_{index:05d}.py"
        structure_path = f"module/comment/{index}"
        source_hash = text_hash(text)
        units.append(
            TranslatableUnit(
                kind="comment",
                file=path,
                line=1,
                column=0,
                text=text,
                source_hash=source_hash,
                structure_path=structure_path,
            )
        )
        entries.append(
            LedgerUnit(
                id=new_id("translation_unit"),
                kind="comment",
                path=path,
                structure_path=structure_path,
                source_hash=source_hash,
                status="new",
            )
        )
    return units, Ledger(project_id=new_id("project"), units=entries)


def naive_rematch(
    units: list[TranslatableUnit], existing: Ledger, project_id: str
):
    """Pre-PR-02 implementation, kept only as a benchmark baseline."""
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
            if unit.message_key:
                found = [
                    e for e in entries if e.id not in matched and e.message_key == unit.message_key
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
                    and e.path == unit.file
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
    return Ledger(project_id=project_id, units=sorted(entries, key=lambda e: e.id)), assignments


def measure_pair(
    units, ledger, project_id: str, runs: int
) -> tuple[list[float], list[float], int, int]:
    naive_timings: list[float] = []
    indexed_timings: list[float] = []
    naive_count = 0
    indexed_count = 0
    for _ in range(runs):
        gc.collect()
        start = time.perf_counter()
        naive_result = naive_rematch(units, ledger, project_id)
        naive_timings.append(time.perf_counter() - start)
        naive_count = len(naive_result[1])

        gc.collect()
        start = time.perf_counter()
        indexed_result = rematch(units, ledger, project_id)
        indexed_timings.append(time.perf_counter() - start)
        indexed_count = len(indexed_result.assignments)
    return naive_timings, indexed_timings, naive_count, indexed_count


def run_case(count: int, runs: int) -> dict:
    units, ledger = make_case(count)
    naive_times, indexed_times, naive_count, indexed_count = measure_pair(
        units, ledger, ledger.project_id, runs
    )
    return {
        "units": count,
        "naive_median_seconds": round(statistics.median(naive_times), 6),
        "naive_runs_seconds": [round(value, 6) for value in naive_times],
        "indexed_median_seconds": round(statistics.median(indexed_times), 6),
        "indexed_runs_seconds": [round(value, 6) for value in indexed_times],
        "naive_assignments": naive_count,
        "indexed_assignments": indexed_count,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--units", type=int, default=4000)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--scaling", action="store_true")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    target = run_case(args.units, args.runs)
    scaling: list[dict] = []
    if args.scaling:
        for count in (250, 500, 1000, 2000, 4000):
            scaling.append(run_case(count, args.runs))
    doubling_ratio = None
    if scaling:
        by_units = {item["units"]: item for item in scaling}
        if 2000 in by_units and 4000 in by_units:
            smaller = by_units[2000]["indexed_median_seconds"]
            larger = by_units[4000]["indexed_median_seconds"]
            doubling_ratio = round(larger / smaller, 2) if smaller else None

    payload = {
        "benchmark": "pr-02-rematch",
        "dataset": "synthetic_rematch",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "parameters": {
            "units": args.units,
            "runs": args.runs,
            "scaling": args.scaling,
        },
        "target": target,
        "scaling": scaling,
        "doubling_ratio_2000_to_4000": doubling_ratio,
        "acceptance": {
            "target_seconds": 0.2,
            "met": target["indexed_median_seconds"] < 0.2,
            "doubling_ratio_target": 2.5,
            "doubling_ratio_met": (
                doubling_ratio is not None and doubling_ratio < 2.5
            ),
        },
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
