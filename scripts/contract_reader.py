from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONTRACT_RELPATH = "studio/done_contract.json"
DONE_BAR = 9.0
GRADER_ROLES = frozenset({"production_orchestrator", "qa_lead"})
DONE_TRAILER = "Done-Node"


def load_contract(root: Path, path: Path | None = None) -> dict[str, Any]:
    target = path if path is not None else root / CONTRACT_RELPATH
    return json.loads(target.read_text(encoding="utf-8"))


def _child_refs(node: dict[str, Any]) -> list[str]:
    return [c["ref"] for c in node.get("criteria") or [] if isinstance(c, dict) and c.get("type") == "node" and isinstance(c.get("ref"), str)]


def ancestry(contract: dict[str, Any], node_id: str) -> list[dict[str, str]]:
    parent_of: dict[str, str] = {}
    for nid, node in contract["nodes"].items():
        for ref in _child_refs(node):
            parent_of[ref] = nid
    chain: list[dict[str, str]] = []
    cur = parent_of.get(node_id)
    seen: set[str] = set()
    while cur is not None and cur not in seen:
        seen.add(cur)
        node = contract["nodes"][cur]
        chain.append({"node_id": cur, "level": node["level"], "what_done_means": node["what_done_means"]})
        cur = parent_of.get(cur)
    return chain
