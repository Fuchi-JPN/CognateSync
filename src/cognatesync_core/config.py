"""Load, save, and hash the project configuration."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import yaml

from cognatesync_core.models import Config
from cognatesync_core.workspace import Workspace


def canonical_json(value: Any) -> str:
    """Deterministic JSON used for hashing."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_config(workspace: Workspace) -> Config:
    workspace.require_initialized()
    with workspace.config_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return Config.model_validate(data)


def write_config(workspace: Workspace, config: Config) -> None:
    workspace.cognatesync_dir.mkdir(parents=True, exist_ok=True)
    with workspace.config_path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(config.model_dump(), handle, sort_keys=False, allow_unicode=True)


def config_hash(config: Config) -> str:
    return hashlib.sha256(
        canonical_json(config.model_dump(mode="json")).encode("utf-8")
    ).hexdigest()
