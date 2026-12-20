"""Tests for the M3 statistics script and pre-registered test set."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from experiments.m3_stats import (
    REVISION_KEYS,
    compute_stats,
    load_matrix,
    render_markdown,
)

REPO = Path(__file__).resolve().parents[2]
MATRIX = REPO / "docs/m3/test_matrix.yaml"


def _records(matrix, final_ids, l1_valid_ids=None, **overrides):
    l1_valid_ids = set(l1_valid_ids if l1_valid_ids is not None else [c["id"] for c in matrix])
    records = {}
    for case in matrix:
        case_id = case["id"]
        final = case_id in final_ids
        record = {
            "case_id": case_id,
            "stack": case["stack"],
            "l1_valid": case_id in l1_valid_ids,
            "l3_reported": final,
            "checks": {f"V{index}": final for index in range(9)},
            "final_completion": final,
            "false_pass": False,
            "core_modifications": 0,
            "manual_intervention": False,
            "failure_code": None,
            "audit_rounds": 1,
            "time_seconds": 10,
            "revision_scenario": {key: final for key in REVISION_KEYS},
        }
        record.update(overrides.get(case_id, {}))
        records[case_id] = record
    return records


def test_preregistered_matrix_and_specs() -> None:
    matrix = load_matrix(MATRIX)
    assert len(matrix) == 30
    assert sum(1 for case in matrix if case["stack"] == "python-flask") == 15
    assert sum(1 for case in matrix if case["stack"] == "node-express") == 15
    assert {case["topic"] for case in matrix} == {"todo", "bbs", "inventory", "weather", "memo"}
    assert {case["level"] for case in matrix} == {"lv1", "lv2", "lv3"}
    specs = {case["spec"] for case in matrix}
    assert len(specs) == 15
    for spec in specs:
        path = REPO / spec
        assert path.is_file(), spec
        text = path.read_text(encoding="utf-8")
        assert "## スコープ" in text
        assert "## 受入条件" in text
    procedure = (REPO / "docs/m3/procedure.md").read_text(encoding="utf-8")
    assert "30 件" in procedure
    assert "80%" in procedure and "90%" in procedure


def test_all_cases_pass() -> None:
    matrix = load_matrix(MATRIX)
    ids = {case["id"] for case in matrix}
    stats = compute_stats(matrix, _records(matrix, ids))
    assert stats["passed"] is True
    assert stats["final_completion_rate"] == 1.0
    assert stats["pipeline_success_rate"] == 1.0
    assert stats["complete"] is True


def test_final_completion_boundary_80_percent() -> None:
    matrix = load_matrix(MATRIX)
    ids = [case["id"] for case in matrix]
    final_ids = set(ids[:24])
    records = _records(matrix, final_ids, l1_valid_ids=final_ids)
    stats = compute_stats(matrix, records)
    assert stats["final_completion_rate"] == 0.8
    assert stats["pipeline_success_rate"] == 1.0
    assert stats["passed"] is True

    records = _records(matrix, set(ids[:23]), l1_valid_ids=set(ids[:23]))
    stats = compute_stats(matrix, records)
    assert stats["final_completion_rate"] < 0.8
    assert stats["passed"] is False


def test_pipeline_success_threshold() -> None:
    matrix = load_matrix(MATRIX)
    ids = [case["id"] for case in matrix]
    valid = set(ids[:27])
    records = _records(matrix, set(ids[:24]), l1_valid_ids=valid)
    stats = compute_stats(matrix, records)
    assert stats["valid_l1"] == 27
    assert stats["pipeline_success_rate"] == round(24 / 27, 4)
    assert stats["passed"] is False

    records = _records(matrix, set(ids[:25]), l1_valid_ids=valid)
    stats = compute_stats(matrix, records)
    assert stats["pipeline_success_rate"] == round(25 / 27, 4)
    assert stats["passed"] is True


def test_false_pass_detected() -> None:
    matrix = load_matrix(MATRIX)
    ids = {case["id"] for case in matrix}
    first = matrix[0]["id"]
    records = _records(
        matrix,
        ids,
        **{first: {"checks": {**{f"V{i}": True for i in range(9)}, "V4": False}}},
    )
    stats = compute_stats(matrix, records)
    assert stats["false_pass"] == 1
    assert stats["passed"] is False


def test_missing_results_fail() -> None:
    matrix = load_matrix(MATRIX)
    ids = {case["id"] for case in matrix}
    records = _records(matrix, ids)
    records.pop(matrix[0]["id"])
    stats = compute_stats(matrix, records)
    assert stats["complete"] is False
    assert matrix[0]["id"] in stats["missing"]
    assert stats["passed"] is False


def test_revision_scenario_required() -> None:
    matrix = load_matrix(MATRIX)
    ids = {case["id"] for case in matrix}
    records = _records(
        matrix,
        ids,
        **{case["id"]: {"revision_scenario": None} for case in matrix},
    )
    stats = compute_stats(matrix, records)
    assert stats["revision_scenarios_complete"] == 0
    assert stats["passed"] is False


def test_core_modifications_fail() -> None:
    matrix = load_matrix(MATRIX)
    ids = {case["id"] for case in matrix}
    first = matrix[0]["id"]
    records = _records(matrix, ids, **{first: {"core_modifications": 1}})
    stats = compute_stats(matrix, records)
    assert stats["core_modifications"] == 1
    assert stats["passed"] is False


def test_markdown_render() -> None:
    matrix = load_matrix(MATRIX)
    ids = {case["id"] for case in matrix}
    stats = compute_stats(matrix, _records(matrix, ids))
    markdown = render_markdown(stats)
    assert "M3 試験結果サマリー" in markdown
    assert "判定: PASS" in markdown


def test_cli_exit_codes(tmp_path: Path) -> None:
    matrix = load_matrix(MATRIX)
    ids = {case["id"] for case in matrix}
    results = tmp_path / "results"
    results.mkdir()
    for case_id, record in _records(matrix, ids).items():
        (results / f"{case_id}.json").write_text(
            json.dumps(record, ensure_ascii=False), encoding="utf-8"
        )
    command = [
        sys.executable,
        str(REPO / "experiments/m3_stats.py"),
        "--results",
        str(results),
        "--matrix",
        str(MATRIX),
    ]
    proc = subprocess.run(command, capture_output=True, text=True, cwd=str(REPO))
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["passed"] is True

    (results / f"{matrix[0]['id']}.json").unlink()
    proc = subprocess.run(command, capture_output=True, text=True, cwd=str(REPO))
    assert proc.returncode == 1
    assert json.loads(proc.stdout)["passed"] is False
