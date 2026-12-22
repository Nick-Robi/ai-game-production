#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, os, re, sys, unicodedata
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Iterable

SCHEMA_VERSION = "1.0.0"
MAX_INPUT_BYTES = 16 * 1024 * 1024
DEFAULT_TERRITORIES = "US,EU,UK,KR,JP"
TRANSITIVE_STAGES: tuple[str, ...] = (
    "preprocessing", "encoder", "backbone_weights", "differentiable_renderer",
    "texturing_bake", "retopo", "rigging", "export",
)

_NV_NC = "NVIDIA Source Code License §3.3 non-commercial"
_BRIA_NC2 = "BRIA RMBG 2.0 Non-Commercial Open-Weights License"
_BRIA_NC14 = "BRIA RMBG 1.4 Non-Commercial Open-Weights License"
_EU_UK_KR: frozenset[str] = frozenset({"EU", "UK", "KR"})
_DINOV3_CLAUSE = "Meta DINOv3 §1(b)(v)"
_DINOV3_DOMAINS: frozenset[str] = frozenset({"firearm", "firearms", "weapon", "weapons", "weaponry", "gun", "guns", "rifle", "rifles", "military", "defense", "defence", "warfare"})
_DINOV3_REASON = "Meta DINOv3 §1(b)(v) prohibits firearms, weapons, military, and defense asset domains"

_NC_SPECS: tuple[tuple[str, str, str], ...] = (
    ("nvdiffrast", _NV_NC, "Non-commercial differentiable rasterizer; use MIT pixal3d-cpp or Blender bake"),
    ("nvdiffrec", _NV_NC, "Non-commercial inverse-rendering stack; use MIT/Apache-2.0 bake pipeline"),
    ("briaai/rmbg-2.0", _BRIA_NC2, "Non-commercial background removal weights; use MIT BiRefNet or paid Bria API"),
    ("bria rmbg 2.0", _BRIA_NC2, "Non-commercial background removal weights; use MIT BiRefNet or paid Bria API"),
    ("rmbg-2.0", _BRIA_NC2, "Non-commercial background removal weights; use MIT BiRefNet or paid Bria API"),
    ("briaai/rmbg-1.4", _BRIA_NC14, "Non-commercial weights with .pth/.bin pickles; use MIT BiRefNet"),
    ("rmbg-1.4", _BRIA_NC14, "Non-commercial weights with .pth/.bin pickles; use MIT BiRefNet"),
    ("bria-rmbg", "BRIA RMBG Non-Commercial Open-Weights License", "Non-commercial BRIA RMBG weights; use MIT BiRefNet or paid Bria API"),
    ("partfield", _NV_NC, "Non-commercial part-feature extractor; use Blender SLIM UV or MIT xatlas"),
    ("partuv", f"{_NV_NC} (embeds PartField)", "Embeds non-commercial PartField; use Blender SLIM UV or MIT xatlas"),
    ("partpacker", "NVIDIA Non-Commercial License", "Non-commercial weights with unsafe .pt pickles; use MIT HoloPart"),
    ("edgerunner", "NVIDIA Source Code License non-commercial", "Non-commercial mesh generator; use Blender QRemeshify or QuadriFlow"),
    ("kimodo-smplx", "NVIDIA Kimodo SMPL-X Non-Commercial Research License", "Non-commercial SMPL-X weights; use kimodo-soma"),
    ("chord", "Ubisoft Machine Learning License (Research-Only)", "Research-only material generator; use MIT Material Maker CLI"),
)
BLOCKED_NC_COMPONENTS: dict[str, dict[str, str]] = {k: {"clause": c, "reason": r} for k, c, r in _NC_SPECS}

BLOCKED_UNSAFE_WEIGHT_EXTS: tuple[str, ...] = (".pkl", ".pickle", ".pt", ".pth", ".ckpt")
AMBIGUOUS_BINARY_WEIGHT_EXTS: tuple[str, ...] = (".bin",)
ALLOWED_SAFE_ARTIFACT_EXTS: tuple[str, ...] = (
    ".safetensors", ".gguf", ".onnx", ".glb", ".gltf", ".vrm", ".fbx", ".obj",
    ".usd", ".usda", ".usdc", ".usdz", ".png", ".jpg", ".jpeg", ".exr", ".hdr", ".json", ".wasm", ".ply",
)

TERRITORY_GUARDED_MODELS: dict[str, dict[str, Any]] = {
    k: {"blocked_territories": _EU_UK_KR, "clause": f"Tencent {lbl} Community License (excludes EU, UK, KR; 1M MAU cap)"}
    for k, lbl in (
        ("hunyuan3d-2.0", "Hunyuan3D 2.0"), ("hunyuan3d-2.1", "Hunyuan3D 2.1"),
        ("hunyuan3d-2mv", "Hunyuan3D 2.0/2mv"), ("hunyuan3d-2mini", "Hunyuan3D 2mini"),
        ("hunyuan3d-2", "Hunyuan3D 2"), ("hy-motion-1.0", "HY-Motion 1.0"),
        ("hy-motion 1.0", "HY-Motion 1.0"), ("hy-motion", "HY-Motion 1.0"),
    )
}

RESTRICTED_AUP_COMPONENTS: dict[str, dict[str, Any]] = {
    "dinov3": {"clause": _DINOV3_CLAUSE, "blocked_domains": _DINOV3_DOMAINS, "reason": _DINOV3_REASON},
    **{k: {"clause": _DINOV3_CLAUSE, "blocked_domains": _DINOV3_DOMAINS, "reason": f"Embeds Meta DINOv3; {_DINOV3_REASON}"} for k in ("pixal3d-cpp", "pixal3d", "trellis.2")},
}

ALLOWED_LICENSES: frozenset[str] = frozenset({
    "cc0-1.0", "pdm-1.0", "us-gov-pd", "17-usc-105", "mit", "isc", "bsd-2-clause", "bsd-3-clause",
    "apache-2.0", "zlib", "oga-by-3.0", "ofl-1.1-no-rfn", "cc-by-3.0", "cc-by-4.0", "ofl-1.1-rfn",
    "licenseref-studio-original", "licenseref-studio-ai-generated", "licenseref-sonniss-gdc-royaltyfree",
    "licenseref-fab-standard", "licenseref-vn3-commercial", "licenseref-ucl-2.0", "licenseref-ucl-3.0",
    "licenseref-vroid-studio-preset", "licenseref-vrm-1.0-commercial", "licenseref-vrm-0.x-commercial",
    "nvidia-open-model-license", "mit-with-meta-dinov3-aup", "mit-and-apache-2.0-cleanroom",
    "commercial-api-google-ultra", "commercial-api-tencent-cloud-tokenhub", "commercial-api-clean-indemnified",
    "bsd-3-clause-tool-unrestricted-output", "apache-2.0-extension-in-gpl-bpy",
})
HOLD_LICENSES: frozenset[str] = frozenset({"commercial-api-onhold-m0"})
TOOL_ONLY_LICENSES: frozenset[str] = frozenset({"gpl-tool-unrestricted-output", "lgpl-2.1-tool-unrestricted-output", "gpl-3.0-tool-cc0-1.0-output"})
EU_MEMBER_CODES: frozenset[str] = frozenset({
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU",
    "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
})
UNKNOWN_LICENSE_TOKENS: frozenset[str] = frozenset({"", "unknown", "tbd", "none", "null", "n/a", "na", "unlicensed", "unspecified", "custom", "see-repo", "proprietary"})
STATUS_RANK: dict[str, int] = {"PASS": 0, "FLAG": 1, "HOLD": 2, "FAIL": 3}
BLOCKED_LICENSE_RE = re.compile(
    r"(?:^|[^a-z0-9])(?:cc[\s_-]*by[\s_-]*(?:nc|nd|sa)|agpl|lgpl|gpl|non[\s_-]*commercial|research[\s_-]*only|"
    r"cc[\s_-]*sampling[\s_-]*plus|all[\s_-]*rights[\s_-]*reserved|hoyoverse|flux[\s_-]*non[\s_-]*commercial|"
    r"qwen[\s_-]*research|ubisoft[\s_-]*m(?:achine[\s_-]*learning|l)|nvidia[\s_-]*source[\s_-]*code[\s_-]*license|"
    r"§?\s*3\.3|nc[\s_-]*only)(?:$|[^a-z0-9])", re.I,
)
_BIN_WEIGHT_RE = re.compile(r"(?:pytorch|model|weight|ckpt|checkpoint|adapter|lora|vae|unet|clip|encoder|decoder|rmbg|dino|torch)", re.I)
_NC_PATTERNS = tuple((k, re.compile(p, re.I)) for k, p in (
    ("nvdiffrast", r"nv[\s_\-./]*diff[\s_\-./]*rast"), ("nvdiffrec", r"nv[\s_\-./]*diff[\s_\-./]*rec"),
    ("briaai/rmbg-2.0", r"(?:bria(?:ai)?[\s_\-./]*)?rmbg[\s_\-./]*v?2(?:[\._\-/]?0)?(?:$|[^0-9])"), ("briaai/rmbg-1.4", r"(?:bria(?:ai)?[\s_\-./]*)?rmbg[\s_\-./]*v?1(?:[\._\-/]4)(?:$|[^0-9])"),
    ("bria-rmbg", r"bria(?:ai)?[\s_\-./]*rmbg"), ("partfield", r"part[\s_\-./]*field"), ("partuv", r"part[\s_\-./]*uv"),
    ("partpacker", r"part[\s_\-./]*packer"), ("edgerunner", r"edge[\s_\-./]*runner"), ("kimodo-smplx", r"kimodo[\s_\-./]*smplx?"),
    ("chord", r"(?:^|[^a-z0-9])(?:ubisoft[\s_\-./]*laforge[\s_\-./]*)?chord(?:$|[^a-z0-9])"),
))
_TERRITORY_PATTERNS = tuple((k, re.compile(p, re.I)) for k, p in (
    ("hunyuan3d-2.0", r"hunyuan[\s_\-./]*3d[\s_\-./]*v?2[\._\-/]*0(?![0-9])"), ("hunyuan3d-2.1", r"hunyuan[\s_\-./]*3d[\s_\-./]*v?2[\._\-/]*1(?![0-9])"),
    ("hunyuan3d-2mv", r"hunyuan[\s_\-./]*3d[\s_\-./]*v?2[\._\-/]*mv(?:$|[^a-z0-9])"), ("hunyuan3d-2mini", r"hunyuan[\s_\-./]*3d[\s_\-./]*v?2[\._\-/]*mini(?:$|[^a-z0-9])"),
    ("hunyuan3d-2", r"hunyuan[\s_\-./]*3d[\s_\-./]*v?2(?![0-9\._\-/]*[3-9])(?![0-9])"), ("hy-motion-1.0", r"hy[\s_\-./]*motion(?:[\s_\-./]*v?1(?:[\._\-/]*0)?)?(?:$|[^a-z0-9])"),
))
_AUP_PATTERNS = tuple((k, re.compile(p, re.I)) for k, p in (
    ("dinov3", r"dino[\s_\-./]*v?3(?:$|[^0-9])"), ("pixal3d-cpp", r"pixal[\s_\-./]*3d[\s_\-./]*cpp"),
    ("pixal3d", r"pixal[\s_\-./]*3d(?:$|[^a-z0-9])"), ("trellis.2", r"trellis[\s_\-./]*2(?:$|[^0-9])"),
))
_LICENSE_ALIASES: dict[str, str] = {
    "cc0": "cc0-1.0", "cc0 1.0": "cc0-1.0", "cc0 1.0 universal": "cc0-1.0", "public domain": "cc0-1.0",
    "cc by 4.0": "cc-by-4.0", "cc by 3.0": "cc-by-3.0", "apache 2.0": "apache-2.0", "apache2": "apache-2.0",
    "apache": "apache-2.0", "bsd 3": "bsd-3-clause", "bsd 2": "bsd-2-clause", "nvidia open model": "nvidia-open-model-license",
}
_TERRITORY_ALIASES: dict[str, str] = {
    "GB": "UK", "UNITED KINGDOM": "UK", "EEA": "EU", "EUROPEAN UNION": "EU",
    "KOR": "KR", "SOUTH KOREA": "KR", "WORLDWIDE": "WORLDWIDE", "GLOBAL": "WORLDWIDE", "*": "WORLDWIDE",
}

def _escalate(current: str, candidate: str) -> str:
    return candidate if STATUS_RANK[candidate] > STATUS_RANK[current] else current

def _normalize_id(raw: str) -> str:
    return re.sub(r"[\s_/\\:.\-\[\]()]+", "-", raw.strip().lower()).strip("-")

def _normalize_license(raw: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(raw or "").strip()).lower()
    return _LICENSE_ALIASES.get(cleaned, cleaned.replace(" ", "-"))

def _normalize_territories(territories: Iterable[str] | str | None) -> tuple[str, ...]:
    if territories is None:
        return ()
    items = territories.split(",") if isinstance(territories, str) else list(territories)
    out: list[str] = []
    for raw in items:
        code = _TERRITORY_ALIASES.get(re.sub(r"[\s_\-]+", " ", str(raw).strip().upper()), re.sub(r"[\s_\-]+", " ", str(raw).strip().upper()))
        if code and code not in out:
            out.append(code)
    return tuple(out)

def _match_blocked_territories(target: tuple[str, ...], blocked: frozenset[str]) -> list[str]:
    if "WORLDWIDE" in target:
        return sorted(blocked)
    hits = {code for code in target if code in blocked}
    if "EU" in blocked and any(code in EU_MEMBER_CODES for code in target):
        hits.add("EU")
    return sorted(hits)

def _strip_cf(raw: str) -> str:
    return "".join(ch for ch in raw if unicodedata.category(ch) != "Cf")

def _check_artifact_path(raw_path: str, stage: str, commercial_ship: bool) -> tuple[str, list[str], list[str], list[str]]:
    if not raw_path:
        return "PASS", [], [], []
    if "\x00" in raw_path:
        return "FAIL", [f"invalid_null_byte_in_artifact:{raw_path!r}"], [], ["studio/SECURITY.md path hygiene"]
    if PurePosixPath(raw_path).is_absolute() or PureWindowsPath(raw_path).is_absolute():
        return "FAIL", [f"absolute_artifact_path_forbidden:{raw_path}"], [], ["studio/SECURITY.md path hygiene"]
    if ".." in PurePosixPath(raw_path).parts or ".." in PureWindowsPath(raw_path).parts:
        return "FAIL", [f"path_traversal_detected:{raw_path}"], [], ["studio/SECURITY.md path hygiene"]
    status, reasons, flags, clauses = "PASS", [], [], []
    try:
        p = Path(raw_path)
        if any(cand.is_symlink() for cand in (p, *p.parents)):
            status = _escalate(status, "FAIL")
            reasons.append(f"symlink_artifact_forbidden:{raw_path}")
            clauses.append("studio/SECURITY.md symlink ban")
    except OSError as exc:
        status = _escalate(status, "HOLD")
        reasons.append(f"artifact_stat_error:{raw_path}:{exc}")
    suffix = Path(raw_path.strip()).suffix.lower()
    if suffix in BLOCKED_UNSAFE_WEIGHT_EXTS:
        status = _escalate(status, "FAIL")
        reasons.append(f"unsafe_weight_format:{suffix}:{raw_path}")
        clauses.append("studio/SECURITY.md zero-pickle policy")
    elif suffix in AMBIGUOUS_BINARY_WEIGHT_EXTS:
        if commercial_ship and (stage != "export" or _BIN_WEIGHT_RE.search(Path(raw_path).name)):
            status = _escalate(status, "HOLD")
            reasons.append(f"ambiguous_binary_weight:{raw_path}")
            clauses.append("studio/SECURITY.md zero-pickle policy (verify .bin is not PyTorch pickle)")
        else:
            status = _escalate(status, "FLAG")
            flags.append(f"ambiguous_bin_artifact:{raw_path}")
            clauses.append("studio/SECURITY.md verify .bin is non-pickle asset buffer")
    elif suffix and suffix not in ALLOWED_SAFE_ARTIFACT_EXTS:
        status = _escalate(status, "FLAG")
        flags.append(f"unlisted_artifact_ext:{suffix}:{raw_path}")
    return status, reasons, flags, clauses

def check_dependency(
    name: str, *, license_name: str = "", artifact_path: str = "",
    target_territories: Iterable[str] | str = (), domain: str = "",
    commercial_ship: bool = True, stage: str = "",
) -> dict[str, Any]:
    raw_name, raw_lic, raw_art = _strip_cf(str(name or "").strip()), _strip_cf(str(license_name or "").strip()), _strip_cf(str(artifact_path or "").strip())
    norm_name, norm_lic = _normalize_id(raw_name), _normalize_license(raw_lic)
    territories = _normalize_territories(target_territories)
    status, reasons, flags, clauses = "PASS", [], [], []
    def add_clause(text: str) -> None:
        if text and text not in clauses:
            clauses.append(text)
    if not raw_name:
        status = _escalate(status, "FAIL")
        reasons.append("missing_component_name")
    scan_blob = _strip_cf(" ".join(p for p in (raw_name, raw_art) if p))
    if (nc_key := next((k for k, pat in _NC_PATTERNS if pat.search(scan_blob)), None)):
        info = BLOCKED_NC_COMPONENTS[nc_key]
        status = _escalate(status, "FAIL")
        reasons.append(f"blocked_nc_component:{nc_key}: {info['reason']}")
        add_clause(info["clause"])
    if (t_key := next((k for k, pat in _TERRITORY_PATTERNS if pat.search(scan_blob)), None)):
        info = TERRITORY_GUARDED_MODELS[t_key]
        hits = _match_blocked_territories(territories, info["blocked_territories"])
        if commercial_ship:
            status = _escalate(status, "HOLD")
            reasons.append(f"territory_blocked_commercial:{t_key}:{','.join(hits)}" if hits else (f"territory_unspecified_guarded:{t_key}" if not territories else f"territory_guarded_commercial_hold:{t_key}"))
        else:
            status = _escalate(status, "FLAG")
            flags.append(f"rd_only_territory_guarded:{t_key}:{','.join(hits or sorted(info['blocked_territories']))}")
        add_clause(info["clause"])
    domain_tokens = {tok for tok in re.split(r"[^a-z0-9]+", _strip_cf(str(domain or "")).lower()) if tok}
    if (aup_key := next((k for k, pat in _AUP_PATTERNS if pat.search(scan_blob)), "dinov3" if "dinov3" in norm_lic else None)):
        info = RESTRICTED_AUP_COMPONENTS[aup_key]
        if (bad_domains := sorted(domain_tokens & info["blocked_domains"])):
            status = _escalate(status, "FAIL")
            reasons.append(f"restricted_aup_domain:{aup_key}:{','.join(bad_domains)}")
        else:
            status = _escalate(status, "FLAG")
            flags.append(f"restricted_aup_review:{aup_key}: {info['reason']}")
        add_clause(info["clause"])
    art_status, art_reasons, art_flags, art_clauses = _check_artifact_path(raw_art, stage, commercial_ship)
    status = _escalate(status, art_status)
    reasons.extend(art_reasons); flags.extend(art_flags)
    for cl in art_clauses:
        add_clause(cl)
    if norm_lic in UNKNOWN_LICENSE_TOKENS:
        status = _escalate(status, "HOLD" if commercial_ship else "FLAG")
        (reasons if commercial_ship else flags).append("missing_or_unknown_license")
        add_clause("default-deny license policy")
    elif norm_lic in TOOL_ONLY_LICENSES:
        if stage in ("encoder", "backbone_weights"):
            status = _escalate(status, "FAIL"); reasons.append(f"copyleft_tool_license_in_weight_stage:{raw_lic}")
        else:
            status = _escalate(status, "FLAG"); flags.append(f"offline_tool_only_never_ship:{raw_lic}")
        add_clause(raw_lic)
    elif norm_lic in HOLD_LICENSES:
        status = _escalate(status, "HOLD" if commercial_ship else "FLAG")
        (reasons if commercial_ship else flags).append(f"license_on_hold:{raw_lic}")
        add_clause(raw_lic)
    elif norm_lic not in ALLOWED_LICENSES:
        is_blocked = bool(BLOCKED_LICENSE_RE.search(raw_lic))
        status = _escalate(status, "FAIL" if is_blocked else "HOLD")
        reasons.append(f"{'blocked_license' if is_blocked else 'unrecognized_license'}:{raw_lic}")
        add_clause(raw_lic if is_blocked else "default-deny license allowlist")
    return {
        "status": status, "component": raw_name, "normalized_component": norm_name,
        "license": raw_lic, "artifact": raw_art, "stage": stage,
        "reasons": reasons, "flags": flags, "clause": "; ".join(clauses),
    }

def _extract_stage_map(chain_doc: Any) -> dict[str, list[Any]]:
    if not isinstance(chain_doc, (dict, list)):
        raise ValueError("chain_doc must be a JSON object or list of stage entries")
    stage_map: dict[str, list[Any]] = {}
    raw_stages = chain_doc.get("stages") if isinstance(chain_doc, dict) and "stages" in chain_doc else chain_doc
    if isinstance(raw_stages, dict):
        for s_name, val in raw_stages.items():
            if not isinstance(s_name, str) or not s_name.strip():
                raise ValueError("stage key must be a non-empty string")
            deps = val if isinstance(val, list) else (val.get("dependencies", [val]) if isinstance(val, dict) else None)
            if not isinstance(deps, list):
                raise ValueError(f"stage '{s_name}' must be a list or object with list 'dependencies'")
            stage_map[s_name] = list(deps)
    elif isinstance(raw_stages, list):
        for idx, entry in enumerate(raw_stages):
            if not isinstance(entry, dict) or not isinstance(entry.get("stage"), str) or not entry["stage"].strip():
                raise ValueError(f"stage entry at index {idx} must be an object with non-empty 'stage'")
            deps = entry.get("dependencies") if "dependencies" in entry else [entry]
            if not isinstance(deps, list):
                raise ValueError(f"stage '{entry['stage']}' dependencies must be a list")
            stage_map.setdefault(entry["stage"], []).extend(deps)
    else:
        raise ValueError("'stages' field must be an object or list")
    return stage_map

def audit_chain(
    chain_doc: Any, *, target_territories: Iterable[str] | str = (),
    domain: str = "", commercial_ship: bool = True,
) -> dict[str, Any]:
    stage_map = _extract_stage_map(chain_doc)
    eff_territories = _normalize_territories(target_territories or (chain_doc.get("target_territories") if isinstance(chain_doc, dict) else ()))
    eff_domain = str(domain or (chain_doc.get("domain", "") if isinstance(chain_doc, dict) else "") or "").strip()
    overall, missing_stages, blocked, flagged, stage_results = "PASS", [], [], [], {}
    for stage in list(TRANSITIVE_STAGES) + [s for s in stage_map if s not in TRANSITIVE_STAGES]:
        deps = stage_map.get(stage)
        stage_status, dep_results, stage_notes = "PASS", [], []
        if stage not in TRANSITIVE_STAGES:
            stage_status = _escalate(stage_status, "FLAG"); stage_notes.append(f"unknown_stage:{stage}")
        if not deps:
            if stage in TRANSITIVE_STAGES:
                missing_stages.append(stage)
                stage_status = _escalate(stage_status, "HOLD" if commercial_ship else "FLAG")
                stage_notes.append(f"missing_stage:{stage}")
        else:
            for dep in deps:
                if not isinstance(dep, dict):
                    res = {"status": "FAIL", "component": "", "normalized_component": "", "license": "", "artifact": "", "stage": stage, "reasons": ["invalid_dependency_entry"], "flags": [], "clause": "chain schema"}
                else:
                    res = check_dependency(
                        str(dep.get("name") or dep.get("component") or ""),
                        license_name=str(dep.get("license") or dep.get("spdx_license") or ""),
                        artifact_path=str(dep.get("artifact") or dep.get("artifact_path") or ""),
                        target_territories=eff_territories, domain=eff_domain, commercial_ship=commercial_ship, stage=stage,
                    )
                dep_results.append(res); stage_status = _escalate(stage_status, res["status"])
                if res["status"] in ("FAIL", "HOLD"):
                    blocked.append(res)
                elif res["status"] == "FLAG" or res["flags"]:
                    flagged.append(res)
        overall = _escalate(overall, stage_status)
        stage_results[stage] = {"status": stage_status, "notes": stage_notes, "dependencies": dep_results}
    return {
        "schema_version": SCHEMA_VERSION, "status": overall, "verdict": overall,
        "commercial_ship": bool(commercial_ship), "target_territories": list(eff_territories),
        "domain": eff_domain, "missing_stages": missing_stages, "blocked": blocked,
        "flagged": flagged, "stage_results": stage_results,
    }

def _load_json_safe(path: Path) -> Any:
    if not os.path.lexists(path):
        raise OSError(f"Input file not found: {path}")
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Input path must be a regular non-symlink file: {path}")
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError(f"Input file exceeds {MAX_INPUT_BYTES} bytes: {path}")
    return json.loads(path.read_text(encoding="utf-8"))

def _format_markdown(command: str, payload: dict[str, Any]) -> str:
    if command == "check-dependency":
        lines = [f"# Dependency License Audit: {payload['status']}", f"- Component: `{payload['component']}` | License: `{payload['license'] or 'MISSING'}`", *(f"- BLOCK/HOLD: {r}" for r in payload["reasons"]), *(f"- FLAG: {f}" for f in payload["flags"])]
        return "\n".join(lines + ([f"- Clause: {payload['clause']}"] if payload["clause"] else []))
    lines = [f"# Transitive License Chain Audit: {payload['verdict']}", f"- Commercial ship: `{payload['commercial_ship']}` | Territories: `{','.join(payload['target_territories']) or 'NONE'}` | Domain: `{payload['domain'] or 'general'}`", *([f"- Missing stages: `{', '.join(payload['missing_stages'])}`"] if payload["missing_stages"] else []), *(f"- `{s}`: **{i['status']}** ({len(i['dependencies'])} deps)" for s, i in payload["stage_results"].items())]
    return "\n".join(lines)

def _add_common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--territories", default=DEFAULT_TERRITORIES, help="Comma-separated target release territories.")
    p.add_argument("--domain", default="", help="Asset domain tag for AUP checks (e.g. firearms, military, props).")
    p.add_argument("--non-commercial", action="store_true", help="Evaluate as R&D-only non-shipping run.")
    p.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format.")

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="transitive_license_audit.py", description="Trace transitive license, pickle, territory, and AUP provenance across 8 3D asset pipeline stages.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_chain = sub.add_parser("audit-chain", help="Audit an 8-stage JSON dependency chain for commercial shipping compliance.")
    p_chain.add_argument("--input", required=True, type=Path, help="Path to JSON chain manifest.")
    _add_common_args(p_chain)
    p_dep = sub.add_parser("check-dependency", help="Check a single pipeline dependency, weight artifact, and license.")
    p_dep.add_argument("--name", required=True, help="Model, library, or component identifier.")
    p_dep.add_argument("--license", dest="license_name", default="", help="Declared license or SPDX identifier.")
    p_dep.add_argument("--artifact", default="", help="Optional artifact file path or filename to inspect.")
    _add_common_args(p_dep)
    return parser

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    commercial_ship = not bool(args.non_commercial)
    try:
        result = audit_chain(_load_json_safe(args.input), target_territories=args.territories, domain=args.domain, commercial_ship=commercial_ship) if args.command == "audit-chain" else check_dependency(args.name, license_name=args.license_name, artifact_path=args.artifact, target_territories=args.territories, domain=args.domain, commercial_ship=commercial_ship)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc), "status": "ERROR"}, indent=2), file=sys.stderr)
        return 2
    print(_format_markdown(args.command, result) if args.format == "markdown" else json.dumps(result, indent=2))
    return 0 if result["status"] in ("PASS", "FLAG") else 1

if __name__ == "__main__":
    raise SystemExit(main())
