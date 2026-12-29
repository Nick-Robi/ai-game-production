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
    "paper_only",
    "paper_only_nc",
    "paper_methodology_only",
    "cc_by_nc_nd",
    "non_commercial",
    "nc_dependency",
    "nc_optional_wrappers_pre_redesign",
    "geo_restricted",
})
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


def load_ledger(root: Path = REPO_ROOT) -> dict[str, Any]:
    path = root / LEDGER_RELPATH
    if not path.is_file():
        raise FileNotFoundError(f"Missing research ledger: {path}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("entries"), list):
        raise ValueError(f"{path}: research ledger must be a JSON object with an entries list")
    return doc


def audit_research_ledger(root: Path = REPO_ROOT, *, today: dt.date | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    findings: list[dict[str, Any]] = []
    ledger_path = root / LEDGER_RELPATH
    if not ledger_path.is_file():
        msg = f"Missing required research ledger {LEDGER_RELPATH}"
        return {
            "schema_version": "1.0.0",
            "valid": False,
            "entries_audited": 0,
            "errors": [msg],
            "warnings": [],
            "findings": [{
                "severity": "P0",
                "surface": "research",
                "target": LEDGER_RELPATH,
                "status": "missing_ledger",
                "summary": msg,
                "recommended_action": f"Create {LEDGER_RELPATH} seeded with verified research entries.",
            }],
        }

    try:
        doc = load_ledger(root)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        msg = f"{LEDGER_RELPATH}: invalid JSON/schema ({exc})"
        return {
            "schema_version": "1.0.0",
            "valid": False,
            "entries_audited": 0,
            "errors": [msg],
            "warnings": [],
            "findings": [{
                "severity": "P0",
                "surface": "research",
                "target": LEDGER_RELPATH,
                "status": "invalid_ledger",
                "summary": msg,
                "recommended_action": f"Repair JSON schema in {LEDGER_RELPATH}.",
            }],
        }

    seen_ids: set[str] = set()
    status_counts: dict[str, int] = {}
    ref_date = today or dt.date.today()

    raw_rw = doc.get("research_window")
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    start_str = ""
    end_str = ""
    if not isinstance(raw_rw, dict):
        err = "research_window must be a JSON object with start_date and end_date"
        errors.append(err)
        findings.append({
            "severity": "P1", "surface": "research", "target": LEDGER_RELPATH,
            "status": "invalid_research_window", "summary": err,
            "recommended_action": "Provide a valid research_window object with ISO start_date and end_date.",
        })
    else:
        start_str = str(raw_rw.get("start_date") or "").strip()
        end_str = str(raw_rw.get("end_date") or "").strip()
        start_date = _parse_iso_date(start_str) if start_str else None
        end_date = _parse_iso_date(end_str) if end_str else None
        if not start_str or start_date is None:
            errors.append(f"research_window.start_date must be a valid ISO YYYY-MM-DD date (got '{start_str}')")
        if not end_str or end_date is None:
            errors.append(f"research_window.end_date must be a valid ISO YYYY-MM-DD date (got '{end_str}')")
        if start_date is not None and start_date > ref_date:
            err = f"research_window.start_date {start_str} is after audit date {ref_date.isoformat()}"
            errors.append(err)
            findings.append({
                "severity": "P1", "surface": "research", "target": LEDGER_RELPATH,
                "status": "future_research_window", "summary": err,
                "recommended_action": "Set research_window.start_date to on or before the audit date.",
            })
        if start_date is not None and end_date is not None and start_date > end_date:
            err = f"research_window.start_date {start_str} is after end_date {end_str}"
            errors.append(err)
            findings.append({
                "severity": "P1", "surface": "research", "target": LEDGER_RELPATH,
                "status": "invalid_research_window", "summary": err,
                "recommended_action": "Ensure research_window.start_date <= research_window.end_date.",
            })
        if end_date is not None and end_date > ref_date:
            err = f"research_window.end_date {end_str} is after audit date {ref_date.isoformat()}"
            errors.append(err)
            findings.append({
                "severity": "P1", "surface": "research", "target": LEDGER_RELPATH,
                "status": "future_research_window", "summary": err,
                "recommended_action": "Set research_window.end_date to on or before the audit date.",
            })
        if "last_audited_utc" in raw_rw and raw_rw.get("last_audited_utc") is not None:
            aud_str = str(raw_rw.get("last_audited_utc") or "").strip()
            aud_date = _parse_iso_utc_date(aud_str)
            if aud_date is None:
                errors.append(f"research_window.last_audited_utc must be a valid ISO-8601 UTC timestamp (got '{aud_str}')")
            elif aud_date > ref_date:
                err = f"research_window.last_audited_utc {aud_str} is after audit date {ref_date.isoformat()}"
                errors.append(err)
                findings.append({
                    "severity": "P1", "surface": "research", "target": LEDGER_RELPATH,
                    "status": "future_audit_timestamp", "summary": err,
                    "recommended_action": "Set research_window.last_audited_utc to on or before the audit date.",
                })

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
        if pub_obj is None:
            errors.append(f"{eid}: published_date must be a valid ISO YYYY-MM-DD date (got '{pub_date}')")
        else:
            if pub_obj > ref_date:
                err = f"{eid}: published_date {pub_date} is after audit date {ref_date.isoformat()}"
                errors.append(err)
                findings.append({
                    "severity": "P1", "surface": "research", "target": eid,
                    "status": "future_published_date", "summary": err,
                    "recommended_action": f"Verify primary source publication date for '{eid}' against audit date.",
                })
            if end_date is not None and pub_obj > end_date:
                err = f"{eid}: published_date {pub_date} falls after research_window.end_date {end_str}"
                errors.append(err)
                findings.append({
                    "severity": "P1", "surface": "research", "target": eid,
                    "status": "outside_research_window", "summary": err,
                    "recommended_action": f"Update research_window.end_date or verify published_date for '{eid}'.",
                })
            if start_date is not None and pub_obj < start_date:
                err = f"{eid}: published_date {pub_date} falls before research_window.start_date {start_str}"
                errors.append(err)
                findings.append({
                    "severity": "P1", "surface": "research", "target": eid,
                    "status": "outside_research_window", "summary": err,
                    "recommended_action": f"Update research_window.start_date or verify published_date for '{eid}'.",
                })
        url = str(entry.get("primary_url") or "").strip()
        if not url.startswith("https://"):
            errors.append(f"{eid}: primary_url must start with https:// (got '{url}')")

        if status == "ADOPTED":
            boundary, terms, licensed, verified = _clearance(entry)
            if not licensed:
                err = f"{eid}: cannot mark ADOPTED under restricted/NC/paper-only license boundary ({boundary}; {terms})"
                errors.append(err)
                findings.append({
                    "severity": "P0",
                    "surface": "research",
                    "target": eid,
                    "status": "illegal_adoption",
                    "summary": err,
                    "recommended_action": f"Revert '{eid}' adoption_status to RESEARCH_ONLY or HOLD_PRE_REDESIGN until commercial weights clear policy_analyst.",
                })
            elif not verified:
                err = f"{eid}: ADOPTED requires commercial_weights_available=true and safe_weight_format_verified=true"
                errors.append(err)
                findings.append({
                    "severity": "P0",
                    "surface": "research",
                    "target": eid,
                    "status": "unverified_adoption",
                    "summary": err,
                    "recommended_action": f"Verify commercial weights and .safetensors/GGUF safety for '{eid}' before marking ADOPTED.",
                })

        if status == "HOLD_PRE_REDESIGN":
            findings.append({
                "severity": "P3",
                "surface": "research",
                "target": eid,
                "status": "hold_pre_redesign",
                "summary": f"{eid}: held pending upstream redesign ({entry.get('title', '')})",
                "recommended_action": str(entry.get("studio_action") or "Keep quarantined until post-redesign release."),
            })

    if end_date is not None:
        age_days = (ref_date - end_date).days
        if age_days > 45:
            warn = f"Research window end_date {end_str} is {age_days} days old (>45d); schedule a rolling research refresh."
            warnings.append(warn)
            findings.append({
                "severity": "P2",
                "surface": "research",
                "target": LEDGER_RELPATH,
                "status": "research_window_stale",
                "summary": warn,
                "recommended_action": "Run gamedev-research-intelligence refresh and update studio/research_ledger.json.",
            })

    return {
        "schema_version": "1.0.0",
        "valid": len(errors) == 0,
        "entries_audited": len(doc["entries"]),
        "status_counts": status_counts,
        "errors": errors,
        "warnings": warnings,
        "findings": findings,
    }


def _clearance(entry: dict[str, Any]) -> tuple[str, str, bool, bool]:
    raw_boundary, raw_terms = entry.get("license_boundary"), entry.get("spdx_or_terms")
    boundary = raw_boundary.strip().lower() if isinstance(raw_boundary, str) else ""
    terms = raw_terms.strip() if isinstance(raw_terms, str) else ""
    licensed = bool(boundary and terms and boundary not in BLOCKED_ADOPT_BOUNDARIES and not NC_TERMS_RE.search(terms))
    verified = entry.get("commercial_weights_available") is True and entry.get("safe_weight_format_verified") is True
    return boundary, terms, licensed, verified


def check_adoption(root: Path, entry_id: str) -> dict[str, Any]:
    doc = load_ledger(root)
    for entry in doc["entries"]:
        if entry.get("id") == entry_id:
            status = str(entry.get("adoption_status") or "").strip()
            boundary, terms, licensed, verified = _clearance(entry)
            allowed = status == "ADOPTED" and licensed and verified
            return {
                "schema_version": "1.0.0",
                "found": True,
                "id": entry_id,
                "adoption_status": status,
                "allowed_for_production": allowed,
                "license_boundary": boundary,
                "spdx_or_terms": terms,
                "studio_action": entry.get("studio_action", ""),
            }
    return {"schema_version": "1.0.0", "found": False, "id": entry_id, "allowed_for_production": False}


def format_list_markdown(entries: list[dict[str, Any]]) -> str:
    lines = [
        "# Studio Research Intelligence Ledger",
        "",
        "| ID | Date | Category | Status | License Boundary | Primary Source |",
        "|---|---|---|---|---|---|",
    ]
    for e in entries:
        lines.append(
            f"| `{e['id']}` | {e['published_date']} | `{e['category']}` | `{e['adoption_status']}` | `{e['license_boundary']}` | {e['primary_url']} |"
        )
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="research_tracker.py",
        description="Audit and query the studio rolling AI game-development research ledger and adoption gates.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Validate studio/research_ledger.json schema, provenance, and NC/paper-only adoption blocks")
    p_audit.add_argument("--project-root", type=Path, default=REPO_ROOT, help="Repository root directory")
    p_audit.add_argument("--today", default=None, help="Override reference ISO date YYYY-MM-DD")
    p_audit.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")

    p_list = sub.add_parser("list", help="List tracked AI game-development research entries")
    p_list.add_argument("--project-root", type=Path, default=REPO_ROOT, help="Repository root directory")
    p_list.add_argument("--status", default=None, help="Filter by adoption_status")
    p_list.add_argument("--category", default=None, help="Filter by category")
    p_list.add_argument("--format", choices=("json", "markdown"), default="markdown", help="Output format")

    p_check = sub.add_parser("check-adoption", help="Check whether a research item is cleared for production adoption")
    p_check.add_argument("--project-root", type=Path, default=REPO_ROOT, help="Repository root directory")
    p_check.add_argument("--id", required=True, help="Research ledger entry ID")
    p_check.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.project_root.resolve()
    if args.command == "audit":
        ref_date = None
        if args.today:
            ref_date = _parse_iso_date(str(args.today).strip())
            if ref_date is None:
                print(json.dumps({"valid": False, "errors": [f"Invalid --today ISO date '{args.today}'"]}, indent=2))
                return 1
        res = audit_research_ledger(root, today=ref_date)
        if args.format == "markdown":
            status = "PASS" if res["valid"] else "FAIL"
            lines = [f"# Research Ledger Audit ({status})", "", f"- Entries audited: `{res['entries_audited']}`"]
            for err in res["errors"]:
                lines.append(f"- Error: {err}")
            for warn in res["warnings"]:
                lines.append(f"- Warning: {warn}")
            print("\n".join(lines))
        else:
            print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1

    if args.command == "list":
        entries = load_ledger(root)["entries"]
        if args.status:
            entries = [e for e in entries if e.get("adoption_status") == args.status]
        if args.category:
            entries = [e for e in entries if e.get("category") == args.category]
        print(format_list_markdown(entries) if args.format == "markdown" else json.dumps({"count": len(entries), "entries": entries}, indent=2))
        return 0

    if args.command == "check-adoption":
        res = check_adoption(root, args.id)
        if args.format == "markdown":
            print(f"# Adoption Check: `{args.id}`\n\n- Allowed: `{res['allowed_for_production']}`\n- Status: `{res.get('adoption_status', 'NOT_FOUND')}`")
        else:
            print(json.dumps(res, indent=2))
        return 0 if res["found"] else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
