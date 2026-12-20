"""Per-file extraction and structure caching for analysis runs."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from cognatesync_core import __version__
from cognatesync_core.assets.ledger import load_ledger
from cognatesync_core.discovery import SCRIPT_SUFFIXES, TEMPLATE_SUFFIXES
from cognatesync_core.extract.base import ExtractionResult
from cognatesync_core.extract.python_adapter import extract_python
from cognatesync_core.extract.template_select import extract_template_for_stack
from cognatesync_core.extract.typescript_adapter import extract_typescript
from cognatesync_core.models import Config, Ledger
from cognatesync_core.workspace import Workspace

CACHE_VERSION = f"{__version__}:analysis-1"


def text_content_hash(text: str) -> str:
    """Return the content hash used by extraction and structure caches."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def adapter_key_for(path: Path, config: Config) -> str:
    """Return the cache key fragment for the adapter and relevant config."""
    suffix = path.suffix.lower()
    if path.suffix == ".py":
        return f"python:{config.i18n.function}:{CACHE_VERSION}"
    if suffix in TEMPLATE_SUFFIXES:
        return f"template:{config.reference_stack}:{CACHE_VERSION}"
    if suffix in SCRIPT_SUFFIXES:
        return f"typescript:{config.i18n.function}:{CACHE_VERSION}"
    return f"unknown:{suffix}:{CACHE_VERSION}"


class AnalysisCache:
    """File-backed cache under ``.cognatesync/cache``.

    Extraction entries are keyed by relative path and adapter key, and are
    validated against the content hash and cache version on read. Structure
    entries are content-addressed and shared across L1 and L2.
    """

    def __init__(
        self,
        workspace: Workspace,
        *,
        enabled: bool = True,
        cache_version: str = CACHE_VERSION,
    ) -> None:
        self.workspace = workspace
        self.enabled = enabled
        self.cache_version = cache_version
        self.root = workspace.cognatesync_dir / "cache"
        self.extract_dir = self.root / "extract"
        self.structure_dir = self.root / "structure"
        self.extraction_hits = 0
        self.extraction_misses = 0
        self.structure_hits = 0
        self.structure_misses = 0
        self.ledger_hits = 0
        self.ledger_misses = 0

    def stats(self) -> dict[str, int]:
        return {
            "extraction_hits": self.extraction_hits,
            "extraction_misses": self.extraction_misses,
            "structure_hits": self.structure_hits,
            "structure_misses": self.structure_misses,
            "ledger_hits": self.ledger_hits,
            "ledger_misses": self.ledger_misses,
        }

    def clear(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def _read(self, path: Path) -> dict | None:
        if not self.enabled or not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _write(self, path: Path, payload: dict) -> None:
        if not self.enabled:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        os.replace(temporary, path)

    @staticmethod
    def _extraction_path(rel_path: str, adapter_key: str) -> str:
        return hashlib.sha256(
            f"{rel_path}\0{adapter_key}".encode()
        ).hexdigest()

    @staticmethod
    def _structure_path(content_hash: str, adapter_key: str, kind: str) -> str:
        return hashlib.sha256(
            f"{content_hash}\0{adapter_key}\0{kind}".encode()
        ).hexdigest()

    def get_extraction(
        self, rel_path: str, adapter_key: str, content_hash: str
    ) -> ExtractionResult | None:
        data = self._read(
            self.extract_dir
            / f"{self._extraction_path(rel_path, adapter_key)}.json"
        )
        if data is None:
            if self.enabled:
                self.extraction_misses += 1
            return None
        if (
            data.get("cache_version") != self.cache_version
            or data.get("path") != rel_path
            or data.get("adapter_key") != adapter_key
            or data.get("content_hash") != content_hash
        ):
            self.extraction_misses += 1
            return None
        try:
            result = ExtractionResult.model_validate(data.get("payload"))
        except (ValidationError, ValueError, TypeError):
            self.extraction_misses += 1
            return None
        self.extraction_hits += 1
        return result

    def put_extraction(
        self,
        rel_path: str,
        adapter_key: str,
        content_hash: str,
        extraction: ExtractionResult,
    ) -> None:
        self._write(
            self.extract_dir
            / f"{self._extraction_path(rel_path, adapter_key)}.json",
            {
                "cache_version": self.cache_version,
                "path": rel_path,
                "adapter_key": adapter_key,
                "content_hash": content_hash,
                "payload": extraction.model_dump(mode="json"),
            },
        )

    def get_structure(
        self, content_hash: str, adapter_key: str, kind: str
    ) -> object | None:
        data = self._read(
            self.structure_dir
            / f"{self._structure_path(content_hash, adapter_key, kind)}.json"
        )
        if data is None:
            if self.enabled:
                self.structure_misses += 1
            return None
        if (
            data.get("cache_version") != self.cache_version
            or data.get("content_hash") != content_hash
            or data.get("adapter_key") != adapter_key
            or data.get("kind") != kind
        ):
            self.structure_misses += 1
            return None
        self.structure_hits += 1
        return data.get("payload")

    def put_structure(
        self,
        content_hash: str,
        adapter_key: str,
        kind: str,
        payload: object,
    ) -> None:
        self._write(
            self.structure_dir
            / f"{self._structure_path(content_hash, adapter_key, kind)}.json",
            {
                "cache_version": self.cache_version,
                "content_hash": content_hash,
                "adapter_key": adapter_key,
                "kind": kind,
                "payload": payload,
            },
        )

    def get_ledger(self, project_id: str, content_hash: str) -> Ledger | None:
        data = self._read(self.root / "ledger.json")
        if data is None:
            if self.enabled:
                self.ledger_misses += 1
            return None
        if (
            data.get("cache_version") != self.cache_version
            or data.get("project_id") != project_id
            or data.get("content_hash") != content_hash
        ):
            self.ledger_misses += 1
            return None
        try:
            ledger = Ledger.model_validate(data.get("payload"))
        except (ValidationError, ValueError, TypeError):
            self.ledger_misses += 1
            return None
        self.ledger_hits += 1
        return ledger

    def put_ledger(
        self, project_id: str, content_hash: str, ledger: Ledger
    ) -> None:
        self._write(
            self.root / "ledger.json",
            {
                "cache_version": self.cache_version,
                "project_id": project_id,
                "content_hash": content_hash,
                "payload": ledger.model_dump(mode="json"),
            },
        )


def extract_source_file(
    workspace: Workspace,
    path: Path,
    config: Config,
    cache: AnalysisCache,
    *,
    source: str | None = None,
) -> ExtractionResult:
    """Extract one source file, using and populating the analysis cache."""
    rel = path.relative_to(workspace.root).as_posix()
    if source is None:
        source = path.read_text(encoding="utf-8")
    digest = text_content_hash(source)
    adapter_key = adapter_key_for(path, config)
    cached = cache.get_extraction(rel, adapter_key, digest)
    if cached is not None:
        return cached

    suffix = path.suffix.lower()
    if path.suffix == ".py":
        extraction = extract_python(
            source, file=rel, i18n_function=config.i18n.function
        )
    elif suffix in TEMPLATE_SUFFIXES:
        extraction = extract_template_for_stack(
            source, rel, config.reference_stack
        )
    elif suffix in SCRIPT_SUFFIXES:
        extraction = extract_typescript(
            source, file=rel, i18n_function=config.i18n.function
        )
    else:
        raise ValueError(f"unsupported source file: {rel}")
    cache.put_extraction(rel, adapter_key, digest, extraction)
    return extraction


def cached_structure[T](
    cache: AnalysisCache,
    source: str,
    path: Path,
    config: Config,
    kind: str,
    compute: Callable[[], T],
) -> T:
    """Return a cached structure value, computing it on a miss."""
    digest = text_content_hash(source)
    adapter_key = adapter_key_for(path, config)
    cached = cache.get_structure(digest, adapter_key, kind)
    if cached is not None:
        return cached  # type: ignore[return-value]
    value = compute()
    normalized = json.loads(json.dumps(value, ensure_ascii=False))
    cache.put_structure(digest, adapter_key, kind, normalized)
    return normalized


def load_ledger_with_cache(
    workspace: Workspace, project_id: str, cache: AnalysisCache
) -> Ledger:
    """Load the ledger from YAML, using a JSON cache keyed by file content."""
    path = workspace.ledger_path
    if not path.is_file():
        return Ledger(project_id=project_id)
    raw = path.read_bytes()
    digest = "sha256:" + hashlib.sha256(raw).hexdigest()
    cached = cache.get_ledger(project_id, digest)
    if cached is not None:
        return cached
    ledger = load_ledger(workspace)
    cache.put_ledger(project_id, digest, ledger)
    return ledger
