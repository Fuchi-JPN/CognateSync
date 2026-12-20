"""Collect translatable units from the L1 workspace."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from cognatesync_core.assets.messages import load_messages
from cognatesync_core.audit.rules import is_natural_language
from cognatesync_core.audit.runner import discover_source_files
from cognatesync_core.config import load_config
from cognatesync_core.extract.base import text_hash
from cognatesync_core.extract.python_adapter import extract_python
from cognatesync_core.extract.template_select import extract_template_for_stack
from cognatesync_core.extract.typescript_adapter import extract_typescript
from cognatesync_core.models import Glossary
from cognatesync_core.workspace import Workspace

MESSAGE_PATH = ".cognatesync/messages/en.yaml"
_PLACEHOLDER_RE = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")
_JINJA_PLACEHOLDER_RE = re.compile(r"__COGNATESYNC_JINJA_\d+__")
_BACKTICK_RE = re.compile(r"`([^`]+)`")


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


def protected_tokens(text: str) -> Counter[str]:
    """Return placeholders, Jinja placeholders, and backtick code spans."""
    tokens: Counter[str] = Counter()
    tokens.update(_PLACEHOLDER_RE.findall(text))
    tokens.update(_JINJA_PLACEHOLDER_RE.findall(text))
    tokens.update(_BACKTICK_RE.findall(text))
    return tokens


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


def collect_units(workspace: Workspace) -> list[TranslatableUnit]:
    """Collect comments, docstrings, translatable template nodes, and messages."""
    config = load_config(workspace)
    units: list[TranslatableUnit] = []
    python_files, template_files, script_files = discover_source_files(workspace, config.scan)
    if config.reference_stack != "node-express":
        script_files = []
    for path in python_files:
        rel = path.relative_to(workspace.root).as_posix()
        source = path.read_text(encoding="utf-8")
        extraction = extract_python(source, file=rel, i18n_function=config.i18n.function)
        for unit in extraction.units:
            if unit.kind in ("comment", "docstring"):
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
                    )
                )
    for path in template_files:
        rel = path.relative_to(workspace.root).as_posix()
        source = path.read_text(encoding="utf-8")
        extraction = extract_template_for_stack(source, rel, config.reference_stack)
        for unit in extraction.units:
            if unit.kind in ("template-text", "template-attribute") and is_natural_language(
                unit.text
            ):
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
                    )
                )
    for path in script_files:
        rel = path.relative_to(workspace.root).as_posix()
        source = path.read_text(encoding="utf-8")
        extraction = extract_typescript(source, file=rel, i18n_function=config.i18n.function)
        for unit in extraction.units:
            if unit.kind in ("comment", "docstring"):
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
