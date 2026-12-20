"""Run the realistic-complexity M3 trial: scaffold, pipeline, collect.

Usage:
  python experiments/realistic_run.py --case-ids realistic-othello,realistic-sudoku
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

from cognatesync_core.placeholders import extract_placeholders  # noqa: E402
from experiments.m3_case import collect, find_case, scaffold  # noqa: E402

GITIGNORE = """.venv/
__pycache__/
*.pyc
.pytest_cache/
.ruff_cache/
node_modules/
dist/
build/
*.db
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
    matrix_path: Path,
    apps_dir: Path,
    cases_root: Path,
    results_dir: Path,
    logs_dir: Path,
    endpoint: str,
    model: str,
    chrome: str,
) -> dict:
    case = find_case(matrix_path, case_id)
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
    scaffold(case_id, dest, matrix_path=matrix_path, endpoint=endpoint, model=model)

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
    shutil.copyfile(Path(apps_dir) / "_shared" / "i18n.py", dest / "app" / "i18n.py")

    extra_path = dest / "extra_messages.yaml"
    if extra_path.is_file():
        data = yaml.safe_load(extra_path.read_text(encoding="utf-8")) or {}
        for key, text in (data.get("messages") or {}).items():
            log(
                f"add_message_{key}",
                run_cli(
                    ["glossary", "add-message", "--key", key, "--text", str(text)],
                    dest,
                ),
            )
        extra_path.unlink()

    extra_ja_path = dest / "extra_ja.yaml"
    if extra_ja_path.is_file():
        ja_data = yaml.safe_load(extra_ja_path.read_text(encoding="utf-8")) or {}
        ja_messages = ja_data.get("messages") or {}
        if ja_messages:
            ja_catalog_path = dest / ".cognatesync" / "messages" / "ja.yaml"
            if ja_catalog_path.is_file():
                ja_catalog = yaml.safe_load(ja_catalog_path.read_text(encoding="utf-8"))
            else:
                en_catalog_data = yaml.safe_load(
                    (dest / ".cognatesync" / "messages" / "en.yaml").read_text(encoding="utf-8")
                )
                ja_catalog = {
                    "schema_version": 1,
                    "project_id": en_catalog_data.get("project_id"),
                    "language": "ja",
                    "messages": [],
                }
            entries = {item["key"]: item for item in ja_catalog.get("messages", [])}
            for key, text in ja_messages.items():
                text = str(text)
                if key in entries:
                    entries[key]["text"] = text
                    entries[key]["placeholders"] = extract_placeholders(text)
                    entries[key]["status"] = "approved"
                else:
                    ja_catalog.setdefault("messages", []).append(
                        {
                            "key": key,
                            "text": text,
                            "placeholders": extract_placeholders(text),
                            "status": "approved",
                        }
                    )
            ja_catalog_path.write_text(
                yaml.safe_dump(ja_catalog, sort_keys=False, allow_unicode=True),
                encoding="utf-8",
            )
        extra_ja_path.unlink()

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

    config_path = dest / ".cognatesync" / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    checks = config.setdefault("checks", {})
    checks["v5_commands"] = ["python -m pytest -q tests"]
    checks["v6_commands"] = ["python -m pytest -q tests"]
    port = int(case.get("port", 5091))
    checks["v6_browser"] = {
        "command": f"python -m flask --app app run --port {port}",
        "url": f"http://127.0.0.1:{port}/",
        "timeout_seconds": 40.0,
        "executable_path": chrome,
    }
    config["checks"] = checks
    config_path.write_text(
        yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )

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
    parser.add_argument("--matrix", default=str(REPO / "docs/m3/test_matrix_realistic.yaml"))
    parser.add_argument("--apps-dir", default=str(REPO / "realistic_apps"))
    parser.add_argument(
        "--cases-root",
        default=str(Path.home() / "src" / "cognatesync-m3-realistic" / "cases"),
    )
    parser.add_argument("--results-dir", default=str(REPO / "docs/m3/results_realistic"))
    parser.add_argument(
        "--logs-dir",
        default=str(Path.home() / "src" / "cognatesync-m3-realistic" / "logs"),
    )
    parser.add_argument("--endpoint", default="http://192.0.2.20:1234/v1")
    parser.add_argument("--model", default="plamo-3-translate-31b-MLX-4bit")
    parser.add_argument("--chrome", default="/usr/bin/google-chrome")
    args = parser.parse_args()
    case_ids = [item.strip() for item in args.case_ids.split(",") if item.strip()]
    for case_id in case_ids:
        try:
            result = run_case(
                case_id,
                Path(args.matrix),
                Path(args.apps_dir),
                Path(args.cases_root),
                Path(args.results_dir),
                Path(args.logs_dir),
                args.endpoint,
                args.model,
                args.chrome,
            )
        except Exception as exc:  # noqa: BLE001 - batch continues on failure
            result = {"case_id": case_id, "error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(result, ensure_ascii=False))
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
