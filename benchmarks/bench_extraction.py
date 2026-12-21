"""Benchmark PR-07 adapter registry extraction on the existing fixtures."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.discovery import SCRIPT_SUFFIXES, TEMPLATE_SUFFIXES
from cognatesync_core.extract.python_adapter import extract_python
from cognatesync_core.extract.registry import REGISTRY
from cognatesync_core.extract.template_select import extract_template_for_stack
from cognatesync_core.extract.treesitter_typescript import (
    TSX_SUFFIXES,
    extract_typescript_treesitter,
)

HANDLED_SUFFIXES = {".py"} | SCRIPT_SUFFIXES | TEMPLATE_SUFFIXES


def collect_entries(repo_root: Path) -> list[tuple[Path, str, str, str]]:
    """Return (path, relative path, reference stack, source) for fixture files."""
    fixtures = repo_root / "tests" / "fixtures"
    entries: list[tuple[Path, str, str, str]] = []
    for fixture_name, reference_stack in (
        ("sample_l1", "python-flask"),
        ("sample_node", "node-express"),
    ):
        fixture = fixtures / fixture_name
        if not fixture.is_dir():
            continue
        for path in sorted(fixture.rglob("*")):
            if not path.is_file() or "node_modules" in path.parts:
                continue
            if path.suffix.lower() not in HANDLED_SUFFIXES:
                continue
            rel = path.relative_to(fixture).as_posix()
            source = path.read_text(encoding="utf-8")
            entries.append((path, rel, reference_stack, source))
    return entries


def direct_extract(path: Path, rel: str, reference_stack: str, source: str):
    suffix = path.suffix.lower()
    if suffix == ".py":
        return extract_python(source, file=rel, i18n_function="t")
    if suffix in TEMPLATE_SUFFIXES:
        return extract_template_for_stack(source, rel, reference_stack)
    return extract_typescript_treesitter(
        source, rel, i18n_function="t", tsx=suffix in TSX_SUFFIXES
    )


def registry_extract(path: Path, rel: str, reference_stack: str, source: str):
    adapter = REGISTRY.adapter_for(path, reference_stack=reference_stack)
    if adapter is None:
        raise ValueError(f"no adapter for {rel}")
    return adapter.extract(source, rel, i18n_function="t")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    entries = collect_entries(repo_root)
    if not entries:
        raise SystemExit("no fixture source files found")

    results_match = True
    units = 0
    for path, rel, reference_stack, source in entries:
        via_registry = registry_extract(path, rel, reference_stack, source)
        direct = direct_extract(path, rel, reference_stack, source)
        if via_registry.model_dump(mode="json") != direct.model_dump(mode="json"):
            results_match = False
        units += len(via_registry.units)

    registry_times: list[float] = []
    direct_times: list[float] = []
    for _ in range(args.runs):
        started = time.perf_counter()
        for path, rel, reference_stack, source in entries:
            registry_extract(path, rel, reference_stack, source)
        registry_times.append(time.perf_counter() - started)

        started = time.perf_counter()
        for path, rel, reference_stack, source in entries:
            direct_extract(path, rel, reference_stack, source)
        direct_times.append(time.perf_counter() - started)

    registry_seconds = statistics.median(registry_times)
    direct_seconds = statistics.median(direct_times)
    ratio = registry_seconds / direct_seconds if direct_seconds else None
    within_tolerance = ratio is not None and abs(ratio - 1.0) <= 0.10

    payload = {
        "benchmark": "pr-07-adapter-registry",
        "dataset": "existing_fixtures",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "results": {
            "files": len(entries),
            "units": units,
            "runs": args.runs,
            "registry_seconds": round(registry_seconds, 4),
            "direct_seconds": round(direct_seconds, 4),
            "ratio": round(ratio, 4) if ratio is not None else None,
            "results_match": results_match,
        },
        "acceptance": {
            "results_match": results_match,
            "within_10_percent": within_tolerance,
            "met": results_match and within_tolerance,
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
