"""Python source extraction using ast and tokenize."""

from __future__ import annotations

import ast
import io
import tokenize

from cognatesync_core.audit.markers import Markers, parse_markers, strip_markers
from cognatesync_core.extract.base import ExtractionResult, MessageKeyUsage, Unit
from cognatesync_core.models import MarkerError, Unsupported

_TECHNICAL_COMMENT_PREFIXES = (
    "-*-",
    "noqa",
    "type: ignore",
    "pragma: no cover",
    "fmt:",
    "ruff:",
)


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


def extract_python(
    source: str,
    file: str = "<string>",
    i18n_function: str = "t",
) -> ExtractionResult:
    """Extract comments, docstrings, string literals, and message key usages."""
    result = ExtractionResult()
    try:
        tree = ast.parse(source, filename=file)
    except SyntaxError as exc:
        result.unsupported.append(
            Unsupported(
                file=file,
                line=exc.lineno or 1,
                kind="python-parse-error",
                message=str(exc),
            )
        )
        return result

    comments: list[tuple[int, int, str]] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                raw = tok.string
                if tok.start[0] == 1 and raw.startswith("#!"):
                    continue
                content = raw.lstrip("#").strip()
                lowered = content.lower()
                if any(lowered.startswith(prefix) for prefix in _TECHNICAL_COMMENT_PREFIXES):
                    continue
                comments.append((tok.start[0], tok.start[1], content))
    except (tokenize.TokenError, IndentationError) as exc:
        result.unsupported.append(
            Unsupported(
                file=file,
                line=getattr(exc, "lineno", 1) or 1,
                kind="python-tokenize-error",
                message=str(exc),
            )
        )

    marker_index = _MarkerIndex()
    source_lines = source.splitlines()
    for line, column, content in comments:
        markers = parse_markers(content)
        for bad in markers.invalid:
            result.marker_errors.append(MarkerError(file=file, line=line, marker=bad))
        prefix = source_lines[line - 1][:column] if line - 1 < len(source_lines) else ""
        marker_index.add(line, markers, standalone=not prefix.strip())
        if markers.skip:
            continue
        text = strip_markers(content)
        if not text:
            continue
        unit_id = markers.ids[0] if markers.ids else None
        result.units.append(
            Unit.create(
                kind="comment",
                file=file,
                line=line,
                column=column,
                text=text,
                unit_id=unit_id,
            )
        )

    docstring_nodes: dict[int, ast.Constant] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None)
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                docstring_nodes[id(body[0].value)] = body[0].value

    for const in docstring_nodes.values():
        markers = marker_index.for_node(const.lineno, const.end_lineno or const.lineno)
        if markers.skip:
            continue
        result.units.append(
            Unit.create(
                kind="docstring",
                file=file,
                line=const.lineno,
                column=const.col_offset + 1,
                end_line=const.end_lineno,
                text=const.value,
                unit_id=markers.ids[0] if markers.ids else None,
            )
        )

    t_arg_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id != i18n_function:
                continue
            if node.args:
                arg = node.args[0]
                t_arg_ids.add(id(arg))
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    result.message_keys.append(MessageKeyUsage(key=arg.value, line=node.lineno))
                else:
                    result.message_keys.append(
                        MessageKeyUsage(key=None, line=node.lineno, dynamic=True)
                    )
            else:
                result.message_keys.append(
                    MessageKeyUsage(key=None, line=node.lineno, dynamic=True)
                )

    joined_children: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            for value in node.values:
                if isinstance(value, ast.Constant):
                    joined_children.add(id(value))
                elif isinstance(value, ast.FormattedValue):
                    for sub in ast.walk(value):
                        if isinstance(sub, ast.Constant):
                            joined_children.add(id(sub))

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docstring_nodes or id(node) in t_arg_ids or id(node) in joined_children:
                continue
            markers = marker_index.for_node(node.lineno, node.end_lineno or node.lineno)
            if markers.skip:
                continue
            result.units.append(
                Unit.create(
                    kind="string",
                    file=file,
                    line=node.lineno,
                    column=node.col_offset + 1,
                    end_line=node.end_lineno,
                    text=node.value,
                    unit_id=markers.ids[0] if markers.ids else None,
                )
            )
        elif isinstance(node, ast.JoinedStr):
            if id(node) in t_arg_ids:
                continue
            markers = marker_index.for_node(node.lineno, node.end_lineno or node.lineno)
            if markers.skip:
                continue
            text = "".join(
                part.value
                for part in node.values
                if isinstance(part, ast.Constant) and isinstance(part.value, str)
            )
            if not text.strip():
                continue
            result.units.append(
                Unit.create(
                    kind="string",
                    file=file,
                    line=node.lineno,
                    column=node.col_offset + 1,
                    end_line=node.end_lineno,
                    text=text,
                    unit_id=markers.ids[0] if markers.ids else None,
                )
            )

    _assign_structure_paths(tree, result)
    return result


def _collect_scopes(tree: ast.Module) -> list[tuple[int, int, str]]:
    scopes: list[tuple[int, int, str]] = [(1, 10**9, "module")]

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = f"{prefix}.{child.name}" if prefix else child.name
                scopes.append((child.lineno, child.end_lineno or child.lineno, name))
                visit(child, name)
            else:
                visit(child, prefix)

    visit(tree, "")
    return scopes


def _assign_structure_paths(tree: ast.Module, result: ExtractionResult) -> None:
    scopes = _collect_scopes(tree)

    def scope_for(line: int) -> str:
        best: tuple[int, int, str] | None = None
        for start, end, name in scopes:
            if start <= line <= end and (best is None or (end - start) < (best[1] - best[0])):
                best = (start, end, name)
        return best[2] if best else "module"

    groups: dict[tuple[str, str], list] = {}
    for unit in result.units:
        scope = scope_for(unit.line)
        if unit.kind == "docstring":
            unit.structure_path = f"{scope}/docstring"
        else:
            groups.setdefault((scope, unit.kind), []).append(unit)
    for (scope, kind), items in groups.items():
        items.sort(key=lambda item: (item.line, item.column))
        for index, unit in enumerate(items):
            unit.structure_path = f"{scope}/{kind}/{index}"
