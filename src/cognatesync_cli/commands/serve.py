"""``cognatesync serve`` command."""

from __future__ import annotations

import os
from pathlib import Path

import click

from cognatesync_cli.commands.common import fail, get_workspace
from cognatesync_core.report.schemas import ExitCode
from cognatesync_core.workspace import Workspace


@click.command(name="serve")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8000, type=int, show_default=True)
@click.option(
    "--token",
    default=None,
    help="Admin Bearer token (default: COGNATESYNC_SERVER_TOKEN env).",
)
@click.option(
    "--viewer-token",
    default=None,
    help="Read-only viewer Bearer token (default: COGNATESYNC_SERVER_VIEWER_TOKEN env).",
)
@click.option(
    "--operator-token",
    default=None,
    help="Job operator Bearer token (default: COGNATESYNC_SERVER_OPERATOR_TOKEN env).",
)
@click.option(
    "--workspace",
    "workspace_specs",
    multiple=True,
    help="Additional workspace as NAME=PATH (repeatable).",
)
@click.option(
    "--workers",
    default=1,
    type=click.IntRange(min=1),
    show_default=True,
    help="Number of job worker threads.",
)
@click.option(
    "--cost-per-million-tokens",
    default=0.0,
    type=click.FloatRange(min=0.0),
    show_default=True,
    help="USD price per million tokens used for cost estimates.",
)
def serve_cmd(
    host: str,
    port: int,
    token: str | None,
    viewer_token: str | None,
    operator_token: str | None,
    workspace_specs: tuple[str, ...],
    workers: int,
    cost_per_million_tokens: float,
) -> None:
    """Start the local REST API server and web console."""
    workspace = get_workspace()
    extra_workspaces: dict[str, Workspace] = {}
    for spec in workspace_specs:
        if "=" not in spec:
            fail(
                f"--workspace must be NAME=PATH: {spec!r}",
                ExitCode.INPUT_ERROR,
            )
        name, raw_path = spec.split("=", 1)
        name = name.strip()
        path_text = raw_path.strip()
        if not name or not path_text:
            fail(
                f"--workspace must be NAME=PATH: {spec!r}",
                ExitCode.INPUT_ERROR,
            )
        if name == "default" or name in extra_workspaces:
            fail(f"duplicate workspace name: {name!r}", ExitCode.INPUT_ERROR)
        path = Path(path_text).expanduser()
        if not path.is_dir():
            fail(f"workspace directory not found: {path}", ExitCode.INPUT_ERROR)
        candidate = Workspace(path)
        if not (candidate.cognatesync_dir / "config.yaml").is_file():
            fail(
                f"workspace is not initialized: {path}",
                ExitCode.INPUT_ERROR,
            )
        extra_workspaces[name] = candidate

    try:
        import uvicorn

        from cognatesync_server.app import create_app
    except ImportError as exc:  # pragma: no cover - dependency guard
        fail(f"server dependencies are not installed: {exc}", ExitCode.GENERAL_ERROR)
    token = token or os.environ.get("COGNATESYNC_SERVER_TOKEN")
    viewer_token = viewer_token or os.environ.get("COGNATESYNC_SERVER_VIEWER_TOKEN")
    operator_token = operator_token or os.environ.get(
        "COGNATESYNC_SERVER_OPERATOR_TOKEN"
    )
    role_tokens: dict[str, str] = {}
    if viewer_token:
        role_tokens["viewer"] = viewer_token
    if operator_token:
        role_tokens["operator"] = operator_token
    app = create_app(
        workspace,
        token=token,
        workspaces=extra_workspaces or None,
        workers=workers,
        tokens=role_tokens or None,
        cost_per_million_tokens=cost_per_million_tokens,
    )
    names = ",".join(["default", *sorted(extra_workspaces)])
    click.echo(
        f"CognateSync server: http://{host}:{port}  workspace={workspace.root}  "
        f"workspaces={names}  workers={workers}"
    )
    uvicorn.run(app, host=host, port=port, log_level="info")
