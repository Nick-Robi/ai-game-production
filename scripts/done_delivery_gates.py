from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from scripts import grading_rubric as gr
from scripts.contract_reader import DONE_BAR, GRADER_ROLES

SCHEMA_VERSION = "1.0.0"
MAX_SCORE = 10.0
DELIVERABLE_DIR = "game/evidence/deliverables"
DELIVERY_STATUSES = ("awaiting_owner_review", "owner_accepted", "owner_rejected")
LATCHED_STATUSES = frozenset({"awaiting_owner_review", "owner_accepted"})
NODE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _resolve_in_root(root: Path, rel: str) -> Path | None:
    try:
        candidate = (root / rel).resolve()
        candidate.relative_to(root.resolve())
    except (OSError, RuntimeError, ValueError):
        return None
    return candidate


def _read_json(root: Path, rel: str) -> tuple[Any, str | None]:
    target = _resolve_in_root(root, rel)
    if target is None or not target.is_file():
        return None, "missing"
    try:
        return json.loads(target.read_text(encoding="utf-8")), None
    except (OSError, ValueError) as exc:
        return None, f"unreadable: {exc}"


def deliverable_relpath(node_id: str) -> str:
    return f"{DELIVERABLE_DIR}/{node_id}.deliverable.json"


def _complete(row: Any, *fields: str) -> bool:
    return isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k].strip() for k in fields)


def _passing_score(score: Any) -> bool:
    return gr._is_number(score) and DONE_BAR <= score <= MAX_SCORE


def delivery_error(record: Any, node_id: str) -> str | None:
    if not isinstance(record, dict):
        return "deliverable must be a JSON object"
    if not isinstance(node_id, str) or record.get("node_id") != node_id or not NODE_ID_RE.fullmatch(node_id):
        return "node_id must match the deliverable filename"
    if record.get("schema_version") != SCHEMA_VERSION or record.get("done_bar") != DONE_BAR:
        return "invalid schema_version or done_bar"
    if not _complete(record, "level", "title", "owner", "reviewer", "what_done_means", "node_sha256", "delivered_by"):
        return "missing deliverable identity or review details"
    if not re.fullmatch(r"[0-9a-f]{64}", record["node_sha256"]):
        return "invalid node_sha256"
    if record["delivered_by"] not in GRADER_ROLES:
        return f"delivered_by must be one of {sorted(GRADER_ROLES)}"
    status = record.get("status")
    if status not in DELIVERY_STATUSES:
        return f"status must be one of {list(DELIVERY_STATUSES)}"
    review = record.get("owner_review")
    if status == "awaiting_owner_review":
        if review is not None:
            return "pending delivery cannot have an owner_review"
    else:
        decision = "accept" if status == "owner_accepted" else "reject"
        if not isinstance(review, dict) or review.get("decision") != decision or not isinstance(review.get("note"), str):
            return "owner_review must match the recorded decision"
        if decision == "reject" and not review["note"].strip():
            return "rejection requires a note"
    if not _passing_score(record.get("done_score")) or not _passing_score(record.get("progress_score")):
        return f"done_score and progress_score must be between {DONE_BAR} and {MAX_SCORE}"
    criteria = record.get("criteria")
    if not isinstance(criteria, list) or not criteria or not all(
        _complete(c, "id", "type", "detail") and _passing_score(c.get("score")) for c in criteria
    ):
        return "criteria must contain scored review details"
    if min(c["score"] for c in criteria) != record["done_score"]:
        return "done_score must equal the lowest criterion score"
    children = record.get("children", [])
    if not isinstance(children, list) or not all(
        _complete(c, "node_id", "action") and c["action"] == "DONE" and _passing_score(c.get("done_score")) for c in children
    ):
        return "invalid child review details"
    files = record.get("tracked_files")
    if not isinstance(files, list) or not all(
        _complete(f, "path") and isinstance(f.get("exists"), bool) and isinstance(f.get("sources"), list)
        and all(isinstance(s, str) for s in f["sources"]) for f in files
    ):
        return "invalid tracked_files review details"
    return None


def read_delivery(root: Path, node_id: str) -> tuple[dict[str, Any] | None, str | None]:
    if not NODE_ID_RE.fullmatch(node_id):
        return None, "invalid node id"
    payload, error = _read_json(root, deliverable_relpath(node_id))
    error = error or delivery_error(payload, node_id)
    return (None, error) if error else (payload, None)


def load_delivery(root: Path, node_id: str) -> dict[str, Any] | None:
    return read_delivery(root, node_id)[0]


def scan_deliveries(root: Path, contract: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    records, errors = [], []
    for path in sorted((root / DELIVERABLE_DIR).glob("*.deliverable.json")):
        nid = path.name.removesuffix(".deliverable.json")
        rel = path.relative_to(root).as_posix()
        payload, error = read_delivery(root, nid)
        if not error and contract is not None and nid not in contract["nodes"]:
            error = f"deliverable for unknown node '{nid}'"
        if error:
            errors.append(f"{rel}: {error}")
        else:
            records.append(payload)
    return records, errors


def list_deliveries(root: Path) -> list[dict[str, Any]]:
    records, errors = scan_deliveries(root)
    if errors:
        raise ValueError("; ".join(errors))
    return records


def check_deliveries(root: Path, contract: dict[str, Any]) -> list[str]:
    return scan_deliveries(root, contract)[1]


def owner_review(root: Path, node_id: str, *, accept: bool, note: str) -> dict[str, Any]:
    record = load_delivery(root, node_id)
    if record is None:
        raise ValueError(f"No deliverable for '{node_id}' at {deliverable_relpath(node_id)}")
    if record.get("status") != "awaiting_owner_review":
        raise ValueError(f"Deliverable '{node_id}' is {record.get('status')}, not awaiting_owner_review")
    if not accept and not note.strip():
        raise ValueError("A rejection needs --note saying what to change")
    record["status"] = "owner_accepted" if accept else "owner_rejected"
    record["owner_review"] = {"decision": "accept" if accept else "reject", "note": note.strip()}
    (root / deliverable_relpath(node_id)).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record


def format_deliverable_markdown(record: dict[str, Any]) -> str:
    lines = [
        f"# Deliverable: `{record['node_id']}` - {record['title']} ({record['status']})",
        "",
        f"> {record['what_done_means']}",
        "",
        f"- **Score:** done `{record['done_score']}` / progress `{record['progress_score']}` (bar `{record['done_bar']}`)",
        f"- **Owner -> reviewer:** `{record['owner']}` -> `{record['reviewer']}`; delivered by `{record['delivered_by']}` at `{record.get('delivered_at_sha')}`",
        "",
        "## Criteria",
        "",
    ]
    lines += [f"- `{c['id']}` ({c['type']}) `{c['score']}` - {c['detail']}" for c in record["criteria"]]
    if record.get("children"):
        lines += ["", "## Subtasks", ""]
        lines += [f"- `{c['node_id']}` {c['action']} `{c['done_score']}` (delivery: {c.get('delivery') or 'none'})" for c in record["children"]]
    lines += ["", "## Files produced for this goal", ""]
    lines += [f"- `{f['path']}`{'' if f['exists'] else ' (deleted)'} - {', '.join(f['sources'])}" for f in record["tracked_files"]] or ["- none tracked"]
    review = record.get("owner_review")
    lines += ["", "## Owner review", ""]
    lines.append(
        f"- {review['decision']}: {review['note'] or '(no note)'}" if review
        else f"- pending: `python scripts/done_contract.py review --node {record['node_id']} --accept|--reject --note \"...\" --confirm-owner`"
    )
    return "\n".join(lines) + "\n"
