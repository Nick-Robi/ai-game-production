from __future__ import annotations
import argparse, json, posixpath, re, unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse
PathLike, Doc = Path | str, dict[str, Any]
SCHEMA_VERSION, REPO_ROOT, MAX_JSON_DEPTH = "1.0.0", Path(__file__).resolve().parents[1], 64
DEFAULT_CATALOG = REPO_ROOT / "studio/postmortems/catalog.json"
ALLOWED_CLASSIFICATIONS = frozenset({"verified_system_defect", "commercial_outcome_only", "mixed_verified_and_market"})
FORBIDDEN_CLASSIFICATIONS = frozenset({"single_design_defect"})
COMMERCIAL_ONLY_CASE_IDS = frozenset({"concord-commercial-withdrawal"})
COMMERCIAL_ONLY_SOURCE_TYPES = frozenset({"publisher_withdrawal_notice", "publisher_studio_closure_notice"})
COMMERCIAL_CASE_KEYS = frozenset({
    "id", "game", "studio", "cause_classification", "single_defect_claim_disallowed", "epistemic_policy",
    "primary_sources", "summary", "epistemic_boundary", "symptoms", "owning_roles", "design_gate_questions",
    "regression_templates"})
SOURCE_KEYS = frozenset({"title", "url", "source_type"})
TEMPLATE_KEYS = frozenset({"scenario_id", "injected_fault", "oracle_assertions", "target_roles"})
COMMERCIAL_ONLY_POLICIES: dict[str, Doc] = {"publisher_commercial_notice_no_root_cause": {
    "epistemic_boundary": ("Public primary statements establish commercial withdrawal, refunds, and studio closure due"
                           " to insufficient uptake; they do NOT establish a single definitive root design defect."),
    "case_ids": frozenset({"concord-commercial-withdrawal"}), "games": frozenset({"Concord"}),
    "studios": frozenset({"Firewalk Studios / Sony Interactive Entertainment"}),
    "scenario_ids": frozenset({"pm_concord_early_uptake_and_retention_gate"}),
    "source_titles": frozenset({"An Important Update on Concord", "An Update from PlayStation Studios"}),
    "source_urls": frozenset({
        "https://blog.playstation.com/2024/09/03/an-important-update-on-concord/",
        "https://sonyinteractive.com/en/news/blog/an-update-from-playstation-studios/"}),
    "summaries": frozenset({"Sony withdrew Concord shortly after launch, issued refunds, and subsequently closed "
                            "Firewalk Studios after insufficient player uptake."}),
    "symptoms": frozenset({
        "insufficient player uptake", "weak differentiation", "low repeat-play motivation", "commercial withdrawal"}),
    "design_gate_questions": frozenset({
        "At M0 and M2 playtests, can target players clearly articulate what differentiates this title "
        "from entrenched free-to-play and paid genre incumbents?",
        "Do blind external playtests and demo cohorts demonstrate measurable repeat-play motivation "
        "and return intent before scaling full production spend?",
        "Does the launch pricing, storefront positioning, and market-sizing thesis hold up against "
        "verified wishlist velocity and competitive conversion benchmarks?"}),
    "injected_faults": frozenset({"missing_early_differentiation_or_repeat_play_signal"}),
    "oracle_assertions": frozenset({
        "M0 positioning review records verifiable differentiation against genre incumbents alongside "
        "explicit pricing-model justification.",
        "M2 playtests measure unprompted repeat-session return intent without misattributing "
        "commercial outcomes to an unverified single design defect.",
        "Milestone go/no-go gates enforce pre-agreed early market-interest and retention thresholds "
        "prior to full live-service production commitment."})}}
COMMERCIAL_ONLY_BOUNDARIES = {k: str(v["epistemic_boundary"]) for k, v in COMMERCIAL_ONLY_POLICIES.items()}
ALLOWED_PRIMARY_SOURCE_TYPES = COMMERCIAL_ONLY_SOURCE_TYPES | frozenset({
    "developer_engineering_postmortem", "developer_milestone_report", "developer_official_statement",
    "developer_outage_postmortem", "developer_patch_notes", "developer_forum_postmortem",
    "publisher_official_statement"})
TOKEN_RE, ROLE_ID_RE = re.compile(r"[^\W_]+", re.UNICODE), re.compile(r"^[a-z0-9_]+$")
PROT_WORD_RE, URL_CAND_RE = re.compile(r"[^\W\d_]+", re.UNICODE), re.compile(r"https?://[^\s<>\"'\])}]+", re.I)
HOST_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*\.[a-z][a-z0-9-]*[a-z0-9]$")
class CatalogValidationError(ValueError):
    def __init__(self, audit: Doc) -> None:
        self.audit, self.errors = audit, list(audit.get("errors") or [])
        super().__init__("; ".join(self.errors) or "catalog_audit_failed")
def _reject_non_finite(token: str) -> Any: raise ValueError(f"non_finite_json_constant:{token}")
def _non_empty(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _norm(value: str) -> str: return " ".join(value.split())
def _fold(value: str) -> str: return unicodedata.normalize("NFC", value).casefold()
def _prot_norm(value: str) -> str: return _norm(_fold(unquote(value)))
def _str_list(v: Any, n: int = 1) -> bool: return isinstance(v, list) and len(v) >= n and all(_non_empty(x) for x in v)
def _dicts(v: Any) -> list[Doc]: return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []
def _audit_result(catalog: PathLike, count: int, counts: dict[str, int], errors: list[str]) -> Doc:
    return {"schema_version": SCHEMA_VERSION, "verdict": "PASS" if not errors else "FAIL", "valid": not errors,
            "catalog": str(catalog), "case_count": count, "classification_counts": counts, "errors": errors,
            "warnings": []}
def _is_https_url(value: Any) -> bool:
    if not _non_empty(value) or any(ch.isspace() or ord(ch) < 32 for ch in value): return False
    try: parsed, port, host = (p := urlparse(value.strip())), p.port, p.hostname
    except ValueError: return False
    return (parsed.scheme == "https" and parsed.username is None and parsed.password is None
            and not parsed.netloc.endswith(":") and isinstance(host, str) and bool(HOST_RE.fullmatch(host))
            and (port is None or (isinstance(port, int) and 1 <= port <= 65535)))
def _url_base(url: Any) -> str:
    if not _non_empty(url): return ""
    try: parsed, host = (p := urlparse(url.strip())), p.hostname
    except ValueError: return ""
    if parsed.scheme.lower() != "https" or not isinstance(host, str): return ""
    path = posixpath.normpath(re.sub(r"/+", "/", "/" + unquote(parsed.path))).rstrip("/").lower()
    return f"https://{host.rstrip('.').lower()}{path}"
def _policy_set(key: str, fn: Any = _prot_norm) -> frozenset[str]:
    return frozenset(v for spec in COMMERCIAL_ONLY_POLICIES.values() for raw in spec.get(key, ()) if (v := fn(raw)))
_PROT_P = _policy_set("source_titles") | frozenset(_prot_norm(v) for v in COMMERCIAL_ONLY_BOUNDARIES.values())
_PROT_KEYS = ("case_ids", "games", "studios", "scenario_ids")
_PROT = {"urls": _policy_set("source_urls", _url_base), "exact": _PROT_P | frozenset(
    _prot_norm(x) for x in COMMERCIAL_ONLY_CASE_IDS) | frozenset().union(*(_policy_set(k) for k in _PROT_KEYS))}
_PROT_PHRASE_RE = re.compile(
    "|".join(rf"(?<![^\W\d_]){re.escape(p)}(?![^\W\d_])" for p in sorted(_PROT_P)), re.UNICODE)
_PROT_TOKS = frozenset({"concord", "firewalk"})
def _check_depth(doc: Any, limit: int = MAX_JSON_DEPTH) -> None:
    stack: list[tuple[Any, int]] = [(doc, 1)] if isinstance(doc, (dict, list)) else []
    while stack:
        val, depth = stack.pop()
        if depth > limit: raise ValueError("json_max_depth_exceeded")
        seq = val.values() if isinstance(val, dict) else val
        stack.extend((v, depth + 1) for v in seq if isinstance(v, (dict, list)))
def load_catalog(catalog_path: PathLike = DEFAULT_CATALOG) -> Doc:
    if not (path := Path(catalog_path)).is_file(): raise FileNotFoundError(f"Missing postmortem catalog: {path}")
    try: data = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_non_finite)
    except RecursionError as exc: raise ValueError("json_max_depth_exceeded") from exc
    _check_depth(data)
    if not isinstance(data, dict) or not isinstance(data.get("cases"), list):
        raise ValueError(f"Postmortem catalog must be a JSON object with a 'cases' list: {path}")
    return data
def _validate_roles(roles: Any, label: str, agents_dir: Path | None, errors: list[str]) -> None:
    if not isinstance(roles, list) or not roles: return errors.append(f"empty_or_invalid_roles:{label}")
    for r in roles:
        if not _non_empty(r) or not ROLE_ID_RE.fullmatch(r): errors.append(f"invalid_role_id:{label}:{r}")
        elif agents_dir and not (agents_dir / f"{r}.md").is_file(): errors.append(f"unknown_role:{label}:{r}")
def _audit_sources(sources: Any, cid: str, errors: list[str]) -> list[str]:
    if not isinstance(sources, list) or not sources: errors.append(f"missing_primary_sources:{cid}"); return []
    out, ok = [], ALLOWED_PRIMARY_SOURCE_TYPES
    for i, s in enumerate(sources):
        if not isinstance(s, dict): errors.append(f"invalid_primary_source:{cid}:{i}"); continue
        if not _non_empty(s.get("title")): errors.append(f"missing_source_title:{cid}:{i}")
        if not _is_https_url(s.get("url")): errors.append(f"invalid_source_url:{cid}:{i}")
        if not _non_empty(st := s.get("source_type")): errors.append(f"missing_source_type:{cid}:{i}")
        elif (sn := st.strip()) not in ok: errors.append(f"invalid_source_type:{cid}:{i}:{sn}")
        else: out.append(sn)
    return out
def _prot_tokens(text: Any) -> set[str]:
    return set(PROT_WORD_RE.findall(_prot_norm(text))) if isinstance(text, str) else set()
def _has_prot_tok(val: Any) -> bool: return bool(_prot_tokens(val) & _PROT_TOKS)
def _has_prot_url(val: Any) -> bool:
    if not isinstance(val, str) or "://" not in val: return False
    return _url_base(val) in _PROT["urls"] or any(
        _url_base(("https://" + c[7:]) if c[:7].lower() == "http://" else c) in _PROT["urls"]
        for raw in URL_CAND_RE.findall(val) if (c := raw.rstrip(".,;:!?\"')]}")))
def _iter_strings(obj: Any) -> list[str]:
    out, stack = [], [obj]
    while stack:
        if isinstance(cur := stack.pop(), str): out.append(cur)
        elif isinstance(cur, dict):
            out.extend(k for k in cur if isinstance(k, str)); stack.extend(cur.values())
        elif isinstance(cur, (list, tuple)): stack.extend(cur)
    return out
def _is_commercial_only_case(case: Doc, cid: str, stypes: list[str]) -> bool:
    if (case.get("cause_classification") == "commercial_outcome_only" or cid in COMMERCIAL_ONLY_CASE_IDS
            or case.get("single_defect_claim_disallowed") is True or case.get("epistemic_policy") is not None
            or any(st in COMMERCIAL_ONLY_SOURCE_TYPES for st in stypes)): return True
    texts = [cid, *_iter_strings(case)] if isinstance(cid, str) else _iter_strings(case)
    return any((sl := _prot_norm(s)) in _PROT["exact"] or bool(_PROT_PHRASE_RE.search(sl))
               or _has_prot_tok(s) or _has_prot_url(s) for s in texts)
def _audit_commercial_boundary(case: Doc, cid: str, stypes: list[str], errors: list[str]) -> None:
    if case.get("single_defect_claim_disallowed") is not True:
        errors.append(f"epistemic_boundary_violation:{cid}:single_defect_claim_disallowed_required")
    srcs, tmpls = _dicts(case.get("primary_sources")), _dicts(case.get("regression_templates"))
    if not stypes or len(stypes) != len(srcs) or any(st not in COMMERCIAL_ONLY_SOURCE_TYPES for st in stypes):
        errors.append(f"unapproved_commercial_source_type:{cid}")
    spec = COMMERCIAL_ONLY_POLICIES.get(p) if isinstance(p := case.get("epistemic_policy"), str) else None
    if spec is None: errors.append(f"unapproved_epistemic_policy:{cid}")
    if not _non_empty(eb := case.get("epistemic_boundary")):
        errors.append(f"epistemic_boundary_violation:{cid}:missing_epistemic_boundary")
    elif spec is None or _norm(eb) != spec["epistemic_boundary"]: errors.append(f"unapproved_epistemic_boundary:{cid}")
    if spec is None: return
    for f, key, tag in (("id", "case_ids", "case_id"), ("game", "games", "game"),
                        ("studio", "studios", "studio"), ("summary", "summaries", "summary")):
        val = cid if f == "id" else case.get(f)
        if not _non_empty(val) or _norm(val) not in spec[key]: errors.append(f"unapproved_commercial_{tag}:{cid}")
    for f, tag in (("symptoms", "symptom"), ("design_gate_questions", "question")):
        if isinstance(vals := case.get(f), list) and any(not _non_empty(v) or _norm(v) not in spec[f] for v in vals):
            errors.append(f"unapproved_commercial_{tag}:{cid}")
    for items, f, key, tag in (
        (srcs, "title", "source_titles", "source_title"), (srcs, "url", "source_urls", "source_url"),
        (tmpls, "scenario_id", "scenario_ids", "scenario_id"), (tmpls, "injected_fault", "injected_faults", "fault")):
        if any(not _non_empty(x.get(f)) or _norm(x[f]) not in spec[key] for x in items):
            errors.append(f"unapproved_commercial_{tag}:{cid}")
    if any(isinstance(oa := t.get("oracle_assertions"), list) and any(
        not _non_empty(a) or _norm(a) not in spec["oracle_assertions"] for a in oa) for t in tmpls):
        errors.append(f"unapproved_commercial_assertion:{cid}")
    if not (set(case) <= COMMERCIAL_CASE_KEYS and all(set(s) <= SOURCE_KEYS for s in srcs)
            and all(set(t) <= TEMPLATE_KEYS for t in tmpls)): errors.append(f"unapproved_commercial_extra_field:{cid}")
def _audit_templates(templates: Any, cid: str, agents_dir: Path | None, seen: set[str], errors: list[str]) -> None:
    if not isinstance(templates, list) or not templates: return errors.append(f"missing_regression_templates:{cid}")
    for i, t in enumerate(templates):
        if not isinstance(t, dict): errors.append(f"invalid_regression_template:{cid}:{i}"); continue
        if not _non_empty(sid := t.get("scenario_id")) or sid in seen:
            errors.append(f"duplicate_scenario_id:{sid}" if _non_empty(sid) else f"missing_scenario_id:{cid}:{i}")
        else: seen.add(sid)
        if not _non_empty(t.get("injected_fault")): errors.append(f"missing_injected_fault:{cid}:{i}")
        if not _str_list(t.get("oracle_assertions"), 1): errors.append(f"invalid_oracle_assertions:{cid}:{i}")
        _validate_roles(t.get("target_roles"), f"{cid}.regression_templates[{i}]", agents_dir, errors)
def _audit_document(doc: Any, *, repo_root: PathLike = REPO_ROOT, catalog: PathLike = "") -> Doc:
    try: _check_depth(doc)
    except ValueError as exc: return _audit_result(catalog, 0, {}, [str(exc)])
    if not isinstance(doc, dict) or not isinstance(doc.get("cases"), list):
        return _audit_result(catalog, 0, {}, ["invalid_catalog_document"])
    errors, counts = [], {}
    if not isinstance(doc.get("schema_version"), str) or doc["schema_version"] != SCHEMA_VERSION:
        errors.append(f"invalid_schema_version:{doc.get('schema_version')}")
    for key in ("allowed_cause_classifications", "allowed_classifications"):
        if key in doc and not (isinstance(v := doc.get(key), list) and all(isinstance(x, str) for x in v)
                               and len(v) == len(set(v)) and set(v) == ALLOWED_CLASSIFICATIONS):
            errors.append(f"invalid_{key}")
    if "epistemic_rules" in doc and not ((isinstance(r := doc.get("epistemic_rules"), dict) and r) or _non_empty(r)):
        errors.append("invalid_epistemic_rules")
    cases, agents_dir = doc["cases"], (p if (p := Path(repo_root) / ".gemini" / "agents").is_dir() else None)
    if not cases: errors.append("empty_cases")
    seen_ids, seen_scenarios = set(), set()
    for idx, case in enumerate(cases):
        if not isinstance(case, dict): errors.append(f"invalid_case_object:{idx}"); continue
        if not _non_empty(cid := case.get("id")) or cid in seen_ids:
            errors.append(f"duplicate_case_id:{cid}" if _non_empty(cid) else f"missing_case_id:{idx}"); continue
        seen_ids.add(cid)
        errors.extend(f"missing_{f}:{cid}" for f in ("game", "studio", "summary", "epistemic_boundary")
                      if not _non_empty(case.get(f)))
        cause = case.get("cause_classification")
        if not isinstance(cause, str) or cause not in ALLOWED_CLASSIFICATIONS:
            prefix = "forbidden" if isinstance(cause, str) and cause in FORBIDDEN_CLASSIFICATIONS else "invalid"
            errors.append(f"{prefix}_classification:{cid}:{cause if isinstance(cause, str) else type(cause).__name__}")
        else: counts[cause] = counts.get(cause, 0) + 1
        stypes = _audit_sources(case.get("primary_sources"), cid, errors)
        if _is_commercial_only_case(case, cid, stypes):
            if cause != "commercial_outcome_only":
                errors.append(f"epistemic_boundary_violation:{cid}:must_be_commercial_outcome_only")
            _audit_commercial_boundary(case, cid, stypes, errors)
        errors.extend(f"invalid_{f}:{cid}" for f, n in (("symptoms", 2), ("design_gate_questions", 1))
                      if not _str_list(case.get(f), n))
        _validate_roles(case.get("owning_roles"), f"{cid}.owning_roles", agents_dir, errors)
        _audit_templates(case.get("regression_templates"), cid, agents_dir, seen_scenarios, errors)
    return _audit_result(catalog, len(cases), counts, errors)
def _read_and_audit(catalog_path: PathLike, repo_root: PathLike) -> tuple[Doc | None, Doc]:
    path = Path(catalog_path)
    try: return (doc := load_catalog(path)), _audit_document(doc, repo_root=repo_root, catalog=path)
    except (OSError, ValueError, TypeError, RecursionError, json.JSONDecodeError) as exc:
        return None, _audit_result(path, 0, {}, [str(exc)])
def audit_catalog(catalog_path: PathLike = DEFAULT_CATALOG, repo_root: PathLike = REPO_ROOT) -> Doc:
    return _read_and_audit(catalog_path, repo_root)[1]
def load_validated_catalog_with_audit(
    catalog_path: PathLike = DEFAULT_CATALOG, *, repo_root: PathLike = REPO_ROOT) -> tuple[Doc, Doc]:
    doc, audit = _read_and_audit(catalog_path, repo_root)
    if doc is None or not audit.get("valid"): raise CatalogValidationError(audit)
    return doc, audit
def load_validated_catalog(catalog_path: PathLike = DEFAULT_CATALOG, *, repo_root: PathLike = REPO_ROOT) -> Doc:
    return load_validated_catalog_with_audit(catalog_path, repo_root=repo_root)[0]
def _case_has_role(case: Doc, role_filter: str) -> bool:
    return role_filter in (case.get("owning_roles") or []) or any(
        role_filter in (t.get("target_roles") or []) for t in _dicts(case.get("regression_templates")))
def _score_case(case: Doc, q_norm: str, q_tokens: list[str]) -> tuple[int, list[str]]:
    high = _fold(" ".join([str(case.get("id") or ""), str(case.get("game") or ""), *(case.get("symptoms") or [])]))
    med_p = [str(case.get("summary") or ""), *(case.get("design_gate_questions") or []),
             *(str(v) for t in _dicts(case.get("regression_templates"))
               for v in (t.get("scenario_id") or "", t.get("injected_fault") or "",
                         *(t.get("oracle_assertions") or [])))]
    h_toks, med = set(TOKEN_RE.findall(high)), _fold(" ".join(med_p))
    m_toks, score, matched = set(TOKEN_RE.findall(med)), 0, set()
    for tok in dict.fromkeys(q_tokens):
        pts = ((4 if tok in h_toks else (2 if len(tok) >= 4 and tok in high else 0))
               + (2 if tok in m_toks else (1 if len(tok) >= 4 and tok in med else 0)))
        if pts: score, _ = score + pts, matched.add(tok)
    if len(q_tokens) >= 2: score += 6 if q_norm in high else (3 if q_norm in med else 0)
    return score, sorted(matched)
def search_cases(catalog_path: PathLike = DEFAULT_CATALOG, *, query: str = "", role: str = "",
                 classification: str = "", repo_root: PathLike = REPO_ROOT) -> list[Doc]:
    cases = load_validated_catalog(catalog_path, repo_root=repo_root)["cases"]
    role_f, class_f, q_norm = role.strip(), classification.strip(), _norm(_fold(query))
    q_tokens, ranked = TOKEN_RE.findall(q_norm), []
    for c in cases:
        if (class_f and c.get("cause_classification") != class_f) or (role_f and not _case_has_role(c, role_f)):
            continue
        score, matched = _score_case(c, q_norm, q_tokens) if q_tokens else (0, [])
        if not q_tokens or score > 0: ranked.append({**c, "score": score, "matched_tokens": matched})
    if q_tokens: ranked.sort(key=lambda item: (-int(item["score"]), str(item.get("id") or "")))
    return ranked
search_catalog = search_cases
def _emit_regressions_doc(doc: Doc, *, case_id: str = "", role: str = "") -> list[Doc]:
    cid_f, role_f = case_id.strip(), role.strip()
    return [{"scenario_id": t["scenario_id"], "source_case_id": c["id"], "game": c["game"],
             "cause_classification": c["cause_classification"], "injected_fault": t["injected_fault"],
             "epistemic_boundary": str(c.get("epistemic_boundary") or ""),
             "oracle_assertions": list(t["oracle_assertions"]), "target_roles": list(t.get("target_roles") or [])}
            for c in doc["cases"] if not cid_f or c.get("id") == cid_f
            for t in (c.get("regression_templates") or []) if not role_f or role_f in (t.get("target_roles") or [])]
def emit_regressions(catalog_path: PathLike = DEFAULT_CATALOG, *, case_id: str = "", role: str = "",
                     repo_root: PathLike = REPO_ROOT) -> list[Doc]:
    return _emit_regressions_doc(load_validated_catalog(catalog_path, repo_root=repo_root), case_id=case_id, role=role)
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="postmortem_registry.py", description="Studio game postmortem registry CLI.")
    sub = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    common.add_argument("--format", choices=("json", "markdown"), default="json")
    sp_search = sub.add_parser("search", help="Search postmortem cases", parents=[common])
    for a in ("--query", "--role", "--classification"): sp_search.add_argument(a, default="")
    sp_audit = sub.add_parser("audit", help="Audit postmortem catalog", parents=[common])
    sp_audit.add_argument("--project-root", type=Path, default=REPO_ROOT)
    sp_emit = sub.add_parser("emit-regressions", help="Emit regression scenarios", parents=[common])
    for a in ("--case-id", "--role"): sp_emit.add_argument(a, default="")
    return parser
def _out(fmt: str, payload: Doc, title: str, lines: list[str]) -> None:
    print("\n".join([f"# {title}", "", *lines]) if fmt == "markdown" else json.dumps(payload, indent=2))
def _emit_cli_fail(args: argparse.Namespace, errors: list[str], err_msg: str) -> int:
    titles = {"search": "Postmortem Search Results", "emit-regressions": "Postmortem Regression Scenarios"}
    payload: Doc = {"schema_version": SCHEMA_VERSION, "verdict": "FAIL", "valid": False,
                    "errors": errors, "error": err_msg}
    if args.command == "search":
        payload |= {"query": args.query, "role": args.role, "classification": args.classification,
                    "count": 0, "cases": []}
    elif args.command == "emit-regressions":
        payload |= {"case_id": args.case_id.strip(), "role": args.role, "count": 0, "scenarios": [], "regressions": []}
    _out(args.format, payload, f"{titles.get(args.command, 'Postmortem Catalog Audit')} (FAIL)",
         [f"- Error: `{e}`" for e in errors])
    return 1
def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "audit":
            res = audit_catalog(args.catalog, repo_root=args.project_root.resolve())
            lines = [f"- Cases audited: `{res['case_count']}`",
                     *(f"- Error: `{e}`" for e in res["errors"]), *(f"- Warning: `{w}`" for w in res["warnings"])]
            _out(args.format, res, f"Postmortem Catalog Audit ({'PASS' if res['valid'] else 'FAIL'})", lines)
            return 0 if res["valid"] else 1
        base = {"schema_version": SCHEMA_VERSION, "verdict": "PASS", "valid": True, "errors": []}
        if args.command == "search":
            matches = search_cases(args.catalog, query=args.query, role=args.role, classification=args.classification)
            rows = [f"| `{m['id']}` | {m['game']} | `{m['cause_classification']}` | {m['score']} |" for m in matches]
            _out(args.format, {**base, "query": args.query, "role": args.role, "classification": args.classification,
                 "count": len(matches), "cases": matches}, "Postmortem Search Results",
                 ["| ID | Game | Classification | Score |", "|---|---|---|---|", *rows])
            return 0
        doc, cid = load_validated_catalog(args.catalog), args.case_id.strip()
        if cid and not any(c.get("id") == cid for c in doc["cases"]):
            return _emit_cli_fail(args, [f"case_not_found:{cid}"], f"case_not_found:{cid}")
        scenarios = _emit_regressions_doc(doc, case_id=cid, role=args.role)
        rows = [f"| `{s['scenario_id']}` | `{s['source_case_id']}` | `{s['cause_classification']}` | "
                f"`{s['injected_fault']}` |" for s in scenarios]
        _out(args.format, {**base, "case_id": cid, "role": args.role, "count": len(scenarios), "scenarios": scenarios},
             "Postmortem Regression Scenarios",
             ["| Scenario ID | Source Case | Classification | Fault |", "|---|---|---|---|", *rows])
        return 0
    except (CatalogValidationError, OSError, ValueError, TypeError, RecursionError, json.JSONDecodeError) as exc:
        msg = str(exc) or type(exc).__name__
        return _emit_cli_fail(args, exc.errors if isinstance(exc, CatalogValidationError) else [msg], msg)
if __name__ == "__main__": raise SystemExit(main())
