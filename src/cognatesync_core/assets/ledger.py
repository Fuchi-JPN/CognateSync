"""Translation unit ledger load/save and hashing."""

from __future__ import annotations

import hashlib
import os

import yaml

from cognatesync_core.config import canonical_json
from cognatesync_core.models import Ledger
from cognatesync_core.workspace import Workspace


def load_ledger(workspace: Workspace) -> Ledger:
    with workspace.ledger_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return Ledger.model_validate(data)


def load_ledger_or_empty(workspace: Workspace, project_id: str) -> Ledger:
    if not workspace.ledger_path.is_file():
        return Ledger(project_id=project_id)
    return load_ledger(workspace)


def write_ledger(workspace: Workspace, ledger: Ledger) -> None:
    workspace.units_dir.mkdir(parents=True, exist_ok=True)
    temporary = workspace.ledger_path.with_suffix(
        workspace.ledger_path.suffix + f".{os.getpid()}.tmp"
    )
    with temporary.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(ledger.model_dump(), handle, sort_keys=False, allow_unicode=True)
    os.replace(temporary, workspace.ledger_path)


def ledger_hash(ledger: Ledger) -> str:
    return hashlib.sha256(
        canonical_json(ledger.model_dump(mode="json")).encode("utf-8")
    ).hexdigest()
