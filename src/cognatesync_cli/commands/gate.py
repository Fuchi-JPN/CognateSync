"""``cognatesync gate`` command."""

from __future__ import annotations

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.gate.runner import run_gate
from cognatesync_core.report.schemas import ExitCode, make_result


@click.command(name="gate")
@click.option(
    "--stage",
    type=click.Choice(["precommit", "full"]),
    default="precommit",
    show_default=True,
)
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.option("--no-cache", "no_cache", is_flag=True, help="Disable the analysis cache.")
def gate_cmd(stage: str, as_json: bool, no_cache: bool) -> None:
    """Run the local verification gate."""
    workspace = get_workspace()
    try:
        outcome = run_gate(workspace, stage, use_cache=not no_cache)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    code = outcome.exit_code
    if code == ExitCode.SUCCESS:
        status = "ok"
    elif code == ExitCode.UNSUPPORTED:
        status = "unsupported"
    elif code == ExitCode.VERIFY_FAILED:
        status = "failed"
    else:
        status = "violation"
    payload = make_result(
        "gate",
        status=status,
        exit_code=int(code),
        summary=outcome.summary,
        violations=outcome.violations,
        unsupported=outcome.unsupported,
        data={
            "stage": stage,
            "checks": [check.model_dump(mode="json") for check in outcome.checks],
        },
    )
    lines = [f"gate ({stage}): {'PASS' if code == ExitCode.SUCCESS else 'FAIL'}"]
    if outcome.violations:
        lines.append(f"violations: {len(outcome.violations)}")
        for violation in outcome.violations:
            lines.append(f"{violation.code} {violation.file}:{violation.line} {violation.message}")
    if outcome.unsupported:
        lines.append(f"unsupported: {len(outcome.unsupported)}")
        for unsupported in outcome.unsupported:
            lines.append(
                f"{unsupported.kind} {unsupported.file}:{unsupported.line} {unsupported.message}"
            )
    for check in outcome.checks:
        lines.append(f"{check.id} {check.name}: {'PASS' if check.passed else 'FAIL'}")
        if not check.passed:
            for detail in check.details[:5]:
                lines.append(f"  {detail}")
    emit(payload, as_json, "\n".join(lines))
    raise SystemExit(int(code))
