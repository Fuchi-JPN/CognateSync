"""Workspace layout for the ``.cognatesync`` management directory."""

from __future__ import annotations

from pathlib import Path


class WorkspaceError(Exception):
    """Raised when a workspace cannot be found or is invalid."""


class Workspace:
    """Paths of a CognateSync workspace rooted at an L1 repository."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    @property
    def cognatesync_dir(self) -> Path:
        return self.root / ".cognatesync"

    @property
    def config_path(self) -> Path:
        return self.cognatesync_dir / "config.yaml"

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
                return cls(candidate)
        raise WorkspaceError("no .cognatesync/config.yaml found in this directory or its parents")
