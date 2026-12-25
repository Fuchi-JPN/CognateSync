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
    glossary = Glossary.model_validate(data)
    shared_path = workspace.shared_glossary_path
    if (
        shared_path is None
        or not shared_path.is_file()
        or shared_path.resolve() == workspace.glossary_path.resolve()
    ):
        return glossary
    with shared_path.open(encoding="utf-8") as handle:
        shared_data = yaml.safe_load(handle)
    shared = Glossary.model_validate(shared_data)
    seen_ids = {term.id for term in glossary.terms}
    merged_terms = list(glossary.terms)
    for term in shared.terms:
        if term.id not in seen_ids:
            merged_terms.append(term)
            seen_ids.add(term.id)
    return glossary.model_copy(update={"terms": merged_terms})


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
