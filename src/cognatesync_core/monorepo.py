"""Monorepo project manifest, dependency graph, and package selection."""

from __future__ import annotations

import subprocess
from collections import deque
from collections.abc import Iterable
from pathlib import Path

import yaml
from pydantic import ValidationError

from cognatesync_core.models import ProjectsManifest, ProjectSpec
from cognatesync_core.workspace import Workspace

MANIFEST_RELATIVE = Path(".cognatesync") / "projects.yaml"


class MonorepoError(Exception):
    """Raised when a monorepo manifest or project cannot be resolved."""


def discover_monorepo(start: Path | None = None) -> Path:
    """Find the nearest ancestor containing .cognatesync/projects.yaml."""
    current = (Path(start) if start is not None else Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / MANIFEST_RELATIVE).is_file():
            return candidate
    raise MonorepoError(
        f"no {MANIFEST_RELATIVE.as_posix()} found in this directory or its parents"
    )


def load_projects_manifest(root: Path) -> ProjectsManifest:
    path = Path(root) / MANIFEST_RELATIVE
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise MonorepoError(f"cannot read {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise MonorepoError(f"invalid projects manifest YAML: {exc}") from exc
    try:
        return ProjectsManifest.model_validate(data)
    except ValidationError as exc:
        raise MonorepoError(str(exc)) from exc


def get_project(manifest: ProjectsManifest, name: str) -> ProjectSpec:
    for project in manifest.projects:
        if project.name == name:
            return project
    raise MonorepoError(f"unknown project: {name!r}")


def topological_order(manifest: ProjectsManifest) -> list[ProjectSpec]:
    """Return projects ordered so dependencies come before their dependents."""
    by_name = {project.name: project for project in manifest.projects}
    ordered: list[ProjectSpec] = []
    visited: set[str] = set()
    visiting: set[str] = set()

    def visit(name: str) -> None:
        if name in visited:
            return
        if name in visiting:
            raise MonorepoError(f"dependency cycle detected at {name!r}")
        visiting.add(name)
        for dependency in by_name[name].depends_on:
            if dependency not in by_name:
                raise MonorepoError(
                    f"unknown dependency {dependency!r} of project {name!r}"
                )
            visit(dependency)
        visiting.remove(name)
        visited.add(name)
        ordered.append(by_name[name])

    for project in manifest.projects:
        visit(project.name)
    return ordered


def shared_glossary_path(root: Path, manifest: ProjectsManifest) -> Path | None:
    if manifest.shared_glossary is None:
        return None
    resolved_root = Path(root).resolve()
    candidate = (resolved_root / manifest.shared_glossary).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise MonorepoError("shared_glossary must be inside the monorepo root") from exc
    return candidate if candidate.is_file() else None


def workspace_for_project(
    root: Path, manifest: ProjectsManifest, project: ProjectSpec | str
) -> Workspace:
    if isinstance(project, str):
        project = get_project(manifest, project)
    resolved_root = Path(root).resolve()
    package_root = (resolved_root / project.path).resolve()
    try:
        package_root.relative_to(resolved_root)
    except ValueError as exc:
        raise MonorepoError(
            f"project path escapes the monorepo root: {project.path!r}"
        ) from exc
    if not (package_root / ".cognatesync" / "config.yaml").is_file():
        raise MonorepoError(
            f"project {project.name!r} is not an initialized workspace: {package_root}"
        )
    return Workspace(
        package_root, shared_glossary=shared_glossary_path(resolved_root, manifest)
    )


def _normalize_changed_path(path: str | Path, root: Path | None = None) -> str:
    text = str(path).replace("\\", "/")
    if root is not None and Path(text).is_absolute():
        try:
            text = Path(text).resolve().relative_to(Path(root).resolve()).as_posix()
        except ValueError:
            pass
    if text.startswith("./"):
        text = text[2:]
    return text


def impacted_projects(
    manifest: ProjectsManifest, changed_paths: Iterable[str | Path]
) -> list[str]:
    """Return changed projects and their transitive dependents in build order."""
    ordered = topological_order(manifest)
    by_path = sorted(
        manifest.projects, key=lambda project: len(project.path), reverse=True
    )
    all_projects = {project.name for project in manifest.projects}
    shared_or_manifest = {
        ".cognatesync/projects.yaml",
        manifest.shared_glossary or "",
    }
    direct: set[str] = set()
    for raw in changed_paths:
        relative = _normalize_changed_path(raw)
        if not relative:
            continue
        owner: str | None = None
        for project in by_path:
            if relative == project.path or relative.startswith(project.path + "/"):
                owner = project.name
                break
        if owner is not None:
            direct.add(owner)
        elif relative in shared_or_manifest:
            direct.update(all_projects)
    dependents: dict[str, set[str]] = {project.name: set() for project in manifest.projects}
    for project in manifest.projects:
        for dependency in project.depends_on:
            dependents[dependency].add(project.name)
    impacted = set(direct)
    queue = deque(direct)
    while queue:
        current = queue.popleft()
        for dependent in dependents[current]:
            if dependent not in impacted:
                impacted.add(dependent)
                queue.append(dependent)
    return [project.name for project in ordered if project.name in impacted]


def changed_paths_from_git(root: Path, since: str = "HEAD") -> list[str]:
    """Return changed and untracked paths relative to ``since``."""
    def run_git(arguments: list[str]) -> list[str]:
        process = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True,
            text=True,
            check=False,
        )
        if process.returncode != 0:
            raise MonorepoError(
                f"git {' '.join(arguments)} failed: {process.stderr.strip()}"
            )
        return [
            line.replace("\\", "/")
            for line in process.stdout.splitlines()
            if line.strip()
        ]

    paths = set(run_git(["diff", "--name-only", since]))
    paths.update(run_git(["ls-files", "--others", "--exclude-standard"]))
    return sorted(paths)


def select_projects(
    manifest: ProjectsManifest,
    *,
    names: Iterable[str] = (),
    changed_files: Iterable[str | Path] | None = None,
) -> list[ProjectSpec]:
    """Select projects by name, impacted paths, or all projects in build order."""
    name_list = list(names)
    if name_list:
        wanted = set(name_list)
        for name in name_list:
            get_project(manifest, name)
        return [
            project
            for project in topological_order(manifest)
            if project.name in wanted
        ]
    if changed_files is not None:
        impacted = set(impacted_projects(manifest, changed_files))
        return [
            project
            for project in topological_order(manifest)
            if project.name in impacted
        ]
    return topological_order(manifest)


def project_graph(manifest: ProjectsManifest) -> dict[str, list[str]]:
    return {project.name: list(project.depends_on) for project in manifest.projects}


__all__ = [
    "MANIFEST_RELATIVE",
    "MonorepoError",
    "changed_paths_from_git",
    "discover_monorepo",
    "get_project",
    "impacted_projects",
    "load_projects_manifest",
    "project_graph",
    "select_projects",
    "shared_glossary_path",
    "topological_order",
    "workspace_for_project",
]
