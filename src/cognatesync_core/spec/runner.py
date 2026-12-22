"""Translate a specification into source-language implementation instructions.

M2 minimal implementation:
- markdown structure is preserved (headings, lists, code fences)
- quoted messages are registered in the message catalogs
- optional term definitions are added to the glossary
- the 11 required instruction headings are emitted; sections without a direct
  source mapping point to Functional requirements (full synthesis is future work)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from cognatesync_core.assets.glossary import load_glossary, write_glossary
from cognatesync_core.assets.messages import load_messages, write_messages
from cognatesync_core.config import load_config
from cognatesync_core.ids import new_id
from cognatesync_core.langdetect import contains_target_language
from cognatesync_core.models import MessageCatalog, MessageEntry, Term
from cognatesync_core.pipeline.units import oriented_glossary
from cognatesync_core.placeholders import extract_placeholders
from cognatesync_core.translate.engine import (
    TranslationEngine,
    TranslationError,
    TranslationRequest,
    create_engine,
    translate_with_retry,
)
from cognatesync_core.workspace import Workspace

_QUOTED_PATTERNS = (
    re.compile(r"「([^「」\n]{1,200})」"),
    re.compile(r"『([^『』\n]{1,200})』"),
    re.compile(r"“([^“”\n]{1,200})”"),
)
_INLINE_CODE_RE = re.compile(r"(`[^`\n]+`)")
_LIST_RE = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)(.*)$")
_HEADING_RE = re.compile(r"^(#{1,6}\s+)(.*)$")
_FENCE_RE = re.compile(r"^\s*```")
_SCOPE_HEADING_RE = re.compile(r"^#{1,6}\s+.*(scope|non-goal|out of scope)", re.IGNORECASE)

_LANGUAGE_NAMES = {
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "fr": "French",
    "de": "German",
    "es": "Spanish",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "zh": "Chinese",
    "ru": "Russian",
    "el": "Greek",
    "th": "Thai",
    "ar": "Arabic",
    "he": "Hebrew",
    "hi": "Hindi",
}


@dataclass
class SpecResult:
    output_path: Path
    translated_blocks: int
    messages_added: int
    terms_added: int
    pruned: int = 0
    pruned_keys: list[str] = field(default_factory=list)
    messages: list[dict[str, str]] = field(default_factory=list)
    terms: list[dict[str, str]] = field(default_factory=list)


def _translate_preserving_code(text: str, translate) -> str:
    """Translate text while keeping inline code spans (backticks) unchanged."""
    out: list[str] = []
    for part in _INLINE_CODE_RE.split(text):
        if not part:
            continue
        if part.startswith("`") and part.endswith("`"):
            out.append(part)
        elif part.strip():
            out.append(translate(part, "document"))
        else:
            out.append(part)
    return "".join(out)


def _translate_markdown(source: str, translate) -> tuple[str, int]:
    lines = source.splitlines()
    out: list[str] = []
    counter = 0
    in_fence = False
    paragraph: list[str] = []

    def flush_paragraph() -> None:
        nonlocal paragraph, counter
        if not paragraph:
            return
        text = " ".join(part.strip() for part in paragraph if part.strip())
        paragraph = []
        if text:
            out.append(_translate_preserving_code(text, translate))
            counter += 1

    for line in lines:
        if _FENCE_RE.match(line):
            flush_paragraph()
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence:
            out.append(line)
            continue
        if not line.strip():
            flush_paragraph()
            out.append("")
            continue
        heading = _HEADING_RE.match(line)
        if heading:
            flush_paragraph()
            out.append(
                heading.group(1) + _translate_preserving_code(heading.group(2).strip(), translate)
            )
            counter += 1
            continue
        item = _LIST_RE.match(line)
        if item:
            flush_paragraph()
            out.append(item.group(1) + _translate_preserving_code(item.group(2).strip(), translate))
            counter += 1
            continue
        paragraph.append(line)
    flush_paragraph()
    return "\n".join(out).rstrip() + "\n", counter


def _extract_messages(source: str, language: str) -> list[str]:
    found: list[str] = []
    for pattern in _QUOTED_PATTERNS:
        for match in pattern.finditer(source):
            text = match.group(1).strip()
            if (
                text
                and contains_target_language(text, language)
                and text not in found
            ):
                found.append(text)
    return found


def _scope_text(translated: str) -> str:
    lines = translated.splitlines()
    collected: list[str] = []
    capturing = False
    level = 0
    for line in lines:
        heading = _HEADING_RE.match(line)
        if heading:
            if capturing and len(heading.group(1).strip()) <= level:
                capturing = False
            if _SCOPE_HEADING_RE.match(line):
                capturing = True
                level = len(heading.group(1).strip())
                collected.append(line)
            continue
        if capturing:
            collected.append(line)
    text = "\n".join(collected).strip()
    return text or "See Functional requirements."


def _load_terms_file(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return list(data.get("terms", []))
    if isinstance(data, list):
        return data
    raise ValueError("terms file must contain a 'terms' list")


def run_spec(
    workspace: Workspace,
    input_path: Path,
    *,
    out_path: Path | None = None,
    language: str | None = None,
    terms_path: Path | None = None,
    engine: TranslationEngine | None = None,
    prune: bool = False,
) -> SpecResult:
    """Translate a spec and update the message/term assets."""
    config = load_config(workspace)
    source_lang = language or (config.target_langs[0] if config.target_langs else "ja")
    target_lang = config.source_lang
    source_name = _LANGUAGE_NAMES.get(source_lang, source_lang.upper())
    target_name = _LANGUAGE_NAMES.get(target_lang, target_lang.upper())
    if source_lang == target_lang:
        raise ValueError("spec source and target languages must differ")
    engine = engine or create_engine(config.translation)
    glossary = load_glossary(workspace)
    glossary_pairs = oriented_glossary(glossary, source_lang, target_lang)
    input_path = Path(input_path)
    source_text = input_path.read_text(encoding="utf-8")

    def translate(text: str, kind: str) -> str:
        if not contains_target_language(text, source_lang):
            return text
        response = translate_with_retry(
            engine,
            TranslationRequest(
                unit_id="spec",
                text=text,
                source_lang=source_lang,
                target_lang=target_lang,
                kind=kind,
                glossary=glossary_pairs,
            ),
            config.translation.retry,
        )
        if set(extract_placeholders(text)) != set(extract_placeholders(response.text)):
            raise TranslationError(
                f"protected tokens changed while translating {kind}: {text[:40]!r}"
            )
        return response.text

    translated_spec, block_count = _translate_markdown(source_text, translate)

    try:
        en_catalog = load_messages(workspace, config.source_lang)
    except FileNotFoundError:
        en_catalog = MessageCatalog(project_id=config.project_id, language=config.source_lang)
    try:
        target_catalog = load_messages(workspace, source_lang)
    except FileNotFoundError:
        target_catalog = MessageCatalog(project_id=config.project_id, language=source_lang)

    by_target_text = {message.text: message.key for message in target_catalog.messages}
    existing_keys = {message.key for message in en_catalog.messages} | {
        message.key for message in target_catalog.messages
    }
    messages_added = 0
    messages_out: list[dict[str, str]] = []
    counter = 1
    for spec_text in _extract_messages(source_text, source_lang):
        key = by_target_text.get(spec_text)
        if key is None:
            en_text = translate(spec_text, "message")
            while f"spec.message.m{counter:03d}" in existing_keys:
                counter += 1
            key = f"spec.message.m{counter:03d}"
            existing_keys.add(key)
            en_catalog.messages.append(
                MessageEntry(
                    key=key,
                    text=en_text,
                    placeholders=extract_placeholders(en_text),
                    status="draft",
                )
            )
            target_catalog.messages.append(
                MessageEntry(
                    key=key,
                    text=spec_text,
                    placeholders=extract_placeholders(spec_text),
                    status="approved",
                )
            )
            by_target_text[spec_text] = key
            messages_added += 1
        else:
            en_entry = next((m for m in en_catalog.messages if m.key == key), None)
            en_text = en_entry.text if en_entry is not None else ""
        messages_out.append(
            {"key": key, source_lang: spec_text, target_lang: en_text}
        )
    pruned_keys: list[str] = []
    if prune:
        current_source = {item[source_lang] for item in messages_out}
        stale_keys = {
            message.key
            for message in target_catalog.messages
            if message.key.startswith("spec.message.")
            and message.text not in current_source
        }
        if stale_keys:
            pruned_keys = sorted(stale_keys)
            en_catalog.messages = [
                message for message in en_catalog.messages if message.key not in stale_keys
            ]
            target_catalog.messages = [
                message for message in target_catalog.messages if message.key not in stale_keys
            ]
    if messages_added or pruned_keys:
        write_messages(workspace, en_catalog)
        write_messages(workspace, target_catalog)

    terms_added = 0
    terms_out: list[dict[str, str]] = []
    if terms_path is not None:
        existing_pairs = {
            (term.source.get(target_lang), term.target.get(source_lang))
            for term in glossary.terms
        }
        changed = False
        for item in _load_terms_file(Path(terms_path)):
            source_term = str(item.get(source_lang, "")).strip()
            target_term = str(item.get(target_lang, "")).strip()
            if not source_term or not target_term:
                raise ValueError(
                    f"terms entries require {source_lang} and {target_lang}"
                )
            if (target_term, source_term) in existing_pairs:
                terms_out.append(
                    {source_lang: source_term, target_lang: target_term}
                )
                continue
            glossary.terms.append(
                Term(
                    id=new_id("term"),
                    source={target_lang: target_term},
                    target={source_lang: source_term},
                    identifier=item.get("identifier"),
                    status="draft",
                    note=item.get("note"),
                )
            )
            existing_pairs.add((target_term, source_term))
            terms_added += 1
            changed = True
            terms_out.append(
                {source_lang: source_term, target_lang: target_term}
            )
        if changed:
            write_glossary(workspace, glossary)

    message_lines = [
        f"- `{item['key']}`: {item[target_lang]}" for item in messages_out
    ] or [
        "(No messages were extracted from the specification.)"
    ]
    if config.reference_stack == "node-express":
        structure_lines = [
            "- Express 5 + Nunjucks 3 + TypeScript (strict; module/moduleResolution nodenext, commonjs).",
            "- Source in src/ (app.ts, i18n.ts), templates in src/templates/, tests in tests/.",
            "- Compile with `tsc -p tsconfig.json` (output to dist/).",
        ]
        test_lines = [
            "- Provide tests under tests/ using node:test (TypeScript).",
            "- Add tests/gui.test.ts that verifies the "
            f"{source_name} UI when COGNATESYNC_LANG={source_lang}.",
            "- Build/test command: `tsc -p tsconfig.json && node --test dist/tests/*.test.js`.",
            "- Tests must pass with "
            f"COGNATESYNC_LANG={target_lang} and COGNATESYNC_LANG={source_lang}.",
            '- Compare message text via t("key"); escape it when asserting against HTML '
            "(translations may contain apostrophes or ampersands).",
            "- Nunjucks treats empty arrays as truthy; use {% if items|length > 0 %} "
            "instead of {% if items %}.",
            "- Add stable data-testid attributes to interactive elements and a JSON "
            "state endpoint for games/automation.",
        ]
    else:
        structure_lines = [
            "- Flask 3 + Jinja2 3 + pytest (Python 3.12).",
            "- App package in app/ with templates in app/templates/, tests in tests/.",
            "- Message lookup via t(key) and locales/{lang}.json.",
        ]
        test_lines = [
            "- Provide tests under tests/ using pytest.",
            "- Add tests/test_gui.py that verifies the "
            f"{source_name} UI when COGNATESYNC_LANG={source_lang}.",
            "- Build/test command: `python -m pytest -q tests`.",
            "- Tests must pass with "
            f"COGNATESYNC_LANG={target_lang} and COGNATESYNC_LANG={source_lang}.",
            '- Compare message text via t("key"); when asserting against HTML, escape it '
            "with markupsafe.escape (translations may contain apostrophes or ampersands).",
            "- Do not depend on whether error responses are plain text or rendered templates.",
            "- Add stable data-testid attributes to interactive elements and a JSON "
            "state endpoint for games/automation.",
        ]
    lines = [
        f"# Implementation Instructions ({target_name})",
        "",
        f"Generated by CognateSync from `{input_path.name}`. "
        f"Reference stack: `{config.reference_stack}`.",
        "",
        "## Scope and non-goals",
        "",
        _scope_text(translated_spec),
        "",
        "## Functional requirements",
        "",
        translated_spec.rstrip(),
        "",
        "## Screens and navigation",
        "",
        "See Functional requirements.",
        "",
        "## Data model",
        "",
        "See Functional requirements.",
        "",
        "## Application structure",
        "",
        f"- Reference stack: {config.reference_stack}",
        f'- Message function: `{config.i18n.function}("key")`',
        f"- Runtime catalogs: `{config.i18n.catalog_dir}/{{lang}}.json`",
        *structure_lines,
        "",
        "## Localization architecture",
        "",
        f"- Work only in the {target_name} source tree (L1).",
        '- Use the message catalog and t("key") for every user-visible message.',
        "- Never hard-code user-facing text.",
        "- Do not translate identifiers, paths, URLs, SQL, or protocol values.",
        f"- Comments and docstrings must be in {target_name}.",
        "",
        "## Message catalog references",
        "",
        *message_lines,
        "",
        "## Comment and docstring rules",
        "",
        f"- Write all comments and docstrings in {target_name}.",
        "- Keep identifiers consistent with the glossary.",
        "",
        "## Validation and error handling",
        "",
        "See Functional requirements.",
        "",
        "## Tests and acceptance checks",
        "",
        *test_lines,
        "See Functional requirements for acceptance conditions.",
        "",
        "## CognateSync packaging requirements",
        "",
        "- Do not edit localized mirrors or deployment trees.",
        "- Run `cognatesync audit` and `cognatesync gate --stage precommit` before committing.",
        "- Keep AGENTS.md up to date via `cognatesync rules`.",
        "",
    ]
    output = (
        Path(out_path) if out_path is not None else workspace.root / "docs" / "instructions.en.md"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")
    return SpecResult(
        output_path=output,
        translated_blocks=block_count,
        messages_added=messages_added,
        terms_added=terms_added,
        pruned=len(pruned_keys),
        pruned_keys=pruned_keys,
        messages=messages_out,
        terms=terms_out,
    )
