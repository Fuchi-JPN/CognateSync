"""Shared analysis context for verification checks."""

from __future__ import annotations

from cognatesync_core.analysis import AnalysisCache, load_ledger_with_cache
from cognatesync_core.assets.glossary import load_glossary
from cognatesync_core.assets.messages import load_messages
from cognatesync_core.audit.runner import run_audit
from cognatesync_core.config import load_config
from cognatesync_core.discovery import SourceFiles, scan_source_files
from cognatesync_core.models import (
    Glossary,
    Ledger,
    LedgerUnit,
    MessageCatalog,
)
from cognatesync_core.pipeline.rematch import rematch
from cognatesync_core.pipeline.units import TranslatableUnit, collect_units
from cognatesync_core.workspace import Workspace


class AnalysisContext:
    """Compute source analysis once and share it across V1-V4."""

    def __init__(
        self,
        workspace: Workspace,
        *,
        use_cache: bool = True,
        cache: AnalysisCache | None = None,
    ) -> None:
        self.workspace = workspace
        self.config = load_config(workspace)
        self.cache = cache or AnalysisCache(workspace, enabled=use_cache)
        self._source_files: SourceFiles | None = None
        self._audit_result = None
        self._units: list[TranslatableUnit] | None = None
        self._assignments: list[tuple[TranslatableUnit, LedgerUnit]] | None = None
        self._glossary: Glossary | None = None
        self._messages: dict[str, MessageCatalog] = {}
        self._ledger: Ledger | None = None

    @property
    def source_files(self) -> SourceFiles:
        if self._source_files is None:
            self._source_files = scan_source_files(self.workspace, self.config.scan)
        return self._source_files

    @property
    def glossary(self) -> Glossary:
        if self._glossary is None:
            self._glossary = load_glossary(self.workspace)
        return self._glossary

    def messages(self, language: str) -> MessageCatalog:
        if language not in self._messages:
            self._messages[language] = load_messages(self.workspace, language)
        return self._messages[language]

    @property
    def ledger(self) -> Ledger:
        if self._ledger is None:
            self._ledger = load_ledger_with_cache(
                self.workspace, self.config.project_id, self.cache
            )
        return self._ledger

    @property
    def audit_result(self):
        if self._audit_result is None:
            self._audit_result = run_audit(
                self.workspace,
                fast=True,
                cache=self.cache,
                source_files=self.source_files,
            )
        return self._audit_result

    @property
    def units(self) -> list[TranslatableUnit]:
        if self._units is None:
            self._units = collect_units(
                self.workspace,
                cache=self.cache,
                source_files=self.source_files,
            )
        return self._units

    @property
    def assignments(self) -> list[tuple[TranslatableUnit, LedgerUnit]]:
        if self._assignments is None:
            outcome = rematch(self.units, self.ledger, self.config.project_id)
            self._assignments = outcome.assignments
        return self._assignments
