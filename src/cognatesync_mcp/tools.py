"""Agent-mode MCP tool implementations.

All responses are English-only and never expose Japanese mirror assets or
secrets (P4). The tools call the same core functions as the CLI.
"""

from __future__ import annotations

from typing import Any

from cognatesync_core.assets.glossary import load_glossary, lookup
from cognatesync_core.assets.messages import load_messages, write_messages
from cognatesync_core.audit.rules import is_natural_language
from cognatesync_core.audit.runner import exit_code_for, run_audit
from cognatesync_core.config import load_config
from cognatesync_core.ids import is_valid_message_key
from cognatesync_core.langdetect import is_source_language_text
from cognatesync_core.models import MessageEntry
from cognatesync_core.placeholders import extract_placeholders
from cognatesync_core.rules.agents_md import render_block
from cognatesync_core.workspace import Workspace


def _workspace() -> Workspace:
    return Workspace.discover()


def _violation_dict(violation) -> dict[str, Any]:
    return {
        "code": violation.code,
        "file": violation.file,
        "line": violation.line,
        "kind": violation.kind,
        "message": violation.message,
        "suggestion": violation.suggestion,
        "unit_id": violation.unit_id,
    }


def session_start(project_id: str | None = None) -> dict[str, Any]:
    """Return the English rules, glossary, allowed paths, and constraints."""
    workspace = _workspace()
    config = load_config(workspace)
    if project_id and project_id != config.project_id:
        return {"error": f"unknown project id: {project_id}"}
    glossary = load_glossary(workspace)
    terms = [
        {"term": term.source.get(config.source_lang, ""), "identifier": term.identifier or ""}
        for term in glossary.terms
        if term.source.get(config.source_lang)
    ]
    return {
        "project_id": config.project_id,
        "name": config.name,
        "reference_stack": config.reference_stack,
        "workspace_root": str(workspace.root),
        "allowed_paths": [str(workspace.root)],
        "message_function": config.i18n.function,
        "catalog_dir": config.i18n.catalog_dir,
        "glossary": terms,
        "rules": render_block(workspace),
    }


def lookup_term(query: str, context: str = "") -> dict[str, Any]:
    """Return English terms and identifiers (never Japanese assets)."""
    workspace = _workspace()
    config = load_config(workspace)
    glossary = load_glossary(workspace)
    matches = lookup(glossary, query)
    return {
        "query": query,
        "matches": [
            {
                "term": term.source.get(config.source_lang, ""),
                "identifier": term.identifier or "",
                "status": term.status,
            }
            for term in matches
        ],
    }


def classify_string(text: str, kind: str = "") -> dict[str, Any]:
    """Classify a string as translate / skip / review-required."""
    if not text.strip():
        return {"text": text, "classification": "skip", "reason": "empty string"}
    config = load_config(_workspace())
    if not is_source_language_text(text, config.source_lang):
        return {
            "text": text,
            "classification": "review-required",
            "reason": (
                f"text outside {config.source_lang} is not expected in the "
                f"{config.source_lang} source tree"
            ),
        }
    if is_natural_language(text):
        return {
            "text": text,
            "classification": "translate",
            "reason": "natural-language text; use the message catalog and t()",
        }
    return {
        "text": text,
        "classification": "skip",
        "reason": "technical or identifier-like string",
    }


def register_ui_string(text: str, key: str, purpose: str = "") -> dict[str, Any]:
    """Register a new English UI string in the source message catalog."""
    workspace = _workspace()
    config = load_config(workspace)
    if not is_valid_message_key(key):
        return {
            "status": "error",
            "error": "invalid message key; use dot-separated lowercase segments",
        }
    if not is_source_language_text(text, config.source_lang):
        return {
            "status": "error",
            "error": f"source text must be in {config.source_lang}",
        }
    catalog = load_messages(workspace, config.source_lang)
    if any(message.key == key for message in catalog.messages):
        return {"status": "error", "error": f"message key already exists: {key}"}
    entry = MessageEntry(
        key=key,
        text=text,
        placeholders=extract_placeholders(text),
        status="draft",
    )
    catalog.messages.append(entry)
    write_messages(workspace, catalog)
    return {
        "status": "registered",
        "key": key,
        "text": text,
        "placeholders": entry.placeholders,
    }


def audit_working_tree(paths: list[str] | None = None) -> dict[str, Any]:
    """Audit the English source tree and return English violations."""
    workspace = _workspace()
    result = run_audit(workspace)
    code = exit_code_for(result)
    return {
        "passed": code == 0,
        "exit_code": int(code),
        "summary": result.summary(),
        "violations": [_violation_dict(violation) for violation in result.violations],
        "unsupported": [item.model_dump() for item in result.unsupported],
    }


def precommit_check(files: list[str] | None = None) -> dict[str, Any]:
    """Run the fast pre-commit audit."""
    workspace = _workspace()
    result = run_audit(workspace, fast=True)
    code = exit_code_for(result)
    return {
        "passed": code == 0,
        "exit_code": int(code),
        "violations": [_violation_dict(violation) for violation in result.violations],
        "unsupported": [item.model_dump() for item in result.unsupported],
    }


def report_violations(
    unit_ids: list[str] | None = None, files: list[str] | None = None
) -> dict[str, Any]:
    """Return detailed English violation reports, optionally filtered."""
    workspace = _workspace()
    result = run_audit(workspace, fast=True)
    violations = []
    for violation in result.violations:
        if unit_ids and violation.unit_id not in unit_ids:
            continue
        if files and violation.file not in files:
            continue
        violations.append(_violation_dict(violation))
    return {"violations": violations}
