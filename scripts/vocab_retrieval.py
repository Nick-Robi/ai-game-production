from __future__ import annotations

from collections import Counter
from functools import lru_cache
import math
import os
import re
import sys

try:
    from scripts import vocab_guards as vg
except ImportError:
    _HERE = os.path.dirname(os.path.abspath(__file__))
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import vocab_guards as vg

WORD_RE = vg.WORD_RE
PAREN_RE = re.compile(r"\([^)]*\)")
PAIR_SPECS: tuple[tuple[str, tuple[str, str, str, str]], ...] = (
    ("bvh", ("physics_tokens", "graphics_tokens", "physics_term", "graphics_term")),
    ("instancing", ("network_tokens", "rendering_tokens", "network_term", "rendering_term")),
    ("rubber_banding", ("network_tokens", "difficulty_tokens", "network_term", "difficulty_term")),
)
NO_STRIP = frozenset({
    "banding", "bands", "rights", "ringing", "ceiling", "morning", "evening",
    "nothing", "everything", "something", "anything", "during", "string", "spring",
})
KEEP_S = ("ss", "us", "is", "as", "os", "ys", "ics")
ES_SUF = ("sses", "zzes", "ches", "shes", "xes")
DOUBLE_C = frozenset("bdfgkmnprtvz")
STEM_SUFS: tuple[tuple[str, int], ...] = (
    ("ation", 7), ("ition", 7), ("ment", 7), ("ness", 7), ("able", 7),
    ("ible", 7), ("ing", 6), ("ed", 5), ("ly", 6), ("er", 6), ("es", 5),
)


def undouble(base: str) -> str:
    return base[:-1] if (len(base) >= 3 and base[-1] == base[-2] and base[-1] in DOUBLE_C) else base


def plural_stem(word: str) -> str:
    n = len(word)
    if n < 4 or word[-1] != "s" or not word.isalpha() or word in NO_STRIP:
        return word
    if word == "buses":
        return "bus"
    if n >= 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if n >= 5 and word.endswith(ES_SUF):
        return word[:-2]
    return word[:-1] if not word.endswith(KEEP_S) else word


def verb_stem(word: str) -> str | None:
    n = len(word)
    if n < 5 or word[-1] not in "dgn" or not word.isalpha() or word in NO_STRIP:
        return None
    for suf, min_len, cut in (("ation", 8, 5), ("ated", 7, 4), ("ating", 7, 5), ("ized", 6, 2), ("ised", 6, 2)):
        if n >= min_len and word.endswith(suf):
            return word[:-cut]
    if n >= 5 and word.endswith("ied"):
        return word[:-3] + "y"
    for suf, min_len in (("ing", 6), ("ed", 5)):
        if n >= min_len and word.endswith(suf) and not (suf == "ed" and word.endswith("eed")):
            base = undouble(word[: -len(suf)])
            return base if len(base) >= 3 else None
    return None


@lru_cache(maxsize=8192)
def _stem_base(word: str) -> str:
    if len(word) <= 3 or not word.isalpha() or word in NO_STRIP:
        return word
    w = plural_stem(word)
    if w.endswith("ied") and len(w) >= 5:
        w = w[:-3] + "y"
    for suf, min_len in STEM_SUFS:
        if len(w) >= min_len and w.endswith(suf) and len(base := undouble(w[: -len(suf)])) >= 3:
            w = base
            break
    return w[:-1] if (len(w) >= 5 and w.endswith("e") and not w.endswith(("ee", "ye", "oe"))) else w


def stem_token(word: str, overrides: dict[str, str]) -> str:
    return _stem_base(overrides.get(word, word))


def tokenize_text(text: str, stopwords: frozenset[str], overrides: dict[str, str]) -> list[str]:
    return [
        st for tok in vg.normalize(text).split() if len(tok) > 1 and tok not in stopwords
        and len(st := stem_token(tok, overrides)) >= 2 and st not in stopwords
    ]


def _merged_overrides(cfg: dict, irreg: dict[str, str]) -> dict[str, str]:
    return {**irreg, **(cfg.get("stem_overrides") or {})}


def _lit_runs(nodes: object, rp: object) -> list[str]:
    runs, cur = [], []
    for op, av in nodes:
        if op == rp.LITERAL and chr(av).isalpha():
            cur.append(chr(av).lower())
        else:
            if len(cur) >= 3:
                runs.append("".join(cur))
            cur = []
    return runs + (["".join(cur)] if len(cur) >= 3 else [])


def _pattern_prefilter(pat: str) -> list[list[str]]:
    from re import _parser as rp

    def _or_lits(nodes: object) -> list[str] | None:
        if runs := _lit_runs(nodes, rp):
            return [max(runs, key=len)]
        for op, av in nodes:
            if op == rp.SUBPATTERN and (sub := _or_lits(av[3])):
                return sub
            if op == rp.BRANCH and len(merged := [bl for br in av[1] if (bl := _or_lits(br))]) == len(av[1]) and merged:
                return sorted({tok for grp in merged for tok in grp})
        return None

    def _clauses(nodes: object) -> list[list[str]]:
        out = [[run] for run in _lit_runs(nodes, rp)]
        for op, av in nodes:
            if op == rp.SUBPATTERN:
                out.extend(_clauses(av[3]))
            elif op == rp.BRANCH:
                merged = [bl for br in av[1] if (bl := _or_lits(br))]
                if len(merged) == len(av[1]) and merged:
                    out.append(sorted({tok for grp in merged for tok in grp}))
            elif op in (rp.MAX_REPEAT, rp.MIN_REPEAT) and av[0] >= 1 and (sub := _or_lits(av[2])):
                out.append(sub)
        return out

    groups = _clauses(rp.parse(pat))
    return groups if all(w.isascii() for g in groups for w in g) else []


def compile_guard_prefilters(patterns: list[str]) -> dict[str, list[list[str]]]:
    return {pattern: _pattern_prefilter(pattern) for pattern in patterns}


def compile_symptom_prefilters(rules: list[dict]) -> list[dict]:
    return [{**r, "pre": [_pattern_prefilter(p) for p in (r.get("patterns") or ())]} for r in rules]


def compile_retrieval_index(
    full_entries: list[dict], compact_entries: list[dict],
    cfg: dict, irreg: dict[str, str],
) -> tuple[dict[str, float], dict[str, float]]:
    stopwords = frozenset(cfg.get("stopwords") or ())
    overrides = _merged_overrides(cfg, irreg)
    df: Counter[str] = Counter()
    t_lens, s_lens, d_lens = [], [], []
    for full, compact in zip(full_entries, compact_entries, strict=True):
        t_toks = tokenize_text(" ".join([full["term"], *full.get("aliases", ())]), stopwords, overrides)
        s_toks_list = [t for sym in (full.get("symptoms") or ()) if (t := tokenize_text(sym, stopwords, overrides))]
        d_toks = tokenize_text(full.get("plain_english") or "", stopwords, overrides)
        compact["ret"] = [" ".join(t_toks), [" ".join(sl) for sl in s_toks_list], " ".join(d_toks)]
        t_lens.append(len(t_toks))
        d_lens.append(len(d_toks))
        s_lens.extend(len(sl) for sl in s_toks_list)
        for tok in set(t_toks) | set(d_toks) | {t for sl in s_toks_list for t in sl}:
            df[tok] += 1
    n_docs = max(1, len(compact_entries))
    idf = {tok: round(math.log((n_docs - cnt + 0.5) / (cnt + 0.5) + 1.0), 3) for tok, cnt in sorted(df.items())}
    avgs = {
        "title": round(sum(t_lens) / n_docs, 2) or 1.0,
        "sym": round(sum(s_lens) / max(1, len(s_lens)), 2) or 1.0,
        "desc": round(sum(d_lens) / n_docs, 2) or 1.0,
    }
    return idf, avgs


@lru_cache(maxsize=8)
def _build_synonym_map(
    groups_key: tuple[tuple[str, ...], ...], ov_key: tuple[tuple[str, str], ...],
) -> dict[str, frozenset[str]]:
    overrides, raw = dict(ov_key), {}
    for grp in groups_key:
        stems = {stem_token(w, overrides) for w in grp}
        for s in stems:
            raw.setdefault(s, set()).update(stems - {s})
    return {k: frozenset(v) for k, v in raw.items()}


def _synonym_map(cfg: dict, overrides: dict[str, str]) -> dict[str, frozenset[str]]:
    groups = tuple(tuple(g) for g in (cfg.get("synonym_groups") or ()))
    return _build_synonym_map(groups, tuple(sorted(overrides.items())))


def _bm25_field(
    q_exp: list[tuple[str, frozenset[str]]], doc_toks: list[str], idf: dict[str, float], avg_len: float,
) -> float:
    if not doc_toks:
        return 0.0
    tf = Counter(doc_toks)
    denom = 1.2 * (0.5 + 0.5 * (len(doc_toks) / max(1.0, avg_len)))
    score, used = 0.0, set()
    for qt, _ in q_exp:
        if freq := tf.get(qt, 0):
            used.add(qt)
            score += idf.get(qt, 0.0) * (freq * 2.2) / (freq + denom)
    for qt, syns in q_exp:
        if qt in used:
            continue
        best_tok, best = "", 0.0
        for syn in sorted(syns):
            if syn not in used and (sf := tf.get(syn, 0)):
                if (cand := 0.45 * idf.get(syn, 0.0) * (sf * 2.2) / (sf + denom)) > best:
                    best_tok, best = syn, cand
        if best_tok:
            used.add(best_tok)
            score += best
    return score


def _score_one(
    q_exp: list[tuple[str, frozenset[str]]], q_bigrams: set[tuple[str, str]],
    entry: dict, idf: dict[str, float], avgs: dict[str, float],
) -> tuple[float, int, int, float]:
    ret = entry.get("ret")
    if not ret or len(ret) != 3:
        return 0.0, 0, 0, 0.0
    t_toks = ret[0].split() if ret[0] else []
    s_list = [s.split() for s in ret[1] if s]
    d_toks = ret[2].split() if ret[2] else []
    ts_doc = set(t_toks) | {t for sl in s_list for t in sl}
    all_doc = ts_doc | set(d_toks)
    exact_doc = {qt for qt, _ in q_exp if qt in all_doc}
    syn_doc: set[str] = set()
    for qt, syns in q_exp:
        if qt not in exact_doc and (avail := (syns & all_doc) - exact_doc - syn_doc):
            syn_doc.add(min(avail, key=lambda t: (-idf.get(t, 0.0), t)))
    ex_hits, any_hits = len(exact_doc), len(exact_doc) + len(syn_doc)
    ts_ex = {qt for qt, _ in q_exp if qt in ts_doc}
    ts_syn = {qt for qt, syns in q_exp if qt not in ts_ex and ((syns & ts_doc) - ts_ex)}
    if any_hits < 2 or ex_hits < 1 or not ts_ex or (len(ts_ex) + len(ts_syn)) < 2:
        return 0.0, ex_hits, any_hits, 0.0
    ts = _bm25_field(q_exp, t_toks, idf, avgs.get("title", 5.0))
    if ts <= 0.0 and max((sum(1 for qt, _ in q_exp if qt in set(sl)) for sl in s_list), default=0) < 2:
        return 0.0, ex_hits, any_hits, 0.0
    ds = _bm25_field(q_exp, d_toks, idf, avgs.get("desc", 15.0))
    best_ss = max((_bm25_field(q_exp, sl, idf, avgs.get("sym", 8.0)) for sl in s_list), default=0.0)
    bg_bonus = 0.0
    if q_bigrams:
        doc_bg = {(seq[i], seq[i + 1]) for seq in (t_toks, d_toks, *s_list) for i in range(len(seq) - 1)}
        bg_bonus = sum(1.8 * min(idf.get(a, 1.0), idf.get(b, 1.0)) for a, b in (q_bigrams & doc_bg))
    return 1.6 * ts + 1.5 * best_ss + 0.9 * ds + bg_bonus, ex_hits, any_hits, ts + best_ss


def rerank_context_hits(
    query: str, candidates: list[tuple[dict, str]], index: dict,
) -> list[tuple[dict, str]]:
    if len(candidates) <= 1 or len({tag for _, tag in candidates}) <= 1:
        return candidates
    cfg = index.get("retrieval_config") or {}
    idf, avgs = index.get("retrieval_idf") or {}, index.get("retrieval_avg") or {}
    if not cfg or not idf:
        return candidates
    overrides = _merged_overrides(cfg, index.get("irregular_lemmas") or {})
    q_toks = tokenize_text(query, frozenset(cfg.get("stopwords") or ()), overrides)
    if not (seen := list(dict.fromkeys(q_toks))):
        return candidates
    syn_map = _synonym_map(cfg, overrides)
    q_exp = [(t, syn_map.get(t, frozenset())) for t in seen]
    q_bigrams = {(q_toks[i], q_toks[i + 1]) for i in range(len(q_toks) - 1)}
    scored = [
        (_score_one(q_exp, q_bigrams, entry, idf, avgs)[0], pos, entry, tag)
        for pos, (entry, tag) in enumerate(candidates)
    ]
    if max(item[0] for item in scored) <= 0.0:
        return candidates
    scored.sort(key=lambda it: (-it[0], it[1]))
    return [(it[2], it[3]) for it in scored]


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
    no_paren = re.sub(r"\s+", " ", PAREN_RE.sub("", term)).strip(" -/:")
    out = [no_paren] if no_paren and no_paren != term else []
    skip_p = ("e.g.", "for ", "so ")
    for match in PAREN_RE.findall(term):
        if (inner := match[1:-1].strip()) and not inner.lower().startswith(skip_p):
            out.extend(
                c for seg in re.split(r"[,;/]", inner)
                if len((c := seg.strip()).split()) >= 2 and not c.lower().startswith(skip_p)
            )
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
        vp = [p.strip() for p in re.split(r"\s+vs\.?\s+", no_paren, flags=re.I) if p.strip()]
        out.extend(_split_binary_subphrases(vp))
    return out


def _apply_pair(
    key: str, words: set[str], guard: dict, spec: tuple[str, str, str, str],
    forced: list[str], suppressed: set[str],
) -> None:
    ak, bk, atk, btk = spec
    asup, bsup = tuple(guard.get("suppress_a") or ()), tuple(guard.get("suppress_b") or ())
    inst_only = key == "instancing" and "instanced" in words and not (words & {"instancing", "sharding"})
    ah = words & set(guard.get("instanced_network_tokens" if inst_only else ak) or ())
    bh = words & set(guard.get(bk) or ())
    if inst_only and not ah and not bh:
        suppressed.update(vg.normalize(x) for x in (*asup, *bsup))
    elif key == "instancing" and "shard" in words and not (words & {"instancing", "instanced", "sharding"}) and not ah:
        suppressed.update(vg.normalize(x) for x in asup)
    elif ah and not bh:
        forced.append(str(guard.get(atk) or (asup[0] if asup else "")))
        suppressed.update(vg.normalize(x) for x in bsup)
    elif bh and not ah:
        forced.append(str(guard.get(btk) or (bsup[0] if bsup else "")))
        suppressed.update(vg.normalize(x) for x in asup)


def _apply_disambiguation(
    query: str, words: set[str], prompt_lower: str, guards: dict,
    *, has_ctx: bool = False, def_target: str = "",
) -> tuple[list[str], set[str]]:
    forced, suppressed, norm = [], set(), vg.normalize
    s = lambda d, k: set(d.get(k) or ())
    if words & {"bloom", "blooming", "bloomed", "glare"}:
        bg = guards.get("bloom") or {}
        pos_all, ph_hit = s(bg, "positive_tokens"), any(ph in query for ph in (bg.get("positive_phrases") or ()))
        neg, pos = words & s(bg, "negative_tokens"), bool((words & pos_all) or ph_hit)
        strong_pos = bool((words & (pos_all - {"glow", "neon"})) or ph_hit)
        is_def = bool({query, def_target} & {"bloom", "bloom glare", "light bloom", "glare"})
        verb_only = bool(words & {"blooming", "bloomed"}) and "bloom" not in words
        if not is_def and (not pos or (neg and not strong_pos) or (verb_only and not strong_pos)):
            suppressed.update((norm("Bloom"), norm("Bloom / glare")))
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
        elif words & s(vc, "cv_tokens"):
            forced.append(str(vc.get("cv_term", "HUD-vs-Authoritative-State Parity")))
    if words & {"panning", "pan"}:
        pg = guards.get("panning") or {}
        is_aud = bool({query, def_target} & {"panning", "pan law"}) or bool(words & s(pg, "audio_tokens"))
        if not any(ph in prompt_lower for ph in (pg.get("ignore_phrases") or ())) and is_aud:
            forced.append(str(pg.get("audio_term", "Panning")))
        else:
            suppressed.add(norm("Panning"))
    spg = guards.get("splash_screen") or {}
    if (sp_pat := str(spg.get("ui_pattern") or "")) and vg.compile_regex(sp_pat).search(prompt_lower):
        if "splashes" not in (query, def_target) and not (words & s(spg, "weather_tokens")):
            suppressed.update(norm(t) for t in (spg.get("suppress_terms") or ()))
    ctx_guards = (("billboard", "ad_tokens", "rendering_tokens"), ("hard_soft_edges", "vfx_tokens", "mesh_tokens"))
    for gkey, nk, kk in ctx_guards:
        gd = guards.get(gkey) or {}
        if (words & s(gd, "triggers")) and not ({query, def_target} & s(gd, "def_forms")):
            if (words & s(gd, nk)) and not (words & s(gd, kk)):
                suppressed.update(norm(t) for t in (gd.get("suppress_terms") or ()))
    for gkey, rkey in (("jitter", "network_tokens"), ("rumble", "haptic_tokens"), ("tunneling", "positive_tokens")):
        gd = guards.get(gkey) or {}
        if not (words & s(gd, "triggers")) or ({query, def_target} & s(gd, "def_forms")):
            continue
        pos_hit, neg_hit = bool(words & s(gd, rkey)), bool(words & s(gd, "negative_tokens"))
        if not pos_hit or (neg_hit and not (words & {"ccd", "swept", "rigidbody", "timestep", "penetration"})):
            suppressed.update(norm(t) for t in (gd.get("suppress_terms") or ()))
    aoi_defs = {"area of interest", "area of interest aoi"}
    if "area of interest" in query and query not in aoi_defs and def_target not in aoi_defs:
        ag = guards.get("area_of_interest") or {}
        if not (words & s(ag, "network_tokens")) and (not has_ctx or bool(words & s(ag, "map_marker_tokens"))):
            suppressed.add(norm("Area of Interest (AOI)"))
    return forced, suppressed
