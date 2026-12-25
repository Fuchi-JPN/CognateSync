"""Import and export message catalogs in common i18n formats.

Supported formats: gettext ``.po``, Flutter ARB, XLIFF 1.2/2.0,
i18next JSON, Android ``strings.xml``, and iOS ``.strings``.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from cognatesync_core.assets.messages import load_messages, write_messages
from cognatesync_core.config import load_config
from cognatesync_core.ids import is_valid_message_key
from cognatesync_core.models import MessageCatalog, MessageEntry
from cognatesync_core.placeholders import extract_placeholders
from cognatesync_core.workspace import Workspace

I18N_FORMATS = ("gettext", "arb", "xliff", "i18next", "android", "ios")

_FORMAT_ALIASES = {
    "gettext": "gettext",
    "po": "gettext",
    "pot": "gettext",
    "arb": "arb",
    "xliff": "xliff",
    "xlf": "xliff",
    "i18next": "i18next",
    "i18next-json": "i18next",
    "i18next_json": "i18next",
    "android": "android",
    "android-xml": "android",
    "android-strings": "android",
    "strings-xml": "android",
    "ios": "ios",
    "apple-strings": "ios",
    "ios-strings": "ios",
    "strings": "ios",
}

_PO_LINE_RE = re.compile(r"^(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?)\s+(.*)$")
_IOS_LINE_RE = re.compile(
    r'^\s*"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)"\s*;\s*$'
)
_XLIFF_NS = "urn:oasis:names:tc:xliff:document:1.2"


class I18nFormatError(ValueError):
    """Raised when an i18n file cannot be parsed or a format is unknown."""


def normalize_format(value: str) -> str:
    """Resolve format names and aliases to a canonical format name."""
    key = value.strip().lower()
    normalized = _FORMAT_ALIASES.get(key)
    if normalized is None:
        raise I18nFormatError(
            f"unknown i18n format: {value!r} (choose from {', '.join(I18N_FORMATS)})"
        )
    return normalized


def detect_format(path: str | Path) -> str:
    """Detect an i18n format from a file name."""
    name = Path(path).name.lower()
    if name.endswith(".strings.xml"):
        return "android"
    if name.endswith(".strings"):
        return "ios"
    if name.endswith((".xlf", ".xliff")):
        return "xliff"
    if name.endswith(".arb"):
        return "arb"
    if name.endswith(".po") or name.endswith(".pot"):
        return "gettext"
    if name.endswith(".json"):
        return "i18next"
    if name.endswith(".xml"):
        return "android"
    raise I18nFormatError(
        f"cannot detect i18n format from {Path(path).name!r}; specify --format"
    )


def normalize_message_key(raw_key: str) -> str:
    """Map an external key to a valid CognateSync message key.

    Valid dot-separated keys are preserved unchanged. Other keys are lowercased
    and split into dot-separated segments (underscores, camelCase, and other
    separators), with an ``import.`` prefix when only one segment remains.
    """
    if is_valid_message_key(raw_key):
        return raw_key
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1.\2", raw_key.strip())
    text = re.sub(r"[^A-Za-z0-9_]+", ".", text)
    parts = [part.lower() for part in re.split(r"[._]+", text) if part]
    parts = [re.sub(r"^[^a-z]+", "", part) for part in parts]
    parts = [part for part in parts if part]
    if len(parts) < 2:
        parts.insert(0, "import")
    candidate = ".".join(parts)
    if is_valid_message_key(candidate):
        return candidate
    digest = hashlib.sha1(raw_key.encode("utf-8")).hexdigest()[:12]
    return f"import.key_{digest}"


def _normalize_entries(
    entries: Sequence[tuple[str, str]], fmt: str
) -> list[tuple[str, str]]:
    normalized: list[tuple[str, str]] = []
    seen: dict[str, str] = {}
    for raw_key, text in entries:
        if not raw_key:
            raise I18nFormatError(f"{fmt}: empty message key")
        key = normalize_message_key(raw_key)
        if key in seen:
            raise I18nFormatError(
                f"{fmt}: duplicate message key {raw_key!r} (normalized {key!r}, "
                f"already from {seen[key]!r})"
            )
        seen[key] = raw_key
        normalized.append((key, text))
    return normalized


def _po_string(literal: str) -> str:
    try:
        value = ast.literal_eval(literal.strip())
    except (ValueError, SyntaxError) as exc:
        raise I18nFormatError(f"invalid gettext string: {literal!r}") from exc
    if not isinstance(value, str):
        raise I18nFormatError(f"invalid gettext string: {literal!r}")
    return value


def _parse_po(content: str) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    current: dict[str, str] = {}
    field: str | None = None

    def flush() -> None:
        nonlocal current, field
        if current:
            msgid = current.get("msgid", "")
            msgstr = current.get("msgstr", "")
            if not msgstr and "msgstr[0]" in current:
                msgstr = current["msgstr[0]"]
            if msgid and msgstr:
                key = current.get("msgctxt") or msgid
                entries.append((key, msgstr))
        current = {}
        field = None

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("#"):
            continue
        match = _PO_LINE_RE.match(line)
        if match is not None:
            if match.group(1) in ("msgctxt", "msgid") and "msgid" in current:
                flush()
            field = match.group(1)
            current[field] = _po_string(match.group(2))
        elif line.startswith('"'):
            if field is None:
                raise I18nFormatError(f"gettext continuation without a field: {raw_line!r}")
            current[field] = current.get(field, "") + _po_string(line)
        else:
            raise I18nFormatError(f"invalid gettext line: {raw_line!r}")
    flush()
    return entries


def _po_quote(text: str) -> str:
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def _render_po(entries: Sequence[tuple[str, str]], language: str) -> str:
    content_type = _po_quote("Content-Type: text/plain; charset=UTF-8\n")
    language_header = _po_quote("Language: " + language + "\n")
    lines = [
        'msgid ""',
        'msgstr ""',
        content_type,
        language_header,
        "",
    ]
    for key, text in entries:
        lines.append(f"#: {key}")
        lines.append(f"msgid {_po_quote(key)}")
        lines.append(f"msgstr {_po_quote(text)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _parse_arb(content: str) -> list[tuple[str, str]]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise I18nFormatError(f"invalid ARB JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise I18nFormatError("ARB root must be a JSON object")
    entries: list[tuple[str, str]] = []
    for key, value in data.items():
        if str(key).startswith("@"):
            continue
        if not isinstance(value, str):
            raise I18nFormatError(f"ARB value for {key!r} must be a string")
        entries.append((str(key), value))
    return entries


def _render_arb(entries: Sequence[tuple[str, str]], language: str) -> str:
    data: dict[str, str] = {"@@locale": language}
    for key, text in entries:
        data[key] = text
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _flatten_json(value: object, prefix: str, out: list[tuple[str, str]]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            full = f"{prefix}.{key}" if prefix else str(key)
            _flatten_json(child, full, out)
    elif isinstance(value, str):
        if not prefix:
            raise I18nFormatError("i18next JSON contains an empty key")
        out.append((prefix, value))
    else:
        raise I18nFormatError(f"i18next JSON leaf {prefix!r} must be a string")


def _parse_i18next(content: str) -> list[tuple[str, str]]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise I18nFormatError(f"invalid i18next JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise I18nFormatError("i18next JSON root must be an object")
    entries: list[tuple[str, str]] = []
    _flatten_json(data, "", entries)
    return entries


def _nest_i18next(entries: Sequence[tuple[str, str]]) -> dict[str, object] | None:
    nested: dict[str, object] = {}
    for key, text in entries:
        parts = key.split(".")
        node = nested
        for part in parts[:-1]:
            existing = node.get(part)
            if existing is None:
                child: dict[str, object] = {}
                node[part] = child
                node = child
            elif isinstance(existing, dict):
                node = existing
            else:
                return None
        leaf = parts[-1]
        if isinstance(node.get(leaf), dict):
            return None
        node[leaf] = text
    return nested


def _render_i18next(entries: Sequence[tuple[str, str]], language: str) -> str:
    del language
    nested = _nest_i18next(entries)
    data: object = nested
    if data is None:
        data = {key: text for key, text in entries}
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _element_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return "".join(element.itertext())


def _parse_xliff(content: str) -> list[tuple[str, str]]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise I18nFormatError(f"invalid XLIFF XML: {exc}") from exc
    entries: list[tuple[str, str]] = []
    trans_units = [el for el in root.iter() if _local_name(el.tag) == "trans-unit"]
    for unit in trans_units:
        key = unit.get("id")
        if not key:
            raise I18nFormatError("XLIFF trans-unit is missing the id attribute")
        source = next(
            (child for child in unit if _local_name(child.tag) == "source"), None
        )
        target = next(
            (child for child in unit if _local_name(child.tag) == "target"), None
        )
        text = _element_text(target) or _element_text(source)
        if text:
            entries.append((key, text))
    if trans_units:
        return entries
    for unit in (el for el in root.iter() if _local_name(el.tag) == "unit"):
        key = unit.get("id")
        if not key:
            raise I18nFormatError("XLIFF unit is missing the id attribute")
        source = next(
            (el for el in unit.iter() if _local_name(el.tag) == "source"), None
        )
        target = next(
            (el for el in unit.iter() if _local_name(el.tag) == "target"), None
        )
        text = _element_text(target) or _element_text(source)
        if text:
            entries.append((key, text))
    return entries


def _render_xliff(
    entries: Sequence[tuple[str, str]], language: str, source_language: str
) -> str:
    ET.register_namespace("", _XLIFF_NS)
    xliff = ET.Element(f"{{{_XLIFF_NS}}}xliff", {"version": "1.2"})
    file_el = ET.SubElement(
        xliff,
        f"{{{_XLIFF_NS}}}file",
        {
            "source-language": source_language,
            "target-language": language,
            "datatype": "plaintext",
            "original": "messages",
        },
    )
    body = ET.SubElement(file_el, f"{{{_XLIFF_NS}}}body")
    for key, text in entries:
        unit = ET.SubElement(body, f"{{{_XLIFF_NS}}}trans-unit", {"id": key})
        source = ET.SubElement(unit, f"{{{_XLIFF_NS}}}source")
        source.text = key
        target = ET.SubElement(unit, f"{{{_XLIFF_NS}}}target")
        target.text = text
    ET.indent(xliff, space="  ")
    raw = ET.tostring(xliff, encoding="utf-8", xml_declaration=True)
    return raw.decode("utf-8") + "\n"


def _parse_android(content: str) -> list[tuple[str, str]]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise I18nFormatError(f"invalid Android strings XML: {exc}") from exc
    entries: list[tuple[str, str]] = []
    for element in root.iter():
        if _local_name(element.tag) != "string":
            continue
        name = element.get("name")
        if not name:
            raise I18nFormatError("Android <string> is missing the name attribute")
        entries.append((name, _element_text(element)))
    return entries


def _render_android(entries: Sequence[tuple[str, str]], language: str) -> str:
    del language
    root = ET.Element("resources")
    for key, text in entries:
        element = ET.SubElement(root, "string", {"name": key})
        element.text = text
    ET.indent(root, space="  ")
    raw = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return raw.decode("utf-8") + "\n"


def _c_unquote(raw: str) -> str:
    try:
        value = ast.literal_eval('"' + raw + '"')
    except (ValueError, SyntaxError) as exc:
        raise I18nFormatError(f"invalid .strings escape sequence: {raw!r}") from exc
    if not isinstance(value, str):
        raise I18nFormatError(f"invalid .strings literal: {raw!r}")
    return value


def _parse_ios(content: str) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    in_block_comment = False
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if in_block_comment:
            if "*/" not in line:
                continue
            in_block_comment = False
            line = line.split("*/", 1)[1].strip()
            if not line:
                continue
        while line.startswith("/*"):
            rest = line[2:]
            if "*/" not in rest:
                in_block_comment = True
                line = ""
                break
            line = rest.split("*/", 1)[1].strip()
        if not line or line.startswith("//") or line.startswith("#"):
            continue
        match = _IOS_LINE_RE.match(line)
        if match is None:
            raise I18nFormatError(f"invalid .strings entry: {raw_line!r}")
        entries.append((_c_unquote(match.group(1)), _c_unquote(match.group(2))))
    return entries


def _ios_quote(text: str) -> str:
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def _render_ios(entries: Sequence[tuple[str, str]], language: str) -> str:
    lines = [f"/* {language} */"]
    for key, text in entries:
        lines.append(f"{_ios_quote(key)} = {_ios_quote(text)};")
    return "\n".join(lines) + "\n"


def parse_messages(fmt: str, content: str) -> list[tuple[str, str]]:
    """Parse an i18n file into normalized ``(key, text)`` pairs."""
    normalized_format = normalize_format(fmt)
    if normalized_format == "gettext":
        raw = _parse_po(content)
    elif normalized_format == "arb":
        raw = _parse_arb(content)
    elif normalized_format == "xliff":
        raw = _parse_xliff(content)
    elif normalized_format == "i18next":
        raw = _parse_i18next(content)
    elif normalized_format == "android":
        raw = _parse_android(content)
    else:
        raw = _parse_ios(content)
    return _normalize_entries(raw, normalized_format)


def render_messages(
    fmt: str,
    entries: Sequence[tuple[str, str]],
    *,
    language: str,
    source_language: str = "en",
) -> str:
    """Render ``(key, text)`` pairs into an i18n file."""
    normalized_format = normalize_format(fmt)
    rows = list(entries)
    if normalized_format == "gettext":
        return _render_po(rows, language)
    if normalized_format == "arb":
        return _render_arb(rows, language)
    if normalized_format == "xliff":
        return _render_xliff(rows, language, source_language)
    if normalized_format == "i18next":
        return _render_i18next(rows, language)
    if normalized_format == "android":
        return _render_android(rows, language)
    return _render_ios(rows, language)


def detect_language_from_content(fmt: str, content: str) -> str | None:
    """Return language metadata embedded in an i18n file, when present."""
    normalized = normalize_format(fmt)
    try:
        if normalized == "arb":
            data = json.loads(content)
            locale = data.get("@@locale") if isinstance(data, dict) else None
            return str(locale) if locale else None
        if normalized == "gettext":
            for line in content.splitlines():
                match = re.search(r'"Language:\s*([A-Za-z0-9_-]+)', line)
                if match:
                    return match.group(1)
            return None
        if normalized == "xliff":
            root = ET.fromstring(content)
            root_lang = root.get("trgLang")
            if root_lang:
                return root_lang
            for element in root.iter():
                if _local_name(element.tag) == "file":
                    lang = element.get("target-language")
                    if lang:
                        return lang
            return None
    except (json.JSONDecodeError, ET.ParseError):
        return None
    return None


@dataclass(frozen=True)
class ImportSummary:
    format: str
    language: str
    imported: int
    added: int
    updated: int
    unchanged: int
    retained: int

    def as_dict(self) -> dict[str, object]:
        return {
            "format": self.format,
            "language": self.language,
            "imported": self.imported,
            "added": self.added,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "retained": self.retained,
        }


def import_catalog(
    workspace: Workspace,
    *,
    fmt: str,
    input_path: Path,
    language: str | None = None,
    status: str = "draft",
) -> ImportSummary:
    """Import an external i18n file, merging it into the YAML catalog."""
    normalized_format = normalize_format(fmt)
    content = Path(input_path).read_text(encoding="utf-8")
    config = load_config(workspace)
    target_language = (
        language or detect_language_from_content(normalized_format, content)
        or config.source_lang
    )
    parsed = parse_messages(normalized_format, content)
    messages_path = workspace.messages_path(target_language)
    if messages_path.is_file():
        catalog = load_messages(workspace, target_language)
    else:
        catalog = MessageCatalog(
            project_id=config.project_id,
            language=target_language,
            messages=[],
        )
    existing = {message.key: message for message in catalog.messages}
    imported_keys = {key for key, _ in parsed}
    retained = sum(1 for key in existing if key not in imported_keys)
    added = 0
    updated = 0
    unchanged = 0
    for key, text in parsed:
        entry = existing.get(key)
        if entry is None:
            message = MessageEntry(
                key=key,
                text=text,
                placeholders=extract_placeholders(text),
                status=status,
            )
            catalog.messages.append(message)
            existing[key] = message
            added += 1
        elif entry.text == text:
            unchanged += 1
        else:
            entry.text = text
            entry.placeholders = extract_placeholders(text)
            entry.status = status
            updated += 1
    write_messages(workspace, catalog)
    return ImportSummary(
        format=normalized_format,
        language=target_language,
        imported=len(parsed),
        added=added,
        updated=updated,
        unchanged=unchanged,
        retained=retained,
    )


def export_catalog(
    workspace: Workspace,
    *,
    fmt: str,
    output_path: Path,
    language: str | None = None,
) -> dict[str, object]:
    """Export a YAML message catalog to an external i18n format."""
    normalized_format = normalize_format(fmt)
    config = load_config(workspace)
    target_language = language or config.source_lang
    catalog = load_messages(workspace, target_language)
    entries = [(message.key, message.text) for message in catalog.messages]
    content = render_messages(
        normalized_format,
        entries,
        language=target_language,
        source_language=config.source_lang,
    )
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {
        "format": normalized_format,
        "language": target_language,
        "messages": len(entries),
        "output": str(target),
    }


__all__ = [
    "I18N_FORMATS",
    "I18nFormatError",
    "ImportSummary",
    "detect_format",
    "detect_language_from_content",
    "export_catalog",
    "import_catalog",
    "normalize_format",
    "normalize_message_key",
    "parse_messages",
    "render_messages",
]
