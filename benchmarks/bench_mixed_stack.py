"""Benchmark PR-06 stack-independent JS/TS scanning and template selection."""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core.audit.runner import run_audit
from cognatesync_core.discovery import scan_source_files
from cognatesync_core.extract.template_select import template_engine_for
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.translate.engine import TranslationResponse
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace

FIXTURE_TRANSLATIONS = {
    "Equipment Inventory": "備品在庫管理",
    "Search inventory": "在庫を検索",
    "No equipment to display.": "表示する備品がありません。",
    "Delete {count} selected items?": "選択した{count}件の備品を削除します。よろしいですか？",
}


class FakeEngine:
    def config_hash(self) -> str:
        return "fake-engine-config-hash"

    def translate(self, request):
        text = FIXTURE_TRANSLATIONS.get(request.text, "訳 " + request.text)
        return TranslationResponse(text, "stop", "fake-model")


def rels(paths: list[Path], root: Path) -> list[str]:
    return [path.relative_to(root).as_posix() for path in paths]


def run_case(
    fixture: Path,
    destination: Path,
    *,
    add_files,
    expected_script: str,
    expected_template: str,
    reference_stack: str,
) -> dict:
    shutil.copytree(fixture, destination, symlinks=True)
    workspace = Workspace(destination)
    add_files(destination)
    started = time.perf_counter()
    audit = run_audit(workspace, use_cache=False)
    mirror = destination.parent / f"{destination.name}-mirror"
    mirror_result = run_mirror(
        workspace,
        "ja",
        out_path=mirror,
        engine=FakeEngine(),
        use_cache=False,
    )
    report = run_verify(
        workspace,
        "ja",
        mirror_path=mirror,
        suite="predeploy",
        use_cache=False,
    )
    elapsed = time.perf_counter() - started
    source_files = scan_source_files(workspace)
    scripts = rels(source_files.script, destination)
    templates = rels(source_files.template, destination)
    return {
        "seconds": round(elapsed, 3),
        "files_scanned": audit.files_scanned,
        "units": audit.unit_count,
        "violations": len(audit.violations),
        "unsupported": len(audit.unsupported),
        "script_files": scripts,
        "template_files": templates,
        "mirror_translated": mirror_result.translated,
        "verify_passed": report.passed,
        "verify_checks": [check.id for check in report.checks if check.passed],
        "reference_stack": reference_stack,
        "expected_script": expected_script in scripts,
        "expected_template": expected_template in templates,
        "expected_template_engine": template_engine_for(
            expected_template, reference_stack
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="mixed_stack")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()
    if args.dataset != "mixed_stack":
        parser.error("only --dataset mixed_stack is supported in PR-06")

    repo_root = Path(__file__).resolve().parent.parent
    fixtures = repo_root / "tests" / "fixtures"
    node_fixture = fixtures / "sample_node"
    node_available = (
        (node_fixture / "node_modules").is_dir()
        and shutil.which("node") is not None
        and shutil.which("tsc") is not None
    )

    with tempfile.TemporaryDirectory(prefix="cognatesync-mixed-") as temp:
        base = Path(temp)

        def add_python_flask_files(root: Path) -> None:
            (root / "app" / "mixed.ts").write_text(
                "const mixed = 1; // Mixed TypeScript comment\n",
                encoding="utf-8",
            )
            (root / "app" / "templates" / "mixed.njk").write_text(
                '{% block content %}<p>{{ t("inventory.title") }}</p>{% endblock %}\n',
                encoding="utf-8",
            )

        python_flask = run_case(
            fixtures / "sample_l1",
            base / "sample_l1",
            add_files=add_python_flask_files,
            expected_script="app/mixed.ts",
            expected_template="app/templates/mixed.njk",
            reference_stack="python-flask",
        )

        node_express: dict = {"skipped": True, "reason": "node/tsc/node_modules unavailable"}
        if node_available:
            def add_node_files(root: Path) -> None:
                (root / "src" / "templates" / "mixed.jinja").write_text(
                    '{% block content %}<p>{{ t("inventory.title") }}</p>{% endblock %}\n',
                    encoding="utf-8",
                )

            node_express = run_case(
                node_fixture,
                base / "sample_node",
                add_files=add_node_files,
                expected_script="src/app.ts",
                expected_template="src/templates/mixed.jinja",
                reference_stack="node-express",
            )

    acceptance = {
        "python_flask_typescript_scanned": python_flask["expected_script"],
        "python_flask_nunjucks_selected": python_flask["expected_template_engine"]
        == "nunjucks",
        "node_express_jinja2_selected": (
            node_express.get("expected_template_engine") == "jinja2"
            if not node_express.get("skipped")
            else None
        ),
        "python_flask_verify_passed": python_flask["verify_passed"],
        "node_express_verify_passed": (
            node_express.get("verify_passed")
            if not node_express.get("skipped")
            else None
        ),
    }
    payload = {
        "benchmark": "pr-06-mixed-stack",
        "dataset": args.dataset,
        "generated_at": datetime.now(UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "results": {
            "python_flask": python_flask,
            "node_express": node_express,
        },
        "acceptance": acceptance,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
