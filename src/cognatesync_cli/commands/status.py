"""``cognatesync status`` command."""

from __future__ import annotations

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.assets.glossary import load_glossary
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.config import load_config
from cognatesync_core.report.schemas import ExitCode, make_result


@click.command(name="status")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def status_cmd(as_json: bool) -> None:
    """Show project configuration and asset counts."""
    workspace = get_workspace()
    try:
        config = load_config(workspace)
        glossary = load_glossary(workspace)
        catalog = load_messages(workspace, config.source_lang)
    except (ValidationError, OSError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    summary = {
        "project_id": config.project_id,
        "name": config.name,
        "reference_stack": config.reference_stack,
        "languages": [config.source_lang, *config.target_langs],
        "terms": len(glossary.terms),
        "messages": len(catalog.messages),
    }
    payload = make_result(
        "status",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary=summary,
        data={"workspace": str(workspace.root)},
    )
    lines = [
        f"project: {config.name} ({config.project_id})",
        f"stack: {config.reference_stack}",
        f"languages: {', '.join(summary['languages'])}",
        f"terms: {len(glossary.terms)}",
        f"messages: {len(catalog.messages)}",
    ]
    emit(payload, as_json, "\n".join(lines))
