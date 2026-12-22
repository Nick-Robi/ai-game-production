from __future__ import annotations

from collections import Counter
from functools import lru_cache
import math
from pathlib import Path
import re
from re import _parser as _re_parser
import sys
from typing import Any

try:
    from scripts import vocab_guards as vg
except ImportError:
    _HERE = str(Path(__file__).resolve().parent)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import vocab_guards as vg

WORD_RE = vg.WORD_RE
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
    if n < 4 or not word.isalpha() or word in NO_STRIP:
        return word
    if word == "buses":
        return "bus"
    if n >= 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if n >= 5 and word.endswith(ES_SUF):
        return word[:-2]
    return word[:-1] if (word.endswith("s") and not word.endswith(KEEP_S)) else word


def verb_stem(word: str) -> str | None:
    n = len(word)
    if n < 5 or not word.isalpha() or word in NO_STRIP:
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
    raw = re.sub(r"\bforward\+", "forward plus", (text or "").casefold())
    raw = re.sub(r"\bwi fi\b", "wifi", " ".join(WORD_RE.findall(raw))).replace("colour", "color")
    return [
        st for tok in raw.split()
        if len(tok) > 1 and tok not in stopwords
        and len(st := stem_token(tok, overrides)) >= 2 and st not in stopwords
    ]


def _merged_overrides(cfg: dict[str, Any], irreg: dict[str, str]) -> dict[str, str]:
    return {**irreg, **(cfg.get("stem_overrides") or {})}


def _lit_runs(nodes: Any, rp: Any) -> list[str]:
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
    rp = _re_parser

    def _or_lits(nodes: Any) -> list[str] | None:
        if runs := _lit_runs(nodes, rp):
            return [max(runs, key=len)]
        for op, av in nodes:
            if op == rp.SUBPATTERN and (sub := _or_lits(av[3])):
                return sub
            if op == rp.BRANCH and len(merged := [bl for br in av[1] if (bl := _or_lits(br))]) == len(av[1]) and merged:
                return sorted({tok for grp in merged for tok in grp})
        return None

    def _clauses(nodes: Any) -> list[list[str]]:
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

    return _clauses(rp.parse(pat))


def compile_symptom_prefilters(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**r, "pre": [_pattern_prefilter(p) for p in (r.get("patterns") or ())]} for r in rules]


def compile_retrieval_index(
    full_entries: list[dict[str, Any]], compact_entries: list[dict[str, Any]],
    cfg: dict[str, Any], irreg: dict[str, str],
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


def _synonym_map(cfg: dict[str, Any], overrides: dict[str, str]) -> dict[str, frozenset[str]]:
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
        for syn in syns:
            if syn not in used and (sf := tf.get(syn, 0)):
                if (cand := 0.45 * idf.get(syn, 0.0) * (sf * 2.2) / (sf + denom)) > best:
                    best_tok, best = syn, cand
        if best_tok:
            used.add(best_tok)
            score += best
    return score


def _score_one(
    q_exp: list[tuple[str, frozenset[str]]], q_bigrams: set[tuple[str, str]],
    entry: dict[str, Any], idf: dict[str, float], avgs: dict[str, float],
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
            syn_doc.add(max(avail, key=lambda t: idf.get(t, 0.0)))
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
    query: str, candidates: list[tuple[dict[str, Any], str]], index: dict[str, Any],
) -> list[tuple[dict[str, Any], str]]:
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
