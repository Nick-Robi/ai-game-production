import json
import re
from typing import Any


_QUOTED = re.compile(r"""(?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*')""")
_LIST_ITEM = re.compile(rf"""(?:{_QUOTED.pattern}|[^'"\[\]{{}},\s][^\[\]{{}},]*?)\s*(?:,|$)""")
_FLOW_TOKEN = re.compile(rf"{_QUOTED.pattern}|\s+#")
_WRITE_TOOLS = {"write_file", "edit_file", "replace", "write", "edit", "apply_patch", "multi_edit"}


def _strip_inline_comment(value: str) -> str:
    value = value.strip()
    if value.startswith("#"):
        return ""
    if value.startswith("["):
        for token in _FLOW_TOKEN.finditer(value):
            if token[0].endswith("#"):
                return value[:token.start()]
        return value
    if match := _QUOTED.match(value):
        end = match.end() - 1
    else:
        end = -1
    return value[:end + 1] + re.sub(r"\s+#.*$", "", value[end + 1:]).rstrip()


def _unquote(value: str) -> str:
    value = _strip_inline_comment(value)
    if not value.startswith(("'", '"')):
        return value
    if not _QUOTED.fullmatch(value):
        raise ValueError("Invalid quoted scalar")
    return json.loads(value) if value.startswith('"') else value[1:-1].replace("''", "'")


def _list_item(value: str) -> str:
    if value.startswith(("[", "{")) or (not value.startswith(("'", '"')) and re.search(r":(?:\s|$)", value)):
        raise ValueError("Expected scalar list item")
    item = _unquote(value)
    if not item.strip():
        raise ValueError("Empty list item")
    return item


def _inline_list(value: str) -> list[str]:
    if not value.endswith("]"):
        raise ValueError("Unclosed list")
    items = []
    rest = value[1:-1].strip()
    while rest:
        match = _LIST_ITEM.match(rest)
        if not match:
            raise ValueError("Invalid list item")
        items.append(_list_item(match[0].removesuffix(",").strip()))
        rest = rest[match.end():].lstrip()
    return items


def _field(line: str, mapping: dict[str, Any]) -> tuple[str, str]:
    raw, sep, value = line.partition(":")
    key = _unquote(raw)
    if not sep or key in mapping or not re.fullmatch(r"[\w.-]+", key) or "#" in raw:
        raise ValueError("Invalid or duplicate metadata key")
    return key, _strip_inline_comment(value)


def _parse_fields(header: str) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    lines = header.splitlines()
    pos = 0
    while pos < len(lines):
        line = lines[pos]
        pos += 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0].isspace():
            raise ValueError("Unexpected indentation")
        key, value = _field(line, fields)
        start = pos
        while pos < len(lines) and (not lines[pos].strip() or lines[pos].startswith((" ", "#"))):
            pos += 1
        children = lines[start:pos]
        if value in (">", ">-", ">+", "|", "|-", "|+"):
            sep = " " if value.startswith(">") else "\n"
            fields[key] = sep.join(row.lstrip() for row in children if not row.startswith("#")).strip()
            continue
        children = [row for row in children if row.strip() and not row.lstrip().startswith("#")]
        if children:
            indent = len(children[0]) - len(children[0].lstrip())
            collection: list[str] | dict[str, str] = [] if children[0].strip().startswith("- ") else {}
            for row in children:
                child = row.strip()
                if value or len(row) - len(row.lstrip()) != indent or row[:indent] != " " * indent:
                    raise ValueError("Unexpected child or indentation")
                if isinstance(collection, list):
                    if not child.startswith("- "):
                        raise ValueError("Mixed collection")
                    collection.append(_list_item(child[2:].strip()))
                else:
                    name, scalar = _field(child, collection)
                    collection[name] = _unquote(scalar)
            fields[key] = collection
        else:
            fields[key] = _inline_list(value) if value.startswith("[") else _unquote(value)
    return fields


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str] | None:
    normalized = text.removeprefix("\ufeff").replace("\r\n", "\n")
    match = re.match(r"^---\n(.*?)\n---(?:\n(.*)|$)", normalized, re.DOTALL)
    if not match:
        return None
    try:
        return _parse_fields(match[1]), match[2] or ""
    except ValueError:
        return None


def normalize_write_glob(pattern: str) -> str:
    norm = pattern.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    parts = norm.split("/")
    if (any(not part or part.endswith((".", " ")) or part.casefold() == ".git" for part in parts)
            or re.search(r'[:\x00-\x1f<>"|\[\]{}]', norm) or norm.startswith("~")
            or any("**" in part and part != "**" for part in parts) or not parts[0].strip("*?")):
        raise ValueError(f"Unsafe write_glob {pattern!r}")
    return norm


def profile_errors(
    data: dict[str, Any], role_id: str, *, audit_globs: bool = False, metadata_only: bool = False
) -> list[str]:
    errors = []
    if data.get("name") != role_id or not re.fullmatch(r"[a-z0-9_]+", role_id):
        errors.append("role name must match filename")
    for key in ("skills", "tools", "write_globs", "mcp"):
        values = data.get(key, [])
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
            errors.append(f"{key} must be a YAML list of nonempty strings")
    permission = str(data.get("read_only", "false")).lower()
    if permission not in ("true", "false"):
        errors.append("read_only must be true or false")
    if errors:
        return errors
    tools = {t.strip().casefold() for t in data.get("tools", [])}
    writes = bool(tools & _WRITE_TOOLS)
    globs = data.get("write_globs", [])
    if permission == "true":
        if writes:
            errors.append("read_only=true profile must not declare write tools")
        if globs:
            errors.append("read_only=true profile must declare empty write_globs []")
    elif writes and not globs:
        errors.append("write tools require nonempty write_globs")
    elif globs and not writes:
        omitted_tools = audit_globs and "tools" not in data
        catalog_scope = metadata_only and "read_only" in data and tools == {"read_file"}
        if not (omitted_tools or catalog_scope):
            errors.append("write_globs require a write tool")
    for pattern in globs:
        try:
            normalize_write_glob(pattern)
        except ValueError as exc:
            errors.append(str(exc))
    return errors
