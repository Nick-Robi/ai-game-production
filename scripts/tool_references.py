import json
from pathlib import Path, PureWindowsPath
import re
from typing import Any


_SETTINGS = ".gemini/settings.json"
_REGISTRY = "studio/mcp_registry.json"
_NPM_NAME = re.compile(r"(?:@[A-Za-z0-9_-][A-Za-z0-9_.-]*/)?[A-Za-z0-9][A-Za-z0-9_.-]*")
_NUMBER = r"(?:0|[1-9][0-9]*)"
_PRE = rf"(?:{_NUMBER}|[0-9]*[a-zA-Z-][0-9A-Za-z-]*)"
_NPM_VERSION = re.compile(
    rf"{_NUMBER}\.{_NUMBER}\.{_NUMBER}(?:-{_PRE}(?:\.{_PRE})*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
_PYTHON_VERSION = re.compile(
    r"(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?(?:\.post[0-9]+)?(?:\.dev[0-9]+)?(?:\+[a-z0-9]+(?:\.[a-z0-9]+)*)?",
    re.IGNORECASE,
)
_VALUE_FLAGS = {
    "npx": {"--registry", "--cache", "--userconfig", "-c", "--call"},
    "uvx": {"--with", "--python", "--index-url", "--extra-index-url", "--find-links", "-w", "-p"},
}


def _executable(command: str) -> str:
    return re.sub(r"\.(?:exe|cmd|bat|sh)$", "", PureWindowsPath(command).name.lower())


def _runner(command: str, args: list[str]) -> tuple[str, list[str]]:
    runner = _executable(command)
    if runner == "cmd":
        while args and args[0].lower() in ("/d", "/s"):
            args = args[1:]
        if len(args) < 2 or args[0].lower() != "/c" or _executable(args[1]) not in _VALUE_FLAGS:
            raise ValueError("Expected separate cmd /c and package runner arguments")
        if any(re.search(r"[&|<>\r\n]", arg) for arg in args[1:]):
            raise ValueError("Expected a single Windows package command")
        runner, args = _executable(args[1]), args[2:]
    return (runner if runner in _VALUE_FLAGS else command), args


def _package_spec(runner: str, args: list[str]) -> str:
    options = ("-p", "--package") if runner == "npx" else ("--from",)
    package = None
    tokens = iter(args)
    for token in tokens:
        key, sep, value = token.partition("=")
        if key in options:
            if package is not None:
                raise ValueError(f"Ambiguous {runner} package options")
            package = value if sep else next(tokens, "")
        elif token in _VALUE_FLAGS[runner]:
            next(tokens, None)
        elif not token.startswith("-"):
            return token if package is None else package
    return package or ""


def _package(source: str, name: str, version: str | None, exact: bool) -> dict[str, Any]:
    return {"source": source, "package": name, "pinned_version": version, "floating": not exact}


def _parse_package(runner: str, args: list[str]) -> dict[str, Any]:
    if runner not in _VALUE_FLAGS:
        if _executable(runner) in ("python", "python3"):
            for token in args:
                if not token.startswith("-"):
                    script_path = token.replace("\\", "/").removeprefix("./")
                    if script_path.startswith("scripts/") and script_path.endswith(".py") and ".." not in script_path.split("/"):
                        return _package("local_script", script_path, None, True)
                    break
        return _package("custom", runner, None, True)
    spec = _package_spec(runner, args)
    if not spec or spec.startswith("-") or spec.strip() != spec:
        raise ValueError(f"Missing or invalid {runner} package specification")
    if runner == "npx":
        name, separator, version = spec.rpartition("@")
        if not name or not separator:
            name, version = spec, ""
        if not _NPM_NAME.fullmatch(name):
            raise ValueError("Invalid npm package name")
        return _package("npm", name, version or None, bool(_NPM_VERSION.fullmatch(version)))
    local_path = spec.replace("\\", "/").removeprefix("./")
    if local_path.startswith("tools/") and ".." not in local_path.split("/"):
        return _package("local_submodule", local_path, "submodule_sha", True)
    if spec.startswith(("git+", "http://", "https://")):
        return _package("custom", spec, None, False)
    match = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9_.-]*)(?:\[[A-Za-z0-9_.,-]+\])?\s*(.*)", spec)
    if not match:
        raise ValueError("Invalid Python package name")
    name, constraint = match.groups()
    if constraint.startswith("==") and not constraint.startswith("==="):
        version = constraint[2:].strip()
        return _package("pypi", name, version or None, bool(_PYTHON_VERSION.fullmatch(version)))
    return _package("pypi", name, constraint or None, False)


def parse_mcp_server_package(command: str, args: list[str]) -> dict[str, Any]:
    return _parse_package(*_runner(command, args))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def _read_object(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
    if not isinstance(raw, dict):
        raise ValueError("Expected a JSON object")
    return raw


def _registry(root: Path) -> dict[str, dict[str, Any]] | None:
    path = root / _REGISTRY
    if not path.is_file():
        return None
    rows = _read_object(path).get("servers")
    if not isinstance(rows, list):
        raise ValueError("Expected a servers array")
    result = {}
    for row in rows:
        name = row.get("id") if isinstance(row, dict) else None
        if not isinstance(name, str) or not name or name in result:
            raise ValueError("Invalid or duplicate MCP registry id")
        result[name] = row
    return result


def _read_launches(path: Path, plugin: bool) -> tuple[dict[str, Any], bool]:
    servers = _read_object(path).get("mcpServers", None if plugin else {})
    if not isinstance(servers, dict):
        raise ValueError("Expected an mcpServers object")
    metadata = path.with_name("plugin.json")
    disabled = _read_object(metadata).get("disabled", False) if plugin and metadata.is_file() else False
    if not isinstance(disabled, bool):
        raise ValueError("Expected a boolean disabled flag")
    return servers, disabled


def _launch(config: Any, source: str, disabled: bool) -> tuple[dict[str, Any], tuple]:
    if not isinstance(config, dict):
        raise ValueError("Expected a server configuration object")
    commands = [config[k] for k in ("command", "url", "httpUrl") if k in config]
    args = config.get("args", [])
    if len(commands) != 1 or not isinstance(commands[0], str) or not commands[0].strip():
        raise ValueError("Expected one nonempty command or endpoint")
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        raise ValueError("Expected an array of string arguments")
    command = commands[0].strip()
    runner, tokens = _runner(command, args)
    launch = {
        "config_source": source, "command": command, "opt_in_disabled": disabled,
        **_parse_package(runner, tokens),
    }
    return launch, (runner, tokens, config.get("env", {}))


def _registry_error(launch: dict[str, Any], record: dict[str, Any]) -> str | None:
    if not record:
        return f"Missing server in {_REGISTRY}"
    if str(record.get("status")).startswith("HOLD") and (not launch["opt_in_disabled"] or record.get("production_enabled") is not False):
        return "Held servers must stay disabled"
    source = launch["source"]
    if source in ("npm", "pypi", "local_submodule"):
        if record.get("package") != launch["package"]:
            return f"Package differs from {_REGISTRY}"
        if source != "local_submodule":
            pin = record.get("pinned_version")
            if pin == "unpinned" or re.fullmatch("[0-9a-fA-F]{40}", str(pin)):
                if not launch["floating"]:
                    return f"Record the package version in {_REGISTRY} separately from any Git commit"
            elif launch["floating"] or launch["pinned_version"] != pin:
                return f"Expected the exact package version in {_REGISTRY}"
    elif record.get("transport") == "stdio":
        package = str(record.get("package") or "")
        executable = package.rsplit("/", 1)[-1]
        if source == "local_script":
            if launch["package"] != package:
                return f"Script differs from {_REGISTRY}"
        elif _executable(launch["command"]) != executable.lower():
            return f"Expected the registered executable or a pinned package runner for {_REGISTRY}"
    elif record.get("transport") in ("http_remote", "http_loopback") and record.get("endpoint") != launch["command"]:
        return f"Endpoint differs from {_REGISTRY}"
    return None


def _error(target: str, status: str, summary: str) -> dict[str, str]:
    return {
        "severity": "P0", "surface": "mcp", "target": target, "status": status, "summary": summary,
        "recommended_action": "Align launch configuration and registry with the reviewed package and access policy",
    }


def audit_mcp_launches(root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    findings = []
    servers: dict[str, dict[str, Any]] = {}
    signatures = {}
    try:
        registry = _registry(root)
    except (OSError, ValueError) as exc:
        findings.append(_error(_REGISTRY, "invalid_registry", str(exc)))
        registry = None
    for path in (root / _SETTINGS, *sorted((root / ".agents/plugins").glob("*/mcp_config.json"))):
        if not path.is_file():
            continue
        source = path.relative_to(root).as_posix()
        try:
            entries, disabled = _read_launches(path, source != _SETTINGS)
        except (OSError, ValueError) as exc:
            findings.append(_error(source, "invalid_json", str(exc)))
            continue
        for name, config in sorted(entries.items()):
            target = f"{source}:{name}"
            try:
                launch, signature = _launch(config, source, disabled)
            except ValueError as exc:
                findings.append(_error(target, "invalid_mcp_launch", str(exc)))
                continue
            record = registry.get(name, {}) if registry is not None else {}
            if name not in servers:
                signatures[name] = signature
                servers[name] = {
                    **launch, "server": name, "launches": [], "registry_status": record.get("status"),
                    "production_enabled": record.get("production_enabled"), "latest_version": None,
                    "status": "floating_version" if launch["floating"] else "local_ok",
                }
            server = servers[name]
            server["launches"].append(launch)
            if signature != signatures[name]:
                findings.append(_error(target, "launch_drift", f"Launch differs from {server['config_source']}:{name}"))
                server["status"] = "launch_drift"
            elif registry is not None and (problem := _registry_error(launch, record)):
                findings.append(_error(target, "registry_drift", problem))
                server["status"] = "registry_drift"
    return [servers[name] for name in sorted(servers)], findings
