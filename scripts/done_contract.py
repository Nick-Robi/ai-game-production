#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import grading_rubric as gr
from scripts.contract_reader import (
    CONTRACT_RELPATH,
    DONE_BAR,
    GRADER_ROLES,
    DONE_TRAILER,
    load_contract,
    _child_refs,
    ancestry,
)

SCHEMA_VERSION = "1.0.0"
DONE_HEADING = "What Done Means"
DONE_HEADING_DOCS = ("GEMINI.md", "PRODUCTION.md", "studio/WORKBOARD.md", "handoff.md", "README.md")
LEVEL_RANK = {"product": 0, "milestone": 1, "card": 2, "task": 3}
CRITERION_TYPES = ("node", "grade", "handoff", "artifact", "command")
EVIDENCE_TYPES = frozenset({"grade", "handoff", "artifact", "command"})
GRADED_TYPES = frozenset({"grade", "handoff"})
MAX_SCORE = 10.0
NODE_REVIEWERS = GRADER_ROLES | {"owner"}
EVIDENCE_PREFIX = "game/evidence/"
GRADE_SUFFIX = ".grade.json"
DELIVERABLE_DIR = "game/evidence/deliverables"
GRADE_SETUP_GLOBS = (CONTRACT_RELPATH, "game/evidence/**/*.grade.json", f"{DELIVERABLE_DIR}/**")
DELIVERY_STATUSES = ("awaiting_owner_review", "owner_accepted", "owner_rejected")
LATCHED_STATUSES = frozenset({"awaiting_owner_review", "owner_accepted"})
DEFINITION_LEVELS = frozenset({"product", "milestone"})
FORBIDDEN_NODE_KEYS = ("pass_threshold", "blocking")
NODE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MIN_STATEMENT_LEN = 25
CRITICAL_CAP = 3.0
COMMAND_TIMEOUT_S = 600
DOC_BLOCK_RE = re.compile(
    r"(<!-- done-contract:begin view=(?P<view>[a-z_]+) -->\n)(?P<body>.*?)(<!-- done-contract:end -->)",
    re.DOTALL,
)
DOC_VIEWS = {"PRODUCTION.md": "product", "studio/WORKBOARD.md": "cards"}


def write_contract(root: Path, contract: dict[str, Any], path: Path | None = None) -> None:
    target = path if path is not None else root / CONTRACT_RELPATH
    target.write_text(json.dumps(contract, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _registered_roles(root: Path) -> set[str]:
    agents_dir = root / ".gemini/agents"
    return {p.stem for p in agents_dir.glob("*.md")} if agents_dir.is_dir() else set()


def _criterion_paths(crit: dict[str, Any]) -> list[str]:
    if crit.get("type") in {"grade", "handoff"}:
        return [crit["path"]] if isinstance(crit.get("path"), str) else []
    if crit.get("type") == "artifact":
        paths = crit.get("paths")
        return [p for p in paths if isinstance(p, str)] if isinstance(paths, list) else []
    return []


def _resolve_in_root(root: Path, rel: str) -> Path | None:
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    return candidate


def validate_contract(root: Path, contract: Any, *, check_roles: bool = True) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["done contract must be a JSON object"]
    if contract.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be '{SCHEMA_VERSION}' (got {contract.get('schema_version')!r})")
    nodes = contract.get("nodes")
    root_id = contract.get("root")
    if not isinstance(nodes, dict) or not nodes:
        return errors + ["nodes must be a non-empty object keyed by node id"]
    if not isinstance(root_id, str) or root_id not in nodes:
        errors.append(f"root must name an existing node (got {root_id!r})")
    roles = _registered_roles(root) if check_roles else set()
    parents: dict[str, list[str]] = {nid: [] for nid in nodes}

    for nid, node in nodes.items():
        label = f"node '{nid}'"
        if not NODE_ID_RE.match(nid):
            errors.append(f"{label}: id must match {NODE_ID_RE.pattern}")
        if not isinstance(node, dict):
            errors.append(f"{label}: must be an object")
            continue
        level = node.get("level")
        if level not in LEVEL_RANK:
            errors.append(f"{label}: level must be one of {list(LEVEL_RANK)} (got {level!r})")
        statement = node.get("what_done_means")
        if not isinstance(statement, str) or len(statement.strip()) < MIN_STATEMENT_LEN or gr._is_placeholder_text(statement):
            errors.append(f"{label}: what_done_means must be a concrete statement of at least {MIN_STATEMENT_LEN} chars")
        if not isinstance(node.get("title"), str) or not node["title"].strip():
            errors.append(f"{label}: title must be a non-empty string")
        owner = node.get("owner")
        reviewer = node.get("reviewer")
        if not isinstance(owner, str) or not owner:
            errors.append(f"{label}: owner must be a studio role")
        elif check_roles and owner not in roles:
            errors.append(f"{label}: owner '{owner}' is not a registered studio role")
        if reviewer not in NODE_REVIEWERS:
            errors.append(f"{label}: reviewer must be one of {sorted(NODE_REVIEWERS)}; only graders touch the grade setup (got {reviewer!r})")
        if isinstance(owner, str) and owner and owner == reviewer:
            errors.append(f"{label}: self-review forbidden (owner == reviewer == '{owner}')")
        for key in FORBIDDEN_NODE_KEYS:
            if key in node:
                errors.append(f"{label}: '{key}' is forbidden; DONE always means every criterion scored >= {DONE_BAR}/10")

        criteria = node.get("criteria")
        if not isinstance(criteria, list) or not criteria:
            errors.append(f"{label}: criteria must be a non-empty list")
            continue
        seen_ids: set[str] = set()
        has_graded = False
        for idx, crit in enumerate(criteria):
            clabel = f"{label} criteria[{idx}]"
            if not isinstance(crit, dict):
                errors.append(f"{clabel}: must be an object")
                continue
            cid = crit.get("id")
            if not isinstance(cid, str) or not NODE_ID_RE.match(cid):
                errors.append(f"{clabel}: id must match {NODE_ID_RE.pattern}")
            elif cid in seen_ids:
                errors.append(f"{clabel}: duplicate criterion id '{cid}'")
            else:
                seen_ids.add(cid)
            ctype = crit.get("type")
            if ctype not in CRITERION_TYPES:
                errors.append(f"{clabel}: type must be one of {list(CRITERION_TYPES)} (got {ctype!r})")
                continue
            if ctype in GRADED_TYPES:
                has_graded = True
            weight = crit.get("weight", 1)
            if not gr._is_number(weight) or float(weight) <= 0:
                errors.append(f"{clabel}: weight must be a positive number")
            if "blocking" in crit:
                errors.append(f"{clabel}: 'blocking' is forbidden; every criterion must reach {DONE_BAR}/10")
            desc = crit.get("describes")
            if not isinstance(desc, str) or len(desc.strip()) < 10 or gr._is_placeholder_text(desc):
                errors.append(f"{clabel}: describes must say concretely what this criterion proves")
            if ctype == "node":
                ref = crit.get("ref")
                if not isinstance(ref, str) or ref not in nodes:
                    errors.append(f"{clabel}: ref must name an existing node (got {ref!r})")
                else:
                    parents[ref].append(nid)
                    child = nodes[ref]
                    if isinstance(child, dict) and child.get("level") in LEVEL_RANK and level in LEVEL_RANK:
                        crank, prank = LEVEL_RANK[child["level"]], LEVEL_RANK[level]
                        if not (crank > prank or (crank == prank == LEVEL_RANK["task"])):
                            errors.append(f"{clabel}: child '{ref}' level '{child['level']}' must sit below parent level '{level}'")
            elif ctype == "command":
                argv = crit.get("argv")
                if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and a for a in argv):
                    errors.append(f"{clabel}: command criteria need a non-empty argv list of strings")
            else:
                paths = _criterion_paths(crit)
                if not paths:
                    key = "paths" if ctype == "artifact" else "path"
                    errors.append(f"{clabel}: {ctype} criteria need a concrete '{key}'")
                for p in paths:
                    if gr._is_placeholder_text(p) or _resolve_in_root(root, p) is None:
                        errors.append(f"{clabel}: path '{p}' must be concrete and inside the project root")
                    elif ctype == "grade" and not (p.startswith(EVIDENCE_PREFIX) and p.endswith(GRADE_SUFFIX)):
                        errors.append(f"{clabel}: grade path '{p}' must match {EVIDENCE_PREFIX}**/*{GRADE_SUFFIX} (grader-owned)")
        if not _child_refs(node) and not has_graded:
            errors.append(f"{label}: leaf nodes need at least one independently graded criterion ({sorted(GRADED_TYPES)})")

    for nid, plist in parents.items():
        if nid == root_id:
            if plist:
                errors.append(f"root node '{nid}' must not be a child of {plist}")
        elif len(plist) == 0:
            errors.append(f"node '{nid}' is orphaned: no parent lists it as a node criterion")
        elif len(plist) > 1:
            errors.append(f"node '{nid}' has multiple parents {plist}; the done tree must be a tree")
    approval = contract.get("owner_approval")
    if approval is not None and (not isinstance(approval, dict) or not isinstance(approval.get("definition_sha256"), str)):
        errors.append("owner_approval must be an object with a definition_sha256 string")
    if isinstance(root_id, str) and root_id in nodes and isinstance(nodes[root_id], dict):
        if nodes[root_id].get("level") != "product":
            errors.append(f"root node '{root_id}' must have level 'product'")
        if _find_cycle(nodes, root_id):
            errors.append("done tree contains a cycle")
    return errors


def _find_cycle(nodes: dict[str, Any], start: str) -> bool:
    stack: list[tuple[str, int]] = [(start, 0)]
    path: list[str] = []
    on_path: set[str] = set()
    while stack:
        nid, state = stack.pop()
        if state == 1:
            path.pop()
            on_path.discard(nid)
            continue
        if nid in on_path:
            return True
        node = nodes.get(nid)
        if not isinstance(node, dict):
            continue
        path.append(nid)
        on_path.add(nid)
        stack.append((nid, 1))
        for ref in _child_refs(node):
            if ref in on_path:
                return True
            stack.append((ref, 0))
    return False


def definition_sha256(contract: dict[str, Any]) -> str:
    nodes = contract.get("nodes") or {}
    definition = {
        "root": contract.get("root"),
        "nodes": {nid: n for nid, n in sorted(nodes.items()) if isinstance(n, dict) and n.get("level") in DEFINITION_LEVELS},
    }
    canon = json.dumps(definition, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def owner_approval_status(contract: dict[str, Any]) -> tuple[bool, str]:
    approval = contract.get("owner_approval")
    if not isinstance(approval, dict) or not approval.get("definition_sha256"):
        return False, "product/milestone definition has no owner approval (run: done_contract.py approve --confirm-owner)"
    if approval["definition_sha256"] != definition_sha256(contract):
        return False, "product/milestone definition changed since owner approval; owner must re-approve"
    return True, "owner approved the current product/milestone definition"


def _git(root: Path, *args: str) -> int:
    try:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=60, check=False).returncode
    except (OSError, subprocess.TimeoutExpired):
        return 1


def _git_out(root: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _commit_pin_error(root: Path, commit_sha: Any) -> str | None:
    if not isinstance(commit_sha, str) or not gr.GIT_SHA_RE.match(commit_sha.strip()):
        return "no commit_sha pins the graded revision"
    if _git(root, "cat-file", "-e", f"{commit_sha.strip()}^{{commit}}") != 0:
        return f"commit_sha {commit_sha.strip()} is not in this repository"
    return None


def grader_errors(payload: dict[str, Any], node: dict[str, Any], roles: set[str]) -> list[str]:
    owner = gr.normalize_role(node.get("owner"))
    author = gr.normalize_role(payload.get("author_role"))
    reviewer = gr.normalize_role(payload.get("reviewer_role"))
    spawned_by = gr.normalize_role(payload.get("grader_spawned_by"))
    errors = []
    if author != owner:
        errors.append(f"author_role '{payload.get('author_role')}' must be the node owner '{node.get('owner')}' (rubrics are agent-specific)")
    if owner in {reviewer, spawned_by}:
        errors.append(f"node owner '{node.get('owner')}' cannot grade its own work, directly or via a subagent it spawned")
    elif reviewer in GRADER_ROLES:
        pass
    elif spawned_by not in GRADER_ROLES:
        errors.append(f"reviewer_role '{payload.get('reviewer_role')}' is not a grader; use {sorted(GRADER_ROLES)} or a grading subagent with grader_spawned_by set to one of them")
    elif reviewer in roles:
        errors.append(f"grading subagent '{payload.get('reviewer_role')}' must be a dedicated grader, not the studio role '{reviewer}'")
    return errors


def _read_json(root: Path, rel: str) -> tuple[Any, str | None]:
    target = _resolve_in_root(root, rel)
    if target is None or not target.is_file():
        return None, "missing"
    try:
        return json.loads(target.read_text(encoding="utf-8")), None
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"unreadable: {exc}"


def _score_grade(root: Path, crit: dict[str, Any], node: dict[str, Any], roles: set[str]) -> tuple[float, bool, str]:
    payload, err = _read_json(root, crit["path"])
    if err == "missing":
        return 0.0, False, f"grade report missing: {crit['path']}"
    if err:
        return 0.0, True, f"grade report {err}"
    res = gr.evaluate_grading_report(payload, pass_threshold=DONE_BAR, allow_single_family=True)
    if not res.get("valid"):
        return 0.0, True, f"grade report invalid: {'; '.join(res.get('errors') or [])}"
    problems = grader_errors(payload, node, roles)
    pin = _commit_pin_error(root, payload.get("commit_sha"))
    if pin:
        problems.append(pin)
    if problems:
        return 0.0, True, f"grade report rejected: {'; '.join(problems)}"
    score = float(res.get("final_score") or 0.0)
    return score, True, f"grading_rubric final_score {score}/10 by {payload.get('reviewer_role')}"


def _handoff_grading_payload(root: Path, payload: dict[str, Any]) -> Any:
    if payload.get("grading_report") is not None:
        return payload["grading_report"]
    rel = payload.get("grading_report_path")
    return _read_json(root, rel)[0] if isinstance(rel, str) and rel.strip() else None


def _score_handoff(root: Path, crit: dict[str, Any], node: dict[str, Any], roles: set[str]) -> tuple[float, bool, str]:
    payload, err = _read_json(root, crit["path"])
    if err == "missing":
        return 0.0, False, f"handoff missing: {crit['path']}"
    if err:
        return 0.0, True, f"handoff {err}"
    from scripts import studio_orchestrator as so

    res = so.validate_handoff_payload(root, payload, require_grading=True, pass_threshold=DONE_BAR, allow_single_family=True)
    if not (res.get("valid") and res.get("verdict") == "PASS"):
        reason = "; ".join(res.get("errors") or []) or f"verdict {res.get('verdict')}"
        return 0.0, True, f"handoff not PASS: {reason}"
    grading = _handoff_grading_payload(root, payload)
    problems = grader_errors(grading, node, roles) if isinstance(grading, dict) else ["handoff has no grading_report"]
    pin = _commit_pin_error(root, payload.get("commit_sha"))
    if pin:
        problems.append(pin)
    if problems:
        return 0.0, True, f"handoff grade rejected: {'; '.join(problems)}"
    score = float((res.get("grading_evaluation") or {}).get("final_score") or 0.0)
    return score, True, f"handoff PASS, graded {score}/10"


def _score_artifact(root: Path, crit: dict[str, Any]) -> tuple[float, bool, str]:
    missing = []
    for rel in _criterion_paths(crit):
        target = _resolve_in_root(root, rel)
        if target is None or not target.exists() or (target.is_file() and target.stat().st_size == 0):
            missing.append(rel)
    total = len(_criterion_paths(crit))
    if missing:
        return 0.0, len(missing) < total, f"missing or empty: {', '.join(missing)}"
    return MAX_SCORE, True, f"{total} artifact(s) present"


def _score_command(root: Path, crit: dict[str, Any], run_commands: bool) -> tuple[float, bool, str]:
    argv = list(crit["argv"])
    if not run_commands:
        return 0.0, False, "not run (pass --run-commands to execute)"
    if argv[0] in {"python", "python3"}:
        argv[0] = sys.executable
    try:
        proc = subprocess.run(argv, cwd=root, capture_output=True, text=True, timeout=COMMAND_TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 0.0, True, f"command failed to run: {exc}"
    return (MAX_SCORE if proc.returncode == 0 else 0.0), True, f"exit_code {proc.returncode}"


def _classify(done_score: float, evidence_present: bool) -> tuple[str, str]:
    if done_score >= DONE_BAR:
        return "PASS", "DONE"
    if not evidence_present:
        return "FAIL", "NOT_STARTED"
    if done_score < gr.DISCARD_THRESHOLD:
        return "FAIL", "DISCARD"
    return "FAIL", "ITERATE"


def _row(cid: str, ctype: str, describes: str, weight: float, score: float, present: bool, detail: str) -> dict[str, Any]:
    clamped = min(max(float(score), 0.0), MAX_SCORE)
    return {
        "id": cid,
        "type": ctype,
        "describes": describes,
        "weight": weight,
        "score": clamped,
        "evidence_present": present,
        "resolved": clamped >= DONE_BAR,
        "detail": detail,
    }


def node_sha256(node: dict[str, Any]) -> str:
    stripped = {
        **node,
        "criteria": [c for c in node.get("criteria") or [] if not (isinstance(c, dict) and c.get("type") == "node")],
    }
    return hashlib.sha256(json.dumps(stripped, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def deliverable_relpath(node_id: str) -> str:
    return f"{DELIVERABLE_DIR}/{node_id}.deliverable.json"


def load_delivery(root: Path, node_id: str) -> dict[str, Any] | None:
    payload, err = _read_json(root, deliverable_relpath(node_id))
    return payload if err is None and isinstance(payload, dict) and payload.get("node_id") == node_id else None


def _latch(delivery: dict[str, Any] | None, node: dict[str, Any]) -> bool:
    return (
        delivery is not None
        and delivery.get("status") in LATCHED_STATUSES
        and delivery.get("node_sha256") == node_sha256(node)
        and gr._is_number(delivery.get("done_score"))
        and float(delivery["done_score"]) >= DONE_BAR
    )


def _base_result(node_id: str, node: dict[str, Any]) -> dict[str, Any]:
    return {
        "node_id": node_id,
        "level": node["level"],
        "title": node["title"],
        "what_done_means": node["what_done_means"],
        "owner": node["owner"],
        "reviewer": node["reviewer"],
        "done_bar": DONE_BAR,
    }


def evaluate_node(
    root: Path,
    contract: dict[str, Any],
    node_id: str,
    *,
    run_commands: bool = False,
    use_latch: bool = True,
    _memo: dict[str, dict[str, Any]] | None = None,
    _stack: tuple[str, ...] = (),
    _roles: set[str] | None = None,
) -> dict[str, Any]:
    memo = _memo if _memo is not None else {}
    if node_id in memo:
        return memo[node_id]
    nodes = contract["nodes"]
    if node_id not in nodes:
        raise ValueError(f"Unknown done node '{node_id}'")
    if node_id in _stack:
        raise ValueError(f"Cycle detected at done node '{node_id}'")
    roles = _roles if _roles is not None else _registered_roles(root)
    node = nodes[node_id]
    delivery = load_delivery(root, node_id)
    if use_latch and _latch(delivery, node):
        score = float(delivery["done_score"])
        row = _row("deliverable", "deliverable", "Delivered and latched; awaiting or holding owner review", 1.0, score, True,
                   f"latched {delivery['status']} at {delivery.get('delivered_at_sha')} ({deliverable_relpath(node_id)})")
        result = {
            **_base_result(node_id, node),
            "progress_score": float(delivery.get("progress_score", score)),
            "done_score": score,
            "critical": False,
            "verdict": "PASS",
            "action": "DONE",
            "evidence_present": True,
            "trigger_deep_research": False,
            "latched": True,
            "delivery": {"status": delivery["status"], "path": deliverable_relpath(node_id)},
            "next_step": "owner reviews the deliverable report" if delivery["status"] == "awaiting_owner_review" else "ready for CI",
            "gaps_to_done": [],
            "criteria": [row],
            "children": [],
        }
        memo[node_id] = result
        return result
    rows: list[dict[str, Any]] = []
    children: list[dict[str, Any]] = []
    for crit in node["criteria"]:
        ctype = crit["type"]
        if ctype == "node":
            child = evaluate_node(root, contract, crit["ref"], run_commands=run_commands, use_latch=True, _memo=memo, _stack=(*_stack, node_id), _roles=roles)
            children.append(child)
            score, present = child["done_score"], child["evidence_present"]
            detail = f"child {crit['ref']} {child['action']} ({child['done_score']}/10)"
        elif ctype == "grade":
            score, present, detail = _score_grade(root, crit, node, roles)
        elif ctype == "handoff":
            score, present, detail = _score_handoff(root, crit, node, roles)
        elif ctype == "artifact":
            score, present, detail = _score_artifact(root, crit)
        else:
            score, present, detail = _score_command(root, crit, run_commands)
        rows.append(_row(crit["id"], ctype, crit.get("describes", ""), float(crit.get("weight", 1)), score, present, detail))
    if node_id == contract.get("root"):
        approved, why = owner_approval_status(contract)
        rows.append(_row("owner_approval", "owner_approval", "Owner signed the current product/milestone definition", 1.0, MAX_SCORE if approved else 0.0, approved, why))
    total_weight = sum(r["weight"] for r in rows)
    progress = round(sum(r["weight"] * r["score"] for r in rows) / total_weight, 2)
    done_score = min(r["score"] for r in rows)
    evidence_present = any(r["evidence_present"] for r in rows)
    verdict, action = _classify(done_score, evidence_present)
    if action == "DONE":
        next_step = f"deliver: python scripts/done_contract.py deliver --node {node_id} --by production_orchestrator"
    elif delivery is not None and delivery.get("status") == "owner_rejected":
        next_step = f"owner rejected the last deliverable: {(delivery.get('owner_review') or {}).get('note', '')}".rstrip(": ")
    else:
        next_step = "close the gaps below (if the owner cannot reach >= 9.0 alone, delegate subtasks down via add-task)"
    result = {
        **_base_result(node_id, node),
        "progress_score": progress,
        "done_score": done_score,
        "critical": evidence_present and done_score < CRITICAL_CAP,
        "verdict": verdict,
        "action": action,
        "evidence_present": evidence_present,
        "trigger_deep_research": action == "DISCARD",
        "latched": False,
        "delivery": {"status": delivery["status"], "path": deliverable_relpath(node_id)} if delivery else None,
        "next_step": next_step,
        "gaps_to_done": [f"{r['id']}: {r['detail']}" for r in rows if not r["resolved"]],
        "criteria": rows,
        "children": children,
    }
    memo[node_id] = result
    return result


def evaluate_contract(root: Path, contract: dict[str, Any], node_id: str | None = None, *, run_commands: bool = False) -> dict[str, Any]:
    errors = validate_contract(root, contract)
    if errors:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "verdict": "FAIL", "action": "REJECT", "errors": errors}
    target = node_id or contract["root"]
    res = evaluate_node(root, contract, target, run_commands=run_commands)
    return {"schema_version": SCHEMA_VERSION, "valid": True, "ancestry": ancestry(contract, target), **res, "errors": []}


def _trailer_commits(root: Path, node_id: str) -> list[tuple[str, list[str]]]:
    out = _git_out(root, "log", "--fixed-strings", f"--grep={DONE_TRAILER}: {node_id}", "--format=%x1e%H%x1f%B%x1f", "--name-only")
    if not out:
        return []
    trailer = re.compile(rf"^{re.escape(DONE_TRAILER)}:\s*{re.escape(node_id)}\s*$", re.MULTILINE)
    commits = []
    for record in out.split("\x1e")[1:]:
        parts = record.split("\x1f")
        if len(parts) < 3 or not trailer.search(parts[1]):
            continue
        commits.append((parts[0].strip(), [ln.strip() for ln in parts[2].splitlines() if ln.strip()]))
    return commits


def tracked_files(root: Path, contract: dict[str, Any], node_id: str) -> list[dict[str, Any]]:
    sources: dict[str, set[str]] = {}

    def track(rel: Any, source: str) -> None:
        if isinstance(rel, str) and rel.strip():
            sources.setdefault(gr.normalize_artifact_path(rel.strip()), set()).add(source)

    for crit in contract["nodes"][node_id]["criteria"]:
        ctype, cid = crit["type"], crit["id"]
        if ctype == "artifact":
            for p in _criterion_paths(crit):
                track(p, f"artifact:{cid}")
        elif ctype in GRADED_TYPES:
            track(crit["path"], f"{ctype}:{cid}")
            payload, _ = _read_json(root, crit["path"])
            if not isinstance(payload, dict):
                continue
            grading = payload if ctype == "grade" else _handoff_grading_payload(root, payload)
            for p in payload.get("artifacts") or [] if ctype == "handoff" else []:
                track(p, f"handoff-artifact:{cid}")
            for p in (grading.get("artifact_paths") or []) if isinstance(grading, dict) else []:
                track(p, f"graded:{cid}")
    for sha, files in _trailer_commits(root, node_id):
        for p in files:
            track(p, f"commit:{sha[:12]}")
    return [
        {"path": path, "exists": (root / path).exists(), "sources": sorted(srcs)}
        for path, srcs in sorted(sources.items())
    ]


def deliver(root: Path, contract: dict[str, Any], node_id: str, *, by: str) -> dict[str, Any]:
    if by not in GRADER_ROLES:
        raise ValueError(f"deliver is grader-only: --by must be one of {sorted(GRADER_ROLES)}")
    errors = validate_contract(root, contract)
    if errors:
        raise ValueError("; ".join(errors))
    if node_id not in contract["nodes"]:
        raise ValueError(f"Unknown done node '{node_id}'")
    existing = load_delivery(root, node_id)
    node = contract["nodes"][node_id]
    if _latch(existing, node):
        raise ValueError(f"'{node_id}' is already delivered ({existing['status']}); the owner must reject it before re-delivery")
    res = evaluate_node(root, contract, node_id, use_latch=False)
    if res["action"] != "DONE":
        raise ValueError(f"'{node_id}' is {res['action']} ({res['done_score']}/10 < {DONE_BAR}); gaps: {'; '.join(res['gaps_to_done'])}")
    head = (_git_out(root, "rev-parse", "HEAD") or "").strip() or None
    record = {
        "schema_version": SCHEMA_VERSION,
        "node_id": node_id,
        "level": node["level"],
        "title": node["title"],
        "what_done_means": node["what_done_means"],
        "owner": node["owner"],
        "reviewer": node["reviewer"],
        "delivered_by": by,
        "node_sha256": node_sha256(node),
        "delivered_at_sha": head,
        "done_bar": DONE_BAR,
        "done_score": res["done_score"],
        "progress_score": res["progress_score"],
        "criteria": [{"id": r["id"], "type": r["type"], "score": r["score"], "detail": r["detail"]} for r in res["criteria"]],
        "children": [
            {"node_id": c["node_id"], "action": c["action"], "done_score": c["done_score"], "delivery": (c.get("delivery") or {}).get("status")}
            for c in res["children"]
        ],
        "tracked_files": tracked_files(root, contract, node_id),
        "status": "awaiting_owner_review",
        "owner_review": None,
    }
    target = root / deliverable_relpath(node_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record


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


def list_deliveries(root: Path) -> list[dict[str, Any]]:
    folder = root / DELIVERABLE_DIR
    records = []
    for path in sorted(folder.glob("*.deliverable.json")) if folder.is_dir() else []:
        payload, err = _read_json(root, path.relative_to(root).as_posix())
        if err is None and isinstance(payload, dict):
            records.append(payload)
    return records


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


def add_task(
    root: Path,
    contract: dict[str, Any],
    *,
    parent: str,
    node_id: str,
    title: str,
    what_done_means: str,
    owner: str,
    reviewer: str,
    grade_paths: list[str],
    handoff_paths: list[str],
    artifact_paths: list[str],
    commands: list[str],
    weight: float = 1.0,
    by: str = "",
) -> dict[str, Any]:
    if by not in GRADER_ROLES:
        raise ValueError(f"add-task touches the grade setup: --by must be one of {sorted(GRADER_ROLES)}")
    nodes = contract["nodes"]
    if parent not in nodes:
        raise ValueError(f"Unknown parent node '{parent}'")
    if node_id in nodes:
        raise ValueError(f"Done node '{node_id}' already exists")
    parent_level = nodes[parent]["level"]
    level = "task" if LEVEL_RANK[parent_level] >= LEVEL_RANK["card"] else ("card" if parent_level == "milestone" else "milestone")
    criteria: list[dict[str, Any]] = []
    if not grade_paths and not handoff_paths:
        grade_paths = [f"{EVIDENCE_PREFIX}tasks/{node_id}{GRADE_SUFFIX}"]
    for i, p in enumerate(grade_paths, 1):
        criteria.append({"id": f"grade-{i}", "type": "grade", "path": p, "describes": f"Grader-written grading_rubric report for {node_id}'s owner, scored against 10/10 anchors"})
    for i, p in enumerate(handoff_paths, 1):
        criteria.append({"id": f"handoff-{i}", "type": "handoff", "path": p, "describes": f"Default-FAIL handoff for {node_id} with all checks exit 0"})
    if artifact_paths:
        criteria.append({"id": "artifacts", "type": "artifact", "paths": artifact_paths, "describes": f"Deliverable files for {node_id} exist and are non-empty"})
    for i, cmd in enumerate(commands, 1):
        criteria.append({"id": f"command-{i}", "type": "command", "argv": cmd.split(), "describes": f"Deterministic oracle for {node_id}: {cmd}"})
    new_node: dict[str, Any] = {
        "level": level,
        "title": title,
        "what_done_means": what_done_means,
        "owner": owner,
        "reviewer": reviewer,
        "created_by": by,
        "criteria": criteria,
    }
    updated = json.loads(json.dumps(contract))
    updated["nodes"][node_id] = new_node
    updated["nodes"][parent]["criteria"].append({
        "id": f"node-{node_id}",
        "type": "node",
        "ref": node_id,
        "weight": weight,
        "describes": f"Subtask {node_id} meets its own What Done Means",
    })
    errors = validate_contract(root, updated)
    if errors:
        raise ValueError("; ".join(errors))
    return updated


def render_view(contract: dict[str, Any], view: str) -> str:
    nodes = contract["nodes"]
    root_node = nodes[contract["root"]]
    if view == "product":
        lines = [
            f"**Finished product:** {root_node['what_done_means']}",
            "",
            "| Node | What done means | Owner → reviewer |",
            "|---|---|---|",
        ]
        for ref in _child_refs(root_node):
            n = nodes[ref]
            lines.append(f"| `{ref}` | {n['what_done_means']} | `{n['owner']}` → `{n['reviewer']}` |")
        return "\n".join(lines) + "\n"
    if view == "cards":
        lines = ["| Card | Parent | What done means | Evidence |", "|---|---|---|---|"]
        parent_of = {ref: nid for nid, n in nodes.items() for ref in _child_refs(n)}
        for nid, n in nodes.items():
            if n["level"] != "card":
                continue
            ev = ", ".join(
                f"`{p}`" for c in n["criteria"] for p in _criterion_paths(c)
            ) or ", ".join(f"`{c['id']}`" for c in n["criteria"])
            lines.append(f"| `{nid}` | `{parent_of.get(nid, '')}` | {n['what_done_means']} | {ev} |")
        return "\n".join(lines) + "\n"
    raise ValueError(f"Unknown view '{view}'")


def sync_docs(root: Path, contract: dict[str, Any], *, write: bool) -> list[str]:
    drift: list[str] = []
    for rel, expected_view in DOC_VIEWS.items():
        path = root / rel
        if not path.is_file():
            drift.append(f"{rel}: missing")
            continue
        text = path.read_text(encoding="utf-8")
        matches = list(DOC_BLOCK_RE.finditer(text))
        if len(matches) != 1 or matches[0].group("view") != expected_view:
            drift.append(f"{rel}: needs exactly one '<!-- done-contract:begin view={expected_view} -->' block")
            continue
        m = matches[0]
        rendered = render_view(contract, expected_view)
        if m.group("body") != rendered:
            if write:
                text = text[: m.start("body")] + rendered + text[m.end("body"):]
                path.write_text(text, encoding="utf-8")
            else:
                drift.append(f"{rel}: done-contract block is stale (run: python scripts/done_contract.py sync-docs)")
    return drift


def check_done_headings(root: Path) -> list[str]:
    errors: list[str] = []
    for rel in DONE_HEADING_DOCS:
        path = root / rel
        if not path.is_file():
            continue
        h2 = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.startswith("## ")]
        if not h2 or h2[0].strip() != f"## {DONE_HEADING}":
            errors.append(f"{rel}: first '## ' section must be '## {DONE_HEADING}'")
    return errors


def check_workboard_cards(root: Path, contract: dict[str, Any]) -> list[str]:
    path = root / "studio/WORKBOARD.md"
    if not path.is_file():
        return []
    text = DOC_BLOCK_RE.sub("", path.read_text(encoding="utf-8"))
    errors = []
    for nid, n in contract["nodes"].items():
        if n.get("level") == "card" and not re.search(rf"(?<![A-Za-z0-9]){re.escape(nid)}(?![A-Za-z0-9])", text):
            errors.append(f"studio/WORKBOARD.md: card node '{nid}' has no workboard row")
    return errors


def check_grade_setup_writers(root: Path) -> list[str]:
    from scripts import studio_orchestrator as so

    errors = []
    for role_id, rec in sorted(so.load_studio_agents(root).items()):
        if rec.read_only or role_id == "production_orchestrator":
            continue
        for glob in rec.write_globs:
            for guarded in GRADE_SETUP_GLOBS:
                if so.globs_overlap(glob, guarded):
                    errors.append(f".gemini/agents/{role_id}.md: write_glob '{glob}' reaches grader-owned '{guarded}'")
    return errors


def check_deliveries(root: Path, contract: dict[str, Any]) -> list[str]:
    errors = []
    for record in list_deliveries(root):
        nid = record.get("node_id")
        if nid not in contract["nodes"]:
            errors.append(f"{DELIVERABLE_DIR}: deliverable for unknown node '{nid}'")
        elif record.get("status") not in DELIVERY_STATUSES:
            errors.append(f"{deliverable_relpath(nid)}: status must be one of {list(DELIVERY_STATUSES)}")
        elif record.get("status") in LATCHED_STATUSES:
            if record.get("delivered_by") not in GRADER_ROLES:
                errors.append(f"{deliverable_relpath(nid)}: delivered_by must be one of {sorted(GRADER_ROLES)}")
            if not gr._is_number(record.get("done_score")) or float(record["done_score"]) < DONE_BAR:
                errors.append(f"{deliverable_relpath(nid)}: latched deliverable must have done_score >= {DONE_BAR}")
    return errors


def check_committed_grades(root: Path, contract: dict[str, Any]) -> tuple[int, list[str]]:
    roles = _registered_roles(root)
    checked = 0
    errors: list[str] = []
    for nid, node in sorted(contract["nodes"].items()):
        for crit in node.get("criteria") or []:
            if not isinstance(crit, dict) or crit.get("type") != "grade":
                continue
            rel = crit.get("path")
            if not isinstance(rel, str):
                continue
            target = _resolve_in_root(root, rel)
            if target is None or not target.is_file():
                continue
            checked += 1
            score, _, detail = _score_grade(root, crit, node, roles)
            if score == 0.0 and (
                detail.startswith("grade report unreadable")
                or detail.startswith("grade report invalid")
                or detail.startswith("grade report rejected")
            ):
                errors.append(f"node '{nid}' ({rel}): {detail}")
    return checked, errors


def ci_check(root: Path, contract: dict[str, Any]) -> dict[str, Any]:
    errors = audit_repository(root)
    checked_grades = 0
    if not errors:
        checked_grades, grade_errors = check_committed_grades(root, contract)
        errors.extend(grade_errors)
    deliveries = list_deliveries(root)
    return {
        "schema_version": SCHEMA_VERSION,
        "valid": not errors,
        "node_count": len(contract.get("nodes") or {}),
        "checked_grades": checked_grades,
        "deliverables_total": len(deliveries),
        "deliverables_accepted": sum(1 for d in deliveries if d.get("status") == "owner_accepted"),
        "errors": errors,
    }


def audit_repository(root: Path) -> list[str]:
    path = root / CONTRACT_RELPATH
    if not path.is_file():
        return []
    try:
        contract = load_contract(root)
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{CONTRACT_RELPATH}: invalid JSON ({exc})"]
    errors = [f"{CONTRACT_RELPATH}: {e}" for e in validate_contract(root, contract)]
    if errors:
        return errors
    errors.extend(sync_docs(root, contract, write=False))
    errors.extend(check_done_headings(root))
    errors.extend(check_workboard_cards(root, contract))
    errors.extend(check_grade_setup_writers(root))
    errors.extend(check_deliveries(root, contract))
    return errors


def format_evaluation_markdown(res: dict[str, Any], depth: int = 0, max_depth: int = 99) -> str:
    if not res.get("valid", True):
        return "# Done Contract: REJECT\n\n" + "\n".join(f"- {e}" for e in res.get("errors", [])) + "\n"
    pad = "  " * depth
    lines = [
        f"{pad}- **`{res['node_id']}`** ({res['level']}) - {res['action']} | done `{res['done_score']}` / progress `{res['progress_score']}` "
        f"(DONE at >= `{res['done_bar']}`){' | latched: ' + res['delivery']['status'] if res.get('latched') else ''}"
        f"{' | `$deep-research`' if res['trigger_deep_research'] else ''}"
    ]
    if depth == 0:
        lines = [f"# Done Contract: {res['verdict']} ({res['action']})", "", f"> {res['what_done_means']}", ""] + lines
    for gap in res["gaps_to_done"] if depth < max_depth else []:
        if not gap.split(":", 1)[0].startswith("node-"):
            lines.append(f"{pad}  - gap: {gap}")
    if depth < max_depth:
        for child in res["children"]:
            lines.append(format_evaluation_markdown({**child, "valid": True}, depth + 1, max_depth).rstrip("\n"))
    return "\n".join(lines) + "\n"


def _prune(res: dict[str, Any], depth: int, max_depth: int) -> dict[str, Any]:
    out = dict(res)
    out["children"] = [] if depth >= max_depth else [_prune(c, depth + 1, max_depth) for c in res.get("children", [])]
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="done_contract.py",
        description="Recursive What-Done-Means contract: validate the done tree, grade any node deterministically, and mirror it into tasks and docs.",
    )
    parser.add_argument("--project-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--contract", type=Path, default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("validate", help="Validate the done tree schema, ownership, tree shape, docs sync, and headings.")

    p_eval = sub.add_parser("evaluate", help="Grade a node (default: product root) with the recursive done formula.")
    p_eval.add_argument("--node", default=None)
    p_eval.add_argument("--run-commands", action="store_true")
    p_eval.add_argument("--depth", type=int, default=99)
    p_eval.add_argument("--format", choices=("json", "markdown"), default="json")

    p_show = sub.add_parser("show", help="Print one node's What Done Means, criteria, and ancestry.")
    p_show.add_argument("--node", required=True)

    p_add = sub.add_parser("add-task", help="Add a child node that mirrors the done formula and link it into its parent.")
    p_add.add_argument("--parent", required=True)
    p_add.add_argument("--id", required=True)
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--what", required=True)
    p_add.add_argument("--owner", required=True)
    p_add.add_argument("--reviewer", required=True)
    p_add.add_argument("--grade", action="append", default=[])
    p_add.add_argument("--handoff", action="append", default=[])
    p_add.add_argument("--artifact", action="append", default=[])
    p_add.add_argument("--check", action="append", default=[])
    p_add.add_argument("--weight", type=float, default=1.0)
    p_add.add_argument("--by", required=True, choices=sorted(GRADER_ROLES))
    p_add.add_argument("--dry-run", action="store_true")

    p_appr = sub.add_parser("approve", help="Owner-only: sign the current product/milestone definition so the root can reach DONE.")
    p_appr.add_argument("--confirm-owner", action="store_true")

    p_del = sub.add_parser("deliver", help="Grader-only: latch a DONE node and write its deliverable report for owner review.")
    p_del.add_argument("--node", required=True)
    p_del.add_argument("--by", required=True, choices=sorted(GRADER_ROLES))
    p_del.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_rev = sub.add_parser("review", help="Owner-only: accept (ready for CI) or reject (reopen) a delivered node.")
    p_rev.add_argument("--node", required=True)
    decision = p_rev.add_mutually_exclusive_group(required=True)
    decision.add_argument("--accept", action="store_true")
    decision.add_argument("--reject", action="store_true")
    p_rev.add_argument("--note", default="")
    p_rev.add_argument("--confirm-owner", action="store_true")

    p_rep = sub.add_parser("report", help="Print deliverable reports (default: every one awaiting owner review).")
    p_rep.add_argument("--node", default=None)
    p_rep.add_argument("--format", choices=("json", "markdown"), default="markdown")

    p_sync = sub.add_parser("sync-docs", help="Regenerate done-contract blocks in PRODUCTION.md and studio/WORKBOARD.md.")
    p_sync.add_argument("--check", action="store_true")

    sub.add_parser("ci-check", help="CI gate: validate contract, docs sync, headings, grade-setup isolation, committed grades, and deliverables.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.project_root.resolve()
    try:
        contract = load_contract(root, args.contract)
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [f"Failed to read done contract: {exc}"]}, indent=2))
        return 1

    if args.command == "validate":
        errors = validate_contract(root, contract)
        if not errors and args.contract is None:
            errors = audit_repository(root)
        print(json.dumps({"schema_version": SCHEMA_VERSION, "valid": not errors, "node_count": len(contract.get("nodes") or {}), "errors": errors}, indent=2))
        return 0 if not errors else 1

    if args.command == "evaluate":
        try:
            res = evaluate_contract(root, contract, args.node, run_commands=bool(args.run_commands))
        except ValueError as exc:
            print(json.dumps({"valid": False, "errors": [str(exc)]}, indent=2))
            return 1
        if res.get("valid"):
            res = _prune(res, 0, args.depth)
        print(format_evaluation_markdown(res) if args.format == "markdown" else json.dumps(res, indent=2))
        return 0 if res.get("verdict") == "PASS" else 1

    if args.command == "show":
        node = (contract.get("nodes") or {}).get(args.node)
        if node is None:
            print(json.dumps({"valid": False, "errors": [f"Unknown done node '{args.node}'"]}, indent=2))
            return 1
        print(json.dumps({"node_id": args.node, **node, "ancestry": ancestry(contract, args.node)}, indent=2))
        return 0

    if args.command == "add-task":
        try:
            updated = add_task(
                root,
                contract,
                parent=args.parent,
                node_id=args.id,
                title=args.title,
                what_done_means=args.what,
                owner=args.owner,
                reviewer=args.reviewer,
                grade_paths=args.grade,
                handoff_paths=args.handoff,
                artifact_paths=args.artifact,
                commands=args.check,
                weight=args.weight,
                by=args.by,
            )
        except ValueError as exc:
            print(json.dumps({"valid": False, "errors": [str(exc)]}, indent=2))
            return 1
        if not args.dry_run:
            write_contract(root, updated, args.contract)
            if updated["nodes"][args.id]["level"] == "card" and args.contract is None:
                sync_docs(root, updated, write=True)
        print(json.dumps({"valid": True, "added": args.id, "node": updated["nodes"][args.id], "ancestry": ancestry(updated, args.id)}, indent=2))
        return 0

    if args.command == "approve":
        if not args.confirm_owner:
            print(json.dumps({"valid": False, "errors": ["approve is owner-only; pass --confirm-owner only on the owner's explicit instruction"]}, indent=2))
            return 1
        errors = validate_contract(root, contract)
        if errors:
            print(json.dumps({"valid": False, "errors": errors}, indent=2))
            return 1
        contract["owner_approval"] = {"definition_sha256": definition_sha256(contract), "approved_by": "owner"}
        write_contract(root, contract, args.contract)
        print(json.dumps({"valid": True, "owner_approval": contract["owner_approval"]}, indent=2))
        return 0

    if args.command == "deliver":
        try:
            record = deliver(root, contract, args.node, by=args.by)
        except ValueError as exc:
            print(json.dumps({"valid": False, "errors": [str(exc)]}, indent=2))
            return 1
        print(format_deliverable_markdown(record) if args.format == "markdown" else json.dumps(record, indent=2))
        return 0

    if args.command == "review":
        if not args.confirm_owner:
            print(json.dumps({"valid": False, "errors": ["review is owner-only; pass --confirm-owner only on the owner's explicit instruction"]}, indent=2))
            return 1
        try:
            record = owner_review(root, args.node, accept=bool(args.accept), note=args.note)
        except ValueError as exc:
            print(json.dumps({"valid": False, "errors": [str(exc)]}, indent=2))
            return 1
        print(json.dumps({"valid": True, "node_id": args.node, "status": record["status"], "owner_review": record["owner_review"]}, indent=2))
        return 0

    if args.command == "report":
        if args.node:
            record = load_delivery(root, args.node)
            if record is None:
                print(json.dumps({"valid": False, "errors": [f"No deliverable for '{args.node}'"]}, indent=2))
                return 1
            records = [record]
        else:
            records = [r for r in list_deliveries(root) if r.get("status") == "awaiting_owner_review"]
        if args.format == "json":
            print(json.dumps(records, indent=2))
        else:
            print("\n".join(format_deliverable_markdown(r) for r in records) if records else "No deliverables awaiting owner review.")
        return 0

    if args.command == "sync-docs":
        drift = sync_docs(root, contract, write=not args.check)
        print(json.dumps({"valid": not drift, "errors": drift}, indent=2))
        return 0 if not drift else 1

    if args.command == "ci-check":
        res = ci_check(root, contract)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
