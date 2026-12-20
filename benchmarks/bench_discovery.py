"""Benchmark PR-01 discovery pruning against the old rglob implementation."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.discovery import scan_source_files
from cognatesync_core.models import ScanConfig
from cognatesync_core.workspace import Workspace

NAIVE_EXCLUDED_DIRS = {
    ".git",
    ".cognatesync",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "node_modules",
    "dist",
    "build",
}


def make_fixture(root: Path, node_modules_files: int) -> None:
    (root / "app.py").write_text("x = 1\n", encoding="utf-8")
    package = root / "node_modules" / "pkg"
    package.mkdir(parents=True)
    for index in range(node_modules_files):
        (package / f"file_{index:05d}.js").write_text("// vendored\n", encoding="utf-8")


def naive_discover(root: Path) -> list[Path]:
    """Emulate the pre-PR-01 discover_source_files implementation."""
    python_files: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in NAIVE_EXCLUDED_DIRS for part in rel_parts):
            continue
        if path.suffix == ".py":
            python_files.append(path)
    return python_files


def measure(function, runs: int) -> tuple[list[float], int]:
    timings: list[float] = []
    count = 0
    for _ in range(runs):
        start = time.perf_counter()
        result = function()
        timings.append(time.perf_counter() - start)
        count = len(result) if isinstance(result, list) else len(result.python)
    return timings, count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="synthetic_discovery")
    parser.add_argument("--node-modules-files", type=int, default=20_000)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()
    if args.dataset != "synthetic_discovery":
        parser.error("only --dataset synthetic_discovery is supported in PR-01")

    with tempfile.TemporaryDirectory(prefix="cognatesync-discovery-") as temp:
        root = Path(temp) / "workspace"
        root.mkdir()
        make_fixture(root, args.node_modules_files)
        workspace = Workspace(root)

        naive_times, naive_count = measure(
            lambda: naive_discover(root), args.runs
        )
        pruned_times, pruned_count = measure(
            lambda: scan_source_files(workspace, ScanConfig()), args.runs
        )

    naive_median = statistics.median(naive_times)
    pruned_median = statistics.median(pruned_times)
    payload = {
        "benchmark": "pr-01-discovery",
        "dataset": args.dataset,
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "parameters": {
            "node_modules_files": args.node_modules_files,
            "source_files": 1,
            "runs": args.runs,
        },
        "results": {
            "naive_rglob": {
                "median_seconds": round(naive_median, 6),
                "runs_seconds": [round(value, 6) for value in naive_times],
                "python_files": naive_count,
            },
            "pruned_scan": {
                "median_seconds": round(pruned_median, 6),
                "runs_seconds": [round(value, 6) for value in pruned_times],
                "python_files": pruned_count,
            },
        },
        "target": {
            "baseline_seconds": 1.901,
            "target_seconds": 0.1,
            "met": pruned_median < 0.1,
            "speedup": round(naive_median / pruned_median, 1) if pruned_median else None,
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
