"""Local verification gate orchestration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from cognatesync_core.analysis import AnalysisCache
from cognatesync_core.audit.runner import exit_code_for, run_audit
from cognatesync_core.config import load_config
from cognatesync_core.models import CheckResult, Unsupported, Violation
from cognatesync_core.report.schemas import ExitCode
from cognatesync_core.report.store import save_report
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace


@dataclass
class GateOutcome:
    stage: str
    exit_code: ExitCode
    summary: dict[str, Any] = field(default_factory=dict)
    violations: list[Violation] = field(default_factory=list)
    unsupported: list[Unsupported] = field(default_factory=list)
    checks: list[CheckResult] = field(default_factory=list)


def run_gate(
    workspace: Workspace,
    stage: str = "precommit",
    *,
    use_cache: bool = True,
    cache: AnalysisCache | None = None,
) -> GateOutcome:
    """Run the requested gate stage.

    ``precommit`` runs the fast audit. ``full`` runs audit -> mirror ->
    verify(V0-V6) and reports whether packaging is allowed (it does not create
    L3 itself; ``package`` enforces the V0-V6 manifest condition).
    """
    cache = cache or AnalysisCache(workspace, enabled=use_cache)
    if stage == "precommit":
        result = run_audit(
            workspace, fast=True, use_cache=use_cache, cache=cache
        )
        return GateOutcome(
            stage=stage,
            exit_code=exit_code_for(result),
            summary=result.summary(),
            violations=result.violations,
            unsupported=result.unsupported,
        )
    if stage == "full":
        from cognatesync_core.mirror.runner import AuditBlockedError, run_mirror
        from cognatesync_core.translate.engine import TranslationError

        config = load_config(workspace)
        if not config.target_langs:
            return GateOutcome(
                stage=stage,
                exit_code=ExitCode.INPUT_ERROR,
                summary={"error": "no target languages configured"},
            )
        audit_result = run_audit(workspace, use_cache=use_cache, cache=cache)
        if audit_result.unsupported or audit_result.violations:
            return GateOutcome(
                stage=stage,
                exit_code=exit_code_for(audit_result),
                summary=audit_result.summary(),
                violations=audit_result.violations,
                unsupported=audit_result.unsupported,
            )
        language_results: dict[str, dict[str, Any]] = {}
        checks: list[CheckResult] = []
        all_passed = True
        multi_language = len(config.target_langs) > 1
        for language in config.target_langs:
            try:
                mirror = run_mirror(
                    workspace, language, use_cache=use_cache, cache=cache
                )
            except AuditBlockedError as exc:
                return GateOutcome(
                    stage=stage,
                    exit_code=exit_code_for(exc.audit),
                    summary=exc.audit.summary(),
                    violations=exc.audit.violations,
                    unsupported=exc.audit.unsupported,
                )
            except TranslationError as exc:
                return GateOutcome(
                    stage=stage,
                    exit_code=ExitCode.ENGINE_FAILURE,
                    summary={"error": str(exc), "language": language},
                )
            report = run_verify(
                workspace,
                language,
                mirror_path=mirror.mirror_path,
                suite="predeploy",
                use_cache=use_cache,
                cache=cache,
            )
            save_report(
                workspace,
                f"verify-{language}-predeploy.json",
                report.model_dump(mode="json"),
            )
            language_results[language] = {
                "mirror": str(mirror.mirror_path),
                "translated": mirror.translated,
                "reused": mirror.reused,
                "review_required": mirror.review_required,
                "package_eligible": report.passed,
            }
            all_passed = all_passed and report.passed
            checks.extend(
                CheckResult(
                    id=f"{language}:{check.id}" if multi_language else check.id,
                    name=f"[{language}] {check.name}" if multi_language else check.name,
                    passed=check.passed,
                    details=check.details,
                )
                for check in report.checks
            )
        code = ExitCode.SUCCESS if all_passed else ExitCode.VERIFY_FAILED
        summary: dict[str, Any] = {
            "languages": language_results,
            "package_eligible": all_passed,
        }
        if not multi_language:
            only = language_results[config.target_langs[0]]
            summary.update(only)
            summary["language"] = config.target_langs[0]
        return GateOutcome(
            stage=stage,
            exit_code=code,
            summary=summary,
            checks=checks,
        )
    raise ValueError(f"unknown gate stage: {stage!r}")
