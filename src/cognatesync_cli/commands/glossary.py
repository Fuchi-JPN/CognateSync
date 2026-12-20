"""``cognatesync glossary`` commands."""

from __future__ import annotations

import click
from pydantic import ValidationError

from cognatesync_cli.commands.common import emit, fail, get_workspace
from cognatesync_core.assets.glossary import load_glossary, lookup, write_glossary
from cognatesync_core.assets.messages import load_messages, write_messages
from cognatesync_core.audit.runner import discover_source_files
from cognatesync_core.config import load_config
from cognatesync_core.extract.python_adapter import extract_python
from cognatesync_core.extract.template_select import extract_template_for_stack
from cognatesync_core.extract.typescript_adapter import extract_typescript
from cognatesync_core.ids import new_id
from cognatesync_core.models import MessageEntry, Term
from cognatesync_core.placeholders import extract_placeholders
from cognatesync_core.report.schemas import ExitCode, make_result


@click.group(name="glossary")
def glossary_group() -> None:
    """Inspect and update glossary terms and message catalog entries."""


@glossary_group.command("lookup")
@click.argument("query")
@click.option("--json", "as_json", is_flag=True)
def lookup_cmd(query: str, as_json: bool) -> None:
    """Look up terms by English term, Japanese term, or identifier."""
    workspace = get_workspace()
    try:
        glossary = load_glossary(workspace)
    except (ValidationError, OSError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    matches = lookup(glossary, query)
    payload = make_result(
        "glossary.lookup",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"matches": len(matches)},
        data={"matches": [term.model_dump() for term in matches]},
    )
    lines = [
        f"{term.source.get('en', '')} -> {term.target.get('ja', '')} "
        f"({term.identifier or '-'}) [{term.status}]"
        for term in matches
    ] or ["no matches"]
    emit(payload, as_json, "\n".join(lines))


@glossary_group.command("add-term")
@click.option("--en", "en", required=True, help="English term.")
@click.option("--ja", "ja", default=None, help="Japanese term.")
@click.option("--identifier", "identifier", default=None, help="Identifier name.")
@click.option("--note", "note", default=None)
@click.option(
    "--status",
    type=click.Choice(["draft", "approved", "review-required"]),
    default="draft",
)
@click.option("--json", "as_json", is_flag=True)
def add_term_cmd(
    en: str,
    ja: str | None,
    identifier: str | None,
    note: str | None,
    status: str,
    as_json: bool,
) -> None:
    """Add a glossary term."""
    workspace = get_workspace()
    try:
        glossary = load_glossary(workspace)
        term = Term(
            id=new_id("term"),
            source={"en": en},
            target={"ja": ja} if ja else {},
            identifier=identifier,
            status=status,
            note=note,
        )
        glossary.terms.append(term)
        write_glossary(workspace, glossary)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    payload = make_result(
        "glossary.add-term",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"added": term.id},
        data={"term": term.model_dump()},
    )
    emit(payload, as_json, f"added term {term.id}")


@glossary_group.command("add-message")
@click.option("--key", "key", required=True, help="Message key (dot-separated).")
@click.option("--text", "text", required=True, help="English source text.")
@click.option(
    "--status",
    type=click.Choice(["draft", "approved", "review-required"]),
    default="draft",
)
@click.option("--json", "as_json", is_flag=True)
def add_message_cmd(key: str, text: str, status: str, as_json: bool) -> None:
    """Add a message to the source-language catalog."""
    workspace = get_workspace()
    try:
        config = load_config(workspace)
        catalog = load_messages(workspace, config.source_lang)
        if any(message.key == key for message in catalog.messages):
            fail(f"message key already exists: {key}", ExitCode.INPUT_ERROR)
        entry = MessageEntry(
            key=key,
            text=text,
            placeholders=extract_placeholders(text),
            status=status,
        )
        catalog.messages.append(entry)
        write_messages(workspace, catalog)
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    payload = make_result(
        "glossary.add-message",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"added": key},
        data={"message": entry.model_dump()},
    )
    emit(payload, as_json, f"added message {key}")


@glossary_group.command("list")
@click.option("--json", "as_json", is_flag=True)
def list_cmd(as_json: bool) -> None:
    """List glossary terms and source-language messages."""
    workspace = get_workspace()
    try:
        glossary = load_glossary(workspace)
        config = load_config(workspace)
        catalog = load_messages(workspace, config.source_lang)
    except (ValidationError, OSError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    payload = make_result(
        "glossary.list",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={"terms": len(glossary.terms), "messages": len(catalog.messages)},
        data={
            "terms": [term.model_dump() for term in glossary.terms],
            "messages": [message.model_dump() for message in catalog.messages],
        },
    )
    lines = ["terms:"]
    lines += [
        f"  {term.source.get('en', '')} ({term.identifier or '-'})" for term in glossary.terms
    ]
    lines.append("messages:")
    lines += [f"  {message.key}" for message in catalog.messages]
    emit(payload, as_json, "\n".join(lines))


@glossary_group.command("extract")
@click.option("--json", "as_json", is_flag=True)
def extract_cmd(as_json: bool) -> None:
    """Report message keys used in source versus the source catalog."""
    workspace = get_workspace()
    try:
        config = load_config(workspace)
        catalog = load_messages(workspace, config.source_lang)
        python_files, template_files, script_files = discover_source_files(
            workspace, config.scan
        )
        if config.reference_stack != "node-express":
            script_files = []
    except (ValidationError, OSError, ValueError) as exc:
        fail(str(exc), ExitCode.INPUT_ERROR)
    used: set[str] = set()
    dynamic: list[dict] = []
    for path in python_files:
        rel = path.relative_to(workspace.root).as_posix()
        extraction = extract_python(
            path.read_text(encoding="utf-8"), file=rel, i18n_function=config.i18n.function
        )
        for usage in extraction.message_keys:
            if usage.dynamic:
                dynamic.append({"file": rel, "line": usage.line})
            elif usage.key:
                used.add(usage.key)
    for path in template_files:
        rel = path.relative_to(workspace.root).as_posix()
        extraction = extract_template_for_stack(
            path.read_text(encoding="utf-8"), rel, config.reference_stack
        )
        for usage in extraction.message_keys:
            if usage.key:
                used.add(usage.key)
    for path in script_files:
        rel = path.relative_to(workspace.root).as_posix()
        extraction = extract_typescript(
            path.read_text(encoding="utf-8"), file=rel, i18n_function=config.i18n.function
        )
        for usage in extraction.message_keys:
            if usage.dynamic:
                dynamic.append({"file": rel, "line": usage.line})
            elif usage.key:
                used.add(usage.key)
    keys = {message.key for message in catalog.messages}
    missing = sorted(used - keys)
    unused = sorted(keys - used)
    payload = make_result(
        "glossary.extract",
        status="ok",
        exit_code=int(ExitCode.SUCCESS),
        summary={
            "used": len(used),
            "missing": len(missing),
            "unused": len(unused),
            "dynamic": len(dynamic),
        },
        data={
            "used": sorted(used),
            "missing": missing,
            "unused": unused,
            "dynamic": dynamic,
        },
    )
    lines = [
        f"used keys: {len(used)}, missing: {len(missing)}, "
        f"unused: {len(unused)}, dynamic: {len(dynamic)}"
    ]
    lines += [f"missing: {key}" for key in missing]
    lines += [f"unused: {key}" for key in unused]
    emit(payload, as_json, "\n".join(lines))
