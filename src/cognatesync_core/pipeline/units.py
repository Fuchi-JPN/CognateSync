"""Collect translatable units from the L1 workspace."""

from __future__ import annotations

from dataclasses import dataclass

from cognatesync_core.analysis import AnalysisCache, extract_source_file
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.audit.rules import is_natural_language
from cognatesync_core.config import load_config
from cognatesync_core.discovery import SourceFiles, scan_source_files
from cognatesync_core.extract.base import text_hash
from cognatesync_core.models import Glossary
from cognatesync_core.translate.context import (
    surrounding_context,
    symbol_for,
)
from cognatesync_core.workspace import Workspace

MESSAGE_PATH = ".cognatesync/messages/en.yaml"


@dataclass(frozen=True)
class TranslatableUnit:
    kind: str
    file: str
    line: int
    column: int
    text: str
    source_hash: str
    structure_path: str
    message_key: str | None = None
    explicit_id: str | None = None
    symbol: str | None = None
    surrounding: str | None = None


def oriented_glossary(
    glossary: Glossary, source_lang: str, target_lang: str
) -> list[dict[str, str]]:
    """Build glossary pairs for the given translation direction."""
    pairs: list[dict[str, str]] = []
    for term in glossary.terms:
        if source_lang in term.source and target_lang in term.target:
            source, target = term.source[source_lang], term.target[target_lang]
        elif target_lang in term.source and source_lang in term.target:
            source, target = term.target[source_lang], term.source[target_lang]
        else:
            continue
        if source and target:
            pairs.append({"source": source, "target": target})
    return pairs


def collect_units(
    workspace: Workspace,
    *,
    use_cache: bool = True,
    cache: AnalysisCache | None = None,
    source_files: SourceFiles | None = None,
) -> list[TranslatableUnit]:
    """Collect comments, docstrings, translatable template nodes, and messages."""
    config = load_config(workspace)
    cache = cache or AnalysisCache(workspace, enabled=use_cache)
    units: list[TranslatableUnit] = []
    source_files = source_files or scan_source_files(workspace, config.scan)
    python_files, template_files, script_files = (
        source_files.python,
        source_files.template,
        source_files.script,
    )
    context_lines = config.translation.context_lines
    context_max_chars = config.translation.context_max_chars

    def context_for(source: str, line: int) -> tuple[str | None, str | None]:
        if context_lines <= 0:
            return None, None
        lines = source.splitlines()
        return (
            symbol_for(lines, line),
            surrounding_context(
                lines,
                line,
                context_lines=context_lines,
                max_chars=context_max_chars,
            ),
        )

    for path in python_files:
        rel = path.relative_to(workspace.root).as_posix()
        source = path.read_text(encoding="utf-8")
        extraction = extract_source_file(
            workspace, path, config, cache, source=source
        )
        for unit in extraction.units:
            if unit.kind in ("comment", "docstring"):
                symbol, surrounding = context_for(source, unit.line)
                units.append(
                    TranslatableUnit(
                        kind=unit.kind,
                        file=rel,
                        line=unit.line,
                        column=unit.column,
                        text=unit.text,
                        source_hash=unit.source_hash,
                        structure_path=unit.structure_path or "",
                        explicit_id=unit.unit_id,
                        symbol=symbol,
                        surrounding=surrounding,
                    )
                )
    for path in template_files:
        rel = path.relative_to(workspace.root).as_posix()
        source = path.read_text(encoding="utf-8")
        extraction = extract_source_file(
            workspace, path, config, cache, source=source
        )
        for unit in extraction.units:
            if unit.kind in ("script-comment", "script-docstring"):
                collect = True
            elif unit.kind in ("template-text", "template-attribute", "script-string"):
                collect = is_natural_language(unit.text)
            else:
                collect = False
            if collect:
                symbol, surrounding = context_for(source, unit.line)
                units.append(
                    TranslatableUnit(
                        kind=unit.kind,
                        file=rel,
                        line=unit.line,
                        column=unit.column,
                        text=unit.text,
                        source_hash=unit.source_hash,
                        structure_path=unit.structure_path or "",
                        explicit_id=unit.unit_id,
                        symbol=symbol,
                        surrounding=surrounding,
                    )
                )
    for path in script_files:
        rel = path.relative_to(workspace.root).as_posix()
        source = path.read_text(encoding="utf-8")
        extraction = extract_source_file(
            workspace, path, config, cache, source=source
        )
        for unit in extraction.units:
            if unit.kind in ("comment", "docstring"):
                collect = True
            elif unit.kind == "jsx-text":
                collect = is_natural_language(unit.text)
            else:
                collect = False
            if collect:
                symbol, surrounding = context_for(source, unit.line)
                units.append(
                    TranslatableUnit(
                        kind=unit.kind,
                        file=rel,
                        line=unit.line,
                        column=unit.column,
                        text=unit.text,
                        source_hash=unit.source_hash,
                        structure_path=unit.structure_path or "",
                        explicit_id=unit.unit_id,
                        symbol=symbol,
                        surrounding=surrounding,
                    )
                )
    try:
        catalog = load_messages(workspace, config.source_lang)
    except FileNotFoundError:
        catalog = None
    if catalog is not None:
        for message in catalog.messages:
            units.append(
                TranslatableUnit(
                    kind="message",
                    file=MESSAGE_PATH,
                    line=0,
                    column=0,
                    text=message.text,
                    source_hash=text_hash(message.text),
                    structure_path=f"message/{message.key}",
                    message_key=message.key,
                )
            )
    return units
