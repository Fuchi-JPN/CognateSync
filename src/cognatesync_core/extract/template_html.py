"""Shared HTML/template walking utilities (used by Jinja2 and Nunjucks)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from cognatesync_core.audit.markers import Markers, parse_markers
from cognatesync_core.extract.base import ExtractionResult, MessageKeyUsage, Unit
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
        self.marker_errors: list[MarkerError] = []
        self.spans: list[TemplateSpan] = []
        self._raw_stack: list[str] = []
        self.inline_scripts: list[int] = []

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

    def handle_data(self, data: str) -> None:
        if self._raw_stack:
            if self._raw_stack[-1] == "script" and data.strip():
                self.inline_scripts.append(self._line())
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


class StructureParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.events: list[tuple] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        kept = tuple(sorted((k, v) for k, v in attrs if k not in TRANSLATABLE_ATTRIBUTES))
        self.events.append(("start", tag, kept))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        kept = tuple(sorted((k, v) for k, v in attrs if k not in TRANSLATABLE_ATTRIBUTES))
        self.events.append(("startend", tag, kept))

    def handle_endtag(self, tag: str) -> None:
        self.events.append(("end", tag))

    def handle_data(self, data: str) -> None:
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


def inline_script_unsupported(parser: TemplateParser, file: str) -> list[Unsupported]:
    """Return unsupported entries for inline <script> content in a template."""
    return [
        Unsupported(
            file=file,
            line=line,
            kind="inline-script",
            message=(
                "inline <script> content is not audited or translated; "
                "move UI text to the message catalog"
            ),
        )
        for line in parser.inline_scripts
    ]
