"""Message catalog asset load/save helpers."""

from __future__ import annotations

import hashlib

import yaml

from cognatesync_core.config import canonical_json
from cognatesync_core.models import MessageCatalog
from cognatesync_core.workspace import Workspace


def load_messages(workspace: Workspace, lang: str) -> MessageCatalog:
    with workspace.messages_path(lang).open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return MessageCatalog.model_validate(data)


def write_messages(workspace: Workspace, catalog: MessageCatalog) -> None:
    workspace.messages_dir.mkdir(parents=True, exist_ok=True)
    with workspace.messages_path(catalog.language).open("w", encoding="utf-8") as handle:
        yaml.safe_dump(catalog.model_dump(), handle, sort_keys=False, allow_unicode=True)


def messages_hash(catalog: MessageCatalog) -> str:
    return hashlib.sha256(
        canonical_json(catalog.model_dump(mode="json")).encode("utf-8")
    ).hexdigest()
