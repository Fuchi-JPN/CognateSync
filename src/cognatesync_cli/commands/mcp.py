"""``cognatesync mcp`` command (agent-mode stdio server)."""

from __future__ import annotations

import click

from cognatesync_cli.commands.common import fail
from cognatesync_core.report.schemas import ExitCode


@click.command(name="mcp")
def mcp_cmd() -> None:
    """Run the MCP agent-mode server over stdio."""
    try:
        from cognatesync_mcp.main import run_server
    except ImportError as exc:  # pragma: no cover - dependency guard
        fail(f"mcp dependencies are not installed: {exc}", ExitCode.GENERAL_ERROR)
    run_server()
