"""Shared HTML/template walking utilities (used by Jinja2 and Nunjucks)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from cognatesync_core.audit.markers import Markers, parse_markers
from cognatesync_core.extract.base import ExtractionResult, MessageKeyUsage, Unit
from cognatesync_core.extract.treesitter_typescript import (
    collect_tokens,
    extract_typescript_treesitter,
    normalize_script,
)
from cognatesync_core.extract.typescript_adapter import _line_offsets, _position
from cognatesync_core.models import MarkerError, Unsupported

TRANSLATABLE_ATTRIBUTES = {"title", "placeholder", "alt", "aria-label"}
PLACEHOLDER_RE = re.compile(r"__COGNATESYNC_JINJA_(\d+)__")
_T_CALL_RE = re.compile(r"\bt\(\s*([^)]*)\)")
_QUOTED_KEY_RE = re.compile(r"(['\"])([^'\"]+)\1")


def collect_message_keys(raw: str, lineno: int, result: ExtractionResult) -> None:
    """Collect static and dynamic t() message key usages from a template construct."""
    for match in _T_CALL_RE.finditer(raw):
        args = match.group(1).strip()
        if not args:
            continue
        first = args.split(",", 1)[0].strip()
        quoted = _QUOTED_KEY_RE.fullmatch(first)
        if quoted:
            result.message_keys.append(MessageKeyUsage(key=quoted.group(2), line=lineno))
        else:
            result.message_keys.append(MessageKeyUsage(key=None, line=lineno, dynamic=True))


VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}

_SCRIPT_KIND_MAP = {
    "comment": "script-comment",
    "docstring": "script-docstring",
    "string": "script-string",
}


@dataclass
class ProtectedTemplate:
    transformed: str
    constructs: list[tuple[int, str]]
    comments: list[tuple[int, str]]
    replacements: list[tuple[str, str, int]] = field(default_factory=list)


@dataclass
class TemplateSpan:
    kind: str
    structure_path: str
    start: int
    end: int
    text: str


def unprotect_template(text: str, replacements: list[tuple[str, str, int]]) -> str:
    """Restore protected template constructs after text replacement."""
    for placeholder, raw, newlines in replacements:
        padded = placeholder + ("\n" * newlines)
        if padded in text:
            text = text.replace(padded, raw)
        else:
            text = text.replace(placeholder, raw)
    return text


class MarkerIndex:
    def __init__(self) -> None:
        self._same_line: dict[int, Markers] = {}
        self._next_line: dict[int, Markers] = {}

    def add(self, line: int, markers: Markers, standalone: bool) -> None:
        if not (markers.skip or markers.translate or markers.ids):
            return
        self._merge(self._same_line, line, markers)
        if standalone:
            self._merge(self._next_line, line, markers)

    @staticmethod
    def _merge(index: dict[int, Markers], line: int, markers: Markers) -> None:
        existing = index.setdefault(line, Markers())
        existing.skip = existing.skip or markers.skip
        existing.translate = existing.translate or markers.translate
        existing.ids.extend(markers.ids)

    def for_line(self, line: int) -> Markers:
        result = Markers()
        for markers in (self._same_line.get(line), self._next_line.get(line - 1)):
            if markers:
                result.skip = result.skip or markers.skip
                result.translate = result.translate or markers.translate
                result.ids.extend(markers.ids)
        return result


class PathBuilder:
    def __init__(self) -> None:
        self._counters: dict[tuple[str, str], int] = {}
        self._text_counters: dict[str, int] = {}
        self._stack: list[tuple[str, str]] = []

    def current(self) -> str:
        return self._stack[-1][1] if self._stack else "root"

    def push_tag(self, tag: str) -> str:
        parent = self.current()
        key = (parent, tag)
        index = self._counters.get(key, 0)
        self._counters[key] = index + 1
        path = f"{parent}/{tag}[{index}]"
        self._stack.append((tag, path))
        return path

    def pop_tag(self, tag: str) -> None:
        if self._stack and self._stack[-1][0] == tag:
            self._stack.pop()

    def text_path(self, parent: str) -> str:
        index = self._text_counters.get(parent, 0)
        self._text_counters[parent] = index + 1
        return f"{parent}/text[{index}]"

    def attr_path(self, parent: str, attr: str) -> str:
        return f"{parent}/@{attr}"


class TemplateParser(HTMLParser):
    def __init__(
        self,
        file: str,
        marker_index: MarkerIndex,
        transformed: str,
        record_spans: bool = False,
    ) -> None:
        super().__init__(convert_charrefs=False)
        self.file = file
        self.marker_index = marker_index
        self.transformed = transformed
        self.lines = transformed.splitlines()
        self.line_offsets = [0]
        for line in transformed.splitlines(keepends=True):
            self.line_offsets.append(self.line_offsets[-1] + len(line))
        self.record_spans = record_spans
        self.paths = PathBuilder()
        self.units: list[Unit] = []
        self.message_keys: list[MessageKeyUsage] = []
        self.marker_errors: list[MarkerError] = []
        self.unsupported: list[Unsupported] = []
        self.spans: list[TemplateSpan] = []
        self._raw_stack: list[str] = []
        self._script_chunks: list[str] = []
        self._script_base: tuple[int, int, int] | None = None
        self._script_path: str | None = None

    def _line(self) -> int:
        return self.getpos()[0]

    def _absolute(self, line: int, column: int) -> int:
        if line - 1 >= len(self.line_offsets):
            return 0
        return self.line_offsets[line - 1] + column

    def _handle_text(
        self,
        kind: str,
        text: str,
        structure_path: str,
        *,
        line: int | None = None,
        span_start: int | None = None,
    ) -> None:
        if line is None:
            line = self._line()
        markers = self.marker_index.for_line(line)
        if markers.skip:
            return
        visible = PLACEHOLDER_RE.sub("", text)
        if not visible.strip():
            return
        self.units.append(
            Unit.create(
                kind=kind,
                file=self.file,
                line=line,
                column=0,
                text=text.strip(),
                structure_path=structure_path,
                unit_id=markers.ids[0] if markers.ids else None,
            )
        )
        if self.record_spans and span_start is not None:
            self.spans.append(
                TemplateSpan(
                    kind=kind,
                    structure_path=structure_path,
                    start=span_start,
                    end=span_start + len(text),
                    text=text,
                )
            )

    def _handle_attributes(self, attrs: list[tuple[str, str | None]], element_path: str) -> None:
        line, offset = self.getpos()
        tag_text = self.get_starttag_text() or ""
        tag_start = self._absolute(line, offset)
        for name, value in attrs:
            if name not in TRANSLATABLE_ATTRIBUTES or value is None:
                continue
            structure_path = self.paths.attr_path(element_path, name)
            span_start = None
            if self.record_spans:
                pattern = re.compile(
                    rf'{re.escape(name)}\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))',
                    re.IGNORECASE,
                )
                match = pattern.search(tag_text)
                if match:
                    for group in (1, 2, 3):
                        if match.group(group) is not None:
                            span_start = tag_start + match.start(group)
                            break
            self._handle_text(
                "template-attribute",
                value,
                structure_path,
                line=line,
                span_start=span_start,
            )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element_path = self.paths.push_tag(tag)
        if tag in {"script", "style"}:
            self._raw_stack.append(tag)
            if tag == "script":
                self._script_chunks = []
                self._script_base = None
                self._script_path = element_path
        self._handle_attributes(attrs, element_path)
        if tag in VOID_TAGS:
            self.paths.pop_tag(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element_path = self.paths.push_tag(tag)
        self._handle_attributes(attrs, element_path)
        self.paths.pop_tag(tag)

    def handle_endtag(self, tag: str) -> None:
        self.paths.pop_tag(tag)
        if self._raw_stack and self._raw_stack[-1] == tag:
            self._raw_stack.pop()
            if tag == "script":
                self._finish_script()

    def handle_data(self, data: str) -> None:
        if self._raw_stack:
            if self._raw_stack[-1] == "script" and data:
                if self._script_base is None:
                    line, offset = self.getpos()
                    self._script_base = (
                        self._absolute(line, offset),
                        line,
                        offset,
                    )
                self._script_chunks.append(data)
            return
        line, offset = self.getpos()
        structure_path = self.paths.text_path(self.paths.current())
        span_start = self._absolute(line, offset) if self.record_spans else None
        self._handle_text(
            "template-text",
            data,
            structure_path,
            line=line,
            span_start=span_start,
        )

    def handle_comment(self, data: str) -> None:
        line, offset = self.getpos()
        markers = parse_markers(data)
        for bad in markers.invalid:
            self.marker_errors.append(MarkerError(file=self.file, line=line, marker=bad))
        prefix = self.lines[line - 1][:offset] if line - 1 < len(self.lines) else ""
        self.marker_index.add(line, markers, standalone=not prefix.strip())

    def _finish_script(self) -> None:
        chunks = self._script_chunks
        base = self._script_base
        script_path = self._script_path
        self._script_chunks = []
        self._script_base = None
        self._script_path = None
        if base is None or not "".join(chunks).strip():
            return
        _merge_inline_script(
            "".join(chunks),
            self.file,
            base[0],
            base[1],
            base[2],
            script_path or "root/script[0]",
            record_spans=self.record_spans,
            units=self.units,
            message_keys=self.message_keys,
            unsupported=self.unsupported,
            spans=self.spans,
        )


def _merge_inline_script(
    content: str,
    file: str,
    base_offset: int,
    base_line: int,
    base_column: int,
    script_path: str,
    *,
    record_spans: bool,
    units: list[Unit],
    message_keys: list[MessageKeyUsage],
    unsupported: list[Unsupported],
    spans: list[TemplateSpan],
) -> None:
    """Extract one inline <script> and merge units back into the template."""
    extraction = extract_typescript_treesitter(content, file=file)
    if extraction.unsupported:
        for entry in extraction.unsupported:
            unsupported.append(
                Unsupported(
                    file=file,
                    line=base_line + entry.line - 1,
                    kind=entry.kind,
                    message=entry.message,
                )
            )
        return
    tokens = collect_tokens(content) or []
    offsets = _line_offsets(content)
    token_at: dict[tuple[str, int, int], tuple[int, int, str]] = {}
    for kind, start, end, raw in tokens:
        line, column = _position(offsets, start)
        token_at[(kind, line, column)] = (start, end, raw)
    for unit in extraction.units:
        line = base_line + unit.line - 1
        column = unit.column + base_column if unit.line == 1 else unit.column
        end_line = base_line + unit.end_line - 1 if unit.end_line else None
        kind = _SCRIPT_KIND_MAP[unit.kind]
        structure_path = f"{script_path}/{unit.structure_path}"
        units.append(
            Unit.create(
                kind=kind,
                file=file,
                line=line,
                column=column,
                end_line=end_line,
                text=unit.text,
                structure_path=structure_path,
                unit_id=unit.unit_id,
            )
        )
        if record_spans:
            token = token_at.get((unit.kind, unit.line, unit.column))
            if token is None:
                continue
            start, end, raw = token
            if kind == "script-string" and raw.startswith("`"):
                # Template literals can contain interpolations; replacing the
                # whole literal would drop them, so they are not rewritten.
                continue
            spans.append(
                TemplateSpan(
                    kind=kind,
                    structure_path=structure_path,
                    start=base_offset + start,
                    end=base_offset + end,
                    text=raw,
                )
            )
    for usage in extraction.message_keys:
        message_keys.append(
            MessageKeyUsage(
                key=usage.key,
                line=base_line + usage.line - 1,
                dynamic=usage.dynamic,
            )
        )


class StructureParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.events: list[tuple] = []
        self._raw_stack: list[str] = []
        self._raw_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"} and tag not in VOID_TAGS:
            self._raw_stack.append(tag)
            self._raw_chunks.append("")
        kept = tuple(sorted((k, v) for k, v in attrs if k not in TRANSLATABLE_ATTRIBUTES))
        self.events.append(("start", tag, kept))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        kept = tuple(sorted((k, v) for k, v in attrs if k not in TRANSLATABLE_ATTRIBUTES))
        self.events.append(("startend", tag, kept))

    def handle_endtag(self, tag: str) -> None:
        if self._raw_stack and self._raw_stack[-1] == tag:
            kind = self._raw_stack.pop()
            content = self._raw_chunks.pop()
            if content.strip():
                if kind == "script":
                    self.events.append(("script", normalize_script(content)))
                else:
                    self.events.append(("style", content))
        self.events.append(("end", tag))

    def handle_data(self, data: str) -> None:
        if self._raw_stack:
            self._raw_chunks[-1] += data
            return
        visible = PLACEHOLDER_RE.sub("", data)
        if visible.strip():
            self.events.append(("text",))

    def handle_comment(self, data: str) -> None:
        self.events.append(("comment",))

    def handle_decl(self, decl: str) -> None:
        self.events.append(("decl", decl))

    def handle_pi(self, data: str) -> None:
        self.events.append(("pi", data))


def structure_events(transformed: str) -> list[tuple]:
    parser = StructureParser()
    parser.feed(transformed)
    parser.close()
    return parser.events

