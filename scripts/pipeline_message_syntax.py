from __future__ import annotations

import re


def _find_matching_brace(text: str, open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _split_top_level_commas(inner: str, max_splits: int = 2) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    for i, ch in enumerate(inner):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == "," and depth == 0 and len(parts) < max_splits:
            parts.append(inner[start:i])
            start = i + 1
    parts.append(inner[start:])
    return parts


def _find_matching_mf2_pattern(text: str, open_idx: int) -> int:
    n = len(text)
    j = open_idx + 2
    inner_depth = 0
    while j < n:
        if inner_depth == 0 and text[j : j + 2] == "}}":
            return j
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "{":
            inner_depth += 1
        elif ch == "}" and inner_depth > 0:
            inner_depth -= 1
        j += 1
    return -1


def _extract_mf2_var(inner: str) -> str | None:
    m = re.match(r"^\s*(\$[A-Za-z0-9_.]+)(?:\s|:|$)", inner)
    return m.group(1) if m else None
