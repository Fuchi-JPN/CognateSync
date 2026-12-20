"""Workspace file discovery with pruning, ignore rules, and scan limits."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from pathspec import GitIgnoreSpec, PathSpec
from pydantic import ValidationError

from cognatesync_core.config import load_config
from cognatesync_core.models import ScanConfig
from cognatesync_core.workspace import Workspace, WorkspaceError

ALWAYS_EXCLUDED_DIRS = {
    ".git",
    ".cognatesync",
}

DEFAULT_EXCLUDED_DIRS = {
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "dist",
    "build",
    "target",
    ".next",
    ".nuxt",
    "coverage",
    "vendor",
    "Pods",
    ".gradle",
    ".tox",
    ".nox",
    ".eggs",
    "out",
    ".cache",
    ".parcel-cache",
    ".turbo",
    ".svelte-kit",
    ".angular",
    "bower_components",
}

TEMPLATE_SUFFIXES = {".html", ".htm", ".jinja", ".jinja2", ".j2", ".njk"}
SCRIPT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}


@dataclass(frozen=True)
class SkippedFile:
    """A file that was intentionally not scanned."""

    path: str
    reason: str


@dataclass
class SourceFiles:
    """Source files grouped by adapter kind."""

    python: list[Path] = field(default_factory=list)
    template: list[Path] = field(default_factory=list)
    script: list[Path] = field(default_factory=list)
    skipped: list[SkippedFile] = field(default_factory=list)


@dataclass(frozen=True)
class _GitIgnoreRule:
    base: str
    spec: PathSpec


def _load_spec(patterns: list[str]) -> PathSpec | None:
    if not patterns:
        return None
    return PathSpec.from_lines("gitignore", patterns)


def _spec_decision(spec: PathSpec, path: str, *, is_dir: bool) -> bool | None:
    """Return True (ignored), False (negated), or None (no matching pattern)."""
    decision: bool | None = None
    candidates = (path, path + "/") if is_dir else (path,)
    for pattern in spec.patterns:
        if any(pattern.match_file(candidate) for candidate in candidates):
            decision = bool(pattern.include)
    return decision


class _GitIgnoreMatcher:
    """Evaluate nested .gitignore files with deepest-first precedence."""

    def __init__(self) -> None:
        self._rules: list[_GitIgnoreRule] = []

    def add(self, directory: Path, root: Path) -> None:
        path = directory / ".gitignore"
        if not path.is_file():
            return
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return
        base = directory.relative_to(root).as_posix()
        if base == ".":
            base = ""
        self._rules.append(
            _GitIgnoreRule(base=base, spec=GitIgnoreSpec.from_lines(lines))
        )

    def is_ignored(self, rel: str, *, is_dir: bool) -> bool:
        for rule in reversed(self._rules):
            if rule.base:
                if rel == rule.base:
                    continue
                prefix = rule.base + "/"
                if not rel.startswith(prefix):
                    continue
                path = rel[len(prefix) :]
            else:
                path = rel
            decision = _spec_decision(rule.spec, path, is_dir=is_dir)
            if decision is not None:
                return decision
        return False


def _scan_config(workspace: Workspace) -> ScanConfig:
    try:
        return load_config(workspace).scan
    except (WorkspaceError, OSError, ValidationError, ValueError):
        return ScanConfig()


def iter_workspace_files(
    workspace: Workspace,
    scan: ScanConfig | None = None,
    *,
    apply_gitignore: bool = True,
    apply_include: bool = True,
    apply_exclude: bool = True,
    skipped: list[SkippedFile] | None = None,
) -> Iterator[Path]:
    """Yield workspace files after pruning and filtering.

    Excluded directories are removed from ``os.walk`` before descending, so
    dependency and build directories are never traversed. Paths are yielded in
    a deterministic relative-path order.
    """
    scan = scan or _scan_config(workspace)
    root = workspace.root
    exclude_spec = _load_spec(scan.exclude) if apply_exclude else None
    include_spec = _load_spec(scan.include) if apply_include else None
    matcher = (
        _GitIgnoreMatcher()
        if apply_gitignore and scan.respect_gitignore
        else None
    )
    paths: list[Path] = []

    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, followlinks=scan.follow_symlinks
    ):
        directory = Path(dirpath)
        rel_dir = directory.relative_to(root).as_posix()
        if matcher is not None:
            matcher.add(directory, root)

        kept: list[str] = []
        for name in sorted(dirnames):
            if name in ALWAYS_EXCLUDED_DIRS:
                continue
            if scan.use_default_excludes and name in DEFAULT_EXCLUDED_DIRS:
                continue
            if name.endswith(".egg-info"):
                continue
            rel = f"{rel_dir}/{name}" if rel_dir != "." else name
            if exclude_spec is not None:
                if _spec_decision(exclude_spec, rel, is_dir=True) is True:
                    continue
            if matcher is not None and matcher.is_ignored(rel, is_dir=True):
                continue
            kept.append(name)
        dirnames[:] = kept

        for name in sorted(filenames):
            rel = f"{rel_dir}/{name}" if rel_dir != "." else name
            if exclude_spec is not None:
                if _spec_decision(exclude_spec, rel, is_dir=False) is True:
                    continue
            if include_spec is not None:
                if _spec_decision(include_spec, rel, is_dir=False) is not True:
                    continue
            if matcher is not None and matcher.is_ignored(rel, is_dir=False):
                continue
            path = directory / name
            try:
                if not path.is_file():
                    continue
                if scan.max_file_bytes is not None:
                    size = path.stat().st_size
                    if size > scan.max_file_bytes:
                        if skipped is not None:
                            skipped.append(
                                SkippedFile(
                                    path=rel,
                                    reason=(
                                        f"file size {size} exceeds "
                                        f"max_file_bytes {scan.max_file_bytes}"
                                    ),
                                )
                            )
                        continue
            except OSError:
                continue
            paths.append(path)

    # Match the historical ``sorted(Path.rglob(...))`` ordering (path-part
    # ordering) so existing source_tree_hash values remain stable.
    for path in sorted(paths, key=lambda item: item.relative_to(root)):
        yield path


def scan_source_files(
    workspace: Workspace, scan: ScanConfig | None = None
) -> SourceFiles:
    """Return source files grouped by adapter kind, plus size-skipped files."""
    scan = scan or _scan_config(workspace)
    result = SourceFiles()
    for path in iter_workspace_files(workspace, scan, skipped=result.skipped):
        suffix = path.suffix.lower()
        if path.suffix == ".py":
            result.python.append(path)
        elif suffix in TEMPLATE_SUFFIXES:
            result.template.append(path)
        elif suffix in SCRIPT_SUFFIXES:
            result.script.append(path)
    return result
