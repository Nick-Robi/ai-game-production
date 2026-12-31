from __future__ import annotations

from functools import cache
from pathlib import Path
import re
from typing import Any

from scripts import vocab_guards as vg, vocab_translator as vt

CUSTOM_SPECIALIST_VOCAB_CAP = 1


@cache
def _rcfg() -> dict[str, Any]:
    return dict(vt.load_symptom_patterns(vt.SYMPTOM_PATTERNS_JSON).get("routing_config") or {})


def _tuple(key: str) -> tuple[str, ...]:
    return tuple(_rcfg().get(key) or ())


def _has_commercial_rights(prompt_lower: str) -> bool:
    pat = str(_rcfg().get("commercial_rights_pattern") or "")
    return bool(pat and vg.compile_regex(pat).search(prompt_lower))


def needs_policy_reserve(prompt_lower: str, *, prompt_raw: str = "") -> bool:
    return (
        has_trigger_hit(prompt_lower, _tuple("policy_reserve_triggers"))
        or _has_commercial_rights(prompt_lower)
        or vg.is_licensing_clearance_prompt(prompt_lower, raw_prompt=prompt_raw)
        or vg.has_legal_trademark(prompt_lower)
        or vg._has_legal_copyright(prompt_lower)
    )


def trigger_hits(prompt_lower: str, triggers: tuple[str, ...]) -> list[str]:
    return [
        tok for tok in triggers
        if vg.compile_regex(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", 0).search(prompt_lower)
    ]


def has_trigger_hit(prompt_lower: str, triggers: tuple[str, ...]) -> bool:
    return bool(trigger_hits(prompt_lower, triggers))


def effective_role_keywords(
    base_keywords: dict[str, tuple[str, ...]], prompt_lower: str = "",
) -> dict[str, tuple[str, ...]]:
    cfg = _rcfg()
    deltas: dict[str, list[str]] = cfg.get("role_keyword_deltas") or {}
    ctx_deltas: list[dict[str, Any]] = cfg.get("contextual_role_keyword_deltas") or []
    vision_repl = list(cfg.get("game_director_vision_replacements") or ())
    ctx_by_role: dict[str, list[str]] = {}
    legal_licence = not prompt_lower or vg._has_legal_licence(prompt_lower)
    legal_copyright = not prompt_lower or vg._has_legal_copyright(prompt_lower)
    if prompt_lower:
        for item in ctx_deltas:
            if has_trigger_hit(prompt_lower, tuple(item.get("required_ctx") or ())):
                ctx_by_role.setdefault(str(item["role"]), []).extend(item.get("keywords") or ())
        if vg.has_legal_trademark(prompt_lower):
            ctx_by_role.setdefault("policy_analyst", []).extend(("trademark", "trademarks"))
        if legal_licence:
            ctx_by_role.setdefault("policy_analyst", []).extend(("licence", "licences"))
        if legal_copyright:
            ctx_by_role.setdefault("policy_analyst", []).extend(("copyright", "copyrights", "copyrighted"))
        if _has_commercial_rights(prompt_lower):
            ctx_by_role.setdefault("policy_analyst", []).append("commercially")
    else:
        ctx_by_role.setdefault("policy_analyst", []).extend(("copyright", "copyrights", "copyrighted"))
    merged: dict[str, tuple[str, ...]] = {}
    for role_id, words in base_keywords.items():
        if role_id == "game_director":
            cleaned = [w for w in words if w != "vision"] + vision_repl
        elif role_id == "policy_analyst" and not legal_licence:
            cleaned = [w for w in words if w != "license"]
        else:
            cleaned = list(words)
        extra = [*(deltas.get(role_id) or ()), *(ctx_by_role.get(role_id) or ())]
        if role_id == "ux_researcher" and has_trigger_hit(
            prompt_lower, ("footstep", "footsteps", "gunshot", "gunshots")
        ):
            extra.extend(trigger_hits(prompt_lower, ("headphones", "headphone", "mono mix", "directional audio")))
        merged[role_id] = tuple(dict.fromkeys([*cleaned, *extra]))
    return merged


def all_asset_legal_triggers(base_triggers: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys([*base_triggers, *_tuple("extra_asset_legal_triggers")]))


def all_owner_escalation_triggers(base_triggers: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys([*base_triggers, *_tuple("extra_owner_escalation_triggers")]))


def should_cap_vocab_for_custom_specialist(
    role_id: str, *, role_skill_boosts: dict[str, int] | None, known_roles: set[str] | frozenset[str] | None,
) -> bool:
    if not role_skill_boosts or known_roles is None or role_id in role_skill_boosts:
        return False
    return any(r not in known_roles for r in role_skill_boosts)


def vocabulary_role_boost(
    role_id: str, translation: dict[str, Any], *, is_studio_meta: bool, is_m0_discovery: bool,
    role_skill_boosts: dict[str, int] | None = None, known_roles: set[str] | frozenset[str] | None = None,
) -> tuple[int, list[str]]:
    if is_studio_meta or is_m0_discovery:
        return 0, []
    concepts = [
        item for item in (translation.get("detected_concepts") or [])
        if item.get("pack_id") != "core_309" and role_id in (item.get("roles") or ())
    ]
    if not concepts:
        return 0, []
    boost = max(max(2, 8 - item["roles"].index(role_id) * 2) for item in concepts)
    if should_cap_vocab_for_custom_specialist(role_id, role_skill_boosts=role_skill_boosts, known_roles=known_roles):
        boost = min(boost, CUSTOM_SPECIALIST_VOCAB_CAP)
    return boost, [f"vocab:{item['term']}" for item in concepts[:3]]


def apply_non_game_role_fallback(
    selected_roles: list[str], rationale_by_role: dict[str, list[str]], agents: dict[str, Any],
    *, prompt_lower: str, is_studio_meta: bool, translation: dict[str, Any] | None = None, prompt_raw: str = "",
) -> bool:
    tr = translation or {}
    raw = prompt_raw or str(tr.get("prompt") or "")
    needs_policy = needs_policy_reserve(prompt_lower, prompt_raw=raw)
    if tr.get("non_game_filtered") and not is_studio_meta and not needs_policy and "game_director" in agents:
        kept = vg.filter_legitimate_staging_owners(selected_roles, rationale_by_role, prompt_lower)
        if not kept and tr.get("non_game_confidence") == "low":
            kept = [
                r for r in selected_roles
                if r != "game_director" and any(
                    not h.startswith(("vocab:", "skill:")) for h in (rationale_by_role.get(r) or ())
                )
            ]
        if kept:
            selected_roles[:] = kept
            for rid in [r for r in rationale_by_role if r not in kept]:
                rationale_by_role.pop(rid, None)
            return False
        selected_roles[:] = ["game_director"]
        rationale_by_role.clear()
        rationale_by_role["game_director"] = ["non_game_prompt_fallback"]
        return True
    return False


def reserve_policy_analyst_slot(
    selected_roles: list[str], rationale_by_role: dict[str, list[str]], scores: list[tuple[int, str, list[str]]],
    agents: dict[str, Any], *, prompt_lower: str, is_studio_meta: bool, max_roles: int, prompt_raw: str = "",
) -> None:
    if is_studio_meta or "policy_analyst" not in agents or "policy_analyst" in selected_roles:
        return
    needs_policy = needs_policy_reserve(prompt_lower, prompt_raw=prompt_raw)
    score_map = {rid: (sc, hits) for sc, rid, hits in scores}
    p_score, p_hits = score_map.get("policy_analyst", (0, []))
    if not needs_policy and p_score < 8:
        return
    rationale = p_hits or ["policy_licensing_slot_reserved"]
    if len(selected_roles) >= max(1, max_roles):
        evicted = selected_roles.pop()
        rationale_by_role.pop(evicted, None)
    selected_roles.append("policy_analyst")
    rationale_by_role["policy_analyst"] = rationale


def build_brief_vocabulary_fields(root: Path, objective: str) -> dict[str, Any]:
    translation = vt.translate(objective, root=root)
    return {
        "vocabulary_translation": translation,
        "reference_packs_to_load": translation["reference_packs_to_load"],
        "non_coder_delivery_note": (
            "Internal specialist handoff to production_orchestrator/qa_lead remains full technical Default-FAIL JSON; "
            "owner-facing synthesis must use 4-part plain English (What Changed, Mini-Glossary, How We Verified It, "
            "Next Choice) with screenshots/replays and zero unsolicited code dumps unless requested."
        ),
    }


def _matches_production_signal(query: str, concept: dict[str, Any]) -> bool:
    if concept["group"] != "G13":
        return False
    return concept["matched"].startswith("symptom:") or any(
        query == vg.normalize(label) for label in (*concept["aliases"], *concept["symptoms"])
    )


def _specialist_skill_for_signal(
    query: str, concept: dict[str, Any], role: str, index: dict[str, dict[str, Any]],
) -> str:
    role_skill = role.replace("_", "-")
    words = {w for w in query.split() if len(w) >= 3}
    best: tuple[int, str] = (1, "")
    for skill in concept.get("skills") or ():
        if skill == role_skill:
            continue
        entry = index.get(skill)
        if not entry or entry["source"] != "local_skill" or entry["primary_owner"] != role:
            continue
        hits = len(words & set(entry.get("tokens") or ()))
        if hits > best[0]:
            best = (hits, skill)
    return best[1]


def precise_production_skill(translation: dict[str, Any], index: dict[str, dict[str, Any]]) -> str:
    if translation.get("non_game_filtered"):
        return ""
    query = vg.normalize(translation["prompt"])
    for concept in translation["detected_concepts"]:
        exact_term = query == vg.normalize(concept["term"])
        if not exact_term and not _matches_production_signal(query, concept):
            continue
        for role in concept["roles"]:
            if not exact_term:
                specialist = _specialist_skill_for_signal(query, concept, role, index)
                if specialist:
                    return specialist
            name = role.replace("_", "-")
            entry = index.get(name)
            if entry and entry["source"] == "local_skill" and entry["primary_owner"] == role:
                return name
    return ""


def independent_reviewer(role: str, agents: dict[str, Any], writers: set[str]) -> str:
    for reviewer in agents[role].independent_reviewers:
        if reviewer in agents and reviewer != role and reviewer not in writers:
            return reviewer
    return "owner"


def choose_owner(owners: list[str], primary: str, query: str) -> str:
    requested = re.findall(r"(?<!\w)@([a-z0-9_]+)\b", query.lower())
    return next((role for role in requested if role in owners), primary)
