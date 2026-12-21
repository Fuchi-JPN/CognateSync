"""Tests for workspace discovery, ignore rules, and scan limits."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from cognatesync_core.audit.runner import discover_source_files, run_audit
from cognatesync_core.config import write_config
from cognatesync_core.discovery import scan_source_files
from cognatesync_core.models import Config, ScanConfig
from cognatesync_core.pipeline.tree import source_tree_hash
from cognatesync_core.workspace import Workspace

PROJECT_ID = "proj_01JQ8Z6K7M9N2P3Q4R5S6T7V8W"


def make_workspace(
    base: Path,
    *,
    name: str = "ws",
    scan: ScanConfig | None = None,
    reference_stack: str = "python-flask",
) -> Workspace:
    root = base / name
    root.mkdir()
    workspace = Workspace(root)
    write_config(
        workspace,
        Config(
            project_id=PROJECT_ID,
            name="discovery-test",
            reference_stack=reference_stack,
            scan=scan or ScanConfig(),
        ),
    )
    return workspace


def write(root: Path, rel: str, text: str = "x = 1\n") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def rels(paths: list[Path], root: Path) -> list[str]:
    return [path.relative_to(root).as_posix() for path in paths]


def test_discover_prunes_default_excluded_dirs(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    root = workspace.root
    write(root, "app.py")
    write(root, "templates/index.html", "<p></p>\n")
    write(root, "static/app.js")
    for excluded in (
        "node_modules/pkg/ignored.py",
        ".venv/lib/ignored.py",
        "target/ignored.py",
        "coverage/ignored.py",
        "vendor/ignored.py",
        ".git/hooks/ignored.py",
        ".cognatesync/ignored.py",
    ):
        write(root, excluded)

    files = scan_source_files(workspace)
    assert rels(files.python, root) == ["app.py"]
    assert rels(files.template, root) == ["templates/index.html"]
    assert rels(files.script, root) == ["static/app.js"]

    result = run_audit(workspace)
    assert result.files_scanned == 3
    assert result.summary()["skipped_files"] == 0


def test_discover_source_files_wrapper_accepts_scan_config(tmp_path: Path) -> None:
    workspace = make_workspace(
        tmp_path,
        scan=ScanConfig(include=["src/**"], exclude=["src/generated/**"]),
    )
    root = workspace.root
    write(root, "src/app.py")
    write(root, "src/generated/gen.py")
    write(root, "tests/test_app.py")

    python_files, template_files, script_files = discover_source_files(
        workspace, ScanConfig(include=["src/**"], exclude=["src/generated/**"])
    )
    assert rels(python_files, root) == ["src/app.py"]
    assert template_files == []
    assert script_files == []


def test_scan_include_and_exclude(tmp_path: Path) -> None:
    workspace = make_workspace(
        tmp_path,
        scan=ScanConfig(include=["src/**"], exclude=["src/generated/**"]),
    )
    root = workspace.root
    write(root, "src/app.py")
    write(root, "src/generated/gen.py")
    write(root, "tests/test_app.py")

    files = scan_source_files(workspace)
    assert rels(files.python, root) == ["src/app.py"]


def test_gitignore_respected_and_disabled(tmp_path: Path) -> None:
    enabled = make_workspace(tmp_path, name="enabled", scan=ScanConfig())
    write(enabled.root, ".gitignore", "ignored.py\nignored_dir/\n")
    write(enabled.root, "app.py")
    write(enabled.root, "ignored.py")
    write(enabled.root, "ignored_dir/x.py")
    assert rels(scan_source_files(enabled).python, enabled.root) == ["app.py"]

    disabled = make_workspace(
        tmp_path,
        name="disabled",
        scan=ScanConfig(respect_gitignore=False),
    )
    write(disabled.root, ".gitignore", "ignored.py\nignored_dir/\n")
    write(disabled.root, "app.py")
    write(disabled.root, "ignored.py")
    write(disabled.root, "ignored_dir/x.py")
    assert rels(scan_source_files(disabled).python, disabled.root) == [
        "app.py",
        "ignored.py",
        "ignored_dir/x.py",
    ]


def test_nested_gitignore_negation(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path, scan=ScanConfig())
    root = workspace.root
    write(root, ".gitignore", "*.py\n")
    write(root, "sub/.gitignore", "!keep.py\n")
    write(root, "root.py")
    write(root, "sub/keep.py")
    write(root, "sub/drop.py")

    assert rels(scan_source_files(workspace).python, root) == ["sub/keep.py"]


def test_max_file_bytes_reports_skipped_files(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path, scan=ScanConfig(max_file_bytes=10))
    root = workspace.root
    write(root, "small.py", "x = 1\n")
    write(root, "large.py", "x = 1\n" * 100)

    files = scan_source_files(workspace)
    assert rels(files.python, root) == ["small.py"]
    assert [item.path for item in files.skipped] == ["large.py"]

    result = run_audit(workspace)
    assert result.files_scanned == 1
    assert result.summary()["skipped_files"] == 1


def test_source_tree_hash_prunes_and_respects_scan_filters(tmp_path: Path) -> None:
    workspace = make_workspace(
        tmp_path,
        scan=ScanConfig(exclude=["generated/**"]),
    )
    root = workspace.root
    write(root, "app.py")
    write(root, "generated/gen.py")
    write(root, "node_modules/x.js")

    baseline = source_tree_hash(workspace)
    write(root, "generated/gen.py", "changed = 1\n")
    write(root, "node_modules/x.js", "changed = 1\n")
    assert source_tree_hash(workspace) == baseline

    write(root, "app.py", "changed = 1\n")
    assert source_tree_hash(workspace) != baseline


def test_source_tree_hash_keeps_gitignored_files_for_compatibility(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    root = workspace.root
    write(root, ".gitignore", "ignored.py\n")
    write(root, "ignored.py", "x = 1\n")
    baseline = source_tree_hash(workspace)

    write(root, "ignored.py", "changed = 1\n")
    assert source_tree_hash(workspace) != baseline


def test_default_excludes_can_be_disabled(tmp_path: Path) -> None:
    workspace = make_workspace(
        tmp_path,
        scan=ScanConfig(use_default_excludes=False),
    )
    root = workspace.root
    write(root, "app.py")
    write(root, "node_modules/pkg/x.py")

    assert rels(scan_source_files(workspace).python, root) == [
        "app.py",
        "node_modules/pkg/x.py",
    ]


def test_symlink_directory_is_not_followed(tmp_path: Path) -> None:
    workspace = make_workspace(tmp_path)
    root = workspace.root
    write(root, "real/app.py")
    try:
        (root / "link").symlink_to(root / "real", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not supported in this environment")

    assert rels(scan_source_files(workspace).python, root) == ["real/app.py"]


def test_scan_config_rejects_non_positive_max_file_bytes() -> None:
    with pytest.raises(ValidationError):
        ScanConfig(max_file_bytes=0)
    assert ScanConfig(max_file_bytes=1).max_file_bytes == 1
