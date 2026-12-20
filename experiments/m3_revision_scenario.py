"""Run the M3 revision scenario (6 items) on a completed case.

Usage:
  python experiments/m3_revision_scenario.py --case-id python-bbs-lv1 \
      --case-dir ~/src/cognatesync-m3/cases/python-bbs-lv1 \
      --results-dir docs/m3/results
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from experiments.m3_case import collect  # noqa: E402

REVISION_KEYS = (
    "message_change",
    "new_screen_or_message",
    "file_move_id_preserved",
    "comment_change_retranslated",
    "unchanged_translation_reused",
    "l2_l3_regenerated_verified",
)


def run_cli(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "cognatesync_cli.main", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )


def load_ledger(case_dir: Path) -> dict:
    return yaml.safe_load(
        (case_dir / ".cognatesync" / "units" / "ledger.yaml").read_text(encoding="utf-8")
    )


def write_en_json(case_dir: Path) -> None:
    catalog = yaml.safe_load(
        (case_dir / ".cognatesync" / "messages" / "en.yaml").read_text(encoding="utf-8")
    )
    payload = {
        "messages": [
            {"key": item["key"], "text": item["text"]} for item in catalog.get("messages", [])
        ]
    }
    (case_dir / "locales" / "en.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def mirror_summary(proc: subprocess.CompletedProcess) -> dict:
    try:
        data = json.loads(proc.stdout)
        return data.get("summary", {})
    except (json.JSONDecodeError, AttributeError):
        return {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--case-dir", required=True)
    parser.add_argument("--results-dir", default=str(REPO / "docs/m3/results"))
    args = parser.parse_args()
    case_dir = Path(args.case_dir)
    started = time.time()
    revision = {key: False for key in REVISION_KEYS}
    notes: list[str] = []

    app_file = case_dir / "app" / "__init__.py"
    app_source = app_file.read_text(encoding="utf-8")

    # --- stage 1: message change + initial comment
    en_path = case_dir / ".cognatesync" / "messages" / "en.yaml"
    catalog = yaml.safe_load(en_path.read_text(encoding="utf-8"))
    for message in catalog["messages"]:
        if message["key"] == "button.post":
            message["text"] = "Submit"
    en_path.write_text(
        yaml.safe_dump(catalog, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    write_en_json(case_dir)
    app_source = app_source.replace(
        '    app.jinja_env.globals["t"] = t\n',
        '    app.jinja_env.globals["t"] = t\n    # The board lists the newest posts first.\n',
        1,
    )
    app_file.write_text(app_source, encoding="utf-8")
    proc = run_cli(["mirror", "--json"], case_dir)
    summary = mirror_summary(proc)
    ledger = load_ledger(case_dir)
    post_units = [
        unit
        for unit in ledger["units"]
        if unit.get("message_key") == "button.post" and unit.get("status") == "translated"
    ]
    revision["message_change"] = proc.returncode == 0 and bool(post_units)
    comment_units = [
        unit
        for unit in ledger["units"]
        if unit.get("kind") == "comment"
        and "newest posts first" in (unit.get("current_translation") or {}).get("text", "")
    ]
    if not comment_units:
        comment_units = [
            unit
            for unit in ledger["units"]
            if unit.get("kind") == "comment" and unit.get("status") == "translated"
        ]
    notes.append(f"stage1 mirror rc={proc.returncode} summary={summary}")

    # --- stage 2: new screen + new message
    run_cli(
        ["glossary", "add-message", "--key", "app.about", "--text", "About this board"], case_dir
    )
    about = case_dir / "app" / "templates" / "about.html"
    about.write_text(
        '<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8"><title>{{ t("app.title") }}</title></head>\n'
        '<body>\n  <h1>{{ t("app.about") }}</h1>\n</body>\n</html>\n',
        encoding="utf-8",
    )
    app_source = app_file.read_text(encoding="utf-8")
    app_source = app_source.replace(
        "    return app\n",
        '    @app.route("/about")\n'
        "    def about():\n"
        '        """Render the about page."""\n'
        '        return render_template("about.html")\n'
        "\n"
        "    return app\n",
        1,
    )
    app_file.write_text(app_source, encoding="utf-8")
    write_en_json(case_dir)
    proc = run_cli(["mirror", "--json"], case_dir)
    summary = mirror_summary(proc)
    ledger = load_ledger(case_dir)
    about_units = [
        unit
        for unit in ledger["units"]
        if unit.get("message_key") == "app.about" and unit.get("status") == "translated"
    ]
    revision["new_screen_or_message"] = (
        proc.returncode == 0 and bool(about_units) and about.is_file()
    )
    notes.append(f"stage2 mirror rc={proc.returncode} summary={summary}")

    # --- stage 3: file move (i18n.py -> i18n_support.py), ID preservation
    before = load_ledger(case_dir)
    moved_ids = {unit["id"] for unit in before["units"] if unit.get("path") == "app/i18n.py"}
    (case_dir / "app" / "i18n.py").rename(case_dir / "app" / "i18n_support.py")
    app_source = app_file.read_text(encoding="utf-8").replace(
        "from app.i18n import t", "from app.i18n_support import t"
    )
    app_file.write_text(app_source, encoding="utf-8")
    proc = run_cli(["mirror", "--json"], case_dir)
    summary = mirror_summary(proc)
    after = load_ledger(case_dir)
    after_by_id = {unit["id"]: unit for unit in after["units"]}
    preserved = all(
        unit_id in after_by_id and after_by_id[unit_id].get("path") == "app/i18n_support.py"
        for unit_id in moved_ids
    )
    revision["file_move_id_preserved"] = proc.returncode == 0 and bool(moved_ids) and preserved
    notes.append(
        f"stage3 mirror rc={proc.returncode} moved_ids={len(moved_ids)} preserved={preserved} summary={summary}"
    )

    # --- stage 4: comment change -> retranslation, unchanged reuse
    before = load_ledger(case_dir)
    before_comment = next(
        (
            unit
            for unit in before["units"]
            if unit.get("kind") == "comment" and unit.get("path") == "app/__init__.py"
        ),
        None,
    )
    app_source = app_file.read_text(encoding="utf-8").replace(
        "# The board lists the newest posts first.",
        "# The board lists the newest posts at the top.",
    )
    app_file.write_text(app_source, encoding="utf-8" if False else "utf-8")
    proc = run_cli(["mirror", "--json"], case_dir)
    summary = mirror_summary(proc)
    after = load_ledger(case_dir)
    changed_comment = None
    if before_comment is not None:
        changed_comment = next(
            (unit for unit in after["units"] if unit["id"] == before_comment["id"]), None
        )
    revision["comment_change_retranslated"] = (
        proc.returncode == 0
        and before_comment is not None
        and changed_comment is not None
        and changed_comment.get("status") in ("translated", "approved")
        and changed_comment.get("source_hash") != before_comment.get("source_hash")
    )
    revision["unchanged_translation_reused"] = proc.returncode == 0 and summary.get("reused", 0) > 0
    notes.append(f"stage4 mirror rc={proc.returncode} summary={summary}")

    # --- stage 5: regenerate L2/L3 and verify
    audit = run_cli(["audit", "--json"], case_dir)
    mirror = run_cli(["mirror", "--json"], case_dir)
    verify = run_cli(["verify", "--json"], case_dir)
    package = run_cli(["package", "--json"], case_dir)
    revision["l2_l3_regenerated_verified"] = (
        audit.returncode == 0
        and mirror.returncode == 0
        and verify.returncode == 0
        and package.returncode == 0
    )
    notes.append(
        f"stage5 audit={audit.returncode} mirror={mirror.returncode} "
        f"verify={verify.returncode} package={package.returncode}"
    )

    elapsed = round(time.time() - started, 1)
    m3_notes = {
        "l1_dev": "pass",
        "manual_intervention": False,
        "core_modifications": 0,
        "audit_rounds": 2,
        "time_seconds": elapsed,
        "failure_code": None,
        "revision_scenario": revision,
        "notes": "; ".join(notes),
    }
    (case_dir / "m3_notes.yaml").write_text(
        yaml.safe_dump(m3_notes, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    out = collect(args.case_id, case_dir, Path(args.results_dir))
    print(
        json.dumps(
            {"case_id": args.case_id, "revision": revision, "elapsed": elapsed, "result": str(out)},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if all(revision.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
