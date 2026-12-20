"""``cognatesync serve`` command."""

from __future__ import annotations

import os

import click

from cognatesync_cli.commands.common import fail, get_workspace
from cognatesync_core.report.schemas import ExitCode


@click.command(name="serve")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8000, type=int, show_default=True)
@click.option(
    "--token",
    default=None,
    help="Bearer token for /v1 (default: COGNATESYNC_SERVER_TOKEN env).",
)
def serve_cmd(host: str, port: int, token: str | None) -> None:
    """Start the local REST API server and web console."""
    workspace = get_workspace()
    try:
        import uvicorn

        from cognatesync_server.app import create_app
    except ImportError as exc:  # pragma: no cover - dependency guard
        fail(f"server dependencies are not installed: {exc}", ExitCode.GENERAL_ERROR)
    token = token or os.environ.get("COGNATESYNC_SERVER_TOKEN")
    app = create_app(workspace, token=token)
    click.echo(f"CognateSync server: http://{host}:{port}  workspace={workspace.root}")
    uvicorn.run(app, host=host, port=port, log_level="info")
