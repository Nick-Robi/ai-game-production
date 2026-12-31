from __future__ import annotations
import ctypes, errno as _E, hashlib, json, math, os, secrets, stat, sys, tempfile, threading, time
from contextlib import ExitStack as _ES, contextmanager; from pathlib import Path; from typing import Any, Iterator
from scripts import memory_tx_io as _tx
from scripts.memory_tx_io import (
    _canon_keys, _check_schema_version, _ev_err, _fi, _find_active_contradictions, _format_markdown, _format_utc,
    _has_lks, _I, _is_expired, _is_live_entry, _is_schema_error, _nonempty, _norm_ev_path, _norm_k, _nt_norm_path,
    _parse_utc, _q_fail, _raise, _rec_fail, _resolve_now, _resp, _scope_matches, _try, _V)
_ME = sys.modules[__name__]
msvcrt, fcntl = (__import__("msvcrt"), None) if os.name == "nt" else (None, __import__("fcntl"))
SCHEMA_VERSION, MAX_STORE_BYTES, DEFAULT_LOCK_TIMEOUT_S, MAX_JSON_DEPTH, SUPPORTED_SCHEMA_VERSIONS = (
    "1.0.0", 16 * 1024 * 1024, 120.0, 64, frozenset({"1.0.0"}))
_IS_JUNCTION, _PATH_LOCKS_GUARD, _PATH_LOCKS, _ACTIVE_LOCK_STATE, _LOCK_ERRNOS = (
    getattr(os.path, "isjunction", lambda _: False), threading.Lock(), {}, threading.local(), _tx._LOCK_ERRNOS)
_O_DIR, _O_NOF, _O_CLX, _O_NBLK, _O_BIN = (
    getattr(os, "O_" + n, 0) for n in ("DIRECTORY", "NOFOLLOW", "CLOEXEC", "NONBLOCK", "BINARY"))
_O_RO, _O_TMP, _INV_H, _NT, _PX, _VE, _OE, _REG, _LNK, _DIR, _ABSP, _P, _B, _T, _F, _N, _is, _N3, _K32 = (
    os.O_RDONLY | _O_NOF | _O_CLX | _O_NBLK | _O_BIN, os.O_CREAT | os.O_EXCL | os.O_WRONLY | _O_NOF | _O_CLX,
    ctypes.c_void_p(-1).value, os.name == "nt", os.name == "posix", ValueError, OSError, stat.S_ISREG, stat.S_ISLNK,
    stat.S_ISDIR, os.path.abspath, Path, BaseException, True, False, None, isinstance, (None, None, None), None)
_R, _NO_EV, _CONFLICT, _SYM, _TOO, _ALS, _EFM, _ISF, _USV, _SPC, _JMD, _ILT, _ISP, _ISV, _EDM, _IEB, _INU = (
    "store_path_rebound invalid_evidence_path evidence_file_conflict symlink_forbidden store_lock_timeout "
    "evidence_path_aliases_store evidence_file_missing invalid_store_format unsupported_schema_version store_path_"
    "conflict json_max_depth_exceeded invalid_lock_timeout invalid_store_path invalid_schema_version evidence_digest_"
    "mismatch invalid_evidence_bytes invalid_now_utc").split()
if _NT:
    _K32, _vp, _u = ctypes.WinDLL("kernel32", use_last_error=_T), ctypes.c_void_p, ctypes.c_uint32
    _K32.CreateFileW.argtypes, _K32.CreateFileW.restype, _K32.CloseHandle.argtypes, _K32.CloseHandle.restype = (
        ctypes.c_wchar_p, _u, _u, _vp, _u, _u, _vp), _vp, (_vp,), ctypes.c_int
_wcl = lambda h: _K32.CloseHandle(h) if _K32 and h not in (0, _N, _INV_H) else _N
_wcf = lambda p, a, s, f: h if (h := _K32.CreateFileW(str(p), a, s, _N, 3, f, _N)) not in (0, _N, _INV_H) else _raise(
    ctypes.WinError(ctypes.get_last_error()))
_win_pin_dir = lambda d: (_raise(_OE(_E.ELOOP, "l")) if _is_link_dir(d) else (
    lambda h: (_wcl(h), _raise(_OE(_E.ELOOP, "l")))[1] if _is_link_dir(d) else h)(_wcf(d, 1, 3, 0x02200000)))
def _win_open_ro(p):
    h = _wcf(p, 0x80000000, 1, 0x00200080)
    try: return msvcrt.open_osfhandle(h, os.O_RDONLY)
    except _B: _wcl(h); raise
def _open_dir_fd(p): return os.open(str(p), os.O_RDONLY | _O_DIR | _O_NOF | _O_CLX)
def _unlink_fd(bn, dfd): return _try(lambda: os.unlink(bn, dir_fd=dfd))
_unlink_if_id = lambda nm, dfd, fid: _tx._unlink_if_id(_ME, nm, dfd, fid)
_pin_dir = lambda d: ((fd := _open_dir_fd(d)), _N, _fi(fd)) if _PX else (_N, _win_pin_dir(d), _S(d))
_close_dir = lambda d, h: os.close(d) if d is not _N else _wcl(h)
_rep = lambda a, b, d: os.replace(a, b, src_dir_fd=d, dst_dir_fd=d) if d is not _N else os.replace(a, b)
def no_nan(tok: str) -> Any: raise _VE(f"non_finite_json:{tok}")
def check_json_depth(obj: Any, max_depth: int = MAX_JSON_DEPTH) -> None:
    st, ct = [(obj, 0)], (dict, list, tuple)
    while st:
        if _is((c := (it := st.pop())[0]), ct):
            if (n := it[1] + 1) > max_depth: raise _VE(_JMD)
            st.extend((v, n) for v in (c.values() if _is(c, dict) else c) if _is(v, ct))
def validate_path(raw: Any, label: str = "path") -> Path:
    if not _is(raw, (str, os.PathLike)): raise _VE(f"invalid_{label}")
    return _P(t) if _is(t := os.fspath(raw), str) and t.strip() and "\x00" not in t else _raise(_VE(
        f"empty_{label}" if not _is(t, str) or not t.strip() else f"null_byte_in_{label}"))
def path_text(raw: Any) -> str | None:
    return t if _is(raw, (str, os.PathLike)) and _is(t := os.fspath(raw), str) and t.strip() and "\x00" not in t else _N
def canon_key(raw: Any) -> str | None:
    return next((v for f in _tx._RES_FNS if (v := _norm_k(f, _nt_norm_path(t)))), _N) if (t := path_text(raw)) else _N
_is_reserved_lock_path = lambda r: (t := path_text(r)) is not _N and _has_lks(_canon_keys(t))
def aliases_store(evidence_path: Path | str, store_path: Path | str) -> bool:
    if (et := path_text(evidence_path)) is _N or (st := path_text(store_path)) is _N: return _F
    if _has_lks(ek := _canon_keys(et)): return _T
    sn = _nt_norm_path(st); sr = [v] if (v := _try(lambda: str(_P(sn).resolve(strict=_F)))) else []
    tg = list(dict.fromkeys(f"{b}{s}" for b in (st, sn, *sr) for s in ("", ".lock", ".publock", ".publock.lock")))
    return bool(ek & {k for t in tg for k in _canon_keys(t)}) or any(_same_file(_P(et), _P(t)) for t in tg)
def _hash_fd(fd):
    d = hashlib.sha256()
    while c := os.read(fd, 65536): d.update(c)
    return d.hexdigest()
def _open_reg_fd(tgt, dfd=_N):
    if (lst := (os.lstat(tgt) if dfd is _N else _fs(str(tgt), dfd))) is _N: raise FileNotFoundError()
    if not _REG(m := lst.st_mode): raise _OE(_E.ELOOP if _LNK(m) else (_E.EISDIR if _DIR(m) else _E.EINVAL), "m")
    fd = _win_open_ro(tgt) if _NT and dfd is _N else os.open(str(tgt), _O_RO, **({} if dfd is _N else {"dir_fd": dfd}))
    if not _REG((fst := os.fstat(fd)).st_mode): os.close(fd); raise _OE(_E.EINVAL, "nr")
    return fd, lst, fst
def hash_file(path: Path) -> str:
    with os.fdopen(_open_reg_fd(path)[0], "rb", buffering=0) as h: return _hash_fd(h.fileno())
def compute_file_sha256(evidence_path: Path | str) -> str:
    try: return hash_file(p := validate_path(evidence_path, "evidence_path"))
    except _OE as exc: raise _VE(f"{_NO_EV}:{p}") from exc
_res_ev = lambda ap, par: _try(lambda: ap.resolve(strict=_T)) if _NT else (par.resolve(strict=_F) / ap.name)
_any_ev_rebound, _pin_ev_parents = (lambda: _tx._any_ev_rebound(_ME)), (lambda *rs: _tx._pin_ev_parents_cm(_ME, rs))
def _open_ev_dir(par):
    if (ep := _tx._ev_pin_lookup(_ME, par)) is not _N:
        return (*_N3, _F, _R) if (_D(ep[0], ep[1]) and (_tx._mark_ev_rebound(_ME, par) or _T)) else (
            (ep[2] if _PX else _N), _N, ep[1], _F, _N)
    if _PX and (e := next((x for s in _lock_map().values() for x in s if x[3] and x[4] is not _N
                           and _lex_key(x[2].parent) == _lex_key(par)), _N)):
        return (*_N3, _F, _R) if _D(par, e[0]) else (e[4], _N, e[0], _F, _N)
    try: dfd, hd, pid = _pin_dir(par)
    except _OE as e: return *_N3, _F, (_NO_EV if e.errno == _E.ELOOP else _EFM)
    return (dfd, hd, pid, _T, _N) if pid and not _D(par, pid) else (_close_dir(dfd, hd), *_N3, _F, _R)[1:]
def _ev_meta(raw):
    if _any_ev_rebound() or _any_locked_rebound(): _tx._mark_ev_rebound(_ME); return _N
    if (t := path_text(raw)) is _N or not (ap := _P(_ABSP(_nt_norm_path(t) if _NT else t))).name: return _N
    par = ap.parent
    if _is_link_dir(par): return _N
    if (ep := _tx._ev_pin_lookup(_ME, par)) is not _N:
        if _D(ep[0], ep[1]): _tx._mark_ev_rebound(_ME, par); return _N
        dfd, pid = (ep[2] if _PX else _N), ep[1]
    else: dfd, pid = _N, _S(par)
    if not pid or _S(par, _T) != pid: return _N
    try: fd, lst, fst = _open_reg_fd(ap.name if dfd is not _N else ap, dfd)
    except _OE: return _N
    try:
        h = hashlib.sha256()
        while b_ := os.read(fd, 65536): h.update(b_)
        fid, ver, dig, rp = _I(fst), _V(fst), h.hexdigest(), _res_ev(ap, par)
        if _any_ev_rebound() or _any_locked_rebound() or _D(par, pid): _tx._mark_ev_rebound(_ME, par); return _N
        if _I(lst) != fid or _V(os.fstat(fd)) != ver or rp is _N or _S(ap) != fid or _S(ap, _T) != fid: return _N
        return ap, rp, par, pid, (rpar := rp.parent), (_S(rpar) if _NT else pid), fid, ver, dig
    finally: os.close(fd)
def _verify_ev_core(raw, exp, *, pre=_N, via_fn=_T):
    if (t := path_text(raw)) is _N: return _NO_EV, *_N3
    if _any_locked_rebound() or _any_ev_rebound(): _tx._mark_ev_rebound(_ME); return _R, *_N3
    p, i0, ap = _P(t), _try(lambda: os.lstat(_P(t))), _P(_ABSP(_nt_norm_path(t) if _NT else t))
    par, nm = ap.parent, ap.name
    if i0 is _N or not _REG(m := i0.st_mode) or not nm:
        return (_R if pre is not _N else _EFM if i0 is _N or not nm or _DIR(m) or (_LNK(m) and not p.exists())
                else _NO_EV), *_N3
    p0 = _N if _is_link_dir(par) else _S(par)
    if via_fn: dfd, hd, pid, own, de = _open_ev_dir(par)
    elif (ep := _tx._ev_pin_lookup(_ME, par)) is not _N:
        dfd, hd, pid, own, de = (*_N3, _F, _R) if _D(ep[0], ep[1]) else ((ep[2] if _PX else _N), _N, ep[1], _F, _N)
    else:
        try: dfd, hd, pid = _pin_dir(par); ok_ = bool(pid and not _D(par, pid))
        except _OE as e: dfd, hd, pid, own, de = *_N3, _F, (_NO_EV if e.errno == _E.ELOOP else _EFM)
        else: dfd, hd, pid, own, de = (dfd, hd, pid, _T, _N) if ok_ else (_close_dir(dfd, hd), *_N3, _F, _R)[1:]
    if de is not _N:
        if de == _R or p0 is not _N or pre is not _N: _tx._mark_ev_rebound(_ME, par); return _R, *_N3
        return de, *_N3
    with _ES() as st:
        if own and (dfd is not _N or hd is not _N): st.callback(_close_dir, dfd, hd)
        if pre is not _N and pid != pre[3]: _tx._mark_ev_rebound(_ME, par); return _R, *_N3
        try: fd, lst, fst = _open_reg_fd(nm if dfd is not _N else ap, dfd)
        except _OE as e:
            return ((_EFM if not p.exists() else _NO_EV) if e.errno == _E.ELOOP else (_NO_EV if e.errno == _E.EINVAL
                    else (_R if e.errno == _E.EACCES and p.exists() else _EFM))), *_N3
        st.callback(os.close, fd); fid, ver, rp, dig = _I(fst), _V(fst), _res_ev(ap, par), _N
        rpid = (_S(rp.parent) if _NT else pid) if rp is not _N else _N
        if (_I(lst) != fid or fid != _I(i0) or _S(par) != pid or rp is _N
                or (pre is not _N and (fid != pre[6] or ver != pre[7] or (_NT and rpid != pre[5])))):
            if rp is not _N: _tx._mark_ev_rebound(_ME, par)
            return (_EFM if rp is _N else _R), *_N3
        if via_fn:
            dig = _hash_fd(fd)
            if _V(os.fstat(fd)) != ver or os.lseek(fd, 0, 0): _tx._mark_ev_rebound(_ME, par); return _R, *_N3
        h2 = hashlib.sha256()
        while b_ := os.read(fd, 65536): h2.update(b_)
        d2, cur = h2.hexdigest(), (_fs(nm, dfd) if dfd is not _N else _N); dig = dig if via_fn else d2
        if (d2 != dig or (pre is not _N and len(pre) > 8 and pre[8] != d2) or _V(os.fstat(fd)) != ver
                or _any_locked_rebound() or _any_ev_rebound() or _D(par, pid) or _S(ap) != fid or _S(ap, _T) != fid
                or (_NT and (ap.is_symlink() or _S(rp.parent) != rpid))
                or (dfd is not _N and (cur is _N or _LNK(cur.st_mode) or _I(cur) != fid))):
            _tx._mark_ev_rebound(_ME, par); return _R, *_N3
    return (("ok" if dig == exp else "mismatch") if _is(exp, str) and exp else "no_expected_sha"), str(rp), dig, (
        ap, rp, par, pid, rp.parent, rpid, fid, ver, dig)
def verify_evidence_file(raw: Any, expected_sha: Any) -> tuple[str, str | None, str | None]:
    return _verify_ev_core(raw, expected_sha, via_fn=_T)[:3]
def _confirm_ev(r, e, pre=_N, *, want="ok"):
    st, _, _, sn = _verify_ev_core(r, e, pre=pre, via_fn=_F)
    return (st, sn) if want is _N else ((_T, sn) if st == want and sn is not _N else (_F, _N))
_lex_key, _stat_id, _same_file, _is_link_dir, _D, _S = (
    lambda p: os.path.normcase(_nt_norm_path(_ABSP(str(p)))),
    lambda p, f=_F: _try(lambda: _I(os.stat(p, follow_symlinks=f))),
    lambda a, b: _try(lambda: os.path.samefile(a, b), _F),
    lambda p: _try(lambda: p.is_symlink() or (_NT and bool(_IS_JUNCTION(p))), _T),
    lambda d, pid: _is_link_dir(d) or _S(d) != pid or _S(d, _T) != pid, lambda p, f=_F: _stat_id(p, f))
_st_slot = lambda k, f: (lambda: _ACTIVE_LOCK_STATE.__dict__.setdefault(k, f()))
_lock_map, _read_map, _tx_stack = _st_slot("locks", dict), _st_slot("reads", dict), _st_slot("txs", list)
_cur_tx, _stk_top = (lambda: s[-1] if (s := _tx_stack()) else _N), (lambda m, p: (stk[-1] if (stk := m.get(_lex_key(p))
    or (m.get(ck) if (ck := canon_key(p)) is not _N else _N)) else _N))
_active_lock_entry, _active_read_entry, _active_dir_fd, _fs = (lambda p: _stk_top(_lock_map(), p),
    lambda p: _stk_top(_read_map(), p), lambda p: _N if (e := _active_lock_entry(p)) is _N else e[4],
    lambda n, dfd: _try(lambda: os.stat(n, dir_fd=dfd, follow_symlinks=_F), _N, FileNotFoundError))
def _store_exists(path):
    dfd = _active_dir_fd(path); rp = _N if dfd is not _N else _active_read_entry(path)
    if rp is not _N: rp[4](); dfd = rp[3]
    try: st = os.lstat(rp[2] if rp is not _N else path) if dfd is _N else _fs(path.name, dfd)
    except FileNotFoundError: return _F
    except _OE as exc: raise _VE(f"{_ISP}:{path}") from exc
    return _raise(_VE(f"{_ISP}:{path}")) if st is not _N and not _REG(st.st_mode) else st is not _N
_entry_rebound = lambda pid, lfid, lp, dfd, rp=_N: (
    _D(lp.parent, pid) or _S(lp) != lfid or (rp is not _N and _S(rp, _T) != pid)
    or (dfd is not _N and ((ls := _fs(lp.name, dfd)) is _N or _LNK(ls.st_mode) or _I(ls) != lfid)))
_any_locked_rebound = lambda: any(_entry_rebound(*e[:3], e[4]) for stk in _lock_map().values() for e in stk if e[3])
_verify_locked_parent = lambda p: (
    _raise(_VE(_R)) if (e := _active_lock_entry(p)) is not _N and _entry_rebound(*e[:3], e[4], p.parent) else _N)
_verify_tx_post = lambda: (_raise(_VE(_R)) if (t := _cur_tx()) and (p := t.get("post")) and not p() else _N)
_pop_keys = lambda m, ks: [((stk := m.get(k)) and stk.pop(), stk == [] and m.pop(k, _N)) for k in reversed(ks)]
_commit_tx, _abort_cur_tx, _ev_tx_adopt, _ev_tx_mark_committed, _pin_store_read = (
    lambda tx: _tx._commit_tx(_ME, tx), lambda: _tx._abort_tx(_ME, _cur_tx()),
    lambda rp, ef, tx: _tx._ev_tx_adopt(_ME, rp, ef, tx), lambda rp: _tx._ev_tx_mark_committed(_ME, rp),
    lambda sp: _tx._pin_store_read_cm(_ME, sp))
@contextmanager
def _ev_tx():
    tx = {"id": secrets.token_hex(12), "ev": _N, "committed": _F, "aborted": _F, "post": _N, "st": _ES()}
    _tx_stack().append(tx)
    try: yield tx
    finally: (not tx["committed"] and _tx._abort_tx(_ME, tx)); _tx_stack().pop(); tx["st"].close()
def _write_temp(par, pfx, sfx, raw, dfd, st):
    if dfd is _N: par.mkdir(parents=_T, exist_ok=_T); fd, nm = tempfile.mkstemp(dir=par, prefix=pfx, suffix=sfx)
    else:
        for _ in range(16):
            try: fd = os.open(nm := f"{pfx}{secrets.token_hex(8)}{sfx}", _O_TMP, 0o600, dir_fd=dfd); break
            except FileExistsError: continue
        else: raise _OE("temp_file_creation_failed")
    tfid = _fi(fd); st.callback(_unlink_if_id, nm, dfd, tfid)
    with os.fdopen(fd, "wb") as h: h.write(raw); h.flush(); os.fsync(h.fileno())
    return nm, tfid
def _linux_rename_noreplace(src, dst, *, dir_fd=_N):
    if sys.platform != "linux": return _N
    try: ci, cp = ctypes.c_int, ctypes.c_char_p; fn = ctypes.CDLL(_N, use_errno=_T).renameat2
    except (AttributeError, _OE): return _N
    fn.restype, fn.argtypes = ci, (ci, cp, ci, cp, ctypes.c_uint); fd = -100 if dir_fd is _N else dir_fd
    ctypes.set_errno(0)
    if fn(fd, os.fsencode(src), fd, os.fsencode(dst.name if dir_fd is not _N else dst), 1) == 0: return _T
    return _F if (e := ctypes.get_errno()) == _E.EEXIST else (_N if e in (
        _E.ENOSYS, _E.EINVAL, getattr(_E, "ENOTSUP", _E.EOPNOTSUPP), getattr(_E, "EOPNOTSUPP", 0)) else _F)
def _link_or_fb(s_a, d_a, tgt, dfd, ex):
    kw: dict[str, Any] = {"src_dir_fd": dfd, "dst_dir_fd": dfd} if dfd is not _N else {}
    try: os.link(s_a, d_a, **kw); return _T
    except FileExistsError: return _F
    except _OE: return _F if ex() else (_try(lambda: (os.rename(s_a, d_a), _T)[1], _F) if _NT else (r if (
        r := _linux_rename_noreplace(s_a, tgt, dir_fd=dfd)) is not _N else (_F if ex() else _try(lambda: (_rep(s_a, d_a,
        dfd), _T)[1], _F))))
def _atomic_link_new(tmp, tgt, *, dir_fd=_N, expect_fid=_N, expect_raw=_N, for_ledger=_F, post_check=_N):
    def _clean(dfd, bn, cr=_F, ef=_N):
        (cr and _unlink_if_id(tgt.name if dfd is not _N else tgt, dfd, ef))
        _unlink_if_id(bn if dfd is not _N else tmp, dfd, expect_fid); (for_ledger and _abort_cur_tx())
    _chk = lambda: not (_any_locked_rebound() or _any_ev_rebound()) and (
        post_check is _N or _try(lambda: (post_check(), _T)[1], _F, _VE))
    def _post(cr, dfd, bn):
        ok_p, ef = (_tx._verify_pub_file(_ME, tgt, dfd, expect_fid, expect_raw) if cr else (_T, _N))
        if (cr and not ok_p) or not _chk(): _clean(dfd, bn, cr, ef); raise _VE(_R)
        return _T if cr else (_clean(dfd, bn), _F)[1]
    if _NT:
        if not _chk(): _clean(_N, tmp); raise _VE(_R)
        ex = lambda: tgt.is_symlink() or tgt.exists()
        return _post(_F if ex() else _link_or_fb(tmp, tgt, tgt, _N, ex), _N, tmp)
    if _any_locked_rebound() or _any_ev_rebound(): _clean(dir_fd, tmp); raise _VE(_R)
    with store_lock(pub := _P(f"{tgt}.publock")):
        pd = _active_dir_fd(pub); dfd, bn = (dir_fd, tmp) if dir_fd is not _N else (pd, _P(tmp).name)
        if not _chk() or (dir_fd is not _N and pd is not _N and _fi(dir_fd) != _fi(pd)): _clean(dfd, bn); raise _VE(_R)
        ex = (lambda: _fs(tgt.name, dfd) is not _N) if dfd is not _N else (lambda: tgt.is_symlink() or tgt.exists())
        return _post(_F if ex() else _link_or_fb(*((bn, tgt.name) if dfd is not _N else (tmp, tgt)), tgt, dfd, ex),
                     dfd, bn)
def publish_evidence_bytes(evidence_path: Path | str, payload: bytes, expected_sha: str) -> tuple[bool, str | None]:
    if (e0 := (_R if _any_locked_rebound() or _any_ev_rebound() else _NO_EV if (rt := _try(
            lambda: validate_path(evidence_path, "evidence_path"), _N, _VE)) is _N
            else _IEB if not _is(payload, (bytes, bytearray)) else _N)): return _F, e0
    raw, rpar, tgt = bytes(payload), _P(_ABSP(_nt_norm_path(str(rt)))).parent, _canon_lock_target(rt); nm = tgt.name
    if (e0 := (_ALS if _is_reserved_lock_path(rt) or _is_reserved_lock_path(tgt)
               else _EDM if not _is(expected_sha, str) or hashlib.sha256(raw).hexdigest() != expected_sha
               else _NO_EV if rt.is_symlink() or _is_link_dir(rt.parent) or tgt.is_symlink()
               or _is_link_dir(tgt.parent) else _N)): return _F, e0
    tgt.parent.mkdir(parents=_T, exist_ok=_T); keep = [_F]
    try:
        with _ES() as st:
            if (p_ := _try(lambda: _pin_dir(tgt.parent))) is _N or p_[2] is _N: return _F, _NO_EV
            ed, eh, pid = p_; st.callback(lambda: _N if keep[0] else _close_dir(ed, eh))
            rb = lambda: _any_locked_rebound() or _any_ev_rebound() or _D(tgt.parent, pid) or _S(rpar, _T) != pid
            _keep = lambda tx: (keep.__setitem__(0, _T), tx["st"].callback(_close_dir, ed, eh)) if not keep[0] else _N
            def _adopt():
                ok_e, err_e = _tx._check_existing_ev(_ME, tgt, raw, ed)
                if rb(): return _F, _R
                if err_e is _N and (tx := _cur_tx()) is not _N and tx.get("ev") is _N:
                    ef0 = (_I(s) if (s := _fs(nm, ed)) else _N) if ed is not _N else _S(tgt)
                    if ef0 is not _N and _tx._ev_tx_register(_ME, ed, nm, ef0, tgt, tx["id"], _F, _F):
                        tx["ev"] = (ed, nm, ef0, tgt, tx["id"]); _keep(tx)
                return ok_e, err_e
            if rb() or (_fs(nm, ed) is not _N if ed is not _N else tgt.exists()): return (_F, _R) if rb() else _adopt()
            tmp, tfid = _write_temp(tgt.parent, ".tmp-mem-ev-", "", raw, ed, st); pre_reg = _N
            if rb() or (ed is _N and _S(_P(tmp)) != tfid): return _F, _R
            if (tx := _cur_tx()) is not _N and tx.get("ev") is _N:
                if not _tx._ev_tx_register(_ME, ed, nm, tfid, tgt, tx["id"], _T, _T): return _F, _NO_EV
                pre_reg = (ed, nm, tfid, tgt, tx["id"]); tx["ev"] = pre_reg; _keep(tx)
            cr = _atomic_link_new(tmp, tgt, dir_fd=ed, expect_fid=tfid, expect_raw=raw,
                                  post_check=lambda: rb() and _raise(_VE(_R)))
            if cr: return _T, _N
            if pre_reg is not _N: _tx._ev_tx_drop(_ME, *pre_reg); tx["ev"] = _N
            return (_F, _R) if rb() else _adopt()
    except _VE as e: return (_F, _R) if str(e) == _R else _raise(e)
def load_json_object(path: Path | str, label: str = "json", *, max_bytes: int | None = _N) -> dict[str, Any]:
    tgt, lim = validate_path(path, label), (MAX_STORE_BYTES if max_bytes is _N else max_bytes)
    dfd = _active_dir_fd(tgt); rp = _N if dfd is not _N else _active_read_entry(tgt)
    if rp is not _N: rp[4](); dfd = rp[3]
    try: fd, _, fst = _open_reg_fd(tgt.name if dfd is not _N else (rp[2] if rp is not _N else tgt), dfd)
    except _OE as exc: raise _VE(f"invalid_{label}_path:{tgt}") from exc
    with os.fdopen(fd, "rb") as h: raw = h.read(lim + 1) if fst.st_size <= lim else b""
    if (sz := fst.st_size if fst.st_size > lim else len(raw)) > lim: raise _VE(f"{label}_too_large:{sz}>{lim}")
    if rp is not _N and (rp[1] is _N or (_I(fst), _V(fst)) != rp[1] or rp[4]()): raise _VE(_R)
    try: data = json.loads(raw.decode("utf-8"), parse_constant=no_nan); check_json_depth(data)
    except RecursionError as exc: raise _VE(_JMD) from exc
    return data if _is(data, dict) else _raise(_VE(f"{label}_not_object:{tgt}"))
_check_ev = lambda ep, sh, sp: _ALS if aliases_store(ep, sp) else verify_evidence_file(ep, sh)[0]
def _make_ev_checker(sp, chk=_N, entries=_N): (chk and chk()); return _tx._EvChecker(_ME, sp, chk, entries)
_canon_lock_target = lambda t: _P(_nt_norm_path(
    _try(lambda: str(_P(_nt_norm_path(str(t))).resolve(strict=_F))) or _ABSP(_nt_norm_path(str(t)))))
_prep_store_path = lambda sp, se: _raise(_VE(f"{se}:{p}")) if (
    (_active_dir_fd(p := validate_path(sp, "store_path")) is _N and p.is_symlink())
    or (_NT and (p := _P(_nt_norm_path(str(p)))).is_symlink())) else p
_check_store = lambda d, exp=SCHEMA_VERSION: (_raise(_VE(_ISF)) if not _is(d, dict) else (
    _check_schema_version(d.get("schema_version"), exp),
    d if _is(d.get("entries"), list) else _raise(_VE(_ISF)))[1])
def load_store(store_path: Path | str, *, max_bytes: int | None = _N, schema_version: str = SCHEMA_VERSION) -> Any:
    _check_schema_version(schema_version, SCHEMA_VERSION)
    with _pin_store_read(store_path) as (path, chk):
        if not _store_exists(path): chk(); return {"schema_version": schema_version, "entries": []}
        data = load_json_object(path, "store", max_bytes=max_bytes); chk(); return _check_store(data, schema_version)
def _serialize_store(store, *, max_bytes=_N):
    _check_store(store); lim = MAX_STORE_BYTES if max_bytes is _N else max_bytes
    try: check_json_depth(store); raw = f"{json.dumps(store, indent=2, sort_keys=_T, allow_nan=_F)}\n".encode()
    except RecursionError as exc: raise _VE(_JMD) from exc
    return raw if len(raw) <= lim else _raise(_VE(f"store_too_large:{len(raw)}>{lim}"))
def save_store(store_path: Path | str, store: dict[str, Any], *, max_bytes: int | None = _N,
               create_only: bool = _F) -> None:
    p, raw, co = _prep_store_path(store_path, _SYM), _serialize_store(store, max_bytes=max_bytes), create_only
    nm = p.name; _verify_locked_parent(p); dfd, ct = _active_dir_fd(p), _canon_lock_target(p)
    rpar = _P(_ABSP(_nt_norm_path(str(p)))).parent; rlk = _is_link_dir(rpar); dst_p = ct if rlk else p
    hd = bak = bfid = pb = pid = _N; had = _F; own_dr = lambda: _F
    with _ES() as st:
        if dfd is _N:
            ct.parent.mkdir(parents=_T, exist_ok=_T); (_is_link_dir(ct.parent) and _raise(_VE(_R)))
            try: dfd, hd, pid = _pin_dir(ct.parent)
            except _OE as exc: raise _VE(f"{_SYM}:{p}") from exc
            st.callback(_close_dir, dfd, hd)
            own_dr = lambda: _D(ct.parent, pid) or (not rlk and _is_link_dir(rpar)) or _S(rpar, _T) != pid
            (own_dr() and _raise(_VE(_R)))
        if dfd is not _N:
            if (est := _fs(nm, dfd)) is not _N:
                if (l := _LNK(est.st_mode)) or co: raise _VE(f"{_SYM}:{p}" if l else _SPC)
                had, bn = _T, f".bak-am-{secrets.token_hex(8)}.json"
                with os.fdopen(_open_reg_fd(nm, dfd)[0], "rb") as hp: pb = hp.read()
                try: os.link(nm, bn, src_dir_fd=dfd, dst_dir_fd=dfd); bak, bfid = bn, _I(est); st.callback(
                    _unlink_if_id, bn, dfd, bfid)
                except _OE: bak = bfid = _N
        else:
            (co and (dst_p.is_symlink() or dst_p.exists()) and _raise(_VE(_SPC)))
            if not co and not dst_p.is_symlink() and dst_p.exists(): had, pb = _T, _try(dst_p.read_bytes)
        tmp, tfid = _write_temp(ct.parent, ".tmp-agent-mem-", ".json", raw, dfd, st)
        _chk = lambda: (_verify_locked_parent(p), own_dr() and _raise(_VE(_R)), _verify_tx_post()); _chk()
        if co:
            (not _atomic_link_new(tmp, dst_p, dir_fd=dfd, expect_fid=tfid, expect_raw=raw, for_ledger=_T,
                                  post_check=_chk) and _raise(_VE(_SPC)))
        else:
            _rep(tmp, dst_p if dfd is _N else nm, dfd); cfid = _N
            try:
                _verify_locked_parent(p); (own_dr() and _raise(_VE(_R)))
                ok_p, cfid = _tx._verify_pub_file(_ME, dst_p, dfd, tfid, raw); (not ok_p and _raise(_VE(_R))); _chk()
            except _VE: _tx._save_rollback(_ME, dfd, dst_p, co, had, bak, bfid, pb, tfid, cfid, own_dr, st); raise
_os_lock_op = ((lambda h, a: (h.seek(0), msvcrt.locking(h.fileno(), msvcrt.LK_NBLCK if a else msvcrt.LK_UNLCK, 1)))
               if _NT else (lambda h, a, f=fcntl: f.flock(h.fileno(), f.LOCK_EX | f.LOCK_NB if a else f.LOCK_UN)))
_valid_timeout = lambda t: _raise(_VE(_ILT)) if (
    _is(t, bool) or not _is(t, (int, float)) or not math.isfinite(t) or t < 0) else float(t)
_tl_for = lambda c: _PATH_LOCKS.setdefault(
    canon_key(c) or os.path.normcase(str(c.resolve(strict=_F))), threading.Lock())
def _unlock_close(fh, lk, tl, dfd=_N):
    with _ES() as st:
        st.callback(tl.release); (dfd is not _N and st.callback(os.close, dfd))
        if fh is not _N: st.callback(fh.close); (lk and _os_lock_op(fh, _F))
@contextmanager
def store_lock(store_path: Path | str, timeout_s: float = DEFAULT_LOCK_TIMEOUT_S) -> Iterator[Path]:
    p, dl = validate_path(store_path, "store_path"), time.monotonic() + _valid_timeout(timeout_s)
    sl, np = (lambda x: x.is_symlink()), (_P(_nt_norm_path(str(p))) if _NT else p)
    for att in range(9):
        if sl(p) or sl(np) or sl(ct := _canon_lock_target(np)): raise _VE(f"{_SYM}:{p}")
        with _PATH_LOCKS_GUARD: tl = _tl_for(ct)
        if not tl.acquire(timeout=max(0.0, dl - time.monotonic())): raise _VE(_R) if att else TimeoutError(_TOO)
        fh = dfd = pid = lfid = _N; lk = _F
        try:
            ct.parent.mkdir(parents=_T, exist_ok=_T); lp = _P(f"{ct}.lock")
            if (res := _tx._open_lock_fh(_ME, ct, lp))[0] is not _N:
                fh, dfd, pid = res
                while _T:
                    try: _os_lock_op(fh, _T); break
                    except _OE as e:
                        if not _is(e, (BlockingIOError, PermissionError)) and e.errno not in _LOCK_ERRNOS: raise
                        if (rem := dl - time.monotonic()) <= 0.0: raise (_VE(_R) if att else TimeoutError(_TOO))
                        time.sleep(min(0.01, rem))
                lk, lfid = _T, _fi(fh.fileno()); (sl(p) or sl(np)) and _raise(_VE(f"{_SYM}:{p}"))
                if _PX and dfd is not _N:
                    tst, lst = _fs(ct.name, dfd), _fs(lp.name, dfd); t_ = tst and _LNK(tst.st_mode)
                    if t_ or (lst and _LNK(lst.st_mode)): raise _VE(f"{_SYM}:{p if t_ else lp}")
                    l_ok = lst is not _N and _I(lst) == lfid
                else: (sl(ct) or sl(lp)) and _raise(_VE(f"{_SYM}:{p}")); pid, l_ok = _S(ct.parent), _S(lp) == lfid
                if pid and l_ok and not _D(ct.parent, pid) and _canon_lock_target(np) == ct: break
        except _B: _unlock_close(fh, lk, tl, dfd); raise
        _unlock_close(fh, lk, tl, dfd); ((att >= 8 or time.monotonic() >= dl) and _raise(_VE(_R)))
    lm, ck = _lock_map(), _lex_key(ct); reg = [(ck, (pid, lfid, lp, _T, dfd)), *(
        (rk, (pid, lfid, lp, _F, dfd)) for _ in (0,) if (rk := _lex_key(np)) != ck)]
    [lm.setdefault(k, []).append(e) for k, e in reg]
    try: yield ct
    finally: _pop_keys(lm, [k for k, _ in reg]); _unlock_close(fh, lk, tl, dfd)
