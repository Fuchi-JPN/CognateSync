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

from cognatesync_core.extract.base import ExtractionResult
from cognatesync_core.extract.typescript_adapter import (
    _build_result,
    _clean_block,
    _Comment,
    _StringLiteral,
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
    return _build_result(source, file, i18n_function, comments, strings)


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
