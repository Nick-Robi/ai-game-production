from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
VERSION_RE = re.compile(r"(?:^|[^0-9])(\d+)\.(\d+)(?:\.(\d+))?")
PLUGIN_TOKEN_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z]|[^A-Za-z]|$)|[A-Z]?[a-z]+|[0-9]+")


def _extract_bind_host(raw_val: str) -> str | None:
    cleaned = re.sub(r"\s*//.*$", "", raw_val).strip()
    if not cleaned:
        return None
    if cleaned[0] in "\"'" or cleaned[-1] in "\"'":
        if len(cleaned) < 2 or cleaned[0] != cleaned[-1]:
            return None
        cleaned = cleaned[1:-1].strip()
    if not cleaned:
        return None
    if cleaned.startswith("["):
        end = cleaned.find("]")
        if end < 0:
            return None
        host = cleaned[1:end].strip().lower()
        rest = cleaned[end + 1 :].strip()
        if rest and not re.fullmatch(r":\d{1,5}", rest):
            return None
        return host or None
    if cleaned.count(":") == 1:
        host_part, port_part = cleaned.split(":", 1)
        if not port_part.isdigit():
            return None
        return host_part.strip().lower() or None
    return cleaned.lower()


def _is_acp_plugin(name: str) -> bool:
    compact = re.sub(r"[^a-z0-9]+", "", name.lower())
    if "agentclientprotocol" in compact or "externalagent" in compact:
        return True
    tokens = {tok.lower() for tok in PLUGIN_TOKEN_RE.findall(name)}
    return "acp" in tokens

SUPPORTED_MINOR_VERSIONS: dict[tuple[int, int], dict[str, Any]] = {
    (5, 8): {
        "profile_id": "ue58_lts",
        "release_label": "Unreal Engine 5.8",
        "native_mcp": True,
        "acp_external_agents": False,
        "unreal_insights_mcp": False,
        "mcp_resources": False,
        "world_partition_mcp": False,
        "modular_test_framework": False,
        "preferred_mcp_server": "unreal_official",
        "reference_doc": ".agents/skills/engine-harness-engineer/references/ue58-live-workflow.md",
        "commandlet_caveat": "Headless commandlets initialize a subset of Editor subsystems compared to live Editor GUI sessions.",
    },
    (5, 9): {
        "profile_id": "ue59_acp_mcp",
        "release_label": "Unreal Engine 5.9 (released 2026-12-10)",
        "native_mcp": True,
        "acp_external_agents": True,
        "unreal_insights_mcp": True,
        "mcp_resources": True,
        "world_partition_mcp": True,
        "modular_test_framework": True,
        "preferred_mcp_server": "unreal_official",
        "reference_doc": ".agents/skills/engine-harness-engineer/references/ue59-acp-mcp-workflow.md",
        "commandlet_caveat": "UE 5.9 commandlets have different startup behavior than full Editor sessions; verify both paths separately and keep ACP external agents opt-in.",
    },
}


def detect_unreal_version(engine_association: str | None) -> dict[str, Any]:
    raw = (engine_association or "").strip()
    if not raw:
        return {
            "raw_association": raw,
            "parsed_version": None,
            "major": None,
            "minor": None,
            "status": "HOLD",
            "supported": False,
            "reason": "Missing EngineAssociation; explicit HOLD until Unreal Engine 5.8 or 5.9 is verified.",
        }
    if raw.startswith("{") and raw.endswith("}"):
        return {
            "raw_association": raw,
            "parsed_version": None,
            "major": None,
            "minor": None,
            "status": "HOLD",
            "supported": False,
            "reason": f"Custom source-build GUID association '{raw}' cannot prove UE 5.8/5.9 compatibility; explicit HOLD pending engine version verification.",
        }
    m = VERSION_RE.search(raw)
    if not m:
        return {
            "raw_association": raw,
            "parsed_version": None,
            "major": None,
            "minor": None,
            "status": "HOLD",
            "supported": False,
            "reason": f"Unrecognized EngineAssociation '{raw}'; explicit HOLD until Unreal Engine 5.8 or 5.9 is confirmed.",
        }
    major, minor = int(m.group(1)), int(m.group(2))
    patch = int(m.group(3)) if m.group(3) is not None else None
    parsed = f"{major}.{minor}" + (f".{patch}" if patch is not None else "")
    if (major, minor) in SUPPORTED_MINOR_VERSIONS:
        return {
            "raw_association": raw,
            "parsed_version": parsed,
            "major": major,
            "minor": minor,
            "status": "SUPPORTED",
            "supported": True,
            "reason": f"Supported {SUPPORTED_MINOR_VERSIONS[(major, minor)]['release_label']} detected.",
        }
    if (major, minor) > (5, 9):
        return {
            "raw_association": raw,
            "parsed_version": parsed,
            "major": major,
            "minor": minor,
            "status": "HOLD",
            "supported": False,
            "reason": f"Unreal Engine {parsed} is newer than audited 5.8/5.9 profiles; explicit HOLD pending MCP/ACP capability verification.",
        }
    return {
        "raw_association": raw,
        "parsed_version": parsed,
        "major": major,
        "minor": minor,
        "status": "HOLD",
        "supported": False,
        "reason": f"Unreal Engine {parsed} is below studio minimum 5.8 (lacks official native MCP/ACP); explicit HOLD.",
    }


def select_unreal_profile(engine_association: str | None) -> dict[str, Any]:
    ver = detect_unreal_version(engine_association)
    if not ver["supported"]:
        return {
            "status": "HOLD",
            "supported": False,
            "version": ver,
            "profile_id": "unsupported_hold",
            "native_mcp": False,
            "acp_external_agents": False,
            "unreal_insights_mcp": False,
            "mcp_resources": False,
            "world_partition_mcp": False,
            "loopback_only_required": True,
            "reason": ver["reason"],
        }
    key = (int(ver["major"]), int(ver["minor"]))
    cap = dict(SUPPORTED_MINOR_VERSIONS[key])
    return {
        "status": "SUPPORTED",
        "supported": True,
        "version": ver,
        "loopback_only_required": True,
        **cap,
    }


def audit_unreal_version_and_acp(
    project_dir: Path,
    enabled_plugins: set[str],
    module_names: list[str],
    de_text: str | None,
    engine_association: str = "",
) -> tuple[list[str], list[str], dict[str, Any]]:
    errors: list[str] = []
    warnings: list[str] = []

    has_uproject = any(project_dir.glob("*.uproject")) if project_dir.is_dir() else False
    profile = select_unreal_profile(engine_association) if (engine_association or has_uproject) else None
    mcp_enabled = "ModelContextProtocol" in enabled_plugins
    mcp_toolsets = sorted(n for n in enabled_plugins if n != "ModelContextProtocol" and "toolset" in n.lower())
    insights_mcp_enabled = any("insights" in n.lower() and "mcp" in n.lower() for n in enabled_plugins)
    acp_plugins = sorted(n for n in enabled_plugins if _is_acp_plugin(n))
    if profile is not None and not profile["supported"]:
        if mcp_enabled or acp_plugins:
            errors.append(f"HOLD: {profile['reason']}")
        else:
            warnings.append(f"HOLD: {profile['reason']}")

    if mcp_enabled:
        if not mcp_toolsets:
            errors.append("ModelContextProtocol is enabled with zero toolset plugins; enable EditorToolset plus scoped domain toolsets (or AllToolsets).")
        elif "AllToolsets" in mcp_toolsets and "EditorToolset" not in mcp_toolsets:
            warnings.append("AllToolsets enabled without EditorToolset; prefer 3-plugin scoped config (ModelContextProtocol + EditorToolset + domain toolsets) or lazy Tool Search to avoid ~250k schema bloat.")
        if de_text is not None:
            for m in re.finditer(r"^\s*DefaultBindAddress\s*=\s*([^\r\n;#]+)", de_text, re.MULTILINE):
                raw_val = m.group(1).strip()
                bind_host = _extract_bind_host(raw_val)
                if bind_host not in LOOPBACK_HOSTS:
                    errors.append(f"Config/DefaultEngine.ini sets DefaultBindAddress={raw_val} while ModelContextProtocol is enabled; keep UE 5.8/5.9 MCP loopback-only (127.0.0.1).")

    if de_text is not None and re.search(r"^\s*bAllowRemoteExternalAgents\s*=\s*(?:True|1)\b", de_text, re.MULTILINE | re.I):
        errors.append("Config/DefaultEngine.ini enables bAllowRemoteExternalAgents=True; keep UE 5.9 ACP external agents opt-in and local loopback-only.")

    if acp_plugins and profile is not None and not profile.get("acp_external_agents", False):
        errors.append(f"ACP external agent plugin(s) {acp_plugins} require UE 5.9+, got '{engine_association}'.")

    mcp_json = project_dir / ".mcp.json"
    if mcp_json.is_file():
        try:
            mcp_doc = json.loads(mcp_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f".mcp.json: invalid JSON ({exc})")
            mcp_doc = None
        if isinstance(mcp_doc, dict) and isinstance(mcp_doc.get("mcpServers"), dict):
            for srv_name, srv_cfg in mcp_doc["mcpServers"].items():
                if not isinstance(srv_cfg, dict) or "unreal" not in str(srv_name).lower():
                    continue
                raw_url = str(srv_cfg.get("url") or srv_cfg.get("serverUrl") or "").strip()
                if not raw_url:
                    continue
                try:
                    endpoint = urlsplit(raw_url)
                    host = (endpoint.hostname or "").lower()
                    port = endpoint.port
                except ValueError as exc:
                    errors.append(f".mcp.json: server '{srv_name}' has an invalid URL ({exc}).")
                    continue
                if host not in LOOPBACK_HOSTS or port == 0:
                    errors.append(f".mcp.json: server '{srv_name}' must target loopback (127.0.0.1/localhost), got '{raw_url}'.")

    enhanced_input_enabled = "EnhancedInput" in enabled_plugins
    if enhanced_input_enabled:
        if not (project_dir / "Config/DefaultInput.ini").is_file():
            warnings.append("EnhancedInput is enabled without Config/DefaultInput.ini; verify DefaultPlayerInputClass/EnhancedPlayerInput config (Puget controls-break guard).")
        for mod_name in module_names:
            build_cs = project_dir / "Source" / mod_name / f"{mod_name}.Build.cs"
            if build_cs.is_file() and '"EnhancedInput"' not in build_cs.read_text(encoding="utf-8"):
                warnings.append(f'{build_cs.name} omits "EnhancedInput" dependency; keep core input bindings in C++ + validated InputMappingContexts (Puget controls-break guard).')

    summary: dict[str, Any] = {
        "mcp_enabled": mcp_enabled,
        "mcp_toolsets_enabled": mcp_toolsets,
        "enhanced_input_enabled": enhanced_input_enabled,
        "ue_version_status": profile["status"] if profile else "UNSPECIFIED",
        "ue_profile_id": profile["profile_id"] if profile else "ue58_lts",
        "acp_supported": bool(profile.get("acp_external_agents", False)) if profile else False,
        "insights_mcp_enabled": insights_mcp_enabled,
    }
    return errors, warnings, summary
