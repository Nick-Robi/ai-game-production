from __future__ import annotations

from functools import cache, lru_cache
import os
import sys
from types import MappingProxyType
from typing import Any, Callable, Mapping, NamedTuple

try:
    from scripts import vocab_guards as vg, vocab_retrieval as vr
except ImportError:
    _HERE = os.path.dirname(os.path.realpath(__file__))
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    import vocab_guards as vg
    import vocab_retrieval as vr

WORD_RE, normalize, is_non_game_prompt = vg.WORD_RE, vg.normalize, vg.is_non_game_prompt
_is_narrative_prose, _extract_def_target = vg.is_narrative_prose, vg.extract_def_target
apply_disambiguation, _plural_stem, _verb_stem = vr._apply_disambiguation, vr.plural_stem, vr.verb_stem
JUMPING_WORDS = frozenset({"jump", "jumps", "jumping", "platformer"})
JUMP_ONLY_SIGNALS = frozenset({"before landing", "after running off"})
CONTRACTION_PAIRS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (" can t ", ("cant", "cannot")), (" don t ", ("dont",)), (" didn t ", ("didnt",)), (" doesn t ", ("doesnt",)),
    (" won t ", ("wont",)), (" isn t ", ("isnt",)), (" aren t ", ("arent",)), (" wasn t ", ("wasnt",)),
    (" weren t ", ("werent",)), (" couldn t ", ("couldnt",)), (" wouldn t ", ("wouldnt",)),
)
_LEGAL_DROPS: tuple[tuple[frozenset[str], Callable[[str, dict], bool], frozenset[str]], ...] = (
    (frozenset({"trademark"}), vg.has_legal_trademark, frozenset({"trademark", "trademarks"})),
    (frozenset({"license", "licence"}), vg._has_legal_licence, frozenset(
        {"license", "licenses", "licence", "licences", "licensed", "licenced", "licensing", "licencing"})),
    (frozenset({"copyright"}), vg._has_legal_copyright, frozenset({"copyright", "copyrights", "copyrighted"})),
)

@cache
def _word_lemmas(word: str) -> frozenset[str]:
    if word in vr.NO_STRIP:
        return frozenset({word})
    forms = {word, _plural_stem(word)}
    if not word.isalpha() or len(word) < 5:
        return frozenset(forms)
    if word.endswith("ied"):
        return frozenset(forms | {word[:-3] + "y"})
    for suf in ("ing", "ed"):
        if word.endswith(suf) and not (suf == "ed" and word.endswith("eed")):
            stem, base = word[: -len(suf)], vr.undouble(word[: -len(suf)])
            if len(base) >= 3:
                forms.update((base, base + "e") if base == stem else (base,))
            break
    return frozenset(forms)

def _expand_lemmas(words: set[str] | list[str] | tuple[str, ...], irreg: dict[str, str], padded: str = "") -> set[str]:
    out = {lem for w in words for lem in _word_lemmas(w)} | {m for w in words if (m := irreg.get(w))}
    if padded and " t " in padded:
        out.update(exp for pair, exps in CONTRACTION_PAIRS if pair in padded for exp in exps)
    return out

def _active_verb_stems(words: set[str], guards: dict[str, Any], has_ctx: bool, query: str = "") -> set[str]:
    active = set(guards.get("unambiguous_tech_stems") or ()) if has_ctx else set()
    stems = guards.get("contextual_verb_stems") or {}
    active.update(stem for stem, context in stems.items() if not words.isdisjoint(context or ()))
    if "post process" in query or "bloom threshold" in query:
        active.add("bloom")
    return active

def _stem_token(word: str, active_stems: set[str]) -> str:
    return vs if ((vs := _verb_stem(word)) is not None and vs in active_stems) else _plural_stem(word)

def _stem_phrase(text: str, active_stems: set[str]) -> str:
    return " ".join(_stem_token(tok, active_stems) for tok in text.split())

def split_extends(raw: str) -> tuple[str, ...]:
    return tuple(p.strip() for p in (raw or "").split(";") if p.strip())

def _extension_heads(raw: str) -> tuple[str, ...]:
    return tuple(normalize(vr.PAREN_RE.sub("", ext)) for ext in split_extends(raw))

_Rows = tuple[tuple[str, str, tuple[str, ...]], ...]

class _Lookup(NamedTuple):
    by_term: Mapping[str, int]
    by_norm: Mapping[str, int]
    by_ext: Mapping[str, int]
    names: tuple[tuple[str, ...], ...]
    phrases: Mapping[str, tuple[int, ...]]
    ext_heads: Mapping[str, tuple[int, ...]]
    by_prefix: Mapping[str, tuple[tuple[int, int], ...]]
    by_form: Mapping[str, list[list[int]]] | None = None

class _PreparedIndex(dict):
    lookup: _Lookup
    by_lemma: dict[str, list[int]]

def _entry_rows(entries: list[dict[str, Any]]) -> _Rows:
    return tuple((e["term"], e.get("extends_core_term", ""), tuple(e.get("signals") or ())) for e in entries)

@lru_cache(maxsize=2)
def _build_lookup(rows: _Rows) -> _Lookup:
    by_term, by_norm, by_ext = {}, {}, {}
    names = []
    phrases: dict[str, list[int]] = {}
    ext_heads: dict[str, list[int]] = {}
    buckets: dict[str, list[tuple[int, int]]] = {}
    for pos, (term, extends, signals) in enumerate(rows):
        nk = normalize(term)
        by_term[term] = by_norm[nk] = pos
        if " " in nk:
            phrases.setdefault(nk.partition(" ")[0], []).append(pos)
        extensions = tuple(normalize(x) for x in split_extends(extends))
        names.append((nk, *extensions))
        for alias in extensions:
            by_ext.setdefault(alias, pos)
        for head in _extension_heads(extends):
            ext_heads.setdefault(head, []).append(pos)
        for offset, sig in enumerate(signals):
            head = sig[:2]
            prefix = head if len(head) == 2 and " " not in head else ""
            buckets.setdefault(prefix, []).append((pos, offset))
    return _Lookup(
        MappingProxyType(by_term), MappingProxyType(by_norm), MappingProxyType(by_ext), tuple(names),
        MappingProxyType({word: tuple(positions) for word, positions in phrases.items()}),
        MappingProxyType({key: tuple(group) for key, group in ext_heads.items()}),
        MappingProxyType({key: tuple(bucket) for key, bucket in buckets.items()}),
    )

@lru_cache(maxsize=8192)
def _head_forms(signal: str) -> tuple[str, str, str | None]:
    parts = signal.split(maxsplit=1)
    first = parts[0] if parts else ""
    return first, _plural_stem(first), _verb_stem(first)

def _signal_candidates(
    words: set[str], token_stems: set[str], rows: _Rows, lookup: _Lookup,
) -> dict[int, list[int]]:
    forms = words | token_stems
    if lookup.by_form is not None:
        possible = {(pos, off) for word in forms for pos, off in lookup.by_form.get(word, ())}
    else:
        prefixes = {w[:2] for w in words if len(w) >= 2} | {""}
        possible = (
            (pos, offset) for prefix in prefixes for pos, offset in lookup.by_prefix.get(prefix, ())
            if not forms.isdisjoint(_head_forms(rows[pos][2][offset]))
        )
    candidates: dict[int, list[int]] = {}
    for pos, offset in sorted(possible):
        candidates.setdefault(pos, []).append(offset)
    return candidates

def swapped_alias_pairs(index: dict) -> set[tuple[str, str]]:
    return {
        (ct, sa) for item in (index.get("swapped_core_alias_overrides") or ())
        if (ct := normalize(str(item.get("core_term") or "")))
        and (sa := normalize(str(item.get("suppressed_alias") or "")))
    }

def _pack_rank(pack_id: Any) -> int:
    return 3 if pack_id in ("gamedev_ext", "core_enrichment") else (2 if pack_id == "core_309" else 1)

def _has_lemma_hit(lemma_words: set[str], tokens: list[str] | tuple[str, ...], irreg: dict[str, str]) -> bool:
    for tok in tokens:
        if not lemma_words.isdisjoint(_word_lemmas(tok)):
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
        if (exclude := rule.get("exclude_any")) and not plural_words.isdisjoint(exclude):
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
    sig: str, active_stems: set[str], stem_padded: str, token_stems: set[str],
    ambig: frozenset[str] | set[str], has_ctx: bool, check_terms: tuple[str, ...], swapped_stems: set[tuple[str, str]],
) -> bool:
    if " " in sig:
        st = _stem_phrase(sig, active_stems)
        return len(st) >= 4 and f" {st} " in stem_padded and not any(
            (ct, st) in swapped_stems for ct in check_terms)
    tok = _stem_token(sig, active_stems)
    ok_ctx = sig not in ambig or has_ctx or tok in active_stems
    return (len(tok) >= 4 or tok in active_stems) and tok in token_stems and ok_ctx and not any(
        (ct, tok) in swapped_stems for ct in check_terms)

def _ret_empty(filtered: bool, conf: str = "none") -> dict:
    return {"entries": [], "reference_packs_to_load": [], "non_game_filtered": filtered, "non_game_confidence": conf}


def _definition_matches(
    target: str, exact: dict[str, set[int]], lookup: _Lookup, entries: list[dict],
    swapped: set[tuple[str, str]], allow_prefix: bool,
) -> list[int]:
    prefix = target + " "
    matches = {i for i in exact.get(target, ()) if all((name, target) not in swapped for name in lookup.names[i])}
    if matches:
        preferred = {i for i in matches if lookup.names[i][0].startswith(prefix)}
    elif allow_prefix and len(target) >= 4:
        preferred = set(lookup.ext_heads.get(target, ()))
        phrases = lookup.phrases.get(target.partition(" ")[0], ())
        matches = preferred | {i for i in phrases if lookup.names[i][0].startswith(prefix)}
    else:
        return []
    return sorted(matches, key=lambda i: (
        i not in preferred, -_pack_rank(entries[i].get("pack_id")), lookup.names[i][0], i,
    ))


def match_prompt(prompt: str, index: dict[str, Any], *, limit: int = 8) -> dict[str, Any]:
    if not (clean := (prompt or "").strip()):
        return _ret_empty(False)
    low, raw_norm = clean.lower(), normalize(clean)
    keep_jc = "jump cut" not in raw_norm or raw_norm == "jump cut" or _extract_def_target(raw_norm, {}) == "jump cut"
    query = raw_norm if keep_jc else vg.compile_regex(r"\bjump cuts?\b", 0).sub("edit", raw_norm)
    words, padded = set(query.split()), f" {query} "
    ng_conf = vg.non_game_confidence(low, words, index, padded, raw_prompt=clean)
    if ng_conf != "none" and vg.is_hard_non_game_prompt(low, index):
        return _ret_empty(True, ng_conf)

    ambig = set(index.get("ambiguous_signals") or ())
    acro = set(index.get("always_clear_acronyms") or ())
    short_ctx_acro = set(index.get("short_context_acronyms") or ())
    sig_guards = index.get("signal_context_guards") or {}
    irreg = index.get("irregular_lemmas") or {}
    game_words = index.get("game_context_tokens") or ()
    has_ctx = not words.isdisjoint(game_words) or vg.has_game_container_or_web_signal(low, words, padded, index)
    has_rule_ctx = has_ctx or not acro.isdisjoint(words)
    active_stems = _active_verb_stems(words, index.get("verb_inflection_guards") or {}, has_ctx, query)
    stem_padded = f" {_stem_phrase(query, active_stems)} "
    token_stems = set(stem_padded.split())
    jumping = bool(words & JUMPING_WORDS)
    swapped = swapped_alias_pairs(index)
    swapped_stems = {(ct, _stem_phrase(sa, active_stems)) for ct, sa in swapped}

    entries = index.get("entries") or []
    if isinstance(index, _PreparedIndex):
        rows, lookup = (), index.lookup
    else:
        rows = _entry_rows(entries)
        lookup = _build_lookup(rows)

    candidates = _signal_candidates(words, token_stems, rows, lookup)
    exact: dict[str, set[int]] = {}
    if ng_conf != "none" or vg.is_def_query(query):
        for pos, offsets in candidates.items():
            for offset in offsets:
                exact.setdefault(entries[pos]["signals"][offset], set()).add(pos)
    def_target = _extract_def_target(query, lookup.by_norm, exact)
    if ng_conf != "none":
        blocked = set(index.get("non_game_domain_tokens") or ())
        blocked.update((index.get("guard_config") or {}).get("web_framework_tokens") or ())
        if not any(
            all((ct, term) not in swapped for ct in lookup.names[i])
            for term in (query, def_target) if term and (" " in term or term not in blocked)
            for i in exact.get(term, ())
        ):
            return _ret_empty(True, ng_conf)
    if vg.is_narrative_prose(low, words, index, padded):
        return _ret_empty(False)

    forced, suppressed = vr._apply_disambiguation(
        query, words, low, index.get("disambiguation_guards") or {}, has_ctx=has_ctx, def_target=def_target,
    )
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _add(entry: dict[str, Any], matched: str) -> None:
        nk = normalize(entry["term"])
        if nk in seen or nk in suppressed:
            return
        if suppressed and any(normalize(x) in suppressed for x in split_extends(entry.get("extends_core_term", ""))):
            return
        seen.add(nk)
        selected.append({**entry, "matched": matched})

    def _resolve(name: str) -> dict[str, Any] | None:
        pos = lookup.by_term.get(name)
        if pos is None:
            nk = normalize(name)
            pos = lookup.by_norm.get(nk, lookup.by_ext.get(nk))
        return entries[pos] if pos is not None else None

    if (direct := lookup.by_norm.get(query)) is not None:
        _add(entries[direct], query)
    elif def_target and (direct := lookup.by_norm.get(def_target)) is not None:
        _add(entries[direct], def_target)
    elif def_target:
        prefix_ok = has_rule_ctx or def_target in (index.get("strict_game_override_tokens") or ())
        for pos in _definition_matches(def_target, exact, lookup, entries, swapped, prefix_ok):
            _add(entries[pos], def_target)

    multi_hits = [
        (-len(nk), -_pack_rank(entries[pos].get("pack_id")), nk, entries[pos])
        for word in words for pos in lookup.phrases.get(word, ())
        if (nk := lookup.names[pos][0]) not in ambig and f" {nk} " in padded
    ]
    for _, _, nk, entry in sorted(multi_hits, key=lambda item: item[:3]):
        _add(entry, nk)

    plural_words = words | {_plural_stem(w) for w in words}
    lemma_words = _expand_lemmas(words, irreg, padded)
    for triggers, is_legal, drop in _LEGAL_DROPS:
        if not triggers.isdisjoint(plural_words) and not is_legal(low, index):
            plural_words, lemma_words = plural_words - drop, lemma_words - drop

    for rule in index.get("symptom_rules") or ():
        if rule.get("require_ctx") and not has_rule_ctx:
            continue
        if (ex := rule.get("exclude_any")) and not plural_words.isdisjoint(ex):
            continue
        pres = rule.get("pre")
        if any(
            (not pres or i >= len(pres) or vg._pre_ok(pres[i], low))
            and vg.compile_regex(pat).search(low)
            for i, pat in enumerate(rule.get("patterns") or ())
        ):
            rid = str(rule.get("id") or "symptom")
            for tname in rule.get("terms") or ():
                if (rec := _resolve(tname)) is not None:
                    _add(rec, f"symptom:{rid}")

    rules = index.get("context_rules") or []
    if isinstance(index, _PreparedIndex):
        positions = {i for word in lemma_words | {""} for i in index.by_lemma.get(word, ())}
        rules = [rules[i] for i in sorted(positions)]
    ctx_terms = _context_rule_terms(plural_words, lemma_words, rules, irreg, has_ctx=has_rule_ctx)
    ctx_resolved = [(rec, tag) for tname, tag in ctx_terms if (rec := _resolve(tname)) is not None]
    for rec, tag in vr.rerank_context_hits(query, ctx_resolved, index):
        _add(rec, tag)
    for tname in forced:
        if (rec := _resolve(tname)) is not None:
            _add(rec, "disambiguated")

    ranked = []
    for pos, offsets in candidates.items():
        check_terms = lookup.names[pos]
        nk = check_terms[0]
        if nk in seen or not suppressed.isdisjoint(check_terms):
            continue
        entry = entries[pos]
        best, exact_form, is_own = "", False, False
        for offset in offsets:
            sig = entry["signals"][offset]
            if swapped and any((ct, sig) in swapped for ct in check_terms):
                continue
            is_exact = sig == query
            exact_hit = is_exact or f" {sig} " in padded
            if not exact_hit and not (
                len(sig) >= 4 and _stem_signal_hit(
                    sig, active_stems, stem_padded, token_stems, ambig, has_ctx, check_terms, swapped_stems,
                )
            ):
                continue
            if not is_exact and def_target != sig:
                if sig in sig_guards and words.isdisjoint(sig_guards[sig] or ()):
                    continue
                if sig in JUMP_ONLY_SIGNALS and not jumping:
                    continue
                if sig in ambig and not (has_ctx or sig in acro or sig in sig_guards):
                    continue
                if len(sig) < 4 and sig not in acro and not (has_ctx and sig in short_ctx_acro):
                    continue
            sig_own = sig == nk
            if not best or (sig_own, exact_hit, len(sig)) > (is_own, exact_form, len(best)):
                best, exact_form, is_own = sig, exact_hit, sig_own
        if best:
            key = (best != query, not is_own, not exact_form, -len(best), -_pack_rank(entry.get("pack_id")), nk, pos)
            ranked.append((key, best, entry))

    cap = max(1, limit)
    for _, best, entry in sorted(ranked):
        if len(selected) >= cap:
            break
        _add(entry, best)
    final = selected[:cap]
    return {
        "entries": final, "reference_packs_to_load": list(dict.fromkeys(e["reference_pack"] for e in final))[:2],
        "non_game_filtered": False, "non_game_confidence": "none",
    }
