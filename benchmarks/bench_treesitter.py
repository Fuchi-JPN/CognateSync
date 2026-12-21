"""Benchmark PR-08 tree-sitter TS/TSX extraction (DS-06 React/TSX app)."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.extract.treesitter_typescript import (
    extract_typescript_treesitter,
)
from cognatesync_core.extract.typescript_adapter import extract_typescript

COMPONENT_TEMPLATE = """// Card component __INDEX__.
import { t } from "../i18n";

/**
 * Render card __INDEX__.
 */
export function Card__INDEX__({ title }: { title: string }) {
  const label = "Card label __INDEX__";
  const url = `https://example.com/card/__INDEX__/${title}`;
  return (
    <section className="card" title={label}>
      <h1>{t("card.__INDEX__.title")}</h1>
      <p>{title}</p>
    </section>
  );
}
"""


def build_sources(files: int) -> list[tuple[str, str]]:
    sources: list[tuple[str, str]] = []
    for index in range(files):
        rel = f"src/components/Card{index}.tsx"
        source = COMPONENT_TEMPLATE.replace("__INDEX__", str(index))
        sources.append((rel, source))
    return sources


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=40)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    sources = build_sources(args.files)

    results_match = True
    units = 0
    unsupported = 0
    for rel, source in sources:
        via_treesitter = extract_typescript_treesitter(
            source, file=rel, tsx=True
        )
        lexical = extract_typescript(source, file=rel)
        if via_treesitter.model_dump(mode="json") != lexical.model_dump(mode="json"):
            results_match = False
        units += len(via_treesitter.units)
        unsupported += len(via_treesitter.unsupported)

    treesitter_times: list[float] = []
    lexical_times: list[float] = []
    for _ in range(args.runs):
        started = time.perf_counter()
        for rel, source in sources:
            extract_typescript_treesitter(source, file=rel, tsx=True)
        treesitter_times.append(time.perf_counter() - started)

        started = time.perf_counter()
        for rel, source in sources:
            extract_typescript(source, file=rel)
        lexical_times.append(time.perf_counter() - started)

    treesitter_seconds = statistics.median(treesitter_times)
    lexical_seconds = statistics.median(lexical_times)
    ratio = treesitter_seconds / lexical_seconds if lexical_seconds else None
    within_2x = ratio is not None and ratio <= 2.0

    payload = {
        "benchmark": "pr-08-treesitter-adapter",
        "dataset": "ds-06-react-tsx",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "results": {
            "files": len(sources),
            "units": units,
            "runs": args.runs,
            "treesitter_seconds": round(treesitter_seconds, 4),
            "lexical_seconds": round(lexical_seconds, 4),
            "ratio": round(ratio, 4) if ratio is not None else None,
            "unsupported": unsupported,
            "results_match": results_match,
        },
        "acceptance": {
            "within_2x_of_lexical": within_2x,
            "no_unsupported": unsupported == 0,
            "results_match": results_match,
            "met": within_2x and unsupported == 0 and results_match,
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
