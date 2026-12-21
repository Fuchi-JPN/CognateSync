"""Tests for dependency exclusion and setup hooks in mirror/package."""

from __future__ import annotations

from pathlib import Path

from cognatesync_core.config import load_config, write_config
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.package.runner import run_package
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace

SETUP_MARKER = (
    "python -c \"import pathlib; "
    "pathlib.Path('setup-marker').write_text('ok')\""
)
V5_MARKER_CHECK = (
    "python -c \"import os,pathlib,sys; "
    "sys.exit(0 if os.environ.get('COGNATESYNC_LANG')=='en' "
    "or pathlib.Path('setup-marker').exists() else 1)\""
)


def test_dependencies_are_excluded_and_setup_runs_before_v5(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    (sample_workspace / "node_modules").mkdir()
    (sample_workspace / "node_modules" / "dep.txt").write_text(
        "dependency", encoding="utf-8"
    )
    config = load_config(workspace)
    config.checks.setup_commands = [SETUP_MARKER]
    config.checks.v5_commands = [V5_MARKER_CHECK]
    write_config(workspace, config)

    mirror = tmp_path / "mirror"
    run_mirror(workspace, "ja", out_path=mirror, engine=fake_engine)
    assert not (mirror / "node_modules").exists()

    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    assert report.passed
    assert (mirror / "setup-marker").is_file()
    assert not (mirror / "node_modules").exists()

    deploy = tmp_path / "deploy"
    result = run_package(
        workspace, "ja", mirror_path=mirror, out_path=deploy
    )
    assert result.deploy_report.passed
    assert not (deploy / "node_modules").exists()
    assert (deploy / "setup-marker").is_file()


def test_setup_failure_fails_v5(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = Workspace(sample_workspace)
    config = load_config(workspace)
    config.checks.setup_commands = ["python -c \"import sys; sys.exit(1)\""]
    config.checks.v5_commands = ["python -c \"pass\""]
    write_config(workspace, config)

    mirror = tmp_path / "mirror"
    run_mirror(workspace, "ja", out_path=mirror, engine=fake_engine)
    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    v5 = next(check for check in report.checks if check.id == "V5")
    assert not v5.passed
