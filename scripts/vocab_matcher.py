from __future__ import annotations

from functools import cache
from pathlib import Path
import re
import sys
from typing import Any

try:
    from scripts import vocab_guards as vg, vocab_retrieval as vr
except ImportError:
    _HERE = str(Path(__file__).resolve().parent)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import vocab_guards as vg
    import vocab_retrieval as vr

WORD_RE = vg.WORD_RE
normalize = vg.normalize
is_non_game_prompt = vg.is_non_game_prompt
_is_narrative_prose = vg.is_narrative_prose
_extract_def_target = vg.extract_def_target
apply_disambiguation = vg.apply_disambiguation
_plural_stem = vr.plural_stem
_verb_stem = vr.verb_stem

JUMP_CUT_RE = re.compile(r"\bjump cuts?\b")
JUMPING_WORDS = frozenset({"jump", "jumps", "jumping", "platformer"})
JUMP_ONLY_SIGNALS = frozenset({"before landing", "after running off"})
CONTRACTION_PAIRS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (" can t ", ("cant", "cannot")), (" don t ", ("dont",)), (" didn t ", ("didnt",)),
    (" doesn t ", ("doesnt",)), (" won t ", ("wont",)), (" isn t ", ("isnt",)),
    (" aren t ", ("arent",)), (" wasn t ", ("wasnt",)), (" weren t ", ("werent",)),
    (" couldn t ", ("couldnt",)), (" wouldn t ", ("wouldnt",)),
)


@cache
def _word_lemmas(word: str) -> frozenset[str]:
    if word in vr.NO_STRIP:
        return frozenset({word})
    if not word.isalpha() or len(word) < 5:
        return frozenset({word, _plural_stem(word)})
    forms = {word, _plural_stem(word)}
    if word.endswith("ied"):
        forms.add(word[:-3] + "y")
        return frozenset(forms)
    for suf, min_base in (("ing", 3), ("ed", 3)):
        if word.endswith(suf) and not (suf == "ed" and word.endswith("eed")):
            stem = word[: -len(suf)]
            base = vr.undouble(stem)
            if len(base) >= min_base:
                forms.add(base)
                if base == stem:
                    forms.add(base + "e")
            break
    return frozenset(forms)


def _expand_lemmas(words: set[str] | list[str] | tuple[str, ...], irreg: dict[str, str], padded: str = "") -> set[str]:
    out: set[str] = set()
    for word in words:
        out.update(_word_lemmas(word))
        if mapped := irreg.get(word):
            out.add(mapped)
    if padded and " t " in padded:
        for pair, expanded in CONTRACTION_PAIRS:
            if pair in padded:
                out.update(expanded)
    return out


def _active_verb_stems(words: set[str], guards: dict[str, Any], has_ctx: bool, query: str = "") -> set[str]:
    active = set(guards.get("unambiguous_tech_stems") or ()) if has_ctx else set()
    for stem, req in (guards.get("contextual_verb_stems") or {}).items():
        if words & set(req):
            active.add(stem)
    if any(p in query for p in ("post process", "post processing", "bloom threshold")):
        active.add("bloom")
    return active


def _stem_token(word: str, active_stems: set[str]) -> str:
    vs = _verb_stem(word)
    return vs if (vs is not None and vs in active_stems) else _plural_stem(word)


def _stem_phrase(text: str, active_stems: set[str]) -> str:
    return " ".join(_stem_token(tok, active_stems) for tok in text.split())


def split_extends(raw: str) -> tuple[str, ...]:
    return tuple(p.strip() for p in (raw or "").split(";") if p.strip())


def swapped_alias_pairs(index: dict[str, Any]) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for item in index.get("swapped_core_alias_overrides") or ():
        ct = normalize(str(item.get("core_term") or ""))
        sa = normalize(str(item.get("suppressed_alias") or ""))
        if ct and sa:
            pairs.add((ct, sa))
    return pairs


def _pack_rank(pack_id: Any) -> int:
    if pack_id in ("gamedev_ext", "core_enrichment"):
        return 3
    return 2 if pack_id == "core_309" else 1


def _has_lemma_hit(lemma_words: set[str], tokens: list[str] | tuple[str, ...], irreg: dict[str, str]) -> bool:
    for tok in tokens:
        if _word_lemmas(tok) & lemma_words:
            return True
        if (mapped := irreg.get(tok)) and mapped in lemma_words:
            return True
    return False


def _context_rule_terms(
    plural_words: set[str], lemma_words: set[str], rules: list[dict[str, Any]],
    irreg: dict[str, str], *, has_ctx: bool,
) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for rule in rules:
        if rule.get("require_ctx", True) and not has_ctx:
            continue
        if (exclude_set := set(rule.get("exclude_any") or ())) and (plural_words & exclude_set):
            continue
        if (all_of := rule.get("all_of")) and not all(_has_lemma_hit(lemma_words, (tok,), irreg) for tok in all_of):
            continue
        if (any_of := rule.get("any_of")) and not _has_lemma_hit(lemma_words, any_of, irreg):
            continue
        if (groups := rule.get("any_of_groups")) and not all(_has_lemma_hit(lemma_words, grp, irreg) for grp in groups):
            continue
        min_ov = int(rule.get("min_overlap") or 0)
        if min_ov > 0 and len(lemma_words & _expand_lemmas(rule.get("overlap_set") or (), irreg)) < min_ov:
            continue
        rid = str(rule.get("id") or "context")
        out.extend((str(term), f"context:{rid}") for term in (rule.get("terms") or ()))
    return out


def _stem_signal_hit(
    sig: str, active_stems: set[str], stem_query: str, stem_padded: str, token_stems: set[str],
    ambig: set[str], has_ctx: bool, check_terms: tuple[str, ...], swapped_stems: set[tuple[str, str]],
) -> bool:
    if " " in sig:
        stemmed = _stem_phrase(sig, active_stems)
        in_query = stemmed == stem_query or f" {stemmed} " in stem_padded
        return len(stemmed) >= 4 and in_query and not any((ct, stemmed) in swapped_stems for ct in check_terms)
    tok = _stem_token(sig, active_stems)
    ok_ctx = sig not in ambig or has_ctx or tok in active_stems
    if not ((len(tok) >= 4 or tok in active_stems) and tok in token_stems and ok_ctx):
        return False
    return not any((ct, tok) in swapped_stems for ct in check_terms)


def _ret_empty(filtered: bool, conf: str = "none") -> dict[str, Any]:
    return {"entries": [], "reference_packs_to_load": [], "non_game_filtered": filtered, "non_game_confidence": conf}


def match_prompt(prompt: str, index: dict[str, Any], *, limit: int = 8) -> dict[str, Any]:
    clean = (prompt or "").strip()
    if not clean:
        return _ret_empty(False)
    low = clean.lower()
    query = JUMP_CUT_RE.sub("edit", normalize(clean))
    words = set(query.split())
    padded = f" {query} "
    ng_conf = vg.non_game_confidence(low, words, index, padded)
    if ng_conf != "none":
        return _ret_empty(True, ng_conf)
    if vg.is_narrative_prose(low, words, index, padded):
        return _ret_empty(False)

    ambig = set(index.get("ambiguous_signals") or ())
    acro = set(index.get("always_clear_acronyms") or ())
    short_ctx_acro = set(index.get("short_context_acronyms") or ())
    sig_guards = index.get("signal_context_guards") or {}
    irreg = index.get("irregular_lemmas") or {}
    has_ctx = (
        bool(words & set(index.get("game_context_tokens") or ()))
        or vg.has_game_container_or_web_signal(low, words, padded, index)
    )
    has_rule_ctx = has_ctx or bool(words & acro)

    active_stems = _active_verb_stems(words, index.get("verb_inflection_guards") or {}, has_ctx, query)
    stem_query = _stem_phrase(query, active_stems)
    stem_padded = f" {stem_query} "
    token_stems = {_stem_token(w, active_stems) for w in words}
    prefixes = {w[:2] for w in words if len(w) >= 2}
    jumping = bool(words & JUMPING_WORDS)
    swapped = swapped_alias_pairs(index)
    swapped_stems = {(ct, _stem_phrase(sa, active_stems)) for ct, sa in swapped}

    entries = index.get("entries") or []
    by_term = {e["term"]: e for e in entries}
    by_norm = {normalize(e["term"]): e for e in entries}
    by_ext: dict[str, dict[str, Any]] = {}
    for entry in entries:
        for ext_name in split_extends(entry.get("extends_core_term", "")):
            by_ext.setdefault(normalize(ext_name), entry)

    def_target = _extract_def_target(query, by_norm)
    forced, suppressed = vg.apply_disambiguation(
        query, words, low, index.get("disambiguation_guards") or {}, has_ctx=has_ctx, def_target=def_target,
    )
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _blocked(nk: str, entry: dict[str, Any]) -> bool:
        if nk in seen or nk in suppressed:
            return True
        return any(normalize(x) in suppressed for x in split_extends(entry.get("extends_core_term", "")))

    def _add(entry: dict[str, Any], matched: str) -> None:
        nk = normalize(entry["term"])
        if not _blocked(nk, entry):
            seen.add(nk)
            selected.append({**entry, "matched": matched})

    def _resolve(name: str) -> dict[str, Any] | None:
        return by_term.get(name) or by_norm.get(normalize(name)) or by_ext.get(normalize(name))

    direct = by_norm.get(query)
    def_hit = by_norm.get(def_target) if def_target else None
    if direct is not None:
        _add(direct, query)
    elif def_hit is not None:
        _add(def_hit, def_target)

    multi_hits = [
        (-len(nk), -_pack_rank(e.get("pack_id")), nk, e)
        for e in entries
        if " " in (nk := normalize(e["term"])) and f" {nk} " in padded and nk not in ambig
    ]
    for _, _, nk, entry in sorted(multi_hits, key=lambda item: (item[0], item[1], item[2])):
        _add(entry, nk)

    plural_words = words | {_plural_stem(w) for w in words}
    lemma_words = _expand_lemmas(words, irreg, padded)
    if "trademark" in plural_words and not vg.has_legal_trademark(low, index):
        plural_words = plural_words - {"trademark", "trademarks"}
        lemma_words = lemma_words - {"trademark", "trademarks"}

    for rule in index.get("symptom_rules") or ():
        if rule.get("require_ctx") and not has_rule_ctx:
            continue
        if (ex := rule.get("exclude_any")) and (plural_words & set(ex)):
            continue
        pres = rule.get("pre")
        if any(
            (not pres or i >= len(pres) or all(any(tok in low for tok in grp) for grp in pres[i]))
            and vg.compile_regex(pat).search(low)
            for i, pat in enumerate(rule.get("patterns") or ())
        ):
            rid = str(rule.get("id") or "symptom")
            for tname in rule.get("terms") or ():
                if (rec := _resolve(tname)) is not None:
                    _add(rec, f"symptom:{rid}")

    ctx_terms = _context_rule_terms(
        plural_words, lemma_words, index.get("context_rules") or [], irreg, has_ctx=has_rule_ctx,
    )
    ctx_resolved = [(rec, tag) for tname, tag in ctx_terms if (rec := _resolve(tname)) is not None]
    for rec, tag in vr.rerank_context_hits(query, ctx_resolved, index):
        _add(rec, tag)
    for tname in forced:
        if (rec := _resolve(tname)) is not None:
            _add(rec, "disambiguated")

    ranked: list[tuple[tuple[bool, bool, bool, int, int, str], str, dict[str, Any]]] = []
    for entry in entries:
        nk = normalize(entry["term"])
        if _blocked(nk, entry):
            continue
        check_terms = (nk, *(normalize(x) for x in split_extends(entry.get("extends_core_term", ""))))
        best, exact_form, is_own = "", False, False
        for sig in entry.get("signals") or ():
            if any((ct, sig) in swapped for ct in check_terms):
                continue
            is_exact = sig == query
            exact_hit = is_exact or f" {sig} " in padded
            stem_hit = False
            sig_first = sig.split(" ", 1)[0]
            if not exact_hit and len(sig) >= 4 and (len(sig_first) < 2 or sig_first[:2] in prefixes):
                stem_hit = _stem_signal_hit(
                    sig, active_stems, stem_query, stem_padded, token_stems, ambig, has_ctx, check_terms, swapped_stems,
                )
            if not exact_hit and not stem_hit:
                continue
            sig_guarded = sig in sig_guards
            if not is_exact:
                if def_target != sig and sig_guarded and not (words & set(sig_guards[sig])):
                    continue
                if sig in JUMP_ONLY_SIGNALS and not jumping:
                    continue
                if sig in ambig and not (has_ctx or sig in acro or def_target == sig or sig_guarded):
                    continue
                if len(sig) < 4 and sig not in acro and not (has_ctx and sig in short_ctx_acro):
                    continue
            sig_own = sig == nk
            if not best or (sig_own, exact_hit, len(sig)) > (is_own, exact_form, len(best)):
                best, exact_form, is_own = sig, exact_hit, sig_own
        if best:
            key = (best == query, is_own, exact_form, len(best), _pack_rank(entry.get("pack_id")), nk)
            ranked.append((key, best, entry))

    ranked.sort(key=lambda it: (not it[0][0], not it[0][1], not it[0][2], -it[0][3], -it[0][4], it[0][5]))
    cap = max(1, limit)
    for _, best, entry in ranked:
        if len(selected) >= cap:
            break
        _add(entry, best)
    final = selected[:cap]
    packs = list(dict.fromkeys(e["reference_pack"] for e in final))[:2]
    return {
        "entries": final, "reference_packs_to_load": packs,
        "non_game_filtered": False, "non_game_confidence": "none",
    }
