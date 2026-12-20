"""``cognatesync audit`` command."""

from __future__ import annotations

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.audit.runner import exit_code_for, run_audit
from cognatesync_core.report.schemas import ExitCode, make_result


@click.command(name="audit")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.option("--fast", "fast", is_flag=True, help="Skip AGENTS.md freshness check.")
@click.option("--no-cache", "no_cache", is_flag=True, help="Disable the analysis cache.")
def audit_cmd(as_json: bool, fast: bool, no_cache: bool) -> None:
    """Audit the English source tree for localization rule violations."""
    workspace = get_workspace()
    try:
        result = run_audit(workspace, fast=fast, use_cache=not no_cache)
    except (ValidationError, OSError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    code = exit_code_for(result)
    if code == ExitCode.SUCCESS:
        status = "ok"
    elif code == ExitCode.UNSUPPORTED:
        status = "unsupported"
    else:
        status = "violation"
    payload = make_result(
        "audit",
        status=status,
        exit_code=int(code),
        summary=result.summary(),
        violations=result.violations,
        unsupported=result.unsupported,
    )
    skipped = (
        f", skipped: {len(result.skipped_files)}" if result.skipped_files else ""
    )
    lines = [
        f"files: {result.files_scanned}, units: {result.unit_count}, "
        f"violations: {len(result.violations)}, "
        f"unsupported: {len(result.unsupported)}{skipped}"
    ]
    for violation in result.violations:
        lines.append(f"{violation.code} {violation.file}:{violation.line} {violation.message}")
    for unsupported in result.unsupported:
        lines.append(
            f"{unsupported.kind} {unsupported.file}:{unsupported.line} {unsupported.message}"
        )
    emit(payload, as_json, "\n".join(lines))
    raise SystemExit(int(code))
