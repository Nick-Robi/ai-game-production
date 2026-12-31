#!/usr/bin/env python3
from __future__ import annotations
import argparse, copy, hashlib, json, math, os, uuid; from pathlib import Path; from typing import Any
SCHEMA_VERSION, DEFAULT_ZONES = "1.0.0", ("zone-a", "zone-b")
DEFAULT_BORDER_X, DEFAULT_HALO_WIDTH, MAX_JSON_DEPTH, GENESIS_WAL_HASH = 100.0, 10.0, 64, "0" * 64
_SKEYS = ("entities", "leases", "ledger_balances", "ledger_entries", "idempotency_keys", "persistent_objects")
_dc, _is_int = copy.deepcopy, lambda v: isinstance(v, int) and not isinstance(v, bool)
_nonempty = lambda v: isinstance(v, str) and bool(v.strip()) and "\x00" not in v
_is_sha = lambda v: isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v)
_is_spawn_op = lambda v: isinstance(v, str) and v.lstrip().startswith("spawn:")
_fin_x = lambda x: not isinstance(x, bool) and (isinstance(x, int) or (isinstance(x, float) and math.isfinite(x)))
_ec = lambda m, p: m[p].get("currency") if isinstance(m, dict) and isinstance(m.get(p), dict) else None
_empty_state = lambda: {k: ([] if k == "ledger_entries" else {}) for k in _SKEYS}
_ok = lambda **kw: {"ok": True, "verdict": "PASS", "error": None, **kw}
_fail = lambda err, **kw: {"ok": False, "verdict": "FAIL", "error": err, **kw}
_lease = lambda z, t=1: dict(owner_zone=z, fencing_token=t, state="ACTIVE", target_zone=None, pending_token=None)
_hcp = lambda eid, tz, pt, nx: {"entity_id": eid, "to_zone": tz, "pending_token": pt, "new_x": nx}
def _err(msg: str) -> Any: raise ValueError(msg)
_no_sym = lambda p, lbl: _err(f"symlink_forbidden:{lbl}:{p}") if p.is_symlink() else None
_ri = lambda v, n, lo=None: v if _is_int(v) and (lo is None or v >= lo) else _err(f"Invalid {n}")
_rs = lambda v, n: v if _nonempty(v) else _err(f"Invalid {n}")
_rz = lambda v, zs, n="zone_id": v if _nonempty(v) and v in zs else _err(f"Unknown {n}: {v}")
_rf = lambda v, n, lo=None: float(v) if _fin_x(v) and (lo is None or float(v) >= lo) else _err(f"Invalid {n}")
_rfo = lambda v, k: None if v is None else _rf(v, k)
def _slinks(sd: Path) -> tuple[Path, Path]:
    sp, wp = sd / "snapshot.json", sd / "wal.jsonl"; [_no_sym(p, p.name) for p in (sd, sp, wp)]; return sp, wp
def _vjson(val: Any, lim: int = MAX_JSON_DEPTH) -> None:
    stk: list[tuple[Any, int]] = [(val, 0)]
    while stk:
        nd, d = stk.pop()
        if isinstance(nd, (dict, list, tuple)):
            if d + 1 > lim or (isinstance(nd, dict) and any(not isinstance(k, str) for k in nd)): _err(f"depth>{lim}")
            stk.extend((it, d + 1) for it in (nd.values() if isinstance(nd, dict) else nd))
        elif not (nd is None or isinstance(nd, (str, bool)) or _fin_x(nd)): _err("Invalid JSON value")
def _sloads(raw: str) -> Any:
    try: obj = json.loads(raw, parse_constant=lambda t: _err(f"Non-finite: {t}")); _vjson(obj); return obj
    except RecursionError as exc: raise ValueError(f"JSON depth > {MAX_JSON_DEPTH}") from exc
canonical_json = lambda p: (_vjson(p), json.dumps(p, sort_keys=True, separators=(",", ":"), allow_nan=False))[1]
sha256_canonical = lambda p: hashlib.sha256(canonical_json(p).encode("utf-8")).hexdigest()
def _atomic_write(sd: Path, fn: str, payload: dict[str, Any]) -> Path:
    tgt, tmp = sd / fn, sd / f".{fn}.{os.getpid()}.{uuid.uuid4().hex}.tmp"; [_no_sym(p, p.name) for p in (sd, tgt, tmp)]
    raw, fd = canonical_json(payload) + "\n", os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh: fh.write(raw); fh.flush(); os.fsync(fh.fileno())
        _no_sym(tgt, fn); os.replace(tmp, tgt); return tgt
    except Exception: tmp.unlink(missing_ok=True); raise
def _append_wal_file(sd: Path, entry: dict[str, Any]) -> None:
    wp = sd / "wal.jsonl"; _no_sym(sd, "state_dir"); _no_sym(wp, "wal.jsonl")
    with wp.open("a", encoding="utf-8") as fh: fh.write(canonical_json(entry) + "\n"); fh.flush(); os.fsync(fh.fileno())
def _snap_ok(s: dict[str, Any]) -> bool:
    dg = s.get("snapshot_sha256")
    return _is_sha(dg) and sha256_canonical({k: v for k, v in s.items() if k not in ("snapshot_sha256", "wal")}) == dg
def _state_ok(d: dict[str, Any]) -> bool:
    if any(not isinstance(d.get(k), dict) for k in _SKEYS if k != "ledger_entries"): return False
    return (isinstance(d.get("ledger_entries"), list) and all(isinstance(e, dict) for e in d["ledger_entries"])
            and all(isinstance(v, dict) for k in ("entities", "leases", "idempotency_keys") for v in d[k].values()))
def _verify_wal(wal: Any) -> list[str]:
    if not isinstance(wal, list): return ["invalid_wal_list"]
    prev, toks = GENESIS_WAL_HASH, {}
    for seq, it in enumerate(wal, 1):
        if not isinstance(it, dict): return [f"wal_entry_not_object:{seq}"]
        dg, op, p = it.get("entry_sha256"), it.get("op"), it.get("payload")
        if not _is_int(it.get("seq")) or it["seq"] != seq: return [f"wal_seq_mismatch:{seq}"]
        if it.get("prev_hash") != prev: return [f"wal_prev_hash_mismatch:{seq}"]
        b = {k: v for k, v in it.items() if k != "entry_sha256"}
        if not _is_sha(dg) or sha256_canonical(b) != dg: return [f"wal_entry_sha256_mismatch:{seq}"]
        pd = p if isinstance(p, dict) else {}
        if op == "spawn_player" and isinstance(pd.get("player_id"), str): toks[pd["player_id"]] = 1
        elif op == "mutate_entity" and _is_spawn_op(pd.get("op_id")): return [f"wal_reserved_op_id:{seq}"]
        elif op == "handoff_commit" and isinstance(pd.get("entity_id"), str):
            pt = pd.get("pending_token")
            if not _is_int(pt) or pt <= toks.get(pd["entity_id"], 0): return [f"wal_non_monotonic_token:{seq}"]
            toks[pd["entity_id"]] = pt
        prev = dg
    return []
def _apply_ledger(bals, ents, added, cur=None):
    if not isinstance(added, list): _err("ledger_entries must be a list")
    for e in added:
        g = e.get if isinstance(e, dict) else _err("bad_entry")
        da, ca = _rs(g("debit_account"), "d"), _rs(g("credit_account"), "c")
        deb, crd = _ri(g("debit"), "d", 1), _ri(g("credit"), "c", 1); nd = bals.get(da, 0) - deb
        if (cur and g("currency") != cur) or deb != crd or da == ca or (da.startswith("player:") and nd < 0): _err("b")
        bals[da], bals[ca] = nd, bals.get(ca, 0) + crd; ents.append(_dc(e))
def _apply_op(op, p, st, zones):
    g = p.get if isinstance(p, dict) else _err("wal_payload_not_object")
    ents, lss, bals, les, idems, objs = (st[k] for k in _SKEYS)
    if op == "spawn_player":
        pid, pos, z = _rs(g("player_id"), "p"), _rf(g("x"), "x"), _rz(g("owner_zone"), zones)
        cur, bal, le = _rs(g("currency"), "c"), _ri(g("initial_balance", 0), "bal", 0), g("ledger_entries", [])
        if pid in ents or (bal > 0) != bool(le): _err(f"bad_spawn:{pid}")
        ents[pid], lss[pid] = {"entity_id": pid, "x": pos, "currency": cur}, _lease(z, 1)
        bals.setdefault(f"player:{pid}", 0); _apply_ledger(bals, les, le, cur)
        if bal > 0:
            idems[canonical_json([pid, f"spawn:{pid}"])] = {
                "payload_sha256": sha256_canonical(dict(player_id=pid, initial_balance=bal, currency=cur)),
                "result": _ok(player_id=pid, owner_zone=z, fencing_token=1, balance=bal)}
    elif op == "mutate_entity":
        eid, z, tok = _rs(g("entity_id"), "e"), _rz(g("writer_zone"), zones), _ri(g("fencing_token"), "t", 1)
        if _is_spawn_op(_rs(g("op_id"), "o")): _err("reserved_op_id")
        ls = lss.get(eid)
        if not ls or (ls["fencing_token"], ls["state"], ls["owner_zone"]) != (tok, "ACTIVE", z): _err(f"bad:{eid}")
        ents[eid]["x"] = _rf(g("new_x"), "nx"); _apply_ledger(bals, les, g("ledger_entries", []), ents[eid]["currency"])
        upd, res = g("world_object_updates"), g("result")
        if not isinstance(upd, dict) or not isinstance(res, dict): _err("wal_mutate_payload_invalid")
        objs.update(_dc(upd))
        idems[_rs(g("idem_key"), "ik")] = {"payload_sha256": _rs(g("payload_sha256"), "sh"), "result": _dc(res)}
    elif op == "handoff_prepare":
        eid, fz, tz = _rs(g("entity_id"), "e"), _rz(g("from_zone"), zones), _rz(g("to_zone"), zones)
        ot, pt, ls = _ri(g("old_token"), "o", 1), _ri(g("pending_token"), "p", 1), lss.get(eid)
        if not ls or (ls["state"], ls["owner_zone"], ls["fencing_token"], pt) != ("ACTIVE", fz, ot, ot + 1): _err("bad")
        ls.update(state="PREPARING", target_zone=tz, pending_token=pt, pending_x=_rf(g("pending_x"), "x"))
    elif op == "handoff_commit":
        eid, tz, pt = _rs(g("entity_id"), "e"), _rz(g("to_zone"), zones), _ri(g("pending_token"), "pt", 1)
        ls = lss.get(eid)
        if not ls or (ls["state"], ls["target_zone"], ls["pending_token"]) != ("PREPARING", tz, pt): _err("bad_commit")
        lss[eid], ents[eid]["x"] = _lease(tz, pt), _rf(g("new_x"), "nx")
    else: _err(f"unknown_wal_op:{op}")
def _wal_matches(wal, payload, leases) -> bool:
    rst = _empty_state()
    try:
        for en in wal: _apply_op(en.get("op"), en.get("payload"), rst, DEFAULT_ZONES)
        for eid, r in list(rst["leases"].items()) if isinstance(leases, dict) else ():
            p = leases.get(eid); tz, pt = r.get("target_zone"), r.get("pending_token")
            if isinstance(p, dict) and r.get("state") == "PREPARING" and (
                    p.get("state"), p.get("owner_zone"), p.get("fencing_token")) == ("ACTIVE", tz, pt):
                _apply_op("handoff_commit", _hcp(eid, tz, pt, r["pending_x"]), rst, DEFAULT_ZONES)
        return all(k in payload and canonical_json(rst[k]) == canonical_json(payload[k]) for k in _SKEYS)
    except (ValueError, KeyError, TypeError): return False
def _audit_ledger(bals, ents, pm=None):
    errs, td, tc = [], 0, 0; cd, cc, rec, cb, ps = {}, {}, {}, {}, {}; stx, sg, ss, nc, cm = (set() for _ in range(5))
    if not isinstance(bals, dict): errs.append("invalid_ledger_balances")
    else: errs.extend("bad_acct" if not _nonempty(a) else f"bad_bal:{a}" for a, b in bals.items()
                      if not _nonempty(a) or not _is_int(b) or (a.startswith("player:") and b < 0))
    if not isinstance(ents, list): return [*errs, "invalid_ledger_entries"], td, tc, cd, cc
    for i, e in enumerate(ents):
        if not isinstance(e, dict): errs.append(f"entry_not_object:{i}"); continue
        g = e.get; tx, op, cur, da, ca, deb, crd = (g(k) for k in (
            "tx_id", "op_id", "currency", "debit_account", "credit_account", "debit", "credit"))
        errs.append(f"bad_or_dup_tx:{i}:{tx}") if (not _nonempty(tx) or tx in stx) else stx.add(tx)
        errs.extend(m for b, m in ((not _nonempty(op), f"bad_op:{i}"), (not _nonempty(cur), f"bad_cur:{i}")) if b)
        if not (_nonempty(da) and _nonempty(ca)): errs.append(f"invalid_accounts:{i}"); continue
        if not (_is_int(deb) and _is_int(crd)) or deb < 0 or crd < 0: errs.append(f"bad_dc:{i}"); continue
        bad_a = "amount" in e and (not _is_int(e["amount"]) or e["amount"] != deb or e["amount"] != crd)
        errs.extend(m for b, m in ((da == ca, f"self_tx:{i}"), (bad_a, f"amount_mismatch:{i}"),
                                   (deb != crd or deb == 0, f"unbalanced_entry:{i}")) if b)
        td += deb; tc += crd; rec[da], rec[ca] = rec.get(da, 0) - deb, rec.get(ca, 0) + crd
        if _nonempty(cur):
            cd[cur], cc[cur] = cd.get(cur, 0) + deb, cc.get(cur, 0) + crd
            cb[(da, cur)], cb[(ca, cur)] = cb.get((da, cur), 0) - deb, cb.get((ca, cur), 0) + crd
            if da.startswith("player:") and cb[(da, cur)] < 0: nc.add((da, cur))
            for a in (x for x in (da, ca) if x.startswith("player:")):
                if ((ec := _ec(pm, a[7:])) is not None and cur != ec) or ps.setdefault(a, cur) != cur: cm.add((a, cur))
        for a, seen, tag in ((ca, sg, "grant"), (da, ss, "spend")) if _nonempty(op) else ():
            if a.startswith("player:"): errs.append(f"dup_{tag}:{a}:{op}") if (a, op) in seen else seen.add((a, op))
    if td != tc: errs.append("debit_credit_total_mismatch")
    errs.extend([*(f"cur_mismatch:{c}" for c in sorted(set(cd) | set(cc)) if cd.get(c, 0) != cc.get(c, 0)),
                 *(f"negative_currency_balance:{a}:{c}" for a, c in sorted(nc)),
                 *(f"currency_mismatch:{a}:{c}" for a, c in sorted(cm)),
                 *(f"bal_mismatch:{a}" for a in (sorted(set(bals) | set(rec)) if isinstance(bals, dict) else ())
                   if _is_int(bals.get(a, 0)) and bals.get(a, 0) != rec.get(a, 0))])
    return errs, td, tc, cd, cc
def reconcile_snapshot_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict): return {**_fail("payload_not_object"), "balanced": False, "errors": ["bad"]}
    try: _vjson(payload)
    except ValueError as exc: e = f"invalid_json_payload:{exc}"; return {**_fail(e), "balanced": False, "errors": [e]}
    g, errs = payload.get, []
    if g("schema_version") != SCHEMA_VERSION: errs.append("invalid_schema_version")
    if "snapshot_sha256" in payload and not _snap_ok(payload): errs.append("snapshot_sha256_mismatch")
    if not _state_ok(payload): errs.append("invalid_state_schema")
    leases, es = g("leases"), g("entities")
    le, td, tc, cd, cc = _audit_ledger(g("ledger_balances"), g("ledger_entries"), es); errs.extend(le)
    if not isinstance(leases, dict): errs.append("invalid_leases")
    else:
        for eid, ls in leases.items():
            if not isinstance(ls, dict): errs.append(f"invalid_lease:{eid}"); continue
            tok, st, oz = ls.get("fencing_token"), ls.get("state"), ls.get("owner_zone")
            d = ls.get("target_zone") is not None or ls.get("pending_token") is not None
            errs.extend(m for b, m in ((not _is_int(tok) or tok < 1, f"invalid_fencing_token:{eid}"),
                (st == "PREPARING", f"stuck_preparing_handoff:{eid}"), (st not in ("ACTIVE", "PREPARING"), f"st:{eid}"),
                (oz not in DEFAULT_ZONES, f"zone:{eid}"), (d, f"dangling:{eid}")) if b)
    if not isinstance(es, dict): errs.append("invalid_entities")
    else:
        if isinstance(leases, dict) and set(es) != set(leases): errs.append("entity_lease_set_mismatch")
        errs.extend(f"invalid_entity:{k}" for k, e in es.items() if not isinstance(e, dict) or not _fin_x(e.get("x")))
    lseq, lhash, wal = g("last_seq"), g("last_wal_hash"), g("wal")
    if not _is_int(lseq) or lseq < 0 or not _is_sha(lhash): errs.append("invalid_wal_metadata")
    elif lseq == 0 and lhash != GENESIS_WAL_HASH: errs.append("invalid_genesis_wal_hash")
    if "wal" in payload:
        we = _verify_wal(wal); errs.extend(we)
        if not we and isinstance(wal, list):
            if (lseq, lhash) != ((0, GENESIS_WAL_HASH) if not wal else (wal[-1]["seq"], wal[-1]["entry_sha256"])):
                errs.append("wal_head_mismatch")
            if (not wal and _is_int(lseq) and lseq > 0) or not _wal_matches(wal, payload, leases):
                errs.append("wal_state_mismatch")
    ok, ll = not errs, g("ledger_entries")
    pc = {c: {"debit": cd.get(c, 0), "credit": cc.get(c, 0)} for c in sorted(set(cd) | set(cc))}
    ec, wc = (len(ll) if isinstance(ll, list) else 0), (len(wal) if isinstance(wal, list) else 0)
    return dict(ok=ok, verdict="PASS" if ok else "FAIL", balanced=ok, errors=errs, error=errs[0] if errs else None,
                total_debit=td, total_credit=tc, per_currency=pc, entry_count=ec, wal_count=wc)
def _open_shard(shards, z, cap, need):
    if (hit := next((s for s in shards if s["load"] + need <= cap), None)) is not None: return hit
    s = dict(shard_id=f"{z}#overflow-{len(shards) + 1}", source_zone=z, load=0, capacity=cap, parties=[])
    shards.append(s); return s
class PersistentWorldSim:
    def __init__(self, *, state_dir=None, border_x=DEFAULT_BORDER_X, halo_width=DEFAULT_HALO_WIDTH,
                 max_ccu_per_zone=100, login_bucket_capacity=10):
        self.zones, self.border_x = DEFAULT_ZONES, _rf(border_x, "border_x")
        self.halo_width, self.max_ccu_per_zone = _rf(halo_width, "halo_width", 0.0), _ri(max_ccu_per_zone, "ccu", 1)
        self.login_bucket_capacity, self.state_dir = _ri(login_bucket_capacity, "cap", 1), None
        if state_dir is not None:
            sd = Path(_rs(state_dir, "state_dir") if isinstance(state_dir, str) else state_dir); _no_sym(sd, "sd")
            if sd.exists() and not sd.is_dir(): _err("state_dir must be a directory")
            sd.mkdir(parents=True, exist_ok=True); _slinks(sd); self.state_dir = sd
        self.durable_snapshot, self.durable_wal = None, []; self._reset_volatile(crashed=False)
    def _reset_volatile(self, *, crashed):
        for k, v in _empty_state().items(): setattr(self, k, v)
        self._wal_seq, self._last_wal_hash, self.crashed = 0, GENESIS_WAL_HASH, crashed
    def _refs(self): return {k: getattr(self, k) for k in _SKEYS}
    def resolve_zone(self, x: float) -> str: return self.zones[0] if _rf(x, "x") < self.border_x else self.zones[1]
    def border_ghost_zones(self, x: float) -> list[str]:
        p = _rf(x, "x"); return [] if abs(p - self.border_x) > self.halo_width else [self.zones[p < self.border_x]]
    def get_lease(self, entity_id: str) -> dict[str, Any]: return _dc(self.leases[_rs(entity_id, "entity_id")])
    def _entry(self, n, op, k, acct, da, ca, cur, amt):
        return dict(tx_id=f"tx-{n:06d}", op_id=op, kind=k, account_id=acct, debit_account=da, credit_account=ca,
                    currency=cur, debit=amt, credit=amt, amount=amt)
    def _commit(self, op, payload):
        seq = self._wal_seq + 1; body = {"seq": seq, "op": op, "prev_hash": self._last_wal_hash, "payload": payload}
        en = {**body, "entry_sha256": sha256_canonical(body)}
        if self.state_dir is not None: _append_wal_file(self.state_dir, en)
        self.durable_wal.append(_dc(en)); self._wal_seq, self._last_wal_hash = seq, en["entry_sha256"]
        _apply_op(op, payload, self._refs(), self.zones); return en
    def _snap_body(self):
        return {"schema_version": SCHEMA_VERSION, "last_seq": self._wal_seq, "last_wal_hash": self._last_wal_hash,
                **{k: _dc(getattr(self, k)) for k in _SKEYS}}
    def _guard_lease(self, eid, z, tok, *, dedup):
        ex = {"deduplicated": False} if dedup else {}
        if self.crashed: return _fail("node_crashed", **ex)
        ls = self.leases[eid] if eid in self.leases else _err(f"Unknown entity_id: {eid}")
        ft, oz = ls["fencing_token"], ls["owner_zone"]
        if tok != ft: return _fail("stale_fencing_token", expected_token=ft, received_token=tok, **ex)
        if ls["state"] != "ACTIVE": return _fail("handoff_in_progress", **ex)
        return _fail("zone_not_owner", expected_zone=oz, received_zone=z, **ex) if z != oz else None
    def spawn_player(self, player_id, *, x=50.0, initial_balance=0, currency="gold"):
        pid, pos, bal, cur = _rs(player_id, "pid"), _rf(x, "x"), _ri(initial_balance, "bal", 0), _rs(currency, "cur")
        if self.crashed: return _fail("node_crashed")
        if pid in self.entities: _err(f"Duplicate player_id: {pid}")
        z, acct, n = self.resolve_zone(pos), f"player:{pid}", len(self.ledger_entries) + 1
        cr = [self._entry(n, f"spawn:{pid}", "grant", acct, f"treasury:{cur}", acct, cur, bal)] if bal > 0 else []
        pl = dict(player_id=pid, x=pos, owner_zone=z, initial_balance=bal, currency=cur, ledger_entries=cr)
        self._commit("spawn_player", pl); return _ok(player_id=pid, owner_zone=z, fencing_token=1, balance=bal)
    def mutate_entity(self, entity_id, *, writer_zone, fencing_token, op_id, delta_x=None, new_x=None,
                      reward_amount=0, spend_amount=0, currency="gold", world_object_updates=None):
        eid, z, tok = _rs(entity_id, "eid"), _rz(writer_zone, self.zones, "wz"), _ri(fencing_token, "t", 1)
        oid, rew, spd, cur = _rs(op_id, "o"), _ri(reward_amount, "r", 0), _ri(spend_amount, "s", 0), _rs(currency, "c")
        if delta_x is not None and new_x is not None: _err("Specify at most one of delta_x or new_x")
        dx, nx, u, w = _rfo(delta_x, "dx"), _rfo(new_x, "nx"), world_object_updates, None
        if u is not None and (not isinstance(u, dict) or any(not _nonempty(k) for k in u)): _err("Invalid updates")
        if u is not None: _vjson(u); w = _dc(u)
        if (err := self._guard_lease(eid, z, tok, dedup=True)) is not None: return err
        if _is_spawn_op(oid): return _fail("reserved_op_id", deduplicated=False)
        if cur != self.entities[eid].get("currency"): return _fail("currency_mismatch", deduplicated=False)
        req = dict(delta_x=dx, new_x=nx, reward_amount=rew, spend_amount=spd, currency=cur, world_object_updates=w)
        rsha, ik = sha256_canonical(req), canonical_json([eid, oid])
        if (rec := self.idempotency_keys.get(ik)) is not None:
            return ({**_dc(rec["result"]), "deduplicated": True} if rec["payload_sha256"] == rsha
                    else _fail("idempotency_payload_conflict", status_code=409, deduplicated=False))
        acct = f"player:{eid}"; cbal = self.ledger_balances.get(acct, 0); nbal = cbal + rew - spd
        if nbal < 0: return _fail("insufficient_funds", balance=cbal, deduplicated=False)
        cx = self.entities[eid]["x"]; npos = nx if nx is not None else (cx + dx if dx is not None else cx)
        if not math.isfinite(npos): _err("Resulting x must be finite")
        cr: list[dict[str, Any]] = []; tx_n = len(self.ledger_entries) + 1
        if rew > 0: cr.append(self._entry(tx_n, oid, "reward", acct, f"treasury:{cur}", acct, cur, rew)); tx_n += 1
        if spd > 0: cr.append(self._entry(tx_n, oid, "spend", acct, acct, f"sink:{cur}", cur, spd))
        res = _ok(deduplicated=False, entity_id=eid, fencing_token=tok, owner_zone=z, x=npos, balance=nbal,
                  seq=self._wal_seq + 1)
        pl = dict(entity_id=eid, writer_zone=z, fencing_token=tok, op_id=oid, idem_key=ik, payload_sha256=rsha,
                  new_x=npos, world_object_updates=w or {}, ledger_entries=cr, result=res)
        self._commit("mutate_entity", pl); return res
    def begin_handoff(self, entity_id, *, from_zone, to_zone, fencing_token, target_x):
        eid, fz, tz = _rs(entity_id, "eid"), _rz(from_zone, self.zones, "fz"), _rz(to_zone, self.zones, "tz")
        tok, tx = _ri(fencing_token, "tok", 1), _rf(target_x, "tx")
        if fz == tz or self.resolve_zone(tx) != tz: _err("Invalid handoff target")
        if (err := self._guard_lease(eid, fz, tok, dedup=False)) is not None: return err
        pt = tok + 1; hp = dict(entity_id=eid, from_zone=fz, to_zone=tz, old_token=tok, pending_token=pt, pending_x=tx)
        en = self._commit("handoff_prepare", hp)
        return _ok(entity_id=eid, from_zone=fz, to_zone=tz, old_token=tok, pending_token=pt, seq=en["seq"])
    def commit_handoff(self, entity_id, *, to_zone, pending_token):
        eid, tz, pt = _rs(entity_id, "eid"), _rz(to_zone, self.zones, "tz"), _ri(pending_token, "pt", 1)
        if self.crashed: return _fail("node_crashed")
        ls = self.leases[eid] if eid in self.leases else _err(f"Unknown entity_id: {eid}")
        if ls["state"] != "PREPARING": return _fail("handoff_not_preparing")
        if ls["target_zone"] != tz: return _fail("handoff_target_mismatch")
        if ls["pending_token"] != pt or pt <= ls["fencing_token"]:
            return _fail("stale_fencing_token", expected_token=ls["pending_token"], received_token=pt)
        en = self._commit("handoff_commit", _hcp(eid, tz, pt, _rf(ls.get("pending_x"), "px")))
        return _ok(entity_id=eid, owner_zone=tz, fencing_token=pt, seq=en["seq"])
    def take_snapshot(self):
        if self.crashed: return _fail("zone_crashed")
        b = self._snap_body(); s = {**b, "snapshot_sha256": sha256_canonical(b)}
        if self.state_dir is not None: _atomic_write(self.state_dir, "snapshot.json", s)
        self.durable_snapshot = _dc(s); return _dc(s)
    def simulate_crash(self, zone_id):
        z = _rz(zone_id, self.zones, "zone_id"); self._reset_volatile(crashed=True)
        return _ok(crashed_zone=z, crashed=True, volatile_wiped=True)
    def recover_from_durable_store(self):
        sd, zs = self.state_dir, self.zones; sp, w = _slinks(sd) if sd is not None else (None, None)
        rf = lambda err: _fail(err, replayed_entries=0, auto_committed_handoffs=[], last_seq=0)
        try:
            if sd is not None:
                snap = _sloads(sp.read_text("utf-8")) if sp and sp.exists() else None
                wal = [_sloads(l) for l in (w.read_text("utf-8").splitlines() if w and w.exists() else ()) if l.strip()]
            else: snap, wal = _dc(self.durable_snapshot), _dc(self.durable_wal)
            if _vjson(wal) is None and (we := _verify_wal(wal)): return rf(we[0])
            st, cseq, chash = _empty_state(), 0, GENESIS_WAL_HASH
            if snap is not None:
                if not isinstance(snap, dict) or snap.get("schema_version") != SCHEMA_VERSION: return rf("bad_snap_ver")
                if _vjson(snap) is None and not _state_ok(snap): return rf("invalid_state_schema")
                if not _snap_ok(snap): return rf("snapshot_sha256_mismatch")
                cseq, chash = _ri(snap.get("last_seq"), "last_seq", 0), snap.get("last_wal_hash")
                if not _is_sha(chash) or (cseq == 0 and chash != GENESIS_WAL_HASH): return rf("bad_snap_wal_meta")
                if cseq > 0 and len(wal) < cseq: return rf("wal_truncated_or_missing")
                if cseq > 0 and wal[cseq - 1]["entry_sha256"] != chash: return rf("snapshot_wal_hash_mismatch")
                st = {k: _dc(snap[k]) for k in _SKEYS}
            replayed = 0
            for en in (e for e in wal if e["seq"] > cseq):
                _apply_op(en.get("op"), en.get("payload"), st, zs)
                cseq, chash, replayed = en["seq"], en["entry_sha256"], replayed + 1
            auto_c, new_wal = [], []
            for eid in (e for e in sorted(st["leases"]) if st["leases"][e].get("state") == "PREPARING"):
                ls = st["leases"][eid]; tz, pt = _rz(ls.get("target_zone"), zs), _ri(ls.get("pending_token"), "pt", 1)
                if pt <= _ri(ls.get("fencing_token"), "tok", 1): _err("bad_pending_token")
                cp = _hcp(eid, tz, pt, _rf(ls.get("pending_x"), "px"))
                _apply_op("handoff_commit", cp, st, zs); cseq += 1
                body = dict(seq=cseq, op="handoff_commit", prev_hash=chash, payload=cp); chash = sha256_canonical(body)
                new_wal.append({**body, "entry_sha256": chash}); auto_c.append(eid)
            cb = {"schema_version": SCHEMA_VERSION, "last_seq": cseq, "last_wal_hash": chash, **st}
            rec = reconcile_snapshot_payload({**cb, "snapshot_sha256": sha256_canonical(cb), "wal": wal + new_wal})
            if not rec["ok"]: return rf(rec["error"] or "recovery_reconcile_failed")
            for en in (new_wal if sd is not None else ()): _append_wal_file(sd, en)
            for k in _SKEYS: setattr(self, k, st[k])
            self.durable_wal, self._wal_seq, self._last_wal_hash, self.crashed = wal + new_wal, cseq, chash, False
            return _ok(replayed_entries=replayed, auto_committed_handoffs=auto_c, last_seq=cseq)
        except (ValueError, KeyError, TypeError, OSError) as exc: return rf(str(exc))
    def throttle_reconnect_storm(self, attempts, *, burst_capacity=None):
        bc = burst_capacity
        tot, cap = _ri(attempts, "attempts", 1), (self.login_bucket_capacity if bc is None else _ri(bc, "cap", 1))
        adm, q, mx = min(tot, cap), max(0, tot - cap), 0
        if q > 0:
            w = (q - 1) // cap; exp_ms, st = min(30000, 100 * (1 << min(w, 10))), w * cap
            mx = max(min(30000, exp_ms + (((i * 1103515245 + 12345) & 0x7FFFFFFF) % max(1, exp_ms // 2)))
                     for i in range(st, min(q, st + min(cap, 1024))))
        return dict(ok=True, attempts=tot, burst_capacity=cap, admitted_immediately=adm, queued_with_backoff=q,
                    db_overload_prevented=True, max_backoff_ms=mx)
    def evaluate_population_balance(self, zone_counts, *, party_groups=None):
        if not isinstance(zone_counts, dict) or not zone_counts: _err("zone_counts must be non-empty")
        counts = {_rs(z, "zone"): _ri(c, f"zone_counts[{z}]", 0) for z, c in zone_counts.items()}
        by_z, seen, cap = {z: [] for z in counts}, set(), self.max_ccu_per_zone
        if party_groups is not None and not isinstance(party_groups, list): _err("party_groups must be a list")
        for g in (party_groups or ()):
            gg = g.get if isinstance(g, dict) else _err("party group must be a dict")
            pid, z, sz = _rs(gg("party_id"), "p"), _rs(gg("zone"), "z"), _ri(gg("size"), "sz", 1)
            if pid in seen or z not in counts or sz > cap: _err("Invalid party group")
            seen.add(pid); by_z[z].append((pid, sz))
        if any(sum(sz for _, sz in pl) > counts[z] for z, pl in by_z.items()): _err("Parties exceed CCU")
        ov, bal, sh = sorted(z for z, c in counts.items() if c > cap), {}, []
        for z in sorted(counts):
            if (rem := counts[z]) <= cap: bal[z] = rem; continue
            shards: list[dict[str, Any]] = []
            for pid, sz in by_z[z]:
                if rem <= cap: break
                t = _open_shard(shards, z, cap, sz); t["load"] += sz; t["parties"].append(pid); rem -= sz
            solos = max(0, rem - cap); rem -= solos
            while solos > 0:
                t = _open_shard(shards, z, cap, 1); tk = min(solos, cap - t["load"]); t["load"] += tk; solos -= tk
            bal[z] = rem; sh.extend(shards); bal.update({s["shard_id"]: s["load"] for s in shards})
        return dict(ok=True, overloaded_zones=ov, overflow_shards=sh, split_parties=0, balanced_loads=bal)
    def export_state(self):
        b = self._snap_body(); return {**b, "snapshot_sha256": sha256_canonical(b), "wal": _dc(self.durable_wal)}
    def reconcile_ledger(self): return reconcile_snapshot_payload(self.export_state())
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="persistent_world_sim.py"); s = p.add_subparsers(dest="command", required=True)
    s.add_parser("inspect").add_argument("--format", choices=("json",), default="json"); return p
def main(argv: list[str] | None = None) -> int:
    if build_parser().parse_args(argv).command != "inspect": return 1
    print(canonical_json(dict(schema_version=SCHEMA_VERSION, default_zones=list(DEFAULT_ZONES),
                              border_x=DEFAULT_BORDER_X, halo_width=DEFAULT_HALO_WIDTH))); return 0
if __name__ == "__main__": raise SystemExit(main())
