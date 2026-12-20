"""Tests for the M3 case scaffold/collect helpers."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from experiments.m3_case import collect, scaffold

REVISION_KEYS = (
    "message_change",
    "new_screen_or_message",
    "file_move_id_preserved",
    "comment_change_retranslated",
    "unchanged_translation_reused",
    "l2_l3_regenerated_verified",
)


def test_scaffold(tmp_path: Path) -> None:
    dest = tmp_path / "case"
    scaffold("python-todo-lv1", dest, run_spec=False)
    assert (dest / ".cognatesync" / "config.yaml").is_file()
    assert (dest / "docs" / "spec_ja.md").is_file()
    meta = yaml.safe_load((dest / "m3_case.yaml").read_text(encoding="utf-8"))
    assert meta["case_id"] == "python-todo-lv1"
    assert meta["stack"] == "python-flask"
    config = yaml.safe_load((dest / ".cognatesync" / "config.yaml").read_text(encoding="utf-8"))
    assert config["reference_stack"] == "python-flask"


def test_collect(sample_workspace: Path) -> None:
    case_dir = sample_workspace
    (case_dir / "m3_case.yaml").write_text(
        yaml.safe_dump(
            {
                "case_id": "python-todo-lv1",
                "stack": "python-flask",
                "topic": "todo",
                "level": "lv1",
                "spec": "docs/m3/specs/todo-lv1.md",
            }
        ),
        encoding="utf-8",
    )
    (case_dir / "m3_notes.yaml").write_text(
        yaml.safe_dump(
            {
                "l1_dev": "pass",
                "manual_intervention": False,
                "core_modifications": 0,
                "audit_rounds": 2,
                "time_seconds": 120,
                "failure_code": None,
                "revision_scenario": {key: True for key in REVISION_KEYS},
            }
        ),
        encoding="utf-8",
    )
    reports = case_dir / ".cognatesync" / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    pre_checks = [
        {"id": f"V{index}", "name": f"V{index}", "passed": True, "details": []}
        for index in range(7)
    ]
    post_checks = [
        {"id": "V7", "name": "V7", "passed": True, "details": []},
        {"id": "V8", "name": "V8", "passed": True, "details": []},
    ]
    (reports / "verify-ja-predeploy.json").write_text(
        json.dumps({"checks": pre_checks}), encoding="utf-8"
    )
    (reports / "verify-ja-deploy.json").write_text(
        json.dumps({"checks": post_checks}), encoding="utf-8"
    )
    (reports / "package-ja.json").write_text(
        json.dumps({"manifest": {"manifest_id": "man_test"}}), encoding="utf-8"
    )
    (case_dir / ".cognatesync" / "manifest.json").write_text(
        json.dumps({"manifest_id": "man_test"}), encoding="utf-8"
    )
    out = collect("python-todo-lv1", case_dir, case_dir / "results")
    record = json.loads(out.read_text(encoding="utf-8"))
    assert record["l1_valid"] is True
    assert record["l3_reported"] is True
    assert all(record["checks"].values())
    assert record["final_completion"] is True
    assert record["pipeline_success"] is True
    assert record["false_pass"] is False
    assert record["audit_rounds"] == 2
    assert all(record["revision_scenario"].values())
