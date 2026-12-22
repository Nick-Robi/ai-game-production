from __future__ import annotations

from functools import cache, lru_cache
import json
from pathlib import Path
import re
from typing import Any

WORD_RE = re.compile(r"[a-z0-9]+")
DEF_PREFIX_RE = re.compile(
    r"^(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?"
    r"(?:what(?:\s+is|\s+are|\s+s)(?:\s+(?:the\s+(?:meaning|definition)\s+of|meant\s+by|the\s+deal\s+with))?"
    r"|what\s+(?:does|do)|how\s+(?:does|do)|(?:eli5|explain\s+like\s+i(?:\s+m|\s+am)\s+(?:5|five))(?:\s+what)?"
    r"|(?:i\s+)?(?:keep\s+hearing|heard|been\s+hearing)\s+about"
    r"|(?:define|explain|tell\s+me(?:\s+about)?|help\s+me\s+understand)(?:\s+to\s+me)?(?:\s+what)?"
    r"|(?:(?:quick|brief|simple|short)\s+)?(?:the\s+)?(?:meaning|definition|explanation)\s+of)\s+(.+)$"
)
DEF_SUFFIX_RE = re.compile(
    r"\s+(?:mean|means|work|works|do|is|are|to\s+me|like\s+i(?:\s+m|\s+am)\s+(?:5|five)"
    r"|what\s+(?:is|are|does|do)\s+(?:it|that|this|they)(?:\s+(?:mean|do|work))?"
    r"|how\s+(?:does|do)\s+(?:it|that|this|they)\s+work"
    r"|in\s+(?:(?:my|our|the|a)\s+)?(?:game|games|gamedev|game\s+dev|game\s+development|unity|unreal|godot|3d|shaders?)"
    r"|for\s+(?:my|our|a)\s+game)$"
)
DEF_ARTICLE_RE = re.compile(r"^(?:a|an|the)\s+")
GAME_MAP_RE = re.compile(r"\b([a-z0-9-]+)\s+map\b")
GAME_STAGE_RE = re.compile(r"\b([a-z0-9-]+)\s+stage\b")
GAME_MODE_RE = re.compile(r"\b([a-z0-9-]+)\s+mode\b")
GAME_PROP_SCENE_RE = re.compile(r"\b(?:prop|props|scene)\b")
FPS_PHRASE_RE = re.compile(r"\bframes?\s+per\s+second\b")
CANVAS_RE = re.compile(r"\bcanvas\b")
PARTICIPLE_CLAUSE_RE = re.compile(r",\s+[a-z]{3,}ing\b")
PAIR_SPECS: tuple[tuple[str, tuple[str, str, str, str]], ...] = (
    ("bvh", ("physics_tokens", "graphics_tokens", "physics_term", "graphics_term")),
    ("instancing", ("network_tokens", "rendering_tokens", "network_term", "rendering_term")),
    ("rubber_banding", ("network_tokens", "difficulty_tokens", "network_term", "difficulty_term")),
)


@cache
def compile_regex(pattern: str, flags: int = re.I) -> re.Pattern[str]:
    return re.compile(pattern, flags)


@cache
def _load_default_data() -> tuple[dict[str, Any], tuple[str, ...]]:
    root = Path(__file__).resolve().parents[1]
    for rel in (
        "studio/vocabulary/vocab_index.json", ".agents/skills/mm-terminology/references/vocab_index.json",
        "mm-terminology/references/vocab_index.json", "studio/vocabulary/symptom_patterns.json",
        "vocabulary/symptom_patterns.json",
    ):
        if (path := root / rel).is_file():
            doc = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(cfg := doc.get("guard_config"), dict) and cfg:
                return cfg, tuple(doc.get("negative_non_game_patterns") or ())
    return {}, ()


def _cfg(index: dict[str, Any] | None) -> dict[str, Any]:
    raw = index.get("guard_config") if index is not None else None
    return raw if isinstance(raw, dict) and raw else _load_default_data()[0]


def _any_re(patterns: list[str] | tuple[str, ...], text: str) -> bool:
    return any(compile_regex(pat).search(text) for pat in patterns)


def _tset(cfg: dict[str, Any], key: str) -> set[str]:
    return set(cfg.get(key) or ())


def _hit(cfg: dict[str, Any], key: str, text: str) -> bool:
    return _any_re(cfg.get(key) or (), text)


def _match_pat(cfg: dict[str, Any], key: str, text: str) -> bool:
    return bool((pat := cfg.get(key) or "") and compile_regex(pat).search(text))


@lru_cache(maxsize=2048)
def normalize(text: str) -> str:
    raw = re.sub(r"\bforward\+", "forward plus", (text or "").casefold())
    return re.sub(r"\bwi fi\b", "wifi", " ".join(WORD_RE.findall(raw))).replace("colour", "color")


def extract_def_target(query: str, by_norm: dict[str, Any]) -> str:
    if not (match := DEF_PREFIX_RE.match(query)):
        return ""
    raw = trimmed = match.group(1).strip()
    for _ in range(2):
        nxt = DEF_SUFFIX_RE.sub("", trimmed).strip()
        if not nxt or nxt == trimmed:
            break
        trimmed = nxt
    cands = list(dict.fromkeys(c for b in (raw, trimmed) for c in (b, DEF_ARTICLE_RE.sub("", b)) if c))
    return next((c for c in cands if c in by_norm), cands[-1] if cands else "")


def is_hard_non_game_prompt(prompt_lower: str, index: dict[str, Any] | None = None) -> bool:
    pats = index.get("negative_non_game_patterns") if index is not None else None
    return _any_re(pats or _load_default_data()[1], prompt_lower)


def has_legal_trademark(prompt_lower: str, index: dict[str, Any] | None = None) -> bool:
    lg = _cfg(index).get("licensing_guards") or {}
    if not _match_pat(lg, "trademark_pattern", prompt_lower):
        return False
    if _match_pat(lg, "trademark_strong_legal_pattern", prompt_lower):
        return True
    return not _any_re(lg.get("trademark_idiom_patterns") or (), prompt_lower)


def _has_external_creator_work(prompt_lower: str, lg: dict[str, Any]) -> bool:
    if not (pat := lg.get("external_creator_work_pattern") or ""):
        return False
    staff_re = compile_regex(sp) if (sp := lg.get("internal_staff_prefix_pattern") or "") else None
    return any(
        not (staff_re and staff_re.search(prompt_lower[max(0, m.start() - 40):m.start()]))
        for m in compile_regex(pat).finditer(prompt_lower)
    )


def is_licensing_clearance_prompt(
    prompt_lower: str, index: dict[str, Any] | None = None, *, raw_prompt: str = "",
) -> bool:
    _ = raw_prompt
    lg, p = _cfg(index).get("licensing_guards") or {}, prompt_lower
    if not lg:
        return False
    if _match_pat(lg, "clearance_action_pattern", p) and (
        _hit(lg, "explicit_third_party_ip_patterns", p)
        or _match_pat(lg, "third_party_source_or_cover_pattern", p)
        or _has_external_creator_work(p, lg)
        or (_match_pat(lg, "bare_sample_media_pattern", p) and not _match_pat(lg, "internal_ownership_pattern", p))
    ):
        return True
    return (
        (_match_pat(lg, "strict_legal_pattern", p) and _match_pat(lg, "ip_asset_noun_pattern", p))
        or (_match_pat(lg, "licence_legal_pattern", p) and _match_pat(lg, "licence_context_pattern", p))
    )


def _has_product_or_genre_frame(prompt_lower: str, cfg: dict[str, Any]) -> bool:
    if _hit(cfg, "non_game_sim_patterns", prompt_lower) or _hit(cfg, "non_game_port_or_build_patterns", prompt_lower):
        return False
    return _hit(cfg, "game_product_frame_patterns", prompt_lower)


def has_game_container_or_web_signal(
    prompt_lower: str, words: set[str], padded: str = "", index: dict[str, Any] | None = None,
) -> bool:
    cfg, p = _cfg(index), prompt_lower
    t = lambda k: _tset(cfg, k)
    if _hit(cfg, "game_host_patterns", p):
        return True
    ng_web, ng_vid = _hit(cfg, "non_game_web_biz_patterns", p), _hit(cfg, "non_game_video_patterns", p)
    if not ng_web:
        if _has_product_or_genre_frame(p, cfg) or FPS_PHRASE_RE.search(p) or (words & t("web_game_tech_tokens")):
            return True
        if not ng_vid:
            if not _hit(cfg, "non_game_everyday_patterns", p) and _hit(cfg, "story_frame_patterns", p):
                return True
            is_br = bool(words & t("consumer_browser_tokens")) or _hit(cfg, "consumer_browser_patterns", p)
            aud_hit = bool(words & t("web_audio_focus_nouns")) and bool(words & t("web_audio_focus_triggers"))
            if is_br and (bool(words & t("web_game_only_cues")) or aud_hit):
                return True
            c_hit = CANVAS_RE.search(p) and (words & t("canvas_runtime_cues"))
            if c_hit and not _hit(cfg, "physical_canvas_patterns", p):
                return True
    if GAME_PROP_SCENE_RE.search(p) and (words & t("prop_scene_tech_cues")):
        return True
    map_rt = t("web_game_only_cues") - {"map", "stage", "mode"}
    map_ng = ng_web or _hit(cfg, "non_game_map_context_patterns", p)
    ng_map, ng_stage = t("non_game_map_modifiers"), t("non_game_stage_modifiers")
    if (
        (not _hit(cfg, "read_real_map_patterns", p) and not (map_ng and not (words & map_rt))
         and any(m.group(1) not in ng_map for m in GAME_MAP_RE.finditer(p)))
        or any(m.group(1) not in ng_stage for m in GAME_STAGE_RE.finditer(p))
    ):
        return True
    g_m, ng_m, m_c = t("game_mode_modifiers"), t("non_game_mode_modifiers"), t("mode_game_runtime_cues")
    return any((mod := m.group(1)) in g_m or (mod not in ng_m and bool(words & m_c)) for m in GAME_MODE_RE.finditer(p))


def _effective_strict_override_hits(
    prompt_lower: str, words: set[str], strict_tokens: set[str], cfg: dict[str, Any],
) -> set[str]:
    hits = words & strict_tokens
    for tok, key in (
        ("level", "non_game_level_patterns"), ("sim", "non_game_sim_patterns"), ("steam", "non_game_steam_patterns"),
        ("builder", "non_game_builder_patterns"), ("player", "non_game_player_patterns"),
    ):
        if tok in hits and _hit(cfg, key, prompt_lower):
            hits -= {tok}
    web_sh = {"viewport", "render", "rendering", "animation", "animations"}
    return hits - web_sh if ((hits & web_sh) and _hit(cfg, "non_game_web_biz_patterns", prompt_lower)) else hits


def non_game_confidence(prompt_lower: str, words: set[str], index: dict[str, Any], padded: str = "") -> str:
    if is_hard_non_game_prompt(prompt_lower, index):
        return "high"
    cfg, pad = _cfg(index), padded or f" {normalize(prompt_lower)} "
    strict_tokens = set(index.get("strict_game_override_tokens") or index.get("strong_game_context_tokens") or ())
    if (
        _effective_strict_override_hits(prompt_lower, words, strict_tokens, cfg)
        or any(f" {ph} " in pad for ph in (index.get("strict_game_override_phrases") or ()))
        or has_game_container_or_web_signal(prompt_lower, words, pad, index)
    ):
        return "none"
    map_rt = _tset(cfg, "web_game_only_cues") - {"map", "stage", "mode"}
    high_keys = ("non_game_web_biz_patterns", "non_game_video_patterns", "non_game_everyday_patterns")
    if (
        (_hit(cfg, "non_game_map_phrase_patterns", prompt_lower) and not (words & map_rt))
        or any(_hit(cfg, k, prompt_lower) for k in high_keys)
        or any(f" {ph} " in pad for ph in (index.get("non_game_domain_phrases") or ()))
        or bool(words & _tset(cfg, "high_conf_non_game_tokens"))
    ):
        return "high"
    soft = _tset(cfg, "soft_non_game_tokens") | _tset(cfg, "web_framework_tokens")
    soft |= _tset(index, "non_game_domain_tokens")
    return "low" if ((words & soft) or _hit(cfg, "consumer_browser_patterns", prompt_lower)) else "none"


def is_non_game_prompt(prompt_lower: str, words: set[str], index: dict[str, Any], padded: str = "") -> bool:
    return non_game_confidence(prompt_lower, words, index, padded) != "none"


def _is_bare_narrative_prose(prompt_lower: str, words: set[str], cfg: dict[str, Any]) -> bool:
    if "?" in prompt_lower or len(words) < 5 or (words & _tset(cfg, "present_or_conditional_tokens")):
        return False
    np_hits, past_hits = words & _tset(cfg, "non_prose_intent_tokens"), words & _tset(cfg, "narrative_past_verbs")
    sensory_past = _tset(cfg, "bare_prose_sensory_past")
    if np_hits:
        return (
            np_hits <= {"i", "my", "me"} and "i" in words and len(words) >= 7
            and (len(past_hits) >= 2 or (bool(past_hits) and bool(words & sensory_past)))
        )
    pronouns = _tset(cfg, "narrative_pronouns")
    if past_hits:
        return bool(words & pronouns) or len(past_hits) >= 2 or (len(words) >= 6 and bool(words & sensory_past))
    pres_hits = words & _tset(cfg, "narrative_present_verbs")
    if pres_hits and len(words) >= 7:
        sensory_pres = _tset(cfg, "bare_prose_sensory_present")
        return (
            (bool(words & pronouns) and (len(pres_hits) >= 2 or bool(words & sensory_pres)))
            or (len(pres_hits) >= 2 and bool(words & {"while", "as", "and"}))
            or (bool(words & sensory_pres) and bool(PARTICIPLE_CLAUSE_RE.search(prompt_lower)))
        )
    return False


def is_narrative_prose(prompt_lower: str, words: set[str], index: dict[str, Any], padded: str) -> bool:
    if _any_re(index.get("narrative_prose_patterns") or (), prompt_lower):
        return not (
            (words & set(index.get("narrative_prose_tech_overrides") or ()))
            or any(f" {ph} " in padded for ph in (index.get("narrative_prose_tech_override_phrases") or ()))
        )
    return _is_bare_narrative_prose(prompt_lower, words, _cfg(index))


def filter_legitimate_staging_owners(
    selected_roles: list[str], rationale_by_role: dict[str, list[str]],
    prompt_lower: str, index: dict[str, Any] | None = None,
) -> list[str]:
    if is_hard_non_game_prompt(prompt_lower, index):
        return []
    has_c = has_game_container_or_web_signal(prompt_lower, set(normalize(prompt_lower).split()), index=index)
    kws = set(_cfg(index).get("staging_game_owner_keywords") or ())
    return [
        rid for rid in selected_roles
        if any(
            h.startswith("explicit:") or h in kws or (has_c and not h.startswith("skill:"))
            for h in (rationale_by_role.get(rid) or ())
        )
    ]


def _apply_pair(
    key: str, words: set[str], guard: dict[str, Any], spec: tuple[str, str, str, str],
    forced: list[str], suppressed: set[str],
) -> None:
    ak, bk, atk, btk = spec
    asup, bsup = tuple(guard.get("suppress_a") or ()), tuple(guard.get("suppress_b") or ())
    inst_only = key == "instancing" and "instanced" in words and not (words & {"instancing", "sharding"})
    ah, bh = words & _tset(guard, "instanced_network_tokens" if inst_only else ak), words & _tset(guard, bk)
    if inst_only and not ah and not bh:
        suppressed.update(normalize(x) for x in (*asup, *bsup))
    elif key == "instancing" and "shard" in words and not (words & {"instancing", "instanced", "sharding"}) and not ah:
        suppressed.update(normalize(x) for x in asup)
    elif ah and not bh:
        forced.append(str(guard.get(atk) or (asup[0] if asup else "")))
        suppressed.update(normalize(x) for x in bsup)
    elif bh and not ah:
        forced.append(str(guard.get(btk) or (bsup[0] if bsup else "")))
        suppressed.update(normalize(x) for x in asup)


def apply_disambiguation(
    query: str, words: set[str], prompt_lower: str, guards: dict[str, Any],
    *, has_ctx: bool = False, def_target: str = "",
) -> tuple[list[str], set[str]]:
    forced, suppressed = [], set()
    if words & {"bloom", "blooming", "bloomed", "glare"}:
        bg = guards.get("bloom") or {}
        pos_all, ph_hit = _tset(bg, "positive_tokens"), any(ph in query for ph in (bg.get("positive_phrases") or ()))
        neg, pos = words & _tset(bg, "negative_tokens"), bool((words & pos_all) or ph_hit)
        strong_pos = bool((words & (pos_all - {"glow", "neon"})) or ph_hit)
        is_def = query in {"bloom", "bloom glare"} or def_target in {"bloom", "bloom glare"}
        verb_only = bool(words & {"blooming", "bloomed"}) and "bloom" not in words
        if not is_def and (not pos or (neg and not strong_pos) or (verb_only and not strong_pos)):
            suppressed.update((normalize("Bloom"), normalize("Bloom / glare")))
        elif (words & {"bloom", "blooming", "bloomed"}) and (is_def or pos):
            forced.extend(bg.get("route_on_positive") or ())
    rb_w = {"rubber", "banding"} <= words or {"rubber", "band"} <= words
    triggers = {
        "bvh": "bvh" in words or "bounding volume hierarchy" in query,
        "instancing": bool(words & {"instancing", "instanced", "sharding", "shard"}),
        "rubber_banding": rb_w or bool(words & {"rubberbanding", "rubberband"}),
    }
    for key, spec in PAIR_SPECS:
        if triggers[key]:
            _apply_pair(key, words, guards.get(key) or {}, spec, forced, suppressed)
    if "vision" in words:
        vc = guards.get("vision") or {}
        if any(ph in prompt_lower for ph in (*(vc.get("negative_phrases") or ()), *(vc.get("creative_phrases") or ()))):
            suppressed.update(("hud vs authoritative state parity", "hud ocr numeric readout extraction"))
        elif words & _tset(vc, "cv_tokens"):
            forced.append(str(vc.get("cv_term", "HUD-vs-Authoritative-State Parity")))
    if words & {"panning", "pan"}:
        pg = guards.get("panning") or {}
        is_aud = query == "panning" or def_target == "panning" or bool(words & _tset(pg, "audio_tokens"))
        if not any(ph in prompt_lower for ph in (pg.get("ignore_phrases") or ())) and is_aud:
            forced.append(str(pg.get("audio_term", "Panning")))
        else:
            suppressed.add(normalize("Panning"))
    for gkey, rkey in (("jitter", "network_tokens"), ("rumble", "haptic_tokens"), ("tunneling", "positive_tokens")):
        gd = guards.get(gkey) or {}
        if not (words & _tset(gd, "triggers")) or ({query, def_target} & _tset(gd, "def_forms")):
            continue
        pos_hit, neg_hit = bool(words & _tset(gd, rkey)), bool(words & _tset(gd, "negative_tokens"))
        if not pos_hit or (neg_hit and not (words & {"ccd", "swept", "rigidbody", "timestep", "penetration"})):
            suppressed.update(normalize(t) for t in (gd.get("suppress_terms") or ()))
    aoi_defs = {"area of interest", "area of interest aoi"}
    if "area of interest" in query and query not in aoi_defs and def_target not in aoi_defs:
        ag = guards.get("area_of_interest") or {}
        if not (words & _tset(ag, "network_tokens")) and (not has_ctx or bool(words & _tset(ag, "map_marker_tokens"))):
            suppressed.add(normalize("Area of Interest (AOI)"))
    return forced, suppressed
