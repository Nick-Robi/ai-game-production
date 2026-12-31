from __future__ import annotations
import errno as _E, json, os, stat, sys, time
from contextlib import ExitStack as _ES, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
_SCHEMA_VERSION, _SUPPORTED_SCHEMA_VERSIONS = "1.0.0", frozenset({"1.0.0"})
_NT, _PX, _VE, _OE, _B, _T, _F, _N, _P, _is = (
    os.name == "nt", os.name == "posix", ValueError, OSError, BaseException, True, False, None, Path, isinstance)
_REG, _LNK, _ABSP = stat.S_ISREG, stat.S_ISLNK, os.path.abspath
_O_NOF, _O_CLX, _O_NBLK, _O_BIN = (getattr(os, "O_" + n, 0) for n in ("NOFOLLOW", "CLOEXEC", "NONBLOCK", "BINARY"))
_O_LK, _LKS = os.O_CREAT | os.O_RDWR | _O_NOF | _O_CLX | _O_NBLK, (".lock", ".publock")
_LOCK_ERRNOS = frozenset({_E.EACCES, _E.EAGAIN, getattr(_E, "EWOULDBLOCK", _E.EAGAIN), _E.EDEADLK})
_R, _NO_EV, _CONFLICT, _SYM, _EFM, _ALS, _SPC, _EDM, _JMD, _INU, _USV, _ISV, _ISF, _ISP = (
    "store_path_rebound invalid_evidence_path evidence_file_conflict symlink_forbidden evidence_file_missing "
    "evidence_path_aliases_store store_path_conflict evidence_digest_mismatch json_max_depth_exceeded invalid_now_utc "
    "unsupported_schema_version invalid_schema_version invalid_store_format invalid_store_path").split()
def _raise(e: BaseException) -> Any: raise e
def _try(fn: Any, d: Any = _N, exc: Any = _OE) -> Any:
    try: return fn()
    except exc: return d
_I, _fi = (lambda s: (s.st_dev, s.st_ino)), (lambda fd: _I(os.fstat(fd)))
_V = (lambda s: (s.st_size, s.st_mtime_ns)) if _NT else (lambda s: (s.st_size, s.st_mtime_ns, s.st_ctime_ns))
_parse_utc = lambda v: (_N if not _is(v, str) or not v.strip() or v.strip() != v else _try(lambda: dt.astimezone(
    timezone.utc) if (dt := datetime.fromisoformat(f"{v[:-1]}+00:00" if v.endswith("Z") else v)).tzinfo is not _N
    and dt.utcoffset() is not _N else _N, _N, (_VE, OverflowError)))
_resolve_now = lambda v: (datetime.now(timezone.utc) if v is _N else p if _is(v, str) and (p := _parse_utc(v)) is not _N
    else p if _is(v, datetime) and (p := _try(lambda: v.astimezone(timezone.utc) if v.tzinfo and v.utcoffset() is not _N
    else _N, _N, (_VE, OverflowError))) is not _N else _raise(_VE(_INU)))
_format_utc = lambda dt: dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
_nonempty, _ev_err = (lambda v: _is(v, str) and bool(v.strip())), (
    lambda st: _EDM if st in ("mismatch", "no_expected_sha") else st)
_is_expired = lambda e, dt: (x := _parse_utc(e.get("expires_at"))) is _N or x <= dt
_resp = lambda ok, errs=_N, **kw: {"schema_version": _SCHEMA_VERSION, "verdict": "PASS" if ok else "FAIL",
    "valid": ok, **kw, "errors": list(errs or [])}
_rec_fail = lambda e: _resp(_F, e, entry=_N, invalidated_contradictions=[], recorded=_F, deduplicated=_F,
    idempotent_duplicate=_F)
_q_fail = lambda e, x: _resp(_F, e, matched_count=0, entries=[], excluded_counts=x, tampered_entries=[],
    active_contradictions=[])
_scope_matches = lambda es, s: _is(es, str) and (
    (n := s.rstrip("/") if s != "/" else s) == es or es.startswith(f"{n}/"))
_norm_ev_path = lambda p: (
    p.parent.resolve(strict=_F) / p.name if p.name not in ("", ".", "..") else p.resolve(strict=_F))
_is_live_entry = lambda e, dt: (e.get("status") == "active" and not _is_expired(e, dt)
    and (r := _parse_utc(e.get("recorded_at"))) is not _N and r <= dt)
def _format_markdown(cmd: str, p: dict[str, Any]) -> str:
    g, e = p.get, p.get("entry")
    body = ([f"- Entry: `{e.get('id')}` (`{e.get('kind')}`, `{e.get('verified_outcome')}`)",
             *([f"- Invalidated contradictions: `{', '.join(ic)}`"] if (ic := g("invalidated_contradictions")) else ())]
            if cmd == "record" and _is(e, dict) else [f"- Matched: {g('matched_count', 0)}",
             *(f"- `{x['id']}` [{x['commit_sha']}] `{x['scope']}` ({x['verified_outcome']})" for x in g("entries", []))]
            if cmd == "query" else [f"- Invalidated: {g('invalidated_count', 0)} (`{g('reason')}`)"]
            if cmd == "invalidate" else ["- Entries: " + " ".join(f"{k}={g(f, 0)}" for k, f in (
             ("total", "total_entries"), ("active", "active_entries"), ("invalidated", "invalidated_entries"),
             ("expired", "expired_active_entries"), ("stale_sha", "stale_sha_active_entries"),
             ("future", "future_dated_entries")))] if cmd == "audit" else ())
    return "\n".join([f"# Agent Memory `{cmd}`: {'PASS' if g('valid') else 'FAIL'}", *body,
                      *(f"- {t}: {x}" for t, k in (("WARN", "warnings"), ("ERROR", "errors")) for x in g(k, ()))])
def _check_schema_version(sv: Any, exp: str = _SCHEMA_VERSION) -> None:
    if not _is(exp, str) or exp not in _SUPPORTED_SCHEMA_VERSIONS: raise _VE(f"{_USV}:{exp}")
    if not _is(sv, str) or not sv.strip(): raise _VE(_ISV)
    if sv != exp or sv not in _SUPPORTED_SCHEMA_VERSIONS: raise _VE(f"{_USV}:{sv}")
_is_schema_error = lambda exc: (m := str(exc)) == _ISV or m.startswith(f"{_USV}:")
def _find_active_contradictions(entries: list[Any], is_valid: Any, pairs: Any, now_dt: Any = _N, *,
                                check_ev: Any = _N, commit_sha: str | None = _N) -> Any:
    by_k: dict[tuple[str, str], list[Any]] = {}; ce = check_ev
    for e in entries:
        if not (_is(e, dict) and (g := e.get)("status") == "active" and g("self_note") is not _T
                and g("authoritative_receipt") is _T and is_valid(e) and _nonempty(sc := g("scope"))
                and _nonempty(sj := g("subject_key")) and (commit_sha is _N or g("commit_sha") == commit_sha)
                and (now_dt is _N or _is_live_entry(e, now_dt))): continue
        if ce is not _N and "evidence_path" in e and (es := ce(e)) != "ok":
            if es == _R: raise _VE(_R)
            continue
        by_k.setdefault((sc, sj), []).append(e)
    cs = [{"scope": sc, "subject_key": sj, "entry_ids": [a.get("id"), b.get("id")], "outcomes": [oa, ob]}
          for (sc, sj), g in sorted(by_k.items()) for i, a in enumerate(g) if _is(oa := a.get("verified_outcome"), str)
          for b in g[i + 1:] if _is(ob := b.get("verified_outcome"), str) and frozenset({oa, ob}) in pairs]
    return cs, {(c["scope"], c["subject_key"]) for c in cs}
def _nt_norm_path(t: str) -> str:
    if not _NT: return t
    u = t.replace("/", "\\")
    p = _P(("\\\\" + u[8:]) if len(u) >= 8 and u[:4] in ("\\\\?\\", "\\\\.\\") and u[4:8].upper() == "UNC\\"
           else (u[4:] if u.startswith(("\\\\?\\", "\\\\.\\")) else t))
    ps = list(p.parts); i = int(bool((p.anchor or p.drive) and ps))
    o = [*ps[:i], *(x if x in ("", ".", "..") else c for x in ps[i:]
                    if x in ("", ".", "..") or (c := x.split(":", 1)[0].rstrip(". ")))]
    return str(_P(*o)) if o else str(p)
_RES_FNS = (lambda x: str(_P(x).resolve(strict=_F)), _ABSP)
_has_lks = lambda ks: any(_P(k).name.lower().endswith(_LKS) for k in ks)
_norm_k = lambda f, s: _try(lambda: os.path.normcase(_nt_norm_path(f(s))))
def _canon_keys(t: str) -> set[str]:
    n = _nt_norm_path(t); ab = [v for q in (t, n) if (v := _try(lambda _q=q: _ABSP(_q)))]
    return {v for s in {t, n, *ab, *map(_nt_norm_path, ab)} for f in _RES_FNS if (v := _norm_k(f, s))}
def _check_existing_ev(m: Any, tgt: Path, raw: bytes, dir_fd: int | None) -> tuple[bool, str | None]:
    try: fd, _, fst = m._open_reg_fd(tgt.name if dir_fd is not _N else tgt, dir_fd)
    except _OE as e: return _F, (_NO_EV if e.errno in (_E.ELOOP, _E.EINVAL, _E.EISDIR) else _CONFLICT)
    with os.fdopen(fd, "rb") as h: return _F, (_N if fst.st_size == len(raw) and h.read() == raw else _CONFLICT)
def _open_lock_fh(m: Any, ct: Path, lp: Path) -> Any:
    if not _PX: return (_raise(_VE(f"{_SYM}:{lp}")) if lp.is_symlink() else lp.open("a+b", buffering=0)), _N, _N
    try: dfd = m._open_dir_fd(ct.parent)
    except _OE as e: return (_N, _N, _N) if e.errno in (_E.ELOOP, _E.ENOTDIR, _E.ENOENT) else _raise(e)
    try:
        lfd = os.open(lp.name, _O_LK, 0o600, dir_fd=dfd)
        return (os.close(lfd), _raise(_VE(f"{_ISP}:{lp}")))[1] if not _REG(os.fstat(lfd).st_mode) else (
            os.fdopen(lfd, "r+b", buffering=0), dfd, _fi(dfd))
    except _B as e: os.close(dfd); raise (_VE(f"{_SYM}:{lp}") if _is(e, _OE) and e.errno == _E.ELOOP else e)
def _unlink_if_id(m: Any, nm: Any, dfd: int | None, fid: Any) -> bool:
    if fid is _N: return _F
    st = m._fs(str(nm), dfd) if dfd is not _N else _try(lambda: os.lstat(_P(nm)))
    if st is _N or _LNK(st.st_mode) or not _REG(st.st_mode) or _I(st) != fid: return _F
    m._unlink_fd(str(nm), dfd) if dfd is not _N else _try(_P(nm).unlink); return _T
def _verify_pub_file(m: Any, tgt: Path, dfd: int | None, expect_fid: Any, expect_raw: bytes | None) -> Any:
    try: fd, lst, fst = m._open_reg_fd(tgt.name if dfd is not _N else tgt, dfd)
    except _OE: return _F, _N
    with os.fdopen(fd, "rb") as h: data = h.read()
    ef = _I(fst)
    return (_I(lst) == ef and (expect_fid is _N or ef == expect_fid)
            and (expect_raw is _N or (fst.st_size == len(expect_raw) and data == expect_raw))), ef
def _save_rollback(m: Any, dfd: int | None, p: Path, co: bool, had: bool, bak: str | None, bfid: Any,
                   pb: bytes | None, tf: Any, cfid: Any, own_dr: Any, st: _ES) -> None:
    ids = tuple(dict.fromkeys(x for x in (tf, cfid) if x is not _N))
    if dfd is not _N:
        if co or not had: [_unlink_if_id(m, p.name, dfd, fid) for fid in ids]
        else:
            if (bak is not _N and bfid is not _N and (bs := m._fs(bak, dfd)) is not _N and not _LNK(bs.st_mode)
                    and _I(bs) == bfid and _try(lambda: (m._rep(bak, p.name, dfd), _T)[1], _F)
                    and _verify_pub_file(m, p, dfd, bfid, pb)[0]): return
            if pb is not _N: _try(lambda: m._rep(m._write_temp(_P("."), ".rb-", ".json", pb, dfd, st)[0], p.name, dfd))
    elif not own_dr() and not p.is_symlink():
        if co or not had: [_unlink_if_id(m, p, _N, fid) for fid in ids]
        elif pb is not _N: _try(lambda: m._rep(m._write_temp(p.parent, ".rb-am-", ".json", pb, _N, st)[0], p, _N))
@contextmanager
def _pin_store_read_cm(m: Any, store_path: Any) -> Any:
    path = m._prep_store_path(store_path, _ISP)
    if (e_ := m._active_lock_entry(path)) is not _N or (ex := m._active_read_entry(path)) is not _N:
        fn = (lambda: m._verify_locked_parent(path)) if e_ is not _N else ex[4]; fn(); yield path, fn; return
    rpar, ct = _P(_ABSP(_nt_norm_path(str(path)))).parent, m._canon_lock_target(path); rlk = m._is_link_dir(rpar)
    if ct.is_symlink(): raise _VE(f"{_ISP}:{path}")
    rdfd = hd = rpid = rfid = _N
    _dr = lambda: m._D(ct.parent, rpid) or (not rlk and m._is_link_dir(rpar)) or m._S(rpar, _T) != rpid
    _st0 = lambda: m._fs(ct.name, rdfd) if rdfd is not _N else _try(lambda: os.lstat(ct))
    with _ES() as st:
        try: rdfd, hd, rpid = m._pin_dir(ct.parent); st.callback(m._close_dir, rdfd, hd)
        except _OE as e:
            if e.errno != _E.ENOENT: raise _VE(f"{_ISP}:{path}") from e
        if rpid is not _N:
            if _dr(): raise _VE(_R)
            if (s0 := _st0()) is not _N:
                rfid = (_I(s0), _V(s0)) if _REG(s0.st_mode) else _raise(_VE(f"{_ISP}:{path}"))
        def chk():
            if rpid is _N: return _raise(_VE(_R)) if m._S(ct.parent) or m._S(rpar, _T) else _N
            (_dr() and _raise(_VE(_R))); c = _st0()
            if (rfid is _N and (c is not _N or m._S(path, _T) is not _N)) or (
                    rfid is not _N and (c is _N or not _REG(c.st_mode) or (_I(c), _V(c)) != rfid
                                        or m._S(ct) != rfid[0] or m._S(path, _T) != rfid[0])): raise _VE(_R)
        rm, ks = m._read_map(), list(dict.fromkeys((m._lex_key(path), m._lex_key(ct))))
        for k in ks: rm.setdefault(k, []).append((rpid, rfid, ct, rdfd, chk))
        try: yield path, chk
        finally: m._pop_keys(rm, ks)
def _ev_state_op(m: Any, dfd: int | None, nm: str, tgt: Path, create: bool, fn: Any) -> Any:
    lnm = f"{nm}.evtx.lock"; lp = tgt.parent / lnm
    with m._PATH_LOCKS_GUARD: tl = m._tl_for(lp)
    with tl:
        fh = _N; lk = _F
        try:
            if dfd is not _N:
                if (st0 := m._fs(lnm, dfd)) is not _N and not _REG(st0.st_mode): return _N
                fl = os.O_RDWR | _O_NOF | _O_CLX | _O_NBLK | (os.O_CREAT if create else 0)
                fd = _try(lambda: os.open(lnm, fl, 0o600, dir_fd=dfd))
            else:
                if (not create and not lp.exists()) or lp.is_symlink(): return _N
                if (st0 := _try(lambda: os.lstat(lp))) is not _N and not _REG(st0.st_mode): return _N
                fd = _try(lambda: os.open(str(lp), os.O_RDWR | _O_BIN | (os.O_CREAT if create else 0), 0o600))
            if fd is _N or (not _REG(os.fstat(fd).st_mode) and (os.close(fd) or _T)): return _N
            fh = os.fdopen(fd, "r+b", buffering=0); dl = time.monotonic() + 5.0
            while _T:
                try: m._os_lock_op(fh, _T); lk = _T; break
                except _OE as e:
                    if not _is(e, (BlockingIOError, PermissionError)) and e.errno not in _LOCK_ERRNOS: return _N
                    if (rem := dl - time.monotonic()) <= 0.0: return _N
                    time.sleep(min(0.005, rem))
            fh.seek(0); raw = fh.read()
            cur = _try(lambda: json.loads(raw[1:].decode("utf-8")), {}, (UnicodeError, _VE)) if len(raw) > 1 else {}
            res, nxt = fn(cur if _is(cur, dict) else {})
            if nxt is not _N:
                out = b"\n" + json.dumps(nxt, separators=(",", ":"), sort_keys=_T).encode("utf-8")
                fh.seek(0); fh.write(out); fh.truncate(len(out)); fh.flush()
            return res
        finally:
            if fh is not _N: (lk and _try(lambda: m._os_lock_op(fh, _F))); _try(fh.close)
def _ev_fid_op(m: Any, ed: int | None, nm: str, ef: Any, tgt: Path, create: bool, op: Any) -> Any:
    fk = f"{ef[0]}:{ef[1]}"
    def _tr(st: dict[str, Any]) -> tuple[Any, dict[str, Any] | None]:
        cf = (_I(s) if (s := m._fs(nm, ed)) else _N) if ed is not _N else m._S(tgt)
        ck, raw = (_N if cf is _N else f"{cf[0]}:{cf[1]}"), st.get("fids")
        fs = {k: v for k, v in (raw.items() if _is(raw, dict) else ())
              if _is(k, str) and _is(v, dict) and (k in (ck, fk) or v.get("holders"))}
        res, nxt = op(fs, fk, fs.get(fk)); return res, (_N if nxt is _N else {"fids": nxt})
    return _ev_state_op(m, ed, nm, tgt, create, _tr)
def _ev_tx_register(m: Any, dfd: int | None, nm: str, ef: Any, tgt: Path, tid: str, c_: bool, cr: bool) -> bool:
    def _op(fs: dict[str, Any], fk: str, rec: Any) -> Any:
        if not cr and (rec is _N or rec.get("committed")): return _F, _N
        hs = [x for x in (rec or {}).get("holders", []) if _is(x, str)]
        if tid not in hs: hs.append(tid)
        fs[fk] = {"holders": hs, "committed": bool((rec or {}).get("committed")) if cr else _F}; return _T, fs
    return bool(_ev_fid_op(m, dfd, nm, ef, tgt, c_, _op))
def _ev_tx_release(m: Any, ed: int | None, nm: str, ef: Any, tgt: Path, tid: str, unlink: bool) -> None:
    def _op(fs: dict[str, Any], fk: str, rec: Any) -> Any:
        if rec is _N: return _F, _N
        hs = [x for x in rec.get("holders", []) if _is(x, str) and x != tid]
        if rec.get("committed") or hs: fs[fk] = {"holders": hs, "committed": bool(rec.get("committed"))}; return _F, fs
        (unlink and _unlink_if_id(m, nm if ed is not _N else tgt, ed, ef)); fs.pop(fk, _N); return _T, fs
    _ev_fid_op(m, ed, nm, ef, tgt, _F, _op)
_ev_tx_drop = lambda m, ed, nm, ef, tgt, tid: _ev_tx_release(m, ed, nm, ef, tgt, tid, _F)
def _ev_tx_adopt(m: Any, resolved_path: Any, ef: Any, tx: dict[str, Any] | None) -> bool:
    if tx is _N or tx.get("ev") is not _N or ef is _N or resolved_path is _N: return _F
    tgt = _P(resolved_path); nm = tgt.name
    if not (tgt.parent / f"{nm}.evtx.lock").exists() or (p_ := _try(lambda: m._pin_dir(tgt.parent))) is _N: return _F
    if _ev_tx_register(m, p_[0], nm, ef, tgt, tx["id"], _F, _F):
        tx["ev"] = (p_[0], nm, ef, tgt, tx["id"]); tx["st"].callback(m._close_dir, p_[0], p_[1]); return _T
    m._close_dir(p_[0], p_[1]); return _F
_ev_set_cm = lambda tid=_N: (lambda fs, fk, r: (_F, _N) if r is _N else (fs.__setitem__(
    fk, {"holders": [x for x in r.get("holders", []) if _is(x, str) and x != tid], "committed": _T}), (_T, fs))[1])
def _ev_tx_mark_committed(m: Any, raw_path: Any) -> None:
    if (t := m.path_text(raw_path)) is _N: return
    tgt = m._canon_lock_target(_P(t)); nm = tgt.name
    if not (tgt.parent / f"{nm}.evtx.lock").exists() or (ef := m._S(tgt)) is _N: return
    if (p_ := _try(lambda: m._pin_dir(tgt.parent))) is _N: return
    try: _ev_fid_op(m, p_[0], nm, ef, tgt, _F, _ev_set_cm())
    finally: m._close_dir(p_[0], p_[1])
def _commit_tx(m: Any, tx: dict[str, Any] | None) -> None:
    if tx is _N or tx.get("aborted"): return
    tx["committed"] = _T
    if (ev := tx.get("ev")) is not _N: ed, nm, ef, tgt, tid = ev; _ev_fid_op(m, ed, nm, ef, tgt, _F, _ev_set_cm(tid))
def _abort_tx(m: Any, tx: dict[str, Any] | None) -> None:
    if tx is _N or tx.get("committed") or tx.get("aborted"): return
    tx["aborted"] = _T
    if (ev := tx.get("ev")) is not _N: tx["ev"] = _N; _ev_tx_release(m, *ev, _T)
_ev_pins = lambda tls: tls.__dict__.setdefault("ev_pins", [])
_cur_ev_pin = lambda m: ps[-1] if (ps := _ev_pins(m._ACTIVE_LOCK_STATE)) else _N
_ev_prop = lambda m, ks: ks and [(fr.__setitem__("rebound", _T), fr["rkeys"].update(ov))
    for fr in _ev_pins(m._ACTIVE_LOCK_STATE) if (ov := ks & (fr["map"].keys() | fr["rkeys"]))]
def _mark_ev_rebound(m: Any, par: Any = _N) -> bool:
    if (fr := _cur_ev_pin(m)) is _N: return _F
    ks = set(fr["map"]) | fr["rkeys"] | ({m._lex_key(par)} if par is not _N else set())
    fr["rebound"] = _T; fr["rkeys"].update(ks); _ev_prop(m, ks); return _T
_ev_pin_lookup = lambda m, par: next(
    (e for fr in reversed(_ev_pins(m._ACTIVE_LOCK_STATE)) if (e := fr["map"].get(m._lex_key(par))) is not _N), _N)
def _any_ev_rebound(m: Any) -> bool:
    if (fr := _cur_ev_pin(m)) is _N: return _F
    dr = {k for k, (par, pid, _, _) in fr["map"].items() if m._D(par, pid)}
    if not (dr or fr["rebound"]): return _F
    ks = dr or fr["rkeys"] or set(fr["map"]); fr["rebound"] = _T; fr["rkeys"].update(ks); _ev_prop(m, ks); return _T
def _add_ev_pin(m: Any, fr: dict[str, Any], st: _ES, raw: Any) -> None:
    if (t := m.path_text(raw)) is _N or not (ap := _P(_ABSP(_nt_norm_path(t) if _NT else t))).name: return
    par, k = ap.parent, m._lex_key(ap.parent)
    if k in fr["map"]: return
    anc = [o for o in _ev_pins(m._ACTIVE_LOCK_STATE) if o is not fr and (k in o["map"] or k in o["rkeys"])]
    if (p_ := _N if m._is_link_dir(par) or not par.exists() else _try(lambda: m._pin_dir(par))) is _N:
        (anc and (fr.__setitem__("rebound", _T), fr["rkeys"].add(k), _ev_prop(m, {k}))); return
    dfd, hd, pid = p_; st.callback(m._close_dir, dfd, hd)
    if pid is _N or m._D(par, pid) or any(
            o["rebound"] or k in o["rkeys"] or (k in o["map"] and o["map"][k][1] != pid) for o in anc):
        fr["rebound"] = _T; fr["rkeys"].add(k); _ev_prop(m, {k}); return
    fr["map"][k] = (par, pid, dfd, hd)
@contextmanager
def _pin_ev_parents_cm(m: Any, raw_paths: Any) -> Any:
    fr: dict[str, Any] = {"map": {}, "rebound": _F, "rkeys": set()}
    with _ES() as st:
        [_add_ev_pin(m, fr, st, r) for r in raw_paths]; _ev_pins(m._ACTIVE_LOCK_STATE).append(fr)
        try: yield fr, st; ((fr["rebound"] or _any_ev_rebound(m)) and _raise(_VE(_R)))
        finally: _try(lambda: _any_ev_rebound(m)); _ev_pins(m._ACTIVE_LOCK_STATE).pop()
class _EvChecker:
    def __init__(self, m: Any, sp: Any, chk: Any, entries: Any) -> None:
        self.m, self.sp, self.chk, self.entries, self.c, self.pr, self.rb = m, sp, chk, entries or (), {}, {}, _F
        self.st, self.fr = _ES(), {"map": {}, "rebound": _F, "rkeys": set()}
    def __enter__(self) -> _EvChecker:
        m = self.m; pts = list(dict.fromkeys(pt for e in self.entries if _is(e, dict)
            and (pt := m.path_text(e.get("evidence_path"))) is not _N))
        [_add_ev_pin(m, self.fr, self.st, pt) for pt in pts]; _ev_pins(m._ACTIVE_LOCK_STATE).append(self.fr)
        try:
            self.chk and self.chk(); [self.pr.__setitem__(pt, m._ev_meta(pt)) for pt in pts]
            if self.fr["rebound"] or _any_ev_rebound(m): self.rb = _T
        except _B: self.__exit__(*sys.exc_info()); raise
        return self
    def _recheck(self, pt: str, sh_k: str | None, st0: str, s0: Any) -> None:
        st2, s2 = self.m._confirm_ev(pt, sh_k, s0, want=_N)
        if st2 != st0 or (s0 is not _N and (s2 is _N or s2[8] != s0[8])) or (s0 is _N and s2 is not _N):
            self.rb = _T; raise _VE(_R)
    def __call__(self, ep: Any, sh: Any) -> str:
        m = self.m; self.chk and self.chk()
        if self.rb or _any_ev_rebound(m): self.rb = _T; return _R
        if (pt := m.path_text(ep)) is _N or m.aliases_store(pt, self.sp): return _NO_EV if pt is _N else _ALS
        sh_k = sh if _is(sh, str) else _N; k = (pt, sh_k)
        if k in self.c: st0, s0 = self.c[k]; self._recheck(pt, sh_k, st0, s0); return st0
        if pt not in self.pr: _add_ev_pin(m, self.fr, self.st, pt); self.pr[pt] = m._ev_meta(pt)
        pre = self.pr[pt]; st, _, dig = m.verify_evidence_file(pt, sh); self.chk and self.chk()
        if st == _R or self.rb or _any_ev_rebound(m): self.rb = _T; return _R
        if st in ("ok", "mismatch", "no_expected_sha"):
            st2, s_ = (_R, _N) if pre is _N else m._confirm_ev(pt, sh_k, pre, want=_N)
            if st2 != st or s_ is _N or (dig is not _N and s_[8] != dig): self.rb = _T; return _R
            self.c[k] = (st, s_); return st
        st2, s_ = (_R, _N) if pre is not _N else m._confirm_ev(pt, sh_k, _N, want=_N)
        if st2 != st or s_ is not _N: self.rb = _T; return _R
        self.c[k] = (st, _N); return st
    def verify_all(self) -> None:
        self.chk and self.chk(); ((self.rb or _any_ev_rebound(self.m)) and _raise(_VE(_R)))
        for (pt, sh_k), (st0, s0) in list(self.c.items()): self._recheck(pt, sh_k, st0, s0)
    def __exit__(self, et: Any, ev: Any, tb: Any) -> None:
        try:
            if et is _N: self.chk and self.chk(); ((self.rb or self.fr["rebound"] or _any_ev_rebound(self.m))
                                                   and _raise(_VE(_R)))
        finally:
            if (ps := _ev_pins(self.m._ACTIVE_LOCK_STATE)) and ps[-1] is self.fr:
                (self.rb and _mark_ev_rebound(self.m)); _try(lambda: _any_ev_rebound(self.m)); ps.pop()
            self.st.close()
