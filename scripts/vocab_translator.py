from __future__ import annotations

import csv
import json
import re
from functools import cache
from pathlib import Path
from typing import Any

from scripts import game_knowledge, vocab_matcher as vm, vocab_retrieval as vr

REPO_ROOT = Path(__file__).resolve().parents[1]
VOCAB_DIR = REPO_ROOT / "studio/vocabulary"
CORE_EXT_TSV = VOCAB_DIR / "core_gamedev_ext.tsv"
PROD_ENG_TSV = VOCAB_DIR / "production_engineering.tsv"
SYMPTOM_PATTERNS_JSON = VOCAB_DIR / "symptom_patterns.json"
VOCAB_INDEX_JSON = VOCAB_DIR / "vocab_index.json"
PAREN_RE = re.compile(r"\([^)]*\)")


@cache
def load_symptom_patterns(path: Path = SYMPTOM_PATTERNS_JSON) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


_CFG: dict[str, Any] = load_symptom_patterns(SYMPTOM_PATTERNS_JSON).get("matcher_config") or {}
GROUP_PACK_FILES: dict[str, str] = dict(_CFG.get("group_pack_files") or {})
CORE_CATEGORY_TO_GROUP: dict[str, str] = dict(_CFG.get("core_category_to_group") or {})
STOP_SUBPHRASES: frozenset[str] = frozenset(_CFG.get("stop_subphrases") or ())
STRONG_GAME_CONTEXT: frozenset[str] = game_knowledge.GAME_CONTEXT | frozenset(_CFG.get("strong_game_context_extra") or ())
STRICT_GAME_OVERRIDES: frozenset[str] = (STRONG_GAME_CONTEXT - frozenset(_CFG.get("non_override_shared_tokens") or ())) | frozenset(_CFG.get("strict_game_override_extra") or ())
EXT_GAME_CONTEXT: frozenset[str] = STRONG_GAME_CONTEXT | frozenset(_CFG.get("ext_game_context_extra") or ())
AMBIGUOUS_SIGNALS: frozenset[str] = game_knowledge.AMBIGUOUS | frozenset(_CFG.get("ambiguous_signals_extra") or ())
ALWAYS_CLEAR_ACRONYMS: frozenset[str] = frozenset(_CFG.get("always_clear_acronyms") or ())
SHORT_CONTEXT_ACRONYMS: frozenset[str] = frozenset(_CFG.get("short_context_acronyms") or ())


def _split_binary_subphrases(parts: list[str]) -> list[str]:
    if len(parts) != 2:
        return []
    lw, rw = parts[0].split(), parts[1].split()
    if len(lw) >= 2 and len(rw) == 1:
        return [parts[0], f"{' '.join(lw[:-1])} {rw[0]}"]
    if len(lw) == 1 and len(rw) >= 2:
        return [f"{lw[0]} {' '.join(rw[1:])}", parts[1]]
    return [p for p in parts if len(p.split()) >= 2]


def _decompose_term_signals(term: str) -> list[str]:
    out: list[str] = []
    no_paren = re.sub(r"\s+", " ", PAREN_RE.sub("", term)).strip(" -/:")
    if no_paren and no_paren != term:
        out.append(no_paren)
    for match in PAREN_RE.findall(term):
        inner = match[1:-1].strip()
        if inner and not inner.lower().startswith(("e.g.", "for ", "so ")):
            for seg in re.split(r"[,;/]", inner):
                clean = seg.strip()
                if len(clean.split()) >= 2 and not clean.lower().startswith(("e.g.", "for ", "so ")):
                    out.append(clean)
    if " / " in no_paren:
        parts = [p.strip() for p in no_paren.split(" / ") if p.strip()]
        head = parts[-1].split()[-1] if parts and len(parts[-1].split()) >= 2 else ""
        for idx_p, part in enumerate(parts):
            if len(part.split()) >= 2:
                out.append(part)
            elif head and idx_p < len(parts) - 1 and len(part) >= 3:
                out.append(f"{part} {head}")
    if " & " in no_paren:
        out.extend(_split_binary_subphrases([p.strip() for p in no_paren.split(" & ") if p.strip()]))
    if re.search(r"\bvs\.?\b", no_paren, re.I):
        out.extend(_split_binary_subphrases([p.strip() for p in re.split(r"\s+vs\.?\s+", no_paren, flags=re.I) if p.strip()]))
    return out


def _resolve_vocab_dir(root: Path) -> Path:
    candidate = root / "studio/vocabulary"
    return candidate if (candidate / "core_gamedev_ext.tsv").is_file() else VOCAB_DIR


def _split_symptoms(raw: str) -> list[str]:
    text = raw or ""
    return [s.strip() for s in text.split("|" if "|" in text else ",") if s.strip()]


def _load_tsv(path: Path) -> tuple[dict[str, Any], ...]:
    if not path.is_file():
        return ()
    entries: list[dict[str, Any]] = []
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            group = (row.get("group") or "G13").strip()
            item = {k: (row.get(k) or "").strip() for k in ("subgroup", "term", "plain_english", "example_prompt", "guidance", "tradeoff", "test", "source", "extends_core_term")}
            item.update({
                "pack_id": (row.get("pack_id") or "gamedev_ext").strip(), "group": group,
                "roles": [r for r in (row.get("roles") or "").split() if r],
                "skills": [s for s in (row.get("skills") or "").split() if s],
                "genres": [g.strip() for g in (row.get("genres") or "all").split(",") if g.strip()],
                "aliases": [a.strip() for a in (row.get("aliases") or "").split(",") if a.strip()],
                "symptoms": _split_symptoms(row.get("symptoms") or ""),
                "reference_pack": GROUP_PACK_FILES.get(group, GROUP_PACK_FILES["G13"]),
            })
            entries.append(item)
    return tuple(entries)


@cache
def load_pack_entries(root: Path = REPO_ROOT) -> tuple[dict[str, Any], ...]:
    vdir = _resolve_vocab_dir(root)
    return _load_tsv(vdir / "core_gamedev_ext.tsv") + _load_tsv(vdir / "production_engineering.tsv")


def collect_unified_entries(root: Path = REPO_ROOT) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    pack_entries = list(load_pack_entries(root))
    extended_core_norms = {
        vm.normalize(ext_name)
        for item in pack_entries
        for ext_name in vm.split_extends(item.get("extends_core_term", ""))
    }
    pack_term_norms = {vm.normalize(item["term"]) for item in pack_entries}
    by_group: dict[str, list[dict[str, Any]]] = {g: [] for g in GROUP_PACK_FILES}
    all_entries: list[dict[str, Any]] = []
    for item in pack_entries:
        by_group.setdefault(item["group"], []).append(item)
        all_entries.append(item)
    for core_item in game_knowledge.catalogue():
        nk = vm.normalize(core_item["term"])
        if nk in extended_core_norms or nk in pack_term_norms:
            continue
        cat = core_item["category"]
        if cat == "Responsiveness and multiplayer":
            group_code = "G10" if "netcode_backend_engineer" in core_item["roles"] else "G09"
        else:
            group_code = CORE_CATEGORY_TO_GROUP.get(cat, "G06")
        rec = {
            "pack_id": "core_309",
            "group": group_code,
            "subgroup": f"Studio Core ({cat})",
            "term": core_item["term"],
            "roles": list(core_item["roles"]),
            "skills": list(core_item["skills"]),
            "genres": list(core_item["genres"]),
            "aliases": list(core_item["aliases"]),
            "symptoms": list(core_item["symptoms"]),
            "plain_english": core_item["guidance"],
            "example_prompt": f"Address {core_item['term']} so the player sees clean results verified by: {core_item['test']}.",
            "guidance": core_item["guidance"],
            "tradeoff": core_item["tradeoff"],
            "test": core_item["test"],
            "source": core_item["source"],
            "extends_core_term": "",
            "reference_pack": GROUP_PACK_FILES[group_code],
        }
        by_group.setdefault(group_code, []).append(rec)
        all_entries.append(rec)
    return by_group, all_entries


def _inherit_core_signals(
    item: dict[str, Any],
    term_norm: str,
    core_by_norm: dict[str, dict[str, Any]],
    ext_owners: dict[str, list[dict[str, Any]]],
    primary_ext_owner: dict[str, str],
    all_own_terms: set[str],
    own_aliases_by_term: dict[str, set[str]],
    swapped_pairs: set[tuple[str, str]],
) -> tuple[list[str], list[str]]:
    raw_aliases = [a for a in item["aliases"] if (term_norm, vm.normalize(a)) not in swapped_pairs]
    raw_symptoms = list(item["symptoms"])
    for ext_name in vm.split_extends(item.get("extends_core_term", "")):
        ext_norm = vm.normalize(ext_name)
        core_row = core_by_norm.get(ext_norm)
        if not core_row:
            continue
        siblings = ext_owners.get(ext_norm, ())
        is_primary = len(siblings) == 1 or primary_ext_owner.get(ext_norm) == item["term"]
        if is_primary:
            core_term_norm = vm.normalize(core_row["term"])
            if core_term_norm not in all_own_terms or core_term_norm == term_norm:
                raw_aliases.append(core_row["term"])
            raw_symptoms.extend(core_row["symptoms"])
        for core_alias in core_row["aliases"]:
            ca_norm = vm.normalize(core_alias)
            if (ext_norm, ca_norm) in swapped_pairs or (ca_norm in all_own_terms and ca_norm != term_norm):
                continue
            if len(ca_norm) <= 3 and not is_primary:
                continue
            if len(siblings) == 1:
                raw_aliases.append(core_alias)
                continue
            if any(ca_norm in own_aliases_by_term[s["term"]] for s in siblings if s["term"] != item["term"]):
                continue
            ca_toks = set(ca_norm.split())
            best_sib = max(
                siblings,
                key=lambda s: (
                    ca_norm in own_aliases_by_term[s["term"]],
                    len(ca_toks & set(vm.normalize(s["term"]).split())),
                    s["term"] == primary_ext_owner.get(ext_norm),
                ),
            )
            if best_sib["term"] == item["term"]:
                raw_aliases.append(core_alias)
    return raw_aliases, raw_symptoms


@cache
def _compiled_runtime(root: Path = REPO_ROOT) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    vdir = _resolve_vocab_dir(root)
    patterns = load_symptom_patterns(vdir / "symptom_patterns.json")
    cfg = patterns.get("matcher_config") or {}
    _, all_entries = collect_unified_entries(root)
    core_by_norm = {vm.normalize(c["term"]): c for c in game_knowledge.catalogue()}
    swapped_overrides = list(patterns.get("swapped_core_alias_overrides") or [])
    swapped_pairs = vm.swapped_alias_pairs({"swapped_core_alias_overrides": swapped_overrides})

    ext_owners: dict[str, list[dict[str, Any]]] = {}
    for item in all_entries:
        for ext_name in vm.split_extends(item.get("extends_core_term", "")):
            ext_owners.setdefault(vm.normalize(ext_name), []).append(item)

    primary_ext_owner = {
        ext_norm: max(
            owners,
            key=lambda it: (
                vm.normalize(it["term"]) == ext_norm,
                len(set(ext_norm.split()) & set(vm.normalize(it["term"]).split())),
                it["pack_id"] == "core_enrichment",
            ),
        )["term"]
        for ext_norm, owners in ext_owners.items()
    }
    all_own_terms = {vm.normalize(it["term"]) for it in all_entries}
    own_aliases_by_term = {
        it["term"]: {vm.normalize(a) for a in it["aliases"] if (vm.normalize(it["term"]), vm.normalize(a)) not in swapped_pairs}
        for it in all_entries
    }
    all_explicit_aliases = {a for als in own_aliases_by_term.values() for a in als}
    decomp_owners: dict[str, set[str]] = {}
    for it in all_entries:
        for sub in _decompose_term_signals(it["term"]):
            sn = vm.normalize(sub)
            if sn not in STOP_SUBPHRASES and (sn in ALWAYS_CLEAR_ACRONYMS or len(sn) >= 4):
                decomp_owners.setdefault(sn, set()).add(it["term"])

    compact_entries: list[dict[str, Any]] = []
    full_by_term: dict[str, dict[str, Any]] = {}
    for item in all_entries:
        full_by_term[item["term"]] = item
        term_norm = vm.normalize(item["term"])
        raw_aliases, raw_symptoms = _inherit_core_signals(
            item, term_norm, core_by_norm, ext_owners, primary_ext_owner,
            all_own_terms, own_aliases_by_term, swapped_pairs,
        )
        decomp_sigs = [
            sn
            for sub in _decompose_term_signals(item["term"])
            if (sn := vm.normalize(sub)) in decomp_owners
            and len(decomp_owners[sn]) == 1
            and (sn not in all_own_terms or sn == term_norm)
            and (sn not in all_explicit_aliases or sn in own_aliases_by_term[item["term"]])
            and (term_norm, sn) not in swapped_pairs
        ]
        base_sigs = [vm.normalize(x) for x in [item["term"], *raw_aliases]] + decomp_sigs
        sym_sigs = [n for x in raw_symptoms if 2 <= len((n := vm.normalize(x)).split()) <= 7]
        compact_entries.append({
            "pack_id": item["pack_id"], "group": item["group"], "term": item["term"],
            "roles": item["roles"], "plain_english": item["plain_english"],
            "reference_pack": item["reference_pack"], "extends_core_term": item.get("extends_core_term", ""),
            "signals": list(dict.fromkeys(s for s in (*base_sigs, *sym_sigs) if len(s) >= 2)),
        })

    ret_cfg = patterns.get("retrieval_config") or {}
    ret_idf, ret_avg = vr.compile_retrieval_index(all_entries, compact_entries, ret_cfg, dict(cfg.get("irregular_lemmas") or {}))
    merged_verbatims = {vm.normalize(a) for a in (cfg.get("merged_verbatim_aliases") or ())}
    gamedev_ext_count = sum(1 for e in all_entries if e["pack_id"] in ("gamedev_ext", "core_enrichment"))
    merged_hits = sum(1 for a in merged_verbatims if any(a in own_aliases_by_term[e["term"]] for e in all_entries if e["pack_id"] in ("gamedev_ext", "core_enrichment")))
    index_doc: dict[str, Any] = {
        "schema_version": "1.1.0",
        "counts": {
            "total_unified": len(all_entries),
            "core_309_total": len(core_by_norm),
            "core_309_preserved_unique": sum(1 for e in all_entries if e["pack_id"] == "core_309"),
            "gamedev_ext_pack": gamedev_ext_count,
            "verbatim_gamedev_total": gamedev_ext_count + merged_hits,
            "production_eng_pack": sum(1 for e in all_entries if e["pack_id"] == "production_eng"),
        },
        "group_files": GROUP_PACK_FILES,
        "ambiguous_signals": sorted(AMBIGUOUS_SIGNALS),
        "always_clear_acronyms": sorted(ALWAYS_CLEAR_ACRONYMS),
        "short_context_acronyms": sorted(SHORT_CONTEXT_ACRONYMS),
        "strong_game_context_tokens": sorted(STRONG_GAME_CONTEXT),
        "strict_game_override_tokens": sorted(STRICT_GAME_OVERRIDES),
        "strict_game_override_phrases": sorted(set(cfg.get("strict_game_override_phrases") or ())),
        "game_context_tokens": sorted(EXT_GAME_CONTEXT),
        "non_game_domain_tokens": sorted(set(patterns.get("non_game_domain_tokens") or ())),
        "non_game_domain_phrases": sorted(set(patterns.get("non_game_domain_phrases") or ())),
        "irregular_lemmas": dict(cfg.get("irregular_lemmas") or {}),
        "swapped_core_alias_overrides": swapped_overrides,
        "context_rules": patterns.get("context_rules") or [],
        "symptom_rules": vr.compile_symptom_prefilters(patterns.get("symptom_rules") or []),
        "signal_context_guards": patterns.get("signal_context_guards") or {},
        "verb_inflection_guards": patterns.get("verb_inflection_guards") or {},
        "disambiguation_guards": patterns.get("disambiguation_guards") or {},
        "guard_config": patterns.get("guard_config") or {},
        "retrieval_config": ret_cfg,
        "retrieval_idf": ret_idf,
        "retrieval_avg": ret_avg,
        "negative_non_game_patterns": patterns.get("negative_non_game_patterns") or [],
        "narrative_prose_patterns": patterns.get("narrative_prose_patterns") or [],
        "narrative_prose_tech_overrides": sorted(set(patterns.get("narrative_prose_tech_overrides") or ())),
        "narrative_prose_tech_override_phrases": sorted(set(patterns.get("narrative_prose_tech_override_phrases") or ())),
        "entries": compact_entries,
    }
    return index_doc, full_by_term


def build_vocab_index(root: Path = REPO_ROOT) -> dict[str, Any]:
    return _compiled_runtime(root.resolve())[0]


def translate(prompt: str, *, root: Path = REPO_ROOT, audience: str = "cannot_read_code", limit: int = 8) -> dict[str, Any]:
    prompt_clean = (prompt or "").strip()
    resolved_root = root.resolve()
    index_doc, full_by_term = _compiled_runtime(resolved_root)
    patterns = load_symptom_patterns(_resolve_vocab_dir(resolved_root) / "symptom_patterns.json")
    tmpl = patterns.get("owner_report_template") or {}
    norm_audience = "technical" if audience == "technical" else str(tmpl.get("audience_mode") or "cannot_read_code")
    match = vm.match_prompt(prompt_clean, index_doc, limit=limit)
    concepts = [{**full_by_term[e["term"]], "matched": e.get("matched", e["term"])} for e in match["entries"] if e["term"] in full_by_term]
    payload: dict[str, Any] = {
        "schema_version": "1.1.0", "prompt": prompt_clean, "owner_audience_mode": norm_audience,
        "delivery_style": "engineering_spec_and_verification_gates" if norm_audience == "technical" else "plain_english_4part_no_code_dump",
        "detected_concepts": concepts, "reference_packs_to_load": match["reference_packs_to_load"],
        "plain_english_summary": " | ".join(f"{c['term']}: {c['plain_english']}" for c in concepts[:3]),
        "non_game_filtered": bool(match["non_game_filtered"]),
        "non_game_confidence": str(match.get("non_game_confidence") or ("high" if match["non_game_filtered"] else "none")),
    }
    if norm_audience == "technical":
        payload["technical_summary"] = " | ".join(f"{c['term']} [{', '.join(c['roles'])}] -> {c['guidance']}" for c in concepts[:3])
        payload["recommended_roles"] = list(dict.fromkeys(r for c in concepts for r in c["roles"]))
        payload["recommended_skills"] = list(dict.fromkeys(s for c in concepts for s in c["skills"]))
    else:
        payload["owner_report_sections"] = [str(sec.get("heading", "")) for sec in (tmpl.get("sections") or ()) if sec.get("heading")]
        groups = {c["group"] for c in concepts}
        vdb, ltp = tmpl.get("visual_decision_board") or {}, tmpl.get("live_tuning_panel") or {}
        if groups & set(vdb.get("trigger_groups") or ()):
            payload["visual_decision_board"] = {
                "bind_host": vdb.get("bind_host", "127.0.0.1"), "port": vdb.get("port", 5090),
                "security_invariants": list(vdb.get("security_invariants") or ()),
            }
        if groups & set(ltp.get("trigger_groups") or ()):
            payload["live_tuning_panel"] = {"build_guard": ltp.get("build_guard", ""), "example_controls": list(ltp.get("example_controls") or ())}
    return payload


def format_translation_markdown(payload: dict[str, Any]) -> str:
    concepts = payload.get("detected_concepts") or []
    audience = payload.get("owner_audience_mode", "cannot_read_code")
    is_tech = audience == "technical"
    lines = [
        "# Technical Concept & Specialist Specification" if is_tech else "# Autonomous Non-Coder Concept Translation",
        "",
        f"- **Audience Mode**: `{audience}`",
        f"- **Delivery Style**: `{payload.get('delivery_style', '')}`",
        f"- **Detected Concepts**: `{len(concepts)}`",
    ]
    if is_tech and (roles := payload.get("recommended_roles")):
        lines.append("- **Owning Roles**: " + ", ".join(f"`{r}`" for r in roles))
    if is_tech and (skills := payload.get("recommended_skills")):
        lines.append("- **Bound Skills**: " + ", ".join(f"`{s}`" for s in skills))
    if packs := payload.get("reference_packs_to_load"):
        lines.append("- **On-Demand Reference Packs**: " + ", ".join(f"`{p}`" for p in packs))
    if not concepts:
        return "\n".join(lines + ["", "No game-development concepts detected in this prompt."]) + "\n"

    lines.extend(["", "## Engineering Specifications & Verification Gates" if is_tech else "## Decoded Concepts (Plain-English Glossary)", ""])
    for item in concepts:
        roles = ", ".join(f"`{r}`" for r in item["roles"])
        lines.append(f"### {item['term']} (`{item['group']}` · `{item['pack_id']}`)")
        if is_tech:
            rows = (
                ("Matched Signal", f"`{item.get('matched', item['term'])}`"), ("Owning Roles", roles),
                ("Bound Skills", ", ".join(f"`{s}`" for s in item["skills"])), ("Engineering Guidance", item["guidance"]),
                ("Tradeoff", item["tradeoff"]), ("Verification Gate", item["test"]), ("Source", f"`{item['source']}`"),
            )
        else:
            rows = (
                ("Plain English", item["plain_english"]), ("Owning Specialists", roles),
                ("Reusable Prompt", item["example_prompt"]), ("Verification", item["test"]),
            )
        lines.extend(f"- **{label}**: {val}" for label, val in rows)
        lines.append("")
    if not is_tech and (report_sections := payload.get("owner_report_sections")):
        lines.extend(["## Owner Report Structure (4-Part Plain English)", ""])
        lines.extend(f"- {sec}" for sec in report_sections)
        lines.append("")
    return "\n".join(lines)
