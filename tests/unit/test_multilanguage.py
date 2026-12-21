"""Tests for simultaneous multi-language translations."""

from __future__ import annotations

from pathlib import Path

import pytest

from cognatesync_core.assets.ledger import load_ledger
from cognatesync_core.config import load_config, write_config
from cognatesync_core.gate.runner import run_gate
from cognatesync_core.mirror.runner import run_mirror
from cognatesync_core.package.runner import run_package
from cognatesync_core.report.schemas import ExitCode
from cognatesync_core.verify.runner import run_verify
from cognatesync_core.workspace import Workspace


def make_multilang(sample_workspace: Path) -> Workspace:
    workspace = Workspace(sample_workspace)
    config = load_config(workspace)
    config.target_langs = ["ja", "fr"]
    write_config(workspace, config)
    return workspace


def test_mirror_keeps_both_languages(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = make_multilang(sample_workspace)
    run_mirror(workspace, "ja", out_path=tmp_path / "ja", engine=fake_engine)
    ja_before = {
        unit.id: unit.translations["ja"].text
        for unit in load_ledger(workspace).units
    }

    run_mirror(workspace, "fr", out_path=tmp_path / "fr", engine=fake_engine)
    ledger = load_ledger(workspace)
    assert ledger.units
    for unit in ledger.units:
        assert "ja" in unit.translations
        assert "fr" in unit.translations
        assert unit.translations["ja"].text == ja_before[unit.id]
        assert unit.translations["fr"].text


def test_verify_passes_for_both_languages(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = make_multilang(sample_workspace)
    mirrors = {}
    for language in ("ja", "fr"):
        mirrors[language] = tmp_path / language
        run_mirror(
            workspace, language, out_path=mirrors[language], engine=fake_engine
        )
    for language in ("ja", "fr"):
        report = run_verify(
            workspace, language, mirror_path=mirrors[language], suite="predeploy"
        )
        failing = [check for check in report.checks if not check.passed]
        assert report.passed, (language, failing)
        assert [check.id for check in report.checks][:4] == [
            "V0",
            "V1",
            "V2",
            "V3",
        ]


def test_package_manifest_for_both_languages(
    sample_workspace: Path, fake_engine, tmp_path: Path
) -> None:
    workspace = make_multilang(sample_workspace)
    for language in ("ja", "fr"):
        run_mirror(
            workspace,
            language,
            out_path=tmp_path / f"{language}-mirror",
            engine=fake_engine,
        )

    result_ja = run_package(
        workspace,
        "ja",
        mirror_path=tmp_path / "ja-mirror",
        out_path=tmp_path / "ja-deploy",
    )
    assert result_ja.deploy_report.passed
    assert result_ja.manifest.target_languages == ["ja", "fr"]
    v8_ja = next(
        check for check in result_ja.deploy_report.checks if check.id == "V8"
    )
    assert v8_ja.passed

    result_fr = run_package(
        workspace,
        "fr",
        mirror_path=tmp_path / "fr-mirror",
        out_path=tmp_path / "fr-deploy",
    )
    assert result_fr.deploy_report.passed
    assert result_fr.manifest.language == "fr"
    v8_fr = next(
        check for check in result_fr.deploy_report.checks if check.id == "V8"
    )
    assert v8_fr.passed

    ledger = load_ledger(workspace)
    assert all(
        "ja" in unit.translations and "fr" in unit.translations
        for unit in ledger.units
    )


def test_gate_full_runs_all_languages(
    sample_workspace: Path, fake_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = make_multilang(sample_workspace)
    monkeypatch.setattr(
        "cognatesync_core.mirror.runner.create_engine",
        lambda config: fake_engine,
    )
    outcome = run_gate(workspace, "full")
    assert outcome.exit_code == ExitCode.SUCCESS
    assert set(outcome.summary["languages"]) == {"ja", "fr"}
    assert outcome.summary["package_eligible"] is True
    ids = [check.id for check in outcome.checks]
    assert "ja:V1" in ids
    assert "fr:V1" in ids
