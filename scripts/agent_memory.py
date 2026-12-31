#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SCHEMA_VERSION = "1.0.0"
DEFAULT_BLIND_ISOLATED_ROLES: tuple[str, ...] = ("playtester_casual_newcomer",)
VALID_MEMORY_KINDS: frozenset[str] = frozenset({"action_receipt", "episodic_outcome", "semantic_fact"})
VALID_OUTCOMES: frozenset[str] = frozenset({"PASS", "FAIL", "HOLD"})
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
SCOPE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*(?:\.[a-z0-9][a-z0-9_-]*){1,5}$")
REQUIRED_FIELDS: frozenset[str] = frozenset({
    "entry_id", "memory_kind", "commit_sha", "build_id", "scope", "topic",
    "source_command", "evidence_sha256", "verified_outcome", "summary", "recorded_at", "expires_at",
})


def _parse_iso(ts: str) -> datetime:
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError("empty timestamp")
    normalized = ts.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).astimezone(timezone.utc)


def _now_dt(now: str | None) -> datetime:
    return _parse_iso(now) if now else datetime.now(timezone.utc)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".mem-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def load_store(store_path: Path) -> dict[str, Any]:
    path = Path(store_path)
    if not path.is_file():
        return {
            "schema_version": SCHEMA_VERSION,
            "blind_isolated_roles": list(DEFAULT_BLIND_ISOLATED_ROLES),
            "entries": [],
        }
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError(f"Invalid agent memory store: {path}")
    if "blind_isolated_roles" not in data:
        data["blind_isolated_roles"] = list(DEFAULT_BLIND_ISOLATED_ROLES)
    return data


def compute_evidence_sha256(raw: bytes | str) -> str:
    # WHY(platform): Windows CRLF and POSIX LF text artifacts must produce identical evidence digests.
    data = raw.replace("\r\n", "\n").encode("utf-8") if isinstance(raw, str) else raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def validate_entry(entry: dict[str, Any]) -> list[str]:
    if not isinstance(entry, dict):
        return ["entry_not_object"]
    errors: list[str] = []
    if (missing := sorted(REQUIRED_FIELDS - entry.keys())):
        errors.append(f"missing_fields:{','.join(missing)}")
    kind = str(entry.get("memory_kind") or "")
    if kind not in VALID_MEMORY_KINDS:
        errors.append(f"invalid_memory_kind:{kind}")
    if not COMMIT_SHA_RE.fullmatch(str(entry.get("commit_sha") or "").lower()):
        errors.append("invalid_commit_sha")
    if not isinstance(entry.get("build_id"), str) or not str(entry.get("build_id")).strip():
        errors.append("invalid_build_id")
    scope = str(entry.get("scope") or "")
    if not SCOPE_RE.fullmatch(scope):
        errors.append(f"invalid_scope:{scope}")
    for key in ("entry_id", "topic", "source_command", "summary"):
        val = entry.get(key)
        if not isinstance(val, str) or len(val.strip()) < 3:
            errors.append(f"invalid_{key}")
    if not SHA256_RE.fullmatch(str(entry.get("evidence_sha256") or "").lower()):
        errors.append("invalid_evidence_sha256")
    outcome = str(entry.get("verified_outcome") or "")
    if outcome not in VALID_OUTCOMES:
        errors.append(f"unverified_or_invalid_outcome:{outcome}")
    if entry.get("unverified_self_note") is True:
        errors.append("unverified_self_note_forbidden")
    rec_dt = exp_dt = None
    try:
        rec_dt = _parse_iso(str(entry.get("recorded_at") or ""))
    except ValueError:
        errors.append("invalid_recorded_at")
    try:
        exp_dt = _parse_iso(str(entry.get("expires_at") or ""))
    except ValueError:
        errors.append("invalid_expires_at")
    if rec_dt is not None and exp_dt is not None and exp_dt <= rec_dt:
        errors.append("expires_at_must_follow_recorded_at")
    if kind == "semantic_fact":
        gov, corr = entry.get("governing_files"), entry.get("corroborating_receipts")
        if not isinstance(gov, list) or not gov or not all(isinstance(g, str) and g.strip() for g in gov):
            errors.append("semantic_fact_missing_governing_files")
        if not isinstance(corr, list) or len({str(c).strip() for c in corr if isinstance(c, str) and c.strip()}) < 2:
            errors.append("semantic_fact_requires_two_corroborating_receipts")
    return errors


def _scope_matches(entry_scope: str, query_scope: str) -> bool:
    return entry_scope == query_scope or entry_scope.startswith(query_scope + ".")


def _blind_role_set(store: dict[str, Any]) -> set[str]:
    raw = store.get("blind_isolated_roles")
    roles = {str(r).strip().lower() for r in raw if isinstance(r, str) and r.strip()} if isinstance(raw, list) else set()
    return roles | set(DEFAULT_BLIND_ISOLATED_ROLES)


def record_entry(store_path: Path, entry: dict[str, Any], *, now: str | None = None) -> dict[str, Any]:
    if (errors := validate_entry(entry)):
        return {"recorded": False, "verdict": "FAIL", "errors": errors, "contradicted_ids": []}
    store = load_store(store_path)
    entries: list[dict[str, Any]] = store["entries"]
    if any(str(e.get("entry_id")) == str(entry["entry_id"]) for e in entries):
        return {"recorded": False, "verdict": "FAIL", "errors": [f"duplicate_entry_id:{entry['entry_id']}"], "contradicted_ids": []}
    now_iso = _now_dt(now).strftime("%Y-%m-%dT%H:%M:%SZ")
    contradicted: list[str] = []
    if entry["verified_outcome"] == "FAIL":
        for prev in entries:
            if (
                prev.get("status", "active") == "active"
                and prev.get("scope") == entry["scope"]
                and prev.get("topic") == entry["topic"]
                and prev.get("verified_outcome") == "PASS"
            ):
                prev["status"], prev["invalidated_at"], prev["invalidation_reason"] = (
                    "invalidated", now_iso, f"contradicted_by:{entry['entry_id']}",
                )
                contradicted.append(str(prev["entry_id"]))
    stored = {
        **entry,
        "commit_sha": str(entry["commit_sha"]).lower(),
        "evidence_sha256": str(entry["evidence_sha256"]).lower(),
        "status": "active",
    }
    entries.append(stored)
    _write_json_atomic(Path(store_path), store)
    return {"recorded": True, "verdict": "PASS", "entry_id": stored["entry_id"], "contradicted_ids": contradicted, "errors": []}


def query_entries(
    store_path: Path,
    *,
    scope: str | None = None,
    commit_sha: str | None = None,
    build_id: str | None = None,
    memory_kind: str | None = None,
    role: str | None = None,
    now: str | None = None,
    include_invalidated: bool = False,
) -> dict[str, Any]:
    store = load_store(store_path)
    excluded = {"invalidated": 0, "expired": 0, "stale_commit_sha": 0, "stale_build_id": 0, "scope_mismatch": 0}
    norm_role = role.strip().lower() if isinstance(role, str) and role.strip() else None
    if norm_role and norm_role in _blind_role_set(store):
        return {
            "schema_version": SCHEMA_VERSION,
            "isolated": True,
            "isolation_reason": f"Blind playtester isolation active for {norm_role}",
            "count": 0,
            "entries": [],
            "excluded": excluded,
        }
    now_dt = _now_dt(now)
    sha_target = commit_sha.lower() if commit_sha else None
    matched: list[dict[str, Any]] = []
    for entry in store["entries"]:
        if validate_entry(entry):
            excluded["invalidated"] += 1
            continue
        if scope and not _scope_matches(str(entry["scope"]), scope):
            excluded["scope_mismatch"] += 1
            continue
        if memory_kind and entry["memory_kind"] != memory_kind:
            continue
        if not include_invalidated and entry.get("status", "active") != "active":
            excluded["invalidated"] += 1
            continue
        if _parse_iso(entry["expires_at"]) <= now_dt:
            excluded["expired"] += 1
            continue
        if sha_target and str(entry["commit_sha"]).lower() != sha_target:
            excluded["stale_commit_sha"] += 1
            continue
        if build_id and str(entry["build_id"]) != build_id:
            excluded["stale_build_id"] += 1
            continue
        matched.append(entry)
    matched.sort(key=lambda e: (_parse_iso(e["recorded_at"]), str(e["entry_id"])), reverse=True)
    return {
        "schema_version": SCHEMA_VERSION,
        "isolated": False,
        "count": len(matched),
        "entries": matched,
        "excluded": excluded,
    }


def invalidate_entries(
    store_path: Path,
    *,
    scope: str | None = None,
    commit_sha: str | None = None,
    reason: str = "manual",
    prune_expired: bool = False,
    now: str | None = None,
) -> dict[str, Any]:
    store = load_store(store_path)
    now_dt = _now_dt(now)
    now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    sha_target = commit_sha.lower() if commit_sha else None
    invalidated_ids: list[str] = []
    pruned_ids: list[str] = []
    kept: list[dict[str, Any]] = []
    for entry in store["entries"]:
        try:
            is_expired = _parse_iso(str(entry.get("expires_at") or "")) <= now_dt
        except ValueError:
            is_expired = False
        if prune_expired and is_expired:
            pruned_ids.append(str(entry.get("entry_id")))
            continue
        scope_ok = scope is None or _scope_matches(str(entry.get("scope") or ""), scope)
        sha_ok = sha_target is None or str(entry.get("commit_sha") or "").lower() == sha_target
        if entry.get("status", "active") == "active" and (scope is not None or sha_target is not None) and scope_ok and sha_ok:
            entry["status"], entry["invalidated_at"], entry["invalidation_reason"] = "invalidated", now_iso, reason
            invalidated_ids.append(str(entry.get("entry_id")))
        kept.append(entry)
    store["entries"] = kept
    _write_json_atomic(Path(store_path), store)
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "PASS",
        "invalidated_count": len(invalidated_ids), "invalidated_ids": invalidated_ids,
        "pruned_count": len(pruned_ids), "pruned_ids": pruned_ids,
    }


def audit_store(
    store_path: Path,
    *,
    current_commit_sha: str | None = None,
    current_build_id: str | None = None,
    now: str | None = None,
) -> dict[str, Any]:
    store = load_store(store_path)
    now_dt = _now_dt(now)
    sha_target = current_commit_sha.lower() if current_commit_sha else None
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    active_n = expired_n = stale_sha_n = poisoned_n = 0
    for idx, entry in enumerate(store["entries"]):
        eid = str(entry.get("entry_id") or f"idx_{idx}") if isinstance(entry, dict) else f"idx_{idx}"
        if eid in seen_ids:
            errors.append(f"duplicate_entry_id:{eid}")
        seen_ids.add(eid)
        if (errs := validate_entry(entry)):
            poisoned_n += 1
            errors.append(f"poisoned_entry:{eid}:{';'.join(errs)}")
            continue
        if entry.get("status", "active") != "active":
            continue
        if _parse_iso(entry["expires_at"]) <= now_dt:
            expired_n += 1
            warnings.append(f"expired_active_entry:{eid}")
        elif sha_target and str(entry["commit_sha"]).lower() != sha_target:
            stale_sha_n += 1
            warnings.append(f"stale_commit_sha:{eid}:{entry['commit_sha']}")
        elif current_build_id and str(entry["build_id"]) != current_build_id:
            stale_sha_n += 1
            warnings.append(f"stale_build_id:{eid}:{entry['build_id']}")
        else:
            active_n += 1
    valid = not errors
    return {
        "schema_version": SCHEMA_VERSION, "valid": valid, "verdict": "PASS" if valid else "FAIL",
        "total_entries": len(store["entries"]), "active_entries": active_n, "expired_entries": expired_n,
        "stale_sha_entries": stale_sha_n, "poisoned_entries": poisoned_n, "errors": errors, "warnings": warnings,
    }


def _format_markdown(command: str, payload: dict[str, Any]) -> str:
    if command == "query":
        if payload.get("isolated"):
            return f"# Agent Memory Query (isolated)\n- {payload.get('isolation_reason', 'Blind role isolated')}"
        lines = [f"# Agent Memory Query ({payload['count']} entries)"]
        lines.extend(f"- `{i['entry_id']}` [{i['verified_outcome']}] `{i['scope']}` @ `{i['commit_sha']}`: {i['summary']}" for i in payload["entries"])
        return "\n".join(lines)
    lines = [f"# Agent Memory `{command}`: {payload.get('verdict', 'PASS')}"]
    lines.extend(f"- ERROR: `{e}`" for e in (payload.get("errors") or []))
    lines.extend(f"- WARN: `{w}`" for w in (payload.get("warnings") or []))
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent_memory.py",
        description="Evidence-backed episodic and semantic agent memory store with SHA invalidation, TTL expiry, and blind-role isolation.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p1 = sub.add_parser("record", help="Record an evidence-backed action receipt, episodic outcome, or corroborated semantic fact.")
    p1.add_argument("--store", type=Path, required=True)
    p1.add_argument("--entry", type=Path, required=True)
    p1.add_argument("--now", default=None)
    p1.add_argument("--format", choices=("json", "markdown"), default="json")

    p2 = sub.add_parser("query", help="Query active, non-expired, commit-scoped agent memory entries.")
    p2.add_argument("--store", type=Path, required=True)
    p2.add_argument("--scope", default=None)
    p2.add_argument("--commit-sha", default=None)
    p2.add_argument("--build-id", default=None)
    p2.add_argument("--memory-kind", choices=sorted(VALID_MEMORY_KINDS), default=None)
    p2.add_argument("--role", default=None)
    p2.add_argument("--now", default=None)
    p2.add_argument("--include-invalidated", action="store_true")
    p2.add_argument("--format", choices=("json", "markdown"), default="json")

    p3 = sub.add_parser("invalidate", help="Invalidate matching active memory entries or prune expired TTL rows.")
    p3.add_argument("--store", type=Path, required=True)
    p3.add_argument("--scope", default=None)
    p3.add_argument("--commit-sha", default=None)
    p3.add_argument("--reason", default="manual")
    p3.add_argument("--prune-expired", action="store_true")
    p3.add_argument("--now", default=None)
    p3.add_argument("--format", choices=("json", "markdown"), default="json")

    p4 = sub.add_parser("audit", help="Audit an agent memory store for poisoned records, invalid digests, and stale entries.")
    p4.add_argument("--store", type=Path, required=True)
    p4.add_argument("--commit-sha", default=None)
    p4.add_argument("--build-id", default=None)
    p4.add_argument("--now", default=None)
    p4.add_argument("--format", choices=("json", "markdown"), default="json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "record":
        res = record_entry(args.store, json.loads(args.entry.read_text(encoding="utf-8")), now=args.now)
        ok = bool(res["recorded"])
    elif args.command == "query":
        res = query_entries(
            args.store, scope=args.scope, commit_sha=args.commit_sha, build_id=args.build_id,
            memory_kind=args.memory_kind, role=args.role, now=args.now, include_invalidated=args.include_invalidated,
        )
        ok = True
    elif args.command == "invalidate":
        res = invalidate_entries(
            args.store, scope=args.scope, commit_sha=args.commit_sha, reason=args.reason,
            prune_expired=args.prune_expired, now=args.now,
        )
        ok = True
    else:
        res = audit_store(args.store, current_commit_sha=args.commit_sha, current_build_id=args.build_id, now=args.now)
        ok = bool(res["valid"])
    print(_format_markdown(args.command, res) if args.format == "markdown" else json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
