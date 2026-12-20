"""Run a batch of M3 cases: scaffold, install app files, pipeline, collect.

Usage:
  python experiments/m3_run.py --case-ids python-todo-lv1,node-todo-lv1
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from experiments.m3_case import collect, find_case, scaffold  # noqa: E402

GITIGNORE = """.venv/
__pycache__/
*.pyc
.pytest_cache/
.ruff_cache/
node_modules/
dist/
build/
"""


def run_cli(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "cognatesync_cli.main", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )


def run_case(
    case_id: str,
    apps_dir: Path,
    cases_root: Path,
    results_dir: Path,
    logs_dir: Path,
    endpoint: str,
    model: str,
    node_modules: Path | None,
) -> dict:
    case = find_case(REPO / "docs/m3/test_matrix.yaml", case_id)
    dest = Path(cases_root) / case_id
    log_dir = Path(logs_dir) / case_id
    log_dir.mkdir(parents=True, exist_ok=True)
    steps: list[dict] = []

    def log(name: str, proc: subprocess.CompletedProcess) -> subprocess.CompletedProcess:
        (log_dir / f"{name}.log").write_text(
            (proc.stdout or "") + "\n" + (proc.stderr or ""), encoding="utf-8"
        )
        steps.append({"step": name, "returncode": proc.returncode})
        return proc

    if dest.exists():
        shutil.rmtree(dest)
    scaffold(case_id, dest, endpoint=endpoint, model=model)

    app_src = Path(apps_dir) / case_id
    if not app_src.is_dir():
        raise FileNotFoundError(f"app files not found: {app_src}")
    for item in app_src.iterdir():
        target = dest / item.name
        if item.is_dir():
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(item, target, symlinks=True)
        else:
            shutil.copyfile(item, target)

    extra_path = dest / "extra_messages.yaml"
    if extra_path.is_file():
        data = yaml.safe_load(extra_path.read_text(encoding="utf-8")) or {}
        for key, text in (data.get("messages") or {}).items():
            log(
                f"add_message_{key}",
                run_cli(["glossary", "add-message", "--key", key, "--text", text], dest),
            )
        extra_path.unlink()

    catalog = yaml.safe_load(
        (dest / ".cognatesync" / "messages" / "en.yaml").read_text(encoding="utf-8")
    )
    locales_dir = dest / "locales"
    locales_dir.mkdir(exist_ok=True)
    (locales_dir / "en.json").write_text(
        json.dumps(
            {
                "messages": [
                    {"key": item["key"], "text": item["text"]}
                    for item in catalog.get("messages", [])
                ]
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if case["stack"] == "node-express" and node_modules is not None and node_modules.is_dir():
        target = dest / "node_modules"
        if not target.exists():
            shutil.copytree(node_modules, target, symlinks=True)

    (dest / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    subprocess.run(["git", "config", "user.email", "m3@example.com"], cwd=dest, check=False)
    subprocess.run(["git", "config", "user.name", "m3"], cwd=dest, check=False)
    subprocess.run(["git", "add", "-A"], cwd=dest, check=False)
    subprocess.run(["git", "commit", "-q", "-m", "L1 implementation"], cwd=dest, check=False)

    for name, args in (
        ("rules", ["rules"]),
        ("audit", ["audit", "--json"]),
        ("gate_precommit", ["gate", "--stage", "precommit"]),
        ("mirror", ["mirror", "--json"]),
        ("verify", ["verify", "--json"]),
        ("package", ["package", "--json"]),
    ):
        proc = log(name, run_cli(args, dest))
        if name == "rules" and proc.returncode != 0:
            break

    out = collect(case_id, dest, Path(results_dir))
    record = json.loads(out.read_text(encoding="utf-8"))
    return {
        "case_id": case_id,
        "steps": steps,
        "l1_valid": record["l1_valid"],
        "final_completion": record["final_completion"],
        "checks": record["checks"],
        "l1_audit": record["l1_audit"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-ids", required=True)
    parser.add_argument("--apps-dir", default=str(REPO / "m3_apps"))
    parser.add_argument(
        "--cases-root", default=str(Path.home() / "src" / "cognatesync-m3" / "cases")
    )
    parser.add_argument("--results-dir", default=str(REPO / "docs/m3/results"))
    parser.add_argument("--logs-dir", default=str(Path.home() / "src" / "cognatesync-m3" / "logs"))
    parser.add_argument("--endpoint", default="http://192.0.2.20:1234/v1")
    parser.add_argument("--model", default="plamo-3-translate-31b-MLX-4bit")
    parser.add_argument(
        "--node-modules",
        default=str(REPO / "tests/fixtures/sample_node/node_modules"),
    )
    args = parser.parse_args()
    case_ids = [item.strip() for item in args.case_ids.split(",") if item.strip()]
    node_modules = Path(args.node_modules) if args.node_modules else None
    for case_id in case_ids:
        try:
            result = run_case(
                case_id,
                Path(args.apps_dir),
                Path(args.cases_root),
                Path(args.results_dir),
                Path(args.logs_dir),
                args.endpoint,
                args.model,
                node_modules,
            )
        except Exception as exc:  # noqa: BLE001 - batch continues on failure
            result = {"case_id": case_id, "error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(result, ensure_ascii=False))
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
