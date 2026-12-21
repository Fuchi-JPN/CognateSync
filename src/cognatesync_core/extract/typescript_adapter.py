"""TypeScript/JavaScript source extraction (lexical scanner).

M1-C uses a quote/comment-aware lexical scanner instead of a full AST:
- comments: // line comments, /* block comments */, /** JSDoc */ (docstring)
- string literals: '...', "...", and template literals (constant parts only)
- message keys: t("literal") call sites (literal vs dynamic)
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass

from cognatesync_core.audit.markers import Markers, parse_markers, strip_markers
from cognatesync_core.extract.base import ExtractionResult, MessageKeyUsage, Unit
from cognatesync_core.models import MarkerError, Unsupported

_TECHNICAL_COMMENT_PREFIXES = (
    "eslint",
    "@ts-",
    "prettier-ignore",
    "ts-ignore",
    "istanbul ignore",
    "c8 ignore",
)


@dataclass
class _Comment:
    kind: str  # "comment" | "docstring"
    start: int
    end: int
    content: str
    raw: str


@dataclass
class _StringLiteral:
    start: int
    end: int
    text: str
    has_expressions: bool = False


def _line_offsets(source: str) -> list[int]:
    offsets = [0]
    for line in source.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def _position(offsets: list[int], pos: int) -> tuple[int, int]:
    index = bisect.bisect_right(offsets, pos) - 1
    index = max(0, min(index, len(offsets) - 1))
    return index + 1, pos - offsets[index]


def _clean_block(inner: str, is_doc: bool) -> str:
    if not is_doc:
        return inner.strip()
    cleaned: list[str] = []
    for line in inner.splitlines():
        stripped = line.strip()
        if stripped.startswith("*"):
            stripped = stripped[1:].lstrip()
        cleaned.append(stripped)
    return "\n".join(cleaned).strip()


def _skip_quoted(source: str, start: int) -> int:
    quote = source[start]
    index = start + 1
    length = len(source)
    while index < length:
        char = source[index]
        if char == "\\":
            index += 2
            continue
        if char == quote:
            return index + 1
        index += 1
    return length


def _scan(source: str) -> tuple[list[_Comment], list[_StringLiteral]]:
    comments: list[_Comment] = []
    strings: list[_StringLiteral] = []
    length = len(source)
    index = 0
    while index < length:
        char = source[index]
        if char == "/" and index + 1 < length:
            nxt = source[index + 1]
            if nxt == "/":
                end = source.find("\n", index)
                if end == -1:
                    end = length
                raw = source[index:end]
                comments.append(_Comment("comment", index, end, raw[2:].strip(), raw))
                index = end
                continue
            if nxt == "*":
                end = source.find("*/", index + 2)
                if end == -1:
                    end = length - 2
                raw = source[index : end + 2]
                is_doc = raw.startswith("/**") and len(raw) > 4
                kind = "docstring" if is_doc else "comment"
                content = _clean_block(raw[2:-2], is_doc)
                comments.append(_Comment(kind, index, end + 2, content, raw))
                index = end + 2
                continue
        if char in ("'", '"'):
            end = _skip_quoted(source, index)
            text = source[index + 1 : max(index + 1, end - 1)]
            strings.append(_StringLiteral(index, end, text))
            index = end
            continue
        if char == "`":
            cursor = index + 1
            constant_parts: list[str] = []
            segment_start = cursor
            has_expressions = False
            while cursor < length:
                current = source[cursor]
                if current == "\\":
                    cursor += 2
                    continue
                if current == "`":
                    constant_parts.append(source[segment_start:cursor])
                    cursor += 1
                    break
                if current == "$" and cursor + 1 < length and source[cursor + 1] == "{":
                    constant_parts.append(source[segment_start:cursor])
                    has_expressions = True
                    depth = 1
                    cursor += 2
                    while cursor < length and depth > 0:
                        inner_char = source[cursor]
                        if inner_char == "\\":
                            cursor += 2
                            continue
                        if inner_char in ("'", '"', "`"):
                            cursor = _skip_quoted(source, cursor)
                            continue
                        if inner_char == "{":
                            depth += 1
                        elif inner_char == "}":
                            depth -= 1
                        cursor += 1
                    segment_start = cursor
                    continue
                cursor += 1
            strings.append(
                _StringLiteral(index, min(cursor, length), "".join(constant_parts), has_expressions)
            )
            index = max(cursor, index + 1)
            continue
        index += 1
    return comments, strings


class _MarkerIndex:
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

    def for_node(self, start_line: int, end_line: int) -> Markers:
        result = Markers()
        for line in {start_line, end_line}:
            markers = self._same_line.get(line)
            if markers:
                result.skip = result.skip or markers.skip
                result.translate = result.translate or markers.translate
                result.ids.extend(markers.ids)
        markers = self._next_line.get(start_line - 1)
        if markers:
            result.skip = result.skip or markers.skip
            result.translate = result.translate or markers.translate
            result.ids.extend(markers.ids)
        return result


def _mask_comments(source: str, comments: list[_Comment]) -> str:
    chars = list(source)
    for comment in comments:
        for index in range(comment.start, min(comment.end, len(chars))):
            if chars[index] != "\n":
                chars[index] = " "
    return "".join(chars)


def _build_result(
    source: str,
    file: str,
    i18n_function: str,
    comments: list[_Comment],
    strings: list[_StringLiteral],
) -> ExtractionResult:
    """Build the extraction result from scanned comments and string literals.

    Shared by the lexical scanner and the tree-sitter adapter so that both
    produce identical units, message keys, and marker handling.
    """
    result = ExtractionResult()
    offsets = _line_offsets(source)
    marker_index = _MarkerIndex()
    for comment in comments:
        line, column = _position(offsets, comment.start)
        lowered = comment.content.lower()
        if any(lowered.startswith(prefix) for prefix in _TECHNICAL_COMMENT_PREFIXES):
            continue
        markers = parse_markers(comment.content)
        for bad in markers.invalid:
            result.marker_errors.append(MarkerError(file=file, line=line, marker=bad))
        line_start = offsets[line - 1]
        standalone = not source[line_start : comment.start].strip()
        marker_index.add(line, markers, standalone)
        if markers.skip:
            continue
        text = strip_markers(comment.content)
        if not text:
            continue
        result.units.append(
            Unit.create(
                kind=comment.kind,
                file=file,
                line=line,
                column=column,
                end_line=_position(offsets, max(comment.end - 1, comment.start))[0],
                text=text,
                unit_id=markers.ids[0] if markers.ids else None,
            )
        )

    masked = _mask_comments(source, comments)
    call_pattern = re.compile(rf"\b{re.escape(i18n_function)}\s*\(")
    key_string_starts: set[int] = set()
    for match in call_pattern.finditer(masked):
        prefix = masked[max(0, match.start() - 20) : match.start()]
        if re.search(r"\bfunction\s+$", prefix):
            continue
        cursor = match.end()
        while cursor < len(masked) and masked[cursor] in " \t\r\n":
            cursor += 1
        line, _ = _position(offsets, match.start())
        if cursor < len(masked) and masked[cursor] in ("'", '"'):
            quote = masked[cursor]
            end = cursor + 1
            while end < len(masked):
                char = masked[end]
                if char == "\\":
                    end += 2
                    continue
                if char == quote:
                    break
                end += 1
            key_string_starts.add(cursor)
            key = source[cursor + 1 : end]
            result.message_keys.append(MessageKeyUsage(key=key, line=line))
        else:
            result.message_keys.append(MessageKeyUsage(key=None, line=line, dynamic=True))

    for literal in strings:
        if literal.start in key_string_starts:
            continue
        line, column = _position(offsets, literal.start)
        end_line, _ = _position(offsets, max(literal.end - 1, literal.start))
        markers = marker_index.for_node(line, end_line)
        if markers.skip:
            continue
        if not literal.text.strip():
            continue
        result.units.append(
            Unit.create(
                kind="string",
                file=file,
                line=line,
                column=column,
                end_line=end_line,
                text=literal.text,
                unit_id=markers.ids[0] if markers.ids else None,
            )
        )

    groups: dict[str, list[Unit]] = {}
    for unit in result.units:
        groups.setdefault(unit.kind, []).append(unit)
    for kind, items in groups.items():
        items.sort(key=lambda item: (item.line, item.column))
        for index, unit in enumerate(items):
            unit.structure_path = f"{kind}/{index}"
    return result


def extract_typescript(
    source: str, file: str = "<string>", i18n_function: str = "t"
) -> ExtractionResult:
    """Extract comments, JSDoc, strings, and message key usages (lexical)."""
    result = ExtractionResult()
    try:
        comments, strings = _scan(source)
    except Exception as exc:  # pragma: no cover - defensive
        result.unsupported.append(
            Unsupported(file=file, line=1, kind="script-lex-error", message=str(exc))
        )
        return result
    return _build_result(source, file, i18n_function, comments, strings)


def strip_comments(source: str) -> str:
    """Return source with all comments removed (used for structural comparison)."""
    comments, _ = _scan(source)
    parts: list[str] = []
    last = 0
    for comment in comments:
        parts.append(source[last : comment.start])
        parts.append(" ")
        last = comment.end
    parts.append(source[last:])
    return "".join(parts)
