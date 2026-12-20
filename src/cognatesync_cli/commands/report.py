"""``cognatesync report`` command."""

from __future__ import annotations

import json

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.models import Manifest
from cognatesync_core.report.schemas import ExitCode, make_result
from cognatesync_core.report.store import list_reports


@click.command(name="report")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def report_cmd(as_json: bool) -> None:
    """Show the manifest and stored verification/package reports."""
    workspace = get_workspace()
    manifest: Manifest | None = None
    if workspace.manifest_path.is_file():
        try:
            manifest = Manifest.model_validate(
                json.loads(workspace.manifest_path.read_text(encoding="utf-8"))
            )
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            fail(f"invalid manifest: {exc}", ExitCode.INPUT_ERROR)
    entries = []
    for path in list_reports(workspace):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        entry: dict = {"name": path.name}
        if "passed" in data:
            entry["passed"] = data["passed"]
        if "suite" in data:
            entry["suite"] = data["suite"]
        if "summary" in data:
            entry["summary"] = data["summary"]
        if isinstance(data.get("manifest"), dict):
            entry["manifest_id"] = data["manifest"].get("manifest_id")
        entries.append(entry)
    payload = make_result(
        "report",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"has_manifest": manifest is not None, "reports": len(entries)},
        data={
            "manifest": manifest.model_dump(mode="json") if manifest is not None else None,
            "reports": entries,
        },
    )
    lines: list[str] = []
    if manifest is not None:
        lines.append(f"manifest: {manifest.manifest_id}")
        lines.append(f"language: {manifest.language}")
        lines.append(f"source_hash: {manifest.source_hash}")
        lines.append(f"engine: {manifest.translation_engine.name}")
        lines.append(f"checks: {', '.join(manifest.checks)}")
    else:
        lines.append("no manifest (run `cognatesync package` first)")
    lines.append(f"reports: {len(entries)}")
    for entry in entries:
        suffix = ""
        if "passed" in entry:
            suffix = f" [{'PASS' if entry['passed'] else 'FAIL'}]"
        lines.append(f"  {entry['name']}{suffix}")
    emit(payload, as_json, "\n".join(lines))
