"""Node.js (TypeScript + Express + Nunjucks) three-layer pipeline test."""

from __future__ import annotations

from pathlib import Path

from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.package.runner import run_package
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace


def test_node_pipeline(node_workspace: Path, fake_engine, tmp_path: Path) -> None:
    workspace = Workspace(node_workspace)
    mirror = tmp_path / "mirror"
    result = run_mirror(workspace, "ja", out_path=mirror, engine=fake_engine)
    assert result.translated > 0
    assert (mirror / "locales" / "ja.json").is_file()
    assert not (mirror / "node_modules").exists()

    app_ts = (mirror / "src" / "app.ts").read_text(encoding="utf-8")
    assert "訳 The title is resolved through the message catalog." in app_ts

    report = run_verify(workspace, "ja", mirror_path=mirror, suite="predeploy")
    failing = [check for check in report.checks if not check.passed]
    assert report.passed, failing
    assert [check.id for check in report.checks] == ["V0", "V1", "V2", "V3", "V4", "V5", "V6"]
    assert (mirror / "node_modules").is_symlink()

    deploy = tmp_path / "deploy"
    package = run_package(workspace, "ja", mirror_path=mirror, out_path=deploy)
    assert package.deploy_report.passed
    assert (deploy / "cognatesync-manifest.json").is_file()
    assert not (deploy / ".cognatesync").exists()
    assert (deploy / "node_modules").is_symlink()
