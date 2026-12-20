"""Shared CLI helpers."""

from __future__ import annotations

import json
from typing import NoReturn

import click

from cognatesync_core.report.schemas import ExitCode
from cognatesync_core.workspace import Workspace, WorkspaceError


def fail(message: str, code: ExitCode = ExitCode.INPUT_ERROR) -> NoReturn:
    click.echo(f"error: {message}", err=True)
    raise SystemExit(int(code))


def get_workspace() -> Workspace:
    try:
        return Workspace.discover()
    except WorkspaceError as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)


def emit(payload: dict, as_json: bool, human: str) -> None:
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        click.echo(human)
