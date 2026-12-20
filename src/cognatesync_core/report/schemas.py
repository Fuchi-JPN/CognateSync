"""Stable JSON output schemas and process exit codes."""

from __future__ import annotations

from enum import IntEnum
from typing import Any

SCHEMA_VERSION = 1


class ExitCode(IntEnum):
    SUCCESS = 0
    GENERAL_ERROR = 1
    INPUT_ERROR = 2
    UNSUPPORTED = 3
    AUDIT_VIOLATION = 4
    VERIFY_FAILED = 5
    ENGINE_FAILURE = 6
    JOB_ERROR = 7


def _dump(items: list[Any] | None) -> list[Any]:
    if not items:
        return []
    return [item.model_dump() if hasattr(item, "model_dump") else item for item in items]


def make_result(
    command: str,
    *,
    status: str,
    exit_code: int,
    summary: dict[str, Any] | None = None,
    violations: list[Any] | None = None,
    unsupported: list[Any] | None = None,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the stable machine-readable CLI result payload."""
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "command": command,
        "status": status,
        "exit_code": int(exit_code),
        "summary": summary or {},
        "violations": _dump(violations),
        "unsupported": _dump(unsupported),
    }
    if data is not None:
        payload["data"] = data
    return payload
