"""Pydantic models for CognateSync assets, config, and reports."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from cognatesync_core.ids import is_valid_id, is_valid_message_key
from cognatesync_core.placeholders import extract_placeholders


class StrictModel(BaseModel):
    """Base model that rejects unknown fields (V0 schema strictness)."""

    model_config = ConfigDict(extra="forbid")


Status = Literal["draft", "approved", "review-required"]


class Term(StrictModel):
    id: str
    source: dict[str, str]
    target: dict[str, str] = Field(default_factory=dict)
    identifier: str | None = None
    status: Status = "draft"
    note: str | None = None

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        if not is_valid_id("term", value):
            raise ValueError("term id must be term_<ULID26>")
        return value

    @model_validator(mode="after")
    def _validate_source(self) -> Term:
        if not self.source:
            raise ValueError("term source must not be empty")
        return self


class Glossary(StrictModel):
    schema_version: int = 1
    project_id: str
    terms: list[Term] = Field(default_factory=list)

    @field_validator("project_id")
    @classmethod
    def _validate_project_id(cls, value: str) -> str:
        if not is_valid_id("project", value):
            raise ValueError("project_id must be proj_<ULID26>")
        return value

    @model_validator(mode="after")
    def _validate_unique(self) -> Glossary:
        ids = [term.id for term in self.terms]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate term id")
        return self


class MessageEntry(StrictModel):
    key: str
    text: str
    placeholders: list[str] = Field(default_factory=list)
    status: Status = "draft"

    @field_validator("key")
    @classmethod
    def _validate_key(cls, value: str) -> str:
        if not is_valid_message_key(value):
            raise ValueError("message key must be dot-separated lowercase")
        return value

    @model_validator(mode="after")
    def _validate_placeholders(self) -> MessageEntry:
        found = extract_placeholders(self.text)
        if set(found) != set(self.placeholders):
            raise ValueError(
                f"placeholders mismatch for key {self.key}: "
                f"declared {self.placeholders}, found {found}"
            )
        return self


class MessageCatalog(StrictModel):
    schema_version: int = 1
    project_id: str
    language: str
    messages: list[MessageEntry] = Field(default_factory=list)

    @field_validator("project_id")
    @classmethod
    def _validate_project_id(cls, value: str) -> str:
        if not is_valid_id("project", value):
            raise ValueError("project_id must be proj_<ULID26>")
        return value

    @model_validator(mode="after")
    def _validate_unique(self) -> MessageCatalog:
        keys = [message.key for message in self.messages]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate message key")
        return self


class I18nConfig(StrictModel):
    function: str = "t"
    catalog_dir: str = "locales"


PROMPT_PROFILES = ("default", "comment", "ui", "document")


class RetryConfig(StrictModel):
    max_attempts: int = 3
    backoff_seconds: float = 1.0

    @field_validator("max_attempts")
    @classmethod
    def _validate_max_attempts(cls, value: int) -> int:
        if value < 1:
            raise ValueError("max_attempts must be at least 1")
        return value

    @field_validator("backoff_seconds")
    @classmethod
    def _validate_backoff_seconds(cls, value: float) -> float:
        if value < 0:
            raise ValueError("backoff_seconds must not be negative")
        return value


class TranslationConfig(StrictModel):
    engine: str = "openai_compatible"
    endpoint: str = ""
    model: str = ""
    api_key_env: str = ""
    params: dict[str, Any] = Field(default_factory=dict)
    concurrency: int = 1
    retry: RetryConfig = Field(default_factory=RetryConfig)
    checkpoint_every: int = 50
    context_lines: int = 2
    context_max_chars: int = 400
    prompt_profile: str = "default"
    split_threshold: int = 2000
    tm_enabled: bool = True
    tm_min_chars: int = 40

    @field_validator("concurrency")
    @classmethod
    def _validate_concurrency(cls, value: int) -> int:
        if value < 1:
            raise ValueError("concurrency must be at least 1")
        return value

    @field_validator("checkpoint_every")
    @classmethod
    def _validate_checkpoint_every(cls, value: int) -> int:
        if value < 1:
            raise ValueError("checkpoint_every must be at least 1")
        return value

    @field_validator("context_lines", "context_max_chars", "tm_min_chars")
    @classmethod
    def _validate_non_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("must not be negative")
        return value

    @field_validator("split_threshold")
    @classmethod
    def _validate_split_threshold(cls, value: int) -> int:
        if value < 1:
            raise ValueError("split_threshold must be at least 1")
        return value

    @field_validator("prompt_profile")
    @classmethod
    def _validate_prompt_profile(cls, value: str) -> str:
        if value not in PROMPT_PROFILES:
            raise ValueError(f"prompt_profile must be one of {sorted(PROMPT_PROFILES)}")
        return value


class BrowserCheckConfig(StrictModel):
    command: str
    url: str
    expect_text: list[str] = Field(default_factory=list)
    expect_scripts: list[str] = Field(default_factory=list)
    lang: str | None = None
    timeout_seconds: float = 30.0
    executable_path: str | None = None


SCENARIO_ACTIONS = (
    "goto",
    "click",
    "fill",
    "select",
    "press",
    "wait_for",
    "assert_text",
    "assert_visible",
    "assert_url",
    "assert_script",
    "screenshot",
)


class ScenarioStep(StrictModel):
    action: str
    selector: str | None = None
    value: str | None = None
    text: str | None = None
    text_by_lang: dict[str, str] = Field(default_factory=dict)
    url: str | None = None
    path: str | None = None
    timeout_seconds: float | None = None

    @field_validator("action")
    @classmethod
    def _validate_action(cls, value: str) -> str:
        if value not in SCENARIO_ACTIONS:
            raise ValueError(f"scenario action must be one of {sorted(SCENARIO_ACTIONS)}")
        return value

    @field_validator("timeout_seconds")
    @classmethod
    def _validate_timeout(cls, value: float | None) -> float | None:
        if value is not None and value <= 0:
            raise ValueError("timeout_seconds must be positive")
        return value

    @model_validator(mode="after")
    def _validate_required_fields(self) -> ScenarioStep:
        action = self.action

        def require(field: str) -> None:
            if getattr(self, field) in (None, "", {}):
                raise ValueError(f"{action} requires {field}")

        if action == "goto":
            require("url")
        elif action in ("click", "assert_visible", "wait_for"):
            require("selector")
        elif action in ("fill", "select"):
            require("selector")
            require("value")
        elif action == "press":
            require("value")
        elif action in ("assert_text", "assert_script"):
            if self.text is None and not self.text_by_lang:
                raise ValueError(f"{action} requires text or text_by_lang")
        elif action == "assert_url":
            require("value")
        elif action == "screenshot":
            require("path")
        return self


class ScenarioLanguageExpectation(StrictModel):
    expect_text: list[str] = Field(default_factory=list)
    expect_scripts: list[str] = Field(default_factory=list)
    lang: str | None = None


class ScenarioConfig(StrictModel):
    name: str
    url: str | None = None
    command: str | None = None
    steps: list[ScenarioStep] = Field(default_factory=list)
    expect_text: list[str] = Field(default_factory=list)
    expect_scripts: list[str] = Field(default_factory=list)
    lang: str | None = None
    languages: dict[str, ScenarioLanguageExpectation] = Field(default_factory=dict)
    timeout_seconds: float | None = None
    retries: int = 0
    executable_path: str | None = None
    screenshot_on_failure: bool = True

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("scenario name must not be empty")
        return value

    @field_validator("retries")
    @classmethod
    def _validate_retries(cls, value: int) -> int:
        if value < 0:
            raise ValueError("retries must be non-negative")
        return value

    @field_validator("timeout_seconds")
    @classmethod
    def _validate_timeout(cls, value: float | None) -> float | None:
        if value is not None and value <= 0:
            raise ValueError("timeout_seconds must be positive")
        return value


class ChecksConfig(StrictModel):
    setup_commands: list[str] = Field(default_factory=list)
    v5_commands: list[str] = Field(default_factory=list)
    v6_commands: list[str] = Field(default_factory=list)
    v6_browser: BrowserCheckConfig | None = None
    v6_scenarios: list[ScenarioConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_v6_scenarios(self) -> ChecksConfig:
        names = [scenario.name for scenario in self.v6_scenarios]
        if len(names) != len(set(names)):
            raise ValueError("duplicate v6 scenario name")
        return self


class ScanConfig(StrictModel):
    include: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)
    respect_gitignore: bool = True
    use_default_excludes: bool = True
    max_file_bytes: int | None = None
    follow_symlinks: bool = False

    @field_validator("max_file_bytes")
    @classmethod
    def _validate_max_file_bytes(cls, value: int | None) -> int | None:
        if value is not None and value <= 0:
            raise ValueError("max_file_bytes must be positive")
        return value


class Config(StrictModel):
    schema_version: int = 1
    project_id: str
    name: str
    source_lang: str = "en"
    target_langs: list[str] = Field(default_factory=lambda: ["ja"])
    reference_stack: Literal["python-flask", "node-express"] = "python-flask"
    i18n: I18nConfig = Field(default_factory=I18nConfig)
    translation: TranslationConfig = Field(default_factory=TranslationConfig)
    checks: ChecksConfig = Field(default_factory=ChecksConfig)
    scan: ScanConfig = Field(default_factory=ScanConfig)

    @field_validator("project_id")
    @classmethod
    def _validate_project_id(cls, value: str) -> str:
        if not is_valid_id("project", value):
            raise ValueError("project_id must be proj_<ULID26>")
        return value


_PROJECT_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]*$")


def _validate_manifest_path(value: str, label: str) -> str:
    normalized = value.replace("\\", "/").strip()
    path = PurePosixPath(normalized)
    if (
        not normalized
        or path.is_absolute()
        or ".." in path.parts
        or not path.parts
    ):
        raise ValueError(f"{label} must be a relative path inside the monorepo")
    return path.as_posix().rstrip("/")


class ProjectSpec(StrictModel):
    name: str
    path: str
    depends_on: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        if not _PROJECT_NAME_RE.match(value):
            raise ValueError(
                "project name must start with a lowercase letter and contain "
                "only lowercase letters, digits, '_' or '-'"
            )
        return value

    @field_validator("path")
    @classmethod
    def _validate_path(cls, value: str) -> str:
        return _validate_manifest_path(value, "project path")

    @field_validator("depends_on")
    @classmethod
    def _validate_depends(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("duplicate project dependency")
        for dependency in value:
            if not _PROJECT_NAME_RE.match(dependency):
                raise ValueError(f"invalid dependency name: {dependency!r}")
        return value


class ProjectsManifest(StrictModel):
    schema_version: int = 1
    shared_glossary: str | None = ".cognatesync/glossary.yaml"
    projects: list[ProjectSpec] = Field(default_factory=list)

    @field_validator("shared_glossary")
    @classmethod
    def _validate_shared_glossary(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_manifest_path(value, "shared_glossary")

    @model_validator(mode="after")
    def _validate_projects(self) -> ProjectsManifest:
        if not self.projects:
            raise ValueError("projects must not be empty")
        names = [project.name for project in self.projects]
        if len(names) != len(set(names)):
            raise ValueError("duplicate project name")
        paths = sorted(project.path for project in self.projects)
        for left, right in zip(paths, paths[1:], strict=False):
            if right == left or right.startswith(left + "/"):
                raise ValueError("project paths must not overlap")
        name_set = set(names)
        graph: dict[str, list[str]] = {}
        for project in self.projects:
            for dependency in project.depends_on:
                if dependency == project.name:
                    raise ValueError(f"project {project.name!r} cannot depend on itself")
                if dependency not in name_set:
                    raise ValueError(
                        f"project {project.name!r} depends on unknown project "
                        f"{dependency!r}"
                    )
            graph[project.name] = project.depends_on
        states: dict[str, int] = {}

        def visit(name: str) -> None:
            state = states.get(name, 0)
            if state == 1:
                raise ValueError("dependency cycle detected")
            if state == 2:
                return
            states[name] = 1
            for dependency in graph[name]:
                visit(dependency)
            states[name] = 2

        for name in graph:
            visit(name)
        return self


class Violation(StrictModel):
    code: str
    file: str
    line: int
    kind: str
    message: str
    suggestion: str | None = None
    unit_id: str | None = None


class Unsupported(StrictModel):
    file: str
    line: int
    kind: str
    message: str


class MarkerError(StrictModel):
    file: str
    line: int
    marker: str


UnitStatus = Literal["new", "translated", "approved", "changed", "review-required", "deleted"]
SourceStatus = Literal["new", "changed", "review-required", "deleted"]


class TranslationText(StrictModel):
    lang: str
    text: str


class TranslationOrigin(StrictModel):
    model: str | None = None
    engine: str | None = None
    config_hash: str | None = None
    cache: Literal["hit", "miss"] | None = None
    tm_hash: str | None = None
    tm_source: str | None = None


class LedgerUnit(StrictModel):
    id: str
    kind: str
    path: str
    structure_path: str | None = None
    message_key: str | None = None
    source_hash: str
    source_text: str = ""
    status: SourceStatus = "new"
    translations: dict[str, TranslationText] = Field(default_factory=dict)
    translation_statuses: dict[str, UnitStatus] = Field(default_factory=dict)
    origins: dict[str, TranslationOrigin] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        if not is_valid_id("translation_unit", value):
            raise ValueError("translation unit id must be cs_<ULID26>")
        return value


class Ledger(StrictModel):
    schema_version: int = 2
    project_id: str
    units: list[LedgerUnit] = Field(default_factory=list)

    @field_validator("project_id")
    @classmethod
    def _validate_project_id(cls, value: str) -> str:
        if not is_valid_id("project", value):
            raise ValueError("project_id must be proj_<ULID26>")
        return value

    @model_validator(mode="after")
    def _validate_unique(self) -> Ledger:
        ids = [unit.id for unit in self.units]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate translation unit id")
        return self


class TranslationEngineInfo(StrictModel):
    name: str
    version: str = ""
    configuration_hash: str = ""


class Manifest(StrictModel):
    schema_version: int = 1
    manifest_id: str
    project_id: str
    source_commit: str | None = None
    source_hash: str
    language: str
    target_languages: list[str] = Field(default_factory=list)
    glossary_hash: str
    translation_memory_version: str
    translation_engine: TranslationEngineInfo
    generator_version: str
    checks: list[str]
    generated_at: str

    @field_validator("manifest_id")
    @classmethod
    def _validate_manifest_id(cls, value: str) -> str:
        if not is_valid_id("manifest", value):
            raise ValueError("manifest_id must be man_<ULID26>")
        return value

    @field_validator("project_id")
    @classmethod
    def _validate_project_id(cls, value: str) -> str:
        if not is_valid_id("project", value):
            raise ValueError("project_id must be proj_<ULID26>")
        return value


class CheckResult(StrictModel):
    id: str
    name: str
    passed: bool
    details: list[str] = Field(default_factory=list)


class VerifyReport(StrictModel):
    schema_version: int = 1
    language: str
    suite: str
    passed: bool
    checks: list[CheckResult] = Field(default_factory=list)
    generated_at: str


class OverrideEntry(StrictModel):
    unit_id: str
    text: str
    note: str | None = None

    @field_validator("unit_id")
    @classmethod
    def _validate_unit_id(cls, value: str) -> str:
        if not is_valid_id("translation_unit", value):
            raise ValueError("unit_id must be cs_<ULID26>")
        return value


class OverrideFile(StrictModel):
    schema_version: int = 1
    project_id: str
    language: str
    entries: list[OverrideEntry] = Field(default_factory=list)

    @field_validator("project_id")
    @classmethod
    def _validate_project_id(cls, value: str) -> str:
        if not is_valid_id("project", value):
            raise ValueError("project_id must be proj_<ULID26>")
        return value

    @model_validator(mode="after")
    def _validate_unique(self) -> OverrideFile:
        ids = [entry.unit_id for entry in self.entries]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate override unit_id")
        return self
