"""M3 case scaffolding and result collection helpers.

Usage:
  python experiments/m3_case.py scaffold --case-id python-todo-lv1 --dest <dir>
  python experiments/m3_case.py collect --case-id python-todo-lv1 \
      --case-dir <dir> --results-dir docs/m3/results
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_matrix(path: Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return list(data.get("cases", []))


def find_case(matrix_path: Path, case_id: str) -> dict[str, Any]:
    for case in load_matrix(matrix_path):
        if case.get("id") == case_id:
            return case
    raise SystemExit(f"unknown case id: {case_id}")


def run_cli(args: list[str], cwd: Path) -> None:
    subprocess.run(
        [sys.executable, "-m", "cognatesync_cli.main", *args],
        cwd=str(cwd),
        check=True,
    )


def scaffold(
    case_id: str,
    dest: Path,
    matrix_path: Path = REPO_ROOT / "docs/m3/test_matrix.yaml",
    run_spec: bool = True,
    endpoint: str | None = None,
    model: str | None = None,
    api_key_env: str = "PLAMO_API_KEY",
    mode: str = "plamo_chat_template",
) -> Path:
    case = find_case(matrix_path, case_id)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    if not (dest / ".git").exists():
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(dest), check=False)
    (dest / "docs").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REPO_ROOT / case["spec"], dest / "docs" / "spec_ja.md")
    (dest / "m3_case.yaml").write_text(
        yaml.safe_dump(
            {
                "case_id": case_id,
                "stack": case["stack"],
                "topic": case["topic"],
                "level": case["level"],
                "spec": case["spec"],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    if not (dest / ".cognatesync" / "config.yaml").is_file():
        run_cli(["init", "--stack", case["stack"]], dest)
    config_path = dest / ".cognatesync" / "config.yaml"
    if config_path.is_file():
        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        translation = data.setdefault("translation", {})
        if endpoint:
            translation["endpoint"] = endpoint
        if model:
            translation["model"] = model
        translation["api_key_env"] = api_key_env
        params = translation.get("params") or {}
        params["mode"] = mode
        params.setdefault("temperature", 0)
        params.setdefault("max_tokens", 1024)
        if mode == "plamo_chat_template":
            params.setdefault("stop", ["<|plamo:tag|>", "<|plamo:bos|>"])
        translation["params"] = params
        data["translation"] = translation
        checks = data.setdefault("checks", {})
        if case["stack"] == "node-express":
            checks["v5_commands"] = ["tsc -p tsconfig.json && node --test dist/tests/*.test.js"]
            checks["v6_commands"] = ["tsc -p tsconfig.json && node --test dist/tests/gui.test.js"]
        else:
            checks["v5_commands"] = ["python -m pytest -q tests"]
            checks["v6_commands"] = ["python -m pytest -q tests/test_gui.py"]
        config_path.write_text(
            yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )
    if run_spec:
        run_cli(["spec", "--input", "docs/spec_ja.md"], dest)
    return dest


def _load_report(reports_dir: Path, name: str) -> dict[str, Any] | None:
    path = reports_dir / name
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def collect(
    case_id: str,
    case_dir: Path,
    results_dir: Path,
) -> Path:
    from cognatesync_core.audit.runner import run_audit
    from cognatesync_core.config import load_config
    from cognatesync_core.workspace import Workspace

    case_dir = Path(case_dir)
    workspace = Workspace(case_dir)
    config = load_config(workspace)
    language = config.target_langs[0] if config.target_langs else "ja"
    reports_dir = workspace.reports_dir

    checks = {f"V{index}": False for index in range(9)}
    for name in (f"verify-{language}-predeploy.json", f"verify-{language}-deploy.json"):
        report = _load_report(reports_dir, name)
        if report:
            for check in report.get("checks", []):
                checks[check["id"]] = bool(check.get("passed"))
    package = _load_report(reports_dir, f"package-{language}.json")
    manifest: dict[str, Any] = {}
    if workspace.manifest_path.is_file():
        try:
            manifest = json.loads(workspace.manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {}
    l3_reported = package is not None and workspace.manifest_path.is_file()

    audit = run_audit(workspace, fast=True)
    l1_valid = not audit.violations and not audit.unsupported
    all_v1_v8 = all(checks[f"V{index}"] for index in range(1, 9))
    final_completion = l3_reported and all_v1_v8
    pipeline_success = l1_valid and final_completion
    false_pass = l3_reported and not all_v1_v8

    notes: dict[str, Any] = {}
    notes_path = case_dir / "m3_notes.yaml"
    if notes_path.is_file():
        notes = yaml.safe_load(notes_path.read_text(encoding="utf-8")) or {}
    meta: dict[str, Any] = {}
    meta_path = case_dir / "m3_case.yaml"
    if meta_path.is_file():
        meta = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}

    record: dict[str, Any] = {
        "case_id": case_id,
        "stack": meta.get("stack", config.reference_stack),
        "topic": meta.get("topic", ""),
        "level": meta.get("level", ""),
        "spec": meta.get("spec", ""),
        "l1_dev": notes.get("l1_dev", "pass" if l1_valid else "fail"),
        "l1_valid": l1_valid,
        "l1_audit": {
            "violations": len(audit.violations),
            "unsupported": len(audit.unsupported),
        },
        "l3_reported": l3_reported,
        "checks": checks,
        "final_completion": final_completion,
        "pipeline_success": pipeline_success,
        "false_pass": false_pass,
        "manual_intervention": bool(notes.get("manual_intervention", False)),
        "manual_intervention_note": notes.get("manual_intervention_note", ""),
        "core_modifications": int(notes.get("core_modifications", 0)),
        "audit_rounds": notes.get("audit_rounds"),
        "failure_code": notes.get("failure_code"),
        "time_seconds": notes.get("time_seconds"),
        "manifest_id": manifest.get("manifest_id"),
        "notes": notes.get("notes", ""),
        "revision_scenario": notes.get("revision_scenario"),
        "cognatesync_commit": notes.get("cognatesync_commit", ""),
        "engine": notes.get(
            "engine",
            {"model": config.translation.model, "endpoint": config.translation.endpoint},
        ),
        "started_at": notes.get("started_at"),
        "finished_at": notes.get("finished_at") or datetime.now(UTC).isoformat(),
    }
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    out = results_dir / f"{case_id}.json"
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    scaffold_parser = sub.add_parser("scaffold")
    scaffold_parser.add_argument("--case-id", required=True)
    scaffold_parser.add_argument("--dest", required=True)
    scaffold_parser.add_argument("--matrix", default=str(REPO_ROOT / "docs/m3/test_matrix.yaml"))
    scaffold_parser.add_argument("--skip-spec", action="store_true")
    scaffold_parser.add_argument("--endpoint", default=None)
    scaffold_parser.add_argument("--model", default=None)
    scaffold_parser.add_argument("--api-key-env", default="PLAMO_API_KEY")
    scaffold_parser.add_argument("--mode", default="plamo_chat_template")
    collect_parser = sub.add_parser("collect")
    collect_parser.add_argument("--case-id", required=True)
    collect_parser.add_argument("--case-dir", required=True)
    collect_parser.add_argument("--results-dir", default="docs/m3/results")
    args = parser.parse_args()
    if args.command == "scaffold":
        dest = scaffold(
            args.case_id,
            Path(args.dest),
            Path(args.matrix),
            run_spec=not args.skip_spec,
            endpoint=args.endpoint,
            model=args.model,
            api_key_env=args.api_key_env,
            mode=args.mode,
        )
        print(f"scaffolded {args.case_id} at {dest}")
    else:
        out = collect(args.case_id, Path(args.case_dir), Path(args.results_dir))
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
