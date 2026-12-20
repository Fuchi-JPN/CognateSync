"""Tests for the per-file analysis cache."""

from __future__ import annotations

from pathlib import Path

from cognatesync_core.analysis import (
    AnalysisCache,
    cached_structure,
    extract_source_file,
)
from cognatesync_core.config import load_config, write_config
from cognatesync_core.models import Config
from cognatesync_core.workspace import Workspace

PROJECT_ID = "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W"


def make_workspace(tmp_path: Path, *, name: str = "ws") -> Workspace:
    root = tmp_path / name
    root.mkdir()
    workspace = Workspace(root)
    write_config(
        workspace,
        Config(project_id=PROJECT_ID, name="cache-test"),
    )
    return workspace


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_extraction_cache_hit_and_invalidation(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    path = write(
        workspace.root,
        "app.py",
        'def hello():\n    """Hello."""\n    return 1\n',
    )
    config = load_config(workspace)
    cache = AnalysisCache(workspace)

    first = extract_source_file(workspace, path, config, cache)
    assert cache.stats()["extraction_misses"] == 1
    assert cache.stats()["extraction_hits"] == 0

    second = extract_source_file(workspace, path, config, cache)
    assert cache.stats()["extraction_hits"] == 1
    assert second.model_dump() == first.model_dump()

    write(
        workspace.root,
        "app.py",
        'def hello():\n    """Hello, world."""\n    return 1\n',
    )
    extract_source_file(workspace, path, config, cache)
    assert cache.stats()["extraction_misses"] == 2

    changed_config = config.model_copy(deep=True)
    changed_config.i18n.function = "tr"
    extract_source_file(workspace, path, changed_config, cache)
    assert cache.stats()["extraction_misses"] == 3

    other_version = AnalysisCache(workspace, cache_version="test-other")
    extract_source_file(workspace, path, config, other_version)
    assert other_version.stats()["extraction_misses"] == 1


def test_cache_disabled_does_not_write(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    path = write(workspace.root, "app.py", "x = 1\n")
    config = load_config(workspace)
    cache = AnalysisCache(workspace, enabled=False)

    extract_source_file(workspace, path, config, cache)
    assert not (workspace.cognatesync_dir / "cache").exists()
    assert cache.stats()["extraction_misses"] == 0


def test_only_changed_file_is_reextracted(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    first = write(workspace.root, "a.py", "x = 1\n")
    second = write(workspace.root, "b.py", "y = 2\n")
    config = load_config(workspace)
    cache = AnalysisCache(workspace)

    extract_source_file(workspace, first, config, cache)
    extract_source_file(workspace, second, config, cache)
    assert cache.stats()["extraction_misses"] == 2

    write(workspace.root, "b.py", "y = 3\n")
    extract_source_file(workspace, first, config, cache)
    extract_source_file(workspace, second, config, cache)
    assert cache.stats()["extraction_misses"] == 3
    assert cache.stats()["extraction_hits"] == 1


def test_structure_cache_hit_and_invalidation(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    path = write(workspace.root, "app.py", "x = 1\n")
    config = load_config(workspace)
    cache = AnalysisCache(workspace)
    calls: list[int] = []

    def compute():
        calls.append(1)
        return ("value", 1)

    first = cached_structure(
        cache, "x = 1\n", path, config, "test-structure", compute
    )
    assert first == ["value", 1]
    assert len(calls) == 1
    second = cached_structure(
        cache, "x = 1\n", path, config, "test-structure", compute
    )
    assert second == first
    assert len(calls) == 1
    assert cache.stats()["structure_hits"] == 1

    cached_structure(cache, "x = 2\n", path, config, "test-structure", compute)
    assert len(calls) == 2

    changed_config = config.model_copy(deep=True)
    changed_config.i18n.function = "tr"
    cached_structure(
        cache, "x = 1\n", path, changed_config, "test-structure", compute
    )
    assert len(calls) == 3


def test_clear_cache_removes_directory(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    path = write(workspace.root, "app.py", "x = 1\n")
    config = load_config(workspace)
    cache = AnalysisCache(workspace)
    extract_source_file(workspace, path, config, cache)
    assert cache.root.exists()

    cache.clear()
    assert not cache.root.exists()


def test_corrupt_cache_entry_is_recomputed(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    path = write(workspace.root, "app.py", "x = 1\n")
    config = load_config(workspace)
    cache = AnalysisCache(workspace)
    first = extract_source_file(workspace, path, config, cache)
    entries = list(cache.extract_dir.glob("*.json"))
    assert len(entries) == 1
    entries[0].write_text("{not json", encoding="utf-8")

    second = extract_source_file(workspace, path, config, cache)
    assert second.model_dump() == first.model_dump()
    assert cache.stats()["extraction_misses"] >= 2
