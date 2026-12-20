"""``cognatesync verify`` command."""

from __future__ import annotations

from pathlib import Path

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.config import load_config
from cognatesync_core.report.schemas import ExitCode, make_result
from cognatesync_core.report.store import save_report
from cognatesync_core.verify.runner import run_verify


@click.command(name="verify")
@click.option(
    "--lang",
    "language",
    default=None,
    help="Target language (default: first target language).",
)
@click.option("--mirror", "mirror", type=click.Path(), default=None, help="L2 mirror directory.")
@click.option(
    "--suite",
    type=click.Choice(["predeploy", "deploy", "all"]),
    default="predeploy",
    show_default=True,
)
@click.option("--deploy", "deploy", type=click.Path(), default=None, help="L3 deploy directory.")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.option("--no-cache", "no_cache", is_flag=True, help="Disable the analysis cache.")
def verify_cmd(
    language: str | None,
    mirror: str | None,
    suite: str,
    deploy: str | None,
    as_json: bool,
    no_cache: bool,
) -> None:
    """Run verification checks (predeploy: V0-V6, deploy: V7-V8)."""
    workspace = get_workspace()
    try:
        config = load_config(workspace)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    language = language or (config.target_langs[0] if config.target_langs else "ja")
    reports = []
    try:
        if suite in ("predeploy", "all"):
            report = run_verify(
                workspace,
                language,
                mirror_path=Path(mirror) if mirror else None,
                suite="predeploy",
                use_cache=not no_cache,
            )
            save_report(
                workspace,
                f"verify-{language}-predeploy.json",
                report.model_dump(mode="json"),
            )
            reports.append(report)
        if suite in ("deploy", "all"):
            report = run_verify(
                workspace,
                language,
                suite="deploy",
                deploy_path=Path(deploy) if deploy else None,
                use_cache=not no_cache,
            )
            save_report(
                workspace,
                f"verify-{language}-deploy.json",
                report.model_dump(mode="json"),
            )
            reports.append(report)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    passed = all(report.passed for report in reports)
    checks = [check for report in reports for check in report.checks]
    code = ExitCode.SUCCESS if passed else ExitCode.VERIFY_FAILED
    payload = make_result(
        "verify",
        status="ok" if passed else "failed",
        exit_code=int(code),
        summary={
            "passed": passed,
            "checks": len(checks),
            "failed": sum(1 for check in checks if not check.passed),
        },
        data={"reports": [report.model_dump(mode="json") for report in reports]},
    )
    lines = [f"verify ({suite}, {language}): {'PASS' if passed else 'FAIL'}"]
    for check in checks:
        lines.append(f"{check.id} {check.name}: {'PASS' if check.passed else 'FAIL'}")
        if not check.passed:
            for detail in check.details[:5]:
                lines.append(f"  {detail}")
    emit(payload, as_json, "\n".join(lines))
    raise SystemExit(int(code))
