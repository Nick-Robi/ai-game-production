#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
INDEX_PATH = SKILL_DIR / "references/vocab_index.json"
for _parent in (SKILL_DIR, *SKILL_DIR.parents[:3]):
    _candidate = _parent / "scripts"
    if (_candidate / "vocab_matcher.py").is_file():
        if str(_candidate) not in sys.path:
            sys.path.insert(0, str(_candidate))
        break

import vocab_matcher as vm


def load_index(index_path: Path = INDEX_PATH) -> dict[str, Any]:
    if not index_path.is_file():
        raise FileNotFoundError(f"Missing vocabulary index: {index_path}")
    return json.loads(index_path.read_text(encoding="utf-8"))


def query_by_group(index: dict[str, Any], group: str) -> list[dict[str, Any]]:
    raw = group.strip().upper()
    code = f"G{int(raw):02d}" if raw.isdigit() else raw
    return [e for e in index.get("entries") or [] if e.get("group") == code]


def query_by_role(index: dict[str, Any], role: str) -> list[dict[str, Any]]:
    target = role.strip().lower().replace("-", "_")
    return [e for e in index.get("entries") or [] if target in (e.get("roles") or ())]


def query_by_symptom(index: dict[str, Any], text: str, limit: int = 8) -> list[dict[str, Any]]:
    return vm.match_prompt(text, index, limit=limit)["entries"]


def _resolve_pack_path(pack_rel: str, index_path: Path) -> str:
    idx_resolved = index_path.resolve()
    refs = idx_resolved.parent
    if refs.parts[-2:] == ("mm-terminology", "references"):
        root = refs.parent.parent
        if root.parts[-2:] == (".agents", "skills"):
            root = root.parent.parent
        if (root / pack_rel).is_file():
            return pack_rel
        sibling = refs / Path(pack_rel).name
        return sibling.relative_to(root).as_posix() if sibling.is_file() else pack_rel
    for cand_root in (*idx_resolved.parents[:4], SKILL_DIR.parent):
        if (cand_root / pack_rel).is_file():
            return pack_rel
    fname = Path(pack_rel).name
    sibling = idx_resolved.parent / fname
    if sibling.is_file():
        for root_cand in reversed(idx_resolved.parents[:3]):
            try:
                return sibling.relative_to(root_cand).as_posix()
            except ValueError:
                continue
        return sibling.as_posix()
    return pack_rel


def _with_resolved_packs(entries: list[dict[str, Any]], index_path: Path) -> list[dict[str, Any]]:
    return [{**e, "reference_pack": _resolve_pack_path(str(e.get("reference_pack") or ""), index_path)} for e in entries]


def format_markdown(entries: list[dict[str, Any]], heading: str) -> str:
    lines = [f"# {heading}", "", f"Matches: **{len(entries)}**", ""]
    for item in entries:
        roles = ", ".join(f"`{r}`" for r in item.get("roles") or ())
        lines.append(f"- **{item['term']}** (`{item['group']}`, {roles}): {item['plain_english']}")
        lines.append(f"  Reference: `{item['reference_pack']}`")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lookup_term.py", description="Query precompiled mm-terminology vocabulary index.")
    parser.add_argument("--index", type=Path, default=INDEX_PATH, help="Path to vocab_index.json")
    parser.add_argument("--symptom", default="", help="Plain-English symptom or term to translate")
    parser.add_argument("--group", default="", help="Group number (1-13) or code (G01-G13)")
    parser.add_argument("--role", default="", help="Studio role ID to list owned terminology")
    parser.add_argument("--limit", type=int, default=8, help="Max results for symptom query")
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown", help="Output format")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    index = load_index(args.index)
    if args.symptom:
        entries = query_by_symptom(index, args.symptom, limit=args.limit)
        title = f"Terminology Matches for: {args.symptom}"
    elif args.group:
        entries = query_by_group(index, args.group)
        title = f"Terminology Group {args.group}"
    elif args.role:
        entries = query_by_role(index, args.role)
        title = f"Terminology for Role {args.role}"
    else:
        entries = list(index.get("entries") or [])[: args.limit]
        title = "Terminology Index Sample"
    entries = _with_resolved_packs(entries, args.index)
    if args.format == "json":
        print(json.dumps({"count": len(entries), "entries": entries}, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(entries, title))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
