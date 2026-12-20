"""Source tree hashing and git provenance helpers."""

from __future__ import annotations

import hashlib
import subprocess

from cognatesync_core.discovery import (
    ALWAYS_EXCLUDED_DIRS,
    DEFAULT_EXCLUDED_DIRS,
    iter_workspace_files,
)
from cognatesync_core.models import ScanConfig
from cognatesync_core.workspace import Workspace

# Kept for backwards compatibility with callers that imported the old constant.
EXCLUDED_TREE_DIRS = ALWAYS_EXCLUDED_DIRS | DEFAULT_EXCLUDED_DIRS


def source_tree_hash(workspace: Workspace, scan: ScanConfig | None = None) -> str:
    """Deterministic hash of the L1 source tree (excluding management/vendor dirs)."""
    digest = hashlib.sha256()
    # Keep the provenance hash compatible with existing manifests: .gitignore
    # and scan.include affect audit targets, not the L1 tree provenance. Explicit
    # scan.exclude entries are still honored so users can scope generated output.
    for path in iter_workspace_files(
        workspace,
        scan,
        apply_gitignore=False,
        apply_include=False,
    ):
        name = path.relative_to(workspace.root).as_posix()
        data = path.read_bytes()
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
