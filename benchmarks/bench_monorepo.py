"""Benchmark PR-15 monorepo package-level full vs incremental execution."""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import yaml

from cognatesync_core.assets.glossary import write_glossary
from cognatesync_core.audit.runner import run_audit
from cognatesync_core.config import load_config, write_config
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.models import Glossary, Term
from cognatesync_core.monorepo import (
    impacted_projects,
    load_projects_manifest,
    topological_order,
    workspace_for_project,
)
from cognatesync_core.translate.engine import TranslationResponse
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "sample_l1"
TRANSLATIONS = {
    "Equipment Inventory": "備品在庫管理",
    "Search inventory": "在庫を検索",
    "No equipment to display.": "表示する備品がありません。",
    "Delete {count} selected items?": "選択した{count}件の備品を削除します。よろしいですか？",
}
SHARED_TERM_ID = "term_01JQ8Z6K7M9N2P3Q4R5S6T7V8Z"


class FakeEngine:
    def __init__(self, latency_ms: int = 0) -> None:
        self.latency = latency_ms / 1000.0
        self.calls = 0

    def config_hash(self) -> str:
        return "benchmark-fake-engine"

    def translate(self, request):
        self.calls += 1
        if self.latency:
            time.sleep(self.latency)
        text = TRANSLATIONS.get(request.text, "訳 " + request.text)
        return TranslationResponse(text, "stop", "fake-model")


def build_monorepo(root: Path) -> None:
    packages = root / "packages"
    packages.mkdir(parents=True)
    for name in ("api", "web"):
        target = packages / name
        shutil.copytree(FIXTURE_DIR, target)
        workspace = Workspace(target)
        config = load_config(workspace)
        config.checks.v5_commands = ["true"]
        config.checks.v6_commands = ["true"]
        config.checks.setup_commands = []
        write_config(workspace, config)
    sample_config = yaml.safe_load(
        (FIXTURE_DIR / ".cognatesync" / "config.yaml").read_text(encoding="utf-8")
    )
    shared_workspace = Workspace(root)
    shared_workspace.cognatesync_dir.mkdir(parents=True, exist_ok=True)
    write_glossary(
        shared_workspace,
        Glossary(
            project_id=sample_config["project_id"],
            terms=[
                Term(
                    id=SHARED_TERM_ID,
                    source={"en": "Ledger"},
                    target={"ja": "台帳"},
                )
            ],
        ),
    )
    (root / ".cognatesync" / "projects.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "shared_glossary": ".cognatesync/glossary.yaml",
                "projects": [
                    {"name": "api", "path": "packages/api"},
                    {
                        "name": "web",
                        "path": "packages/web",
                        "depends_on": ["api"],
                    },
                ],
            },
            sort_keys=False,
            allow_unicode=True,
        ),
        encoding="utf-8",
    )


def run_packages(
    root: Path, manifest, project_names: list[str], engine: FakeEngine
) -> tuple[float, list[dict[str, object]], bool]:
    project_by_name = {project.name: project for project in manifest.projects}
    started = time.perf_counter()
    results: list[dict[str, object]] = []
    all_passed = True
    for name in project_names:
        package_started = time.perf_counter()
        workspace = workspace_for_project(root, manifest, project_by_name[name])
        audit = run_audit(workspace, use_cache=False)
        if audit.violations or audit.unsupported:
            all_passed = False
        mirror = run_mirror(
            workspace, "ja", engine=engine, use_cache=False
        )
        report = run_verify(
            workspace, "ja", suite="predeploy", use_cache=False
        )
        if not report.passed:
            all_passed = False
        results.append(
            {
                "name": name,
                "seconds": round(time.perf_counter() - package_started, 4),
                "audit_units": audit.unit_count,
                "translated": mirror.translated,
                "reused": mirror.reused,
                "verify_passed": report.passed,
            }
        )
    return time.perf_counter() - started, results, all_passed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latency-ms", type=int, default=2)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="cognatesync-monorepo-") as temp:
        root = Path(temp) / "monorepo"
        build_monorepo(root)
        manifest = load_projects_manifest(root)
        all_names = [project.name for project in topological_order(manifest)]

        full_engine = FakeEngine(args.latency_ms)
        full_seconds, full_results, full_passed = run_packages(
            root, manifest, all_names, full_engine
        )

        changed_file = Path("packages/web/app/routes.py")
        target = root / changed_file
        target.write_text(
            target.read_text(encoding="utf-8")
            + "\n# Incremental update for the web package.\n",
            encoding="utf-8",
        )
        changed_files = [changed_file.as_posix()]
        impacted = impacted_projects(manifest, changed_files)
        incremental_engine = FakeEngine(args.latency_ms)
        incremental_seconds, incremental_results, incremental_passed = (
            run_packages(root, manifest, impacted, incremental_engine)
        )

    reduction = (
        (full_seconds - incremental_seconds) / full_seconds if full_seconds else 0.0
    )
    payload = {
        "benchmark": "pr-15-monorepo",
        "dataset": "two-package-monorepo",
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "parameters": {
            "packages": all_names,
            "latency_ms": args.latency_ms,
            "changed_files": changed_files,
        },
        "results": {
            "full": {
                "seconds": round(full_seconds, 4),
                "packages_run": len(full_results),
                "all_passed": full_passed,
                "engine_calls": full_engine.calls,
                "per_package": full_results,
            },
            "incremental": {
                "seconds": round(incremental_seconds, 4),
                "packages_run": len(incremental_results),
                "all_passed": incremental_passed,
                "engine_calls": incremental_engine.calls,
                "impacted": impacted,
                "per_package": incremental_results,
            },
            "time_reduction": round(reduction, 4),
        },
        "acceptance": {
            "two_packages": len(all_names) == 2,
            "full_passed": full_passed and len(full_results) == 2,
            "incremental_selected_web_only": impacted == ["web"],
            "incremental_passed": incremental_passed
            and len(incremental_results) == 1,
            "incremental_faster": reduction > 0.0,
            "met": bool(
                len(all_names) == 2
                and full_passed
                and len(full_results) == 2
                and impacted == ["web"]
                and incremental_passed
                and len(incremental_results) == 1
                and reduction > 0.0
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
