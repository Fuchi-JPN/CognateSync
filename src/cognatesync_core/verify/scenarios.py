"""Playwright scenario runner and page expectations for V6/V7."""

from __future__ import annotations

import os
import re
import signal
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from cognatesync_core.langdetect import contains_target_language, script_present
from cognatesync_core.models import ScenarioConfig, ScenarioStep

_POLL_INTERVAL_SECONDS = 0.5
_DETAIL_LIMIT = 400
_SAFE_NAME_RE = re.compile(r"[^\w.-]+", re.UNICODE)


class ScenarioError(Exception):
    """Raised when a configured scenario cannot be executed or fails."""


def page_language_errors(
    html: str,
    page_lang: str | None,
    language: str,
    config: Any,
    *,
    prefix: str = "V6 browser",
) -> list[str]:
    """Validate page content against text/script/lang expectations."""
    errors: list[str] = []
    for expected in config.expect_text:
        if expected not in html:
            errors.append(f"{prefix}: expected text not found: {expected!r}")
    if config.expect_scripts:
        for script in config.expect_scripts:
            try:
                present = script_present(html, script)
            except ValueError:
                errors.append(f"{prefix}: unknown script: {script!r}")
                continue
            if not present:
                errors.append(f"{prefix}: expected script not found: {script}")
    elif not contains_target_language(html, language):
        errors.append(
            f"{prefix}: page contains no {language} text; configure "
            "checks.v6_browser.expect_scripts/expect_text/lang for precision"
        )
    if config.lang and (page_lang or "") != config.lang:
        errors.append(
            f"{prefix}: html lang attribute is {page_lang!r}, "
            f"expected {config.lang!r}"
        )
    return errors


def _effective_expectation(
    scenario: ScenarioConfig, language: str
) -> SimpleNamespace:
    per_language = scenario.languages.get(language)
    expect_text = list(scenario.expect_text)
    expect_scripts = list(scenario.expect_scripts)
    lang = scenario.lang
    if per_language is not None:
        expect_text.extend(per_language.expect_text)
        expect_scripts.extend(per_language.expect_scripts)
        if per_language.lang is not None:
            lang = per_language.lang
    return SimpleNamespace(
        expect_text=expect_text, expect_scripts=expect_scripts, lang=lang
    )


def _resolve_expected_text(step: ScenarioStep, language: str) -> str:
    if language in step.text_by_lang:
        return step.text_by_lang[language]
    if step.text is not None:
        return step.text
    raise ScenarioError(f"no text configured for language {language!r}")


def _one_line(value: object) -> str:
    text = str(value).strip()
    if not text:
        if isinstance(value, BaseException):
            return value.__class__.__name__
        return "error"
    return text.splitlines()[0].strip()[:_DETAIL_LIMIT]


def _scenario_screenshot_dir(
    workspace_root: Path, language: str, scenario_name: str
) -> Path:
    safe_scenario = _SAFE_NAME_RE.sub("_", scenario_name).strip("._") or "scenario"
    safe_language = _SAFE_NAME_RE.sub("_", language).strip("._") or "lang"
    return (
        workspace_root
        / ".cognatesync"
        / "scenarios"
        / safe_language
        / safe_scenario
    )


def _resolve_screenshot(screenshot_dir: Path, rel_path: str) -> Path:
    if Path(rel_path).is_absolute():
        raise ScenarioError("screenshot path must be relative")
    base = screenshot_dir.resolve()
    target = (base / rel_path).resolve()
    if not target.is_relative_to(base):
        raise ScenarioError("screenshot path escapes scenario directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _execute_step(
    page: Any,
    step: ScenarioStep,
    *,
    base_url: str,
    language: str,
    timeout_ms: int,
    screenshot_dir: Path,
) -> str | None:
    action = step.action
    timeout = (
        int(step.timeout_seconds * 1000)
        if step.timeout_seconds is not None
        else timeout_ms
    )
    if action == "goto":
        target = urllib.parse.urljoin(base_url, step.url or "")
        page.goto(target, wait_until="networkidle", timeout=timeout)
        return None
    if action == "click":
        page.click(step.selector, timeout=timeout)
        return None
    if action == "fill":
        page.fill(step.selector, step.value, timeout=timeout)
        return None
    if action == "select":
        page.select_option(step.selector, step.value, timeout=timeout)
        return None
    if action == "press":
        if step.selector:
            page.press(step.selector, step.value, timeout=timeout)
        else:
            page.keyboard.press(step.value)
        return None
    if action in ("wait_for", "assert_visible"):
        page.wait_for_selector(step.selector, state="visible", timeout=timeout)
        return None
    if action == "assert_text":
        expected = _resolve_expected_text(step, language)
        if step.selector:
            actual = page.locator(step.selector).first.inner_text(timeout=timeout)
        else:
            actual = page.locator("body").inner_text(timeout=timeout)
        if expected not in actual:
            raise ScenarioError(f"expected text not found: {expected!r}")
        return None
    if action == "assert_url":
        if step.value not in page.url:
            raise ScenarioError(
                f"expected {step.value!r} in URL, got {page.url!r}"
            )
        return None
    if action == "assert_script":
        script = _resolve_expected_text(step, language)
        try:
            present = script_present(page.content(), script)
        except ValueError as exc:
            raise ScenarioError(str(exc)) from exc
        if not present:
            raise ScenarioError(f"expected script not found: {script}")
        return None
    if action == "screenshot":
        target = _resolve_screenshot(screenshot_dir, step.path or "")
        page.screenshot(path=str(target), full_page=True)
        return str(target)
    raise ScenarioError(f"unsupported scenario action: {action!r}")


def _run_scenario_on_page(
    page: Any,
    scenario: ScenarioConfig,
    *,
    base_url: str,
    language: str,
    timeout_ms: int,
    screenshot_dir: Path,
    label: str,
) -> None:
    for index, step in enumerate(scenario.steps, start=1):
        try:
            _execute_step(
                page,
                step,
                base_url=base_url,
                language=language,
                timeout_ms=timeout_ms,
                screenshot_dir=screenshot_dir,
            )
        except Exception as exc:  # noqa: BLE001 - reported with step context
            detail = _one_line(exc)
            screenshot: str | None = None
            if scenario.screenshot_on_failure:
                try:
                    failure_path = _resolve_screenshot(
                        screenshot_dir, f"failure-step-{index}.png"
                    )
                    page.screenshot(path=str(failure_path), full_page=True)
                    screenshot = str(failure_path)
                except Exception:  # noqa: BLE001 - do not mask the step error
                    screenshot = None
            message = (
                f"{label} scenario {scenario.name!r} failed at step {index} "
                f"({step.action}): {detail}"
            )
            if screenshot:
                message += f" (screenshot: {screenshot})"
            raise ScenarioError(message) from exc

    expectation = _effective_expectation(scenario, language)
    try:
        html = page.content()
        page_lang = page.evaluate("document.documentElement.lang || ''")
    except Exception as exc:  # noqa: BLE001 - reported as scenario failure
        raise ScenarioError(
            f"{label} scenario {scenario.name!r} failed while reading page: "
            f"{_one_line(exc)}"
        ) from exc
    errors = page_language_errors(
        html,
        page_lang,
        language,
        expectation,
        prefix=f"{label} scenario {scenario.name!r}",
    )
    if errors:
        raise ScenarioError("; ".join(errors))


def _wait_for_url(
    url: str, process: subprocess.Popen | None, timeout_seconds: float
) -> str | None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if process is not None and process.poll() is not None:
            return f"server command exited early ({process.returncode})"
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status < 500:
                    return None
        except Exception:  # noqa: BLE001 - poll until timeout
            time.sleep(_POLL_INTERVAL_SECONDS)
    if process is not None and process.poll() is not None:
        return f"server command exited early ({process.returncode})"
    return f"URL not reachable within {timeout_seconds}s: {url}"


def _stop_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def _base_url_for(scenario: ScenarioConfig, fallback_url: str | None) -> str:
    if scenario.url:
        candidate = scenario.url
        if fallback_url and not urllib.parse.urlparse(candidate).scheme:
            candidate = urllib.parse.urljoin(fallback_url, candidate)
    elif fallback_url:
        candidate = fallback_url
    else:
        raise ScenarioError(
            "no URL configured (set scenario.url or checks.v6_browser.url)"
        )
    parsed = urllib.parse.urlparse(candidate)
    if not parsed.scheme or not parsed.netloc:
        raise ScenarioError(f"scenario URL must be absolute: {candidate!r}")
    return candidate


def _run_attempt(
    *,
    workspace_root: Path,
    root: Path,
    language: str,
    scenario: ScenarioConfig,
    command: str | None,
    base_url: str,
    timeout_seconds: float,
    executable_path: str | None,
    label: str,
) -> None:
    process: subprocess.Popen | None = None
    env = os.environ.copy()
    env.update({"COGNATESYNC_LANG": language})
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    try:
        if command:
            process = subprocess.Popen(
                command,
                shell=True,
                cwd=str(root),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
        problem = _wait_for_url(base_url, process, timeout_seconds)
        if problem is not None:
            raise ScenarioError(
                f"{label} scenario {scenario.name!r}: {problem}"
            )
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise ScenarioError(
                f"{label} scenario {scenario.name!r}: playwright is not installed"
            ) from exc
        timeout_ms = int(timeout_seconds * 1000)
        with sync_playwright() as playwright:
            launch_kwargs: dict[str, Any] = {"headless": True}
            if executable_path:
                launch_kwargs["executable_path"] = executable_path
            browser = playwright.chromium.launch(**launch_kwargs)
            try:
                page = browser.new_page()
                page.set_default_timeout(timeout_ms)
                try:
                    page.goto(
                        base_url,
                        wait_until="networkidle",
                        timeout=timeout_ms,
                    )
                except Exception as exc:  # noqa: BLE001 - report navigation failure
                    raise ScenarioError(
                        f"{label} scenario {scenario.name!r} failed to open "
                        f"{base_url}: {_one_line(exc)}"
                    ) from exc
                _run_scenario_on_page(
                    page,
                    scenario,
                    base_url=base_url,
                    language=language,
                    timeout_ms=timeout_ms,
                    screenshot_dir=_scenario_screenshot_dir(
                        workspace_root, language, scenario.name
                    ),
                    label=label,
                )
            finally:
                browser.close()
    finally:
        _stop_process(process)


def run_scenarios(
    *,
    workspace_root: Path,
    root: Path,
    language: str,
    scenarios: list[ScenarioConfig],
    fallback_command: str | None = None,
    fallback_url: str | None = None,
    fallback_timeout_seconds: float = 30.0,
    fallback_executable_path: str | None = None,
    label: str = "V6",
) -> list[str]:
    """Run configured Playwright scenarios and return validation errors."""
    errors: list[str] = []
    for scenario in scenarios:
        try:
            base_url = _base_url_for(scenario, fallback_url)
        except ScenarioError as exc:
            errors.append(f"{label} scenario {scenario.name!r}: {exc}")
            continue
        command = scenario.command or fallback_command
        timeout_seconds = (
            scenario.timeout_seconds
            if scenario.timeout_seconds is not None
            else fallback_timeout_seconds
        )
        executable_path = scenario.executable_path or fallback_executable_path
        attempts = 1 + scenario.retries
        last_error: str | None = None
        attempts_used = 0
        for attempt in range(1, attempts + 1):
            attempts_used = attempt
            try:
                _run_attempt(
                    workspace_root=workspace_root,
                    root=root,
                    language=language,
                    scenario=scenario,
                    command=command,
                    base_url=base_url,
                    timeout_seconds=timeout_seconds,
                    executable_path=executable_path,
                    label=label,
                )
                last_error = None
                break
            except ScenarioError as exc:
                last_error = str(exc)
            except Exception as exc:  # noqa: BLE001 - reported as scenario failure
                last_error = (
                    f"{label} scenario {scenario.name!r}: {_one_line(exc)}"
                )
        if last_error is not None:
            if attempts_used > 1:
                last_error = f"{last_error} (after {attempts_used} attempts)"
            errors.append(last_error)
    return errors


__all__ = [
    "ScenarioError",
    "page_language_errors",
    "run_scenarios",
]
