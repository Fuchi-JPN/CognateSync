"""``cognatesync package`` command."""

from __future__ import annotations

from pathlib import Path

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.config import load_config
from cognatesync_core.package.runner import PackageBlockedError, run_package
from cognatesync_core.report.schemas import ExitCode, make_result


@click.command(name="package")
@click.option(
    "--lang",
    "language",
    default=None,
    help="Target language (default: first target language).",
)
@click.option("--mirror", "mirror", type=click.Path(), default=None, help="L2 mirror directory.")
@click.option("--out", "out", type=click.Path(), default=None, help="L3 deploy directory.")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.option("--no-cache", "no_cache", is_flag=True, help="Disable the analysis cache.")
def package_cmd(
    language: str | None,
    mirror: str | None,
    out: str | None,
    as_json: bool,
    no_cache: bool,
) -> None:
    """Generate the L3 deployment package (requires V0-V6 pass)."""
    workspace = get_workspace()
    try:
        config = load_config(workspace)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    language = language or (config.target_langs[0] if config.target_langs else "ja")
    try:
        result = run_package(
            workspace,
            language,
            mirror_path=Path(mirror) if mirror else None,
            out_path=Path(out) if out else None,
            use_cache=not no_cache,
        )
    except PackageBlockedError as exc:
        code = ExitCode.VERIFY_FAILED
        payload = make_result(
            "package",
            status="blocked",
            exit_code=int(code),
            summary={"stage": exc.stage, "language": language, "passed": False},
            data={"report": exc.report.model_dump(mode="json")},
        )
        lines = [f"package blocked at {exc.stage}"]
        for check in exc.report.checks:
            if not check.passed:
                lines.append(f"{check.id} {check.name}: FAIL")
                for detail in check.details[:5]:
                    lines.append(f"  {detail}")
        emit(payload, as_json, "\n".join(lines))
        raise SystemExit(int(code)) from None
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    payload = make_result(
        "package",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={
            "language": language,
            "deploy": str(result.deploy_path),
            "manifest_id": result.manifest.manifest_id,
        },
        data={"manifest": result.manifest.model_dump(mode="json")},
    )
    emit(
        payload,
        as_json,
        f"package written: {result.deploy_path} (manifest={result.manifest.manifest_id})",
    )
