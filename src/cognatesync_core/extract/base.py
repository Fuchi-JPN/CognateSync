"""Common models for extraction results."""

from __future__ import annotations

import hashlib

from pydantic import BaseModel, Field

from cognatesync_core.models import MarkerError, Unsupported


def text_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


class Unit(BaseModel):
    """A translatable node extracted from the English source tree."""

    kind: str
    file: str
    line: int
    column: int = 0
    end_line: int | None = None
    structure_path: str | None = None
    text: str
    source_hash: str
    unit_id: str | None = None

    @classmethod
    def create(
        cls,
        *,
        kind: str,
        file: str,
        line: int,
        column: int = 0,
        text: str,
        end_line: int | None = None,
        structure_path: str | None = None,
        unit_id: str | None = None,
    ) -> Unit:
        return cls(
            kind=kind,
            file=file,
            line=line,
            column=column,
            end_line=end_line,
            structure_path=structure_path,
            text=text,
            source_hash=text_hash(text),
            unit_id=unit_id,
        )


class MessageKeyUsage(BaseModel):
    key: str | None = None
    line: int = 0
    dynamic: bool = False


class ExtractionResult(BaseModel):
    units: list[Unit] = Field(default_factory=list)
    message_keys: list[MessageKeyUsage] = Field(default_factory=list)
    unsupported: list[Unsupported] = Field(default_factory=list)
    marker_errors: list[MarkerError] = Field(default_factory=list)
