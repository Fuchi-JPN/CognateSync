"""L3 deployment package generation (P7 gate)."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cognatesync_core import __version__
from cognatesync_core.analysis import AnalysisCache
from cognatesync_core.assets.glossary import glossary_hash, load_glossary
from cognatesync_core.assets.ledger import ledger_hash, load_ledger_or_empty
from cognatesync_core.config import load_config
from cognatesync_core.ids import new_id
from cognatesync_core.mirror.runner import default_deploy_path, default_mirror_path
from cognatesync_core.mirror.source_edit import strip_tracking_markers
from cognatesync_core.models import (
    Manifest,
    TranslationEngineInfo,
    VerifyReport,
)
from cognatesync_core.pipeline.tree import git_head, source_tree_hash
from cognatesync_core.report.store import save_report
from cognatesync_core.translate.engine import translation_config_hash
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace

_PACKAGE_IGNORE_NAMES = {
    ".git",
    ".cognatesync",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "node_modules",
    "dist",
    "build",
}
_TEMPLATE_SUFFIXES = {".py", ".html", ".htm", ".jinja", ".jinja2", ".j2"}


@dataclass
class PackageResult:
    language: str
    deploy_path: Path
    manifest: Manifest
    predeploy_report: VerifyReport
    deploy_report: VerifyReport


class PackageBlockedError(Exception):
    """Raised when verification fails and L3 must not be delivered."""

    def __init__(self, report: VerifyReport, stage: str):
        super().__init__(f"package blocked by verification failure ({stage})")
        self.report = report
        self.stage = stage


def _ignore_names_for(reference_stack: str):
    excluded = set(_PACKAGE_IGNORE_NAMES)
    if reference_stack == "node-express":
        excluded.discard("node_modules")

    def ignore(directory: str, names: list[str]) -> set[str]:
        if "node_modules" in Path(directory).parts:
            return {
                name
                for name in names
                if name
                in {
                    ".git",
                    ".venv",
                    "venv",
                    "__pycache__",
                    ".pytest_cache",
                    ".ruff_cache",
                    ".mypy_cache",
                }
            }
        return {name for name in names if name in excluded or name.endswith(".egg-info")}

    return ignore


def build_manifest(workspace: Workspace, language: str) -> Manifest:
    """Build the provenance manifest for the current workspace state."""
    config = load_config(workspace)
    glossary = load_glossary(workspace)
    ledger = load_ledger_or_empty(workspace, config.project_id)
    engine_name = config.translation.model or config.translation.engine
    return Manifest(
        manifest_id=new_id("manifest"),
        project_id=config.project_id,
        source_commit=git_head(workspace),
        source_hash=source_tree_hash(workspace, config.scan),
        language=language,
        glossary_hash=glossary_hash(glossary),
        translation_memory_version=ledger_hash(ledger),
        translation_engine=TranslationEngineInfo(
            name=engine_name,
            version=config.translation.model or "",
            configuration_hash=translation_config_hash(config.translation),
        ),
        generator_version=__version__,
        checks=[f"V{index}" for index in range(9)],
        generated_at=datetime.now(UTC).isoformat(),
    )


def _strip_tracking_in_tree(deploy: Path) -> None:
    for path in deploy.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in _TEMPLATE_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "cognate" not in text or "id=" not in text:
            continue
        updated = strip_tracking_markers(text)
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def _clean_caches(root: Path) -> None:
    for name in (".pytest_cache", "__pycache__", ".ruff_cache", ".mypy_cache"):
        for path in sorted(root.rglob(name), reverse=True):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)


def run_package(
    workspace: Workspace,
    language: str,
    *,
    mirror_path: Path | None = None,
    out_path: Path | None = None,
    use_cache: bool = True,
    cache: AnalysisCache | None = None,
) -> PackageResult:
    """Verify the mirror (V0-V6) and only then generate the L3 deployment."""
    config = load_config(workspace)
    if language not in config.target_langs:
        raise ValueError(f"language {language!r} is not in target_langs {config.target_langs}")
    cache = cache or AnalysisCache(workspace, enabled=use_cache)
    mirror = (
        Path(mirror_path) if mirror_path is not None else default_mirror_path(workspace, language)
    )
    deploy = Path(out_path) if out_path is not None else default_deploy_path(workspace, language)
    predeploy = run_verify(
        workspace,
        language,
        mirror_path=mirror,
        suite="predeploy",
        use_cache=use_cache,
        cache=cache,
    )
    save_report(workspace, f"verify-{language}-predeploy.json", predeploy.model_dump(mode="json"))
    if not predeploy.passed:
        raise PackageBlockedError(predeploy, "predeploy")

    if deploy.resolve() == workspace.root:
        raise ValueError("deploy output directory must not be the L1 workspace")
    if deploy.exists():
        shutil.rmtree(deploy)
    shutil.copytree(
        mirror,
        deploy,
        ignore=_ignore_names_for(config.reference_stack),
        symlinks=True,
    )
    _strip_tracking_in_tree(deploy)

    manifest = build_manifest(workspace, language)
    workspace.cognatesync_dir.mkdir(parents=True, exist_ok=True)
    manifest_json = (
        json.dumps(manifest.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"
    )
    workspace.manifest_path.write_text(manifest_json, encoding="utf-8")
    (deploy / "cognatesync-manifest.json").write_text(manifest_json, encoding="utf-8")

    deploy_report = run_verify(
        workspace,
        language,
        suite="deploy",
        deploy_path=deploy,
        use_cache=use_cache,
        cache=cache,
    )
    _clean_caches(deploy)
    save_report(workspace, f"verify-{language}-deploy.json", deploy_report.model_dump(mode="json"))
    if not deploy_report.passed:
        raise PackageBlockedError(deploy_report, "deploy")
    save_report(
        workspace,
        f"package-{language}.json",
        {
            "language": language,
            "deploy": str(deploy),
            "manifest": manifest.model_dump(mode="json"),
        },
    )
    return PackageResult(
        language=language,
        deploy_path=deploy,
        manifest=manifest,
        predeploy_report=predeploy,
        deploy_report=deploy_report,
    )
