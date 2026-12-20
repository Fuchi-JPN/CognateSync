"""``cognatesync rules`` command."""

from __future__ import annotations

from pathlib import Path

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.report.schemas import ExitCode, make_result
from cognatesync_core.rules.agents_md import (
    check_agents_md,
    render_block,
    write_agents_md,
)


@click.command(name="rules")
@click.option(
    "--out", "out", type=click.Path(), default=None, help="Output file (default: AGENTS.md)."
)
@click.option("--stdout", "to_stdout", is_flag=True, help="Print the generated block to stdout.")
@click.option(
    "--check", "check", is_flag=True, help="Check that the generated block is up to date."
)
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def rules_cmd(out: str | None, to_stdout: bool, check: bool, as_json: bool) -> None:
    """Generate the AGENTS.md localization-rules block."""
    workspace = get_workspace()
    try:
        if to_stdout:
            click.echo(render_block(workspace), nl=False)
            return
        path = Path(out) if out else workspace.agents_md_path
        if check:
            ok, detail = check_agents_md(workspace, path)
            code = ExitCode.SUCCESS if ok else ExitCode.GENERAL_ERROR
            payload = make_result(
                "rules",
                status="ok" if ok else "error",
                exit_code=int(code),
                summary={"up_to_date": ok, "path": str(path)},
                data={"detail": detail},
            )
            emit(payload, as_json, detail)
            raise SystemExit(int(code))
        written = write_agents_md(workspace, path)
        payload = make_result(
            "rules",
            status="ok",
            exit_code=int(ExitCode.SUCCESS),
            summary={"written": str(written)},
        )
        emit(payload, as_json, f"wrote {written}")
    except (ValidationError, OSError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
