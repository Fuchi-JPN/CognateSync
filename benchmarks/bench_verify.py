"""Benchmark PR-03 analysis cache on a synthetic predeploy verification."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.analysis import AnalysisCache
from cognatesync_core.assets.glossary import write_glossary
from cognatesync_core.assets.messages import write_messages
from cognatesync_core.config import write_config
from cognatesync_core.ids import new_id
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.models import (
    Config,
    Glossary,
    MessageCatalog,
)
from cognatesync_core.translate.engine import TranslationResponse
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace


class FakeEngine:
    def config_hash(self) -> str:
        return "fake-engine-config-hash"

    def translate(self, request):
        return TranslationResponse(
            text="訳 " + request.text,
            finish_reason="stop",
            model="fake-model",
        )


def make_workspace(root: Path, files: int, comments_per_file: int) -> Workspace:
    workspace = Workspace(root)
    write_config(
        workspace,
        Config(
            project_id=new_id("project"),
            name="verify-benchmark",
            target_langs=["ja"],
            checks={
                "v5_commands": ['python -c "pass"'],
                "v6_commands": ['python -c "pass"'],
            },
        ),
    )
    write_glossary(
        workspace,
        Glossary(project_id=workspace_project_id(workspace), terms=[]),
    )
    write_messages(
        workspace,
        MessageCatalog(
            project_id=workspace_project_id(workspace),
            language="en",
            messages=[],
        ),
    )
    app = root / "app"
    app.mkdir()
    for index in range(files):
        lines = [
            f"# comment {index}-{comment}"
            for comment in range(comments_per_file)
        ]
        lines.extend(
            [
                f"def function_{index}():",
                f'    """Docstring {index}."""',
                "    return 0",
            ]
        )
        (app / f"file_{index:05d}.py").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
    return workspace


def workspace_project_id(workspace: Workspace) -> str:
    from cognatesync_core.config import load_config

    return load_config(workspace).project_id


def time_verify(workspace: Workspace, mirror: Path, **kwargs) -> float:
    start = time.perf_counter()
    report = run_verify(
        workspace, "ja", mirror_path=mirror, suite="predeploy", **kwargs
    )
    elapsed = time.perf_counter() - start
    if not report.passed:
        failing = [check for check in report.checks if not check.passed]
        raise RuntimeError(f"verify failed: {failing}")
    return elapsed


def delta(before: dict[str, int], after: dict[str, int]) -> dict[str, int]:
    return {key: after[key] - before[key] for key in after}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="synthetic_workspace")
    parser.add_argument("--suite", default="predeploy")
    parser.add_argument("--files", type=int, default=1000)
    parser.add_argument("--comments-per-file", type=int, default=4)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()
    if args.dataset != "synthetic_workspace":
        parser.error("only --dataset synthetic_workspace is supported in PR-03")
    if args.suite != "predeploy":
        parser.error("only --suite predeploy is supported in PR-03")

    with tempfile.TemporaryDirectory(prefix="cognatesync-verify-") as temp:
        root = Path(temp) / "workspace"
        root.mkdir()
        workspace = make_workspace(root, args.files, args.comments_per_file)
        mirror = Path(temp) / "mirror"
        run_mirror(workspace, "ja", out_path=mirror, engine=FakeEngine(), use_cache=False)

        baseline_times = [
            time_verify(workspace, mirror, use_cache=False)
            for _ in range(args.runs)
        ]
        cache = AnalysisCache(workspace)
        cache.clear()
        cold_seconds = time_verify(workspace, mirror, cache=cache)
        cold_stats = cache.stats()

        warm_runs: list[dict] = []
        for _ in range(args.runs):
            before = cache.stats()
            seconds = time_verify(workspace, mirror, cache=cache)
            after = cache.stats()
            extraction = delta(before, after)
            extraction_total = (
                extraction["extraction_hits"] + extraction["extraction_misses"]
            )
            structure = delta(before, after)
            structure_total = (
                structure["structure_hits"] + structure["structure_misses"]
            )
            ledger = delta(before, after)
            ledger_total = ledger["ledger_hits"] + ledger["ledger_misses"]
            warm_runs.append(
                {
                    "seconds": round(seconds, 6),
                    "extraction_hits": extraction["extraction_hits"],
                    "extraction_misses": extraction["extraction_misses"],
                    "extraction_hit_rate": (
                        round(
                            extraction["extraction_hits"] / extraction_total, 4
                        )
                        if extraction_total
                        else 1.0
                    ),
                    "structure_hits": structure["structure_hits"],
                    "structure_misses": structure["structure_misses"],
                    "structure_hit_rate": (
                        round(
                            structure["structure_hits"] / structure_total, 4
                        )
                        if structure_total
                        else 1.0
                    ),
                    "ledger_hits": ledger["ledger_hits"],
                    "ledger_misses": ledger["ledger_misses"],
                    "ledger_hit_rate": (
                        round(ledger["ledger_hits"] / ledger_total, 4)
                        if ledger_total
                        else 1.0
                    ),
                }
            )

    baseline_median = statistics.median(baseline_times)
    warm_median = statistics.median([run["seconds"] for run in warm_runs])
    warm_extraction_hit_rate = statistics.median(
        [run["extraction_hit_rate"] for run in warm_runs]
    )
    warm_structure_hit_rate = statistics.median(
        [run["structure_hit_rate"] for run in warm_runs]
    )
    warm_ledger_hit_rate = statistics.median(
        [run["ledger_hit_rate"] for run in warm_runs]
    )
    payload = {
        "benchmark": "pr-03-analysis-cache",
        "dataset": args.dataset,
        "suite": args.suite,
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "parameters": {
            "files": args.files,
            "comments_per_file": args.comments_per_file,
            "units": args.files * (args.comments_per_file + 1),
            "runs": args.runs,
        },
        "results": {
            "baseline_no_cache": {
                "median_seconds": round(baseline_median, 6),
                "runs_seconds": [round(value, 6) for value in baseline_times],
            },
            "cache_cold": {
                "seconds": round(cold_seconds, 6),
                "stats": cold_stats,
            },
            "cache_warm": {
                "median_seconds": round(warm_median, 6),
                "runs": warm_runs,
            },
        },
        "acceptance": {
            "speedup_target": 2.0,
            "speedup": (
                round(baseline_median / warm_median, 2) if warm_median else None
            ),
            "speedup_met": bool(warm_median and baseline_median / warm_median >= 2.0),
            "hit_rate_target": 0.9,
            "extraction_hit_rate": warm_extraction_hit_rate,
            "structure_hit_rate": warm_structure_hit_rate,
            "ledger_hit_rate": warm_ledger_hit_rate,
            "hit_rate_met": (
                warm_extraction_hit_rate >= 0.9
                and warm_structure_hit_rate >= 0.9
                and warm_ledger_hit_rate >= 0.9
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
