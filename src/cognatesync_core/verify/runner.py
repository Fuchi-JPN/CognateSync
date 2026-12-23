"""V0-V8 verification."""

from __future__ import annotations

import ast
import json
import os
import re
import signal
import subprocess
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from cognatesync_core.analysis import AnalysisCache, cached_structure
from cognatesync_core.assets.glossary import glossary_hash, load_glossary
from cognatesync_core.assets.ledger import ledger_hash, load_ledger_or_empty
from cognatesync_core.audit.runner import discover_source_files
from cognatesync_core.config import load_config
from cognatesync_core.extract.template_select import template_structure_for_stack
from cognatesync_core.extract.treesitter_typescript import (
    TSX_SUFFIXES,
    normalize_script,
)
from cognatesync_core.langdetect import (
    contains_target_language,
    script_present,
)
from cognatesync_core.mirror.runner import default_deploy_path, default_mirror_path
from cognatesync_core.models import CheckResult, Manifest, VerifyReport
from cognatesync_core.pipeline.tree import source_tree_hash
from cognatesync_core.pipeline.units import oriented_glossary
from cognatesync_core.translate.context import protected_tokens
from cognatesync_core.translate.engine import translation_config_hash
from cognatesync_core.verify.context import AnalysisContext
from cognatesync_core.workspace import Workspace

_TRACKING_RE = re.compile(r"cognate\s*:\s*id\s*=")
_COMMAND_TIMEOUT = 600


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _run_commands(
    commands: list[str], cwd: Path, env_extra: dict[str, str], label: str
) -> list[str]:
    errors: list[str] = []
    if not commands:
        return [f"{label}: no commands configured"]
    for command in commands:
        env = os.environ.copy()
        env.update(env_extra)
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                timeout=_COMMAND_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            errors.append(f"{label}: timeout: {command}")
            continue
        if proc.returncode != 0:
            tail = (proc.stdout + proc.stderr)[-1200:]
            errors.append(f"{label}: command failed ({proc.returncode}): {command}\n{tail}")
    return errors


def check_v0(
    workspace: Workspace,
    language: str,
    mirror: Path,
    *,
    context: AnalysisContext | None = None,
) -> CheckResult:
    errors: list[str] = []
    try:
        context = context or AnalysisContext(workspace)
        config = context.config
        glossary = context.glossary
        en = context.messages(config.source_lang)
        ja = context.messages(language)
        ledger = context.ledger
    except (ValidationError, OSError, ValueError) as exc:
        return CheckResult(id="V0", name="asset integrity", passed=False, details=[str(exc)])
    if ledger.project_id != config.project_id:
        errors.append("ledger project_id mismatch")
    en_keys = {message.key for message in en.messages}
    for entry in ledger.units:
        if entry.message_key and entry.message_key not in en_keys:
            errors.append(
                f"ledger unit {entry.id} references unknown message key {entry.message_key}"
            )
    if not mirror.is_dir():
        errors.append(f"mirror directory not found: {mirror}")
    else:
        catalog_path = mirror / config.i18n.catalog_dir / f"{language}.json"
        if not catalog_path.is_file():
            errors.append(f"mirror catalog missing: {catalog_path}")
    if not ja.messages and en.messages:
        errors.append("target message catalog is empty")
    details = errors or [
        f"terms={len(glossary.terms)} messages={len(en.messages)} ledger_units={len(ledger.units)}"
    ]
    return CheckResult(id="V0", name="asset integrity", passed=not errors, details=details)


def check_v1(
    workspace: Workspace,
    language: str,
    *,
    context: AnalysisContext | None = None,
) -> CheckResult:
    context = context or AnalysisContext(workspace)
    errors: list[str] = []
    audit = context.audit_result
    if audit.unsupported:
        errors.append(f"unsupported syntax: {len(audit.unsupported)}")
    if audit.violations:
        errors.append(f"audit violations: {len(audit.violations)}")
    config = context.config
    assignments = context.assignments
    for unit, entry in assignments:
        if entry.status == "review-required":
            errors.append(f"review-required unit: {entry.id} ({unit.file}:{unit.line})")
            continue
        translation = entry.translations.get(language)
        status = entry.translation_statuses.get(language)
        if (
            status not in ("translated", "approved")
            or translation is None
            or translation.lang != language
            or not translation.text.strip()
        ):
            errors.append(f"untranslated unit: {entry.id} ({unit.file}:{unit.line}, {unit.kind})")
    try:
        en = context.messages(config.source_lang)
        ja = context.messages(language)
    except (ValidationError, OSError, ValueError) as exc:
        errors.append(f"message catalog error: {exc}")
    else:
        en_keys = {message.key for message in en.messages}
        ja_map = {message.key: message for message in ja.messages}
        for key in sorted(en_keys):
            message = ja_map.get(key)
            if message is None or not message.text.strip():
                errors.append(f"untranslated message: {key}")
        extra = sorted(set(ja_map) - en_keys)
        if extra:
            errors.append(f"extra target message keys: {extra}")
    details = errors or [f"units={len(assignments)}"]
    return CheckResult(id="V1", name="translation coverage", passed=not errors, details=details)


def check_v2(
    workspace: Workspace,
    language: str,
    *,
    context: AnalysisContext | None = None,
) -> CheckResult:
    context = context or AnalysisContext(workspace)
    errors: list[str] = []
    assignments = context.assignments
    for unit, entry in assignments:
        translation = entry.translations.get(language)
        if translation is None or translation.lang != language:
            continue
        source_tokens = protected_tokens(unit.text)
        target_tokens = protected_tokens(translation.text)
        if source_tokens != target_tokens:
            errors.append(
                f"protected tokens changed: {entry.id} ({unit.file}:{unit.line}) "
                f"expected={dict(source_tokens)} actual={dict(target_tokens)}"
            )
    details = errors or ["all placeholders/protected tokens preserved"]
    return CheckResult(id="V2", name="placeholder protection", passed=not errors, details=details)


def check_v3(
    workspace: Workspace,
    language: str,
    *,
    context: AnalysisContext | None = None,
) -> CheckResult:
    context = context or AnalysisContext(workspace)
    errors: list[str] = []
    config = context.config
    glossary = context.glossary
    pairs = oriented_glossary(glossary, config.source_lang, language)
    assignments = context.assignments
    for unit, entry in assignments:
        translation = entry.translations.get(language)
        if translation is None or translation.lang != language:
            continue
        for pair in pairs:
            if (
                pair["source"].casefold() in unit.text.casefold()
                and pair["target"] not in translation.text
            ):
                errors.append(
                    f"glossary violation: {entry.id} ({unit.file}:{unit.line}) "
                    f"expected '{pair['target']}' for '{pair['source']}'"
                )
    details = errors or [f"glossary pairs={len(pairs)}"]
    return CheckResult(id="V3", name="glossary consistency", passed=not errors, details=details)


def _normalized_ast(source: str) -> str:
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None)
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                body[0].value.value = "<DOCSTRING>"
    return ast.dump(tree, include_attributes=False)


def check_v4(
    workspace: Workspace,
    mirror: Path,
    *,
    context: AnalysisContext | None = None,
) -> CheckResult:
    context = context or AnalysisContext(workspace)
    errors: list[str] = []
    config = context.config
    source_files = context.source_files
    python_files, template_files, script_files = (
        source_files.python,
        source_files.template,
        source_files.script,
    )
    for path in python_files:
        rel = path.relative_to(workspace.root).as_posix()
        target = mirror / rel
        if not target.is_file():
            errors.append(f"{rel}: missing in mirror (parser=python, difference=missing-file)")
            continue
        try:
            left_source = path.read_text(encoding="utf-8")
            right_source = target.read_text(encoding="utf-8")
            left = cached_structure(
                context.cache,
                left_source,
                path,
                config,
                "python-ast",
                lambda source=left_source: _normalized_ast(source),
            )
            right = cached_structure(
                context.cache,
                right_source,
                target,
                config,
                "python-ast",
                lambda source=right_source: _normalized_ast(source),
            )
        except SyntaxError as exc:
            errors.append(f"{rel}: parse error (parser=python): {exc}")
            continue
        if left != right:
            errors.append(f"{rel}: AST structure differs (parser=python, difference=ast-mismatch)")
    for path in template_files:
        rel = path.relative_to(workspace.root).as_posix()
        target = mirror / rel
        if not target.is_file():
            errors.append(f"{rel}: missing in mirror (parser=jinja2, difference=missing-file)")
            continue
        try:
            left_source = path.read_text(encoding="utf-8")
            right_source = target.read_text(encoding="utf-8")
            left = cached_structure(
                context.cache,
                left_source,
                path,
                config,
                "template-structure",
                lambda source=left_source, stack=config.reference_stack, file=rel: template_structure_for_stack(
                    source, stack, file=file
                ),
            )
            right = cached_structure(
                context.cache,
                right_source,
                target,
                config,
                "template-structure",
                lambda source=right_source, stack=config.reference_stack, file=rel: template_structure_for_stack(
                    source, stack, file=file
                ),
            )
        except Exception as exc:  # noqa: BLE001 - template errors are reported
            errors.append(f"{rel}: template parse error (parser=jinja2): {exc}")
            continue
        if left != right:
            errors.append(
                f"{rel}: template structure differs (parser=jinja2, difference=structure-mismatch)"
            )
    for path in script_files:
        rel = path.relative_to(workspace.root).as_posix()
        target = mirror / rel
        if not target.is_file():
            errors.append(f"{rel}: missing in mirror (parser=typescript, difference=missing-file)")
            continue
        try:
            left_source = path.read_text(encoding="utf-8")
            right_source = target.read_text(encoding="utf-8")
            tsx = path.suffix.lower() in TSX_SUFFIXES
            left = cached_structure(
                context.cache,
                left_source,
                path,
                config,
                "typescript-normalized",
                lambda source=left_source, tsx=tsx: normalize_script(
                    source, tsx=tsx
                ),
            )
            right = cached_structure(
                context.cache,
                right_source,
                target,
                config,
                "typescript-normalized",
                lambda source=right_source, tsx=tsx: normalize_script(
                    source, tsx=tsx
                ),
            )
        except Exception as exc:  # noqa: BLE001 - script errors are reported
            errors.append(f"{rel}: script parse error (parser=typescript): {exc}")
            continue
        if left != right:
            errors.append(
                f"{rel}: code differs outside comments, strings, and JSX text "
                f"(parser=typescript, difference=code-mismatch)"
            )
    details = errors or [f"files={len(python_files) + len(template_files) + len(script_files)}"]
    return CheckResult(id="V4", name="structural equivalence", passed=not errors, details=details)


def check_v5(workspace: Workspace, language: str, mirror: Path) -> CheckResult:
    config = load_config(workspace)
    errors: list[str] = []
    if config.checks.setup_commands:
        errors += _run_commands(
            config.checks.setup_commands,
            mirror,
            {
                "COGNATESYNC_LANG": language,
                "COGNATESYNC_SOURCE_ROOT": str(workspace.root),
            },
            "setup(L2)",
        )
    errors += _run_commands(
        config.checks.v5_commands,
        workspace.root,
        {"COGNATESYNC_LANG": config.source_lang},
        "V5(L1)",
    )
    errors += _run_commands(
        config.checks.v5_commands, mirror, {"COGNATESYNC_LANG": language}, "V5(L2)"
    )
    details = errors or ["build/tests passed in L1 and L2"]
    return CheckResult(id="V5", name="build and tests", passed=not errors, details=details)


def check_v6(workspace: Workspace, language: str, mirror: Path) -> CheckResult:
    config = load_config(workspace)
    errors = _gui_errors(language, mirror, config, "V6(L2)")
    details = errors or ["GUI checks passed in L2"]
    return CheckResult(
        id="V6", name="target-language GUI", passed=not errors, details=details
    )


def _page_language_errors(
    html: str,
    page_lang: str | None,
    language: str,
    browser_config,
) -> list[str]:
    """Validate page content against the V6 browser expectations."""
    errors: list[str] = []
    for expected in browser_config.expect_text:
        if expected not in html:
            errors.append(f"V6 browser: expected text not found: {expected!r}")
    if browser_config.expect_scripts:
        for script in browser_config.expect_scripts:
            try:
                present = script_present(html, script)
            except ValueError:
                errors.append(f"V6 browser: unknown script: {script!r}")
                continue
            if not present:
                errors.append(f"V6 browser: expected script not found: {script}")
    elif not contains_target_language(html, language):
        errors.append(
            f"V6 browser: page contains no {language} text; configure "
            "checks.v6_browser.expect_scripts/expect_text/lang for precision"
        )
    if browser_config.lang and (page_lang or "") != browser_config.lang:
        errors.append(
            f"V6 browser: html lang attribute is {page_lang!r}, "
            f"expected {browser_config.lang!r}"
        )
    return errors


def _browser_check(language: str, root: Path, config) -> list[str]:
    browser_config = config.checks.v6_browser
    if browser_config is None:
        return []
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return ["V6 browser: playwright is not installed"]
    errors: list[str] = []
    env = os.environ.copy()
    env.update({"COGNATESYNC_LANG": language})
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    process = subprocess.Popen(
        browser_config.command,
        shell=True,
        cwd=str(root),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    try:
        deadline = time.time() + browser_config.timeout_seconds
        reachable = False
        while time.time() < deadline:
            if process.poll() is not None:
                errors.append(f"V6 browser: server command exited early ({process.returncode})")
                break
            try:
                with urllib.request.urlopen(browser_config.url, timeout=2) as response:
                    if response.status < 500:
                        reachable = True
                        break
            except Exception:  # noqa: BLE001 - poll until timeout
                time.sleep(0.5)
        if reachable:
            with sync_playwright() as playwright:
                launch_kwargs: dict = {"headless": True}
                if browser_config.executable_path:
                    launch_kwargs["executable_path"] = browser_config.executable_path
                browser = playwright.chromium.launch(**launch_kwargs)
                try:
                    page = browser.new_page()
                    page.goto(
                        browser_config.url,
                        wait_until="networkidle",
                        timeout=browser_config.timeout_seconds * 1000,
                    )
                    html = page.content()
                    page_lang = page.evaluate(
                        "document.documentElement.lang || ''"
                    )
                finally:
                    browser.close()
            errors.extend(
                _page_language_errors(html, page_lang, language, browser_config)
            )
        elif not errors:
            errors.append(f"V6 browser: URL not reachable within {browser_config.timeout_seconds}s")
    finally:
        if process.poll() is None:
            try:
                os.killpg(os.getpgid(process.pid), signal.SIGTERM)
            except (ProcessLookupError, PermissionError, OSError):
                process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
    return errors


def _gui_errors(language: str, root: Path, config, label: str) -> list[str]:
    errors: list[str] = []
    if config.checks.v6_commands:
        errors += _run_commands(
            config.checks.v6_commands, root, {"COGNATESYNC_LANG": language}, label
        )
    elif config.checks.v6_browser is None:
        errors.append(f"{label}: no GUI checks configured")
    errors += _browser_check(language, root, config)
    return errors


def check_v7(workspace: Workspace, language: str, deploy: Path) -> CheckResult:
    config = load_config(workspace)
    errors: list[str] = []
    if not deploy.is_dir():
        return CheckResult(
            id="V7",
            name="deployment integrity",
            passed=False,
            details=[f"deploy directory not found: {deploy}"],
        )
    if (deploy / ".cognatesync").exists():
        errors.append(".cognatesync sidecar must not exist in L3")
    python_files, template_files, script_files = discover_source_files(
        Workspace(deploy), config.scan
    )
    for path in python_files + template_files + script_files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if _TRACKING_RE.search(text):
            errors.append(f"tracking annotation remains: {path.relative_to(deploy).as_posix()}")
    manifest_path = deploy / "cognatesync-manifest.json"
    if not manifest_path.is_file():
        errors.append("deploy manifest missing")
    else:
        try:
            manifest = Manifest.model_validate(
                json.loads(manifest_path.read_text(encoding="utf-8"))
            )
            if manifest.project_id != config.project_id:
                errors.append("manifest project_id mismatch")
            if manifest.language != language:
                errors.append("manifest language mismatch")
            for check_id in ("V0", "V1", "V2", "V3", "V4", "V5", "V6"):
                if check_id not in manifest.checks:
                    errors.append(f"manifest missing check {check_id}")
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"invalid deploy manifest: {exc}")
    if config.checks.setup_commands:
        errors += _run_commands(
            config.checks.setup_commands,
            deploy,
            {
                "COGNATESYNC_LANG": language,
                "COGNATESYNC_SOURCE_ROOT": str(workspace.root),
            },
            "setup(L3)",
        )
    errors += _run_commands(
        config.checks.v5_commands, deploy, {"COGNATESYNC_LANG": language}, "V7(L3)"
    )
    errors += _gui_errors(language, deploy, config, "V7(L3-GUI)")
    details = errors or ["L3 verified"]
    return CheckResult(id="V7", name="deployment integrity", passed=not errors, details=details)


def check_v8(workspace: Workspace, language: str) -> CheckResult:
    errors: list[str] = []
    if not workspace.manifest_path.is_file():
        return CheckResult(
            id="V8",
            name="provenance and reproducibility",
            passed=False,
            details=["workspace manifest missing"],
        )
    try:
        config = load_config(workspace)
        manifest = Manifest.model_validate(
            json.loads(workspace.manifest_path.read_text(encoding="utf-8"))
        )
        glossary = load_glossary(workspace)
        ledger = load_ledger_or_empty(workspace, config.project_id)
    except (ValidationError, OSError, ValueError, json.JSONDecodeError) as exc:
        return CheckResult(
            id="V8",
            name="provenance and reproducibility",
            passed=False,
            details=[f"invalid manifest: {exc}"],
        )
    if manifest.project_id != config.project_id:
        errors.append("manifest project_id mismatch")
    if manifest.language != language:
        errors.append("manifest language mismatch")
    if manifest.target_languages and language not in manifest.target_languages:
        errors.append("manifest target_languages does not include the language")
    if manifest.source_hash != source_tree_hash(workspace, config.scan):
        errors.append("manifest source_hash does not match the current L1 tree")
    if manifest.glossary_hash != glossary_hash(glossary):
        errors.append("manifest glossary_hash does not match the current glossary")
    if manifest.translation_engine.configuration_hash != translation_config_hash(
        config.translation
    ):
        errors.append("manifest translation engine configuration_hash mismatch")
    if manifest.translation_memory_version != ledger_hash(ledger):
        errors.append("manifest translation_memory_version does not match the ledger")
    try:
        datetime.fromisoformat(manifest.generated_at)
    except ValueError:
        errors.append("manifest generated_at is not ISO-8601")
    for check_id in ("V0", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8"):
        if check_id not in manifest.checks:
            errors.append(f"manifest missing check {check_id}")
    if not manifest.generator_version:
        errors.append("manifest generator_version missing")
    details = errors or [f"manifest={manifest.manifest_id}"]
    return CheckResult(
        id="V8",
        name="provenance and reproducibility",
        passed=not errors,
        details=details,
    )


def run_verify(
    workspace: Workspace,
    language: str,
    *,
    mirror_path: Path | None = None,
    suite: str = "predeploy",
    deploy_path: Path | None = None,
    use_cache: bool = True,
    cache: AnalysisCache | None = None,
) -> VerifyReport:
    """Run the predeploy (V0-V6), deploy (V7-V8), or all checks."""
    checks: list[CheckResult] = []
    if suite in ("predeploy", "all"):
        context = AnalysisContext(workspace, use_cache=use_cache, cache=cache)
        mirror = (
            Path(mirror_path)
            if mirror_path is not None
            else default_mirror_path(workspace, language)
        )
        checks.append(check_v0(workspace, language, mirror, context=context))
        checks.append(check_v1(workspace, language, context=context))
        checks.append(check_v2(workspace, language, context=context))
        checks.append(check_v3(workspace, language, context=context))
        checks.append(check_v4(workspace, mirror, context=context))
        checks.append(check_v5(workspace, language, mirror))
        checks.append(check_v6(workspace, language, mirror))
    if suite in ("deploy", "all"):
        deploy = (
            Path(deploy_path)
            if deploy_path is not None
            else default_deploy_path(workspace, language)
        )
        checks.append(check_v7(workspace, language, deploy))
        checks.append(check_v8(workspace, language))
    if not checks:
        raise ValueError(f"unknown verification suite: {suite!r}")
    return VerifyReport(
        language=language,
        suite=suite,
        passed=all(check.passed for check in checks),
        checks=checks,
        generated_at=_now(),
    )
