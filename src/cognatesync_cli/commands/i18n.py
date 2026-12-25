"""``cognatesync i18n`` commands."""

from __future__ import annotations

from pathlib import Path

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.assets.i18n import (
    I18N_FORMATS,
    I18nFormatError,
    detect_format,
    export_catalog,
    import_catalog,
    normalize_format,
)
from cognatesync_core.report.schemas import ExitCode, make_result


@click.group(name="i18n")
def i18n_group() -> None:
    """Import and export message catalogs in common i18n formats."""


@i18n_group.command("import")
@click.option(
    "--format",
    "fmt",
    default=None,
    help=f"Input format ({', '.join(I18N_FORMATS)}). Auto-detected from file name if omitted.",
)
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="External i18n file to import.",
)
@click.option(
    "--language",
    "language",
    default=None,
    help="Target catalog language (default: file metadata, else source_lang).",
)
@click.option(
    "--status",
    type=click.Choice(["draft", "approved", "review-required"]),
    default="draft",
    show_default=True,
    help="Status for newly added or updated messages.",
)
@click.option("--json", "as_json", is_flag=True)
def import_cmd(
    fmt: str | None,
    input_path: Path,
    language: str | None,
    status: str,
    as_json: bool,
) -> None:
    """Import an external i18n file and merge it into the YAML catalog."""
    workspace = get_workspace()
    try:
        source_format = normalize_format(fmt) if fmt else detect_format(input_path)
        summary = import_catalog(
            workspace,
            fmt=source_format,
            input_path=input_path,
            language=language,
            status=status,
        )
    except (I18nFormatError, ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    summary_data = summary.as_dict()
    payload = make_result(
        "i18n.import",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary=dict(summary_data),
        data={"import": summary_data},
    )
    emit(
        payload,
        as_json,
        f"imported {summary.imported} messages ({summary.format}, {summary.language}): "
        f"added={summary.added}, updated={summary.updated}, "
        f"unchanged={summary.unchanged}, retained={summary.retained}",
    )


@i18n_group.command("export")
@click.option(
    "--format",
    "fmt",
    default=None,
    help=f"Output format ({', '.join(I18N_FORMATS)}). Auto-detected from file name if omitted.",
)
@click.option(
    "--output",
    "output_path",
    required=True,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Destination i18n file.",
)
@click.option(
    "--language",
    "language",
    default=None,
    help="Catalog language to export (default: source_lang).",
)
@click.option("--json", "as_json", is_flag=True)
def export_cmd(
    fmt: str | None,
    output_path: Path,
    language: str | None,
    as_json: bool,
) -> None:
    """Export a YAML message catalog to an external i18n format."""
    workspace = get_workspace()
    try:
        target_format = normalize_format(fmt) if fmt else detect_format(output_path)
        summary = export_catalog(
            workspace,
            fmt=target_format,
            output_path=output_path,
            language=language,
        )
    except (I18nFormatError, ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    payload = make_result(
        "i18n.export",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"format": summary["format"], "language": summary["language"], "messages": summary["messages"]},
        data={"export": summary},
    )
    emit(
        payload,
        as_json,
        f"exported {summary['messages']} messages to {summary['output']} "
        f"({summary['format']}, {summary['language']})",
    )
