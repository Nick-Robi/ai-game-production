#!/usr/bin/env python3
from __future__ import annotations

from functools import cached_property, lru_cache
from hashlib import sha256
import json
import os
import re
import sys
from typing import Any, Iterator, Mapping

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(HERE)
if __package__:
    from . import vocab_matcher as vm
else:
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import vocab_matcher as vm

MAX_EVENT_BYTES = 64 * 1024
MAX_PROMPT_CHARS = 8192
_TABLE_ERRORS = (OSError, ValueError, TypeError, LookupError, AttributeError, OverflowError, RuntimeError)
_USER_REQ_RE = re.compile(r"<user_request>\s*(.*?)\s*</user_request>", re.S | re.I)


class _Records:
    def __init__(self, source: bytes, spans: list[list[int]], names: list[list[str]] | None = None):
        self.source = source
        self.spans = spans
        self.names = names
        self.loaded: dict[int, dict[str, Any]] = {}

    def __len__(self) -> int:
        return len(self.spans)

    def __getitem__(self, pos: int) -> dict[str, Any]:
        if type(pos) is not int or not 0 <= pos < len(self.spans):
            raise IndexError("Invalid vocabulary position")
        if pos not in self.loaded:
            start, end = self.spans[pos]
            gap = 1
            if (
                not 0 <= start < end <= len(self.source)
                or (pos and self.spans[pos - 1][1] + gap != start)
                or (pos + 1 < len(self.spans) and end + gap != self.spans[pos + 1][0])
            ):
                raise ValueError("Invalid vocabulary span")
            row = json.loads(self.source[start:end])
            if self.names is not None and self.names[pos][0] != vm.normalize(row["term"]):
                raise ValueError("Mismatched vocabulary row")
            self.loaded[pos] = row
        return self.loaded[pos]


class _LookupMap(Mapping[str, Any]):
    def __init__(self, positions: Mapping[str, Any], entries: _Records, field: str):
        self.positions = positions
        self.entries = entries
        self.field = field

    def __len__(self) -> int:
        return len(self.positions)

    def __iter__(self) -> Iterator[str]:
        return iter(self.positions)


class _Positions(_LookupMap):
    def __getitem__(self, key: str) -> int:
        pos = self.positions[key]
        row = self.entries[pos]
        if self.field == "by_term":
            valid = key == row["term"]
        elif self.field == "by_norm":
            valid = key == vm.normalize(row["term"])
        else:
            valid = any(key == vm.normalize(name) for name in vm.split_extends(row.get("extends_core_term", "")))
        if not valid:
            raise ValueError("Mismatched vocabulary key")
        return pos


class _Postings(_LookupMap):
    def __getitem__(self, key: str) -> list:
        hits = self.positions[key]
        if not isinstance(hits, list) or not hits:
            raise ValueError("Invalid vocabulary posting list")
        for hit in hits:
            if self.field == "by_form":
                if not isinstance(hit, list) or len(hit) != 2:
                    raise ValueError("Invalid vocabulary signal pair")
                pos, offset = hit
                signals = self.entries[pos]["signals"]
                if type(offset) is not int or not 0 <= offset < len(signals):
                    raise ValueError("Invalid vocabulary signal offset")
                if key not in vm._head_forms(signals[offset]):
                    raise ValueError("Mismatched vocabulary signal")
            elif type(hit) is not int or not 0 <= hit < len(self.entries):
                raise ValueError("Invalid vocabulary posting position")
            elif self.field == "phrases" and not self.entries.names[hit][0].startswith(key + " "):
                raise ValueError("Mismatched vocabulary phrase")
            elif self.field == "ext_heads" and key not in vm._extension_heads(self.entries[hit]["extends_core_term"]):
                raise ValueError("Mismatched vocabulary extension")
        return hits


def _table_header(source: bytes, body: bytes) -> bytes:
    digest = sha256(source)
    digest.update(body)
    return f'{{"version":2,"sha256":"{digest.hexdigest()}",'.encode("ascii")


def _read_bytes(path: str) -> bytes:
    with open(path, "rb") as stream:
        return stream.read().replace(b"\r\n", b"\n")


class _RankingField(Mapping[str, Any]):
    def __init__(self, source: bytes, start: int, end: int):
        self.source = source
        self.start = start
        self.end = end

    @cached_property
    def data(self) -> dict[str, Any]:
        value = json.loads(self.source[self.start:self.end])
        if not isinstance(value, dict):
            raise ValueError("Invalid ranking field")
        return value

    def __len__(self) -> int:
        return len(self.data)

    def __iter__(self) -> Iterator[str]:
        return iter(self.data)

    def __getitem__(self, key: str) -> Any:
        return self.data[key]


def _metadata(source: bytes, blocks: dict[str, list]) -> vm._PreparedIndex:
    rules, entries = blocks["context_rules"], blocks["entries"]
    before, after = rules[0][0], rules[-1][1]
    first, last = entries[0][0], entries[-1][1]
    start = source.index(b'\n  "retrieval_config": {', after, first)
    cursor = start
    ranking = {}
    for key in ("retrieval_config", "retrieval_idf", "retrieval_avg"):
        prefix = f'\n  "{key}": '.encode()
        if not source.startswith(prefix + b"{", cursor):
            raise ValueError("Unexpected ranking field order")
        value = cursor + len(prefix)
        cursor = source.index(b'\n  "', value, first)
        if source[cursor - 2:cursor] != b"},":
            raise ValueError("Unexpected ranking field boundary")
        ranking[key] = _RankingField(source, value, cursor - 1)
    view = memoryview(source)
    metadata = b"".join((view[:before], view[after:start], view[cursor:first], view[last:]))
    index = vm._PreparedIndex(json.loads(metadata))
    if not ranking.keys().isdisjoint(index):
        raise ValueError("Duplicate ranking field")
    index.update(ranking)
    return index


def _prepare_index(source: bytes, table: bytes) -> vm._PreparedIndex | None:
    header, _, body = table.partition(b"\n")
    if header != _table_header(source, body):
        return None
    data = json.loads(table)
    blocks, guards = data["blocks"], data["guards"]
    lookup = vm._Lookup(**data["lookup"])
    if (
        not isinstance(blocks, dict) or blocks.keys() != {"entries", "context_rules"}
        or not all(isinstance(spans, list) for spans in blocks.values())
        or not isinstance(guards, dict) or guards.keys() != {"negative_non_game_patterns", "narrative_prose_patterns"}
        or not isinstance(data["by_lemma"], dict)
        or not all(isinstance(v, list if k == "names" else dict) for k, v in lookup._asdict().items())
        or len(lookup.names) != len(blocks["entries"])
    ):
        return None
    index = _metadata(source, blocks)
    if any(index[key] != [] for key in blocks) or len(lookup.names) != index["counts"]["total_unified"]:
        return None
    for key, patterns in guards.items():
        if not isinstance(patterns, dict) or list(patterns) != index[key]:
            return None
    entries = _Records(source, blocks["entries"], lookup.names)
    index["entries"] = entries
    index["context_rules"] = _Records(source, blocks["context_rules"])
    index.lookup = lookup._replace(
        by_term=_Positions(lookup.by_term, entries, "by_term"),
        by_norm=_Positions(lookup.by_norm, entries, "by_norm"),
        by_ext=_Positions(lookup.by_ext, entries, "by_ext"),
        phrases=_Postings(lookup.phrases, entries, "phrases"),
        ext_heads=_Postings(lookup.ext_heads, entries, "ext_heads"),
        by_form=_Postings(lookup.by_form, entries, "by_form"),
    )
    index.by_lemma = _Postings(data["by_lemma"], index["context_rules"], "by_lemma")
    index.update(guards)
    return index


_render_index = lru_cache(maxsize=1)(_prepare_index)


def _load_index_with_path(
    root: os.PathLike | str = ROOT, *, accelerated: bool = False, reuse: bool = False,
) -> tuple[dict[str, Any] | None, str | None]:
    for rel in (
        ".agents/skills/mm-terminology/references/vocab_index.json",
        "studio/vocabulary/vocab_index.json",
        "mm-terminology/references/vocab_index.json",
        "vocabulary/vocab_index.json",
    ):
        path = os.path.join(root, rel)
        if os.path.isfile(path):
            source = _read_bytes(path)
            if accelerated:
                try:
                    table = _read_bytes(os.path.join(os.path.dirname(path), "vocab_hook.json"))
                    prepare = _render_index if reuse else _prepare_index
                    prepared = prepare(source, table)
                except _TABLE_ERRORS:
                    prepared = None
                if prepared is not None:
                    return prepared, path
            return json.loads(source), path
    return None, None


def _load_index(root: os.PathLike | str = ROOT) -> dict[str, Any] | None:
    return _load_index_with_path(root)[0]


def _resolve_pack_path(pack_rel: str, root: os.PathLike | str, index_path: str | None) -> str:
    if os.path.isfile(os.path.join(root, pack_rel)):
        return pack_rel
    fname = os.path.basename(pack_rel)
    locations = [os.path.join(root, "mm-terminology/references")]
    if index_path is not None:
        locations.insert(0, os.path.dirname(index_path))
    for directory in locations:
        candidate = os.path.join(directory, fname)
        if os.path.isfile(candidate):
            try:
                rel = os.path.relpath(candidate, root).replace("\\", "/")
            except ValueError:
                return candidate.replace("\\", "/")
            return candidate.replace("\\", "/") if rel.startswith("../") or rel == ".." else rel
    return pack_rel


def match_prompt_fast(prompt: str, index: dict[str, Any], max_hits: int = 5) -> tuple[list[dict[str, Any]], list[str]]:
    res = vm.match_prompt(prompt, index, limit=max_hits)
    return res["entries"], res["reference_packs_to_load"]


def build_hook_output(prompt: object, root: os.PathLike | str = ROOT) -> dict[str, Any]:
    if not isinstance(prompt, str) or len(prompt) > MAX_PROMPT_CHARS or not prompt.strip():
        return {}
    index, index_path = _load_index_with_path(root, accelerated=True, reuse=True)
    if isinstance(index, vm._PreparedIndex):
        try:
            return _render_output(prompt, index, root, index_path)
        except _TABLE_ERRORS:
            index, index_path = _load_index_with_path(root)
    return _render_output(prompt, index, root, index_path)


def _render_output(
    prompt: str, index: dict[str, Any] | None, root: os.PathLike | str, index_path: str | None,
) -> dict[str, Any]:
    hits, packs = match_prompt_fast(prompt, index) if index else ([], [])
    if not hits:
        return {}
    resolved_packs = [_resolve_pack_path(p, root, index_path) for p in packs]
    lines = ["Decoded game-dev concepts (owner audience: cannot-read-code):"] + [
        f"- {i['term']} [{', '.join(i['roles'][:2])}]: {i['plain_english'][:110].rstrip()}" for i in hits
    ]
    if resolved_packs:
        lines.append("Load on demand: " + ", ".join(resolved_packs))
    lines.append("Verify visually/playably and reply in 4-part plain English without unsolicited code dumps.")
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n".join(lines)}}


def _extract_prompt_text(payload: dict[str, Any]) -> str:
    for key in ("prompt", "user_prompt", "lastUserInput", "userInput", "input"):
        raw = payload.get(key)
        if isinstance(raw, str) and raw.strip():
            if len(raw) > MAX_PROMPT_CHARS:
                return ""
            if "<user_request>" in raw.lower():
                if m := _USER_REQ_RE.search(raw):
                    return m.group(1).strip()
            return raw
    msgs = payload.get("messages")
    if isinstance(msgs, list) and msgs:
        msg = msgs[-1]
        if isinstance(msg, dict) and msg.get("role") == "user":
            content = msg.get("content")
            if isinstance(content, str) and len(content) <= MAX_PROMPT_CHARS:
                if m := _USER_REQ_RE.search(content):
                    return m.group(1).strip()
    return ""


def run_hook(payload: Any, root: os.PathLike | str = ROOT) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    event = payload.get("hook_event_name", payload.get("hookEventName", "UserPromptSubmit"))
    if event not in ("UserPromptSubmit", "BeforeAgent", "PreInvocation"):
        return {}
    if event == "PreInvocation":
        inv = payload.get("invocationNum", 0)
        if inv not in (0, "0", None) or isinstance(inv, bool):
            return {}
    prompt = _extract_prompt_text(payload)
    if not prompt:
        return {}
    base = build_hook_output(prompt, root=root)
    if not base:
        return {}
    ctx = base["hookSpecificOutput"]["additionalContext"]
    if event == "PreInvocation":
        return {"injectSteps": [{"systemMessage": {"systemMessage": ctx}}]}
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": ctx}}


def main() -> int:
    try:
        raw = sys.stdin.buffer.read(MAX_EVENT_BYTES + 1)
        event = json.loads(raw.decode("utf-8-sig")) if 0 < len(raw) <= MAX_EVENT_BYTES else {}
        output = run_hook(event) if isinstance(event, dict) else {}
    except Exception:
        output = {}
    if sys.argv[1:] == ["--plain"]:
        context = output.get("hookSpecificOutput", {}).get("additionalContext", "")
        sys.stdout.buffer.write(context.encode("utf-8"))
    else:
        sys.stdout.write(json.dumps(output) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
