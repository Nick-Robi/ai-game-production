#!/usr/bin/env python3
from __future__ import annotations
import argparse, collections, hashlib, json, re, sys
from datetime import datetime; from pathlib import Path; from typing import Any
if __package__ in (None, "") and (_root := str(Path(__file__).resolve().parents[1])) not in sys.path:
    sys.path.insert(0, _root)
from scripts import memory_store_io as mio
from scripts.memory_store_io import (
    DEFAULT_LOCK_TIMEOUT_S, SCHEMA_VERSION, _check_ev, _ev_err, _format_markdown, _format_utc, _is_expired,
    _is_live_entry, _nonempty, _norm_ev_path, _parse_utc, _q_fail, _rec_fail, _resolve_now, _resp, _scope_matches,
    compute_file_sha256, store_lock)
ALLOWED_KINDS, ALLOWED_VERIFIED_OUTCOMES, ALLOWED_STATUSES = (
    frozenset({"action_receipt", "episodic_outcome", "fix_pattern", "failure_signature"}),
    frozenset({"pass", "fail", "fixed", "reproduced"}), frozenset({"active", "invalidated"}))
CONTRADICTING_OUTCOMES = {frozenset({"pass", "fail"}), frozenset({"fixed", "reproduced"})}
COMMIT_SHA_RE, SHA256_RE = re.compile(r"^[0-9a-f]{7,40}$"), re.compile(r"^[0-9a-f]{64}$")
_DEF_MAX_BYTES, MAX_STORE_BYTES, _REBOUND = mio.MAX_STORE_BYTES, mio.MAX_STORE_BYTES, "store_path_rebound"
_REQ_STR = ("id", "scope", "subject_key", "summary", "build_id")
_REC_FIELDS = (*_REQ_STR[1:], "kind", "commit_sha", "evidence_sha256", "verified_outcome", "expires_at", "source_role")
_IMMUTABLE_KEYS = ("kind", "scope", "subject_key", "commit_sha", "build_id", "verified_outcome", "evidence_sha256",
                   "summary", "evidence_path")
_EXCL_KEYS = ("invalidated", "expired", "future_dated", "stale_sha", "scope_mismatch", "kind_mismatch", "malformed",
              "tampered_evidence", "contradictory")
def _max_store_bytes() -> int: return MAX_STORE_BYTES if MAX_STORE_BYTES != _DEF_MAX_BYTES else mio.MAX_STORE_BYTES
def load_store(store_path: Path | str) -> dict[str, Any]: return mio.load_store(
    store_path, max_bytes=_max_store_bytes(), schema_version=SCHEMA_VERSION)
def save_store(store_path: Path | str, store: dict[str, Any]) -> None: mio.save_store(
    store_path, store, max_bytes=_max_store_bytes())
_ORIG_SAVE_STORE = save_store
_re_ok, _is_placeholder_sha, _contradicts = (
    lambda v, rx: isinstance(v, str) and bool(rx.fullmatch(v)),
    lambda v: _re_ok(v, SHA256_RE) and len(set(v)) == 1,
    lambda a, b: isinstance(a, str) and isinstance(b, str) and frozenset({a, b}) in CONTRADICTING_OUTCOMES)
_is_contradicting_active = lambda o, sc, sj, out: (
    isinstance(o, dict) and o.get("status") == "active" and isinstance(o.get("scope"), str)
    and isinstance(o.get("subject_key"), str) and (o["scope"], o["subject_key"]) == (sc, sj)
    and _contradicts(o.get("verified_outcome"), out))
def _active_contradictions(entries: list[Any], now_dt: datetime | None = None, store_path: Path | str | None = None,
                           *, commit_sha: str | None = None, ev_fn: Any = None) -> Any:
    fn = ev_fn or (None if store_path is None else (lambda ep, sh: _check_ev(ep, sh, store_path)))
    return mio._find_active_contradictions(entries, lambda e: not validate_entry(e), CONTRADICTING_OUTCOMES, now_dt,
        check_ev=None if fn is None else (lambda e: fn(e["evidence_path"], e.get("evidence_sha256"))),
        commit_sha=commit_sha)
_has_active_contradiction = lambda es, e, nd=None, sp=None, *, commit_sha=None, ev_fn=None: (
    (e.get("scope"), e.get("subject_key")) in _active_contradictions(es, nd, sp, commit_sha=commit_sha, ev_fn=ev_fn)[1])
def validate_entry(entry: dict[str, Any]) -> list[str]:
    if not isinstance(entry, dict): return ["entry_not_object"]
    g = entry.get; exp_dt, rec_dt = _parse_utc(g("expires_at")), _parse_utc(g("recorded_at"))
    kind, status, out, sha, inv_at, auth = (g(k) for k in ("kind", "status", "verified_outcome", "evidence_sha256",
                                                           "invalidated_at", "authoritative_receipt"))
    has_sn, sn, has_evp, evp = "self_note" in entry, g("self_note"), "evidence_path" in entry, g("evidence_path")
    checks = (*[(not _nonempty(g(f)), f"invalid_{f}") for f in _REQ_STR],
    (not isinstance(kind, str) or kind not in ALLOWED_KINDS, "invalid_kind"),
    (not _re_ok(g("commit_sha"), COMMIT_SHA_RE), "invalid_commit_sha"),
    (not _re_ok(sha, SHA256_RE), "invalid_evidence_sha256"), (_is_placeholder_sha(sha), "placeholder_evidence_digest"),
    (not isinstance(out, str) or out not in ALLOWED_VERIFIED_OUTCOMES, "invalid_verified_outcome"),
    (has_sn and sn is True, "self_note_forbidden"), (has_sn and type(sn) is not bool, "invalid_self_note_type"),
    (type(auth) is not bool or auth is not True, "authoritative_receipt_required"),
    (exp_dt is None, "invalid_expires_at"), (rec_dt is None, "invalid_recorded_at"),
    (exp_dt is not None and rec_dt is not None and exp_dt <= rec_dt, "expires_at_not_after_recorded_at"),
    (not isinstance(status, str) or status not in ALLOWED_STATUSES, "invalid_status"),
    (inv_at is not None and _parse_utc(inv_at) is None, "invalid_invalidated_at"),
    (has_evp and (not _nonempty(evp) or "\x00" in evp), "invalid_evidence_path"),
    *[(g(f) is not None and not _nonempty(g(f)), f"invalid_{f}") for f in ("source_role", "invalidation_reason")],
    *[(g(f) is not None and (not isinstance(g(f), list) or not all(_nonempty(x) for x in g(f))), f"invalid_{f}")
      for f in ("tags", "supersedes")])
    return [msg for failed, msg in checks if failed]
def record_entry(store_path: Path | str, entry: dict[str, Any], *, evidence_path: Path | str | None = None,
                 evidence_bytes: bytes | None = None, now_utc: str | datetime | None = None,
                 lock_timeout_s: float = DEFAULT_LOCK_TIMEOUT_S) -> dict[str, Any]:
    now_dt, path = _resolve_now(now_utc), mio.validate_path(store_path, "store_path"); now_iso = _format_utc(now_dt)
    if not isinstance(entry, dict): return _rec_fail(["entry_not_object"])
    cand, pre, has_emb, ev_raw, pre_ev, snap1 = dict(entry), [], "evidence_path" in entry, None, None, None
    if evidence_path is not None and has_emb:
        k_arg, k_emb = mio.canon_key(evidence_path), mio.canon_key(cand.get("evidence_path"))
        if k_arg is None or k_emb is None: pre.append("invalid_evidence_path")
        elif k_arg != k_emb: pre.append("conflicting_evidence_paths")
    emb = cand.get("evidence_path") if has_emb else None; t_evp = emb if evidence_path is None else evidence_path
    if any(p is not None and mio.aliases_store(p, path) for p in (t_evp, emb)):
        pre.append("evidence_path_aliases_store")
    try:
        with mio._pin_ev_parents(t_evp):
            if evidence_bytes is not None:
                if not isinstance(evidence_bytes, (bytes, bytearray)): pre.append("invalid_evidence_bytes")
                if t_evp is None: pre.append("evidence_bytes_requires_evidence_path")
                if not pre:
                    ev_raw = bytes(evidence_bytes); dc, gv = hashlib.sha256(ev_raw).hexdigest(), cand.get(
                        "evidence_sha256")
                    if gv not in (None, "") and gv != dc: pre.append("evidence_digest_mismatch")
                    else: cand["evidence_sha256"] = dc
                    try: cand["evidence_path"] = str(_norm_ev_path(mio.validate_path(t_evp, "evidence_path")))
                    except (ValueError, OSError): pre.append("invalid_evidence_path")
            elif t_evp is not None and not pre:
                g_sh = cand.get("evidence_sha256"); exp_s = g_sh if isinstance(g_sh, str) else None
                pre_ev, (ev_st, r_str, cmp_) = mio._ev_meta(t_evp), mio.verify_evidence_file(t_evp, g_sh)
                if ev_st == _REBOUND or mio._any_ev_rebound(): ev_st = _REBOUND
                elif ev_st in ("ok", "no_expected_sha", "mismatch"):
                    st2, s_ = (_REBOUND, None) if pre_ev is None else mio._confirm_ev(t_evp, exp_s, pre_ev, want=None)
                    if st2 != ev_st or s_ is None or (cmp_ is not None and s_[8] != cmp_): ev_st = _REBOUND
                    elif ev_st in ("ok", "no_expected_sha"): snap1 = s_
                elif pre_ev is not None or mio._confirm_ev(t_evp, exp_s, None, want=None) != (ev_st, None):
                    ev_st = _REBOUND
                if ev_st in ("invalid_evidence_path", "evidence_file_missing", _REBOUND): pre.append(ev_st)
                else:
                    if ev_st == "mismatch": pre.append("evidence_digest_mismatch")
                    elif ev_st == "no_expected_sha" and evidence_path is not None and g_sh in (None, ""):
                        cand["evidence_sha256"] = cmp_
                    cand["evidence_path"] = r_str
            for key, val in (("subject_key", cand.get("scope")), ("recorded_at", now_iso), ("status", "active")):
                if cand.get(key) is None and (key != "subject_key" or _nonempty(val)): cand[key] = val
            errors = list(dict.fromkeys([*pre, *validate_entry(cand)]))
            if cand.get("status") != "active": errors.append("record_requires_active_status")
            exp_dt, rec_dt = _parse_utc(cand.get("expires_at")), _parse_utc(cand.get("recorded_at"))
            if exp_dt is not None and exp_dt <= now_dt: errors.append("entry_already_expired")
            if rec_dt is not None and rec_dt > now_dt: errors.append("recorded_at_in_future")
            if errors: return _rec_fail(errors)
            with store_lock(path, timeout_s=lock_timeout_s) as locked_path, mio._ev_tx() as tx:
                lp = locked_path or path; existed = mio._store_exists(lp); store, eid = load_store(lp), cand["id"]
                matches = [ex for ex in store["entries"] if isinstance(ex, dict) and ex.get("id") == eid]
                if len(matches) > 1: return _rec_fail([f"duplicate_id_ambiguous:{eid}"])
                if len(matches) == 1:
                    ex = matches[0]
                    with mio._make_ev_checker(lp, lambda: mio._verify_locked_parent(lp), store["entries"]) as cev:
                        if {k: ex.get(k) for k in _IMMUTABLE_KEYS} != {k: cand.get(k) for k in _IMMUTABLE_KEYS}:
                            return _rec_fail([f"duplicate_id_different_payload:{eid}"])
                        if validate_entry(ex) or (er := _parse_utc(ex.get("recorded_at"))) is None or er > now_dt:
                            return _rec_fail([f"cannot_dedup_ineligible_entry:{eid}"])
                        if (ex.get("status") != "active" or _is_expired(ex, now_dt) or _has_active_contradiction(
                                store["entries"], ex, now_dt, lp, commit_sha=ex.get("commit_sha"), ev_fn=cev)):
                            return _rec_fail([f"cannot_reuse_inactive_or_expired_id:{eid}"])
                        if "evidence_path" in ex and (es := cev(ex["evidence_path"],
                                                                ex.get("evidence_sha256"))) != "ok":
                            return _rec_fail([_ev_err(es)])
                        cev.verify_all(); ("evidence_path" in ex and mio._ev_tx_mark_committed(ex["evidence_path"]))
                    return _resp(True, entry=ex, invalidated_contradictions=[], recorded=True, deduplicated=True,
                                 idempotent_duplicate=True)
                created_ev, ev_id, evp, al_err = False, None, cand.get("evidence_path"), "evidence_path_aliases_store"
                ev_path = Path(evp) if isinstance(evp, str) else None
                _al = lambda p: mio.aliases_store(p, lp) or (
                    mio.canon_key(lp) != mio.canon_key(path) and mio.aliases_store(p, path))
                if ev_path is not None and _al(ev_path): return _rec_fail([al_err])
                if not existed and mio._store_exists(lp): return _rec_fail(["store_path_conflict"])
                inv_ids, next_entries = [], []
                for old in store["entries"]:
                    if _is_contradicting_active(old, cand["scope"], cand["subject_key"], cand["verified_outcome"]):
                        next_entries.append({**old, "status": "invalidated", "invalidated_at": now_iso,
                                             "invalidation_reason": f"contradicted_by:{cand['id']}"})
                        if isinstance(old.get("id"), str): inv_ids.append(old["id"])
                    else: next_entries.append(old)
                prior_sup = cand.get("supersedes") if isinstance(cand.get("supersedes"), list) else []
                cand["supersedes"] = list(dict.fromkeys([*prior_sup, *inv_ids]))
                next_entries.append(cand); next_store = {**store, "entries": next_entries}
                mio._serialize_store(next_store, max_bytes=_max_store_bytes())
                ev_existed_before = ev_path.exists() if ev_path is not None else False
                def _rb_alias() -> dict[str, Any]:
                    if (created_ev and not existed and not ev_existed_before and ev_path is not None
                            and ev_id is not None and mio._stat_id(lp) == ev_id and mio._same_file(ev_path, lp)
                            and mio.verify_evidence_file(ev_path, cand["evidence_sha256"])[0] == "ok"):
                        lp.unlink(missing_ok=True)
                    return _rec_fail([al_err])
                if ev_raw is not None and ev_path is not None:
                    mio._verify_locked_parent(lp); pub_p = mio.validate_path(t_evp, "evidence_path")
                    created_ev, pub_err = mio.publish_evidence_bytes(pub_p, ev_raw, cand["evidence_sha256"])
                    if pub_err == _REBOUND: raise ValueError(pub_err)
                    if pub_err: return _rec_fail([pub_err])
                    ev_id, pre_ev = (mio._stat_id(ev_path) if created_ev else None), mio._ev_meta(ev_path)
                    if _al(ev_path): return _rb_alias()
                    if not existed and mio._store_exists(lp):
                        return _rb_alias() if mio._same_file(ev_path, lp) else _rec_fail(["store_path_conflict"])
                if ev_path is not None:
                    if _al(ev_path): return _rb_alias()
                    ev_st, resolved_str, dig = mio.verify_evidence_file(ev_path, cand["evidence_sha256"])
                    if ev_st == _REBOUND or mio._any_ev_rebound(): raise ValueError(_REBOUND)
                    if ev_st != "ok": return _rec_fail([_ev_err(ev_st)])
                    ok_c, snap2 = mio._confirm_ev(ev_path, dig or "", snap1 or pre_ev)
                    if not ok_c: raise ValueError(_REBOUND)
                    (ev_raw is None and mio._ev_tx_adopt(snap2[1], snap2[6], tx))
                    tx["post"] = lambda _p=ev_path, _d=dig or "", _s=snap2: (
                        not mio._any_ev_rebound() and mio._confirm_ev(_p, _d, _s)[0])
                    if resolved_str is not None:
                        if _al(resolved_str): return _rb_alias()
                        cand["evidence_path"] = resolved_str
                if not existed and mio._store_exists(lp): return _rec_fail(["store_path_conflict"])
                mio._verify_tx_post(); co = not existed and save_store is _ORIG_SAVE_STORE
                (mio.save_store(lp, next_store, max_bytes=_max_store_bytes(), create_only=True) if co
                 else save_store(lp, next_store)); mio._commit_tx(tx)
    except TimeoutError as exc: return _rec_fail([str(exc) or "store_lock_timeout"])
    except ValueError as exc:
        if ((m := str(exc)) in ("store_path_conflict", _REBOUND)
                or m.startswith("store_too_large:") or mio._is_schema_error(exc)): return _rec_fail([m])
        raise
    return _resp(True, entry=cand, invalidated_contradictions=inv_ids, recorded=True, deduplicated=False,
                 idempotent_duplicate=False)
def query_entries(store_path: Path | str, *, commit_sha: str | None = None, scope: str | None = None,
                  kind: str | None = None, now_utc: str | datetime | None = None,
                  include_invalidated: bool = False) -> dict[str, Any]:
    now_dt, excluded = _resolve_now(now_utc), {k: 0 for k in _EXCL_KEYS}
    errors = [m for c, m in ((commit_sha is not None and not _re_ok(commit_sha, COMMIT_SHA_RE),
        "invalid_commit_sha_filter"), (scope is not None and not isinstance(scope, str), "invalid_scope_filter"),
        (kind is not None and (not isinstance(kind, str) or kind not in ALLOWED_KINDS), "invalid_kind_filter")) if c]
    if errors: return _q_fail(errors, excluded)
    try:
        with mio._pin_store_read(store_path) as (_, store_chk):
            entries = load_store(store_path)["entries"]; matched, tampered_entries = [], []
            with mio._make_ev_checker(store_path, store_chk, entries) as cev:
                all_c, ck = _active_contradictions(entries, now_dt, store_path, commit_sha=commit_sha, ev_fn=cev)
                q_contradictions = [c for c in all_c if scope is None or _scope_matches(c["scope"], scope)]
                idc = collections.Counter(e["id"] for e in entries if isinstance(e, dict) and _nonempty(e.get("id")))
                for entry in entries:
                    if not isinstance(entry, dict) or validate_entry(entry): excluded["malformed"] += 1; continue
                    if not include_invalidated:
                        if idc[entry["id"]] > 1:
                            excluded["malformed"] += 1
                            if (_is_live_entry(entry, now_dt) and (entry["scope"], entry["subject_key"]) in ck
                                and (commit_sha is None or entry["commit_sha"] == commit_sha) and (kind is None
                                or entry["kind"] == kind) and (scope is None or _scope_matches(entry["scope"], scope))
                                and ("evidence_path" not in entry or cev(entry["evidence_path"],
                                entry["evidence_sha256"]) == "ok")): excluded["contradictory"] += 1
                            continue
                        if entry["status"] != "active": excluded["invalidated"] += 1; continue
                        if _is_expired(entry, now_dt): excluded["expired"] += 1; continue
                        if (rdt := _parse_utc(entry.get("recorded_at"))) is None or rdt > now_dt:
                            excluded["future_dated"] += 1; continue
                        if commit_sha is not None and entry["commit_sha"] != commit_sha:
                            excluded["stale_sha"] += 1; continue
                    if scope is not None and not _scope_matches(entry["scope"], scope):
                        excluded["scope_mismatch"] += 1; continue
                    if kind is not None and entry["kind"] != kind: excluded["kind_mismatch"] += 1; continue
                    if "evidence_path" in entry and (es := cev(entry["evidence_path"],
                                                               entry["evidence_sha256"])) != "ok":
                        if es == _REBOUND: raise ValueError(es)
                        excluded["tampered_evidence"] += 1; rsn = "evidence_file_tampered" if es == "mismatch" else es
                        tampered_entries.append({"id": entry.get("id"), "status": entry.get("status"), "reason": rsn})
                        continue
                    if not include_invalidated and (entry["scope"], entry["subject_key"]) in ck:
                        excluded["contradictory"] += 1; continue
                    matched.append(entry)
                cev.verify_all()
    except ValueError as exc:
        if str(exc) == _REBOUND or mio._is_schema_error(exc): return _q_fail([str(exc)], excluded)
        raise
    return _resp(True, matched_count=len(matched), entries=matched, excluded_counts=excluded,
                 tampered_entries=tampered_entries, active_contradictions=q_contradictions)
def invalidate_entries(store_path: Path | str, *, keep_commit_sha: str | None = None,
                       old_commit_sha: str | None = None, scope: str | None = None, entry_id: str | None = None,
                       reason: str = "manual_invalidation", now_utc: str | datetime | None = None,
                       lock_timeout_s: float = DEFAULT_LOCK_TIMEOUT_S) -> dict[str, Any]:
    now_iso = _format_utc(_resolve_now(now_utc))
    errors = [m for c, m in ((all(s is None for s in (keep_commit_sha, old_commit_sha, scope, entry_id)),
        "missing_invalidation_selector"), (keep_commit_sha is not None and not _re_ok(keep_commit_sha, COMMIT_SHA_RE),
        "invalid_keep_commit_sha"), (old_commit_sha is not None and not _re_ok(old_commit_sha, COMMIT_SHA_RE),
        "invalid_old_commit_sha"), (scope is not None and not isinstance(scope, str), "invalid_scope_filter"),
        (entry_id is not None and not isinstance(entry_id, str), "invalid_entry_id_filter"),
        (not _nonempty(reason), "invalid_reason")) if c]
    if errors: return _resp(False, errors, invalidated_count=0, invalidated_ids=[], reason=reason)
    path, invalidated_ids = mio.validate_path(store_path, "store_path"), []
    _inv_fail = lambda err: _resp(False, [err], invalidated_count=0, invalidated_ids=[], reason=reason, recorded=False)
    try:
        with store_lock(path, timeout_s=lock_timeout_s) as locked_path:
            lp = locked_path or path; store = load_store(lp)
            for e in store["entries"]:
                if (not isinstance(e, dict) or e.get("status") != "active"
                        or (keep_commit_sha is not None and e.get("commit_sha") == keep_commit_sha)
                        or (old_commit_sha is not None and e.get("commit_sha") != old_commit_sha)
                        or (scope is not None and not _scope_matches(e.get("scope"), scope))
                        or (entry_id is not None and e.get("id") != entry_id)): continue
                e["status"], e["invalidation_reason"], e["invalidated_at"] = "invalidated", reason, now_iso
                invalidated_ids.append(str(e.get("id", "")))
            save_store(lp, store) if invalidated_ids else mio._verify_locked_parent(lp)
    except TimeoutError as exc: return _inv_fail(str(exc) or "store_lock_timeout")
    except ValueError as exc:
        if (m := str(exc)) == _REBOUND or m.startswith("store_too_large:") or mio._is_schema_error(exc):
            return _inv_fail(m)
        raise
    return _resp(True, invalidated_count=len(invalidated_ids), invalidated_ids=invalidated_ids, reason=reason)
def audit_store(store_path: Path | str, *, current_commit_sha: str | None = None,
                now_utc: str | datetime | None = None, strict: bool = False) -> dict[str, Any]:
    now_dt, errors, warnings = _resolve_now(now_utc), [], []
    if current_commit_sha is not None and not _re_ok(current_commit_sha, COMMIT_SHA_RE):
        errors.append("invalid_current_commit_sha")
    _af = lambda es: _resp(False, es, strict=strict, total_entries=0, active_entries=0, invalidated_entries=0,
        expired_active_entries=0, stale_sha_active_entries=0, future_dated_entries=0, duplicate_ids=[],
        active_contradictions=[], warnings=[])
    try:
        with mio._pin_store_read(store_path) as (_, store_chk):
            store = load_store(store_path); act_n = inv_n = exp_n = stale_n = fut_n = 0; seen_ids, dup_ids = set(), []
            with mio._make_ev_checker(store_path, store_chk, store["entries"]) as cev:
                for idx, entry in enumerate(store["entries"]):
                    entry_errors = validate_entry(entry); errors.extend(f"entry[{idx}]:{err}" for err in entry_errors)
                    if not isinstance(entry, dict): continue
                    eid = entry.get("id"); lb = eid if _nonempty(eid) else idx
                    if (rdt := _parse_utc(entry.get("recorded_at"))) is not None and rdt > now_dt:
                        fut_n += 1; errors.append(f"future_recorded_at:{lb}")
                    if _nonempty(eid) and eid in seen_ids:
                        errors.append(f"duplicate_id:{eid}"); (eid not in dup_ids and dup_ids.append(eid))
                    elif _nonempty(eid): seen_ids.add(eid)
                    if "evidence_path" in entry:
                        es = cev(entry["evidence_path"], entry.get("evidence_sha256"))
                        if es in ("evidence_path_aliases_store", "evidence_file_missing", "mismatch", _REBOUND):
                            errors.append(f"entry[{idx}]:{'evidence_file_tampered' if es == 'mismatch' else es}:{lb}")
                        elif es == "invalid_evidence_path" and "invalid_evidence_path" not in entry_errors:
                            errors.append(f"entry[{idx}]:invalid_evidence_path:{lb}")
                    if (st := entry.get("status")) == "active":
                        act_n += 1
                        if (edt := _parse_utc(entry.get("expires_at"))) is not None and edt <= now_dt:
                            exp_n += 1; (errors if strict else warnings).append(f"expired_active_entry:{lb}")
                        if current_commit_sha is not None and entry.get("commit_sha") != current_commit_sha:
                            stale_n += 1; (errors if strict else warnings).append(f"stale_sha_active_entry:{lb}")
                    elif st == "invalidated": inv_n += 1
                contradictions, _ = _active_contradictions(store["entries"], now_dt, store_path,
                                                           commit_sha=current_commit_sha, ev_fn=cev)
                errors.extend(f"active_contradiction:{c['scope']}:{c['subject_key']}:{c['entry_ids'][0]}:"
                              f"{c['entry_ids'][1]}" for c in contradictions); cev.verify_all()
    except ValueError as exc:
        if str(exc) == _REBOUND or mio._is_schema_error(exc): return _af([*errors, str(exc)])
        raise
    return _resp(not errors, errors, strict=strict, total_entries=len(store["entries"]), active_entries=act_n,
        invalidated_entries=inv_n, expired_active_entries=exp_n, stale_sha_active_entries=stale_n,
        future_dated_entries=fut_n, duplicate_ids=dup_ids, active_contradictions=contradictions, warnings=warnings)
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--store", required=True)
    common.add_argument("--now", default=None)
    common.add_argument("--format", choices=("json", "markdown"), default="json")
    parser = argparse.ArgumentParser(prog="agent_memory", description="Evidence-backed episodic memory CLI.")
    sub = parser.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record", parents=[common], help="Record an authoritative verified receipt or outcome.")
    rec.add_argument("--entry", default=None)
    rec.add_argument("--id", dest="entry_id", default=None)
    rec.add_argument("--kind", default=None)
    rec.add_argument("--scope", default=None)
    rec.add_argument("--subject-key", default=None)
    rec.add_argument("--summary", default=None)
    rec.add_argument("--commit-sha", default=None)
    rec.add_argument("--build-id", default=None)
    rec.add_argument("--evidence-path", default=None)
    rec.add_argument("--evidence-sha256", default=None)
    rec.add_argument("--verified-outcome", default=None)
    rec.add_argument("--expires-at", default=None)
    rec.add_argument("--source-role", default=None)
    rec.add_argument("--tags", default=None)
    rec.add_argument("--authoritative-receipt", action="store_true")
    qry = sub.add_parser("query", parents=[common], help="Query active, unexpired, SHA-valid memory entries.")
    qry.add_argument("--commit-sha", default=None)
    qry.add_argument("--scope", default=None)
    qry.add_argument("--kind", default=None)
    qry.add_argument("--include-invalidated", action="store_true")
    inv = sub.add_parser("invalidate", parents=[common], help="Invalidate stale, scoped, or superseded entries.")
    inv.add_argument("--keep-commit-sha", default=None)
    inv.add_argument("--old-commit-sha", default=None)
    inv.add_argument("--scope", default=None)
    inv.add_argument("--entry-id", default=None)
    inv.add_argument("--reason", default="manual_invalidation")
    aud = sub.add_parser("audit", parents=[common], help="Audit memory store schema, contradictions, and drift.")
    aud.add_argument("--current-commit-sha", default=None)
    aud.add_argument("--strict", action="store_true")
    return parser
def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    render = lambda p: (_format_markdown(a.command, p) if a.format == "markdown"
                        else json.dumps(p, indent=2, allow_nan=False))
    try:
        if a.command == "record":
            ent = {} if a.entry is None else mio.load_json_object(a.entry, "entry", max_bytes=_max_store_bytes())
            if a.entry_id is not None: ent["id"] = a.entry_id
            ent.update({k: v for k in _REC_FIELDS if (v := getattr(a, k)) is not None})
            if a.tags is not None: ent["tags"] = [t.strip() for t in a.tags.split(",") if t.strip()]
            if a.authoritative_receipt: ent["authoritative_receipt"] = True
            res = record_entry(a.store, ent, evidence_path=a.evidence_path, now_utc=a.now)
        elif a.command == "query": res = query_entries(a.store, commit_sha=a.commit_sha, scope=a.scope, kind=a.kind,
            now_utc=a.now, include_invalidated=a.include_invalidated)
        elif a.command == "invalidate": res = invalidate_entries(a.store, keep_commit_sha=a.keep_commit_sha,
            scope=a.scope, old_commit_sha=a.old_commit_sha, entry_id=a.entry_id, reason=a.reason, now_utc=a.now)
        else: res = audit_store(a.store, current_commit_sha=a.current_commit_sha, now_utc=a.now, strict=a.strict)
        out = render(res)
    except (json.JSONDecodeError, OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        err = "json_max_depth_exceeded" if isinstance(exc, RecursionError) else (str(exc) or exc.__class__.__name__)
        res = _resp(False, [err]); out = render(res)
    print(out); return 0 if res.get("valid") else 1
if __name__ == "__main__": raise SystemExit(main())
