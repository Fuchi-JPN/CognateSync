"""Tree-sitter based TypeScript/TSX extraction (prototype adapter).

Parsing and token discovery use tree-sitter (TypeScript and TSX grammars);
unit construction, marker handling, and message-key detection reuse the
shared post-processing of the lexical scanner so both adapters produce
identical results for valid sources. Syntax errors become ``unsupported``
instead of being silently ignored.
"""

from __future__ import annotations

import bisect
import threading

import tree_sitter_typescript
from tree_sitter import Language, Parser

from cognatesync_core.extract.base import ExtractionResult, Unit
from cognatesync_core.extract.typescript_adapter import (
    _build_result,
    _clean_block,
    _Comment,
    _line_offsets,
    _position,
    _StringLiteral,
    strip_comments,
)
from cognatesync_core.models import Unsupported

TSX_SUFFIXES = {".tsx", ".jsx"}

_PARSER_LOCAL = threading.local()


def _parser(tsx: bool) -> Parser:
    """Return a thread-local parser for the TypeScript or TSX grammar."""
    cache = getattr(_PARSER_LOCAL, "parsers", None)
    if cache is None:
        cache = {}
        _PARSER_LOCAL.parsers = cache
    key = "tsx" if tsx else "ts"
    parser = cache.get(key)
    if parser is None:
        language = Language(
            tree_sitter_typescript.language_tsx()
            if tsx
            else tree_sitter_typescript.language_typescript()
        )
        parser = Parser(language)
        cache[key] = parser
    return parser


def _char_byte_offsets(source: str) -> list[int]:
    """Map each character index to its UTF-8 byte offset (with a sentinel)."""
    offsets = [0]
    total = 0
    for char in source:
        total += len(char.encode("utf-8"))
        offsets.append(total)
    return offsets


def _char_start(offsets: list[int] | None, byte: int) -> int:
    if offsets is None:
        return byte
    return bisect.bisect_right(offsets, byte) - 1


def _char_end(offsets: list[int] | None, byte: int) -> int:
    if offsets is None:
        return byte
    return bisect.bisect_left(offsets, byte)


def _offsets_for(source: str) -> list[int] | None:
    """Return the char-to-byte map, or None when offsets coincide (ASCII)."""
    if source.isascii():
        return None
    return _char_byte_offsets(source)


def _walk(
    node,
    source_bytes: bytes,
    offsets: list[int] | None,
    comments: list[_Comment],
    strings: list[_StringLiteral],
) -> None:
    if node.type == "comment":
        raw = source_bytes[node.start_byte : node.end_byte].decode("utf-8")
        if raw.startswith("//"):
            kind = "comment"
            content = raw[2:].strip()
        else:
            is_doc = raw.startswith("/**") and len(raw) > 4
            kind = "docstring" if is_doc else "comment"
            content = _clean_block(raw[2:-2], is_doc)
        comments.append(
            _Comment(
                kind=kind,
                start=_char_start(offsets, node.start_byte),
                end=_char_end(offsets, node.end_byte),
                content=content,
                raw=raw,
            )
        )
        return
    if (
        node.type == "string"
        and source_bytes[node.start_byte : node.start_byte + 1] in (b'"', b"'")
    ):
        raw = source_bytes[node.start_byte : node.end_byte].decode("utf-8")
        strings.append(
            _StringLiteral(
                start=_char_start(offsets, node.start_byte),
                end=_char_end(offsets, node.end_byte),
                text=raw[1:-1],
            )
        )
        return
    if node.type == "template_string":
        parts: list[str] = []
        has_expressions = False
        for child in node.children:
            if child.type in ("string_fragment", "escape_sequence"):
                parts.append(
                    source_bytes[child.start_byte : child.end_byte].decode("utf-8")
                )
            elif child.type == "template_substitution":
                has_expressions = True
        strings.append(
            _StringLiteral(
                start=_char_start(offsets, node.start_byte),
                end=_char_end(offsets, node.end_byte),
                text="".join(parts),
                has_expressions=has_expressions,
            )
        )
        return
    for child in node.children:
        _walk(child, source_bytes, offsets, comments, strings)


def extract_typescript_treesitter(
    source: str,
    file: str = "<string>",
    i18n_function: str = "t",
    *,
    tsx: bool = False,
) -> ExtractionResult:
    """Extract comments, JSDoc, and strings with tree-sitter."""
    result = ExtractionResult()
    parser = _parser(tsx)
    source_bytes = source.encode("utf-8")
    tree = parser.parse(source_bytes)
    if tree.root_node.has_error:
        result.unsupported.append(
            Unsupported(
                file=file,
                line=1,
                kind="script-parse-error",
                message="tree-sitter reported a syntax error",
            )
        )
        return result
    offsets = _offsets_for(source)
    comments: list[_Comment] = []
    strings: list[_StringLiteral] = []
    _walk(tree.root_node, source_bytes, offsets, comments, strings)
    result = _build_result(source, file, i18n_function, comments, strings)
    if tsx:
        _append_jsx_text_units(result, source, file)
    return result


def _append_jsx_text_units(
    result: ExtractionResult, source: str, file: str
) -> None:
    """Append ``jsx-text`` units for visible JSX text (TSX grammar only)."""
    texts = collect_jsx_text(source, tsx=True)
    if texts is None:
        return
    offsets = _line_offsets(source)
    index = 0
    for _line, _column, start, _end, raw in texts:
        text = raw.strip()
        if not text:
            continue
        line, column = _position(offsets, start)
        result.units.append(
            Unit.create(
                kind="jsx-text",
                file=file,
                line=line,
                column=column,
                text=text,
                structure_path=f"jsx-text/{index}",
            )
        )
        index += 1


def collect_comments(
    source: str, *, tsx: bool = False
) -> list[tuple[int, int, str]] | None:
    """Return (start, end, raw) char ranges of comments, or None on syntax errors."""
    parser = _parser(tsx)
    source_bytes = source.encode("utf-8")
    tree = parser.parse(source_bytes)
    if tree.root_node.has_error:
        return None
    offsets = _offsets_for(source)
    comments: list[_Comment] = []
    _walk(tree.root_node, source_bytes, offsets, comments, [])
    return [(comment.start, comment.end, comment.raw) for comment in comments]


def collect_tokens(
    source: str, *, tsx: bool = False
) -> list[tuple[str, int, int, str]] | None:
    """Return (kind, start, end, raw) char ranges of comments and strings.

    Kinds match the lexical scanner's unit kinds (``comment``, ``docstring``,
    ``string``). Returns None when tree-sitter reports syntax errors.
    """
    parser = _parser(tsx)
    source_bytes = source.encode("utf-8")
    tree = parser.parse(source_bytes)
    if tree.root_node.has_error:
        return None
    offsets = _offsets_for(source)
    comments: list[_Comment] = []
    strings: list[_StringLiteral] = []
    _walk(tree.root_node, source_bytes, offsets, comments, strings)
    tokens = [(comment.kind, comment.start, comment.end, comment.raw) for comment in comments]
    tokens.extend(("string", literal.start, literal.end, source[literal.start:literal.end]) for literal in strings)
    tokens.sort(key=lambda token: token[1])
    return tokens


def collect_jsx_text(
    source: str, *, tsx: bool = False
) -> list[tuple[int, int, int, int, str]] | None:
    """Return (line, column, start, end, raw) for JSX text nodes.

    Only the TSX grammar produces ``jsx_text`` nodes; with the TypeScript
    grammar the result is always empty. Returns None on syntax errors.
    """
    parser = _parser(tsx)
    source_bytes = source.encode("utf-8")
    tree = parser.parse(source_bytes)
    if tree.root_node.has_error:
        return None
    offsets = _offsets_for(source)
    line_offsets = _line_offsets(source)
    texts: list[tuple[int, int, int, int, str]] = []

    def walk(node) -> None:
        if node.type == "jsx_text":
            start = _char_start(offsets, node.start_byte)
            end = _char_end(offsets, node.end_byte)
            line, column = _position(line_offsets, start)
            texts.append(
                (line, column, start, end, source[start:end])
            )
            return
        for child in node.children:
            walk(child)

    walk(tree.root_node)
    return texts


def _normalization_edits(
    node,
    source_bytes: bytes,
    offsets: list[int] | None,
    edits: list[tuple[int, int, str]],
) -> None:
    if node.type == "comment":
        start = _char_start(offsets, node.start_byte)
        end = _char_end(offsets, node.end_byte)
        edits.append((start, end, " "))
        return
    if (
        node.type == "string"
        and source_bytes[node.start_byte : node.start_byte + 1] in (b'"', b"'")
    ):
        raw = source_bytes[node.start_byte : node.end_byte].decode("utf-8")
        start = _char_start(offsets, node.start_byte)
        end = _char_end(offsets, node.end_byte)
        edits.append((start, end, raw[0] * 2))
        return
    if node.type == "template_string":
        parts = [
            source_bytes[child.start_byte : child.end_byte].decode("utf-8")
            for child in node.children
            if child.type == "template_substitution"
        ]
        start = _char_start(offsets, node.start_byte)
        end = _char_end(offsets, node.end_byte)
        edits.append((start, end, "".join(parts)))
        return
    if node.type == "jsx_text":
        start = _char_start(offsets, node.start_byte)
        end = _char_end(offsets, node.end_byte)
        edits.append((start, end, " "))
        return
    for child in node.children:
        _normalization_edits(child, source_bytes, offsets, edits)


def normalize_script(source: str, *, tsx: bool = False) -> str:
    """Return a translation-insensitive normal form of a script.

    Comments and JSX text become spaces, quoted string literals keep only
    their quote style, and template literals keep only their interpolations.
    Falls back to the lexical ``strip_comments`` on syntax errors.
    """
    parser = _parser(tsx)
    source_bytes = source.encode("utf-8")
    tree = parser.parse(source_bytes)
    if tree.root_node.has_error:
        return strip_comments(source)
    offsets = _offsets_for(source)
    edits: list[tuple[int, int, str]] = []
    _normalization_edits(tree.root_node, source_bytes, offsets, edits)
    for start, end, replacement in sorted(
        edits, key=lambda item: item[0], reverse=True
    ):
        source = source[:start] + replacement + source[end:]
    return source
