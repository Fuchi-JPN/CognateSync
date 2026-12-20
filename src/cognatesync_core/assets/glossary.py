"""Glossary asset load/save and lookup helpers."""

from __future__ import annotations

import hashlib

import yaml

from cognatesync_core.config import canonical_json
from cognatesync_core.models import Glossary, Term
from cognatesync_core.workspace import Workspace


def load_glossary(workspace: Workspace) -> Glossary:
    with workspace.glossary_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return Glossary.model_validate(data)


def write_glossary(workspace: Workspace, glossary: Glossary) -> None:
    with workspace.glossary_path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(glossary.model_dump(), handle, sort_keys=False, allow_unicode=True)


def glossary_hash(glossary: Glossary) -> str:
    return hashlib.sha256(
        canonical_json(glossary.model_dump(mode="json")).encode("utf-8")
    ).hexdigest()


def lookup(glossary: Glossary, query: str) -> list[Term]:
    """Return terms matching ``query`` against source, target, or identifier."""
    needle = query.strip().casefold()
    if not needle:
        return []
    results: list[Term] = []
    for term in glossary.terms:
        haystacks = [*term.source.values(), *term.target.values(), term.identifier or ""]
        if any(needle in value.casefold() for value in haystacks if value):
            results.append(term)
    return results
