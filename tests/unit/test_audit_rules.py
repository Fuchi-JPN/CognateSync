"""Tests for audit rules and the audit runner."""

from __future__ import annotations

from pathlib import Path

import pytest

from cognatesync_core.audit.rules import is_natural_language
from cognatesync_core.audit.runner import exit_code_for, run_audit
from cognatesync_core.report.schemas import ExitCode
from cognatesync_core.workspace import Workspace


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hello world", True),
        ("No equipment to display.", True),
        ("pending", False),
        ("utf-8", False),
        ("https://example.com/a", False),
        ("/items/{id}", False),
        ("SELECT * FROM items", False),
        ("在庫", True),
        ("Hello {name}", True),
        ("{count}", False),
        ("application/json", False),
        ("Search inventory", True),
        ("", False),
    ],
)
def test_is_natural_language(text: str, expected: bool) -> None:
    assert is_natural_language(text) is expected


def test_clean_fixture_passes(sample_workspace: Path) -> None:
    result = run_audit(Workspace(sample_workspace))
    assert result.violations == []
    assert result.unsupported == []
    assert exit_code_for(result) == ExitCode.SUCCESS
    assert result.unit_count > 0
    assert result.message_key_count > 0


def test_violations_detected(sample_workspace: Path) -> None:
    bad = sample_workspace / "app" / "bad.py"
    bad.write_text(
        'MESSAGE = "Hello world"\n'
        "# 日本語のコメント\n"
        "def f():\n"
        '    """日本語の説明"""\n'
        '    return t("missing.key")\n',
        encoding="utf-8",
    )
    result = run_audit(Workspace(sample_workspace))
    codes = {violation.code for violation in result.violations}
    assert "CS-A001" in codes
    assert "CS-A002" in codes
    assert "CS-A003" in codes
    assert exit_code_for(result) == ExitCode.AUDIT_VIOLATION


def test_non_latin_comments_are_flagged(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "korean.py").write_text(
        "# 재고 관리\n", encoding="utf-8"
    )
    (sample_workspace / "app" / "russian.py").write_text(
        "# Привет мир\n", encoding="utf-8"
    )
    result = run_audit(Workspace(sample_workspace))
    flagged = {violation.file for violation in result.violations}
    assert any(path.endswith("korean.py") for path in flagged)
    assert any(path.endswith("russian.py") for path in flagged)


def test_accented_latin_comment_is_not_flagged(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "accent.py").write_text(
        "# Gestion des équipements\n", encoding="utf-8"
    )
    result = run_audit(Workspace(sample_workspace))
    assert not any(
        violation.file.endswith("accent.py") for violation in result.violations
    )


def test_syntax_error_is_unsupported(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    result = run_audit(Workspace(sample_workspace))
    assert result.unsupported
    assert exit_code_for(result) == ExitCode.UNSUPPORTED


def test_dynamic_key_and_invalid_marker(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "dynamic.py").write_text(
        "# cognate:id=bad\ndef f(k):\n    return t(k)\n",
        encoding="utf-8",
    )
    result = run_audit(Workspace(sample_workspace))
    codes = {violation.code for violation in result.violations}
    assert "CS-A004" in codes
    assert "CS-A005" in codes


def test_template_single_word_label_is_violation(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "templates" / "bad.html").write_text(
        '<button type="submit">Add</button>\n<span>B</span>\n', encoding="utf-8"
    )
    result = run_audit(Workspace(sample_workspace))
    violations = [v for v in result.violations if v.file.endswith("bad.html")]
    assert any(v.code == "CS-A001" and v.line == 1 for v in violations)
    assert not any(v.line == 2 for v in violations)


def test_template_dynamic_key_is_violation(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "templates" / "dyn.html").write_text(
        "{{ t(label) }}\n", encoding="utf-8"
    )
    result = run_audit(Workspace(sample_workspace))
    assert any(v.code == "CS-A005" for v in result.violations)


def test_inline_script_is_translatable(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "templates" / "script.html").write_text(
        '<script>\n// Deal cards to every player.\nconst label = "Deal cards";\n</script>\n',
        encoding="utf-8",
    )
    result = run_audit(Workspace(sample_workspace))
    assert not result.unsupported
    assert not result.violations


def test_pragma_is_not_natural_language(sample_workspace: Path) -> None:
    (sample_workspace / "app" / "pragma.py").write_text(
        'conn.execute("PRAGMA foreign_keys=ON")\n', encoding="utf-8"
    )
    result = run_audit(Workspace(sample_workspace))
    assert not any(v.file.endswith("pragma.py") for v in result.violations)
