"""M3 statistics for the 30-case trial.

Usage:
  python experiments/m3_stats.py --results docs/m3/results \
      --matrix docs/m3/test_matrix.yaml

Computes the M3 acceptance metrics against the M0 thresholds and exits 0 only
when every threshold is met and all 30 cases have results.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

THRESHOLDS = {
    "final_completion_rate": 0.80,
    "pipeline_success_rate": 0.90,
    "false_pass": 0,
    "core_modifications": 0,
}

REVISION_KEYS = (
    "message_change",
    "new_screen_or_message",
    "file_move_id_preserved",
    "comment_change_retranslated",
    "unchanged_translation_reused",
    "l2_l3_regenerated_verified",
)


def load_matrix(path: Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("matrix must be a mapping")
    cases = data.get("cases", [])
    if not isinstance(cases, list):
        raise ValueError("matrix cases must be a list")
    return cases


def load_results(results_dir: Path) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for path in sorted(Path(results_dir).glob("*.json")):
        if path.name == "stats.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("case_id"):
            records[data["case_id"]] = data
        elif isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and item.get("case_id"):
                    records[item["case_id"]] = item
    return records


def _all_checks_pass(record: dict[str, Any]) -> bool:
    checks = record.get("checks") or {}
    return all(bool(checks.get(f"V{index}")) for index in range(1, 9))


def compute_stats(
    matrix: list[dict[str, Any]], records: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    matrix_ids = [case["id"] for case in matrix]
    missing = [case_id for case_id in matrix_ids if case_id not in records]
    extra = sorted(set(records) - set(matrix_ids))
    results = [records[case_id] for case_id in matrix_ids if case_id in records]
    total = len(matrix_ids)
    final_completion = sum(1 for record in results if record.get("final_completion"))
    valid_l1 = sum(1 for record in results if record.get("l1_valid"))
    pipeline_success = sum(
        1 for record in results if record.get("l1_valid") and record.get("final_completion")
    )
    false_pass = sum(
        1
        for record in results
        if record.get("false_pass") or (record.get("l3_reported") and not _all_checks_pass(record))
    )
    core_modifications = sum(int(record.get("core_modifications") or 0) for record in results)
    python_success = sum(
        1
        for record in results
        if record.get("stack") == "python-flask" and record.get("final_completion")
    )
    node_success = sum(
        1
        for record in results
        if record.get("stack") == "node-express" and record.get("final_completion")
    )
    manual_intervention = sum(1 for record in results if record.get("manual_intervention"))
    revision_complete = sum(
        1
        for record in results
        if isinstance(record.get("revision_scenario"), dict)
        and all(record["revision_scenario"].get(key) for key in REVISION_KEYS)
    )
    failure_codes = Counter(record.get("failure_code") or "none" for record in results)
    audit_rounds = [
        float(record["audit_rounds"])
        for record in results
        if isinstance(record.get("audit_rounds"), (int, float))
    ]
    times = [
        float(record["time_seconds"])
        for record in results
        if isinstance(record.get("time_seconds"), (int, float))
    ]
    final_completion_rate = round(final_completion / total, 4) if total else 0.0
    pipeline_success_rate = round(pipeline_success / valid_l1, 4) if valid_l1 else 0.0
    complete = len(missing) == 0 and total > 0
    checks = {
        "results_complete": complete,
        "final_completion_rate": final_completion_rate >= THRESHOLDS["final_completion_rate"],
        "pipeline_success_rate": pipeline_success_rate >= THRESHOLDS["pipeline_success_rate"],
        "no_false_pass": false_pass <= THRESHOLDS["false_pass"],
        "no_core_modifications": core_modifications <= THRESHOLDS["core_modifications"],
        "python_success": python_success >= 1,
        "node_success": node_success >= 1,
        "revision_scenario": revision_complete >= 1,
    }
    return {
        "total_cases": total,
        "results_count": len(results),
        "complete": complete,
        "missing": missing,
        "extra": extra,
        "final_completion": final_completion,
        "final_completion_rate": final_completion_rate,
        "valid_l1": valid_l1,
        "pipeline_success": pipeline_success,
        "pipeline_success_rate": pipeline_success_rate,
        "false_pass": false_pass,
        "core_modifications": core_modifications,
        "python_success": python_success,
        "node_success": node_success,
        "manual_intervention": manual_intervention,
        "manual_intervention_rate": round(manual_intervention / total, 4) if total else 0.0,
        "revision_scenarios_complete": revision_complete,
        "failure_codes": dict(sorted(failure_codes.items())),
        "audit_rounds_avg": round(sum(audit_rounds) / len(audit_rounds), 2)
        if audit_rounds
        else None,
        "time_seconds_avg": round(sum(times) / len(times), 1) if times else None,
        "thresholds": THRESHOLDS,
        "checks": checks,
        "passed": all(checks.values()),
    }


def render_markdown(stats: dict[str, Any]) -> str:
    lines = [
        "# M3 試験結果サマリー",
        "",
        f"- 結果件数: {stats['results_count']} / {stats['total_cases']} (complete={stats['complete']})",
        f"- 最終完了率: {stats['final_completion_rate']:.2%} ({stats['final_completion']}/{stats['total_cases']}) 基準 {THRESHOLDS['final_completion_rate']:.0%}",
        f"- 翻訳パイプライン成功率: {stats['pipeline_success_rate']:.2%} ({stats['pipeline_success']}/{stats['valid_l1']} 有効L1) 基準 {THRESHOLDS['pipeline_success_rate']:.0%}",
        f"- 不合格L3の合格誤報: {stats['false_pass']}",
        f"- 個別アプリ専用の本体修正: {stats['core_modifications']}",
        f"- 成功例: Python={stats['python_success']} / Node.js={stats['node_success']}",
        f"- 修正シナリオ6項目完了ケース: {stats['revision_scenarios_complete']}",
        f"- 人手介入なし完了率: {(1 - stats['manual_intervention_rate']):.2%} (人手介入 {stats['manual_intervention']} 件)",
        f"- 失敗コード分布: {stats['failure_codes']}",
        f"- 監査ラウンド平均: {stats['audit_rounds_avg']}",
        f"- 所要時間平均(秒): {stats['time_seconds_avg']}",
        f"- **判定: {'PASS' if stats['passed'] else 'FAIL'}**",
        "",
        "## チェック",
        "",
    ]
    for name, ok in stats["checks"].items():
        lines.append(f"- {name}: {'OK' if ok else 'NG'}")
    if stats["missing"]:
        lines += ["", "## 欠落ケース", ""] + [f"- {case_id}" for case_id in stats["missing"]]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="docs/m3/results")
    parser.add_argument("--matrix", default="docs/m3/test_matrix.yaml")
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--markdown-out", default=None)
    args = parser.parse_args()

    matrix = load_matrix(Path(args.matrix))
    records = load_results(Path(args.results))
    stats = compute_stats(matrix, records)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    if args.markdown_out:
        Path(args.markdown_out).write_text(render_markdown(stats), encoding="utf-8")
    return 0 if stats["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
