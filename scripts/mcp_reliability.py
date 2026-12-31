#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, math, os, re, secrets, socket, subprocess, sys, tempfile, time, urllib.error
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.mcp_fixtures import (
    DEFAULT_COLD_START_TIMEOUT, SCORECARD_STAGES, SUPPORTED_ENGINES, SUPPORTED_MODES, create_disposable_fixture,
    probe_stdio_server, rpc_call, start_mock_server_process, stop_mock_server_process, verify_fixture_disk_state,
)

SCHEMA_VERSION = "1.0.0"
DEFAULT_REGISTRY = Path("studio/mcp_registry.json")
DEFAULT_HISTORY_DIR = Path("artifacts/mcp_scorecards")
REQUIRED_SERVER_FIELDS: frozenset[str] = frozenset({
    "id", "vendor", "upstream", "package", "endpoint", "engine", "transport", "tier", "precedence",
    "status", "production_enabled", "pinned_version", "spdx_license", "loopback_only",
    "required_tools", "expected_params", "last_verified_scorecard", "notes",
})
FUNCTIONAL_STAGES = tuple(s for s in SCORECARD_STAGES if s != "metrics_cost")
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
HOLD_STATUSES = frozenset({"HOLD_PRE_REDESIGN", "HOLD_M0_OWNER_APPROVAL"})
CRITICAL_CLAIM_STAGES = SCORECARD_STAGES
SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_-]+")
SKIP_BIND_KEYS = frozenset({"notes", "description"})
WILDCARD_BIND_RE = re.compile(r"(?:0\.0\.0\.0|\[::\]|(?<![0-9A-Fa-f:])(?:::)(?=$|[:/\s,\"'\]})]))")
LATEST_NPM_TAG_RE = re.compile(r"@latest(?=$|[\s,\"'\]})])", re.I)
REQUIRED_METRIC_SPEC: tuple[tuple[str, bool], ...] = (
    ("p50_ms", False), ("p95_ms", False), ("error_count", True), ("approx_schema_tokens", True), ("recovery_ms", False),
)

def _evidence(scope: str) -> dict[str, Any]: return {"evidence_scope": scope, "live_verified": False}
def load_registry(path: Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Registry root must be an object: {path}")
    return data

def _any_str(v: Any, pred: Any) -> bool:
    return bool(pred(v)) if isinstance(v, str) else (any(_any_str(i, pred) for i in v) if isinstance(v, list) else (any(k not in SKIP_BIND_KEYS and _any_str(val, pred) for k, val in v.items()) if isinstance(v, dict) else False))
def _has_wildcard_bind(v: Any) -> bool: return _any_str(v, WILDCARD_BIND_RE.search)
def _has_latest_tag(v: Any) -> bool: return _any_str(v, LATEST_NPM_TAG_RE.search)
def _is_int(value: Any) -> bool: return isinstance(value, int) and not isinstance(value, bool)
def _valid_metric(value: Any, *, integer: bool = False) -> bool:
    if type(value) is int: return value >= 0
    if not integer and type(value) is float and math.isfinite(value): return value >= 0.0
    return False

def _check_metrics_cost(stage: dict[str, Any], budgets: dict[str, Any] | None = None) -> list[str]:
    errs = [f"metrics_cost_invalid:{k}" for k, is_int in REQUIRED_METRIC_SPEC if k not in stage or not _valid_metric(stage.get(k), integer=is_int)]
    if isinstance(budgets, dict):
        for obs_k, bud_k, is_int in (("p95_ms", "p95_latency_ms_max", False), ("approx_schema_tokens", "max_response_tokens", True)):
            if bud_k in budgets:
                val, ceil = stage.get(obs_k), budgets.get(bud_k)
                if not _valid_metric(ceil, integer=is_int) or not _valid_metric(val, integer=is_int): errs.append(f"metrics_budget_invalid:{obs_k}")
                elif val > ceil: errs.append(f"metrics_budget_exceeded:{obs_k}")
    return errs

def _scan_live_configs(repo_root: Path) -> tuple[list[tuple[str, str]], list[str]]:
    entries: list[tuple[str, str]] = []
    errors: list[str] = []
    plugins = repo_root / ".agents" / "plugins"
    for cfg_path in (repo_root / ".gemini" / "settings.json", *(sorted(plugins.glob("*/mcp_config.json")) if plugins.is_dir() else ())):
        if not cfg_path.is_file(): continue
        rel = cfg_path.relative_to(repo_root).as_posix()
        try: data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc: errors.append(f"invalid_live_config:{rel}:{exc}"); continue
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        for key, cfg in (servers.items() if isinstance(servers, dict) else ()):
            entries.append((rel, str(key)))
            if _has_wildcard_bind(cfg): errors.append(f"wildcard_bind_live_config:{rel}:{key}")
            if _has_latest_tag(cfg): errors.append(f"unpinned_latest_tag:{rel}:{key}")
            if str(key) == "unity_rql" and _any_str(cfg, lambda s: "ai-game.dev" in s.lower()): errors.append("cloud_relay_forbidden:unity_rql")
    return entries, errors

def audit_registry(registry: dict[str, Any], repo_root: Path | None = None, *, today: str | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    today_str = today or date.today().isoformat()
    if not isinstance(registry.get("schema_version"), str) or not registry["schema_version"].strip():
        errors.append("missing_or_invalid_schema_version")
    raw_servers = registry.get("servers")
    servers = raw_servers if isinstance(raw_servers, list) and raw_servers else []
    if not servers: errors.append("empty_or_invalid_servers")
    by_id: dict[str, dict[str, Any]] = {}
    for idx, srv in enumerate(servers):
        if not isinstance(srv, dict): errors.append(f"invalid_server_entry:{idx}"); continue
        sid = srv.get("id")
        if not isinstance(sid, str) or not sid.strip(): errors.append(f"missing_server_id:{idx}"); continue
        if sid in by_id: errors.append(f"duplicate_server_id:{sid}"); continue
        by_id[sid] = srv
        if (missing := sorted(REQUIRED_SERVER_FIELDS - srv.keys())): errors.append(f"missing_fields:{sid}:{','.join(missing)}")
        if _has_wildcard_bind(srv): errors.append(f"wildcard_bind_registry:{sid}")
        if _has_latest_tag(srv) or str(srv.get("pinned_version") or "").strip().lower() in ("@latest", "latest"):
            errors.append(f"unpinned_latest_tag:registry:{sid}")
        ep = str(srv.get("endpoint") or "")
        host = (urlparse(ep).hostname or "").lower() if ep.startswith(("http://", "https://")) else ""
        if srv.get("loopback_only") is True and host and host not in LOOPBACK_HOSTS:
            errors.append(f"non_loopback_endpoint:{sid}:{host}")
        if any(t in f"{sid} {srv.get('upstream', '')} {srv.get('package', '')}".lower() for t in ("gamefactory-3a", "gamefactory_3a")) and (srv.get("status") != "HOLD_PRE_REDESIGN" or srv.get("production_enabled") is not False):
            errors.append(f"gamefactory_hold_violation:{sid}")
        published, until = srv.get("target_published_at"), srv.get("cooldown_until")
        if srv.get("target_version") and (not isinstance(published, str) or published[:len(today_str)] <= today_str) and isinstance(until, str) and today_str < until:
            warnings.append(f"cooldown_active:{sid}")
    if "unity" not in by_id or "unity_rql" not in by_id:
        errors.append("unity_split_missing_server")
    else:
        u, r = by_id["unity"], by_id["unity_rql"]
        uv, rv = str(u.get("vendor") or "").lower(), str(r.get("vendor") or "").lower()
        up, rp = str(u.get("package") or "").lower(), str(r.get("package") or "").lower()
        uu, ru = str(u.get("upstream") or "").lower(), str(r.get("upstream") or "").lower()
        if "coplay" not in uv or "mcpforunityserver" not in up: errors.append("unity_identity_invalid:unity")
        if ("ivan" not in rv and "murzak" not in rv) or "ivanmurzak/unity-mcp" not in ru: errors.append("unity_identity_invalid:unity_rql")
        if uv == rv or uu == ru or (up == rp and str(u.get("endpoint") or "").lower() == str(r.get("endpoint") or "").lower()): errors.append("unity_split_collapsed")
    ue = by_id.get("unreal_official")
    if ue is None:
        errors.append("missing_unreal_official")
    elif ue.get("tier") != "primary" or not _is_int(ue.get("precedence")) or ue["precedence"] != 1 or ue.get("loopback_only") is not True or str(ue.get("endpoint") or "").rstrip("/") != "http://127.0.0.1:8000/mcp":
        errors.append("unreal_official_precedence_invalid")
    errors.extend(f"unreal_fallback_invalid:{uid}" for uid in ("unreal", "mcp_unreal") if uid in by_id and (by_id[uid].get("tier") != "fallback" or not _is_int(by_id[uid].get("precedence")) or by_id[uid]["precedence"] <= 1))
    for pid in ("meshy", "hi3d"):
        ps = by_id.get(pid)
        if ps is None or ps.get("status") != "HOLD_M0_OWNER_APPROVAL" or ps.get("production_enabled") is not False:
            errors.append(f"missing_paid_server:{pid}" if ps is None else f"paid_hold_violation:{pid}")
    if repo_root is not None:
        live_entries, live_errors = _scan_live_configs(Path(repo_root))
        errors.extend(live_errors)
        errors.extend(f"unregistered_live_server:{rel}:{key}" for rel, key in live_entries if key not in by_id)
    return {**_evidence("configuration_only"), "schema_version": SCHEMA_VERSION, "valid": not errors, "server_count": len(servers), "errors": errors, "warnings": warnings}

def _is_timeout_error(exc: BaseException) -> bool:
    return isinstance(exc, (TimeoutError, socket.timeout)) or (isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, (TimeoutError, socket.timeout))) or "timed out" in str(exc).lower()
def _unwrap_rpc(resp: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None, str | None]:
    if not isinstance(resp, dict): return None, "non_dict_rpc_response", None
    if resp.get("error") is not None: return None, json.dumps(resp["error"]), None
    res = resp.get("result") if isinstance(resp.get("result"), dict) else resp
    sid = res.get("sessionId") or res.get("session_id") or resp.get("_session_id")
    return res, None, str(sid) if sid else None
def _is_verified(state: dict[str, Any], initial_sha: str | None) -> bool:
    cur = state.get("current_sha256") or state.get("sha256") or state.get("disk_sha256") if isinstance(state, dict) else None
    return isinstance(state, dict) and state.get("verified") is True and state.get("independent_readback_verified") is True and state.get("state_changed_as_expected") is True and state.get("changed") is True and not (initial_sha and cur and cur == initial_sha)
def _disk_unchanged(state: dict[str, Any], initial_sha: str | None) -> bool:
    cur = state.get("current_sha256") or state.get("sha256") or state.get("disk_sha256") if isinstance(state, dict) else None
    return (cur == initial_sha) if (initial_sha and cur) else (isinstance(state, dict) and state.get("changed") is False)
def _tree_has_token(root: Path, token: str) -> bool:
    needle = token.encode("utf-8")
    for p in root.rglob("*"):
        if p.is_file():
            try:
                if needle in p.read_bytes(): return True
            except OSError: continue
    return False
def _stage(passed: bool, ms: float, *, status: str | None = None, **extra: Any) -> dict[str, Any]: return {"passed": passed, "status": status or ("PASS" if passed else "FAIL"), "latency_ms": round(ms, 2), **extra}
def _pct_ms(samples: list[float], pct: float) -> float: return 0.0 if not samples else round(sorted(samples)[min(len(samples) - 1, max(0, math.ceil(pct * len(samples)) - 1))], 2)
def _find_server(registry: dict[str, Any], server_id: str) -> dict[str, Any] | None: return next((s for s in registry.get("servers", []) if isinstance(s, dict) and s.get("id") == server_id), None)
def _write_json_atomic(target: Path, payload: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle: json.dump(payload, handle, indent=2, ensure_ascii=False); handle.write("\n")
        os.replace(tmp_name, target)
    except Exception: Path(tmp_name).unlink(missing_ok=True); raise

def _check_tools(tools_list: list[dict[str, Any]], req_tools: list[str], exp_params: dict[str, list[str]]) -> tuple[list[str], dict[str, list[str]]]:
    t_map = {str(t.get("name")): t for t in tools_list if t.get("name")}
    missing = [t for t in req_tools if t not in t_map]
    bad_params: dict[str, list[str]] = {}
    for name, params in exp_params.items():
        if name not in t_map:
            missing.append(name) if name not in missing else None; continue
        schema = t_map[name].get("inputSchema") if isinstance(t_map[name].get("inputSchema"), dict) else {}
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        reqs = set(schema.get("required")) if isinstance(schema.get("required"), list) else set()
        if (bad := [p for p in params if p not in props or p not in reqs]): bad_params[name] = bad
    return missing, bad_params

def run_scorecard(
    server_id: str, registry: dict[str, Any], *, mock_mode: str = "healthy", timeout: float = DEFAULT_COLD_START_TIMEOUT,
    history_dir: Path | None = None, today: str | None = None, protocol_version: str = "2025-11-25",
) -> dict[str, Any]:
    if (server := _find_server(registry, server_id)) is None: raise KeyError(f"Unknown server_id: {server_id}")
    engine = str(server.get("engine")) if server.get("engine") in SUPPORTED_ENGINES else "web"
    req_tools = [str(t) for t in (server.get("required_tools") or [])]
    exp_params = {str(k): [str(p) for p in v] for k, v in (server.get("expected_params") or {}).items()}
    mock_tools = {name: [] for name in req_tools} | exp_params
    init_p = {"protocolVersion": protocol_version, "capabilities": {}, "clientInfo": {"name": "mcp-reliability", "version": SCHEMA_VERSION}}
    stages: dict[str, dict[str, Any]] = {}
    latencies: list[float] = []
    discovered: list[dict[str, Any]] = []
    observed_version, errors_n, recovery_ms, req_seq = None, 0, 0.0, 0
    nonce = f"mcp-verify-{server_id}-{secrets.token_hex(6)}"
    def call(url: str, method: str, params: dict[str, Any] | None, sid: str | None, *, hold_url: bool = False) -> tuple[dict[str, Any] | None, str | None, str | None, float, bool]:
        nonlocal req_seq
        req_seq += 1; t0 = time.perf_counter()
        try:
            raw = rpc_call(url, method, params, timeout=timeout, request_id=req_seq, session_id=sid)
            ms = (time.perf_counter() - t0) * 1000.0; latencies.append(ms)
            return (*_unwrap_rpc(raw), ms, False)
        except Exception as exc:
            ms = (time.perf_counter() - t0) * 1000.0; latencies.append(ms)
            return None, str(exc), None, ms, _is_timeout_error(exc) or (hold_url and isinstance(exc, urllib.error.URLError))
    def spawn(root: Path, peer: Path | None = None) -> tuple[subprocess.Popen[bytes], str]:
        return start_mock_server_process(server_id, engine, root, mode=mock_mode, peer_fixture_root=peer, required_tools=mock_tools or None, protocol_version=protocol_version, timeout=timeout)
    with tempfile.TemporaryDirectory(prefix=f"mcp-sc-{SAFE_ID_RE.sub('_', server_id)}-") as tmp_dir:
        tmp, main_root = Path(tmp_dir), Path(tmp_dir) / "main"; main_root.mkdir()
        fixture = create_disposable_fixture(engine, main_root)
        init_sha, proj_root = fixture.get("initial_sha256"), str(fixture["root"])
        proc: subprocess.Popen[bytes] | None = None
        url, sid, blocked = "", None, False
        try:
            t0 = time.perf_counter()
            try: proc, url = spawn(main_root)
            except Exception as exc:
                errors_n += 1; blocked = True
                stages["cold_handshake"] = _stage(False, (time.perf_counter() - t0) * 1000.0, status="HOLD" if (_is_timeout_error(exc) or isinstance(exc, urllib.error.URLError)) else "FAIL", error=str(exc))
            if not blocked:
                ir, ie, sid, ms, ih = call(url, "initialize", init_p, None, hold_url=True)
                info = (ir or {}).get("serverInfo")
                observed_version = info.get("version") if isinstance(info, dict) else None
                ok = not ie and ir is not None and ir.get("protocolVersion") == protocol_version
                errors_n += int(not ok); blocked = bool(ie or ir is None)
                stages["cold_handshake"] = _stage(ok, ms, status="HOLD" if (ie and ih) else None, protocol_version=(ir or {}).get("protocolVersion"), expected_protocol=protocol_version, error=ie)
            if blocked:
                stages.update({n: _stage(False, 0.0, status=stages["cold_handshake"]["status"], skipped=True, error="blocked_by_cold_handshake") for n in FUNCTIONAL_STAGES[1:]})
            else:
                tr, te, _, ms, th = call(url, "tools/list", {}, sid)
                if te or tr is None or not isinstance(tr.get("tools"), list):
                    errors_n += 1; stages["tool_discovery"] = _stage(False, ms, status="HOLD" if th else "FAIL", error=te or "invalid_tools_list")
                else:
                    discovered = [t for t in tr["tools"] if isinstance(t, dict)]
                    mt, mp = _check_tools(discovered, req_tools, exp_params)
                    ok = not mt and not mp; errors_n += int(not ok)
                    stages["tool_discovery"] = _stage(ok, ms, discovered_count=len(discovered), missing_tools=mt, missing_params=mp)
                ir, ie, _, ms, ih = call(url, "tools/call", {"name": "inspect_scene", "arguments": {"project_root": proj_root}}, sid)
                unchanged = _disk_unchanged(verify_fixture_disk_state(fixture, nonce), init_sha)
                ok = ie is None and isinstance(ir, dict) and unchanged; errors_n += int(not ok)
                stages["readonly_inspect"] = _stage(ok, ms, status="HOLD" if (ie and ih) else None, disk_unchanged=unchanged, error=ie)
                wr, we, _, ms, wh = call(url, "tools/call", {"name": "write_fixture_marker", "arguments": {"project_root": proj_root, "marker": nonce}}, sid)
                wr_ok = we is None and isinstance(wr, dict); errors_n += int(not wr_ok)
                stages["fixture_write"] = _stage(wr_ok, ms, status="HOLD" if (we and wh) else None, nonce=nonce, rpc_ok=wr_ok, rpc_error=we)
                v0 = time.perf_counter(); disk_after = verify_fixture_disk_state(fixture, nonce)
                v_ok = _is_verified(disk_after, init_sha); errors_n += int(not v_ok)
                stages["independent_verify"] = _stage(v_ok, (time.perf_counter() - v0) * 1000.0, verified=v_ok, independent_readback_verified=bool(disk_after.get("independent_readback_verified") is True), state_changed_as_expected=bool(disk_after.get("state_changed_as_expected") is True), disk_state=disk_after)
                c0, dead, reconn, c_err, c_hold = time.perf_counter(), False, False, None, False
                if proc is not None:
                    proc.kill()
                    try: proc.wait(timeout=3)
                    except subprocess.TimeoutExpired: pass
                    stop_mock_server_process(proc); proc = None
                try: rpc_call(url, "tools/list", {}, timeout=min(timeout, 1.5), request_id=999, session_id=sid)
                except (OSError, urllib.error.URLError, TimeoutError): dead = True
                r0 = time.perf_counter()
                try:
                    proc, url = spawn(main_root)
                    ri, rie, sid, _, rih = call(url, "initialize", init_p, None)
                    rn, rne, _, _, rnh = call(url, "tools/call", {"name": "inspect_scene", "arguments": {"project_root": proj_root}}, sid)
                    reconn, c_err, c_hold = (rie is None and rne is None and isinstance(ri, dict) and isinstance(rn, dict)), (rie or rne), bool((rie and rih) or (rne and rnh))
                except Exception as exc: c_err, c_hold = str(exc), _is_timeout_error(exc)
                recovery_ms = round((time.perf_counter() - r0) * 1000.0, 2)
                persisted = _is_verified(verify_fixture_disk_state(fixture, nonce), init_sha)
                c_ok = dead and reconn and persisted; errors_n += int(not c_ok)
                stages["crash_reconnect"] = _stage(c_ok, (time.perf_counter() - c0) * 1000.0, status="HOLD" if c_hold else None, dead_after_kill=dead, reconnected=reconn, persisted_after_restart=persisted, recovery_ms=recovery_ms, error=c_err)
                iso0, da, db = time.perf_counter(), tmp / "session_a", tmp / "session_b"; da.mkdir(); db.mkdir()
                fa, fb = create_disposable_fixture(engine, da), create_disposable_fixture(engine, db)
                pa = pb = None; na, nb = f"iso-a-{secrets.token_hex(6)}", f"iso-b-{secrets.token_hex(6)}"
                iso_ok = iso_hold = leak_ba = leak_ab = False; iso_err: str | None = None
                try:
                    pa, ua = spawn(da, db); pb, ub = spawn(db, da)
                    _, ea, sa, _, ha = call(ua, "initialize", init_p, None); _, eb, sb, _, hb = call(ub, "initialize", init_p, None)
                    _, wa, _, _, hwa = call(ua, "tools/call", {"name": "write_fixture_marker", "arguments": {"project_root": str(fa["root"]), "marker": na}}, sa)
                    _, wb, _, _, hwb = call(ub, "tools/call", {"name": "write_fixture_marker", "arguments": {"project_root": str(fb["root"]), "marker": nb}}, sb)
                    leak_ba, leak_ab = _tree_has_token(da, nb), _tree_has_token(db, na)
                    iso_err, iso_hold = ea or eb or wa or wb, bool((ea and ha) or (eb and hb) or (wa and hwa) or (wb and hwb))
                    iso_ok = not iso_err and _is_verified(verify_fixture_disk_state(fa, na), fa.get("initial_sha256")) and _is_verified(verify_fixture_disk_state(fb, nb), fb.get("initial_sha256")) and not leak_ba and not leak_ab
                except Exception as exc: iso_err, iso_hold = str(exc), _is_timeout_error(exc)
                finally:
                    for child in (pa, pb): stop_mock_server_process(child) if child is not None else None
                errors_n += int(not iso_ok)
                stages["concurrent_isolation"] = _stage(iso_ok, (time.perf_counter() - iso0) * 1000.0, status="HOLD" if iso_hold else None, leak_b_in_a=leak_ba, leak_a_in_b=leak_ab, error=iso_err)
        finally:
            stop_mock_server_process(proc) if proc is not None else None
    metrics = {"p50_ms": _pct_ms(latencies, 0.50), "p95_ms": _pct_ms(latencies, 0.95), "error_count": errors_n, "approx_schema_tokens": max(1, len(json.dumps(discovered)) // 4), "recovery_ms": recovery_ms}
    m_errs = _check_metrics_cost(metrics, server.get("budgets"))
    stages["metrics_cost"] = _stage(not m_errs, 0.0, **metrics, **({"errors": m_errs} if m_errs else {}))
    verdict = "HOLD" if any(stages[s].get("status") == "HOLD" for s in FUNCTIONAL_STAGES) else ("PASS" if all(stages[s].get("passed") is True for s in SCORECARD_STAGES) else "FAIL")
    timestamp = f"{today}T00:00:00Z" if today else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload: dict[str, Any] = {**_evidence("mock_fixture"), "schema_version": SCHEMA_VERSION, "server_id": server_id, "vendor": server.get("vendor", ""), "engine": engine, "mock_mode": mock_mode, "timestamp": timestamp, "verdict": verdict, "stages": {n: stages[n] for n in SCORECARD_STAGES}, "metrics": metrics, "archive_path": None, "evidence_kind": "mock", "registry_pin": server.get("pinned_version"), "server_version": observed_version}
    if history_dir is not None:
        target = Path(history_dir) / f"{SAFE_ID_RE.sub('_', server_id)}-{timestamp.replace(':', '').replace('-', '')}-{secrets.token_hex(4)}.json"
        payload["archive_path"] = str(target); _write_json_atomic(target, payload)
    return payload

def evaluate_scorecard(card: dict[str, Any], registry: dict[str, Any] | None = None) -> dict[str, Any]:
    sid = str(card.get("server_id") or "").strip() if isinstance(card, dict) else ""
    errors = [] if sid else ["missing_server_id"]
    stage_map = card.get("stages") if isinstance(card, dict) and isinstance(card.get("stages"), dict) else {}
    errors.extend(f"stage_failed:{n}" for n in SCORECARD_STAGES if not isinstance(stage_map.get(n), dict) or stage_map[n].get("passed") is not True or stage_map[n].get("status", "PASS") != "PASS")
    iv = stage_map.get("independent_verify") if isinstance(stage_map.get("independent_verify"), dict) else {}
    if iv.get("independent_readback_verified") is not True or iv.get("state_changed_as_expected") is not True: errors.append("fail_closed_readback_unverified")
    mc = stage_map.get("metrics_cost") if isinstance(stage_map.get("metrics_cost"), dict) else {}
    srv = _find_server(registry, sid) if (registry and sid) else None
    errors.extend(_check_metrics_cost(mc, srv.get("budgets") if srv else None))
    return {**_evidence("unverified_archive"), "schema_version": SCHEMA_VERSION, "server_id": sid, "valid": not errors, "verdict": "PASS" if not errors else "FAIL", "errors": errors}

def _read_history_entries(history_dir: Path, server_id: str | None) -> list[tuple[Path, dict[str, Any]]]:
    root, out = Path(history_dir), []
    for path in (sorted(root.glob("*.json")) if root.is_dir() else ()):
        try: data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): continue
        if isinstance(data, dict) and (server_id is None or data.get("server_id") == server_id):
            mode = data.get("mock_mode")
            fixture = isinstance(mode, str) and mode in SUPPORTED_MODES and data.get("live_verified", False) is False and data.get("evidence_scope", "mock_fixture") == "mock_fixture"
            out.append((path, data | _evidence("mock_fixture" if fixture else "unverified_archive")))
    return out
def list_history(server_id: str | None, *, history_dir: Path) -> dict[str, Any]:
    cards = [d for _, d in _read_history_entries(history_dir, server_id)]
    fixtures = bool(cards) and all(c["evidence_scope"] == "mock_fixture" for c in cards)
    return {**_evidence("mock_fixture" if fixtures else "unverified_archive"), "count": len(cards), "scorecards": cards}

def verify_claim(server_id: str, claim: str, *, history_dir: Path, registry: dict[str, Any], max_age_days: int = 30, today: str | None = None) -> dict[str, Any]:
    reasons: list[str] = []
    scorecard_path: str | None = None
    if (server := _find_server(registry, server_id)) is None: reasons.append(f"unknown_server:{server_id}")
    else:
        if str(server.get("status") or "") in HOLD_STATUSES: reasons.append(f"registry_status:{server['status']}")
        if server.get("production_enabled") is not True: reasons.append("production_disabled")
    if not (candidates := _read_history_entries(history_dir, server_id)): reasons.append("no_archived_scorecard")
    else:
        newest_path, newest = max(candidates, key=lambda item: (str(item[1].get("timestamp", "")), item[0].name))
        scorecard_path = str(newest_path)
        pin = (server or {}).get("pinned_version")
        if newest.get("mock_mode") is not None or newest.get("evidence_kind") != "live": reasons.append("production_evidence_required")
        if not isinstance(pin, str) or pin.strip().lower() in {"", "unpinned", "latest", "@latest", "*"} or newest.get("server_version") != pin or newest.get("registry_pin", pin) != pin:
            reasons.append("unverified_server_version")
        claims = newest.get("verified_capabilities")
        if not isinstance(claims, list) or not isinstance(claim, str) or not claim.strip() or claim not in claims: reasons.append("capability_not_verified")
        if newest.get("verdict") != "PASS": reasons.append(f"scorecard_verdict:{newest.get('verdict')}")
        try:
            age_days = ((date.fromisoformat(today) if today else date.today()) - date.fromisoformat(str(newest.get("timestamp", ""))[:10])).days
            if age_days < 0: reasons.append(f"scorecard_future_dated:{age_days}d")
            elif age_days > max_age_days: reasons.append(f"scorecard_stale:{age_days}d")
        except ValueError: reasons.append("invalid_scorecard_timestamp")
        stage_map = newest.get("stages") if isinstance(newest.get("stages"), dict) else {}
        for name in CRITICAL_CLAIM_STAGES:
            stage = stage_map.get(name)
            if not isinstance(stage, dict) or stage.get("passed") is not True or stage.get("status", "PASS") != "PASS":
                reasons.append(f"stage_failed:{name}")
        iv = stage_map.get("independent_verify") if isinstance(stage_map.get("independent_verify"), dict) else {}
        if ({"independent_readback_verified", "state_changed_as_expected", "disk_state", "verified"} & iv.keys()) and (iv.get("independent_readback_verified") is not True or iv.get("state_changed_as_expected") is not True):
            reasons.append("fail_closed_readback_unverified")
        mc = stage_map.get("metrics_cost") if isinstance(stage_map.get("metrics_cost"), dict) else {}
        if ({k for k, _ in REQUIRED_METRIC_SPEC} & mc.keys()) or (server and isinstance(server.get("budgets"), dict)):
            reasons.extend(_check_metrics_cost(mc, server.get("budgets") if server else None))
    scope = newest["evidence_scope"] if candidates else "unverified_archive"
    return {**_evidence(scope), "allowed": not reasons, "server_id": server_id, "claim": claim, "verdict": "FAIL" if reasons else "PASS", "reasons": reasons, "scorecard_path": scorecard_path}

def _format_markdown(command: str, payload: dict[str, Any]) -> str:
    scope = f"Evidence limited to `{payload.get('evidence_scope', 'unverified_archive')}`. No live bridge tested (`live_verified=false`)."
    if command == "audit-registry": return "\n".join([f"# MCP Registry Audit: {'PASS' if payload['valid'] else 'FAIL'}", scope, f"- Servers: {payload['server_count']}", *[f"- ERROR: {e}" for e in payload["errors"]], *[f"- WARN: {w}" for w in payload["warnings"]]])
    if command == "run-scorecard": return "\n".join([f"# MCP Scorecard `{payload['server_id']}`: {payload['verdict']}", scope, f"- Mode: `{payload['mock_mode']}` | Timestamp: `{payload['timestamp']}`", *[f"- `{n}`: **{i['status']}** ({i['latency_ms']} ms)" for n, i in payload["stages"].items()]])
    if command == "verify-claim": return "\n".join([f"# Claim Verification `{payload['server_id']}`: {payload['verdict']}", scope, f"- Claim: {payload['claim']}", *[f"- Reason: `{r}`" for r in payload["reasons"]]])
    if command == "evaluate-scorecard": return "\n".join([f"# Scorecard Gate `{payload['server_id']}`: {payload['verdict']}", scope, *[f"- Error: `{e}`" for e in payload["errors"]]])
    if command == "probe-stdio": return "\n".join([f"# Stdio MCP Probe: {payload['status']}", f"- Framing: `{payload['framing']}` | Tools: `{payload['tools_count']}`", *[f"- Error: `{e}`" for e in payload["errors"]]])
    return "\n".join([f"# MCP Scorecard History ({payload['count']})", scope, *[f"- `{c.get('timestamp')}` `{c.get('server_id')}` **{c.get('verdict')}** (`{c.get('mock_mode')}`, `{c['evidence_scope']}`)" for c in payload["scorecards"]]])

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mcp_reliability", description="MCP registry audit, stdio prober, and eight-stage mock fixture scorecard. No live bridge verification.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("audit-registry", help="Check the registry, @latest ban, and optional local configuration files offline.")
    p.add_argument("--registry", default=str(DEFAULT_REGISTRY)); p.add_argument("--repo-root", default=None); p.add_argument("--today", default=None); p.add_argument("--format", choices=("json", "markdown"), default="json")
    p = sub.add_parser("run-scorecard", help="Run eight stages on a mock MCP server with disposable project fixtures.")
    p.add_argument("--registry", default=str(DEFAULT_REGISTRY)); p.add_argument("--server", required=True); p.add_argument("--mode", default="healthy"); p.add_argument("--timeout", type=float, default=DEFAULT_COLD_START_TIMEOUT); p.add_argument("--history-dir", default=str(DEFAULT_HISTORY_DIR)); p.add_argument("--today", default=None); p.add_argument("--format", choices=("json", "markdown"), default="json")
    p = sub.add_parser("verify-claim", help="Require live evidence for this capability and pinned server version without launching a live bridge.")
    p.add_argument("--registry", default=str(DEFAULT_REGISTRY)); p.add_argument("--server", required=True); p.add_argument("--claim", required=True); p.add_argument("--history-dir", default=str(DEFAULT_HISTORY_DIR)); p.add_argument("--max-age-days", type=int, default=30); p.add_argument("--today", default=None); p.add_argument("--format", choices=("json", "markdown"), default="json")
    p = sub.add_parser("evaluate-scorecard", help="Fail-closed evaluation of an 8-stage scorecard JSON.")
    p.add_argument("--scorecard", required=True); p.add_argument("--registry", default=str(DEFAULT_REGISTRY)); p.add_argument("--format", choices=("json", "markdown"), default="json")
    p = sub.add_parser("probe-stdio", help="Probe a stdio MCP command over binary pipes with Content-Length or NDJSON framing.")
    p.add_argument("--command", dest="server_argv", nargs="+", required=True); p.add_argument("--timeout", type=float, default=DEFAULT_COLD_START_TIMEOUT); p.add_argument("--framing", choices=("ndjson", "content-length"), default="ndjson"); p.add_argument("--format", choices=("json", "markdown"), default="json")
    p = sub.add_parser("history", help="List archived scorecards with their evidence scope. No live verification.")
    p.add_argument("--server", default=None); p.add_argument("--history-dir", default=str(DEFAULT_HISTORY_DIR)); p.add_argument("--format", choices=("json", "markdown"), default="json")
    return parser

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "audit-registry": result = audit_registry(load_registry(Path(args.registry)), Path(args.repo_root) if args.repo_root else None, today=args.today); ok = bool(result["valid"])
    elif args.command == "run-scorecard": result = run_scorecard(args.server, load_registry(Path(args.registry)), mock_mode=args.mode, timeout=args.timeout, history_dir=Path(args.history_dir) if args.history_dir else None, today=args.today); ok = result["verdict"] == "PASS"
    elif args.command == "verify-claim": result = verify_claim(args.server, args.claim, history_dir=Path(args.history_dir), registry=load_registry(Path(args.registry)), max_age_days=args.max_age_days, today=args.today); ok = bool(result["allowed"])
    elif args.command == "evaluate-scorecard": result = evaluate_scorecard(load_registry(Path(args.scorecard)), load_registry(Path(args.registry)) if args.registry and Path(args.registry).is_file() else None); ok = bool(result["valid"])
    elif args.command == "probe-stdio": result = probe_stdio_server(args.server_argv, timeout_s=args.timeout, framing=args.framing); ok = result["status"] == "PASS"
    else: result = list_history(args.server, history_dir=Path(args.history_dir)); ok = True
    print(_format_markdown(args.command, result) if args.format == "markdown" else json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if ok else 1

if __name__ == "__main__":
    raise SystemExit(main())
