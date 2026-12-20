"""L2 mirror generation."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from cognatesync_core.analysis import AnalysisCache
from cognatesync_core.assets.glossary import load_glossary
from cognatesync_core.assets.ledger import load_ledger_or_empty, write_ledger
from cognatesync_core.assets.messages import load_messages, write_messages
from cognatesync_core.assets.overrides import load_overrides
from cognatesync_core.audit.runner import AuditResult, run_audit
from cognatesync_core.config import load_config
from cognatesync_core.discovery import scan_source_files
from cognatesync_core.mirror.source_edit import (
    apply_python_translations,
    apply_template_translations,
    apply_typescript_translations,
)
from cognatesync_core.models import (
    Ledger,
    MessageCatalog,
    MessageEntry,
    TranslationOrigin,
    TranslationText,
)
from cognatesync_core.pipeline.rematch import rematch
from cognatesync_core.pipeline.units import (
    collect_units,
    oriented_glossary,
    protected_tokens,
)
from cognatesync_core.placeholders import extract_placeholders
from cognatesync_core.translate.engine import (
    TranslationEngine,
    TranslationError,
    TranslationRequest,
    create_engine,
)
from cognatesync_core.workspace import Workspace

SCRIPT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}

MIRROR_IGNORE_NAMES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "node_modules",
    "dist",
    "build",
    ".cognatesync",
}


class AuditBlockedError(Exception):
    """Raised when mirror generation is blocked by a failing audit."""

    def __init__(self, audit: AuditResult):
        super().__init__("audit failed; mirror generation blocked")
        self.audit = audit


@dataclass
class MirrorResult:
    language: str
    mirror_path: Path
    translated: int
    reused: int
    review_required: int
    ledger: Ledger
    overridden: int = 0
    catalog_approved: int = 0


def default_mirror_path(workspace: Workspace, language: str) -> Path:
    return workspace.root.parent / f"{workspace.root.name}-{language}-mirror"


def default_deploy_path(workspace: Workspace, language: str) -> Path:
    return workspace.root.parent / f"{workspace.root.name}-{language}-deploy"


def validate_translation(source: str, translation: str) -> None:
    """Reject translations that changed placeholders or protected tokens."""
    source_tokens = protected_tokens(source)
    translated_tokens = protected_tokens(translation)
    if source_tokens != translated_tokens:
        raise TranslationError(
            f"protected tokens changed: expected {dict(source_tokens)}, "
            f"got {dict(translated_tokens)}"
        )


def _ignore_names_for(reference_stack: str):
    excluded = set(MIRROR_IGNORE_NAMES)
    if reference_stack == "node-express":
        excluded.discard("node_modules")

    def ignore(directory: str, names: list[str]) -> set[str]:
        if "node_modules" in Path(directory).parts:
            return {
                name
                for name in names
                if name
                in {
                    ".git",
                    ".venv",
                    "venv",
                    "__pycache__",
                    ".pytest_cache",
                    ".ruff_cache",
                    ".mypy_cache",
                }
            }
        return {name for name in names if name in excluded or name.endswith(".egg-info")}

    return ignore


def _generate_tree(
    workspace: Workspace,
    out: Path,
    language: str,
    translations_by_file: dict[str, list[tuple[str, int, int, str]]],
    template_translations: dict[str, dict[str, str]],
    ledger: Ledger,
    config,
) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(
        workspace.root,
        out,
        ignore=_ignore_names_for(config.reference_stack),
        symlinks=True,
    )
    for rel, edits in translations_by_file.items():
        path = out / rel
        source = path.read_text(encoding="utf-8")
        if path.suffix.lower() in SCRIPT_SUFFIXES:
            updated = apply_typescript_translations(source, edits)
        else:
            updated = apply_python_translations(source, edits)
        path.write_text(updated, encoding="utf-8")
    for rel, mapping in template_translations.items():
        path = out / rel
        source = path.read_text(encoding="utf-8")
        path.write_text(
            apply_template_translations(source, mapping, config.reference_stack),
            encoding="utf-8",
        )

    catalog = load_messages(workspace, language)
    locales_dir = out / config.i18n.catalog_dir
    locales_dir.mkdir(parents=True, exist_ok=True)
    payload = {"messages": [{"key": entry.key, "text": entry.text} for entry in catalog.messages]}
    (locales_dir / f"{language}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    mirror_meta = out / ".cognatesync" / "mirror"
    mirror_meta.mkdir(parents=True, exist_ok=True)
    (mirror_meta / "units.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "project_id": ledger.project_id,
                "language": language,
                "units": [unit.model_dump(mode="json") for unit in ledger.units],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def run_mirror(
    workspace: Workspace,
    language: str,
    out_path: Path | None = None,
    engine: TranslationEngine | None = None,
    *,
    use_cache: bool = True,
    cache: AnalysisCache | None = None,
) -> MirrorResult:
    """Generate the L2 mirror for ``language``."""
    config = load_config(workspace)
    if language not in config.target_langs:
        raise ValueError(f"language {language!r} is not in target_langs {config.target_langs}")
    cache = cache or AnalysisCache(workspace, enabled=use_cache)
    source_files = scan_source_files(workspace, config.scan)
    audit_result = run_audit(workspace, cache=cache, source_files=source_files)
    if audit_result.unsupported or audit_result.violations:
        raise AuditBlockedError(audit_result)

    units = collect_units(workspace, cache=cache, source_files=source_files)
    existing = load_ledger_or_empty(workspace, config.project_id)
    outcome = rematch(units, existing, config.project_id)
    ledger = outcome.ledger
    engine = engine or create_engine(config.translation)
    glossary = load_glossary(workspace)
    glossary_pairs = oriented_glossary(glossary, config.source_lang, language)
    override_file = load_overrides(workspace, language, config.project_id)
    overrides = {entry.unit_id: entry.text for entry in override_file.entries}
    try:
        target_catalog = load_messages(workspace, language)
    except FileNotFoundError:
        target_catalog = None
    approved_messages = (
        {
            message.key: message.text
            for message in target_catalog.messages
            if message.status == "approved"
        }
        if target_catalog is not None
        else {}
    )
    context = config.translation.params.get("context")
    context_text = context if isinstance(context, str) else None

    translated = 0
    reused = 0
    review = 0
    overridden = 0
    catalog_approved = 0
    translations_by_file: dict[str, list[tuple[str, int, int, str]]] = {}
    template_translations: dict[str, dict[str, str]] = {}
    message_translations: dict[str, str] = {}
    message_statuses: dict[str, str] = {}

    for unit, entry in outcome.assignments:
        if entry.status == "review-required":
            review += 1
            continue
        translation: str
        if entry.id in overrides:
            override_text = overrides[entry.id]
            validate_translation(unit.text, override_text)
            entry.current_translation = TranslationText(lang=language, text=override_text)
            entry.status = "approved"
            entry.origin = TranslationOrigin(engine="override", cache="hit")
            translation = override_text
            overridden += 1
        elif unit.kind == "message" and unit.message_key in approved_messages:
            approved_text = approved_messages[unit.message_key]
            validate_translation(unit.text, approved_text)
            entry.current_translation = TranslationText(lang=language, text=approved_text)
            entry.status = "approved"
            entry.origin = TranslationOrigin(engine="message-catalog", cache="hit")
            translation = approved_text
            catalog_approved += 1
        elif (
            entry.current_translation is not None
            and entry.current_translation.lang == language
            and entry.current_translation.text
        ):
            translation = entry.current_translation.text
            reused += 1
        else:
            response = engine.translate(
                TranslationRequest(
                    unit_id=entry.id,
                    text=unit.text,
                    source_lang=config.source_lang,
                    target_lang=language,
                    kind=unit.kind,
                    glossary=glossary_pairs,
                    context=context_text,
                )
            )
            validate_translation(unit.text, response.text)
            entry.current_translation = TranslationText(lang=language, text=response.text)
            entry.status = "translated"
            entry.origin = TranslationOrigin(
                model=response.model,
                engine=config.translation.engine,
                config_hash=engine.config_hash(),
                cache="miss",
            )
            translation = response.text
            translated += 1

        if unit.kind in ("comment", "docstring"):
            translations_by_file.setdefault(unit.file, []).append(
                (unit.kind, unit.line, unit.column, translation)
            )
        elif unit.kind in ("template-text", "template-attribute"):
            template_translations.setdefault(unit.file, {})[unit.structure_path] = translation
        elif unit.kind == "message" and unit.message_key:
            message_translations[unit.message_key] = translation
            message_statuses[unit.message_key] = (
                "approved" if entry.status == "approved" else "draft"
            )

    write_ledger(workspace, ledger)

    source_catalog = load_messages(workspace, config.source_lang)
    target_entries: list[MessageEntry] = []
    for message in source_catalog.messages:
        text = message_translations.get(message.key)
        if text is None:
            continue
        target_entries.append(
            MessageEntry(
                key=message.key,
                text=text,
                placeholders=extract_placeholders(text),
                status=message_statuses.get(message.key, "draft"),
            )
        )
    write_messages(
        workspace,
        MessageCatalog(project_id=config.project_id, language=language, messages=target_entries),
    )

    out = Path(out_path) if out_path is not None else default_mirror_path(workspace, language)
    if out.resolve() == workspace.root:
        raise ValueError("mirror output directory must not be the L1 workspace")
    _generate_tree(
        workspace,
        out,
        language,
        translations_by_file,
        template_translations,
        ledger,
        config,
    )
    return MirrorResult(
        language=language,
        mirror_path=out,
        translated=translated,
        reused=reused,
        review_required=review,
        ledger=ledger,
        overridden=overridden,
        catalog_approved=catalog_approved,
    )
