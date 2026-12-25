"""Tests for monorepo project manifests, shared glossary, and package runs."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner
from pydantic import ValidationError

from cognatesync_cli.main import cli
from cognatesync_core.assets.glossary import load_glossary, write_glossary
from cognatesync_core.audit.runner import run_audit
from cognatesync_core.config import load_config, write_config
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.models import (
    Glossary,
    ProjectsManifest,
    ProjectSpec,
    Term,
)
from cognatesync_core.monorepo import (
    MonorepoError,
    changed_paths_from_git,
    discover_monorepo,
    impacted_projects,
    load_projects_manifest,
    select_projects,
    topological_order,
    workspace_for_project,
)
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "fixtures" / "sample_l1"
SHARED_TERM_ID = "term_01JQ8Z6K7M9N2P3Q4R5S6T7V8Z"


def _build_monorepo(tmp_path: Path) -> Path:
    root = tmp_path / "monorepo"
    packages = root / "packages"
    packages.mkdir(parents=True)
    for name in ("api", "web"):
        target = packages / name
        shutil.copytree(FIXTURE_DIR, target)
        workspace = Workspace(target)
        config = load_config(workspace)
        config.checks.v5_commands = ["true"]
        config.checks.v6_commands = ["true"]
        config.checks.setup_commands = []
        write_config(workspace, config)
    shared_workspace = Workspace(root)
    shared_workspace.cognatesync_dir.mkdir(parents=True, exist_ok=True)
    sample_config = yaml.safe_load(
        (FIXTURE_DIR / ".cognatesync" / "config.yaml").read_text(encoding="utf-8")
    )
    write_glossary(
        shared_workspace,
        Glossary(
            project_id=sample_config["project_id"],
            terms=[
                Term(
                    id=SHARED_TERM_ID,
                    source={"en": "Ledger"},
                    target={"ja": "台帳"},
                )
            ],
        ),
    )
    (root / ".cognatesync" / "projects.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "shared_glossary": ".cognatesync/glossary.yaml",
                "projects": [
                    {"name": "api", "path": "packages/api"},
                    {
                        "name": "web",
                        "path": "packages/web",
                        "depends_on": ["api"],
                    },
                ],
            },
            sort_keys=False,
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    return root


def test_projects_manifest_validation() -> None:
    manifest = ProjectsManifest(
        projects=[
            ProjectSpec(name="api", path="packages/api"),
            ProjectSpec(name="web", path="packages/web", depends_on=["api"]),
        ]
    )
    assert [project.name for project in topological_order(manifest)] == [
        "api",
        "web",
    ]

    with pytest.raises(ValidationError):
        ProjectsManifest(
            projects=[
                ProjectSpec(name="api", path="packages/api"),
                ProjectSpec(name="api", path="packages/web"),
            ]
        )
    with pytest.raises(ValidationError):
        ProjectsManifest(
            projects=[ProjectSpec(name="web", path="packages/web", depends_on=["api"])]
        )
    with pytest.raises(ValidationError):
        ProjectsManifest(
            projects=[ProjectSpec(name="api", path="packages/api", depends_on=["api"])]
        )
    with pytest.raises(ValidationError):
        ProjectsManifest(
            projects=[
                ProjectSpec(name="api", path="packages/api"),
                ProjectSpec(name="web", path="packages/api/web"),
            ]
        )
    with pytest.raises(ValidationError):
        ProjectSpec(name="API", path="packages/api")
    with pytest.raises(ValidationError):
        ProjectSpec(name="api", path="../api")


def test_cycle_detection_in_manifest() -> None:
    with pytest.raises(ValidationError):
        ProjectsManifest(
            projects=[
                ProjectSpec(name="api", path="packages/api", depends_on=["web"]),
                ProjectSpec(name="web", path="packages/web", depends_on=["api"]),
            ]
        )


def test_impacted_projects_and_selection() -> None:
    manifest = ProjectsManifest(
        projects=[
            ProjectSpec(name="shared", path="packages/shared"),
            ProjectSpec(name="api", path="packages/api", depends_on=["shared"]),
            ProjectSpec(name="web", path="packages/web", depends_on=["api"]),
            ProjectSpec(name="docs", path="packages/docs"),
        ]
    )
    assert impacted_projects(manifest, ["packages/shared/lib.py"]) == [
        "shared",
        "api",
        "web",
    ]
    assert impacted_projects(manifest, ["packages/web/app.py"]) == ["web"]
    assert impacted_projects(manifest, [".cognatesync/glossary.yaml"]) == [
        "shared",
        "api",
        "web",
        "docs",
    ]
    assert impacted_projects(manifest, ["packages/web-admin/app.py"]) == []
    assert impacted_projects(manifest, ["README.md"]) == []
    assert [
        project.name
        for project in select_projects(
            manifest, changed_files=["packages/api/x.py"]
        )
    ] == ["api", "web"]
    assert [
        project.name for project in select_projects(manifest, names=["docs"])
    ] == ["docs"]


def test_shared_glossary_merge_and_autodiscovery(tmp_path: Path) -> None:
    root = _build_monorepo(tmp_path)
    manifest = load_projects_manifest(root)
    workspace = workspace_for_project(root, manifest, "web")
    merged = load_glossary(workspace)
    keys = {term.source.get("en") for term in merged.terms}
    assert "Ledger" in keys
    assert "stock" in keys
    assert any(term.id == SHARED_TERM_ID for term in merged.terms)

    discovered = Workspace.discover(root / "packages" / "web")
    assert discovered.root == (root / "packages" / "web").resolve()
    assert discovered.shared_glossary_path == (
        root / ".cognatesync" / "glossary.yaml"
    ).resolve()
    assert {term.source.get("en") for term in load_glossary(discovered).terms} >= {
        "Ledger",
        "stock",
    }

    manifest_no_shared = manifest.model_copy(update={"shared_glossary": None})
    workspace_plain = workspace_for_project(root, manifest_no_shared, "web")
    assert "Ledger" not in {
        term.source.get("en") for term in load_glossary(workspace_plain).terms
    }


def test_discover_monorepo_and_invalid_manifest(tmp_path: Path) -> None:
    with pytest.raises(MonorepoError):
        discover_monorepo(tmp_path)
    root = tmp_path / "repo"
    (root / ".cognatesync").mkdir(parents=True)
    (root / ".cognatesync" / "projects.yaml").write_text(
        "projects: []\n", encoding="utf-8"
    )
    (root / "some" / "nested").mkdir(parents=True)
    assert discover_monorepo(root / "some" / "nested") == root.resolve()
    with pytest.raises(MonorepoError):
        load_projects_manifest(root)


def test_changed_paths_from_git(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "a.txt").write_text("a\n", encoding="utf-8")
    import subprocess

    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "a.txt"], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "commit",
            "-q",
            "-m",
            "init",
        ],
        check=True,
    )
    (root / "a.txt").write_text("changed\n", encoding="utf-8")
    (root / "b.txt").write_text("new\n", encoding="utf-8")
    paths = changed_paths_from_git(root)
    assert "a.txt" in paths
    assert "b.txt" in paths


def test_two_package_audit_mirror_verify(
    tmp_path: Path, fake_engine
) -> None:
    root = _build_monorepo(tmp_path)
    manifest = load_projects_manifest(root)
    selected = select_projects(manifest)
    assert [project.name for project in selected] == ["api", "web"]
    for project in selected:
        workspace = workspace_for_project(root, manifest, project)
        audit = run_audit(workspace, use_cache=False)
        assert audit.violations == []
        assert audit.unsupported == []
        mirror = run_mirror(
            workspace, "ja", engine=fake_engine, use_cache=False
        )
        assert mirror.ledger.units
        report = run_verify(workspace, "ja", suite="predeploy")
        failing = [check.id for check in report.checks if not check.passed]
        assert report.passed, f"{project.name}: {failing}"

    assert impacted_projects(manifest, ["packages/api/app/routes.py"]) == [
        "api",
        "web",
    ]
    assert impacted_projects(manifest, ["packages/web/app/routes.py"]) == ["web"]


def test_cli_projects_list_graph_impact_and_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _build_monorepo(tmp_path)
    monkeypatch.chdir(root)
    runner = CliRunner()

    listed = runner.invoke(cli, ["projects", "list", "--json"])
    assert listed.exit_code == 0, listed.output
    data = json.loads(listed.output)
    assert [item["name"] for item in data["data"]["projects"]] == ["api", "web"]
    assert data["data"]["shared_glossary"].endswith("glossary.yaml")

    graph = runner.invoke(cli, ["projects", "graph", "--json"])
    assert graph.exit_code == 0, graph.output
    graph_data = json.loads(graph.output)["data"]
    assert graph_data["order"] == ["api", "web"]
    assert graph_data["graph"] == {"api": [], "web": ["api"]}

    impact = runner.invoke(
        cli,
        [
            "projects",
            "impact",
            "--changed-file",
            "packages/api/app/routes.py",
            "--json",
        ],
    )
    assert impact.exit_code == 0, impact.output
    assert json.loads(impact.output)["data"]["impacted"] == ["api", "web"]

    audit = runner.invoke(
        cli, ["projects", "audit", "--package", "api", "--json"]
    )
    assert audit.exit_code == 0, audit.output
    audit_data = json.loads(audit.output)
    assert audit_data["summary"]["projects"] == 1
    assert audit_data["data"]["results"][0]["name"] == "api"

    missing = runner.invoke(
        cli, ["projects", "audit", "--package", "missing", "--json"]
    )
    assert missing.exit_code == 2


def test_cli_projects_verify_changed_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_engine
) -> None:
    root = _build_monorepo(tmp_path)
    manifest = load_projects_manifest(root)
    for name in ("api", "web"):
        workspace = workspace_for_project(root, manifest, name)
        run_mirror(workspace, "ja", engine=fake_engine, use_cache=False)
    monkeypatch.chdir(root)
    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "projects",
            "verify",
            "--changed-file",
            "packages/web/app/routes.py",
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["summary"]["projects"] == 1
    assert data["data"]["results"][0]["name"] == "web"
    assert data["data"]["results"][0]["passed"] is True
    assert (root / "packages" / "web" / ".cognatesync" / "reports" / "verify-ja-predeploy.json").is_file()
