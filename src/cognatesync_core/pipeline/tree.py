"""Source tree hashing and git provenance helpers."""

from __future__ import annotations

import hashlib
import subprocess

from cognatesync_core.workspace import Workspace

EXCLUDED_TREE_DIRS = {
    ".git",
    ".cognatesync",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "node_modules",
    "dist",
    "build",
}


def source_tree_hash(workspace: Workspace) -> str:
    """Deterministic hash of the L1 source tree (excluding management/vendor dirs)."""
    digest = hashlib.sha256()
    entries: list[tuple[str, bytes]] = []
    for path in sorted(workspace.root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(workspace.root)
        if any(part in EXCLUDED_TREE_DIRS for part in rel.parts):
            continue
        if any(part.endswith(".egg-info") for part in rel.parts):
            continue
        entries.append((rel.as_posix(), path.read_bytes()))
    for name, data in entries:
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(data)
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


def git_head(workspace: Workspace) -> str | None:
    """Return the current git commit hash, or None when not a git repository."""
    if not (workspace.root / ".git").exists():
        return None
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(workspace.root),
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None
