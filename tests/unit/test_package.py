"""Tests for L3 packaging."""

from __future__ import annotations

from pathlib import Path

import pytest

from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.package.runner import PackageBlockedError, run_package
from cognatesync_core.workspace import Workspace


def test_package_creates_l3(sample_workspace: Path, fake_engine, tmp_path: Path) -> None:
    workspace = Workspace(sample_workspace)
    mirror = tmp_path / "mirror"
    deploy = tmp_path / "deploy"
    run_mirror(workspace, "ja", out_path=mirror, engine=fake_engine)
    result = run_package(workspace, "ja", mirror_path=mirror, out_path=deploy)
    assert result.deploy_path == deploy
    assert (deploy / "app" / "routes.py").is_file()
    assert not (deploy / ".cognatesync").exists()
    assert (deploy / "cognatesync-manifest.json").is_file()
    assert workspace.manifest_path.is_file()
    assert result.deploy_report.passed
    assert result.manifest.language == "ja"
    assert result.manifest.checks == [f"V{index}" for index in range(9)]


def test_package_blocked_when_mirror_broken(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    mirror = tmp_path / "mirror"
    run_mirror(workspace, "ja", out_path=mirror, engine=fake_engine)
    routes = mirror / "app" / "routes.py"
    routes.write_text(routes.read_text(encoding="utf-8") + "\n\ndef broken(:\n", encoding="utf-8")
    deploy = tmp_path / "deploy"
    with pytest.raises(PackageBlockedError):
        run_package(workspace, "ja", mirror_path=mirror, out_path=deploy)
    assert not deploy.exists()
