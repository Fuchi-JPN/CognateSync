"""``cognatesync ledger`` commands."""

from __future__ import annotations

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.assets.ledger import migrate_ledger_file
from cognatesync_core.report.schemas import ExitCode, make_result


@click.group(name="ledger")
def ledger_group() -> None:
    """Inspect and migrate the translation ledger."""


@ledger_group.command("migrate")
@click.option(
    "--dry-run", "dry_run", is_flag=True, help="Report the migration without writing files."
)
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def migrate_cmd(dry_run: bool, as_json: bool) -> None:
    """Migrate a v1 ledger to the per-language v2 schema."""
    workspace = get_workspace()
    try:
        summary = migrate_ledger_file(workspace, dry_run=dry_run)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    payload = make_result(
        "ledger.migrate",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary=summary,
    )
    if not summary["migrated"]:
        message = f"ledger is already schema v{summary['schema_version']}"
    elif dry_run:
        message = (
            f"ledger would be migrated to schema v{summary['schema_version']} "
            f"({summary['units']} units, {summary['translations']} translations)"
        )
    else:
        message = (
            f"ledger migrated to schema v{summary['schema_version']} "
            f"({summary['units']} units, {summary['translations']} translations); "
            f"backup: {summary['backup']}"
        )
    emit(payload, as_json, message)
