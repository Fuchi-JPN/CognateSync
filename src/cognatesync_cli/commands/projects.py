"""``cognatesync projects`` commands for monorepo project graphs."""

from __future__ import annotations

from pathlib import Path

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail
from cognatesync_core.audit.runner import exit_code_for, run_audit
from cognatesync_core.config import load_config
from cognatesync_core.mirror.runner import AuditBlockedError, run_mirror
from cognatesync_core.monorepo import (
    MonorepoError,
    changed_paths_from_git,
    discover_monorepo,
    impacted_projects,
    load_projects_manifest,
    project_graph,
    select_projects,
    shared_glossary_path,
    topological_order,
    workspace_for_project,
)
from cognatesync_core.package.runner import PackageBlockedError, run_package
from cognatesync_core.report.schemas import ExitCode, make_result
from cognatesync_core.report.store import save_report
from cognatesync_core.translate.engine import TranslationError
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace


def _selection_options(function):
    options = [
        click.option(
            "--package",
            "packages",
            multiple=True,
            help="Package name to select (repeatable).",
        ),
        click.option(
            "--changed",
            "changed_only",
            is_flag=True,
            help="Select packages impacted by git changes.",
        ),
        click.option(
            "--since",
            "since",
            default="HEAD",
            show_default=True,
            help="Git baseline used with --changed.",
        ),
        click.option(
            "--changed-file",
            "changed_files",
            multiple=True,
            help="Changed path used for impact selection (repeatable).",
        ),
    ]
    for option in reversed(options):
        function = option(function)
    return function


def _load_monorepo() -> tuple[Path, object]:
    try:
        root = discover_monorepo()
        manifest = load_projects_manifest(root)
    except MonorepoError as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    return root, manifest


def _select(
    root: Path,
    manifest,
    packages: tuple[str, ...],
    changed_only: bool,
    since: str,
    changed_files: tuple[str, ...],
):
    try:
        if packages and (changed_only or changed_files):
            fail(
                "--package cannot be combined with --changed/--changed-file",
                ExitCode.INPUT_ERROR,
            )
        if changed_only or changed_files:
            paths = list(changed_files)
            if changed_only:
                paths.extend(changed_paths_from_git(root, since))
            return select_projects(manifest, changed_files=paths)
        return select_projects(manifest, names=packages)
    except (MonorepoError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)


def _project_language(workspace: Workspace, language: str | None) -> str:
    config = load_config(workspace)
    return language or (config.target_langs[0] if config.target_langs else "ja")


def _overall_status(codes: list[ExitCode]) -> tuple[ExitCode, str]:
    if not codes:
        return ExitCode.SUCCESS, "ok"
    code = max(codes, key=int)
    if code == ExitCode.SUCCESS:
        return code, "ok"
    if code == ExitCode.UNSUPPORTED:
        return code, "unsupported"
    if code == ExitCode.AUDIT_VIOLATION:
        return code, "violation"
    return code, "failed"


@click.group(name="projects")
def projects_group() -> None:
    """Inspect and run monorepo projects defined by .cognatesync/projects.yaml."""


@projects_group.command("list")
@click.option("--json", "as_json", is_flag=True)
def list_cmd(as_json: bool) -> None:
    """List packages defined in the monorepo manifest."""
    root, manifest = _load_monorepo()
    shared = shared_glossary_path(root, manifest)
    entries = [
        {
            "name": project.name,
            "path": project.path,
            "depends_on": list(project.depends_on),
        }
        for project in topological_order(manifest)
    ]
    payload = make_result(
        "projects.list",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"projects": len(entries)},
        data={
            "root": str(root),
            "shared_glossary": str(shared) if shared is not None else None,
            "projects": entries,
        },
    )
    lines = [
        f"{entry['name']}: {entry['path']}"
        + (
            f" (depends_on: {', '.join(entry['depends_on'])})"
            if entry["depends_on"]
            else ""
        )
        for entry in entries
    ] or ["no projects"]
    emit(payload, as_json, "\n".join(lines))


@projects_group.command("graph")
@click.option("--json", "as_json", is_flag=True)
def graph_cmd(as_json: bool) -> None:
    """Show the dependency graph and topological order."""
    root, manifest = _load_monorepo()
    del root
    graph = project_graph(manifest)
    order = [project.name for project in topological_order(manifest)]
    payload = make_result(
        "projects.graph",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"projects": len(order)},
        data={"graph": graph, "order": order},
    )
    lines = [
        f"{name} <- {', '.join(graph[name]) if graph[name] else '-'}"
        for name in order
    ] or ["no projects"]
    emit(payload, as_json, "\n".join(lines))


@projects_group.command("impact")
@click.option("--changed", "changed_only", is_flag=True)
@click.option("--since", "since", default="HEAD", show_default=True)
@click.option("--changed-file", "changed_files", multiple=True)
@click.option("--json", "as_json", is_flag=True)
def impact_cmd(
    changed_only: bool,
    since: str,
    changed_files: tuple[str, ...],
    as_json: bool,
) -> None:
    """Show packages impacted by changed files."""
    root, manifest = _load_monorepo()
    try:
        paths = list(changed_files)
        if changed_only:
            paths.extend(changed_paths_from_git(root, since))
        unique_paths = sorted(set(paths))
        names = impacted_projects(manifest, paths)
    except (MonorepoError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    payload = make_result(
        "projects.impact",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"changed_files": len(unique_paths), "impacted": len(names)},
        data={"changed_files": unique_paths, "impacted": names},
    )
    emit(payload, as_json, "\n".join(names) if names else "no impacted projects")


@projects_group.command("audit")
@_selection_options
@click.option("--fast", "fast", is_flag=True)
@click.option("--no-cache", "no_cache", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
def audit_cmd(
    packages: tuple[str, ...],
    changed_only: bool,
    since: str,
    changed_files: tuple[str, ...],
    fast: bool,
    no_cache: bool,
    as_json: bool,
) -> None:
    """Audit selected packages."""
    root, manifest = _load_monorepo()
    selected = _select(root, manifest, packages, changed_only, since, changed_files)
    results = []
    codes: list[ExitCode] = []
    total_violations = 0
    total_unsupported = 0
    for spec in selected:
        try:
            workspace = workspace_for_project(root, manifest, spec)
            result = run_audit(workspace, fast=fast, use_cache=not no_cache)
        except (MonorepoError, ValidationError, OSError, ValueError) as exc:
            results.append(
                {
                    "name": spec.name,
                    "path": spec.path,
                    "status": "error",
                    "error": str(exc),
                }
            )
            codes.append(ExitCode.INPUT_ERROR)
            continue
        code = exit_code_for(result)
        status = (
            "ok"
            if code == ExitCode.SUCCESS
            else ("unsupported" if code == ExitCode.UNSUPPORTED else "violation")
        )
        results.append(
            {
                "name": spec.name,
                "path": spec.path,
                "status": status,
                "exit_code": int(code),
                "summary": result.summary(),
                "violations": [item.model_dump() for item in result.violations],
                "unsupported": [item.model_dump() for item in result.unsupported],
            }
        )
        total_violations += len(result.violations)
        total_unsupported += len(result.unsupported)
        if code != ExitCode.SUCCESS:
            codes.append(code)
    overall_code, overall_status = _overall_status(codes)
    payload = make_result(
        "projects.audit",
        status=overall_status,
        exit_code=int(overall_code),
        summary={
            "projects": len(selected),
            "violations": total_violations,
            "unsupported": total_unsupported,
            "passed": overall_code == ExitCode.SUCCESS,
        },
        data={"results": results},
    )
    lines = []
    for item in results:
        if item["status"] == "error":
            lines.append(f"{item['name']}: error: {item['error']}")
            continue
        summary = item["summary"]
        lines.append(
            f"{item['name']}: files={summary['files_scanned']} "
            f"units={summary['units']} violations={summary['violations']} "
            f"unsupported={summary['unsupported']}"
        )
    emit(payload, as_json, "\n".join(lines) if lines else "no projects selected")
    raise SystemExit(int(overall_code))


@projects_group.command("mirror")
@_selection_options
@click.option("--lang", "language", default=None)
@click.option("--no-cache", "no_cache", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
def mirror_cmd(
    packages: tuple[str, ...],
    changed_only: bool,
    since: str,
    changed_files: tuple[str, ...],
    language: str | None,
    no_cache: bool,
    as_json: bool,
) -> None:
    """Generate L2 mirrors for selected packages."""
    root, manifest = _load_monorepo()
    selected = _select(root, manifest, packages, changed_only, since, changed_files)
    results = []
    codes: list[ExitCode] = []
    for spec in selected:
        try:
            workspace = workspace_for_project(root, manifest, spec)
            target = _project_language(workspace, language)
            result = run_mirror(workspace, target, use_cache=not no_cache)
        except AuditBlockedError as exc:
            code = exit_code_for(exc.audit)
            status = "unsupported" if code == ExitCode.UNSUPPORTED else "blocked"
            results.append(
                {
                    "name": spec.name,
                    "path": spec.path,
                    "status": status,
                    "exit_code": int(code),
                    "summary": exc.audit.summary(),
                    "violations": [item.model_dump() for item in exc.audit.violations],
                    "unsupported": [
                        item.model_dump() for item in exc.audit.unsupported
                    ],
                }
            )
            codes.append(code)
            continue
        except TranslationError as exc:
            results.append(
                {
                    "name": spec.name,
                    "path": spec.path,
                    "status": "failed",
                    "error": str(exc),
                }
            )
            codes.append(ExitCode.ENGINE_FAILURE)
            continue
        except (MonorepoError, ValidationError, OSError, ValueError) as exc:
            results.append(
                {
                    "name": spec.name,
                    "path": spec.path,
                    "status": "error",
                    "error": str(exc),
                }
            )
            codes.append(ExitCode.INPUT_ERROR)
            continue
        summary = {
            "language": target,
            "mirror": str(result.mirror_path),
            "translated": result.translated,
            "reused": result.reused,
            "review_required": result.review_required,
            "overridden": result.overridden,
            "catalog_approved": result.catalog_approved,
            "deduplicated": result.deduplicated,
        }
        save_report(workspace, f"mirror-{target}.json", {"summary": summary})
        results.append(
            {
                "name": spec.name,
                "path": spec.path,
                "status": "ok",
                "summary": summary,
            }
        )
    overall_code, overall_status = _overall_status(codes)
    payload = make_result(
        "projects.mirror",
        status=overall_status,
        exit_code=int(overall_code),
        summary={"projects": len(selected), "passed": overall_code == ExitCode.SUCCESS},
        data={"results": results},
    )
    lines = []
    for item in results:
        if item["status"] == "ok":
            summary = item["summary"]
            lines.append(
                f"{item['name']}: mirror written: {summary['mirror']} "
                f"(translated={summary['translated']}, reused={summary['reused']})"
            )
        elif "error" in item:
            lines.append(f"{item['name']}: {item['status']}: {item['error']}")
        else:
            lines.append(f"{item['name']}: {item['status']}")
    emit(payload, as_json, "\n".join(lines) if lines else "no projects selected")
    raise SystemExit(int(overall_code))


@projects_group.command("verify")
@_selection_options
@click.option("--lang", "language", default=None)
@click.option(
    "--suite",
    type=click.Choice(["predeploy", "deploy", "all"]),
    default="predeploy",
    show_default=True,
)
@click.option("--no-cache", "no_cache", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
def verify_cmd(
    packages: tuple[str, ...],
    changed_only: bool,
    since: str,
    changed_files: tuple[str, ...],
    language: str | None,
    suite: str,
    no_cache: bool,
    as_json: bool,
) -> None:
    """Run verification checks for selected packages."""
    root, manifest = _load_monorepo()
    selected = _select(root, manifest, packages, changed_only, since, changed_files)
    results = []
    codes: list[ExitCode] = []
    for spec in selected:
        try:
            workspace = workspace_for_project(root, manifest, spec)
            target = _project_language(workspace, language)
            reports = []
            if suite in ("predeploy", "all"):
                report = run_verify(
                    workspace,
                    target,
                    suite="predeploy",
                    use_cache=not no_cache,
                )
                save_report(
                    workspace,
                    f"verify-{target}-predeploy.json",
                    report.model_dump(mode="json"),
                )
                reports.append(report)
            if suite in ("deploy", "all"):
                report = run_verify(
                    workspace,
                    target,
                    suite="deploy",
                    use_cache=not no_cache,
                )
                save_report(
                    workspace,
                    f"verify-{target}-deploy.json",
                    report.model_dump(mode="json"),
                )
                reports.append(report)
        except (MonorepoError, ValidationError, OSError, ValueError) as exc:
            results.append(
                {
                    "name": spec.name,
                    "path": spec.path,
                    "status": "error",
                    "error": str(exc),
                }
            )
            codes.append(ExitCode.INPUT_ERROR)
            continue
        passed = all(report.passed for report in reports)
        if not passed:
            codes.append(ExitCode.VERIFY_FAILED)
        checks = [check for report in reports for check in report.checks]
        results.append(
            {
                "name": spec.name,
                "path": spec.path,
                "status": "ok" if passed else "failed",
                "passed": passed,
                "checks": len(checks),
                "failed_checks": [
                    {"id": check.id, "details": check.details}
                    for check in checks
                    if not check.passed
                ],
                "reports": [report.model_dump(mode="json") for report in reports],
            }
        )
    overall_code, overall_status = _overall_status(codes)
    payload = make_result(
        "projects.verify",
        status=overall_status,
        exit_code=int(overall_code),
        summary={"projects": len(selected), "passed": overall_code == ExitCode.SUCCESS},
        data={"results": results},
    )
    lines = []
    for item in results:
        if "error" in item:
            lines.append(f"{item['name']}: error: {item['error']}")
        else:
            lines.append(
                f"{item['name']}: {'PASS' if item['passed'] else 'FAIL'} "
                f"(checks={item['checks']})"
            )
    emit(payload, as_json, "\n".join(lines) if lines else "no projects selected")
    raise SystemExit(int(overall_code))


@projects_group.command("package")
@_selection_options
@click.option("--lang", "language", default=None)
@click.option("--no-cache", "no_cache", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
def package_cmd(
    packages: tuple[str, ...],
    changed_only: bool,
    since: str,
    changed_files: tuple[str, ...],
    language: str | None,
    no_cache: bool,
    as_json: bool,
) -> None:
    """Generate L3 packages for selected packages."""
    root, manifest = _load_monorepo()
    selected = _select(root, manifest, packages, changed_only, since, changed_files)
    results = []
    codes: list[ExitCode] = []
    for spec in selected:
        try:
            workspace = workspace_for_project(root, manifest, spec)
            target = _project_language(workspace, language)
            result = run_package(workspace, target, use_cache=not no_cache)
        except PackageBlockedError as exc:
            checks = list(exc.report.checks)
            results.append(
                {
                    "name": spec.name,
                    "path": spec.path,
                    "status": "blocked",
                    "stage": exc.stage,
                    "checks": [check.model_dump() for check in checks],
                }
            )
            codes.append(ExitCode.VERIFY_FAILED)
            continue
        except TranslationError as exc:
            results.append(
                {
                    "name": spec.name,
                    "path": spec.path,
                    "status": "failed",
                    "error": str(exc),
                }
            )
            codes.append(ExitCode.ENGINE_FAILURE)
            continue
        except (MonorepoError, ValidationError, OSError, ValueError) as exc:
            results.append(
                {
                    "name": spec.name,
                    "path": spec.path,
                    "status": "error",
                    "error": str(exc),
                }
            )
            codes.append(ExitCode.INPUT_ERROR)
            continue
        summary = {
            "language": target,
            "deploy": str(result.deploy_path),
            "manifest_id": result.manifest.manifest_id,
        }
        results.append(
            {
                "name": spec.name,
                "path": spec.path,
                "status": "ok",
                "summary": summary,
            }
        )
    overall_code, overall_status = _overall_status(codes)
    payload = make_result(
        "projects.package",
        status=overall_status,
        exit_code=int(overall_code),
        summary={"projects": len(selected), "passed": overall_code == ExitCode.SUCCESS},
        data={"results": results},
    )
    lines = []
    for item in results:
        if item["status"] == "ok":
            summary = item["summary"]
            lines.append(
                f"{item['name']}: package written: {summary['deploy']} "
                f"(manifest={summary['manifest_id']})"
            )
        elif "error" in item:
            lines.append(f"{item['name']}: {item['status']}: {item['error']}")
        else:
            lines.append(f"{item['name']}: {item['status']} ({item.get('stage', '')})")
    emit(payload, as_json, "\n".join(lines) if lines else "no projects selected")
    raise SystemExit(int(overall_code))
