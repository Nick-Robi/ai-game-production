from __future__ import annotations

from collections.abc import Container, Mapping
from functools import cache, lru_cache
import json
import os
import re

WORD_RE = re.compile(r"[a-z0-9]+")
_DEF_STARTERS = frozenset({
    "can", "could", "would", "please", "what", "how", "eli5", "explain", "i", "keep", "heard", "been",
    "define", "tell", "help", "quick", "brief", "simple", "short", "the", "meaning", "definition", "explanation",
})
_LAZY_RES: dict[str, str] = {
    "DEF_PREFIX_RE": (
        r"^(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?(?:what(?:\s+is|\s+are|\s+s)(?:\s+(?:the\s+(?:meaning"
        r"|definition)\s+of|meant\s+by|the\s+deal\s+with))?|what\s+(?:does|do)|how\s+(?:does|do)|(?:eli5|explain\s+like"
        r"\s+i(?:\s+m|\s+am)\s+(?:5|five))(?:\s+what)?|(?:i\s+)?(?:keep\s+hearing|heard|been\s+hearing)\s+about"
        r"|(?:define|explain|tell\s+me(?:\s+about)?|help\s+me\s+understand)(?:\s+to\s+me)?(?:\s+what)?|(?:(?:quick"
        r"|brief|simple|short)\s+)?(?:the\s+)?(?:meaning|definition|explanation)\s+of)\s+(.+)$"
    ),
    "DEF_SUFFIX_RE": (
        r"\s+(?:mean|means|work|works|do|is|are|to\s+me|like\s+i(?:\s+m|\s+am)\s+(?:5|five)|what\s+(?:is|are|does|do)"
        r"\s+(?:it|that|this|they)(?:\s+(?:mean|do|work))?|how\s+(?:does|do)\s+(?:it|that|this|they)\s+work|in\s+(?:(?:"
        r"my|our|the|a)\s+)?(?:game|games|gamedev|game\s+dev|game\s+development|unity|unreal|godot|3d|2d|shaders?"
        r"|animation|rendering|graphics|lighting|post\s+processing|postprocessing|physics|audio|sound|multiplayer"
        r"|netcode|networking|ai|ui|ux|vfx|camera|design|rigging|modeling|texturing|baking|performance|optimization"
        r"|testing|qa|production|programming|engine|streaming|navigation|pathfinding|level\s+design)|for\s+(?:my|our"
        r"|a)\s+game)$"
    ),
    "DEF_ARTICLE_RE": r"^(?:a|an|the)\s+", "CANVAS_RE": r"\bcanvas\b", "GAME_MAP_RE": r"\b([a-z0-9-]+)\s+map\b",
    "GAME_STAGE_RE": r"\b([a-z0-9-]+)\s+stage\b", "GAME_MODE_RE": r"\b([a-z0-9-]+)\s+mode\b",
    "GAME_PROP_SCENE_RE": r"\b(?:prop|props|scene)\b", "FPS_PHRASE_RE": r"\bframes?\s+per\s+second\b",
    "PARTICIPLE_CLAUSE_RE": r",\s+[a-z]{3,}ing\b", "_FWD_RE": r"\bforward\+", "_WIFI_RE": r"\bwi fi\b",
}
_DATA_PATHS = (
    "studio/vocabulary/vocab_index.json", ".agents/skills/mm-terminology/references/vocab_index.json",
    "mm-terminology/references/vocab_index.json", "studio/vocabulary/symptom_patterns.json",
    "vocabulary/symptom_patterns.json",
)

@cache
def compile_regex(pattern: str, flags: int = re.I) -> re.Pattern[str]:
    return re.compile(pattern, flags)

def _lre(name: str) -> re.Pattern[str]:
    return compile_regex(_LAZY_RES[name], 0)

def __getattr__(name: str) -> object:
    if name in _LAZY_RES:
        return _lre(name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

def is_def_query(query: str) -> bool:
    return bool((p := query.split(None, 1)) and p[0] in _DEF_STARTERS and _lre("DEF_PREFIX_RE").match(query))

def _pre_ok(cs: object, low: str) -> bool:
    if not low.isascii():
        return True
    return all(g[0] in low if len(g) == 1 else any(t in low for t in g) for g in cs)

@cache
def _load_default_data() -> tuple[dict, tuple[str, ...], frozenset[str], tuple[str, ...]]:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for rel in _DATA_PATHS:
        if os.path.isfile(path := os.path.join(root, rel)):
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
            if isinstance(cfg := doc.get("guard_config"), dict) and cfg:
                st = frozenset(doc.get("strict_game_override_tokens") or doc.get("strong_game_context_tokens") or ())
                sp = tuple(doc.get("strict_game_override_phrases") or ())
                return cfg, tuple(doc.get("negative_non_game_patterns") or ()), st, sp
    return {}, (), frozenset(), ()

def _cfg(idx: dict | None) -> dict:
    return r if idx and isinstance(r := idx.get("guard_config"), dict) and r else _load_default_data()[0]

def _pre(idx: dict | None, pre: dict | None = None) -> dict | None:
    return pre if pre is not None else (r if idx and isinstance(r := idx.get("guard_pattern_pre"), dict) else None)

def _any_re(patterns: list[str] | tuple[str, ...] | dict, text: str, pre: dict | None = None) -> bool:
    pre = patterns if isinstance(patterns, dict) else pre
    low = (text if text.islower() else text.lower()) if pre else ""
    for p in patterns:
        if (not (pre and (cs := pre.get(p))) or _pre_ok(cs, low)) and compile_regex(p).search(text):
            return True
    return False

def _tset(cfg: dict, key: str) -> set[str]:
    return set(cfg.get(key) or ())

def _hit(cfg: dict, key: str, text: str, pre: dict | None = None) -> bool:
    return _any_re(cfg.get(key) or (), text, pre)

def _match_pat(cfg: dict, key: str, text: str) -> bool:
    return bool((pat := cfg.get(key) or "") and compile_regex(pat).search(text))

@lru_cache(maxsize=2048)
def normalize(text: str) -> str:
    raw = _lre("_FWD_RE").sub("forward plus", raw) if "forward+" in (raw := (text or "").casefold()) else raw
    j = _lre("_WIFI_RE").sub("wifi", j) if "wi fi" in (j := " ".join(WORD_RE.findall(raw))) else j
    return j.replace("colour", "color") if "colour" in j else j

def extract_def_target(query: str, by_norm: Mapping, signals: Container[str] = frozenset()) -> str:
    if not (p := query.split(None, 1)) or p[0] not in _DEF_STARTERS or not (m := _lre("DEF_PREFIX_RE").match(query)):
        return ""
    raw = trimmed = m.group(1).strip()
    suf_re, art_re = _lre("DEF_SUFFIX_RE"), _lre("DEF_ARTICLE_RE")
    for _ in range(2):
        trimmed = suf_re.sub("", trimmed).strip() or trimmed
    cands = list(dict.fromkeys(c for b in (raw, trimmed) for c in (b, art_re.sub("", b)) if c))
    hit = next((c for c in cands if c in by_norm), next((c for c in cands if c in signals), ""))
    return hit or (cands[-1] if cands else "")

def is_hard_non_game_prompt(prompt_lower: str, index: dict | None = None, pre: object = None) -> bool:
    pats = (index or {}).get("negative_non_game_patterns") or _load_default_data()[1]
    return _any_re(pats, prompt_lower, _pre(index, pre))

def has_legal_trademark(p: str, index: dict | None = None, pre: object = None) -> bool:
    lg = _cfg(index).get("licensing_guards") or {}
    return _match_pat(lg, "trademark_pattern", p) and (
        _match_pat(lg, "trademark_strong_legal_pattern", p)
        or not _any_re(lg.get("trademark_idiom_patterns") or (), p, _pre(index, pre))
    )

def _has_external_creator_work(p: str, lg: dict) -> bool:
    if not (pat := lg.get("external_creator_work_pattern") or ""):
        return False
    sr = compile_regex(sp) if (sp := lg.get("internal_staff_prefix_pattern") or "") else None
    return any(not (sr and sr.search(p[max(0, m.start() - 40):m.start()])) for m in compile_regex(pat).finditer(p))

def _leg(p: str, idx: dict | None, k_leg: str, k_str: str, k_idiom: str) -> bool:
    lg = _cfg(idx).get("licensing_guards") or {}
    return _match_pat(lg, k_leg, p) and (_match_pat(lg, k_str, p) or not _match_pat(lg, k_idiom, p))

def _has_legal_licence(p: str, idx: dict | None = None) -> bool:
    return _leg(p, idx, "licence_legal_pattern", "licence_strong_legal_pattern", "in_game_licence_idiom_pattern")

def _has_legal_copyright(p: str, idx: dict | None = None) -> bool:
    return _leg(p, idx, "copyright_legal_pattern", "copyright_strong_legal_pattern", "in_game_copyright_idiom_pattern")

def _is_ext_proper(span: str, nb: set[str], ig: set[str], *, single_ok: bool = False) -> bool:
    toks = [w.strip(".,?!;:'\"()").removesuffix("'s").removesuffix("\u2019s") for w in span.split()]
    caps = [w for w in toks if len(w) >= 2 and w[0].isupper()]
    return bool(caps) and not (set(caps) & ig) and any(w not in nb for w in caps) and (
        len(caps) >= 2 or (single_ok and caps[0].isalpha() and caps[0][1:].islower())
    )

def _has_explicit_external_source(p: str, raw: str, lg: dict) -> bool:
    opt = lambda k: compile_regex(v) if (v := lg.get(k)) else None
    nb, ig = _tset(lg, "non_brand_capitalized_tokens"), _tset(lg, "in_game_proper_noun_markers")
    same_len = bool(raw and len(raw) == len(p))
    if pat := lg.get("external_source_appropriation_pattern") or "":
        benign, ext_tgt = opt("external_source_benign_prefix_pattern"), opt("external_source_target_pattern")
        sv = _tset(lg, "external_source_strong_verbs")
        cv, has_a = sv | {"copied", "borrowed", "pulled"}, _match_pat(lg, "external_source_asset_noun_pattern", p)
        for m in compile_regex(pat).finditer(p):
            if benign and benign.search(p[max(0, m.start() - 25):m.start()]):
                continue
            v, prep, tgt = m.group(1), m.group(2), bool(ext_tgt and ext_tgt.search(m.group(3)))
            cap = same_len and prep != "on" and _is_ext_proper(
                raw[m.start(3):m.end(3)], nb, ig, single_ok=v in cv and has_a,
            )
            if (
                (v in sv and (prep != "on" or tgt) and (has_a or tgt or cap))
                or (tgt and (has_a or v in ("copied", "borrowed", "bought", "pulled")))
                or (cap and (v in cv or has_a))
            ):
                return True
    if cpat := lg.get("explicit_cover_remix_pattern") or "":
        loc_re, cue_re = opt("local_internal_suffix_pattern"), opt("external_music_cue_pattern")
        return any(
            not (loc_re and loc_re.search(p[m.end():m.end() + 40])) and (
                (cue_re and cue_re.search(m.group(1)))
                or (same_len and any(t[0].isupper() and t not in nb for t in raw[m.start(1):m.end(1)].split()))
            )
            for m in compile_regex(cpat).finditer(p)
        )
    return False

def _has_real_world_brand_cue(p: str, raw: str, lg: dict) -> bool:
    if not raw:
        return False
    nb, ig = _tset(lg, "non_brand_capitalized_tokens"), _tset(lg, "in_game_proper_noun_markers")
    if (rp := lg.get("real_brand_entity_pattern")) and any(
        not (set(m.group(1).split()) & nb) for m in compile_regex(rp, 0).finditer(raw)
    ):
        return True
    if _match_pat(lg, "internal_ownership_pattern", p) or _match_pat(lg, "fictional_entity_pattern", p):
        return False
    up, bp = lg.get("unlisted_external_entity_pattern"), lg.get("branded_trade_dress_pattern")
    return bool(
        (up and any(
            (not m.group(3) or _match_pat(lg, "external_source_asset_noun_pattern", p))
            and _is_ext_proper(m.group(1) or m.group(2) or m.group(3), nb, ig, single_ok=not m.group(2))
            for m in compile_regex(up, 0).finditer(raw)
        )) or (bp and _match_pat(lg, "brand_appearance_cue_pattern", p) and any(
            not (set(m.group(1).split()) & (nb | ig)) for m in compile_regex(bp, 0).finditer(raw)
        ))
    )

def is_licensing_clearance_prompt(
    prompt_lower: str, index: dict | None = None, *, raw_prompt: str = "", pre: object = None,
) -> bool:
    if not (lg := _cfg(index).get("licensing_guards") or {}):
        return False
    p, p_pre, mp = prompt_lower, _pre(index, pre), lambda k: _match_pat(lg, k, p)
    if sp := lg.get("staff_person_reference_pattern"):
        sr, blank = compile_regex(sp), lambda m: " " * len(m.group(0))
        p, raw_prompt = sr.sub(blank, p), sr.sub(blank, raw_prompt) if raw_prompt else ""
    if (
        _has_explicit_external_source(p, raw_prompt, lg) or _has_real_world_brand_cue(p, raw_prompt, lg)
        or (mp("declarative_third_party_ip_pattern") and mp("declarative_ip_context_pattern"))
    ):
        return True
    has_prov = _hit(lg, "explicit_third_party_ip_patterns", p, p_pre) or (
        mp("third_party_source_or_cover_pattern") or _has_external_creator_work(p, lg)
    )
    hc, hu = mp("clearance_action_pattern"), mp("asset_usage_subject_pattern") and mp("asset_usage_verb_pattern")
    return bool(
        (has_prov and (hc or hu))
        or (hc and mp("bare_sample_media_pattern") and not mp("internal_ownership_pattern"))
        or ((mp("strict_legal_pattern") or _has_legal_copyright(p, index)) and mp("ip_asset_noun_pattern"))
        or (_has_legal_licence(p, index) and mp("licence_context_pattern"))
    )

def has_game_container_or_web_signal(
    prompt_lower: str, words: set[str], padded: str = "", index: dict | None = None, pre: object = None,
) -> bool:
    cfg, p, p_pre = _cfg(index), prompt_lower, _pre(index, pre)
    t, g = lambda k: _tset(cfg, k), lambda k: _hit(cfg, k, p, p_pre)
    if g("game_host_patterns"):
        return True
    ng_web, ng_vid = g("non_game_web_biz_patterns"), g("non_game_video_patterns") or g("real_world_media_patterns")
    prod = g("game_product_frame_patterns") and not (g("non_game_sim_patterns") or g("non_game_port_or_build_patterns"))
    if not ng_web and (
        prod or ("frame" in p and _lre("FPS_PHRASE_RE").search(p)) or (words & t("web_game_tech_tokens")) or (
            not ng_vid and (
                (not g("non_game_everyday_patterns") and g("story_frame_patterns"))
                or ((bool(words & t("consumer_browser_tokens")) or g("consumer_browser_patterns")) and (
                    bool(words & t("web_game_only_cues"))
                    or (bool(words & t("web_audio_focus_nouns")) and bool(words & t("web_audio_focus_triggers")))
                ))
                or ("canvas" in p and bool(_lre("CANVAS_RE").search(p) and (words & t("canvas_runtime_cues")))
                    and not g("physical_canvas_patterns"))
            )
        )
    ):
        return True
    map_rt, map_ng = t("web_game_only_cues") - {"map", "stage", "mode"}, ng_web or g("non_game_map_context_patterns")
    ng_map, ng_stage = t("non_game_map_modifiers"), t("non_game_stage_modifiers")
    g_m, ng_m, m_c = t("game_mode_modifiers"), t("non_game_mode_modifiers"), t("mode_game_runtime_cues")
    return bool(
        (("prop" in p or "scene" in p) and _lre("GAME_PROP_SCENE_RE").search(p) and (words & t("prop_scene_tech_cues")))
        or ("map" in p and not g("read_real_map_patterns") and not (map_ng and not (words & map_rt))
            and any(m.group(1) not in ng_map for m in _lre("GAME_MAP_RE").finditer(p)))
        or ("stage" in p and any(m.group(1) not in ng_stage for m in _lre("GAME_STAGE_RE").finditer(p)))
        or ("mode" in p and any((mod := m.group(1)) in g_m or (mod not in ng_m and bool(words & m_c))
            for m in _lre("GAME_MODE_RE").finditer(p)))
    )

def _effective_strict_override_hits(p: str, w: set[str], st: set[str], cfg: dict, pre: object = None) -> set[str]:
    hits = w & st
    pairs = (("level", "non_game_level_patterns"), ("levels", "non_game_level_patterns"),
             ("sim", "non_game_sim_patterns"), ("steam", "non_game_steam_patterns"),
             ("builder", "non_game_builder_patterns"), ("player", "non_game_player_patterns"))
    hits -= {tok for tok, key in pairs if tok in hits and _hit(cfg, key, p, pre)}
    web_sh = {"viewport", "render", "rendering", "animation", "animations"}
    return hits - web_sh if ((hits & web_sh) and _hit(cfg, "non_game_web_biz_patterns", p, pre)) else hits

def _is_real_world_media_prompt(p: str, w: set[str], pad: str, cfg: dict, idx: dict | None, pre: object = None) -> bool:
    if not _hit(cfg, "real_world_media_patterns", p, p_pre := _pre(idx, pre)):
        return False
    if idx:
        st_raw = idx.get("strict_game_override_tokens") or idx.get("strong_game_context_tokens")
        s_phs = idx.get("strict_game_override_phrases") or ()
    else:
        _, _, st_raw, s_phs = _load_default_data()
    m_phs, m_toks = _tset(cfg, "media_shared_phrases"), _tset(cfg, "media_shared_tokens")
    eff = _effective_strict_override_hits(p, w, set(st_raw or ()), cfg, p_pre) - m_toks
    return not (
        eff or any(ph not in m_phs and f" {ph} " in pad for ph in s_phs)
        or has_game_container_or_web_signal(p, w, pad, idx, p_pre)
    )

def non_game_confidence(
    p: str, words: set[str], index: dict, padded: str = "", *, raw_prompt: str = "",
) -> str:
    cfg, pad, pre = _cfg(index), padded or f" {normalize(p)} ", _pre(index)
    if is_hard_non_game_prompt(p, index, pre) or _is_real_world_media_prompt(p, words, pad, cfg, index, pre):
        cand = "high"
    else:
        st = set(index.get("strict_game_override_tokens") or index.get("strong_game_context_tokens") or ())
        if (
            _effective_strict_override_hits(p, words, st, cfg, pre)
            or has_game_container_or_web_signal(p, words, pad, index, pre)
            or any(f" {ph} " in pad for ph in (index.get("strict_game_override_phrases") or ()))
        ):
            return "none"
        map_rt = _tset(cfg, "web_game_only_cues") - {"map", "stage", "mode"}
        hk = ("non_game_web_biz_patterns", "non_game_video_patterns", "non_game_everyday_patterns")
        soft = _tset(cfg, "soft_non_game_tokens") | _tset(cfg, "web_framework_tokens")
        cand = "high" if (
            (_hit(cfg, "non_game_map_phrase_patterns", p, pre) and not (words & map_rt))
            or any(_hit(cfg, k, p, pre) for k in hk) or bool(words & _tset(cfg, "high_conf_non_game_tokens"))
            or any(f" {ph} " in pad for ph in (index.get("non_game_domain_phrases") or ()))
        ) else ("low" if (
            (words & (soft | _tset(index, "non_game_domain_tokens"))) or _hit(cfg, "consumer_browser_patterns", p, pre)
        ) else "none")
    if cand != "none" and is_licensing_clearance_prompt(p, index, raw_prompt=raw_prompt, pre=pre):
        return "none"
    return cand

def is_non_game_prompt(prompt_lower: str, words: set[str], index: dict, padded: str = "") -> bool:
    return non_game_confidence(prompt_lower, words, index, padded) != "none"

def _is_bare_narrative_prose(p: str, w: set[str], cfg: dict) -> bool:
    s = lambda k: w & _tset(cfg, k)
    if "?" in p or len(w) < 5 or s("present_or_conditional_tokens"):
        return False
    np_h, past_h = s("non_prose_intent_tokens"), s("narrative_past_verbs")
    sp, pron = s("bare_prose_sensory_past"), s("narrative_pronouns")
    if np_h:
        return np_h <= {"i", "my", "me"} and "i" in w and len(w) >= 7 and (len(past_h) >= 2 or bool(past_h and sp))
    if past_h:
        return bool(pron) or len(past_h) >= 2 or (len(w) >= 6 and bool(sp))
    pres_h, sp2 = s("narrative_present_verbs"), s("bare_prose_sensory_present")
    return bool(pres_h) and len(w) >= 7 and (
        (bool(pron) and (len(pres_h) >= 2 or bool(sp2))) or (len(pres_h) >= 2 and bool(w & {"while", "as", "and"}))
        or (bool(sp2) and "," in p and bool(_lre("PARTICIPLE_CLAUSE_RE").search(p)))
    )

def is_narrative_prose(prompt_lower: str, words: set[str], index: dict, padded: str) -> bool:
    if not _any_re(index.get("narrative_prose_patterns") or (), prompt_lower, _pre(index)):
        return _is_bare_narrative_prose(prompt_lower, words, _cfg(index))
    ov = bool(words & set(index.get("narrative_prose_tech_overrides") or ()))
    return not (ov or any(f" {ph} " in padded for ph in (index.get("narrative_prose_tech_override_phrases") or ())))

def filter_legitimate_staging_owners(
    selected_roles: list[str], rationale_by_role: dict[str, list[str]],
    prompt_lower: str, index: dict | None = None,
) -> list[str]:
    pl = prompt_lower
    w, pad, cfg, pre = set((n := normalize(pl)).split()), f" {n} ", _cfg(index), _pre(index)
    if is_hard_non_game_prompt(pl, index, pre) or _is_real_world_media_prompt(pl, w, pad, cfg, index, pre):
        return []
    has_c, kws = has_game_container_or_web_signal(pl, w, pad, index, pre), _tset(cfg, "staging_game_owner_keywords")
    ok = lambda hs: any(h.startswith("explicit:") or h in kws or (has_c and not h.startswith("skill:")) for h in hs)
    return [rid for rid in selected_roles if ok(rationale_by_role.get(rid) or ())]
