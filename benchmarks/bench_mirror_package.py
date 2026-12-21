"""Benchmark PR-05 dependency exclusion and setup hooks on the Node fixture."""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.mirror import runner as mirror_runner
from cognatesync_core.package.runner import run_package
from cognatesync_core.translate.engine import TranslationResponse
from cognatesync_core.workspace import Workspace


class FakeEngine:
    def config_hash(self) -> str:
        return "fake-engine-config-hash"

    def translate(self, request):
        return TranslationResponse("訳 " + request.text, "stop", "fake-model")


def old_ignore_names_for(reference_stack: str):
    """Pre-PR-05 mirror ignore logic (node_modules kept for node-express)."""
    excluded = set(mirror_runner.MIRROR_IGNORE_NAMES)
    if reference_stack == "node-express":
        excluded.discard("node_modules")

    def ignore(directory: str, names: list[str]) -> set[str]:
        if "node_modules" in Path(directory).parts:
            return {
                name
                for name in names
                if name
                in {
                    ".git",
                    ".venv",
                    "venv",
                    "__pycache__",
                    ".pytest_cache",
                    ".ruff_cache",
                    ".mypy_cache",
                }
            }
        return {name for name in names if name in excluded or name.endswith(".egg-info")}

    return ignore


def tree_size(root: Path) -> int:
    total = 0
    for path in root.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        total += path.stat().st_size
    return total


def copy_tree(source: Path, destination: Path, ignore) -> tuple[float, int]:
    start = time.perf_counter()
    shutil.copytree(source, destination, ignore=ignore, symlinks=True)
    elapsed = time.perf_counter() - start
    return elapsed, tree_size(destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="node_fixture")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()
    if args.dataset != "node_fixture":
        parser.error("only --dataset node_fixture is supported in PR-05")

    repo_root = Path(__file__).resolve().parent.parent
    fixture = repo_root / "tests" / "fixtures" / "sample_node"
    if not (fixture / "node_modules").is_dir():
        payload = {
            "benchmark": "pr-05-mirror-package",
            "dataset": args.dataset,
            "skipped": True,
            "reason": "tests/fixtures/sample_node/node_modules is not installed",
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0
    if shutil.which("node") is None or shutil.which("tsc") is None:
        payload = {
            "benchmark": "pr-05-mirror-package",
            "dataset": args.dataset,
            "skipped": True,
            "reason": "node/tsc is not available on PATH",
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0

    with tempfile.TemporaryDirectory(prefix="cognatesync-package-") as temp:
        base = Path(temp)
        workspace_root = base / "sample_node"
        shutil.copytree(fixture, workspace_root, symlinks=True)
        node_modules_size = tree_size(workspace_root / "node_modules")

        old_time, old_size = copy_tree(
            workspace_root,
            base / "copy_old",
            old_ignore_names_for("node-express"),
        )
        new_time, new_size = copy_tree(
            workspace_root,
            base / "copy_new",
            mirror_runner._ignore_names_for("node-express"),
        )

        workspace = Workspace(workspace_root)
        mirror = base / "mirror"
        start = time.perf_counter()
        mirror_runner.run_mirror(
            workspace, "ja", out_path=mirror, engine=FakeEngine(), use_cache=False
        )
        mirror_seconds = time.perf_counter() - start
        mirror_size = tree_size(mirror)

        deploy = base / "deploy"
        start = time.perf_counter()
        package = run_package(
            workspace,
            "ja",
            mirror_path=mirror,
            out_path=deploy,
            use_cache=False,
        )
        package_seconds = time.perf_counter() - start
        deploy_size = tree_size(deploy)

    payload = {
        "benchmark": "pr-05-mirror-package",
        "dataset": args.dataset,
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "results": {
            "node_modules_bytes": node_modules_size,
            "old_copy": {
                "seconds": round(old_time, 3),
                "bytes": old_size,
            },
            "new_copy": {
                "seconds": round(new_time, 3),
                "bytes": new_size,
            },
            "mirror": {
                "seconds": round(mirror_seconds, 3),
                "bytes": mirror_size,
            },
            "package": {
                "seconds": round(package_seconds, 3),
                "bytes": deploy_size,
                "passed": package.deploy_report.passed,
            },
        },
        "acceptance": {
            "size_reduction": (
                round((old_size - new_size) / old_size, 4) if old_size else None
            ),
            "time_reduction": (
                round((old_time - new_time) / old_time, 4) if old_time else None
            ),
            "target": 0.5,
            "met": bool(old_size and (old_size - new_size) / old_size >= 0.5),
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
