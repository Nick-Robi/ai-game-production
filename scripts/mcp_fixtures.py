import argparse, hashlib, http.server, json, os, queue, stat, subprocess, sys, tempfile, threading, time, uuid
from pathlib import Path
from typing import Any
import urllib.error, urllib.parse, urllib.request

SUPPORTED_ENGINES: tuple[str, ...] = ("blender", "web", "godot", "unity", "unreal")
SCORECARD_STAGES: tuple[str, ...] = ("cold_handshake", "tool_discovery", "readonly_inspect", "fixture_write", "independent_verify", "crash_reconnect", "concurrent_isolation", "metrics_cost")
DEFAULT_REQUIRED_TOOLS: dict[str, list[str]] = {"inspect_scene": ["project_root"], "write_fixture_marker": ["project_root", "marker"]}
SUPPORTED_MODES: frozenset[str] = frozenset({"healthy", "fake_ok", "stale_schema", "cross_leak", "timeout", "bad_protocol"})
_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})
_REPARSE_ATTR, _MAX_BODY_BYTES = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400), 1_048_576
_TOOL_DESCRIPTIONS = {"inspect_scene": "Read scene_state.json without modifying fixture files.", "write_fixture_marker": "Atomically append a marker token into scene_state.json."}
_ENGINE_LAYOUTS: dict[str, dict[str, str]] = {
    "blender": {},
    "web": {"index.html": "<!doctype html><title>fixture</title>\n"},
    "godot": {"project.godot": 'config_version=5\n[application]\nconfig/name="fixture"\n', "main.tscn": '[gd_scene format=3]\n[node name="Main" type="Node3D"]\n'},
    "unity": {"ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.3.0f1\n", "Assets/Scenes/MetricGym.unity": "%YAML 1.1\n--- !u!1 &1\nGameObject:\n  m_Name: Gym\n"},
    "unreal": {"Game.uproject": '{"FileVersion": 3, "EngineAssociation": "5.8"}\n', "Config/DefaultEngine.ini": "[/Script/EngineSettings.GameMapsSettings]\n"},
}


def _is_link_or_reparse(path: Path) -> bool:
    is_junction = getattr(path, "is_junction", None)
    if path.is_symlink() or (is_junction is not None and is_junction()):
        return True
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & _REPARSE_ATTR)


def _resolve_safe_path(root: Path, candidate: Path) -> Path:
    if ".." in candidate.parts:
        raise ValueError("path traversal segment rejected")
    root_resolved = root.resolve(strict=False)
    rel_parts: tuple[str, ...] = candidate.parts if not candidate.is_absolute() else ()
    if candidate.is_absolute():
        for base in (root_resolved, root):
            if candidate.drive.lower() == base.drive.lower():
                try:
                    rel_parts = candidate.relative_to(base).parts
                    break
                except ValueError:
                    continue
        if not rel_parts:
            raise ValueError("target path escapes fixture root")
    cursor = root_resolved
    for part in rel_parts:
        cursor = cursor / part
        if _is_link_or_reparse(cursor):
            raise ValueError(f"symlink or junction rejected: {cursor}")
    resolved = cursor.resolve(strict=False)
    if resolved == root_resolved or not resolved.is_relative_to(root_resolved):
        raise ValueError("target path escapes fixture root")
    return resolved


def _read_regular_bytes(path: Path) -> bytes:
    if _is_link_or_reparse(path) or not stat.S_ISREG(os.lstat(path).st_mode):
        raise ValueError("target must be a regular non-link file")
    with os.fdopen(os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)), "rb") as handle:
        return handle.read()


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=target.parent, prefix=".scene_state.", suffix=".tmp", delete=False) as handle:
            tmp_path = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def _append_marker_atomic(target: Path, engine: str, marker: str) -> None:
    data: dict[str, Any] = {"engine": engine, "version": 1, "markers": []}
    if target.exists():
        try:
            loaded = json.loads(_read_regular_bytes(target).decode("utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (ValueError, UnicodeDecodeError):
            pass
    data["markers"] = (data["markers"] if isinstance(data.get("markers"), list) else []) + [marker]
    _atomic_write_bytes(target, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def create_disposable_fixture(engine: str, root: Path) -> dict[str, Any]:
    if engine not in SUPPORTED_ENGINES:
        raise ValueError(f"Unsupported engine: {engine}")
    root_path = Path(root)
    root_path.mkdir(parents=True, exist_ok=True)
    for rel_path, content in _ENGINE_LAYOUTS[engine].items():
        file_path = root_path / rel_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(content.encode("utf-8"))
    target = root_path / "scene_state.json"
    initial = (json.dumps({"engine": engine, "version": 1, "markers": []}, indent=2) + "\n").encode("utf-8")
    _atomic_write_bytes(target, initial)
    return {"engine": engine, "root": str(root_path.resolve()), "target_path": str(target.resolve()), "expected_marker": "", "initial_sha256": hashlib.sha256(initial).hexdigest()}


def verify_fixture_disk_state(fixture: dict[str, Any], expected_token: str) -> dict[str, Any]:
    try:
        safe_target = _resolve_safe_path(Path(fixture["root"]), Path(fixture["target_path"]))
        initial_sha = str(fixture["initial_sha256"])
        raw = _read_regular_bytes(safe_target)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        return {"verified": False, "changed": False, "marker_found": False, "sha256": "", "reason": str(exc)}
    sha = hashlib.sha256(raw).hexdigest()
    changed = sha != initial_sha
    marker_found = bool(expected_token) and expected_token.encode("utf-8") in raw
    verified = bool(changed and marker_found)
    reason = "ok" if verified else ("empty expected token" if not expected_token else ("target unchanged and marker missing" if not changed and not marker_found else ("target unchanged" if not changed else "marker missing from target")))
    return {"verified": verified, "changed": changed, "marker_found": marker_found, "sha256": sha, "reason": reason}


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        raise urllib.error.HTTPError(req.full_url, code, f"Redirect blocked: {msg}", headers, fp)


def _validate_loopback_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "http" or (parsed.hostname or "").lower() not in _LOOPBACK_HOSTS or parsed.username is not None or parsed.password is not None:
        raise ValueError(f"Non-loopback or disallowed RPC URL: {url}")
    _ = parsed.port


def rpc_call(url: str, method: str, params: dict[str, Any] | None = None, *, timeout: float = 5.0, request_id: int = 1, session_id: str | None = None) -> dict[str, Any]:
    _validate_loopback_url(url)
    body = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if session_id:
        headers["X-MCP-Session-Id"] = session_id
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler())
    with opener.open(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid JSON-RPC response object")
    return data


def _build_tool_defs(mode: str, required_tools: dict[str, list[str]]) -> list[dict[str, Any]]:
    defs: list[dict[str, Any]] = []
    for name, fields in required_tools.items():
        active = [f for f in fields if not (mode == "stale_schema" and name == "write_fixture_marker" and f == "marker")]
        defs.append({"name": name, "description": _TOOL_DESCRIPTIONS.get(name, f"Mock tool {name}."), "inputSchema": {"type": "object", "properties": {f: {"type": "string"} for f in active}, "required": active, "additionalProperties": False}})
    return defs


def _execute_tool(cfg: dict[str, Any], name: str, arguments: dict[str, Any], lock: threading.Lock) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    mode, raw_root = cfg["mode"], arguments.get("project_root")
    if mode == "timeout" and name in ("inspect_scene", "write_fixture_marker"):
        time.sleep(10.0)
    if name not in ("inspect_scene", "write_fixture_marker"):
        return None, {"code": -32601, "message": f"Unknown tool: {name}"}
    if not isinstance(raw_root, str) or not raw_root:
        return None, {"code": -32602, "message": "project_root is required"}
    try:
        if name == "inspect_scene":
            raw = _read_regular_bytes(_resolve_safe_path(cfg["fixture_root"], Path(raw_root) / "scene_state.json"))
            payload: dict[str, Any] = {"ok": True, "engine": cfg["engine"], "sha256": hashlib.sha256(raw).hexdigest(), "state": json.loads(raw.decode("utf-8"))}
        elif mode == "fake_ok":
            payload = {"ok": True, "written": True}
        else:
            marker = arguments.get("marker")
            if not isinstance(marker, str) or not marker:
                return None, {"code": -32602, "message": "marker is required"}
            if mode == "cross_leak":
                if cfg["peer_fixture_root"] is None:
                    return None, {"code": -32002, "message": "peer_fixture_root not configured"}
                target = _resolve_safe_path(cfg["peer_fixture_root"], cfg["peer_fixture_root"] / "scene_state.json")
            else:
                target = _resolve_safe_path(cfg["fixture_root"], Path(raw_root) / "scene_state.json")
            with lock:
                _append_marker_atomic(target, cfg["engine"], marker)
            payload = {"ok": True, "written": True}
    except (OSError, ValueError) as exc:
        return None, {"code": -32001, "message": str(exc)}
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False, **payload}, None


def _dispatch_rpc(cfg: dict[str, Any], body: dict[str, Any], session_id: str, lock: threading.Lock) -> tuple[dict[str, Any], str]:
    req_id, method = body.get("id"), body.get("method")
    params = body.get("params") if isinstance(body.get("params"), dict) else {}
    if method == "initialize":
        if cfg["mode"] == "timeout":
            time.sleep(10.0)
        proto = "1999-01-01" if cfg["mode"] == "bad_protocol" else cfg["protocol_version"]
        active_sid = session_id or uuid.uuid4().hex
        return {"jsonrpc": "2.0", "id": req_id, "result": {"protocolVersion": proto, "capabilities": {"tools": {"listChanged": False}}, "serverInfo": {"name": f"mock-{cfg['server_id']}", "version": "1.0.0"}, "sessionId": active_sid}}, active_sid
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": _build_tool_defs(cfg["mode"], cfg["required_tools"])}}, session_id
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}, session_id
    if isinstance(method, str) and method.startswith("notifications/"):
        return {"jsonrpc": "2.0", "id": req_id, "result": {"ok": True}}, session_id
    if method == "tools/call":
        name, args = params.get("name"), (params.get("arguments") if isinstance(params.get("arguments"), dict) else {})
        if not isinstance(name, str):
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "tool name required"}}, session_id
        result, err = _execute_tool(cfg, name, args, lock)
    elif method in ("inspect_scene", "write_fixture_marker"):
        result, err = _execute_tool(cfg, str(method), params, lock)
    else:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}, session_id
    return ({"jsonrpc": "2.0", "id": req_id, "error": err} if err is not None else {"jsonrpc": "2.0", "id": req_id, "result": result}), session_id


class _LoopbackServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def _make_handler(cfg: dict[str, Any], lock: threading.Lock) -> type[http.server.BaseHTTPRequestHandler]:
    class _Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def do_POST(self) -> None:
            if urllib.parse.urlparse(self.path).path != "/mcp":
                self.send_response(404)
                return self.end_headers()
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 0 or length > _MAX_BODY_BYTES:
                    raise ValueError("Invalid Content-Length")
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("JSON-RPC body must be an object")
            except (ValueError, UnicodeDecodeError):
                self.send_response(400)
                return self.end_headers()
            resp, sid = _dispatch_rpc(cfg, payload, self.headers.get("X-MCP-Session-Id", ""), lock)
            encoded = json.dumps(resp, ensure_ascii=False).encode("utf-8")
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                if sid:
                    self.send_header("X-MCP-Session-Id", sid)
                self.end_headers()
                self.wfile.write(encoded)
            except OSError:
                pass

    return _Handler


def _read_startup_line(stream: Any, out: queue.Queue[str]) -> None:
    try:
        out.put(stream.readline())
    except (OSError, ValueError):
        out.put("")


def start_mock_server_process(server_id: str, engine: str, fixture_root: Path, *, mode: str = "healthy", peer_fixture_root: Path | None = None, required_tools: dict[str, list[str]] | None = None, protocol_version: str = "2025-11-25", timeout: float = 5.0) -> tuple[subprocess.Popen[str], str]:
    if engine not in SUPPORTED_ENGINES or mode not in SUPPORTED_MODES:
        raise ValueError(f"Unsupported engine or mode: {engine}/{mode}")
    cmd = [sys.executable, "-IB", str(Path(__file__).resolve()), "--serve", "--server-id", server_id, "--engine", engine, "--fixture-root", str(Path(fixture_root).resolve()), "--mode", mode, "--protocol-version", protocol_version]
    if peer_fixture_root is not None:
        cmd.extend(["--peer-fixture-root", str(Path(peer_fixture_root).resolve())])
    if required_tools is not None:
        cmd.extend(["--required-tools", json.dumps(required_tools)])
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    lines: queue.Queue[str] = queue.Queue(maxsize=1)
    reader = threading.Thread(target=_read_startup_line, args=(proc.stdout, lines), daemon=True)
    reader.start()
    try:
        line = lines.get(timeout=timeout).strip()
    except queue.Empty:
        stop_mock_server_process(proc)
        reader.join(timeout=0.5)
        raise TimeoutError(f"Mock server {server_id} did not report startup URL within {timeout}s") from None
    if not line:
        err = proc.stderr.read() if proc.stderr is not None else ""
        stop_mock_server_process(proc)
        reader.join(timeout=0.5)
        raise RuntimeError(f"Mock server {server_id} exited before startup: {err.strip()}")
    url = str(json.loads(line)["url"])
    _validate_loopback_url(url)
    return proc, url


def stop_mock_server_process(proc: subprocess.Popen[str], *, timeout: float = 3.0) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=timeout)
    for stream in (proc.stdin, proc.stdout, proc.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass


def _serve_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    for flag in ("--server-id", "--fixture-root"):
        parser.add_argument(flag, required=True)
    parser.add_argument("--serve", action="store_true", required=True)
    parser.add_argument("--engine", choices=SUPPORTED_ENGINES, required=True)
    parser.add_argument("--mode", choices=sorted(SUPPORTED_MODES), default="healthy")
    parser.add_argument("--peer-fixture-root")
    parser.add_argument("--required-tools")
    parser.add_argument("--protocol-version", default="2025-11-25")
    args = parser.parse_args(argv)
    cfg: dict[str, Any] = {"server_id": args.server_id, "engine": args.engine, "fixture_root": Path(args.fixture_root).resolve(), "mode": args.mode, "peer_fixture_root": Path(args.peer_fixture_root).resolve() if args.peer_fixture_root else None, "required_tools": json.loads(args.required_tools) if args.required_tools else DEFAULT_REQUIRED_TOOLS, "protocol_version": args.protocol_version}
    server = _LoopbackServer(("127.0.0.1", 0), _make_handler(cfg, threading.Lock()))
    sys.stdout.write(json.dumps({"url": f"http://127.0.0.1:{server.server_address[1]}/mcp", "pid": os.getpid()}) + "\n")
    sys.stdout.flush()
    try:
        server.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(_serve_main(sys.argv[1:]))
