#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import vocab_matcher as vm


def _load_index_with_path(root: Path = ROOT) -> tuple[dict[str, Any] | None, Path | None]:
    for rel in (
        ".agents/skills/mm-terminology/references/vocab_index.json",
        "studio/vocabulary/vocab_index.json",
        "mm-terminology/references/vocab_index.json",
        "vocabulary/vocab_index.json",
    ):
        if (path := root / rel).is_file():
            return json.loads(path.read_text(encoding="utf-8")), path
    return None, None


def _load_index(root: Path = ROOT) -> dict[str, Any] | None:
    return _load_index_with_path(root)[0]


def _resolve_pack_path(pack_rel: str, root: Path, index_path: Path | None) -> str:
    if (root / pack_rel).is_file():
        return pack_rel
    fname = Path(pack_rel).name
    candidates: list[Path] = []
    if index_path is not None:
        candidates.append(index_path.parent / fname)
    candidates.append(root / "mm-terminology/references" / fname)
    for cand in candidates:
        if cand.is_file():
            try:
                return cand.relative_to(root).as_posix()
            except ValueError:
                return cand.as_posix()
    return pack_rel


def match_prompt_fast(prompt: str, index: dict[str, Any], max_hits: int = 5) -> tuple[list[dict[str, Any]], list[str]]:
    res = vm.match_prompt(prompt, index, limit=max_hits)
    return res["entries"], res["reference_packs_to_load"]


def build_hook_output(prompt: str, root: Path = ROOT) -> dict[str, Any]:
    index, index_path = _load_index_with_path(root)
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


def main() -> int:
    try:
        raw = sys.stdin.read().strip()
        prompt = str((json.loads(raw) if raw else {}).get("prompt") or "")
        sys.stdout.write(json.dumps(build_hook_output(prompt)) + "\n")
    except Exception:
        sys.stdout.write("{}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
