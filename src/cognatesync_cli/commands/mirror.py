"""``cognatesync mirror`` command."""

from __future__ import annotations

from pathlib import Path

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.audit.runner import exit_code_for
from cognatesync_core.config import load_config
from cognatesync_core.mirror.runner import AuditBlockedError, run_mirror
from cognatesync_core.report.schemas import ExitCode, make_result
from cognatesync_core.report.store import save_report
from cognatesync_core.translate.engine import TranslationError


@click.command(name="mirror")
@click.option(
    "--lang",
    "language",
    default=None,
    help="Target language (default: first target language).",
)
@click.option("--out", "out", type=click.Path(), default=None, help="Mirror output directory.")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.option("--no-cache", "no_cache", is_flag=True, help="Disable the analysis cache.")
def mirror_cmd(
    language: str | None, out: str | None, as_json: bool, no_cache: bool
) -> None:
    """Generate the L2 audit mirror for a target language."""
    workspace = get_workspace()
    try:
        config = load_config(workspace)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    language = language or (config.target_langs[0] if config.target_langs else "ja")
    try:
        result = run_mirror(
            workspace,
            language,
            out_path=Path(out) if out else None,
            use_cache=not no_cache,
        )
    except AuditBlockedError as exc:
        code = exit_code_for(exc.audit)
        status = "unsupported" if code == ExitCode.UNSUPPORTED else "violation"
        payload = make_result(
            "mirror",
            status=status,
            exit_code=int(code),
            summary=exc.audit.summary(),
            violations=exc.audit.violations,
            unsupported=exc.audit.unsupported,
        )
        emit(
            payload,
            as_json,
            f"mirror blocked: audit failed "
            f"(violations={len(exc.audit.violations)}, "
            f"unsupported={len(exc.audit.unsupported)})",
        )
        raise SystemExit(int(code)) from None
    except TranslationError as exc:
        fail(str(exc), ExitCode.ENGINE_FAILURE)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    summary = {
        "language": language,
        "mirror": str(result.mirror_path),
        "translated": result.translated,
        "reused": result.reused,
        "review_required": result.review_required,
        "overridden": result.overridden,
        "catalog_approved": result.catalog_approved,
        "deduplicated": result.deduplicated,
    }
    save_report(workspace, f"mirror-{language}.json", {"summary": summary})
    payload = make_result("mirror", status="ok", exit_code=int(ExitCode.SUCCESS), summary=summary)
    emit(
        payload,
        as_json,
        f"mirror written: {result.mirror_path} "
        f"(translated={result.translated}, reused={result.reused}, "
        f"review_required={result.review_required}, overridden={result.overridden}, "
        f"deduplicated={result.deduplicated})",
    )
