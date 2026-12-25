"""Workspace layout for the ``.cognatesync`` management directory."""

from __future__ import annotations

from pathlib import Path

import yaml


class WorkspaceError(Exception):
    """Raised when a workspace cannot be found or is invalid."""


class Workspace:
    """Paths of a CognateSync workspace rooted at an L1 repository."""

    def __init__(self, root: Path, *, shared_glossary: Path | None = None):
        self.root = Path(root).resolve()
        self.shared_glossary_path = (
            Path(shared_glossary).resolve() if shared_glossary is not None else None
        )

    @property
    def cognatesync_dir(self) -> Path:
        return self.root / ".cognatesync"

    @property
    def config_path(self) -> Path:
        return self.cognatesync_dir / "config.yaml"

    @property
    def projects_manifest_path(self) -> Path:
        return self.cognatesync_dir / "projects.yaml"

    @property
    def glossary_path(self) -> Path:
        return self.cognatesync_dir / "glossary.yaml"

    @property
    def messages_dir(self) -> Path:
        return self.cognatesync_dir / "messages"

    @property
    def units_dir(self) -> Path:
        return self.cognatesync_dir / "units"

    @property
    def ledger_path(self) -> Path:
        return self.units_dir / "ledger.yaml"

    @property
    def ledger_backup_path(self) -> Path:
        return self.units_dir / "ledger.v1.bak.yaml"

    @property
    def reports_dir(self) -> Path:
        return self.cognatesync_dir / "reports"

    @property
    def manifest_path(self) -> Path:
        return self.cognatesync_dir / "manifest.json"

    def messages_path(self, lang: str) -> Path:
        return self.messages_dir / f"{lang}.yaml"

    @property
    def overrides_dir(self) -> Path:
        return self.cognatesync_dir / "overrides"

    def overrides_path(self, lang: str) -> Path:
        return self.overrides_dir / f"{lang}.yaml"

    @property
    def agents_md_path(self) -> Path:
        return self.root / "AGENTS.md"

    def is_initialized(self) -> bool:
        return self.config_path.is_file()

    def require_initialized(self) -> None:
        if not self.is_initialized():
            raise WorkspaceError(f"not a CognateSync workspace (missing {self.config_path})")

    @classmethod
    def discover(cls, start: Path | None = None) -> Workspace:
        """Find the nearest ancestor directory containing .cognatesync/config.yaml."""
        current = (Path(start) if start is not None else Path.cwd()).resolve()
        for candidate in (current, *current.parents):
            if (candidate / ".cognatesync" / "config.yaml").is_file():
                workspace = cls(candidate)
                shared = _manifest_shared_glossary(candidate)
                if shared is not None:
                    workspace.shared_glossary_path = shared
                return workspace
        raise WorkspaceError("no .cognatesync/config.yaml found in this directory or its parents")


def _manifest_shared_glossary(workspace_root: Path) -> Path | None:
    """Return the monorepo shared glossary for a package workspace, if any."""
    resolved = workspace_root.resolve()
    for ancestor in resolved.parents:
        manifest_path = ancestor / ".cognatesync" / "projects.yaml"
        if not manifest_path.is_file():
            continue
        try:
            data = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            return None
        if not isinstance(data, dict):
            return None
        relative = resolved.relative_to(ancestor).as_posix()
        projects = data.get("projects") or []
        if not isinstance(projects, list):
            return None
        matched = any(
            isinstance(project, dict)
            and str(project.get("path", "")).replace("\\", "/").strip("/") == relative
            for project in projects
        )
        if not matched:
            continue
        shared = data.get("shared_glossary", ".cognatesync/glossary.yaml")
        if shared in (None, ""):
            return None
        candidate = (ancestor / str(shared)).resolve()
        try:
            candidate.relative_to(ancestor.resolve())
        except ValueError:
            return None
        return candidate if candidate.is_file() else None
    return None
