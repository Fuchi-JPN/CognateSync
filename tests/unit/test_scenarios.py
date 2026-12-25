"""Tests for the Playwright scenario runner and scenario configuration."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from cognatesync_core.config import load_config
from cognatesync_core.ids import new_id
from cognatesync_core.models import (
    ChecksConfig,
    Manifest,
    ScenarioConfig,
    ScenarioLanguageExpectation,
    ScenarioStep,
    TranslationEngineInfo,
)
from cognatesync_core.verify import runner as verify_runner
from cognatesync_core.verify import scenarios as scenario_runner
from cognatesync_core.verify.scenarios import ScenarioError
from cognatesync_core.workspace import Workspace


class FakeLocator:
    def __init__(self, page: FakePage, selector: str) -> None:
        self.page = page
        self.selector = selector

    @property
    def first(self) -> FakeLocator:
        return self

    def inner_text(self, timeout: int | None = None) -> str:
        self.page.calls.append(("inner_text", self.selector, timeout))
        return self.page.texts.get(self.selector, "")


class FakeKeyboard:
    def __init__(self, page: FakePage) -> None:
        self.page = page

    def press(self, key: str) -> None:
        self.page.calls.append(("keyboard.press", key))


class FakePage:
    def __init__(
        self,
        *,
        texts: dict[str, str] | None = None,
        html: str = "<html><body>こんにちは</body></html>",
        lang: str = "ja",
        fail_on: set[tuple[str, str | None]] | None = None,
    ) -> None:
        self.calls: list[tuple[object, ...]] = []
        self.texts = texts or {"#msg": "Hello", "body": "こんにちは"}
        self.html = html
        self.document_lang = lang
        self.fail_on = fail_on or set()
        self.url = "http://example.test/"
        self.keyboard = FakeKeyboard(self)

    def _maybe_fail(self, method: str, selector: str | None = None) -> None:
        if (method, selector) in self.fail_on or (method, None) in self.fail_on:
            raise RuntimeError(f"{method} failed")

    def goto(self, url: str, wait_until=None, timeout=None) -> None:
        self._maybe_fail("goto")
        self.calls.append(("goto", url, wait_until, timeout))
        self.url = url

    def click(self, selector: str, timeout=None) -> None:
        self._maybe_fail("click", selector)
        self.calls.append(("click", selector, timeout))

    def fill(self, selector: str, value: str, timeout=None) -> None:
        self._maybe_fail("fill", selector)
        self.calls.append(("fill", selector, value, timeout))

    def select_option(self, selector: str, value: str, timeout=None) -> None:
        self._maybe_fail("select", selector)
        self.calls.append(("select", selector, value, timeout))

    def press(self, selector: str, key: str, timeout=None) -> None:
        self._maybe_fail("press", selector)
        self.calls.append(("press", selector, key, timeout))

    def wait_for_selector(self, selector: str, state=None, timeout=None) -> None:
        self._maybe_fail("wait_for", selector)
        self.calls.append(("wait_for", selector, state, timeout))

    def locator(self, selector: str) -> FakeLocator:
        return FakeLocator(self, selector)

    def content(self) -> str:
        return self.html

    def evaluate(self, _script: str) -> str:
        return self.document_lang

    def screenshot(self, path: str, full_page=True) -> None:
        self.calls.append(("screenshot", path, full_page))
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"png")


def test_scenario_config_validation() -> None:
    ScenarioStep(action="goto", url="/rules")
    ScenarioStep(action="click", selector="#go")
    ScenarioStep(action="fill", selector="#name", value="Alice")
    ScenarioStep(action="select", selector="#level", value="hard")
    ScenarioStep(action="press", value="Enter")
    ScenarioStep(action="wait_for", selector="#panel")
    ScenarioStep(action="assert_text", text="ok")
    ScenarioStep(action="assert_text", text_by_lang={"ja": "了解"})
    ScenarioStep(action="assert_visible", selector="#panel")
    ScenarioStep(action="assert_url", value="/rules")
    ScenarioStep(action="assert_script", text="Hiragana")
    ScenarioStep(action="screenshot", path="shot.png")

    for kwargs in (
        {"action": "unknown"},
        {"action": "goto"},
        {"action": "click"},
        {"action": "fill", "selector": "#x"},
        {"action": "assert_text"},
        {"action": "screenshot"},
        {"action": "click", "selector": "#x", "timeout_seconds": 0},
    ):
        with pytest.raises(ValueError):
            ScenarioStep(**kwargs)

    ScenarioConfig(
        name="ok",
        url="http://127.0.0.1:8000/",
        steps=[ScenarioStep(action="click", selector="#go")],
    )
    for kwargs in (
        {"name": " "},
        {"name": "x", "retries": -1},
        {"name": "x", "timeout_seconds": 0},
    ):
        with pytest.raises(ValueError):
            ScenarioConfig(**kwargs)

    with pytest.raises(ValueError, match="duplicate"):
        ChecksConfig(
            v6_scenarios=[ScenarioConfig(name="dup"), ScenarioConfig(name="dup")]
        )


def test_scenario_actions_and_assertions(tmp_path: Path) -> None:
    page = FakePage()
    base_url = "http://example.test/"
    screenshot_dir = tmp_path / "shots"
    steps = [
        ScenarioStep(action="goto", url="/rules"),
        ScenarioStep(action="click", selector="#go", timeout_seconds=2),
        ScenarioStep(action="fill", selector="#name", value="Alice"),
        ScenarioStep(action="select", selector="#level", value="hard"),
        ScenarioStep(action="press", selector="#name", value="Enter"),
        ScenarioStep(action="press", value="Tab"),
        ScenarioStep(action="wait_for", selector="#panel"),
        ScenarioStep(action="assert_visible", selector="#panel"),
        ScenarioStep(action="assert_text", selector="#msg", text="Hello"),
        ScenarioStep(
            action="assert_text",
            text_by_lang={"ja": "こんにちは", "en": "Hello"},
        ),
        ScenarioStep(action="assert_url", value="/rules"),
        ScenarioStep(action="assert_script", text="Hiragana"),
        ScenarioStep(action="screenshot", path="final.png"),
    ]
    for step in steps:
        scenario_runner._execute_step(
            page,
            step,
            base_url=base_url,
            language="ja",
            timeout_ms=10_000,
            screenshot_dir=screenshot_dir,
        )

    assert ("goto", "http://example.test/rules", "networkidle", 10_000) in page.calls
    assert ("click", "#go", 2_000) in page.calls
    assert ("fill", "#name", "Alice", 10_000) in page.calls
    assert ("select", "#level", "hard", 10_000) in page.calls
    assert ("press", "#name", "Enter", 10_000) in page.calls
    assert ("keyboard.press", "Tab") in page.calls
    assert ("wait_for", "#panel", "visible", 10_000) in page.calls
    assert ("screenshot", str(screenshot_dir / "final.png"), True) in page.calls
    assert (screenshot_dir / "final.png").is_file()


def test_scenario_run_checks_per_language_expectations() -> None:
    scenario = ScenarioConfig(
        name="per-lang",
        expect_text=["Base"],
        expect_scripts=["Latin"],
        lang="en",
        languages={
            "ja": ScenarioLanguageExpectation(
                expect_text=["日本語"],
                expect_scripts=["Hiragana"],
                lang="ja",
            )
        },
    )
    ja = scenario_runner._effective_expectation(scenario, "ja")
    assert ja.expect_text == ["Base", "日本語"]
    assert ja.expect_scripts == ["Latin", "Hiragana"]
    assert ja.lang == "ja"
    en = scenario_runner._effective_expectation(scenario, "en")
    assert en.expect_text == ["Base"]
    assert en.expect_scripts == ["Latin"]
    assert en.lang == "en"

    step = ScenarioStep(
        action="assert_text", text="fallback", text_by_lang={"ja": "日本語"}
    )
    assert scenario_runner._resolve_expected_text(step, "ja") == "日本語"
    assert scenario_runner._resolve_expected_text(step, "en") == "fallback"
    with pytest.raises(ScenarioError, match="no text"):
        scenario_runner._resolve_expected_text(
            ScenarioStep(action="assert_text", text_by_lang={"ja": "日本語"}),
            "en",
        )


def test_scenario_failure_reports_step_and_screenshot(tmp_path: Path) -> None:
    page = FakePage(fail_on={("click", "#missing")})
    scenario = ScenarioConfig(
        name="broken",
        steps=[
            ScenarioStep(action="goto", url="/"),
            ScenarioStep(action="click", selector="#missing"),
            ScenarioStep(action="assert_visible", selector="#never"),
        ],
        screenshot_on_failure=True,
    )
    with pytest.raises(ScenarioError) as excinfo:
        scenario_runner._run_scenario_on_page(
            page,
            scenario,
            base_url="http://example.test/",
            language="ja",
            timeout_ms=1000,
            screenshot_dir=tmp_path / "shots",
            label="V6(L2)",
        )
    message = str(excinfo.value)
    assert "broken" in message
    assert "failed at step 2 (click)" in message
    assert "click failed" in message
    assert "failure-step-2.png" in message
    assert (tmp_path / "shots" / "failure-step-2.png").is_file()


def test_scenario_expectation_failure_reports_scenario() -> None:
    page = FakePage(
        html="<html lang='en'><body>Hello world</body></html>", lang="en"
    )
    scenario = ScenarioConfig(
        name="wrong-lang",
        expect_text=["日本語"],
        expect_scripts=["Hiragana"],
    )
    with pytest.raises(ScenarioError) as excinfo:
        scenario_runner._run_scenario_on_page(
            page,
            scenario,
            base_url="http://example.test/",
            language="ja",
            timeout_ms=1000,
            screenshot_dir=Path("/tmp/unused-scenarios"),
            label="V6(L2)",
        )
    message = str(excinfo.value)
    assert "wrong-lang" in message
    assert "expected text not found" in message
    assert "expected script not found" in message


def test_scenario_screenshot_path_escaping_is_rejected(tmp_path: Path) -> None:
    page = FakePage()
    screenshot_dir = tmp_path / "shots"
    for path, pattern in (
        ("../escape.png", "escapes"),
        ("/tmp/escape.png", "relative"),
    ):
        with pytest.raises(ScenarioError, match=pattern):
            scenario_runner._execute_step(
                page,
                ScenarioStep(action="screenshot", path=path),
                base_url="http://example.test/",
                language="ja",
                timeout_ms=1000,
                screenshot_dir=screenshot_dir,
            )


def test_run_scenarios_retries_and_deduplicates_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    attempts: list[dict] = []
    should_succeed = {"value": False}

    def fake_attempt(**kwargs) -> None:
        attempts.append(kwargs)
        if should_succeed["value"]:
            return
        if len(attempts) == 1:
            raise ScenarioError(
                "V6(L2) scenario 'flaky' failed at step 1 (click): transient"
            )
        raise ScenarioError(
            "V6(L2) scenario 'flaky' failed at step 1 (click): still failing"
        )

    monkeypatch.setattr(scenario_runner, "_run_attempt", fake_attempt)
    scenario = ScenarioConfig(name="flaky", url="http://example.test/", retries=1)
    errors = scenario_runner.run_scenarios(
        workspace_root=tmp_path,
        root=tmp_path,
        language="ja",
        scenarios=[scenario],
        label="V6(L2)",
    )
    assert len(attempts) == 2
    assert len(errors) == 1
    assert "still failing" in errors[0]
    assert "(after 2 attempts)" in errors[0]

    attempts.clear()
    should_succeed["value"] = True

    def succeed_on_second(**kwargs) -> None:
        attempts.append(kwargs)
        if len(attempts) == 1:
            raise ScenarioError("transient failure")

    monkeypatch.setattr(scenario_runner, "_run_attempt", succeed_on_second)
    errors = scenario_runner.run_scenarios(
        workspace_root=tmp_path,
        root=tmp_path,
        language="ja",
        scenarios=[scenario],
        label="V6(L2)",
    )
    assert errors == []
    assert len(attempts) == 2


def test_gui_errors_integrates_existing_browser_and_scenarios(
    monkeypatch: pytest.MonkeyPatch,
    sample_workspace: Path,
    tmp_path: Path,
) -> None:
    workspace = Workspace(sample_workspace)
    data = yaml.safe_load(workspace.config_path.read_text(encoding="utf-8"))
    data["checks"]["v6_commands"] = []
    data["checks"]["v6_browser"] = {
        "command": "python -m flask --app app run --port 9999",
        "url": "http://127.0.0.1:9999/",
        "expect_text": ["備品"],
        "timeout_seconds": 12,
        "executable_path": "/usr/bin/google-chrome",
    }
    data["checks"]["v6_scenarios"] = [
        {
            "name": "s1",
            "timeout_seconds": 5,
            "steps": [{"action": "assert_visible", "selector": "h1"}],
        }
    ]
    workspace.config_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    config = load_config(workspace)
    captured: dict = {}

    def fake_browser(language, root, config):  # noqa: ANN001
        captured["browser"] = (language, root)
        return []

    def fake_scenarios(**kwargs):
        captured["scenarios"] = kwargs
        return []

    monkeypatch.setattr(verify_runner, "_browser_check", fake_browser)
    monkeypatch.setattr(verify_runner, "run_scenarios", fake_scenarios)
    deploy = tmp_path / "deploy"
    errors = verify_runner._gui_errors(
        "ja", deploy, config, "V6(L2)", workspace=workspace
    )
    assert errors == []
    assert captured["browser"] == ("ja", deploy)
    kwargs = captured["scenarios"]
    assert kwargs["workspace_root"] == workspace.root
    assert kwargs["root"] == deploy
    assert kwargs["language"] == "ja"
    assert kwargs["fallback_command"] == config.checks.v6_browser.command
    assert kwargs["fallback_url"] == config.checks.v6_browser.url
    assert kwargs["fallback_timeout_seconds"] == 12
    assert kwargs["fallback_executable_path"] == "/usr/bin/google-chrome"
    assert [s.name for s in kwargs["scenarios"]] == ["s1"]
    assert kwargs["label"] == "V6(L2)"

    data["checks"]["v6_browser"] = None
    data["checks"]["v6_scenarios"] = []
    workspace.config_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    monkeypatch.setattr(verify_runner, "_browser_check", lambda *a, **k: [])
    config = load_config(workspace)
    errors = verify_runner._gui_errors(
        "ja", deploy, config, "V6(L2)", workspace=workspace
    )
    assert errors == ["V6(L2): no GUI checks configured"]


def test_check_v7_runs_scenarios_in_deploy(
    monkeypatch: pytest.MonkeyPatch,
    sample_workspace: Path,
    tmp_path: Path,
) -> None:
    workspace = Workspace(sample_workspace)
    data = yaml.safe_load(workspace.config_path.read_text(encoding="utf-8"))
    data["checks"]["v6_commands"] = []
    data["checks"]["setup_commands"] = []
    data["checks"]["v5_commands"] = ["true"]
    data["checks"]["v6_scenarios"] = [
        {"name": "deploy-flow", "url": "http://127.0.0.1:9/", "steps": []}
    ]
    workspace.config_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    deploy = tmp_path / "deploy"
    deploy.mkdir()
    manifest = Manifest(
        manifest_id=new_id("manifest"),
        project_id=data["project_id"],
        source_hash="sha256:" + "0" * 64,
        language="ja",
        target_languages=["ja"],
        glossary_hash="sha256:" + "0" * 64,
        translation_memory_version="sha256:" + "0" * 64,
        translation_engine=TranslationEngineInfo(name="openai_compatible"),
        generator_version="test",
        checks=["V0", "V1", "V2", "V3", "V4", "V5", "V6"],
        generated_at="2026-12-25T00:00:00+00:00",
    )
    (deploy / "cognatesync-manifest.json").write_text(
        manifest.model_dump_json(), encoding="utf-8"
    )
    captured: dict = {}

    def fake_run_scenarios(**kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(verify_runner, "run_scenarios", fake_run_scenarios)
    result = verify_runner.check_v7(workspace, "ja", deploy)
    assert result.passed, result.details
    assert captured["root"] == deploy
    assert captured["workspace_root"] == workspace.root
    assert captured["label"] == "V7(L3-GUI)"
    assert [s.name for s in captured["scenarios"]] == ["deploy-flow"]
