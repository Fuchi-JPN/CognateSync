"""``cognatesync spec`` command."""

from __future__ import annotations

from pathlib import Path

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.report.schemas import ExitCode, make_result
from cognatesync_core.spec.runner import run_spec
from cognatesync_core.translate.engine import TranslationError


@click.command(name="spec")
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False),
    help="Japanese specification markdown file.",
)
@click.option(
    "--out", "out", type=click.Path(), default=None, help="Output English instructions path."
)
@click.option("--terms", "terms_path", type=click.Path(exists=True, dir_okay=False), default=None)
@click.option(
    "--lang",
    "language",
    default=None,
    help="Specification language (default: first target language).",
)
@click.option(
    "--prune",
    is_flag=True,
    help="Remove spec.message.* entries no longer present in the specification.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def spec_cmd(
    input_path: str,
    out: str | None,
    terms_path: str | None,
    language: str | None,
    prune: bool,
    as_json: bool,
) -> None:
    """Generate English implementation instructions from a Japanese specification."""
    workspace = get_workspace()
    try:
        result = run_spec(
            workspace,
            Path(input_path),
            out_path=Path(out) if out else None,
            language=language,
            terms_path=Path(terms_path) if terms_path else None,
            prune=prune,
        )
    except TranslationError as exc:
        fail(str(exc), ExitCode.ENGINE_FAILURE)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    payload = make_result(
        "spec",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={
            "output": str(result.output_path),
            "translated_blocks": result.translated_blocks,
            "messages_added": result.messages_added,
            "terms_added": result.terms_added,
            "pruned": result.pruned,
        },
        data={
            "messages": result.messages,
            "terms": result.terms,
            "pruned_keys": result.pruned_keys,
        },
    )
    emit(
        payload,
        as_json,
        f"wrote {result.output_path} (blocks={result.translated_blocks}, "
        f"messages={result.messages_added}, terms={result.terms_added})",
    )
