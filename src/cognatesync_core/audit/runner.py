"""Audit runner: walk source files, extract units, and apply rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from cognatesync_core.analysis import AnalysisCache, extract_source_file
from cognatesync_core.assets.glossary import load_glossary
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.audit.rules import (
    CODE_AGENTS_MD_STALE,
    CODE_DYNAMIC_KEY,
    CODE_HARDCODED_STRING,
    CODE_INVALID_MARKER,
    CODE_NON_ENGLISH_TEXT,
    CODE_UNRESOLVED_KEY,
    is_natural_language,
)
from cognatesync_core.config import load_config
from cognatesync_core.discovery import (
    ALWAYS_EXCLUDED_DIRS,
    DEFAULT_EXCLUDED_DIRS,
    SkippedFile,
    SourceFiles,
    scan_source_files,
)
from cognatesync_core.discovery import SCRIPT_SUFFIXES as SCRIPT_SUFFIXES
from cognatesync_core.discovery import TEMPLATE_SUFFIXES as TEMPLATE_SUFFIXES
from cognatesync_core.extract.base import ExtractionResult
from cognatesync_core.langdetect import is_source_language_text
from cognatesync_core.models import MessageCatalog, ScanConfig, Unsupported, Violation
from cognatesync_core.report.schemas import ExitCode
from cognatesync_core.rules.agents_md import is_stale
from cognatesync_core.workspace import Workspace

# Kept for backwards compatibility with callers that imported the old constant.
EXCLUDED_DIRS = ALWAYS_EXCLUDED_DIRS | DEFAULT_EXCLUDED_DIRS


@dataclass
class AuditResult:
    files_scanned: int = 0
    unit_count: int = 0
    message_key_count: int = 0
    violations: list[Violation] = field(default_factory=list)
    unsupported: list[Unsupported] = field(default_factory=list)
    skipped_files: list[SkippedFile] = field(default_factory=list)

    def summary(self) -> dict[str, int]:
        return {
            "files_scanned": self.files_scanned,
            "units": self.unit_count,
            "message_keys": self.message_key_count,
            "violations": len(self.violations),
            "unsupported": len(self.unsupported),
            "skipped_files": len(self.skipped_files),
        }


def discover_source_files(
    workspace: Workspace,
    scan: ScanConfig | None = None,
) -> tuple[list[Path], list[Path], list[Path]]:
    """Return (python_files, template_files, script_files) under the workspace root."""
    source_files = scan_source_files(workspace, scan)
    return source_files.python, source_files.template, source_files.script


def _apply_extraction(
    result: AuditResult,
    extraction: ExtractionResult,
    keys: set[str],
    file: str,
    source_lang: str,
) -> None:
    for unit in extraction.units:
        if unit.kind in (
            "comment",
            "docstring",
            "script-comment",
            "script-docstring",
            "script-string",
            "jsx-text",
        ):
            if not is_source_language_text(unit.text, source_lang):
                result.violations.append(
                    Violation(
                        code=CODE_NON_ENGLISH_TEXT,
                        file=unit.file,
                        line=unit.line,
                        kind=unit.kind,
                        message=f"text outside {source_lang} in {unit.kind}",
                        suggestion=(
                            f"Translate the text into {source_lang} in L1 "
                            "or mark it with cognate:skip."
                        ),
                        unit_id=unit.unit_id,
                    )
                )
        elif unit.kind in ("string", "template-text", "template-attribute"):
            strict = unit.kind in ("template-text", "template-attribute")
            if is_natural_language(unit.text, strict=strict):
                result.violations.append(
                    Violation(
                        code=CODE_HARDCODED_STRING,
                        file=unit.file,
                        line=unit.line,
                        kind=unit.kind,
                        message="hard-coded natural-language text",
                        suggestion='Move the text to the message catalog and use t("key").',
                        unit_id=unit.unit_id,
                    )
                )

    for usage in extraction.message_keys:
        if usage.dynamic:
            result.violations.append(
                Violation(
                    code=CODE_DYNAMIC_KEY,
                    file=file,
                    line=usage.line,
                    kind="message-key",
                    message="dynamic message key; t() requires a literal key",
                    suggestion="Use a literal message key.",
                )
            )
        elif usage.key not in keys:
            result.violations.append(
                Violation(
                    code=CODE_UNRESOLVED_KEY,
                    file=file,
                    line=usage.line,
                    kind="message-key",
                    message=f"unresolved message key: {usage.key}",
                    suggestion="Add the message to .cognatesync/messages/<lang>.yaml.",
                )
            )

    for marker_error in extraction.marker_errors:
        result.violations.append(
            Violation(
                code=CODE_INVALID_MARKER,
                file=marker_error.file,
                line=marker_error.line,
                kind="marker",
                message=f"invalid marker: {marker_error.marker}",
                suggestion="Use cognate:skip, cognate:translate, or cognate:id=cs_<ULID26>.",
            )
        )

    for unsupported in extraction.unsupported:
        result.unsupported.append(unsupported)

    result.unit_count += len(extraction.units)
    result.message_key_count += len(extraction.message_keys)


def run_audit(
    workspace: Workspace,
    fast: bool = False,
    *,
    use_cache: bool = True,
    cache: AnalysisCache | None = None,
    source_files: SourceFiles | None = None,
) -> AuditResult:
    """Run the M1-A audit over the workspace."""
    config = load_config(workspace)
    cache = cache or AnalysisCache(workspace, enabled=use_cache)
    try:
        glossary = load_glossary(workspace)
    except FileNotFoundError:
        glossary = None
    try:
        catalog = load_messages(workspace, config.source_lang)
    except FileNotFoundError:
        catalog = MessageCatalog(project_id=config.project_id, language=config.source_lang)
    keys = {message.key for message in catalog.messages}

    source_files = source_files or scan_source_files(workspace, config.scan)
    python_files, template_files, script_files = (
        source_files.python,
        source_files.template,
        source_files.script,
    )
    result = AuditResult(
        files_scanned=len(python_files) + len(template_files) + len(script_files),
        skipped_files=source_files.skipped,
    )

    for path in python_files:
        rel = path.relative_to(workspace.root).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            result.unsupported.append(
                Unsupported(file=rel, line=1, kind="read-error", message=str(exc))
            )
            continue
        extraction = extract_source_file(
            workspace, path, config, cache, source=source
        )
        _apply_extraction(result, extraction, keys, rel, config.source_lang)

    for path in template_files:
        rel = path.relative_to(workspace.root).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            result.unsupported.append(
                Unsupported(file=rel, line=1, kind="read-error", message=str(exc))
            )
            continue
        extraction = extract_source_file(
            workspace, path, config, cache, source=source
        )
        _apply_extraction(result, extraction, keys, rel, config.source_lang)

    for path in script_files:
        rel = path.relative_to(workspace.root).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            result.unsupported.append(
                Unsupported(file=rel, line=1, kind="read-error", message=str(exc))
            )
            continue
        extraction = extract_source_file(
            workspace, path, config, cache, source=source
        )
        _apply_extraction(result, extraction, keys, rel, config.source_lang)

    if not fast and glossary is not None and is_stale(workspace):
        result.violations.append(
            Violation(
                code=CODE_AGENTS_MD_STALE,
                file="AGENTS.md",
                line=1,
                kind="stale-rules",
                message="AGENTS.md generated block is out of date",
                suggestion="Run `cognatesync rules` to regenerate the block.",
            )
        )

    result.violations.sort(key=lambda item: (item.file, item.line, item.code))
    result.unsupported.sort(key=lambda item: (item.file, item.line, item.kind))
    return result


def exit_code_for(result: AuditResult) -> ExitCode:
    if result.unsupported:
        return ExitCode.UNSUPPORTED
    if result.violations:
        return ExitCode.AUDIT_VIOLATION
    return ExitCode.SUCCESS
