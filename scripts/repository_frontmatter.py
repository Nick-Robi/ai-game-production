import re
from typing import Any


def _strip_inline_comment(value: str) -> str:
    value = value.strip()
    if not value:
        return value
    if value[0] in ('"', "'"):
        quote = value[0]
        end = value.find(quote, 1)
        if end != -1:
            return value[: end + 1]
        return value
    return re.sub(r"\s+#.*$", "", value).strip()


def _unquote(value: str) -> str:
    value = _strip_inline_comment(value)
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str] | None:
    normalized = text.replace("\r\n", "\n")
    match = re.match(r"^---\n(.*?)\n---(?:\n(.*)|$)", normalized, re.DOTALL)
    if not match:
        return None
    fields: dict[str, Any] = {}
    current_key: str | None = None
    block_mode: str | None = None
    block_lines: list[str] = []

    def _flush_block() -> None:
        nonlocal block_mode, block_lines
        if current_key is not None and block_mode is not None:
            sep = " " if block_mode == ">" else "\n"
            fields[current_key] = sep.join(line.strip() if block_mode == ">" else line for line in block_lines).strip()
        block_mode = None
        block_lines = []

    for line in match[1].splitlines():
        if block_mode is not None:
            if not line.strip():
                block_lines.append("")
                continue
            if line[0].isspace():
                block_lines.append(line.lstrip())
                continue
            _flush_block()

        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0].isspace():
            if current_key is None:
                return None
            stripped = line.strip()
            if stripped.startswith("- "):
                item = _unquote(stripped[2:])
                existing = fields.get(current_key)
                if not isinstance(existing, list):
                    fields[current_key] = [item]
                else:
                    existing.append(item)
            elif ":" in stripped:
                sub_k, sub_v = stripped.split(":", 1)
                existing = fields.get(current_key)
                if not isinstance(existing, dict):
                    fields[current_key] = {sub_k.strip(): _unquote(sub_v)}
                else:
                    existing[sub_k.strip()] = _unquote(sub_v)
            else:
                return None
            continue

        if ":" not in line:
            return None
        key, raw_value = line.split(":", 1)
        key = key.strip()
        value = _strip_inline_comment(raw_value)
        current_key = key
        if value in (">", ">-", ">+", "|", "|-", "|+"):
            block_mode = value[0]
            block_lines = []
            fields[key] = ""
        elif not value:
            fields[key] = ""
        elif value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            fields[key] = [_unquote(part) for part in inner.split(",") if part.strip()] if inner else []
        else:
            fields[key] = _unquote(value)

    _flush_block()
    return fields, (match[2] or "")
