#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = Path("studio/postmortems/catalog.json")
SCHEMA_VERSION = "1.0.0"
DEFAULT_BLIND_ISOLATED_ROLES: tuple[str, ...] = ("playtester_casual_newcomer",)
VALID_ORIGIN_CATEGORIES: frozenset[str] = frozenset({"industry_verified", "studio_empirical"})
VALID_CLASSIFICATIONS: frozenset[str] = frozenset({
    "verified_system_defect",
    "verified_design_economy_defect",
    "verified_infrastructure_defect",
    "commercial_outcome_only",
})
REQUIRED_STARTER_IDS: frozenset[str] = frozenset({
    "factorio-gui-autosave-crash",
    "diablo-iii-ah-reward-displacement",
    "diablo-ii-resurrected-reconnect-outage",
    "concord-commercial-withdrawal",
})
REQUIRED_ENTRY_FIELDS: frozenset[str] = frozenset({
    "id", "title", "studio", "year", "cause_classification", "primary_sources",
    "epistemic_boundary", "symptoms", "failure_classes", "studio_roles",
    "design_gate_questions", "regression_templates",
})
REQUIRED_TEMPLATE_FIELDS: frozenset[str] = frozenset({
    "template_id", "target_oracle", "fault_injection_probe", "assertion",
})
PERSONAL_PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]+Users[\\/]+|/Users/|/home/)", re.I)


def load_catalog(path: Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError(f"Invalid postmortem catalog: {path}")
    return data


def _known_roles(repo_root: Path | None) -> set[str] | None:
    root = repo_root or REPO_ROOT
    agents_dir = root / ".gemini" / "agents"
    if not agents_dir.is_dir():
        return None
    return {p.stem for p in agents_dir.glob("*.md")}


def _blind_roles(catalog: dict[str, Any]) -> set[str]:
    raw = catalog.get("blind_isolated_roles")
    roles = {str(r).strip().lower() for r in raw if isinstance(r, str) and r.strip()} if isinstance(raw, list) else set()
    return roles | set(DEFAULT_BLIND_ISOLATED_ROLES)


def _is_blind_caller(catalog: dict[str, Any], caller_role: str) -> bool:
    norm = caller_role.strip().lower()
    return bool(norm and norm in _blind_roles(catalog))


def _check_linked_paths(
    entry: dict[str, Any], eid: str, origin: str, repo_root: Path | None, errors: list[str],
) -> None:
    linked = entry.get("linked_test_paths")
    if origin == "studio_empirical" and (not isinstance(linked, list) or not linked):
        errors.append(f"missing_linked_test_paths:{eid}")
        return
    if linked is None:
        return
    if not isinstance(linked, list) or not all(isinstance(p, str) and p.strip() for p in linked):
        errors.append(f"invalid_linked_test_paths:{eid}")
        return
    root = repo_root or REPO_ROOT
    for rel in linked:
        norm_rel = rel.replace("\\", "/").strip()
        if norm_rel.startswith("/") or ".." in Path(norm_rel).parts:
            errors.append(f"unsafe_linked_test_path:{eid}:{rel}")
        elif not (root / norm_rel).exists():
            errors.append(f"missing_linked_test_file:{eid}:{norm_rel}")


def audit_catalog(catalog: dict[str, Any], *, repo_root: Path | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(catalog.get("schema_version"), str) or not catalog["schema_version"].strip():
        errors.append("missing_schema_version")
    blind_raw = catalog.get("blind_isolated_roles")
    if not isinstance(blind_raw, list) or "playtester_casual_newcomer" not in blind_raw:
        errors.append("missing_blind_isolated_roles:playtester_casual_newcomer")
    entries = catalog.get("entries")
    if not isinstance(entries, list) or not entries:
        return {
            "schema_version": SCHEMA_VERSION, "valid": False, "verdict": "FAIL",
            "entry_count": 0, "errors": ["empty_catalog"], "warnings": [],
        }
    known_roles = _known_roles(repo_root)
    seen_ids: set[str] = set()
    seen_templates: set[str] = set()
    category_counts: dict[str, int] = {"industry_verified": 0, "studio_empirical": 0}
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"invalid_entry:{idx}")
            continue
        eid = str(entry.get("id") or "")
        if not eid:
            errors.append(f"missing_id:{idx}")
            continue
        if eid in seen_ids:
            errors.append(f"duplicate_id:{eid}")
        seen_ids.add(eid)
        if PERSONAL_PATH_RE.search(json.dumps(entry, ensure_ascii=False)):
            errors.append(f"personal_path_leak:{eid}")
        if (missing := sorted(REQUIRED_ENTRY_FIELDS - entry.keys())):
            errors.append(f"missing_fields:{eid}:{','.join(missing)}")
        origin = str(entry.get("origin_category") or "industry_verified").strip()
        if origin not in VALID_ORIGIN_CATEGORIES:
            errors.append(f"invalid_origin_category:{eid}:{origin}")
        else:
            category_counts[origin] += 1
        cls = str(entry.get("cause_classification") or "")
        if cls not in VALID_CLASSIFICATIONS:
            errors.append(f"invalid_cause_classification:{eid}:{cls}")
        sources = entry.get("primary_sources")
        source_types: set[str] = set()
        if not isinstance(sources, list) or not sources:
            errors.append(f"missing_primary_sources:{eid}")
        else:
            for src in sources:
                if not isinstance(src, dict) or not str(src.get("label") or "").strip():
                    errors.append(f"invalid_primary_source:{eid}")
                    continue
                stype = str(src.get("source_type") or "")
                url = str(src.get("url") or "").strip()
                artifact = str(src.get("artifact") or "").strip()
                if origin == "industry_verified" and not url.startswith("https://"):
                    errors.append(f"invalid_primary_source:{eid}")
                elif origin == "studio_empirical" and not (url.startswith("https://") or artifact):
                    errors.append(f"invalid_primary_source:{eid}")
                else:
                    source_types.add(stype)
        if eid == "concord-commercial-withdrawal" and cls != "commercial_outcome_only":
            errors.append(f"epistemic_boundary_violation:{eid}:must_be_commercial_outcome_only")
        if origin == "industry_verified" and source_types and "official_developer_postmortem" not in source_types and cls != "commercial_outcome_only":
            errors.append(f"epistemic_boundary_violation:{eid}:publisher_notice_cannot_assert_verified_defect")
        if len(str(entry.get("epistemic_boundary") or "").strip()) < 24:
            errors.append(f"weak_epistemic_boundary:{eid}")
        roles = entry.get("studio_roles")
        if not isinstance(roles, list) or not roles:
            errors.append(f"missing_studio_roles:{eid}")
        elif known_roles is not None:
            for role in roles:
                if str(role) not in known_roles:
                    errors.append(f"unknown_studio_role:{eid}:{role}")
        for list_field in ("symptoms", "failure_classes", "design_gate_questions"):
            val = entry.get(list_field)
            if not isinstance(val, list) or not val or not all(isinstance(x, str) and x.strip() for x in val):
                errors.append(f"invalid_{list_field}:{eid}")
        _check_linked_paths(entry, eid, origin, repo_root, errors)
        templates = entry.get("regression_templates")
        if not isinstance(templates, list) or not templates:
            errors.append(f"missing_regression_templates:{eid}")
        else:
            for tmpl in templates:
                if not isinstance(tmpl, dict) or any(
                    not isinstance(tmpl.get(f), str) or not tmpl[f].strip() for f in REQUIRED_TEMPLATE_FIELDS
                ):
                    errors.append(f"invalid_regression_template:{eid}")
                    continue
                tid = str(tmpl["template_id"]).strip()
                if tid in seen_templates:
                    errors.append(f"duplicate_template_id:{tid}")
                seen_templates.add(tid)
                oracle = str(tmpl["target_oracle"]).strip()
                if not oracle.startswith("scripts/"):
                    errors.append(f"invalid_target_oracle:{tid}")
                elif not ((repo_root or REPO_ROOT) / oracle).is_file():
                    errors.append(f"missing_target_oracle:{tid}:{oracle}")
    if (missing_starters := sorted(REQUIRED_STARTER_IDS - seen_ids)):
        errors.append(f"missing_starter_cases:{','.join(missing_starters)}")
    valid = not errors
    return {
        "schema_version": SCHEMA_VERSION, "valid": valid, "verdict": "PASS" if valid else "FAIL",
        "entry_count": len(entries), "category_counts": category_counts,
        "template_count": len(seen_templates), "errors": errors, "warnings": warnings,
    }


def search_catalog(
    catalog: dict[str, Any],
    *,
    query: str = "",
    failure_class: str = "",
    role: str = "",
    classification: str = "",
    origin_category: str = "",
    caller_role: str = "",
) -> dict[str, Any]:
    if _is_blind_caller(catalog, caller_role):
        return {
            "schema_version": SCHEMA_VERSION, "isolated": True,
            "isolation_reason": f"Blind playtester isolation active for {caller_role.strip().lower()}",
            "count": 0, "entries": [],
        }
    q, fc, rl, cl, oc = (
        query.strip().lower(), failure_class.strip().lower(),
        role.strip().lower(), classification.strip().lower(), origin_category.strip().lower(),
    )
    matches: list[dict[str, Any]] = []
    for entry in catalog.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        if cl and str(entry.get("cause_classification") or "").lower() != cl:
            continue
        if oc and str(entry.get("origin_category") or "industry_verified").lower() != oc:
            continue
        if fc and fc not in {str(x).lower() for x in (entry.get("failure_classes") or [])}:
            continue
        if rl and rl not in {str(x).lower() for x in (entry.get("studio_roles") or [])}:
            continue
        if q:
            hay = " ".join([
                str(entry.get("id") or ""), str(entry.get("title") or ""), str(entry.get("epistemic_boundary") or ""),
                " ".join(str(x) for x in (entry.get("symptoms") or [])),
                " ".join(str(x) for x in (entry.get("failure_classes") or [])),
            ]).lower()
            if q not in hay:
                continue
        matches.append(entry)
    return {"schema_version": SCHEMA_VERSION, "isolated": False, "count": len(matches), "entries": matches}


def emit_regressions(
    catalog: dict[str, Any],
    *,
    ids: list[str] | None = None,
    failure_class: str = "",
    role: str = "",
    caller_role: str = "",
) -> dict[str, Any]:
    if _is_blind_caller(catalog, caller_role):
        return {
            "schema_version": SCHEMA_VERSION, "isolated": True,
            "isolation_reason": f"Blind playtester isolation active for {caller_role.strip().lower()}",
            "count": 0, "regressions": [],
        }
    id_set = {x.strip() for x in (ids or []) if x.strip()}
    filtered = search_catalog(catalog, failure_class=failure_class, role=role)["entries"]
    if id_set:
        filtered = [e for e in filtered if str(e.get("id")) in id_set]
    regressions: list[dict[str, Any]] = []
    for entry in filtered:
        for tmpl in entry.get("regression_templates") or []:
            regressions.append({
                "postmortem_id": entry["id"], "title": entry["title"],
                "origin_category": entry.get("origin_category", "industry_verified"),
                "cause_classification": entry["cause_classification"],
                "epistemic_boundary": entry["epistemic_boundary"],
                "studio_roles": entry["studio_roles"], "template_id": tmpl["template_id"],
                "target_oracle": tmpl["target_oracle"], "fault_injection_probe": tmpl["fault_injection_probe"],
                "assertion": tmpl["assertion"], "design_gate_questions": entry["design_gate_questions"],
            })
    return {"schema_version": SCHEMA_VERSION, "isolated": False, "count": len(regressions), "regressions": regressions}


def _format_markdown(command: str, payload: dict[str, Any]) -> str:
    if payload.get("isolated"):
        return f"# Postmortem `{command}` (isolated)\n- {payload.get('isolation_reason', 'Blind role isolated')}"
    if command == "audit":
        lines = [f"# Postmortem Catalog Audit: {payload['verdict']}", f"- Entries: {payload['entry_count']} | Templates: {payload.get('template_count', 0)}"]
        lines.extend(f"- ERROR: `{e}`" for e in payload["errors"])
        return "\n".join(lines)
    if command == "search":
        lines = [f"# Postmortem Search ({payload['count']} matches)"]
        lines.extend(f"- `{e['id']}` (`{e['cause_classification']}`): {e['title']}" for e in payload["entries"])
        return "\n".join(lines)
    lines = [f"# Emitted Preventative Regressions ({payload['count']})"]
    lines.extend(f"- `{r['template_id']}` (from `{r['postmortem_id']}` via `{r['target_oracle']}`): {r['assertion']}" for r in payload["regressions"])
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="postmortem_registry.py",
        description="Search, audit, and emit preventative regression gates from verified game failure postmortems.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p1 = sub.add_parser("audit", help="Validate postmortem catalog schema, primary sources, roles, and epistemic boundaries.")
    p1.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    p1.add_argument("--repo-root", type=Path, default=None)
    p1.add_argument("--format", choices=("json", "markdown"), default="json")

    p2 = sub.add_parser("search", help="Search postmortems by keyword, failure class, studio role, category, or classification.")
    p2.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    p2.add_argument("--query", default="")
    p2.add_argument("--failure-class", default="")
    p2.add_argument("--role", default="")
    p2.add_argument("--classification", default="")
    p2.add_argument("--origin-category", default="")
    p2.add_argument("--caller-role", default="")
    p2.add_argument("--format", choices=("json", "markdown"), default="json")

    p3 = sub.add_parser("emit-regressions", help="Emit executable preventative regression templates from matching postmortems.")
    p3.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    p3.add_argument("--id", dest="ids", action="append", default=[])
    p3.add_argument("--failure-class", default="")
    p3.add_argument("--role", default="")
    p3.add_argument("--caller-role", default="")
    p3.add_argument("--format", choices=("json", "markdown"), default="json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    catalog = load_catalog(args.catalog)
    if args.command == "audit":
        res = audit_catalog(catalog, repo_root=args.repo_root)
        ok = bool(res["valid"])
    elif args.command == "search":
        res = search_catalog(
            catalog, query=args.query, failure_class=args.failure_class, role=args.role,
            classification=args.classification, origin_category=args.origin_category, caller_role=args.caller_role,
        )
        ok = True
    else:
        res = emit_regressions(
            catalog, ids=args.ids, failure_class=args.failure_class, role=args.role, caller_role=args.caller_role,
        )
        ok = True
    print(_format_markdown(args.command, res) if args.format == "markdown" else json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
