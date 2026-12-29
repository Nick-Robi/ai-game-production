#!/usr/bin/env python3
from __future__ import annotations

import argparse, hashlib, json, math, os, re, sys, tempfile
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.ai_asset_metrics import METRIC_FAMILIES, REFERENCE_CATEGORIES, evaluate_all_metrics
from scripts.character_art import GATES as CHARACTER_ART_GATES

SCHEMA_VERSION = "1.0.0"
MAX_INPUT_BYTES = 16 * 1024 * 1024
CHARACTER_ART_STAGE_ORDER: tuple[str, ...] = tuple(CHARACTER_ART_GATES.keys())
HARDWARE_PROFILES: dict[str, dict[str, int]] = {"local_rtx5080_16gb": {"vram_gb": 16}, "colab_g4_96gb": {"vram_gb": 96}}
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
STAGE_META_KEYS = frozenset({"review", "hashes", "digest", "sha256", "hash", "previous_digest", "prev_digest", "index"})

def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and bool(HEX64_RE.fullmatch(value))

def _norm_id(value: Any) -> str:
    return "".join(value.casefold().split()) if isinstance(value, str) else ""

def _reject_non_finite(token: str) -> Any:
    raise ValueError(f"non_finite_json_constant:{token}")

def compute_receipt_digest(receipt_doc: Any) -> str:
    return hashlib.sha256(json.dumps(receipt_doc, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()

def _load_json_safe(path: Path, label: str) -> dict[str, Any]:
    if any(cand.is_symlink() for cand in (path, *path.parents)):
        raise ValueError(f"symlink_forbidden:{label}:{path}")
    resolved = path.resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"not_a_file:{label}:{path}")
    if resolved.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError(f"input_too_large:{label}:{path}")
    payload = json.loads(resolved.read_text(encoding="utf-8"), parse_constant=_reject_non_finite)
    if not isinstance(payload, dict):
        raise ValueError(f"json_root_not_object:{label}:{path}")
    return payload

def _write_text_atomic(target: Path, content: str) -> None:
    if target.is_symlink():
        raise ValueError(f"symlink_forbidden:output:{target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".tmp-", suffix=".out")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content if content.endswith("\n") else f"{content}\n")
        os.replace(tmp_name, target)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True); raise

def _resolve_expected_stages(expected_stages: list[str] | tuple[str, ...] | None, errors: list[str]) -> tuple[str, ...]:
    if expected_stages is None:
        return CHARACTER_ART_STAGE_ORDER
    if not isinstance(expected_stages, (list, tuple)) or not expected_stages:
        errors.append("invalid_expected_stages"); return CHARACTER_ART_STAGE_ORDER
    cleaned: list[str] = []
    seen: set[str] = set()
    last_idx = -1
    for item in expected_stages:
        if not isinstance(item, str) or item not in CHARACTER_ART_GATES:
            errors.append(f"unknown_expected_stage:{item}"); continue
        if item in seen:
            errors.append(f"duplicate_expected_stage:{item}"); continue
        pos = CHARACTER_ART_STAGE_ORDER.index(item)
        if pos <= last_idx:
            errors.append(f"unordered_expected_stage:{item}")
        last_idx = pos; seen.add(item); cleaned.append(item)
    return tuple(cleaned) if cleaned else CHARACTER_ART_STAGE_ORDER

def verify_receipt(receipt_doc: Any, expected_stages: list[str] | tuple[str, ...] | None = None) -> dict[str, Any]:
    errors: list[str] = []
    expected = _resolve_expected_stages(expected_stages, errors)
    if not isinstance(receipt_doc, dict):
        return {"valid": False, "status": "FAIL", "stage_count": 0, "expected_stages": list(expected), "receipt_digest": None, "chain_verified": False, "errors": [*errors, "receipt_not_object"]}
    if "status" in receipt_doc and receipt_doc["status"] != "PASS":
        errors.append(f"receipt_status_not_pass:{receipt_doc['status']}")
    if "through" in receipt_doc and receipt_doc["through"] != expected[-1]:
        errors.append("receipt_through_mismatch")
    rows = receipt_doc.get("stages")
    if not isinstance(rows, list) or not rows:
        return {"valid": False, "status": "FAIL", "stage_count": 0, "expected_stages": list(expected), "receipt_digest": None, "chain_verified": False, "errors": [*errors, "missing_or_invalid_stages"]}
    if len(rows) != len(expected):
        errors.append("stage_count_mismatch")
    has_char = isinstance(receipt_doc.get("character"), str) and bool(_norm_id(receipt_doc.get("character")))
    chain_prev: str | None = compute_receipt_digest(_norm_id(receipt_doc["character"])) if has_char else None
    chain_verified, prev_anchor = has_char, chain_prev
    seen_digests: set[str] = set()
    for idx, exp_stage in enumerate(expected):
        if idx >= len(rows):
            errors.append(f"missing_stage:{exp_stage}"); chain_verified = False; break
        row = rows[idx]
        if not isinstance(row, dict):
            errors.append(f"invalid_stage_row:{exp_stage}"); chain_verified = False; continue
        if row.get("stage") != exp_stage:
            errors.append(f"stage_order_mismatch:{idx}:{row.get('stage')}!={exp_stage}")
        if "index" in row and (isinstance(row["index"], bool) or not isinstance(row["index"], int) or row["index"] != idx):
            errors.append(f"stage_index_not_monotonic:{exp_stage}")
        owner_role, reviewer_role, _, _ = CHARACTER_ART_GATES[exp_stage]
        if "owner_role" in row and row["owner_role"] != owner_role:
            errors.append(f"owner_role_mismatch:{exp_stage}")
        review = row.get("review")
        stage_digest = row.get("digest") or row.get("sha256") or row.get("hash") or (review.get("digest") if isinstance(review, dict) else None)
        if not _is_hex64(stage_digest):
            errors.append(f"invalid_stage_digest:{exp_stage}"); chain_verified = False
        elif stage_digest in seen_digests:
            errors.append(f"duplicate_stage_digest:{exp_stage}")
        else:
            seen_digests.add(stage_digest)
        prev_field = row.get("previous_digest") if "previous_digest" in row else row.get("prev_digest")
        if prev_field is not None:
            if not _is_hex64(prev_field):
                errors.append(f"invalid_previous_digest:{exp_stage}")
            elif prev_anchor is not None and prev_field != prev_anchor:
                errors.append(f"broken_previous_digest:{exp_stage}")
        if isinstance(review, dict):
            if review.get("decision") != "PASS":
                errors.append(f"stage_review_not_pass:{exp_stage}")
            if "role" in review and review["role"] != reviewer_role:
                errors.append(f"reviewer_role_mismatch:{exp_stage}")
            r_digest = review.get("digest")
            if r_digest is not None and (not _is_hex64(r_digest) or r_digest != stage_digest):
                errors.append(f"stage_review_digest_mismatch:{exp_stage}")
            author_id, reviewer_id = _norm_id(row.get("author")), _norm_id(review.get("reviewer"))
            if author_id and reviewer_id and author_id == reviewer_id:
                errors.append(f"self_review_forbidden:{exp_stage}")
        elif review is not None:
            errors.append(f"invalid_review_object:{exp_stage}")
        if chain_verified and chain_prev is not None and isinstance(row.get("hashes"), dict) and isinstance(review, dict):
            submission = {k: v for k, v in row.items() if k not in STAGE_META_KEYS}
            if stage_digest != compute_receipt_digest([chain_prev, submission, row["hashes"]]):
                errors.append(f"stage_hash_tampered:{exp_stage}")
            chain_prev = prev_anchor = compute_receipt_digest([stage_digest, review])
        else:
            chain_verified = False
            prev_anchor = stage_digest if _is_hex64(stage_digest) else None
    has_top_anchor = False
    for key in ("receipt_digest", "digest"):
        if key in receipt_doc:
            has_top_anchor = True
            body = {k: v for k, v in receipt_doc.items() if k != key}
            if not _is_hex64(receipt_doc[key]) or receipt_doc[key] != compute_receipt_digest(body):
                errors.append("receipt_digest_mismatch")
            break
    if "receipt" in receipt_doc:
        has_top_anchor = has_top_anchor or chain_verified
        if not _is_hex64(receipt_doc["receipt"]):
            errors.append("invalid_receipt_hash")
        elif chain_verified and chain_prev is not None and receipt_doc["receipt"] != chain_prev:
            errors.append("receipt_chain_mismatch")
    if not has_top_anchor:
        errors.append("missing_receipt_digest")
    try:
        canonical_digest = compute_receipt_digest({k: v for k, v in receipt_doc.items() if k != "receipt_digest"})
    except (TypeError, ValueError):
        canonical_digest = None; errors.append("receipt_not_canonical_json")
    return {"valid": not errors, "status": "PASS" if not errors else "FAIL", "stage_count": len(rows), "expected_stages": list(expected), "receipt_digest": canonical_digest, "chain_verified": chain_verified, "errors": errors}

def _check_trellis_quantization(run_doc: dict[str, Any], vram_gb: int | None) -> list[str]:
    blob = " ".join(str(run_doc.get(k) or "").strip().lower() for k in ("model", "runtime", "quantization"))
    if "trellis" in blob and vram_gb is not None and vram_gb <= 16 and "pixal3d.cpp" not in blob and "pixal3d-cpp" not in blob:
        return ["stock_trellis2_without_pixal3d_cpp"]
    return []

_SUITE_THRESHOLD_MAP: dict[str, tuple[str, dict[str, str]]] = {
    "atlasfield_surface_uv": ("atlasfield_topology", {"false_bridge_count_max": "max_false_bridges", "detached_shell_max": "max_detached_shells", "uv_seam_continuity_min": "min_uv_seam_continuity"}),
    "quadloom_retopo": ("quadloom_retopo", {"edge_flow_alignment_min": "min_edge_flow", "high_valence_pole_ratio_max": "max_irregular_valence_ratio", "flexion_loop_coverage_min": "min_flexion_loop_coverage"}),
    "manybody_motion": ("manybody_motion", {"manybody_foot_slide_max_cm": "max_foot_slide_cm", "ground_contact_lock_ratio_min": "min_contact_locking_ratio"}),
    "cost_latency_retries": ("cost_per_accepted_asset", {"max_cost_per_accepted_asset_usd": "max_cost_per_accepted_usd", "time_per_accepted_asset_s_max": "max_time_per_accepted_s"}),
}

def _suite_categories(suite_doc: dict[str, Any]) -> list[Any] | None:
    raw = suite_doc.get("categories")
    if not isinstance(raw, list):
        return None
    return [c.get("id") if isinstance(c, dict) else c for c in raw]

def _suite_profiles(suite_doc: dict[str, Any]) -> list[Any] | None:
    if isinstance(suite_doc.get("allowed_hardware_profiles"), list):
        return suite_doc["allowed_hardware_profiles"]
    if isinstance(suite_doc.get("hardware_profiles"), dict):
        return list(suite_doc["hardware_profiles"].keys())
    return None

def _suite_stages(suite_doc: dict[str, Any]) -> list[Any] | tuple[Any, ...] | None:
    if "expected_stages" in suite_doc:
        return suite_doc["expected_stages"]
    raw = suite_doc.get("character_art_receipt_stages")
    if isinstance(raw, list):
        return [s.get("stage") or s.get("id") if isinstance(s, dict) else s for s in raw]
    return None

def _suite_thresholds(suite_doc: dict[str, Any]) -> dict[str, Any] | None:
    if isinstance(suite_doc.get("thresholds"), dict):
        return suite_doc["thresholds"]
    mf = suite_doc.get("metric_families")
    if not isinstance(mf, dict):
        return None
    out: dict[str, Any] = {}
    for src_key, (dst_key, field_map) in _SUITE_THRESHOLD_MAP.items():
        raw_thr = mf.get(src_key, {}).get("thresholds") if isinstance(mf.get(src_key), dict) else None
        if isinstance(raw_thr, dict):
            mapped = {dst_f: raw_thr[src_f] for src_f, dst_f in field_map.items() if src_f in raw_thr}
            if mapped:
                out[dst_key] = mapped
    return out or None

def evaluate_run(run_doc: Any, suite_doc: dict[str, Any] | None = None) -> dict[str, Any]:
    errors: list[str] = []
    flags: list[str] = []
    if not isinstance(run_doc, dict):
        return {"schema_version": SCHEMA_VERSION, "run_id": None, "category": None, "hardware_profile": None, "model": None, "runtime": None, "status": "FAIL", "passed": False, "flags": flags, "errors": ["run_not_object"], "receipt_verification": None, "metrics_report": None}
    category = run_doc.get("category")
    if category not in REFERENCE_CATEGORIES:
        errors.append(f"invalid_category:{category}")
    hw_profile = run_doc.get("hardware_profile")
    vram_gb = HARDWARE_PROFILES[hw_profile]["vram_gb"] if hw_profile in HARDWARE_PROFILES else None
    if vram_gb is None:
        errors.append(f"invalid_hardware_profile:{hw_profile}")
    flags.extend(_check_trellis_quantization(run_doc, vram_gb))
    errors.extend(flags)
    thresholds: dict[str, Any] | None = None
    expected_stages: list[str] | tuple[str, ...] | None = None
    if suite_doc is not None:
        if not isinstance(suite_doc, dict):
            errors.append("invalid_suite_doc")
        else:
            thresholds = _suite_thresholds(suite_doc)
            expected_stages = _suite_stages(suite_doc)
            if "category" in suite_doc and category != suite_doc["category"]:
                errors.append("suite_category_mismatch")
            allowed_cats = _suite_categories(suite_doc)
            if allowed_cats is not None and category not in allowed_cats:
                errors.append("suite_category_not_allowed")
            allowed_profiles = _suite_profiles(suite_doc)
            if allowed_profiles is not None and hw_profile not in allowed_profiles:
                errors.append("suite_hardware_profile_not_allowed")
    receipt = run_doc.get("receipt")
    if receipt is None:
        exp_list = list(expected_stages) if isinstance(expected_stages, (list, tuple)) else list(CHARACTER_ART_STAGE_ORDER)
        receipt_res = {"valid": False, "status": "FAIL", "stage_count": 0, "expected_stages": exp_list, "receipt_digest": None, "chain_verified": False, "errors": ["missing_receipt"]}
    else:
        receipt_res = verify_receipt(receipt, expected_stages=expected_stages)
    if not receipt_res["valid"]:
        errors.extend(f"receipt:{err}" for err in receipt_res["errors"])
    metrics_report = evaluate_all_metrics(run_doc, thresholds=thresholds)
    if not metrics_report["overall_pass"]:
        errors.extend(f"metric_failed:{fam}" for fam in metrics_report["failed_families"])
    passed = not errors
    return {
        "schema_version": SCHEMA_VERSION, "run_id": run_doc.get("run_id"), "category": category, "hardware_profile": hw_profile,
        "model": run_doc.get("model"), "runtime": run_doc.get("runtime"), "status": "PASS" if passed else "FAIL",
        "passed": passed, "flags": flags, "errors": errors, "receipt_verification": receipt_res, "metrics_report": metrics_report,
    }

def _finite_float(value: Any) -> float | None:
    return float(value) if (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)) else None

def compare_runs(baseline_doc: Any, candidate_doc: Any, suite_doc: dict[str, Any] | None = None) -> dict[str, Any]:
    base, cand = evaluate_run(baseline_doc, suite_doc), evaluate_run(candidate_doc, suite_doc)
    refusal: list[str] = []
    if base["category"] != cand["category"] or base["category"] not in REFERENCE_CATEGORIES:
        refusal.append("category_mismatch")
    if base["hardware_profile"] != cand["hardware_profile"] or base["hardware_profile"] not in HARDWARE_PROFILES:
        refusal.append("hardware_profile_mismatch")
    if not (base["receipt_verification"] and base["receipt_verification"]["valid"]):
        refusal.append("baseline_receipt_invalid")
    if not (cand["receipt_verification"] and cand["receipt_verification"]["valid"]):
        refusal.append("candidate_receipt_invalid")
    b_scores, c_scores = (base["metrics_report"] or {}).get("family_scores", {}), (cand["metrics_report"] or {}).get("family_scores", {})
    deltas: dict[str, dict[str, Any]] = {}
    regressed: list[str] = []
    for fam in METRIC_FAMILIES:
        bf, cf = b_scores.get(fam, {}), c_scores.get(fam, {})
        bs, cs = _finite_float(bf.get("score")) or 0.0, _finite_float(cf.get("score")) or 0.0
        bp, cp = bool(bf.get("passed")), bool(cf.get("passed"))
        delta = round(cs - bs, 6)
        is_reg = (bp and not cp) or delta < -1e-9
        if is_reg:
            regressed.append(fam)
        deltas[fam] = {"baseline_score": bs, "candidate_score": cs, "score_delta": delta, "baseline_passed": bp, "candidate_passed": cp, "regressed": is_reg}
    bsum, csum = (base["metrics_report"] or {}).get("summary", {}), (cand["metrics_report"] or {}).get("summary", {})
    b_cost, c_cost = _finite_float(bsum.get("cost_per_accepted_asset_usd")), _finite_float(csum.get("cost_per_accepted_asset_usd"))
    b_time, c_time = _finite_float(bsum.get("time_per_accepted_asset_s")), _finite_float(csum.get("time_per_accepted_asset_s"))
    cost_delta = round(c_cost - b_cost, 6) if (b_cost is not None and c_cost is not None) else None
    time_delta = round(c_time - b_time, 6) if (b_time is not None and c_time is not None) else None
    winner: str | None = None
    if not refusal and None not in (b_cost, c_cost, b_time, c_time):
        if cand["passed"] != base["passed"]:
            winner = "candidate" if cand["passed"] else "baseline"
        elif abs(c_cost - b_cost) > 1e-9:
            winner = "candidate" if c_cost < b_cost else "baseline"
        elif abs(c_time - b_time) > 1e-9:
            winner = "candidate" if c_time < b_time else "baseline"
        else:
            winner = "tie"
    valid_cmp = not refusal
    ok = valid_cmp and not regressed and cand["passed"]
    return {
        "schema_version": SCHEMA_VERSION, "status": "PASS" if ok else "FAIL", "valid_comparison": valid_cmp,
        "category": base["category"] if base["category"] == cand["category"] else None, "winner": winner,
        "refusal_errors": refusal, "regressed_families": regressed,
        "economics": {"baseline_cost_usd": b_cost, "candidate_cost_usd": c_cost, "cost_delta_usd": cost_delta, "baseline_time_s": b_time, "candidate_time_s": c_time, "time_delta_s": time_delta},
        "family_deltas": deltas, "baseline": base, "candidate": cand,
    }

def _format_markdown(command: str, payload: dict[str, Any]) -> str:
    if command == "verify-receipt":
        return "\n".join([f"# Receipt Verification: {payload['status']}", f"- Stages: {payload['stage_count']}/{len(payload['expected_stages'])} | Chain verified: {payload['chain_verified']}", f"- Digest: `{payload['receipt_digest']}`", *[f"- ERROR: `{e}`" for e in payload["errors"]]])
    if command == "evaluate-run":
        summary = (payload.get("metrics_report") or {}).get("summary", {})
        return "\n".join([f"# AI Asset Benchmark Run: {payload['status']}", f"- Run: `{payload['run_id']}` | Category: `{payload['category']}` | Hardware: `{payload['hardware_profile']}`", f"- Families: {summary.get('passed_count', 0)}/{summary.get('total_families', len(METRIC_FAMILIES))} | Mean score: {summary.get('mean_score')}", f"- Cost/accepted: `{summary.get('cost_per_accepted_asset_usd')}` USD | Time/accepted: `{summary.get('time_per_accepted_asset_s')}` s", *[f"- FLAG: `{f}`" for f in payload["flags"]], *[f"- ERROR: `{e}`" for e in payload["errors"]]])
    econ = payload["economics"]
    return "\n".join([f"# AI Asset Benchmark Comparison: {payload['status']}", f"- Category: `{payload['category']}` | Winner: `{payload['winner']}` | Valid: {payload['valid_comparison']}", f"- Cost delta USD: `{econ['cost_delta_usd']}` | Time delta s: `{econ['time_delta_s']}`", *[f"- REFUSED: `{e}`" for e in payload["refusal_errors"]], *[f"- REGRESSED: `{f}`" for f in payload["regressed_families"]]])

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai_asset_benchmark", description="Evaluate, compare, and verify AI 3D asset benchmark runs.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("evaluate-run", help="Validate one benchmark run, hardware profile, receipt digest, and 10 metric families.")
    p.add_argument("--input", required=True, help="Path to benchmark run JSON file."); p.add_argument("--suite", default=None, help="Optional suite policy/threshold JSON file.")
    p.add_argument("--output", default=None, help="Optional output path for the report."); p.add_argument("--format", choices=("json", "markdown"), default="json", help="Report output format.")
    p = sub.add_parser("compare", help="Compare baseline and candidate benchmark runs across all 10 metric families and cost.")
    p.add_argument("--baseline", required=True, help="Path to baseline run JSON file."); p.add_argument("--candidate", required=True, help="Path to candidate run JSON file.")
    p.add_argument("--suite", default=None, help="Optional suite policy/threshold JSON file."); p.add_argument("--output", default=None, help="Optional output path for the report.")
    p.add_argument("--format", choices=("json", "markdown"), default="json", help="Report output format.")
    p = sub.add_parser("verify-receipt", help="Verify a character_art 12-stage receipt and canonical SHA-256 digest.")
    p.add_argument("--input", required=True, help="Path to receipt JSON file (symlinks rejected)."); p.add_argument("--expected-stages", default=None, help="Optional comma-separated ordered stage subset.")
    p.add_argument("--format", choices=("json", "markdown"), default="json", help="Report output format.")
    return parser

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "evaluate-run":
            result = evaluate_run(_load_json_safe(Path(args.input), "input"), _load_json_safe(Path(args.suite), "suite") if args.suite else None)
            ok = bool(result["passed"])
        elif args.command == "compare":
            result = compare_runs(_load_json_safe(Path(args.baseline), "baseline"), _load_json_safe(Path(args.candidate), "candidate"), _load_json_safe(Path(args.suite), "suite") if args.suite else None)
            ok = result["status"] == "PASS"
        else:
            expected = [s.strip() for s in args.expected_stages.split(",") if s.strip()] if args.expected_stages else None
            result = verify_receipt(_load_json_safe(Path(args.input), "receipt"), expected_stages=expected)
            ok = bool(result["valid"])
        rendered = _format_markdown(args.command, result) if args.format == "markdown" else json.dumps(result, indent=2)
        if getattr(args, "output", None):
            _write_text_atomic(Path(args.output), rendered)
        print(rendered)
        return 0 if ok else 1
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
