#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

LEDGER_RELPATH = "studio/research_ledger.json"
VALID_STATUSES = frozenset({"RESEARCH_ONLY", "HOLD_PRE_REDESIGN", "EVALUATE_LOCALLY", "ADOPTED", "REJECTED"})
BLOCKED_ADOPT_BOUNDARIES = frozenset({
    "paper_only", "paper_only_nc", "paper_methodology_only", "cc_by_nc_nd",
    "non_commercial", "nc_blocked", "nc_dependency", "nc_optional_wrappers_pre_redesign",
    "geo_restricted", "review_required", "patent_blocked",
})
STRICT_EVAL_BLOCKED_BOUNDARIES = frozenset({
    "nc_blocked", "paper_only_nc", "review_required", "cc_by_nc_nd",
    "non_commercial", "nc_dependency", "geo_restricted", "patent_blocked",
})
MODEL_WEIGHT_CATEGORIES = frozenset({"3d_generation", "image_generation", "audio_generation", "video_generation", "model_weights"})
NC_TERMS_RE = re.compile(
    r"(?:\b(?:cc-by-nc|nc-nd|non-?commercial|paper-only|nvdiffrast|nvdiffrec|bria|rmbg|partfield|partuv|dinov3|suno|udio|f5-tts|fish\s+speech|mmaudio|geo-?restricted)\b|\.(?:pkl|pt|pth|ckpt)\b)",
    re.I,
)
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_UTC_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$")


def _parse_iso_date(raw: str) -> dt.date | None:
    if not ISO_DATE_RE.match(raw):
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        return None


def _parse_iso_utc_date(raw: str) -> dt.date | None:
    if not ISO_UTC_RE.match(raw):
        return None
    try:
        return dt.datetime.fromisoformat(raw).astimezone(dt.UTC).date()
    except (ValueError, OverflowError):
        return None


def _known_agent_roles(root: Path) -> set[str] | None:
    agents_dir = root / ".gemini" / "agents"
    if not agents_dir.is_dir():
        return None
    return {p.stem for p in agents_dir.glob("*.md")}


def _is_model_weight_entry(entry: dict[str, Any]) -> bool:
    if entry.get("has_model_weights") is True or entry.get("commercial_weights_available") is True:
        return True
    return str(entry.get("category") or "").strip().lower() in MODEL_WEIGHT_CATEGORIES


def _clearance(entry: dict[str, Any]) -> tuple[str, str, bool, bool]:
    raw_boundary, raw_terms = entry.get("license_boundary"), entry.get("spdx_or_terms")
    boundary = raw_boundary.strip().lower() if isinstance(raw_boundary, str) else ""
    terms = raw_terms.strip() if isinstance(raw_terms, str) else ""
    licensed = bool(boundary and terms and boundary not in BLOCKED_ADOPT_BOUNDARIES and not NC_TERMS_RE.search(terms))
    verified = entry.get("commercial_weights_available") is True and entry.get("safe_weight_format_verified") is True
    return boundary, terms, licensed, verified


def load_ledger(root: Path = REPO_ROOT) -> dict[str, Any]:
    path = root / LEDGER_RELPATH
    if not path.is_file():
        raise FileNotFoundError(f"Missing research ledger: {path}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("entries"), list):
        raise ValueError(f"{path}: research ledger must be a JSON object with an entries list")
    return doc


def _add_finding(findings: list[dict[str, Any]], sev: str, target: str, status: str, summary: str, action: str) -> None:
    findings.append({"severity": sev, "surface": "research", "target": target, "status": status, "summary": summary, "recommended_action": action})


def audit_research_ledger(root: Path = REPO_ROOT, *, today: dt.date | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    findings: list[dict[str, Any]] = []
    ledger_path = root / LEDGER_RELPATH
    if not ledger_path.is_file():
        msg = f"Missing required research ledger {LEDGER_RELPATH}"
        _add_finding(findings, "P0", LEDGER_RELPATH, "missing_ledger", msg, f"Create {LEDGER_RELPATH} seeded with verified research entries.")
        return {"schema_version": "1.0.0", "valid": False, "entries_audited": 0, "errors": [msg], "warnings": [], "findings": findings}
    try:
        doc = load_ledger(root)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        msg = f"{LEDGER_RELPATH}: invalid JSON/schema ({exc})"
        _add_finding(findings, "P0", LEDGER_RELPATH, "invalid_ledger", msg, f"Repair JSON schema in {LEDGER_RELPATH}.")
        return {"schema_version": "1.0.0", "valid": False, "entries_audited": 0, "errors": [msg], "warnings": [], "findings": findings}

    seen_ids: set[str] = set()
    status_counts: dict[str, int] = {}
    ref_date = today or dt.date.today()
    known_roles = _known_agent_roles(root)

    raw_rw = doc.get("research_window")
    start_date = end_date = None
    start_str = end_str = ""
    if not isinstance(raw_rw, dict):
        err = "research_window must be a JSON object with start_date and end_date"
        errors.append(err)
        _add_finding(findings, "P1", LEDGER_RELPATH, "invalid_research_window", err, "Provide a valid research_window object with ISO start_date and end_date.")
    else:
        start_str, end_str = str(raw_rw.get("start_date") or "").strip(), str(raw_rw.get("end_date") or "").strip()
        start_date = _parse_iso_date(start_str) if start_str else None
        end_date = _parse_iso_date(end_str) if end_str else None
        if not start_str or start_date is None:
            errors.append(f"research_window.start_date must be a valid ISO YYYY-MM-DD date (got '{start_str}')")
        if not end_str or end_date is None:
            errors.append(f"research_window.end_date must be a valid ISO YYYY-MM-DD date (got '{end_str}')")
        if start_date is not None and start_date > ref_date:
            err = f"research_window.start_date {start_str} is after audit date {ref_date.isoformat()}"
            errors.append(err)
            _add_finding(findings, "P1", LEDGER_RELPATH, "future_research_window", err, "Set research_window.start_date to on or before the audit date.")
        if start_date is not None and end_date is not None and start_date > end_date:
            err = f"research_window.start_date {start_str} is after end_date {end_str}"
            errors.append(err)
            _add_finding(findings, "P1", LEDGER_RELPATH, "invalid_research_window", err, "Ensure research_window.start_date <= research_window.end_date.")
        if end_date is not None and end_date > ref_date:
            err = f"research_window.end_date {end_str} is after audit date {ref_date.isoformat()}"
            errors.append(err)
            _add_finding(findings, "P1", LEDGER_RELPATH, "future_research_window", err, "Set research_window.end_date to on or before the audit date.")
        if "last_audited_utc" in raw_rw and raw_rw.get("last_audited_utc") is not None:
            aud_str = str(raw_rw.get("last_audited_utc") or "").strip()
            aud_date = _parse_iso_utc_date(aud_str)
            if aud_date is None:
                errors.append(f"research_window.last_audited_utc must be a valid ISO-8601 UTC timestamp (got '{aud_str}')")
            elif aud_date > ref_date:
                err = f"research_window.last_audited_utc {aud_str} is after audit date {ref_date.isoformat()}"
                errors.append(err)
                _add_finding(findings, "P1", LEDGER_RELPATH, "future_audit_timestamp", err, "Set research_window.last_audited_utc to on or before the audit date.")

    for idx, entry in enumerate(doc["entries"]):
        if not isinstance(entry, dict):
            errors.append(f"entries[{idx}]: must be an object")
            continue
        eid = str(entry.get("id") or "").strip()
        if not eid:
            errors.append(f"entries[{idx}]: missing id")
            continue
        if eid in seen_ids:
            errors.append(f"Duplicate research entry id '{eid}'")
        seen_ids.add(eid)

        status = str(entry.get("adoption_status") or "").strip()
        if status not in VALID_STATUSES:
            errors.append(f"{eid}: invalid adoption_status '{status}'")
        else:
            status_counts[status] = status_counts.get(status, 0) + 1

        pub_date = str(entry.get("published_date") or "").strip()
        pub_obj = _parse_iso_date(pub_date)
        rev_obj: dt.date | None = None
        if "reviewed_date" in entry and entry.get("reviewed_date") is not None:
            rev_str = str(entry.get("reviewed_date") or "").strip()
            rev_obj = _parse_iso_date(rev_str)
            if rev_obj is None:
                errors.append(f"{eid}: reviewed_date must be a valid ISO YYYY-MM-DD date (got '{rev_str}')")
            elif rev_obj > ref_date:
                errors.append(f"{eid}: reviewed_date {rev_str} is after audit date {ref_date.isoformat()}")
        if pub_obj is None:
            errors.append(f"{eid}: published_date must be a valid ISO YYYY-MM-DD date (got '{pub_date}')")
        else:
            if pub_obj > ref_date:
                err = f"{eid}: published_date {pub_date} is after audit date {ref_date.isoformat()}"
                errors.append(err)
                _add_finding(findings, "P1", eid, "future_published_date", err, f"Verify primary source publication date for '{eid}' against audit date.")
            if rev_obj is not None and rev_obj < pub_obj:
                errors.append(f"{eid}: reviewed_date {rev_obj.isoformat()} precedes published_date {pub_date}")
            win_obj = rev_obj or pub_obj
            win_str = win_obj.isoformat()
            if end_date is not None and win_obj > end_date:
                err = f"{eid}: window date {win_str} falls after research_window.end_date {end_str}"
                errors.append(err)
                _add_finding(findings, "P1", eid, "outside_research_window", err, f"Update research_window.end_date or verify date for '{eid}'.")
            if start_date is not None and win_obj < start_date:
                err = f"{eid}: window date {win_str} falls before research_window.start_date {start_str}"
                errors.append(err)
                _add_finding(findings, "P1", eid, "outside_research_window", err, f"Update research_window.start_date or verify date for '{eid}'.")
        if "expires_at" in entry and entry.get("expires_at") is not None:
            exp_str = str(entry.get("expires_at") or "").strip()
            exp_obj = _parse_iso_date(exp_str)
            if exp_obj is None:
                errors.append(f"{eid}: expires_at must be a valid ISO YYYY-MM-DD date (got '{exp_str}')")
            elif pub_obj is not None and exp_obj < pub_obj:
                errors.append(f"{eid}: expires_at {exp_str} must be >= published_date {pub_date}")

        url = str(entry.get("primary_url") or "").strip()
        if not url.startswith("https://"):
            errors.append(f"{eid}: primary_url must start with https:// (got '{url}')")

        if known_roles is not None:
            for rfield in ("owning_roles", "review_roles"):
                if rfield not in entry:
                    continue
                rlist = entry.get(rfield)
                if not isinstance(rlist, list) or not rlist or not all(isinstance(r, str) and r.strip() for r in rlist):
                    errors.append(f"{eid}: {rfield} must be a non-empty list of role names")
                else:
                    for role in rlist:
                        if role.strip() not in known_roles:
                            errors.append(f"{eid}: unknown role '{role}' in {rfield}")

        boundary, terms, licensed, verified = _clearance(entry)
        if status == "ADOPTED":
            if not licensed:
                err = f"{eid}: cannot mark ADOPTED under restricted/NC/paper-only license boundary ({boundary}; {terms})"
                errors.append(err)
                _add_finding(findings, "P0", eid, "illegal_adoption", err, f"Revert '{eid}' adoption_status to RESEARCH_ONLY or REJECTED until cleared.")
            elif not verified:
                err = f"{eid}: ADOPTED requires commercial_weights_available=true and safe_weight_format_verified=true"
                errors.append(err)
                _add_finding(findings, "P0", eid, "unverified_adoption", err, f"Verify commercial weights and .safetensors/GGUF safety for '{eid}'.")
        elif status == "EVALUATE_LOCALLY":
            if not boundary or boundary in STRICT_EVAL_BLOCKED_BOUNDARIES or NC_TERMS_RE.search(terms):
                err = f"{eid}: cannot mark EVALUATE_LOCALLY under blocked/review-required license boundary ({boundary}; {terms})"
                errors.append(err)
                _add_finding(findings, "P0", eid, "illegal_local_eval", err, f"Keep '{eid}' as RESEARCH_ONLY or REJECTED until license boundary clears.")
            elif _is_model_weight_entry(entry) and entry.get("safe_weight_format_verified") is not True:
                err = f"{eid}: EVALUATE_LOCALLY on model weights requires safe_weight_format_verified=true (zero-pickle gate)"
                errors.append(err)
                _add_finding(findings, "P0", eid, "unsafe_weight_local_eval", err, f"Verify zero-pickle .safetensors/.gguf/.npz(allow_pickle=False) weights for '{eid}'.")
        elif status == "HOLD_PRE_REDESIGN":
            _add_finding(findings, "P3", eid, "hold_pre_redesign", f"{eid}: held pending upstream redesign ({entry.get('title', '')})", str(entry.get("studio_action") or "Keep quarantined until post-redesign release."))

    if end_date is not None and (age_days := (ref_date - end_date).days) > 45:
        warn = f"Research window end_date {end_str} is {age_days} days old (>45d); schedule a rolling research refresh."
        warnings.append(warn)
        _add_finding(findings, "P2", LEDGER_RELPATH, "research_window_stale", warn, "Run gamedev-research-intelligence refresh and update studio/research_ledger.json.")

    return {
        "schema_version": "1.0.0", "valid": len(errors) == 0, "entries_audited": len(doc["entries"]),
        "status_counts": status_counts, "errors": errors, "warnings": warnings, "findings": findings,
    }


def check_adoption(root: Path, entry_id: str) -> dict[str, Any]:
    doc = load_ledger(root)
    for entry in doc["entries"]:
        if entry.get("id") == entry_id:
            status = str(entry.get("adoption_status") or "").strip()
            boundary, terms, licensed, verified = _clearance(entry)
            return {
                "schema_version": "1.0.0", "found": True, "id": entry_id, "adoption_status": status,
                "allowed_for_production": status == "ADOPTED" and licensed and verified,
                "license_boundary": boundary, "spdx_or_terms": terms, "studio_action": entry.get("studio_action", ""),
            }
    return {"schema_version": "1.0.0", "found": False, "id": entry_id, "allowed_for_production": False}


def format_list_markdown(entries: list[dict[str, Any]]) -> str:
    lines = ["# Studio Research Intelligence Ledger", "", "| ID | Date | Category | Status | License Boundary | Primary Source |", "|---|---|---|---|---|---|"]
    lines.extend(f"| `{e['id']}` | {e['published_date']} | `{e['category']}` | `{e['adoption_status']}` | `{e['license_boundary']}` | {e['primary_url']} |" for e in entries)
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="research_tracker.py", description="Audit and query the studio rolling AI game-development research ledger and adoption gates.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_audit = sub.add_parser("audit", help="Validate studio/research_ledger.json schema, provenance, and NC/paper-only adoption blocks")
    p_audit.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_audit.add_argument("--today", default=None)
    p_audit.add_argument("--format", choices=("json", "markdown"), default="json")
    p_list = sub.add_parser("list", help="List tracked AI game-development research entries")
    p_list.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_list.add_argument("--status", default=None)
    p_list.add_argument("--category", default=None)
    p_list.add_argument("--format", choices=("json", "markdown"), default="markdown")
    p_check = sub.add_parser("check-adoption", help="Check whether a research item is cleared for production adoption")
    p_check.add_argument("--project-root", type=Path, default=REPO_ROOT)
    p_check.add_argument("--id", required=True)
    p_check.add_argument("--format", choices=("json", "markdown"), default="json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.project_root.resolve()
    if args.command == "audit":
        ref_date = None
        if args.today:
            ref_date = _parse_iso_date(str(args.today).strip())
            if ref_date is None:
                print(json.dumps({"valid": False, "errors": [f"Invalid --today ISO date '{args.today}'"]}, indent=2, ensure_ascii=False))
                return 1
        res = audit_research_ledger(root, today=ref_date)
        if args.format == "markdown":
            lines = [f"# Research Ledger Audit ({'PASS' if res['valid'] else 'FAIL'})", "", f"- Entries audited: `{res['entries_audited']}`"]
            lines.extend(f"- Error: {err}" for err in res["errors"])
            lines.extend(f"- Warning: {warn}" for warn in res["warnings"])
            print("\n".join(lines))
        else:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["valid"] else 1
    if args.command == "list":
        entries = load_ledger(root)["entries"]
        if args.status:
            entries = [e for e in entries if e.get("adoption_status") == args.status]
        if args.category:
            entries = [e for e in entries if e.get("category") == args.category]
        print(format_list_markdown(entries) if args.format == "markdown" else json.dumps({"count": len(entries), "entries": entries}, indent=2, ensure_ascii=False))
        return 0
    res = check_adoption(root, args.id)
    if args.format == "markdown":
        print(f"# Adoption Check: `{args.id}`\n\n- Allowed: `{res['allowed_for_production']}`\n- Status: `{res.get('adoption_status', 'NOT_FOUND')}`")
    else:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["found"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
