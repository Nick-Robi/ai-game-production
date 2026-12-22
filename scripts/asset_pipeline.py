#!/usr/bin/env python3

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
import zipfile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import asset_kit_retarget as akr, modular_character_guards as mcg, option1_3d_guards as o1, visual_pipeline as vp
from scripts.transitive_license_audit import (
    AMBIGUOUS_BINARY_WEIGHT_EXTS, BLOCKED_NC_COMPONENTS, BLOCKED_UNSAFE_WEIGHT_EXTS, check_dependency,
)

USER_AGENT = "GameStudioAssetPipeline/1.0 (+https://github.com/ai-game-production; contact=studio)"
SCHEMA_VERSION = "1.2.0"

ENGINE_SIDECAR_SUFFIXES = frozenset({".import", ".uid", ".meta"})
IGNORED_ASSET_FILENAMES = frozenset(
    {
        "manifest.spdx.json",
        "visual_provenance.json",
        "asset_catalog.json",
        "kit_catalog.json",
        ".asset_import.json",
        ".first_party_assets",
        ".gitkeep",
        ".DS_Store",
        "Thumbs.db",
    }
)
IGNORED_ASSET_DIRS = frozenset({".godot", ".import", "__pycache__"})
DEFAULT_FIRST_PARTY_DIRS = ("game/assets/original", "game/assets/first_party")

UNSAFE_PICKLE_SUFFIXES = frozenset(BLOCKED_UNSAFE_WEIGHT_EXTS + AMBIGUOUS_BINARY_WEIGHT_EXTS)

BLOCKED_AUDIO_AI_GENERATORS = frozenset({
    "f5-tts", "fish-speech", "mmaudio", "hume-octave", "openai-tts-1", "tts-1", "suno", "udio",
})

BLOCKED_AI_GENERATORS = frozenset(vp.BLOCKED_VISUAL_MODELS.keys()) | BLOCKED_AUDIO_AI_GENERATORS | frozenset(BLOCKED_NC_COMPONENTS.keys())

UGC_REVIEW_PORTALS = frozenset(
    {
        "sketchfab",
        "opengameart",
        "freesound",
        "itch",
        "booth",
        "vroid hub",
        "objaverse",
    }
)

BLOCKED_RIP_IP_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?:^|[^a-z0-9])(?:hoyoverse|mihoyo|cognosphere|genshin(?:[\s_-]+impact)?|honkai(?:[\s_-]+star[\s_-]+rail|[\s_-]+impact)?|star[\s_-]*rail|zenless[\s_-]+zone[\s_-]+zero)(?:$|[^a-z0-9])",
            re.IGNORECASE,
        ),
        "HoYoverse/miHoYo IP (Genshin/Star Rail/Honkai/ZZZ) assets & official fan PMX models are strictly non-commercial / copyright-protected; build original anime characters instead",
    ),
    (
        re.compile(r"(?:^|[^a-z0-9])aplaybox(?:$|[^a-z0-9])", re.IGNORECASE),
        "Aplaybox official MMD/PMX fan releases are strictly non-commercial / no-redistribution fan-use only",
    ),
    (
        re.compile(
            r"(?:^|[^a-z0-9])(?:ripped|game[\s_-]?rip|model[\s_-]?rip|asset[\s_-]?rip|datamined?|extracted[\s_-]+from)(?:$|[^a-z0-9])",
            re.IGNORECASE,
        ),
        "Ripped/datamined third-party game asset marker detected (hard-blocked under Tier 5 IP policy)",
    ),
)
PMX_FAN_NONCOMMERCIAL_RE = re.compile(
    r"(?:non[- ]?commercial|fan[- ]?use\s+only|not\s+for\s+commercial|no\s+redistribution|prohibited\s+for\s+commercial)",
    re.IGNORECASE,
)

TIER_0_FIRST_PARTY_SPDX = frozenset({"LicenseRef-Studio-Original", "LicenseRef-Studio-AI-Generated"})
TIER_1_SPDX = frozenset({"CC0-1.0", "PDM-1.0", "US-GOV-PD", "17-USC-105"})
TIER_2_SPDX = frozenset(
    {"MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "OGA-BY-3.0", "OFL-1.1-no-RFN"}
)
TIER_3_SPDX = frozenset(
    {
        "LicenseRef-Sonniss-GDC-RoyaltyFree",
        "LicenseRef-Fab-Standard",
        "LicenseRef-VN3-Commercial",
        "LicenseRef-UCL-2.0",
        "LicenseRef-UCL-3.0",
        "LicenseRef-VRoid-Studio-Preset",
        "LicenseRef-VRM-1.0-Commercial",
        "LicenseRef-VRM-0.x-Commercial",
    }
)
REQUIRES_LICENSE_TERMS_SIDECAR = frozenset(
    {
        "LicenseRef-VN3-Commercial",
        "LicenseRef-UCL-2.0",
        "LicenseRef-UCL-3.0",
        "LicenseRef-VRoid-Studio-Preset",
    }
)
TIER_4_SPDX = frozenset({"CC-BY-3.0", "CC-BY-4.0", "OFL-1.1-RFN"})
TIER_5_PREFIXES = (
    "CC-BY-NC",
    "CC-BY-ND",
    "CC-BY-SA",
    "GPL",
    "LGPL",
    "AGPL",
    "CC-Sampling-Plus",
    "LicenseRef-BBC-RemArc",
    "Ubuntu-font",
    "Patch-License",
    "LicenseRef-HoYoverse",
)

_LOWERCASE_FOLDERS: dict[str, str] = {
    "model": "models",
    "material": "materials",
    "hdri": "hdri",
    "audio": "audio",
    "music": "audio/music",
    "sprite": "sprites",
    "shader": "shaders",
    "splat": "splats",
    "decal": "decals",
    "other": "misc",
}

_TITLECASE_FOLDERS: dict[str, str] = {
    "model": "Models",
    "material": "Materials",
    "hdri": "HDRI",
    "audio": "Audio/SFX",
    "music": "Audio/Music",
    "sprite": "Sprites",
    "shader": "Shaders",
    "splat": "Splats",
    "decal": "Decals",
    "other": "Misc",
}

ENGINE_PROFILES: dict[str, dict[str, Any]] = {
    "godot": {
        "name": "Godot 4",
        "assets_root": "game/assets",
        "folders": dict(_LOWERCASE_FOLDERS),
        "preferred_3d_formats": ("glb", "gltf", "fbx", "obj"),
        "normal_convention": "OpenGL (+Y)",
        "scale_unit": "1 unit = 1 meter (+Y up, -Z forward)",
        "collision_convention": "Node suffixes: -col, -colonly, -convcol, -convcolonly, -noimp",
        "channel_packing": "glTF ORM (R=AO, G=Roughness, B=Metallic)",
        "naming": "snake",
        "ue_prefixes": {},
    },
    "unity": {
        "name": "Unity 6",
        "assets_root": "game/unity/Assets/ThirdParty",
        "folders": dict(_TITLECASE_FOLDERS),
        "preferred_3d_formats": ("glb", "gltf", "fbx", "obj"),
        "normal_convention": "OpenGL (+Y)",
        "scale_unit": "1 unit = 1 meter (+Y up, +Z forward; glTFast package recommended for .glb)",
        "collision_convention": "Attach primitive/convex MeshCollider on prefab root",
        "channel_packing": "URP/HDRP Mask Map (R=Metallic, G=AO, B=Detail, A=Smoothness) or glTFast ORM",
        "naming": "pascal",
        "ue_prefixes": {},
    },
    "unreal": {
        "name": "Unreal Engine 5",
        "assets_root": "game/unreal/Content/ThirdParty",
        "folders": dict(_TITLECASE_FOLDERS),
        "preferred_3d_formats": ("glb", "gltf", "fbx", "usd"),
        "normal_convention": "DirectX (-Y green channel; Interchange auto-flips glTF +Y normals)",
        "scale_unit": "1 unit = 1 cm (+Z up; glTF Interchange scales 1m->100cm automatically)",
        "collision_convention": "Convex hulls named UCX_<MeshName>_00 (also UBX_, USP_, UCP_)",
        "channel_packing": "ORM (R=AO, G=Roughness, B=Metallic)",
        "naming": "pascal",
        "ue_prefixes": {
            "model": "SM_",
            "material": "M_",
            "hdri": "T_HDRI_",
            "audio": "S_",
            "music": "S_Mus_",
            "sprite": "T_",
            "shader": "MF_",
            "decal": "M_Decal_",
        },
    },
    "web": {
        "name": "Web (Three.js / TypeScript / Vite / WebGL2 / WebGPU)",
        "assets_root": "game/public/assets",
        "folders": dict(_LOWERCASE_FOLDERS),
        "preferred_3d_formats": ("glb", "gltf"),
        "normal_convention": "OpenGL (+Y)",
        "scale_unit": "1 unit = 1 meter (+Y up, right-handed; GLTFLoader + DRACO/KTX2/Meshopt)",
        "collision_convention": "Separate low-poly collider node or Rapier/Jolt-WASM hull metadata",
        "channel_packing": "glTF ORM (R=AO, G=Roughness, B=Metallic; KTX2 BasisU/ETC1S/UASTC)",
        "naming": "snake",
        "ue_prefixes": {},
    },
    "custom": {
        "name": "Self-Made / Custom Engine (C++ / Rust / Zig / SDL3 / wgpu)",
        "assets_root": "game/assets",
        "folders": dict(_LOWERCASE_FOLDERS),
        "preferred_3d_formats": ("glb", "gltf", "fbx", "obj"),
        "normal_convention": "OpenGL (+Y default; declare engine_manifest.json normal_convention if DirectX -Y)",
        "scale_unit": "1 unit = 1 meter (+Y up right-handed glTF 2.0 default)",
        "collision_convention": "Dedicated collision mesh or sidecar convex-hull JSON",
        "channel_packing": "ORM (R=AO, G=Roughness, B=Metallic)",
        "naming": "snake",
        "ue_prefixes": {},
    },
    "raw": {
        "name": "Engine-Agnostic Staging",
        "assets_root": "game/assets",
        "folders": dict(_LOWERCASE_FOLDERS),
        "preferred_3d_formats": ("glb", "gltf", "fbx", "obj"),
        "normal_convention": "OpenGL (+Y)",
        "scale_unit": "1 unit = 1 meter (+Y up)",
        "collision_convention": "Engine-neutral source",
        "channel_packing": "ORM (R=AO, G=Roughness, B=Metallic)",
        "naming": "snake",
        "ue_prefixes": {},
    },
}

_ROBOTS_CACHE: dict[str, RobotFileParser | None] = {}


@dataclass(frozen=True)
class LicenseDecision:
    spdx: str
    tier: int
    allowed: bool
    requires_attribution: bool
    redistribution_scope: str
    reason: str


@dataclass
class AssetCandidate:
    provider: str
    asset_id: str
    title: str
    asset_type: str
    spdx_license: str
    source_name: str
    canonical_url: str
    ai_generated: bool = False
    triangles: int | None = None
    texture_px: int | None = None
    dims_m: list[float] | None = None
    category: str = "prop"
    rigged: bool = False
    animated: bool = False
    humanoid: bool = False
    bone_count: int | None = None
    clips: list[str] = field(default_factory=list)
    modular_kit: bool = False
    kit_grid_m: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def normalize_spdx(raw: str | None) -> str:
    if not raw or not raw.strip():
        return "UNKNOWN"
    val = raw.strip()
    aliases = {
        "cc0": "CC0-1.0",
        "cc0-1.0": "CC0-1.0",
        "cc0 1.0": "CC0-1.0",
        "cc0 1.0 universal": "CC0-1.0",
        "public domain": "CC0-1.0",
        "cc-by-4.0": "CC-BY-4.0",
        "cc by 4.0": "CC-BY-4.0",
        "cc-by-3.0": "CC-BY-3.0",
        "cc by 3.0": "CC-BY-3.0",
        "mit": "MIT",
        "apache-2.0": "Apache-2.0",
        "isc": "ISC",
        "oga-by-3.0": "OGA-BY-3.0",
        "sonniss": "LicenseRef-Sonniss-GDC-RoyaltyFree",
        "fab": "LicenseRef-Fab-Standard",
        "vn3": "LicenseRef-VN3-Commercial",
        "ucl-2.0": "LicenseRef-UCL-2.0",
        "ucl-3.0": "LicenseRef-UCL-3.0",
        "vroid-preset": "LicenseRef-VRoid-Studio-Preset",
    }
    return aliases.get(val.lower(), val)


def classify_license(raw_spdx: str | None, *, console_safe: bool = False) -> LicenseDecision:
    spdx = normalize_spdx(raw_spdx)
    upper = spdx.upper()
    if spdx == "UNKNOWN" or any(upper.startswith(p.upper()) for p in TIER_5_PREFIXES):
        return LicenseDecision(
            spdx=spdx,
            tier=5,
            allowed=False,
            requires_attribution=True,
            redistribution_scope="blocked",
            reason=f"Tier 5 Red-List / disallowed license: {spdx}",
        )
    if spdx in TIER_0_FIRST_PARTY_SPDX:
        return LicenseDecision(
            spdx=spdx,
            tier=0,
            allowed=True,
            requires_attribution=False,
            redistribution_scope="first_party",
            reason="Tier 0 first-party studio asset (original or licensed AI-generated)",
        )
    if spdx in TIER_1_SPDX:
        return LicenseDecision(
            spdx=spdx,
            tier=1,
            allowed=True,
            requires_attribution=False,
            redistribution_scope="open_ok",
            reason="Tier 1 zero-attribution open license",
        )
    if spdx in TIER_2_SPDX:
        return LicenseDecision(
            spdx=spdx,
            tier=2,
            allowed=True,
            requires_attribution=True,
            redistribution_scope="open_ok",
            reason="Tier 2 permissive license (auto-attributed in THIRD_PARTY_NOTICES.txt)",
        )
    if spdx in TIER_3_SPDX:
        requires_credit = spdx in {
            "LicenseRef-VN3-Commercial",
            "LicenseRef-UCL-2.0",
            "LicenseRef-UCL-3.0",
            "LicenseRef-VRM-1.0-Commercial",
            "LicenseRef-VRM-0.x-Commercial",
        }
        return LicenseDecision(
            spdx=spdx,
            tier=3,
            allowed=True,
            requires_attribution=requires_credit,
            redistribution_scope="compiled_game_only",
            reason="Tier 3 compiled-game-only EULA / commercial license-sheet (never redistribute raw files publicly)",
        )
    if spdx in TIER_4_SPDX:
        if console_safe and spdx.startswith("CC-BY-"):
            return LicenseDecision(
                spdx=spdx,
                tier=4,
                allowed=False,
                requires_attribution=True,
                redistribution_scope="blocked_console_drm",
                reason=f"Tier 4 {spdx} blocked by --console-safe (CC-BY DRM/TPM clause requires counsel waiver)",
            )
        return LicenseDecision(
            spdx=spdx,
            tier=4,
            allowed=True,
            requires_attribution=True,
            redistribution_scope="open_ok",
            reason=f"Tier 4 conditional license ({spdx}): requires attribution, 'modified' note, and policy_analyst console check",
        )
    return LicenseDecision(
        spdx=spdx,
        tier=5,
        allowed=False,
        requires_attribution=True,
        redistribution_scope="blocked",
        reason=f"Unrecognized license '{spdx}' rejected by default-deny allowlist",
    )


def check_ripped_or_fan_only_ip(
    *,
    texts: list[str],
    filenames: list[str] | None = None,
    readme_texts: list[str] | None = None,
) -> list[str]:
    violations: list[str] = []
    combined = "\n".join(t for t in texts if t)
    for pat, reason in BLOCKED_RIP_IP_PATTERNS:
        if pat.search(combined):
            violations.append(reason)

    fnames = filenames or []
    has_pmx = any(Path(fn).suffix.lower() in (".pmx", ".pmd") for fn in fnames)
    if has_pmx:
        readme_blob = "\n".join(readme_texts or [])
        if PMX_FAN_NONCOMMERCIAL_RE.search(combined) or PMX_FAN_NONCOMMERCIAL_RE.search(readme_blob):
            violations.append(
                "MMD/PMX pack contains non-commercial / fan-use-only / no-redistribution readme terms (hard-blocked)"
            )
        elif not readme_blob.strip():
            violations.append(
                "Unverified .pmx/.pmd fan model rejected by default-deny (MMD/PMX packs require verified commercial license-sheet)"
            )
    return violations


def validate_license_terms_sidecar(
    spdx: str,
    terms: dict[str, Any] | None,
    *,
    entity_type: str = "corporation",
) -> list[str]:
    errors: list[str] = []
    if spdx not in REQUIRES_LICENSE_TERMS_SIDECAR:
        return errors
    if not isinstance(terms, dict) or not terms:
        return [
            f"License '{spdx}' requires an explicit --license-terms <json> sidecar (fail closed: commercial_use, entity_tier, credit_text, redistribution/extraction)"
        ]

    if terms.get("commercial_use") is not True:
        errors.append(f"{spdx}: license-terms commercial_use must be true")

    if entity_type == "corporation":
        tier = str(terms.get("entity_tier", terms.get("commercial_scope", ""))).strip().lower()
        corp_ok = terms.get("corporate_commercial_use") is True or tier in ("corporate", "corporation", "both", "any")
        if not corp_ok:
            errors.append(
                f"{spdx}: license-terms restricts commercial use to individual creators (corporate_commercial_use=true or entity_tier='corporate' required)"
            )

    if spdx in ("LicenseRef-VN3-Commercial", "LicenseRef-UCL-2.0", "LicenseRef-UCL-3.0"):
        if not str(terms.get("credit_text") or "").strip():
            errors.append(f"{spdx}: license-terms missing required non-empty 'credit_text'")

    if spdx in ("LicenseRef-UCL-2.0", "LicenseRef-UCL-3.0"):
        if terms.get("no_standalone_resale") is not True:
            errors.append(f"{spdx}: Unity-Chan License requires no_standalone_resale=true (compiled game use only)")
        if terms.get("brand_guidelines_accepted") is not True:
            errors.append(f"{spdx}: Unity-Chan License requires brand_guidelines_accepted=true")

    if spdx == "LicenseRef-VRoid-Studio-Preset":
        if terms.get("character_creator_service_prohibited") is not True:
            errors.append(
                f"{spdx}: VRoid Studio preset terms prohibit shipping a character-creator service from base meshes (acknowledge character_creator_service_prohibited=true)"
            )

    if terms.get("extraction_protected", True) is False:
        errors.append(f"{spdx}: raw asset extraction/standalone redistribution conflicts with compiled_game_only terms")
    return errors


def check_unsafe_pickle_files(paths: list[Path]) -> list[str]:
    errors: list[str] = []
    for p in paths:
        if p.suffix.lower() in UNSAFE_PICKLE_SUFFIXES:
            errors.append(
                f"Unsafe pickle/checkpoint file '{p.name}' rejected on ingest (use .safetensors/.gguf per studio/SECURITY.md)"
            )
        elif p.suffix.lower() == ".zip" and p.is_file():
            try:
                with zipfile.ZipFile(p, "r") as zf:
                    for member in zf.infolist():
                        if not member.is_dir() and Path(member.filename).suffix.lower() in UNSAFE_PICKLE_SUFFIXES:
                            errors.append(
                                f"Unsafe pickle/checkpoint '{member.filename}' inside ZIP '{p.name}' rejected on ingest"
                            )
            except zipfile.BadZipFile:
                errors.append(f"Corrupt ZIP archive '{p.name}'")
    return errors


def slugify_snake(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return cleaned or "asset"


def slugify_pascal(text: str) -> str:
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", text) if p]
    return "".join(p[:1].upper() + p[1:] for p in parts) or "Asset"


def format_asset_name(raw_name: str, engine: str, asset_type: str) -> str:
    profile = ENGINE_PROFILES[engine]
    if profile["naming"] == "pascal":
        prefix = profile["ue_prefixes"].get(asset_type, "")
        candidate = raw_name
        if prefix and candidate.startswith(prefix):
            candidate = candidate[len(prefix) :]
        base = slugify_pascal(candidate)
        return f"{prefix}{base}" if prefix else base
    return slugify_snake(raw_name)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_license_snapshot_sha256(
    *,
    provider: str,
    spdx: str,
    canonical_url: str,
    snapshot_text: str | None = None,
) -> str:
    payload = snapshot_text if snapshot_text is not None else json.dumps(
        {"provider": provider, "spdx": spdx, "canonical_url": canonical_url},
        sort_keys=True,
        separators=(",", ":"),
    )
    return sha256_text(payload)


def _canonical_model_id(raw: str) -> str:
    return vp.canonical_model_id(raw)


def is_blocked_ai_generator(generator_model: str | None) -> bool:
    if not generator_model:
        return False
    norm = _canonical_model_id(generator_model)
    if any(norm == b or bool(re.search(r"(?:^|[^a-z0-9])" + re.escape(b) + r"(?:$|[^a-z0-9])", norm)) for b in BLOCKED_AI_GENERATORS):
        return True
    dep = check_dependency(generator_model, commercial_ship=True)
    return any(r.startswith(("blocked_nc_component:", "territory_")) for r in dep["reasons"])


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


MAX_ZIP_MEMBER_BYTES = 512 * 1024 * 1024
MAX_ZIP_TOTAL_BYTES = 1024 * 1024 * 1024


def _validate_http_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("https", "http") or not parsed.netloc:
        raise ValueError(f"Unsupported or unsafe URL scheme (only http/https allowed): {url}")
    return url


class _SafeHttpRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_http_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SAFE_URL_OPENER = build_opener(_SafeHttpRedirectHandler())


def _validate_zip_member(member: zipfile.ZipInfo) -> None:
    mode = (member.external_attr >> 16) & 0o170000
    if mode == 0o120000:
        raise ValueError(f"Blocked symlink entry inside ZIP archive: {member.filename}")
    if member.file_size > MAX_ZIP_MEMBER_BYTES:
        raise ValueError(
            f"ZIP member '{member.filename}' exceeds maximum safe size ({member.file_size} > {MAX_ZIP_MEMBER_BYTES} bytes)"
        )


def _read_zip_member_bounded(
    zf: zipfile.ZipFile,
    member: zipfile.ZipInfo,
    remaining_budget: int,
) -> bytes:
    _validate_zip_member(member)
    cap = min(MAX_ZIP_MEMBER_BYTES, remaining_budget)
    buf = bytearray()
    with zf.open(member, "r") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            if len(buf) + len(chunk) > cap:
                raise ValueError(
                    f"ZIP member '{member.filename}' exceeded decompressed safety ceiling ({cap} bytes)"
                )
            buf.extend(chunk)
    return bytes(buf)


def check_robots_allowed(url: str, *, respect_robots: bool = True) -> bool:
    _validate_http_url(url)
    if not respect_robots:
        return True
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if origin not in _ROBOTS_CACHE:
        rp = RobotFileParser()
        robots_url = f"{origin}/robots.txt"
        try:
            req = Request(robots_url, headers={"User-Agent": USER_AGENT})
            with _SAFE_URL_OPENER.open(req, timeout=8) as resp:
                lines = resp.read().decode("utf-8", errors="replace").splitlines()
            rp.parse(lines)
            _ROBOTS_CACHE[origin] = rp
        except Exception:
            _ROBOTS_CACHE[origin] = None
    rp = _ROBOTS_CACHE[origin]
    if rp is None:
        return True
    return rp.can_fetch(USER_AGENT, url)


def http_request_bytes(
    url: str,
    *,
    retries: int = 3,
    timeout: int = 30,
    headers: dict[str, str] | None = None,
) -> bytes:
    _validate_http_url(url)
    if not check_robots_allowed(url):
        raise PermissionError(f"Blocked by robots.txt (RFC 9309): {url}")
    req_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if headers:
        req_headers.update(headers)
    last_err: Exception | None = None
    for attempt in range(retries):
        req = Request(url, headers=req_headers)
        try:
            with _SAFE_URL_OPENER.open(req, timeout=timeout) as resp:
                return resp.read()
        except HTTPError as exc:
            last_err = exc
            if exc.code == 429 or 500 <= exc.code < 600:
                retry_after = exc.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else float(2**attempt)
                time.sleep(min(delay, 10.0))
                continue
            raise
        except URLError as exc:
            last_err = exc
            time.sleep(float(2**attempt))
    assert last_err is not None
    raise last_err


def http_get_json(url: str, *, timeout: int = 20, headers: dict[str, str] | None = None) -> Any:
    raw = http_request_bytes(url, timeout=timeout, headers=headers)
    return json.loads(raw.decode("utf-8"))


def download_file(
    url: str,
    dest: Path,
    *,
    expected_sha256: str | None = None,
    expected_md5: str | None = None,
) -> tuple[str, int]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file():
        existing_sha = sha256_file(dest)
        if expected_sha256 and existing_sha.lower() == expected_sha256.lower():
            return existing_sha, dest.stat().st_size
        if expected_md5 and md5_file(dest).lower() == expected_md5.lower():
            return existing_sha, dest.stat().st_size

    data = http_request_bytes(url, timeout=120)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(data)
    actual_sha = sha256_file(tmp)
    if expected_sha256 and actual_sha.lower() != expected_sha256.lower():
        tmp.unlink(missing_ok=True)
        raise ValueError(f"SHA-256 mismatch for {url}: expected {expected_sha256}, got {actual_sha}")
    if expected_md5:
        actual_md5 = md5_file(tmp)
        if actual_md5.lower() != expected_md5.lower():
            tmp.unlink(missing_ok=True)
            raise ValueError(f"MD5 mismatch for {url}: expected {expected_md5}, got {actual_md5}")
    tmp.replace(dest)
    return actual_sha, dest.stat().st_size


def _infer_candidate_capabilities(
    text: str,
    asset_type: str,
    raw_caps: list[str] | None = None,
) -> dict[str, Any]:
    low = f"{text} {' '.join(raw_caps or [])}".lower()
    cap_set = {c.lower() for c in (raw_caps or [])}
    rigged = bool(cap_set & {"rigged", "skinned", "skeleton", "armature"}) or bool(
        re.search(r"\b(?:rigged|skinned|skeleton|armature|vrm|avatar)\b", low)
    )
    animated = bool(cap_set & {"animated", "animation", "animations", "mocap"}) or bool(
        re.search(r"\b(?:animated|animation|walk|idle|run|attack|clips?)\b", low)
    )
    is_creature = bool(re.search(r"\b(?:creature|monster|dragon|quadruped|wolf|spider|animal|beast|dino)\b", low))
    is_character = bool(re.search(r"\b(?:character|npc|humanoid|knight|adventurer|hero|soldier|villager|avatar|skeleton_warrior|anime)\b", low))
    humanoid = (rigged or is_character) and not is_creature and (
        "humanoid" in low or is_character or "vrm" in low or "biped" in low
    )
    modular_kit = bool(cap_set & {"modular", "kit", "tileset"}) or bool(
        re.search(r"\b(?:modular|kit|building[_\s-]?kit|dungeon|city[_\s-]?kit|village|castle[_\s-]?kit|wall[_\s-]?set)\b", low)
    )

    if asset_type in ("material", "hdri", "audio", "music", "sprite", "shader", "decal"):
        category = asset_type
    elif is_creature:
        category = "creature"
    elif is_character:
        category = "character"
    elif re.search(r"\b(?:building|house|castle|tower|wall|roof|city|village|tavern|architecture|bridge|dungeon)\b", low):
        category = "building"
    elif re.search(r"\b(?:tree|rock|cliff|terrain|forest|foliage|biome|environment|nature|landscape|road)\b", low):
        category = "environment"
    else:
        category = "prop"

    return {
        "category": category,
        "rigged": rigged,
        "animated": animated,
        "humanoid": humanoid,
        "modular_kit": modular_kit,
    }


CURATED_OPEN_PACKS: tuple[dict[str, Any], ...] = (
    {
        "asset_id": "quaternius:universal_animation_library",
        "title": "Quaternius Universal Animation Library (CC0 Humanoid Mocap/Keyframe Pack)",
        "asset_type": "model",
        "category": "character",
        "spdx_license": "CC0-1.0",
        "source_name": "Quaternius",
        "canonical_url": "https://quaternius.com/packs/universalanimationlibrary.html",
        "rigged": True,
        "animated": True,
        "humanoid": True,
        "bone_count": 52,
        "clips": ["Idle-loop", "Walk-loop", "Run-loop", "Jump", "Attack_Slash", "HitReact", "Death"],
        "modular_kit": False,
        "kit_grid_m": None,
        "extra": {"ingest_workflow": "Download official ZIP -> scripts/asset_pipeline.py ingest-local -> retarget-anim"},
    },
    {
        "asset_id": "quaternius:animated_characters_pack",
        "title": "Quaternius Animated Characters & NPCs (Rigged Humanoid GLB/FBX)",
        "asset_type": "model",
        "category": "character",
        "spdx_license": "CC0-1.0",
        "source_name": "Quaternius",
        "canonical_url": "https://quaternius.com/packs/ultimateanimatedcharacterpack.html",
        "rigged": True,
        "animated": True,
        "humanoid": True,
        "bone_count": 48,
        "clips": ["Idle-loop", "Walk-loop", "Run-loop", "Wave", "Interact", "Death"],
        "modular_kit": False,
        "kit_grid_m": None,
        "extra": {"retarget_profile": "humanoid_standard"},
    },
    {
        "asset_id": "quaternius:ultimate_monsters_pack",
        "title": "Quaternius Ultimate Animated Monsters (Non-Humanoid Creature Rigs)",
        "asset_type": "model",
        "category": "creature",
        "spdx_license": "CC0-1.0",
        "source_name": "Quaternius",
        "canonical_url": "https://quaternius.com/packs/ultimatemonsters.html",
        "rigged": True,
        "animated": True,
        "humanoid": False,
        "bone_count": 36,
        "clips": ["Idle-loop", "Walk-loop", "Bite", "Death"],
        "modular_kit": False,
        "kit_grid_m": None,
        "extra": {"non_humanoid_note": "Creature skeleton; use bundled clips or manual Control Rig/IK (no humanoid retarget)"},
    },
    {
        "asset_id": "quaternius:medieval_village_megakit",
        "title": "Quaternius Medieval Village Modular Buildings MegaKit (2.0 m Grid)",
        "asset_type": "model",
        "category": "building",
        "spdx_license": "CC0-1.0",
        "source_name": "Quaternius",
        "canonical_url": "https://quaternius.com/packs/medievalvillagemegakit.html",
        "rigged": False,
        "animated": False,
        "humanoid": False,
        "bone_count": 0,
        "clips": [],
        "modular_kit": True,
        "kit_grid_m": 2.0,
        "extra": {"pieces": ["wall_2m", "roof_gable", "door_arch", "floor_stone", "chimney"]},
    },
    {
        "asset_id": "quaternius:modular_scifi_megakit",
        "title": "Quaternius Ultimate Modular Sci-Fi Environment Kit (2.0 m Grid)",
        "asset_type": "model",
        "category": "environment",
        "spdx_license": "CC0-1.0",
        "source_name": "Quaternius",
        "canonical_url": "https://quaternius.com/packs/ultimatemodularscifi.html",
        "rigged": False,
        "animated": False,
        "humanoid": False,
        "bone_count": 0,
        "clips": [],
        "modular_kit": True,
        "kit_grid_m": 2.0,
        "extra": {"pieces": ["corridor_2m", "bulkhead_door", "floor_panel", "pillar"]},
    },
    {
        "asset_id": "kaykit:adventurers_character_pack",
        "title": "KayKit Character Pack: Adventurers (Rigged + Animated Humanoid NPCs)",
        "asset_type": "model",
        "category": "character",
        "spdx_license": "CC0-1.0",
        "source_name": "KayKit",
        "canonical_url": "https://kaylousberg.itch.io/kaykit-adventurers",
        "rigged": True,
        "animated": True,
        "humanoid": True,
        "bone_count": 28,
        "clips": ["Idle-loop", "Walking_A-loop", "Running_A-loop", "1H_Melee_Attack_Chop", "Spellcast_Shoot", "Death_A"],
        "modular_kit": False,
        "kit_grid_m": None,
        "extra": {"retarget_profile": "humanoid_standard", "archetypes": ["knight", "mage", "rogue", "barbarian"]},
    },
    {
        "asset_id": "kaykit:dungeon_remastered_kit",
        "title": "KayKit Dungeon Remastered Modular Architecture Kit (2.0 m / 4.0 m Grid)",
        "asset_type": "model",
        "category": "building",
        "spdx_license": "CC0-1.0",
        "source_name": "KayKit",
        "canonical_url": "https://kaylousberg.itch.io/kaykit-dungeon-remastered",
        "rigged": False,
        "animated": False,
        "humanoid": False,
        "bone_count": 0,
        "clips": [],
        "modular_kit": True,
        "kit_grid_m": 2.0,
        "extra": {"pieces": ["wall_4m", "floor_tile_2m", "stairs_2m", "archway", "pillar"]},
    },
    {
        "asset_id": "kaykit:city_builder_bits",
        "title": "KayKit City Builder Modular Buildings & Roads Kit (2.0 m Grid)",
        "asset_type": "model",
        "category": "building",
        "spdx_license": "CC0-1.0",
        "source_name": "KayKit",
        "canonical_url": "https://kaylousberg.itch.io/kaykit-city-builder-bits",
        "rigged": False,
        "animated": False,
        "humanoid": False,
        "bone_count": 0,
        "clips": [],
        "modular_kit": True,
        "kit_grid_m": 2.0,
        "extra": {"pieces": ["building_A", "road_straight", "road_corner", "streetlight"]},
    },
    {
        "asset_id": "kenney:animated_characters_1",
        "title": "Kenney Blocky / Animated Characters Pack (Rigged Humanoid NPCs)",
        "asset_type": "model",
        "category": "character",
        "spdx_license": "CC0-1.0",
        "source_name": "Kenney",
        "canonical_url": "https://kenney.nl/assets/animated-characters-1",
        "rigged": True,
        "animated": True,
        "humanoid": True,
        "bone_count": 22,
        "clips": ["idle-loop", "walk-loop", "run-loop", "jump"],
        "modular_kit": False,
        "kit_grid_m": None,
        "extra": {"github_org": "https://github.com/KenneyNL"},
    },
    {
        "asset_id": "kenney:city_kit_commercial",
        "title": "Kenney City Kit (Commercial Buildings Modular 1.0 m Grid)",
        "asset_type": "model",
        "category": "building",
        "spdx_license": "CC0-1.0",
        "source_name": "Kenney",
        "canonical_url": "https://kenney.nl/assets/city-kit-commercial",
        "rigged": False,
        "animated": False,
        "humanoid": False,
        "bone_count": 0,
        "clips": [],
        "modular_kit": True,
        "kit_grid_m": 1.0,
        "extra": {"github_org": "https://github.com/KenneyNL"},
    },
    {
        "asset_id": "polygonalmind:100avatars_cc0_vrm",
        "title": "100Avatars (Polygonal Mind) CC0 Stylized VRM/FBX Humanoid Avatars",
        "asset_type": "model",
        "category": "character",
        "spdx_license": "CC0-1.0",
        "source_name": "Polygonal Mind",
        "canonical_url": "https://github.com/PolygonalMind/100Avatars",
        "rigged": True,
        "animated": False,
        "humanoid": True,
        "bone_count": 54,
        "clips": [],
        "modular_kit": False,
        "kit_grid_m": None,
        "extra": {"vrm_compatible": True, "retarget_note": "Pair with Quaternius Universal Animation Library via retarget-anim"},
    },
    {
        "asset_id": "vroid:studio_commercial_anime_avatar",
        "title": "VRoid Studio (pixiv) Original Anime VRM Humanoid Avatar Workflow",
        "asset_type": "model",
        "category": "character",
        "spdx_license": "LicenseRef-VRoid-Studio-Preset",
        "source_name": "VRoid Studio (pixiv)",
        "canonical_url": "https://vroid.com/en/studio",
        "rigged": True,
        "animated": False,
        "humanoid": True,
        "bone_count": 65,
        "clips": [],
        "modular_kit": False,
        "kit_grid_m": None,
        "extra": {
            "vrm_compatible": True,
            "requires_license_terms_sidecar": True,
            "restriction": "Commercial game use permitted; building a character-creator service from base meshes is prohibited",
            "toon_shaders": ["MToon (MIT)", "lilToon (MIT)", "godot-vrm"],
        },
    },
)


def search_patch(
    query: str,
    *,
    asset_type: str = "model",
    license_filter: str | None = None,
    allow_ai: bool = False,
    max_tris: int | None = None,
    source_filter: str | None = None,
    limit: int = 10,
) -> list[AssetCandidate]:
    params: list[tuple[str, str]] = [("limit", str(limit))]
    if query:
        params.append(("q", query))
    if asset_type and asset_type != "all":
        params.append(("type", asset_type))
    if license_filter:
        params.append(("license", license_filter))
    if not allow_ai:
        params.append(("ai", "false"))
    if source_filter:
        params.append(("source", source_filter))
    if max_tris is not None:
        params.append(("where", f"triangles<={max_tris}"))
    url = f"https://patch.gg/api/v1/assets/search?{urlencode(params)}"
    payload = http_get_json(url)
    results: list[AssetCandidate] = []
    for hit in payload.get("hits", []):
        fit = hit.get("fit") or {}
        raw_caps = list(hit.get("capabilities") or [])
        title = hit.get("title") or hit["id"]
        atype = hit.get("type") or asset_type
        caps = _infer_candidate_capabilities(f"{hit['id']} {title} {' '.join(hit.get('tags') or [])}", atype, raw_caps)
        results.append(
            AssetCandidate(
                provider="patch",
                asset_id=hit["id"],
                title=title,
                asset_type=atype,
                spdx_license=normalize_spdx(hit.get("license")),
                source_name=hit.get("source") or "Patch Asset Library",
                canonical_url=f"https://patch.gg/api/v1/assets/{quote(hit['id'], safe='')}",
                ai_generated=bool(hit.get("ai", False)),
                triangles=fit.get("triangles"),
                texture_px=fit.get("texture_px"),
                dims_m=fit.get("dims_m"),
                category=caps["category"],
                rigged=caps["rigged"],
                animated=caps["animated"],
                humanoid=caps["humanoid"],
                bone_count=fit.get("bones"),
                clips=list(hit.get("clips") or []),
                modular_kit=caps["modular_kit"],
                extra={"source_id": hit.get("source_id"), "prep": (hit.get("prep") or {}).get("state")},
            )
        )
    return results


def search_polyhaven(
    query: str,
    *,
    asset_type: str = "model",
    limit: int = 10,
) -> list[AssetCandidate]:
    type_map = {"model": "models", "material": "textures", "hdri": "hdris", "all": "all"}
    ph_type = type_map.get(asset_type, "models")
    url = f"https://api.polyhaven.com/assets?t={quote(ph_type)}"
    payload = http_get_json(url)
    terms = [t.lower() for t in re.split(r"\s+", query.strip()) if t]
    matches: list[tuple[int, AssetCandidate]] = []
    for key, meta in payload.items():
        name = str(meta.get("name") or key)
        tags = " ".join(meta.get("tags") or [])
        cats = " ".join(meta.get("categories") or [])
        haystack = f"{key} {name} {tags} {cats}".lower()
        if terms and not all(t in haystack for t in terms):
            continue
        score = sum(2 if t in key.lower() or t in name.lower() else 1 for t in terms) if terms else 1
        kind_num = meta.get("type")
        inferred_type = {0: "hdri", 1: "material", 2: "model"}.get(kind_num, asset_type)
        caps = _infer_candidate_capabilities(haystack, inferred_type)
        matches.append(
            (
                score,
                AssetCandidate(
                    provider="polyhaven",
                    asset_id=key,
                    title=name,
                    asset_type=inferred_type,
                    spdx_license="CC0-1.0",
                    source_name="Poly Haven",
                    canonical_url=f"https://polyhaven.com/a/{key}",
                    ai_generated=False,
                    category=caps["category"],
                    rigged=caps["rigged"],
                    animated=caps["animated"],
                    humanoid=caps["humanoid"],
                    modular_kit=caps["modular_kit"],
                    extra={"categories": meta.get("categories") or [], "tags": meta.get("tags") or []},
                ),
            )
        )
    matches.sort(key=lambda pair: (-pair[0], pair[1].asset_id))
    return [c for _, c in matches[:limit]]


def search_ambientcg(
    query: str,
    *,
    asset_type: str = "material",
    limit: int = 10,
) -> list[AssetCandidate]:
    type_map = {"material": "Material", "hdri": "HDRI", "decal": "Decal", "model": "3DModel"}
    params: dict[str, str] = {"limit": str(limit), "include": "tagData"}
    if query:
        params["q"] = query
    if asset_type in type_map:
        params["type"] = type_map[asset_type]
    url = f"https://ambientcg.com/api/v2/full_json?{urlencode(params)}"
    payload = http_get_json(url)
    results: list[AssetCandidate] = []
    for item in payload.get("foundAssets", []):
        dt = (item.get("dataType") or "Material").lower()
        norm_type = "hdri" if dt == "hdri" else ("decal" if dt == "decal" else ("model" if "model" in dt else "material"))
        asset_id = item["assetId"]
        title = item.get("displayName") or asset_id
        caps = _infer_candidate_capabilities(f"{asset_id} {title}", norm_type)
        results.append(
            AssetCandidate(
                provider="ambientcg",
                asset_id=asset_id,
                title=title,
                asset_type=norm_type,
                spdx_license="CC0-1.0",
                source_name="ambientCG",
                canonical_url=f"https://ambientcg.com/view?id={asset_id}",
                ai_generated=False,
                category=caps["category"],
                modular_kit=caps["modular_kit"],
                extra={"dataType": item.get("dataType")},
            )
        )
    return results


def search_curated_packs(
    query: str,
    *,
    asset_type: str = "model",
    limit: int = 20,
) -> list[AssetCandidate]:
    terms = [t.lower() for t in re.split(r"\s+", query.strip()) if t]
    out: list[AssetCandidate] = []
    for pack in CURATED_OPEN_PACKS:
        if asset_type and asset_type != "all" and pack["asset_type"] != asset_type:
            continue
        hay = " ".join([
            pack["asset_id"],
            pack["title"],
            pack["category"],
            pack["source_name"],
            " ".join(pack["clips"]),
            json.dumps(pack.get("extra", {})),
        ]).lower()
        if terms and not all(t in hay for t in terms):
            continue
        out.append(
            AssetCandidate(
                provider="curated",
                asset_id=pack["asset_id"],
                title=pack["title"],
                asset_type=pack["asset_type"],
                spdx_license=pack["spdx_license"],
                source_name=pack["source_name"],
                canonical_url=pack["canonical_url"],
                ai_generated=False,
                category=pack["category"],
                rigged=pack["rigged"],
                animated=pack["animated"],
                humanoid=pack["humanoid"],
                bone_count=pack["bone_count"],
                clips=list(pack["clips"]),
                modular_kit=pack["modular_kit"],
                kit_grid_m=pack["kit_grid_m"],
                extra=dict(pack.get("extra", {})),
            )
        )
    return out[:limit]


def search_kenney_github(
    query: str,
    *,
    limit: int = 10,
) -> list[AssetCandidate]:
    url = "https://api.github.com/orgs/KenneyNL/repos?per_page=100&type=public"
    payload = http_get_json(url, headers={"Accept": "application/vnd.github+json"})
    terms = [t.lower() for t in re.split(r"\s+", query.strip()) if t]
    results: list[AssetCandidate] = []
    for repo in (payload if isinstance(payload, list) else []):
        name = str(repo.get("name") or "")
        desc = str(repo.get("description") or "")
        hay = f"{name} {desc}".lower()
        if terms and not all(t in hay for t in terms):
            continue
        spdx_raw = ((repo.get("license") or {}).get("spdx_id")) or "CC0-1.0"
        caps = _infer_candidate_capabilities(hay, "model")
        results.append(
            AssetCandidate(
                provider="kenney",
                asset_id=f"kenney:{name}",
                title=f"Kenney {name}" + (f" - {desc}" if desc else ""),
                asset_type="model",
                spdx_license=normalize_spdx(spdx_raw),
                source_name="KenneyNL GitHub",
                canonical_url=str(repo.get("html_url") or f"https://github.com/KenneyNL/{name}"),
                ai_generated=False,
                category=caps["category"],
                rigged=caps["rigged"],
                animated=caps["animated"],
                humanoid=caps["humanoid"],
                modular_kit=caps["modular_kit"],
                extra={"default_branch": repo.get("default_branch", "main")},
            )
        )
    return results[:limit]


def search_polypizza(
    query: str,
    *,
    api_key: str | None = None,
    limit: int = 10,
) -> list[AssetCandidate]:
    token = api_key or os.environ.get("POLY_PIZZA_API_KEY", "").strip()
    if not token:
        raise ValueError("Poly Pizza API v1.1 requires POLY_PIZZA_API_KEY env var or --api-key (never bypasses auth)")
    params = urlencode({"Keyword": query or "building", "License": "CC0", "Limit": str(min(limit, 32))})
    url = f"https://api.poly.pizza/v1.1/search?{params}"
    payload = http_get_json(url, headers={"x-auth-token": token, "Accept": "application/json"})
    results: list[AssetCandidate] = []
    for item in (payload.get("results") or payload.get("models") or []):
        mid = str(item.get("ID") or item.get("id") or "")
        title = str(item.get("Title") or item.get("title") or mid)
        lic = normalize_spdx(str(item.get("Licence") or item.get("License") or item.get("license") or "CC0-1.0"))
        caps = _infer_candidate_capabilities(f"{title} {item.get('Category', '')} {' '.join(item.get('Tags') or [])}", "model")
        results.append(
            AssetCandidate(
                provider="polypizza",
                asset_id=f"polypizza:{mid}",
                title=title,
                asset_type="model",
                spdx_license=lic,
                source_name="Poly Pizza",
                canonical_url=f"https://poly.pizza/m/{mid}",
                ai_generated=False,
                triangles=item.get("TriCount") or item.get("triangles"),
                category=caps["category"],
                rigged=caps["rigged"],
                animated=caps["animated"],
                humanoid=caps["humanoid"],
                modular_kit=caps["modular_kit"],
                extra={"creator": item.get("Creator") or item.get("creator")},
            )
        )
    return results[:limit]


def search_smithsonian(
    query: str,
    *,
    api_key: str | None = None,
    limit: int = 10,
) -> list[AssetCandidate]:
    key = api_key or os.environ.get("SI_OPENACCESS_API_KEY", "DEMO_KEY").strip()
    q_expr = f"({query}) AND online_media_type:3d" if query.strip() else "online_media_type:3d"
    params = urlencode({"q": q_expr, "rows": str(limit), "api_key": key})
    url = f"https://api.si.edu/openaccess/api/v1.0/search?{params}"
    payload = http_get_json(url)
    rows = ((payload.get("response") or {}).get("rows")) or []
    results: list[AssetCandidate] = []
    for row in rows:
        content = row.get("content") or {}
        dnr = content.get("descriptiveNonRepeating") or {}
        usage = dnr.get("metadata_usage") or {}
        if str(usage.get("access") or "").strip().upper() != "CC0":
            continue
        media_items = ((dnr.get("online_media") or {}).get("media")) or []
        if media_items:
            cc0_media = [
                m for m in media_items
                if str(((m.get("usage") or {}).get("access")) or "").strip().upper() == "CC0"
            ]
            if not cc0_media:
                continue
        rid = str(row.get("id") or "")
        title = str(row.get("title") or rid)
        caps = _infer_candidate_capabilities(title, "model")
        results.append(
            AssetCandidate(
                provider="smithsonian",
                asset_id=f"smithsonian:{rid}",
                title=title,
                asset_type="model",
                spdx_license="CC0-1.0",
                source_name="Smithsonian Open Access 3D",
                canonical_url=str(dnr.get("record_link") or f"https://3d.si.edu/object/{rid}"),
                ai_generated=False,
                category=caps["category"],
                modular_kit=caps["modular_kit"],
                extra={"trademark_note": "Strip any Smithsonian institutional logos/marks before shipping"},
            )
        )
    return results[:limit]


def search_sketchfab(
    query: str,
    *,
    api_key: str | None = None,
    limit: int = 10,
) -> list[AssetCandidate]:
    token = api_key or os.environ.get("SKETCHFAB_API_TOKEN", "").strip()
    if not token:
        raise ValueError("Sketchfab API v3 requires SKETCHFAB_API_TOKEN env var or --api-key (never bypasses auth)")
    params = urlencode({"type": "models", "downloadable": "true", "license": "cc0", "q": query or "", "count": str(limit)})
    url = f"https://api.sketchfab.com/v3/search?{params}"
    payload = http_get_json(url, headers={"Authorization": f"Token {token}", "Accept": "application/json"})
    results: list[AssetCandidate] = []
    for item in payload.get("results") or []:
        uid = str(item.get("uid") or "")
        name = str(item.get("name") or uid)
        user = str(((item.get("user") or {}).get("username")) or "")
        desc = str(item.get("description") or "")
        if check_ripped_or_fan_only_ip(texts=[name, user, desc]):
            continue
        lic_slug = str(((item.get("license") or {}).get("slug")) or "cc0")
        spdx = "CC0-1.0" if lic_slug == "cc0" else normalize_spdx(lic_slug)
        anim_count = int(item.get("animationCount") or 0)
        caps = _infer_candidate_capabilities(f"{name} {desc}", "model")
        results.append(
            AssetCandidate(
                provider="sketchfab",
                asset_id=f"sketchfab:{uid}",
                title=name,
                asset_type="model",
                spdx_license=spdx,
                source_name="Sketchfab API v3",
                canonical_url=str(item.get("viewerUrl") or f"https://sketchfab.com/3d-models/{uid}"),
                ai_generated=False,
                triangles=item.get("faceCount"),
                category=caps["category"],
                rigged=caps["rigged"] or anim_count > 0,
                animated=anim_count > 0 or caps["animated"],
                humanoid=caps["humanoid"],
                modular_kit=caps["modular_kit"],
                extra={
                    "author": user,
                    "animation_count": anim_count,
                    "requires_human_ripped_ip_review": True,
                },
            )
        )
    return results[:limit]


def filter_candidates(
    candidates: list[AssetCandidate],
    *,
    console_safe: bool = False,
    allow_ai: bool = False,
    rigged: bool = False,
    animated: bool = False,
    humanoid: bool = False,
    modular_kit: bool = False,
    category: str | None = None,
    max_tris: int | None = None,
    license_filter: str | None = None,
) -> list[AssetCandidate]:
    out: list[AssetCandidate] = []
    norm_lic_filter = normalize_spdx(license_filter) if license_filter else None
    for c in candidates:
        if not classify_license(c.spdx_license, console_safe=console_safe).allowed:
            continue
        if not allow_ai and c.ai_generated:
            continue
        if check_ripped_or_fan_only_ip(texts=[c.asset_id, c.title, c.source_name, c.canonical_url]):
            continue
        if norm_lic_filter and normalize_spdx(c.spdx_license) != norm_lic_filter:
            continue
        if rigged and not c.rigged:
            continue
        if animated and not c.animated:
            continue
        if humanoid and not c.humanoid:
            continue
        if modular_kit and not c.modular_kit:
            continue
        if category and c.category.lower() != category.lower():
            continue
        if max_tris is not None and c.triangles is not None and c.triangles > max_tris:
            continue
        out.append(c)
    return out


def manifest_paths(project_root: Path) -> tuple[Path, Path]:
    manifest_file = project_root / "game/assets/manifest.spdx.json"
    notices_file = project_root / "game/THIRD_PARTY_NOTICES.txt"
    return manifest_file, notices_file


def load_manifest(manifest_file: Path) -> dict[str, Any]:
    if manifest_file.is_file():
        return json.loads(manifest_file.read_text(encoding="utf-8"))
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_by": "scripts/asset_pipeline.py",
        "assets": [],
    }


def save_manifest_and_notices(project_root: Path, manifest: dict[str, Any]) -> tuple[Path, Path]:
    manifest_file, notices_file = manifest_paths(project_root)
    manifest_file.parent.mkdir(parents=True, exist_ok=True)
    notices_file.parent.mkdir(parents=True, exist_ok=True)

    tmp_manifest = manifest_file.with_suffix(".json.tmp")
    tmp_manifest.write_text(json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    tmp_manifest.replace(manifest_file)

    lines = [
        "THIRD-PARTY ASSET NOTICES",
        "=========================",
        "Auto-generated by scripts/asset_pipeline.py from game/assets/manifest.spdx.json.",
        "Includes all ingested external assets, SPDX licenses, attributions, and modification notices.",
        "",
    ]
    for entry in manifest.get("assets", []):
        spdx = entry.get("spdx_license", "UNKNOWN")
        decision = classify_license(spdx)
        if not decision.requires_attribution and not entry.get("author_attribution"):
            continue
        lines.append(f"- Asset: {entry.get('title') or entry.get('asset_id')} ({entry.get('asset_id')})")
        lines.append(f"  License: {spdx} (Tier {decision.tier}; scope: {entry.get('redistribution_scope', 'open_ok')})")
        if entry.get("author_attribution"):
            lines.append(f"  Credit: {entry['author_attribution']}")
        if entry.get("canonical_url"):
            lines.append(f"  Source: {entry['canonical_url']}")
        if entry.get("modified"):
            lines.append("  Changes: Adapted/normalized for target game engine and art direction.")
        lines.append("")

    tmp_notices = notices_file.with_suffix(".txt.tmp")
    tmp_notices.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    tmp_notices.replace(notices_file)
    return manifest_file, notices_file


def build_director_legal_flag(entry: dict[str, Any]) -> dict[str, Any]:
    spdx = normalize_spdx(entry.get("spdx_license"))
    decision = classify_license(spdx)
    provider = str(entry.get("provider") or "").strip().lower()
    source_portal = str(entry.get("source_portal") or provider or "Unknown").strip()
    canonical_url = str(entry.get("canonical_url") or "").strip()
    ai_generated = bool(entry.get("ai_generated")) or spdx == "LicenseRef-Studio-AI-Generated"
    generator_model = str(entry.get("generator_model") or "").strip()
    trademark_notes = str(entry.get("trademark_or_rfn_notes") or "").strip()
    author = str(entry.get("author_attribution") or "").strip()

    portal_hay = f"{provider} {source_portal} {canonical_url}".lower()
    is_ugc_portal = any(tok in portal_hay for tok in UGC_REVIEW_PORTALS)

    must_abide: list[str] = []
    repercussions: list[str] = []
    review_reasons: list[str] = []

    if not decision.allowed or decision.tier == 5:
        legal_status = "BLOCKED_ILLEGAL_OR_NONCOMMERCIAL"
        can_scrape_note = "BLOCKED: Do not pull, stage, or ship this asset under commercial terms."
        can_redesign = False
        redesign_note = (
            "NO — editing, repainting, or remodeling an unlicensed, non-commercial (NC), no-derivatives (ND), "
            "or ripped/datamined mesh is still an infringing derivative work. Build original geometry inspired by art style only."
        )
        must_abide.append("Quarantine and remove asset immediately; replace with Tier 0-4 clean-licensed or original asset.")
        repercussions.extend(
            [
                "Copyright infringement liability, DMCA takedown, and storefront delisting (Steam/App Store/Google Play/console).",
                "Copyleft contamination risk if GPL/CC-BY-SA assets are merged into proprietary game builds.",
            ]
        )
        review_reasons.append(f"Tier 5 blocked license ({spdx})")
    elif ai_generated:
        legal_status = "AI_GENERATED_DISCLOSURE_AND_VENDOR_TOS_REQUIRED"
        can_scrape_note = f"AI-generated via '{generator_model or 'UNSPECIFIED'}' (not scraped from a third-party catalog)."
        can_redesign = True
        redesign_note = (
            "YES — retopology, delighting, rigging, and art-direction edits in Blender are required for quality AND "
            "necessary to document human authorship under USCO Part 2 / Thaler."
        )
        must_abide.extend(
            [
                f"Abide by vendor commercial Terms of Service / model license for '{generator_model or 'UNSPECIFIED'}' (e.g., Tencent Cloud International HY 3D Global ToS & DPSA for hy-3d-3.6).",
                "Record human edits in game/compliance/human_authorship_ledger.json (USCO Part 2 — raw unedited AI outputs are not US-copyrightable).",
                "Include Steam Jan 16, 2026 Pre-Generated AI store disclosure and EU AI Act Art. 50 C2PA provenance metadata.",
            ]
        )
        adv, rev_reason = o1.check_dinov3_weapon_advisory(generator_model, vp.canonical_model_id)
        if adv and rev_reason:
            must_abide.append(adv)
            review_reasons.append(rev_reason)
        repercussions.extend(
            [
                "EU AI Act Art. 99(4) administrative fines up to EUR 15,000,000 or 3% of global annual turnover for missing synthetic-content marking/disclosure.",
                "Storefront rejection/suspension on Steam, Apple, Google Play, or itch.io for undisclosed shipping AI assets.",
                "Loss of US copyright enforceability on purely prompt-generated assets lacking documented human authorship.",
            ]
        )
        review_reasons.append(f"AI-generated asset ({generator_model or 'unspecified'}) requires storefront & EU AI Act Art. 50 disclosure verification")
    elif decision.tier == 0:
        legal_status = "FIRST_PARTY_ORIGINAL_CLEAR"
        can_scrape_note = "First-party studio original asset (no external scraping)."
        can_redesign = True
        redesign_note = "YES — full first-party modification and commercial shipping rights."
        must_abide.append("Maintain internal ownership records for contractors/contributors if applicable.")
        repercussions.append("Verify contractor IP assignment agreements before commercial launch.")
    elif decision.tier == 1:
        legal_status = "CC0_PUBLIC_DOMAIN_FREE_TO_REDESIGN"
        can_scrape_note = f"YES — legally pulled via sanctioned API/Git/bulk channel ({source_portal}) under {spdx}."
        can_redesign = True
        redesign_note = (
            "YES — CC0/Public Domain waives copyright so you may legally redesign, retexture, kitbash, and ship commercially without attribution. "
            "CC0 §4 does NOT waive trademarks, government insignia (e.g., NASA/Smithsonian logos), patents, or publicity rights — strip all logos/marks."
        )
        must_abide.append("Strip any embedded third-party trademarks, brand logos, or institutional seals before shipping (CC0 §4).")
        repercussions.append("Trademark infringement or 14 CFR Part 1221 violation if unstripped logos/insignia remain on textures or meshes.")
    elif decision.tier == 2:
        legal_status = "PERMISSIVE_LICENSE_ABIDE_BY_ATTRIBUTION"
        can_scrape_note = f"YES — legally pulled via sanctioned channel ({source_portal}) under permissive {spdx}."
        can_redesign = True
        redesign_note = (
            f"YES — {spdx} permits commercial modification and redesign as long as you preserve required copyright/license notices."
        )
        must_abide.extend(
            [
                f"Retain copyright/license notice for '{author or entry.get('asset_id')}' in game/THIRD_PARTY_NOTICES.txt and the in-game Legal/Credits screen.",
                "For OFL-1.1 fonts: do not resell the font file standalone.",
            ]
        )
        repercussions.append(f"Breach of {spdx} license conditions (automatic termination of rights) if required copyright/NOTICE text is omitted from shipped builds.")
    elif decision.tier == 3:
        legal_status = "COMPILED_GAME_EULA_MUST_AGREE_AND_ABIDE"
        can_scrape_note = f"Sanctioned commercial/EULA source ({source_portal}) under {spdx}; owner must hold/accept the vendor EULA or license sheet."
        can_redesign = True
        redesign_note = (
            f"YES for compiled game use ONLY — {spdx} permits adapting/retexturing inside compiled game builds, "
            "but strictly forbids redistributing raw or modified standalone asset files publicly, training AI models, or reselling VRoid meshes as a character-creator service."
        )
        must_abide.extend(
            [
                f"Agree to and abide by {spdx} compiled-game-only EULA (pack into compiled engine archives .pck/.pak/.bank; NEVER commit raw files to a public repo or mod SDK).",
                "Do NOT use Tier 3 assets for AI/ML dataset training.",
            ]
        )
        if decision.requires_attribution:
            must_abide.append(f"Include mandatory {spdx} credit/logo notice ('{author or 'see license-terms'}') in THIRD_PARTY_NOTICES.txt and in-game credits.")
        if spdx == "LicenseRef-VRoid-Studio-Preset":
            must_abide.append("Do NOT ship a character-creator / avatar-resale service built on VRoid Studio preset meshes.")
        repercussions.extend(
            [
                "Breach of EULA/license-sheet and copyright liability if raw Tier 3 files are redistributed outside compiled game builds.",
                "Contract termination / takedown if corporate vs individual tier, content-rating flags (VRM/VN3), or VRoid character-creator prohibitions are violated.",
            ]
        )
        review_reasons.append(f"Tier 3 compiled-game-only EULA ({spdx}) requires owner agreement & policy_analyst verification")
    else:
        legal_status = "CONDITIONAL_LICENSE_CURE_REQUIRED"
        can_scrape_note = f"YES — sanctioned source ({source_portal}) under conditional {spdx}; requires mandatory compliance cures."
        can_redesign = True
        redesign_note = (
            f"YES with mandatory legal/technical cures — under {spdx} you may modify/redesign, but MUST credit the author, link the license, state changes were made, "
            "and satisfy console DRM/TPM rules (CC-BY-4.0 §2(a)(5)(B)) or rename OpenType name tables (OFL-1.1-RFN)."
        )
        if spdx.startswith("CC-BY-"):
            must_abide.extend(
                [
                    f"Credit author '{author or 'UNKNOWN'}' + source URL + '{spdx}' license link + 'modified' indicator in THIRD_PARTY_NOTICES.txt and in-game credits.",
                    "CONSOLE WARNING: Obtain policy_analyst / counsel sign-off or creator TPM waiver before shipping on DRM-locked consoles (PS5/Xbox/Switch) due to CC-BY-4.0 §2(a)(5)(B).",
                ]
            )
            repercussions.append("Automatic CC-BY license termination upon omission of attribution/modification notice or unauthorized Effective Technological Measures (console DRM).")
        else:
            must_abide.append("OFL-1.1-RFN: Rename OpenType name IDs 1, 3, 4, 6, 16, 21 before shipping any subsetted or modified font (verify via narrative_l10n_pipeline.py audit-font-rfn).")
            repercussions.append("OFL-1.1 Reserved Font Name violation if modified font retains the original reserved name.")
        review_reasons.append(f"Tier 4 conditional license ({spdx}) requires compliance cure & policy_analyst sign-off")

    if is_ugc_portal:
        must_abide.append(
            f"UGC ANTI-LAUNDERING CHECK ({source_portal}): Verify uploader portfolio and mesh/texture origin to confirm asset is not a ripped AAA/anime model mislabeled as CC0."
        )
        repercussions.append("Third-party IP infringement / DMCA liability if a UGC uploader laundered ripped game assets under a false CC0 tag (CC0 §4b provides zero warranty).")
        review_reasons.append(f"UGC portal source ({source_portal}) requires anti-laundering ripped-IP verification")

    if trademark_notes:
        must_abide.append(f"Trademark/RFN note to clear before ship: {trademark_notes}")
        review_reasons.append("Asset carries explicit trademark_or_rfn_notes requiring verification before release")

    return {
        "asset_id": str(entry.get("asset_id") or ""),
        "title": str(entry.get("title") or entry.get("asset_id") or ""),
        "source_portal": source_portal,
        "canonical_url": canonical_url,
        "spdx_license": spdx,
        "license_tier": decision.tier,
        "ai_generated": ai_generated,
        "generator_model": generator_model,
        "legal_status": legal_status,
        "can_legally_scrape_or_pull": decision.allowed,
        "scrape_and_pull_assessment": can_scrape_note,
        "can_legally_redesign": can_redesign,
        "redesign_assessment": redesign_note,
        "must_agree_or_abide_by": must_abide,
        "legal_repercussions_if_ignored": repercussions,
        "requires_policy_analyst_review": len(review_reasons) > 0,
        "policy_analyst_review_reasons": review_reasons,
    }


def format_director_legal_alert_stderr(flag: dict[str, Any]) -> str:
    review_tag = "POLICY_ANALYST REVIEW REQUIRED" if flag["requires_policy_analyst_review"] else "STANDARD CLEARANCE"
    lines = [
        f"[DIRECTOR LEGAL DISCLOSURE | {review_tag}] {flag['asset_id']} ({flag['spdx_license']}, Tier {flag['license_tier']})",
        f"  Source   : {flag['source_portal']} | {flag['canonical_url'] or 'local'}",
        f"  Status   : {flag['legal_status']}",
        f"  Redesign : {'ALLOWED' if flag['can_legally_redesign'] else 'BLOCKED'} — {flag['redesign_assessment']}",
    ]
    for item in flag.get("must_agree_or_abide_by") or []:
        lines.append(f"  Abide By : {item}")
    for risk in flag.get("legal_repercussions_if_ignored") or []:
        lines.append(f"  Risk     : {risk}")
    return "\n".join(lines)


def generate_director_legal_brief(project_root: Path) -> dict[str, Any]:
    manifest_file = manifest_paths(project_root)[0]
    vis_file = project_root / "game/assets/visual_provenance.json"

    flags: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    if manifest_file.is_file():
        manifest = load_manifest(manifest_file)
        for entry in manifest.get("assets", []):
            flag = build_director_legal_flag(entry)
            flags.append(flag)
            seen_ids.add(flag["asset_id"])

    for rec in o1.collect_provenance_records(project_root, vis_file, vp._load_provenance_records):
        aid = str(rec.get("asset_id") or "")
        if aid in seen_ids:
            continue
        synthetic_entry = {
            "asset_id": aid,
            "title": aid,
            "provider": "visual_ai",
            "source_portal": f"Visual AI ({rec.get('generator_model') or 'unknown'})",
            "canonical_url": str(rec.get("path") or ""),
            "spdx_license": "LicenseRef-Studio-AI-Generated",
            "ai_generated": True,
            "generator_model": str(rec.get("generator_model") or ""),
            "author_attribution": str(rec.get("generator_model") or ""),
            "trademark_or_rfn_notes": "" if rec.get("c2pa_signed") else "Missing C2PA signature flag in visual provenance (EU AI Act Art. 50)",
        }
        flags.append(build_director_legal_flag(synthetic_entry))
        seen_ids.add(aid)

    needs_review = [f for f in flags if f["requires_policy_analyst_review"]]
    blocked = [f for f in flags if not f["can_legally_scrape_or_pull"]]

    md_lines = [
        "## Project Director Asset & Legal Disclosure (`asset_scraper` + `policy_analyst`)",
        "",
        f"- **Total External / AI Assets Tracked:** {len(flags)}",
        f"- **Requires `policy_analyst` / Director Review:** {len(needs_review)}",
        f"- **Blocked / Disallowed Assets:** {len(blocked)}",
        "",
    ]
    if not flags:
        md_lines.append("No external or AI-generated assets are currently tracked in `game/assets/manifest.spdx.json` or `game/assets/visual_provenance.json`.")
    else:
        md_lines.extend(
            [
                "| Asset ID | Source | License (Tier) | Redesign Legal? | Status | `policy_analyst` Review? |",
                "|---|---|---|---|---|---|",
            ]
        )
        for f in flags:
            redesign_str = "Yes" if f["can_legally_redesign"] else "NO (Blocked)"
            review_str = "YES" if f["requires_policy_analyst_review"] else "Standard"
            src_disp = f"{f['source_portal']}" + (f" ({f['generator_model']})" if f["generator_model"] else "")
            md_lines.append(
                f"| `{f['asset_id']}` | {src_disp} | `{f['spdx_license']}` (T{f['license_tier']}) | {redesign_str} | `{f['legal_status']}` | {review_str} |"
            )
        md_lines.extend(["", "### Director Legal Obligations & Repercussions"])
        for f in flags:
            md_lines.append(f"- **`{f['asset_id']}`** (`{f['spdx_license']}`, {f['source_portal']}):")
            md_lines.append(f"  - **Pull / Scrape Legality:** {f['scrape_and_pull_assessment']}")
            md_lines.append(f"  - **Redesign Legality:** {f['redesign_assessment']}")
            for item in f["must_agree_or_abide_by"]:
                md_lines.append(f"  - **Must Agree / Abide By:** {item}")
            for risk in f["legal_repercussions_if_ignored"]:
                md_lines.append(f"  - **Legal Repercussion If Ignored:** {risk}")
            if f["policy_analyst_review_reasons"]:
                md_lines.append(f"  - **`policy_analyst` Triggers:** {'; '.join(f['policy_analyst_review_reasons'])}")

    return {
        "schema_version": SCHEMA_VERSION,
        "total_assets": len(flags),
        "review_required_count": len(needs_review),
        "blocked_count": len(blocked),
        "assets": flags,
        "markdown": "\n".join(md_lines) + "\n",
    }


def upsert_manifest_entry(manifest: dict[str, Any], entry: dict[str, Any]) -> None:
    assets: list[dict[str, Any]] = manifest.setdefault("assets", [])
    for idx, existing in enumerate(assets):
        if existing.get("asset_id") == entry.get("asset_id") and existing.get("provider") == entry.get("provider"):
            merged_derived = list(existing.get("derived_outputs", []))
            seen = {d["path"] for d in merged_derived}
            for item in entry.get("derived_outputs", []):
                if item["path"] not in seen:
                    merged_derived.append(item)
                    seen.add(item["path"])
            entry["derived_outputs"] = merged_derived
            assets[idx] = entry
            return
    assets.append(entry)


def stage_dir_for(project_root: Path, engine: str, asset_type: str, folder_name: str, provider: str) -> Path:
    profile = ENGINE_PROFILES[engine]
    base = project_root / profile["assets_root"]
    kind_folder = profile["folders"].get(asset_type, profile["folders"]["other"])
    if engine == "unity":
        return base / slugify_pascal(provider) / kind_folder / folder_name
    if engine == "unreal":
        return base / slugify_pascal(provider) / kind_folder / folder_name
    return base / kind_folder / folder_name


def write_engine_sidecar(
    stage_dir: Path,
    *,
    engine: str,
    asset_id: str,
    provider: str,
    asset_type: str,
    spdx_license: str,
    raw_sha256: str,
    staged_files: list[dict[str, Any]],
    extra_notes: dict[str, Any] | None = None,
) -> Path:
    profile = ENGINE_PROFILES[engine]
    sidecar = {
        "schema_version": SCHEMA_VERSION,
        "engine": engine,
        "engine_name": profile["name"],
        "asset_id": asset_id,
        "provider": provider,
        "asset_type": asset_type,
        "spdx_license": spdx_license,
        "raw_sha256": raw_sha256,
        "normal_convention": profile["normal_convention"],
        "scale_unit": profile["scale_unit"],
        "collision_convention": profile["collision_convention"],
        "channel_packing": profile["channel_packing"],
        "files": staged_files,
        "notes": extra_notes or {},
    }
    sidecar_path = stage_dir / ".asset_import.json"
    sidecar_path.write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
    return sidecar_path


def copy_quarantined_to_engine(
    quarantined_files: list[Path],
    *,
    project_root: Path,
    engine: str,
    asset_type: str,
    asset_id: str,
    provider: str,
    target_name: str | None = None,
    rename_primary: bool = False,
    quarantine_root: Path | None = None,
) -> tuple[Path, list[dict[str, Any]]]:
    raw_label = target_name or asset_id.split(":")[-1]
    folder_name = format_asset_name(raw_label, engine, asset_type)
    stage_dir = stage_dir_for(project_root, engine, asset_type, folder_name, provider)
    stage_dir.mkdir(parents=True, exist_ok=True)

    staged_records: list[dict[str, Any]] = []
    normal_skip_token = "normalgl" if engine == "unreal" else "normaldx"

    for src in quarantined_files:
        if src.suffix.lower() == ".zip":
            with zipfile.ZipFile(src, "r") as zf:
                remaining_budget = MAX_ZIP_TOTAL_BYTES
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    _validate_zip_member(member)
                    member_name = Path(member.filename).name
                    if not member_name or member_name.startswith("."):
                        continue
                    lower_name = member_name.lower()
                    if normal_skip_token in lower_name:
                        continue
                    if lower_name.endswith((".usdc", ".mtlx", ".sbsar")) and engine != "unreal":
                        continue
                    payload = _read_zip_member_bounded(zf, member, remaining_budget)
                    remaining_budget -= len(payload)
                    dest = stage_dir / member_name
                    dest.write_bytes(payload)
                    rel = dest.relative_to(project_root).as_posix()
                    staged_records.append(
                        {"path": rel, "sha256": sha256_file(dest), "engine": engine, "source_file": src.name}
                    )
            continue

        rel_sub = src.relative_to(quarantine_root) if quarantine_root and src.is_relative_to(quarantine_root) else Path(src.name)
        if rename_primary and rel_sub.parent == Path(".") and src.suffix.lower() in {".glb", ".gltf", ".fbx", ".obj", ".usd", ".usdz", ".vrm"}:
            if src.suffix.lower() != ".gltf":
                rel_sub = Path(f"{folder_name}{src.suffix.lower()}")
        dest = stage_dir / rel_sub
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        rel = dest.relative_to(project_root).as_posix()
        staged_records.append(
            {"path": rel, "sha256": sha256_file(dest), "engine": engine, "source_file": rel_sub.as_posix()}
        )

    return stage_dir, staged_records


def _inspect_staged_3d_files(
    staged_records: list[dict[str, Any]],
    *,
    project_root: Path,
    engine: str,
    entity_type: str = "corporation",
    project_has_violence: bool = False,
    project_has_sexual: bool = False,
    project_has_political: bool = False,
) -> dict[str, Any] | None:
    for rec in staged_records:
        fpath = project_root / rec["path"]
        if fpath.suffix.lower() not in (".glb", ".gltf", ".vrm") or not fpath.is_file():
            continue
        info = akr.inspect_3d_asset(
            fpath,
            engine=engine,
            vrm_entity_type=entity_type,
            project_has_violence=project_has_violence,
            project_has_sexual=project_has_sexual,
            project_has_political=project_has_political,
        )
        if info.get("is_gltf"):
            return info
    return None


def _collect_pack_readmes(files: list[Path]) -> list[str]:
    texts: list[str] = []
    for p in files:
        if p.suffix.lower() in (".txt", ".md") and p.is_file() and p.stat().st_size <= 256_000:
            try:
                texts.append(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                pass
        elif p.suffix.lower() == ".zip" and p.is_file():
            try:
                with zipfile.ZipFile(p, "r") as zf:
                    for m in zf.infolist():
                        if not m.is_dir() and Path(m.filename).suffix.lower() in (".txt", ".md") and m.file_size <= 256_000:
                            texts.append(zf.read(m).decode("utf-8", errors="replace"))
            except zipfile.BadZipFile:
                pass
    return texts


def _collect_all_filenames(files: list[Path]) -> list[str]:
    names: list[str] = []
    for p in files:
        names.append(p.name)
        if p.suffix.lower() == ".zip" and p.is_file():
            try:
                with zipfile.ZipFile(p, "r") as zf:
                    for m in zf.infolist():
                        if not m.is_dir():
                            names.append(m.filename)
            except zipfile.BadZipFile:
                pass
    return names


def _build_rig_animation_payload(rig_meta: dict[str, Any]) -> dict[str, Any]:
    return {
        "rigged": rig_meta["rigged"],
        "animated": rig_meta["animated"],
        "humanoid": rig_meta["humanoid"],
        "skeleton_profile": rig_meta["skeleton_profile"],
        "bone_count": rig_meta["bone_count"],
        "bone_map": rig_meta["bone_map"],
        "clips": rig_meta["clips"],
        "arkit52_count": rig_meta["arkit52_count"],
        "arkit52_present": rig_meta["arkit52_present"],
        "detected_kit_grid_m": rig_meta["detected_kit_grid_m"],
        "rig_validation": rig_meta["rig_validation"],
    }


def _finalize_manifest_entry(
    project_root: Path,
    entry: dict[str, Any],
    *,
    rig_meta: dict[str, Any] | None = None,
    rig_animation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if rig_meta is not None:
        entry["rig_animation"] = rig_animation if rig_animation is not None else _build_rig_animation_payload(rig_meta)
        entry["triangles"] = rig_meta["triangles"]
    entry["director_legal_flag"] = build_director_legal_flag(entry)
    manifest = load_manifest(manifest_paths(project_root)[0])
    upsert_manifest_entry(manifest, entry)
    save_manifest_and_notices(project_root, manifest)
    return entry


def fetch_patch_asset(
    asset_id: str,
    *,
    project_root: Path,
    engine: str,
    variant: str = "web",
    all_lods: bool = False,
    console_safe: bool = False,
    allow_ai: bool = False,
    target_name: str | None = None,
) -> dict[str, Any]:
    detail_url = f"https://patch.gg/api/v1/assets/{quote(asset_id, safe='')}"
    detail = http_get_json(detail_url)
    rip_hits = check_ripped_or_fan_only_ip(
        texts=[
            asset_id,
            str(detail.get("title") or ""),
            str((detail.get("source") or {}).get("name") or ""),
            str((detail.get("source") or {}).get("url") or ""),
            str(detail.get("credit") or ""),
        ]
    )
    if rip_hits:
        raise ValueError(f"Asset '{asset_id}' blocked by Tier 5 IP/Rip Red-List: {'; '.join(rip_hits)}")
    spdx = normalize_spdx((detail.get("license") or {}).get("spdx"))
    decision = classify_license(spdx, console_safe=console_safe)
    if not decision.allowed:
        raise ValueError(decision.reason)
    if detail.get("ai"):
        if not allow_ai:
            raise ValueError(f"Asset '{asset_id}' is flagged ai=true; pass --allow-ai after owner/policy_analyst approval.")
        ai_model = str(detail.get("ai_model") or "")
        if is_blocked_ai_generator(ai_model):
            raise ValueError(f"Asset '{asset_id}' uses blocked non-commercial/litigated AI generator '{ai_model}'.")

    variants = detail.get("variants") or []
    selected: list[dict[str, Any]] = []
    if all_lods:
        selected = [v for v in variants if v.get("name") in {"web", "web-lod1", "web-lod2"} or v.get("name") == variant]
    else:
        for v in variants:
            if v.get("name") == variant:
                selected = [v]
                break
        if not selected and variants:
            picked_name = (detail.get("picked") or {}).get("variant")
            selected = [v for v in variants if v.get("name") == picked_name] or [variants[0]]

    if not selected:
        raise ValueError(f"No downloadable variants found for Patch asset '{asset_id}'")

    asset_type = detail.get("type") or "model"
    quarantine_dir = project_root / "assets_quarantine" / "patch" / slugify_snake(asset_id)
    quarantined_files: list[Path] = []
    raw_hashes: list[str] = []
    download_uris: list[str] = []

    for var in selected:
        for fmeta in var.get("files") or []:
            furl = fmeta["url"]
            fname = fmeta["name"]
            expected_sha = fmeta.get("sha256")
            dest = quarantine_dir / fname
            actual_sha, _ = download_file(furl, dest, expected_sha256=expected_sha)
            quarantined_files.append(dest)
            raw_hashes.append(actual_sha)
            download_uris.append(furl)

    stage_dir, staged_records = copy_quarantined_to_engine(
        quarantined_files,
        project_root=project_root,
        engine=engine,
        asset_type=asset_type,
        asset_id=asset_id,
        provider="patch",
        target_name=target_name,
        rename_primary=bool(target_name or engine == "unreal"),
    )

    rig_meta = _inspect_staged_3d_files(staged_records, project_root=project_root, engine=engine)
    caps_inferred = _infer_candidate_capabilities(
        f"{asset_id} {detail.get('title') or ''}",
        asset_type,
        list(detail.get("capabilities") or []),
    )

    primary_sha = raw_hashes[0]
    sidecar_notes: dict[str, Any] = {
        "facts": detail.get("facts") or {},
        "capabilities": detail.get("capabilities") or [],
        "upstream_source": (detail.get("source") or {}).get("url"),
    }
    if rig_meta is not None:
        sidecar_notes["rig_animation"] = _build_rig_animation_payload(rig_meta)
    write_engine_sidecar(
        stage_dir,
        engine=engine,
        asset_id=asset_id,
        provider="patch",
        asset_type=asset_type,
        spdx_license=decision.spdx,
        raw_sha256=primary_sha,
        staged_files=staged_records,
        extra_notes=sidecar_notes,
    )

    canonical_url = (detail.get("source") or {}).get("url") or detail_url
    license_snapshot_sha = compute_license_snapshot_sha256(
        provider="patch",
        spdx=decision.spdx,
        canonical_url=canonical_url,
        snapshot_text=json.dumps(detail.get("license") or {"spdx": decision.spdx}, sort_keys=True),
    )
    entry: dict[str, Any] = {
        "asset_id": asset_id,
        "provider": "patch",
        "source_portal": (detail.get("source") or {}).get("name") or "Patch Asset Library",
        "title": detail.get("title") or asset_id,
        "asset_type": asset_type,
        "category": caps_inferred["category"],
        "canonical_url": canonical_url,
        "download_uris": download_uris,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_sha256": primary_sha,
        "quarantine_files": [p.relative_to(project_root).as_posix() for p in quarantined_files],
        "spdx_license": decision.spdx,
        "license_tier": decision.tier,
        "license_snapshot_sha256": license_snapshot_sha,
        "author_attribution": detail.get("credit") or ", ".join(detail.get("creators") or []),
        "trademark_or_rfn_notes": "",
        "ai_generated": bool(detail.get("ai", False)),
        "generator_model": str(detail.get("ai_model") or ""),
        "redistribution_scope": decision.redistribution_scope,
        "modified": False,
        "rigged": rig_meta["rigged"] if rig_meta else caps_inferred["rigged"],
        "animated": rig_meta["animated"] if rig_meta else caps_inferred["animated"],
        "humanoid": rig_meta["humanoid"] if rig_meta else caps_inferred["humanoid"],
        "modular_kit": caps_inferred["modular_kit"],
        "kit_grid_m": rig_meta["detected_kit_grid_m"] if rig_meta else None,
        "derived_outputs": staged_records,
    }
    return _finalize_manifest_entry(project_root, entry, rig_meta=rig_meta, rig_animation=sidecar_notes.get("rig_animation"))


def fetch_polyhaven_asset(
    asset_id: str,
    *,
    project_root: Path,
    engine: str,
    resolution: str = "1k",
    fmt: str = "auto",
    target_name: str | None = None,
) -> dict[str, Any]:
    info = http_get_json(f"https://api.polyhaven.com/info/{quote(asset_id)}")
    files = http_get_json(f"https://api.polyhaven.com/files/{quote(asset_id)}")
    kind_num = info.get("type")
    asset_type = {0: "hdri", 1: "material", 2: "model"}.get(kind_num, "model")

    quarantine_dir = project_root / "assets_quarantine" / "polyhaven" / slugify_snake(asset_id)
    quarantined_files: list[Path] = []
    raw_hashes: list[str] = []
    download_uris: list[str] = []

    if asset_type == "model":
        chosen_fmt = fmt
        if chosen_fmt == "auto":
            chosen_fmt = "gltf" if "gltf" in files else ("fbx" if "fbx" in files else next(iter(files)))
        if chosen_fmt not in files:
            raise ValueError(f"Format '{chosen_fmt}' not available for Poly Haven asset '{asset_id}' (available: {list(files)})")
        res_block = files[chosen_fmt].get(resolution) or next(iter(files[chosen_fmt].values()))
        inner = res_block.get(chosen_fmt) or next(iter(res_block.values()))
        main_url = inner["url"]
        main_name = Path(urlparse(main_url).path).name
        main_dest = quarantine_dir / main_name
        sha, _ = download_file(main_url, main_dest, expected_md5=inner.get("md5"))
        quarantined_files.append(main_dest)
        raw_hashes.append(sha)
        download_uris.append(main_url)
        for rel_inc, inc_meta in (inner.get("include") or {}).items():
            inc_dest = quarantine_dir / rel_inc
            inc_sha, _ = download_file(inc_meta["url"], inc_dest, expected_md5=inc_meta.get("md5"))
            quarantined_files.append(inc_dest)
            raw_hashes.append(inc_sha)
            download_uris.append(inc_meta["url"])
    elif asset_type == "hdri":
        hdri_block = files.get("hdri", {}).get(resolution) or next(iter(files.get("hdri", {}).values()))
        inner = hdri_block.get("hdr") or hdri_block.get("exr") or next(iter(hdri_block.values()))
        main_url = inner["url"]
        main_dest = quarantine_dir / Path(urlparse(main_url).path).name
        sha, _ = download_file(main_url, main_dest, expected_md5=inner.get("md5"))
        quarantined_files.append(main_dest)
        raw_hashes.append(sha)
        download_uris.append(main_url)
    else:
        normal_key = "nor_dx" if engine == "unreal" else "nor_gl"
        channels = ["Diffuse", normal_key, "arm", "Rough", "Metal", "Displacement"]
        for ch in channels:
            if ch not in files:
                continue
            res_block = files[ch].get(resolution) or next(iter(files[ch].values()))
            inner = res_block.get("png") or res_block.get("jpg") or next(iter(res_block.values()))
            ch_url = inner["url"]
            ch_dest = quarantine_dir / Path(urlparse(ch_url).path).name
            sha, _ = download_file(ch_url, ch_dest, expected_md5=inner.get("md5"))
            quarantined_files.append(ch_dest)
            raw_hashes.append(sha)
            download_uris.append(ch_url)

    folder_name = format_asset_name(target_name or asset_id, engine, asset_type)
    stage_dir = stage_dir_for(project_root, engine, asset_type, folder_name, "polyhaven")
    stage_dir.mkdir(parents=True, exist_ok=True)
    staged_records: list[dict[str, Any]] = []
    for src in quarantined_files:
        rel_inside = src.relative_to(quarantine_dir)
        dest = stage_dir / rel_inside
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        staged_records.append(
            {
                "path": dest.relative_to(project_root).as_posix(),
                "sha256": sha256_file(dest),
                "engine": engine,
                "source_file": rel_inside.as_posix(),
            }
        )

    primary_sha = raw_hashes[0]
    rig_meta = _inspect_staged_3d_files(staged_records, project_root=project_root, engine=engine) if asset_type == "model" else None
    sidecar_notes: dict[str, Any] = {"resolution": resolution, "format": fmt}
    if rig_meta is not None:
        sidecar_notes["rig_animation"] = _build_rig_animation_payload(rig_meta)
    write_engine_sidecar(
        stage_dir,
        engine=engine,
        asset_id=f"polyhaven:{asset_id}",
        provider="polyhaven",
        asset_type=asset_type,
        spdx_license="CC0-1.0",
        raw_sha256=primary_sha,
        staged_files=staged_records,
        extra_notes=sidecar_notes,
    )

    authors = ", ".join((info.get("authors") or {}).keys())
    ph_canonical = f"https://polyhaven.com/a/{asset_id}"
    entry: dict[str, Any] = {
        "asset_id": f"polyhaven:{asset_id}",
        "provider": "polyhaven",
        "source_portal": "Poly Haven",
        "title": info.get("name") or asset_id,
        "asset_type": asset_type,
        "canonical_url": ph_canonical,
        "download_uris": download_uris,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_sha256": primary_sha,
        "quarantine_files": [p.relative_to(project_root).as_posix() for p in quarantined_files],
        "spdx_license": "CC0-1.0",
        "license_tier": 1,
        "license_snapshot_sha256": compute_license_snapshot_sha256(
            provider="polyhaven", spdx="CC0-1.0", canonical_url=ph_canonical
        ),
        "author_attribution": f"{info.get('name') or asset_id} by {authors} (Poly Haven, CC0-1.0)" if authors else "Poly Haven (CC0-1.0)",
        "trademark_or_rfn_notes": "",
        "ai_generated": False,
        "generator_model": "",
        "redistribution_scope": "open_ok",
        "modified": False,
        "rigged": rig_meta["rigged"] if rig_meta else False,
        "animated": rig_meta["animated"] if rig_meta else False,
        "humanoid": rig_meta["humanoid"] if rig_meta else False,
        "kit_grid_m": rig_meta["detected_kit_grid_m"] if rig_meta else None,
        "derived_outputs": staged_records,
    }
    return _finalize_manifest_entry(project_root, entry, rig_meta=rig_meta, rig_animation=sidecar_notes.get("rig_animation"))


def fetch_ambientcg_asset(
    asset_id: str,
    *,
    project_root: Path,
    engine: str,
    attribute: str = "1K-PNG",
    target_name: str | None = None,
) -> dict[str, Any]:
    url = f"https://ambientcg.com/api/v2/full_json?id={quote(asset_id)}&include=downloadData"
    payload = http_get_json(url)
    found = payload.get("foundAssets") or []
    if not found:
        raise ValueError(f"ambientCG asset '{asset_id}' not found")
    item = found[0]
    dt = (item.get("dataType") or "Material").lower()
    asset_type = "hdri" if dt == "hdri" else ("decal" if dt == "decal" else "material")

    downloads: list[dict[str, Any]] = []
    for folder_obj in (item.get("downloadFolders") or {}).values():
        for cat_obj in (folder_obj.get("downloadFiletypeCategories") or {}).values():
            downloads.extend(cat_obj.get("downloads") or [])

    chosen = next((d for d in downloads if (d.get("attribute") or "").lower() == attribute.lower()), None)
    if chosen is None and downloads:
        chosen = downloads[0]
    if chosen is None:
        raise ValueError(f"No downloads found for ambientCG asset '{asset_id}'")

    dl_url = chosen.get("fullDownloadPath") or chosen.get("downloadLink")
    fname = chosen.get("fileName") or f"{asset_id}.zip"
    quarantine_dir = project_root / "assets_quarantine" / "ambientcg" / slugify_snake(asset_id)
    dest = quarantine_dir / fname
    raw_sha, _ = download_file(dl_url, dest)

    stage_dir, staged_records = copy_quarantined_to_engine(
        [dest],
        project_root=project_root,
        engine=engine,
        asset_type=asset_type,
        asset_id=f"ambientcg:{asset_id}",
        provider="ambientcg",
        target_name=target_name,
    )
    write_engine_sidecar(
        stage_dir,
        engine=engine,
        asset_id=f"ambientcg:{asset_id}",
        provider="ambientcg",
        asset_type=asset_type,
        spdx_license="CC0-1.0",
        raw_sha256=raw_sha,
        staged_files=staged_records,
        extra_notes={"attribute": chosen.get("attribute")},
    )

    acg_canonical = f"https://ambientcg.com/view?id={asset_id}"
    entry = {
        "asset_id": f"ambientcg:{asset_id}",
        "provider": "ambientcg",
        "source_portal": "ambientCG",
        "title": item.get("displayName") or asset_id,
        "asset_type": asset_type,
        "canonical_url": acg_canonical,
        "download_uris": [dl_url],
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_sha256": raw_sha,
        "quarantine_files": [dest.relative_to(project_root).as_posix()],
        "spdx_license": "CC0-1.0",
        "license_tier": 1,
        "license_snapshot_sha256": compute_license_snapshot_sha256(
            provider="ambientcg", spdx="CC0-1.0", canonical_url=acg_canonical
        ),
        "author_attribution": f"{item.get('displayName') or asset_id} (ambientCG, CC0-1.0)",
        "trademark_or_rfn_notes": "",
        "ai_generated": False,
        "generator_model": "",
        "redistribution_scope": "open_ok",
        "modified": False,
        "derived_outputs": staged_records,
    }
    entry["director_legal_flag"] = build_director_legal_flag(entry)
    manifest = load_manifest(manifest_paths(project_root)[0])
    upsert_manifest_entry(manifest, entry)
    save_manifest_and_notices(project_root, manifest)
    return entry


def fetch_kenney_github_asset(
    repo_name: str,
    *,
    project_root: Path,
    engine: str,
    target_name: str | None = None,
    console_safe: bool = False,
) -> dict[str, Any]:
    clean_repo = repo_name.split(":", 1)[-1].strip()
    meta = http_get_json(
        f"https://api.github.com/repos/KenneyNL/{quote(clean_repo)}",
        headers={"Accept": "application/vnd.github+json"},
    )
    spdx = normalize_spdx(((meta.get("license") or {}).get("spdx_id")) or "CC0-1.0")
    decision = classify_license(spdx, console_safe=console_safe)
    if not decision.allowed:
        raise ValueError(decision.reason)
    branch = str(meta.get("default_branch") or "main")
    zip_url = f"https://api.github.com/repos/KenneyNL/{quote(clean_repo)}/zipball/{quote(branch)}"
    quarantine_dir = project_root / "assets_quarantine" / "kenney" / slugify_snake(clean_repo)
    dest = quarantine_dir / f"{clean_repo}.zip"
    raw_sha, _ = download_file(zip_url, dest)
    return ingest_local_asset(
        dest,
        project_root=project_root,
        engine=engine,
        asset_id=f"kenney:{clean_repo}",
        asset_type="model",
        spdx_license=decision.spdx,
        author="Kenney (KenneyNL GitHub)",
        source_url=str(meta.get("html_url") or f"https://github.com/KenneyNL/{clean_repo}"),
        console_safe=console_safe,
        target_name=target_name or clean_repo,
    )


def fetch_polypizza_asset(
    model_id: str,
    *,
    project_root: Path,
    engine: str,
    api_key: str | None = None,
    target_name: str | None = None,
    console_safe: bool = False,
) -> dict[str, Any]:
    token = api_key or os.environ.get("POLY_PIZZA_API_KEY", "").strip()
    if not token:
        raise ValueError("Poly Pizza fetch requires POLY_PIZZA_API_KEY env var or --api-key")
    clean_id = model_id.split(":", 1)[-1].strip()
    detail = http_get_json(
        f"https://api.poly.pizza/v1.1/model/{quote(clean_id)}",
        headers={"x-auth-token": token, "Accept": "application/json"},
    )
    spdx = normalize_spdx(str(detail.get("Licence") or detail.get("License") or detail.get("license") or "UNKNOWN"))
    decision = classify_license(spdx, console_safe=console_safe)
    if not decision.allowed:
        raise ValueError(decision.reason)
    dl_url = str(detail.get("Download") or detail.get("download") or "")
    if not dl_url:
        raise ValueError(f"Poly Pizza model '{clean_id}' has no downloadable asset URL")
    quarantine_dir = project_root / "assets_quarantine" / "polypizza" / slugify_snake(clean_id)
    ext = Path(urlparse(dl_url).path).suffix or ".glb"
    dest = quarantine_dir / f"{clean_id}{ext}"
    download_file(dl_url, dest)
    return ingest_local_asset(
        dest,
        project_root=project_root,
        engine=engine,
        asset_id=f"polypizza:{clean_id}",
        asset_type="model",
        spdx_license=decision.spdx,
        author=str(detail.get("Creator") or detail.get("creator") or "Poly Pizza Creator"),
        source_url=f"https://poly.pizza/m/{clean_id}",
        console_safe=console_safe,
        target_name=target_name or str(detail.get("Title") or detail.get("title") or clean_id),
    )


def fetch_smithsonian_asset(
    record_id: str,
    *,
    project_root: Path,
    engine: str,
    api_key: str | None = None,
    target_name: str | None = None,
) -> dict[str, Any]:
    key = api_key or os.environ.get("SI_OPENACCESS_API_KEY", "DEMO_KEY").strip()
    clean_id = record_id.split(":", 1)[-1].strip()
    payload = http_get_json(
        f"https://api.si.edu/openaccess/api/v1.0/content/{quote(clean_id)}?{urlencode({'api_key': key})}"
    )
    resp = payload.get("response") or payload
    content = resp.get("content") or {}
    dnr = content.get("descriptiveNonRepeating") or {}
    meta_usage = dnr.get("metadata_usage") or {}
    if str(meta_usage.get("access") or "").strip().upper() != "CC0":
        raise ValueError(f"Smithsonian record '{clean_id}' metadata_usage.access != 'CC0' (blocked)")
    media_items = ((dnr.get("online_media") or {}).get("media")) or []
    dl_url = ""
    for m in media_items:
        if str(((m.get("usage") or {}).get("access")) or "").strip().upper() != "CC0":
            continue
        for res in (m.get("resources") or []):
            u = str(res.get("url") or "")
            if u.lower().endswith((".glb", ".gltf", ".zip")):
                dl_url = u
                break
        if not dl_url and str(m.get("content") or "").lower().endswith((".glb", ".gltf", ".zip")):
            dl_url = str(m["content"])
        if dl_url:
            break
    if not dl_url:
        raise ValueError(f"Smithsonian record '{clean_id}' has no CC0-verified 3D GLB/ZIP download resource")
    quarantine_dir = project_root / "assets_quarantine" / "smithsonian" / slugify_snake(clean_id)
    ext = Path(urlparse(dl_url).path).suffix or ".glb"
    dest = quarantine_dir / f"{slugify_snake(clean_id)}{ext}"
    download_file(dl_url, dest)
    return ingest_local_asset(
        dest,
        project_root=project_root,
        engine=engine,
        asset_id=f"smithsonian:{clean_id}",
        asset_type="model",
        spdx_license="CC0-1.0",
        author="Smithsonian Open Access (CC0-1.0)",
        source_url=str(dnr.get("record_link") or f"https://3d.si.edu/object/{clean_id}"),
        target_name=target_name or str(resp.get("title") or clean_id),
        trademark_or_rfn_notes="Strip any Smithsonian institutional logos/marks before shipping.",
    )


def _pre_inspect_local_3d_containers(
    input_files: list[Path],
    *,
    asset_id: str,
    engine: str,
    entity_type: str,
    project_has_violence: bool,
    project_has_sexual: bool,
    project_has_political: bool,
) -> dict[str, Any] | None:
    first_vrm_info: dict[str, Any] | None = None

    def _audit_one(fpath: Path, label: str) -> None:
        nonlocal first_vrm_info
        probe = akr.inspect_3d_asset(
            fpath,
            engine=engine,
            vrm_entity_type=entity_type,
            project_has_violence=project_has_violence,
            project_has_sexual=project_has_sexual,
            project_has_political=project_has_political,
        )
        if not probe.get("is_gltf"):
            return
        embedded_texts = list(probe.get("embedded_metadata_texts") or [])
        emb_rip = check_ripped_or_fan_only_ip(texts=embedded_texts)
        if emb_rip:
            raise ValueError(f"Embedded 3D metadata in '{label}' blocked by Tier 5 IP/Rip Red-List: {'; '.join(emb_rip)}")
        vrm = probe.get("vrm") or {}
        if vrm.get("is_vrm"):
            vrm_rip = check_ripped_or_fan_only_ip(
                texts=[str(vrm.get("title") or ""), " ".join(str(a) for a in (vrm.get("authors") or []))]
            )
            if vrm_rip:
                raise ValueError(f"VRM '{label}' blocked by Tier 5 IP/Rip Red-List: {'; '.join(vrm_rip)}")
            if not vrm.get("allowed"):
                raise ValueError(
                    f"VRM license/rating gate rejected '{label}': {'; '.join(vrm.get('errors') or [])}"
                )
            if first_vrm_info is None:
                first_vrm_info = vrm

    for inp in input_files:
        suf = inp.suffix.lower()
        if suf in (".vrm", ".glb", ".gltf"):
            _audit_one(inp, inp.name)
        elif suf == ".zip" and inp.is_file():
            with zipfile.ZipFile(inp, "r") as zf:
                members_3d = [
                    m for m in zf.infolist()
                    if not m.is_dir() and Path(m.filename).suffix.lower() in (".vrm", ".glb", ".gltf")
                ]
                if members_3d:
                    with tempfile.TemporaryDirectory() as ztmp:
                        zroot = Path(ztmp)
                        remaining_budget = MAX_ZIP_TOTAL_BYTES
                        for m in members_3d:
                            _validate_zip_member(m)
                            mname = Path(m.filename).name
                            if not mname:
                                continue
                            payload = _read_zip_member_bounded(zf, m, remaining_budget)
                            remaining_budget -= len(payload)
                            tmp_out = zroot / mname
                            tmp_out.write_bytes(payload)
                            _audit_one(tmp_out, f"{inp.name}!/{m.filename}")
    return first_vrm_info


def ingest_local_asset(
    source_path: Path,
    *,
    project_root: Path,
    engine: str,
    asset_id: str,
    asset_type: str,
    spdx_license: str,
    author: str,
    source_url: str,
    console_safe: bool = False,
    target_name: str | None = None,
    ai_generated: bool = False,
    generator_model: str = "",
    seed: int | None = None,
    c2pa: str = "",
    lora_provenance: str = "",
    trademark_or_rfn_notes: str = "",
    license_snapshot_text: str | None = None,
    license_terms: dict[str, Any] | None = None,
    category: str | None = None,
    tags: list[str] | None = None,
    modular_kit: bool = False,
    kit_grid_m: float | None = None,
    entity_type: str = "corporation",
    project_has_violence: bool = False,
    project_has_sexual: bool = False,
    project_has_political: bool = False,
    strict_rig: bool = False,
) -> dict[str, Any]:
    if not source_path.exists():
        raise FileNotFoundError(f"Local asset path does not exist: {source_path}")

    input_files: list[Path] = [source_path] if source_path.is_file() else [p for p in sorted(source_path.rglob("*")) if p.is_file()]
    if not input_files:
        raise ValueError(f"No files found in local path: {source_path}")

    pickle_errs = check_unsafe_pickle_files(input_files)
    if pickle_errs:
        raise ValueError("; ".join(pickle_errs))

    all_fnames = _collect_all_filenames(input_files)
    readme_texts = _collect_pack_readmes(input_files)
    rip_errs = check_ripped_or_fan_only_ip(
        texts=[asset_id, target_name or "", author, source_url, generator_model, lora_provenance, trademark_or_rfn_notes, " ".join(all_fnames)],
        filenames=all_fnames,
        readme_texts=readme_texts,
    )
    rip_errs.extend(mcg.check_quarantine({"asset_id": asset_id, "source_path": str(source_path), "source_url": source_url, "generator_model": generator_model, "filenames": all_fnames, "readme_texts": readme_texts}, target_engine=engine, console_safe=console_safe))
    if rip_errs:
        raise ValueError(f"Tier 5 IP/Rip Red-List blocked '{asset_id}': {'; '.join(rip_errs)}")

    vrm_pre_info = _pre_inspect_local_3d_containers(
        input_files,
        asset_id=asset_id,
        engine=engine,
        entity_type=entity_type,
        project_has_violence=project_has_violence,
        project_has_sexual=project_has_sexual,
        project_has_political=project_has_political,
    )

    eff_spdx_raw = spdx_license
    if eff_spdx_raw.strip().lower() == "auto" and vrm_pre_info is not None:
        eff_spdx_raw = str(vrm_pre_info.get("mapped_spdx") or "UNKNOWN")

    decision = classify_license(eff_spdx_raw, console_safe=console_safe)
    if not decision.allowed:
        raise ValueError(decision.reason)

    terms_errs = validate_license_terms_sidecar(decision.spdx, license_terms, entity_type=entity_type)
    if terms_errs:
        raise ValueError("; ".join(terms_errs))

    effective_ai = bool(ai_generated) or decision.spdx == "LicenseRef-Studio-AI-Generated" or bool(generator_model.strip())
    if is_blocked_ai_generator(generator_model):
        raise ValueError(
            f"Blocked non-commercial or litigated AI generator '{generator_model}' cannot be ingested."
        )

    quarantine_dir = project_root / "assets_quarantine" / "local" / slugify_snake(asset_id)
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    quarantined_files: list[Path] = []
    if source_path.is_file():
        qdest = quarantine_dir / source_path.name
        shutil.copy2(source_path, qdest)
        quarantined_files.append(qdest)
    else:
        for item in input_files:
            qdest = quarantine_dir / item.relative_to(source_path)
            qdest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, qdest)
            quarantined_files.append(qdest)

    stage_dir, staged_records = copy_quarantined_to_engine(
        quarantined_files,
        project_root=project_root,
        engine=engine,
        asset_type=asset_type,
        asset_id=asset_id,
        provider="local",
        target_name=target_name,
        rename_primary=bool(target_name or engine == "unreal"),
        quarantine_root=quarantine_dir,
    )

    rig_meta = _inspect_staged_3d_files(
        staged_records,
        project_root=project_root,
        engine=engine,
        entity_type=entity_type,
        project_has_violence=project_has_violence,
        project_has_sexual=project_has_sexual,
        project_has_political=project_has_political,
    )
    if strict_rig and rig_meta and rig_meta.get("rig_validation") and not rig_meta["rig_validation"]["valid"]:
        raise ValueError(
            f"Strict rig validation failed for '{asset_id}': {'; '.join(rig_meta['rig_validation']['errors'])}"
        )

    caps_inferred = _infer_candidate_capabilities(
        f"{asset_id} {target_name or ''} {' '.join(tags or [])}",
        asset_type,
    )
    eff_category = category or (
        "creature" if (rig_meta and rig_meta.get("skeleton_profile") == "non_humanoid_creature")
        else ("character" if (rig_meta and rig_meta.get("humanoid")) else caps_inferred["category"])
    )
    eff_author = author
    if not eff_author and license_terms and license_terms.get("credit_text"):
        eff_author = str(license_terms["credit_text"])
    elif not eff_author and vrm_pre_info and vrm_pre_info.get("authors"):
        eff_author = ", ".join(vrm_pre_info["authors"])

    rig_summary: dict[str, Any] | None = None
    if rig_meta is not None:
        rig_summary = {
            "rigged": rig_meta["rigged"],
            "animated": rig_meta["animated"],
            "humanoid": rig_meta["humanoid"],
            "retarget_humanoid_eligible": rig_meta["retarget_humanoid_eligible"],
            "skeleton_profile": rig_meta["skeleton_profile"],
            "bone_count": rig_meta["bone_count"],
            "bone_map": rig_meta["bone_map"],
            "clips": rig_meta["clips"],
            "arkit52_count": rig_meta["arkit52_count"],
            "arkit52_present": rig_meta["arkit52_present"],
            "triangles": rig_meta["triangles"],
            "dims_m": rig_meta["dims_m"],
            "pivot_grounded": rig_meta["pivot_grounded"],
            "detected_kit_grid_m": rig_meta["detected_kit_grid_m"],
            "rig_validation": rig_meta["rig_validation"],
        }

    primary_sha = sha256_file(quarantined_files[0])
    sidecar_notes: dict[str, Any] = {
        "ai_generated": effective_ai,
        "generator_model": generator_model,
        "seed": seed,
        "c2pa": c2pa,
        "lora_provenance": lora_provenance,
        "trademark_or_rfn_notes": trademark_or_rfn_notes,
        "category": eff_category,
        "tags": list(tags or []),
        "modular_kit": bool(modular_kit or caps_inferred["modular_kit"]),
        "kit_grid_m": kit_grid_m if kit_grid_m is not None else (rig_meta["detected_kit_grid_m"] if rig_meta else None),
    }
    if rig_summary is not None:
        sidecar_notes["rig_animation"] = rig_summary
    if vrm_pre_info is not None:
        sidecar_notes["vrm"] = vrm_pre_info
    if license_terms is not None:
        sidecar_notes["license_terms"] = license_terms

    write_engine_sidecar(
        stage_dir,
        engine=engine,
        asset_id=asset_id,
        provider="local",
        asset_type=asset_type,
        spdx_license=decision.spdx,
        raw_sha256=primary_sha,
        staged_files=staged_records,
        extra_notes=sidecar_notes,
    )

    snap_source = license_snapshot_text
    if snap_source is None and license_terms is not None:
        snap_source = json.dumps(license_terms, sort_keys=True)
    elif snap_source is None and vrm_pre_info is not None:
        snap_source = json.dumps(vrm_pre_info, sort_keys=True)

    entry: dict[str, Any] = {
        "asset_id": asset_id,
        "provider": "local",
        "source_portal": "Local Archive",
        "title": target_name or (vrm_pre_info.get("title") if vrm_pre_info else None) or asset_id,
        "asset_type": asset_type,
        "category": eff_category,
        "tags": list(tags or []),
        "canonical_url": source_url,
        "download_uris": [source_path.resolve().as_uri()],
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_sha256": primary_sha,
        "quarantine_files": [p.relative_to(project_root).as_posix() for p in quarantined_files],
        "spdx_license": decision.spdx,
        "license_tier": decision.tier,
        "license_snapshot_sha256": compute_license_snapshot_sha256(
            provider="local",
            spdx=decision.spdx,
            canonical_url=source_url,
            snapshot_text=snap_source,
        ),
        "author_attribution": eff_author,
        "trademark_or_rfn_notes": trademark_or_rfn_notes,
        "ai_generated": effective_ai,
        "generator_model": generator_model,
        "seed": seed,
        "c2pa": c2pa,
        "lora_provenance": lora_provenance,
        "redistribution_scope": decision.redistribution_scope,
        "modified": False,
        "rigged": rig_summary["rigged"] if rig_summary else caps_inferred["rigged"],
        "animated": rig_summary["animated"] if rig_summary else caps_inferred["animated"],
        "humanoid": rig_summary["humanoid"] if rig_summary else caps_inferred["humanoid"],
        "modular_kit": bool(modular_kit or caps_inferred["modular_kit"]),
        "kit_grid_m": kit_grid_m if kit_grid_m is not None else (rig_summary["detected_kit_grid_m"] if rig_summary else None),
        "derived_outputs": staged_records,
    }
    if rig_summary is not None:
        entry["rig_animation"] = rig_summary
        entry["triangles"] = rig_summary["triangles"]
    if vrm_pre_info is not None:
        entry["vrm"] = vrm_pre_info
    if license_terms is not None:
        entry["license_terms"] = license_terms
    entry["director_legal_flag"] = build_director_legal_flag(entry)

    manifest = load_manifest(manifest_paths(project_root)[0])
    upsert_manifest_entry(manifest, entry)
    save_manifest_and_notices(project_root, manifest)
    return entry


def copy_asset(
    asset_id: str,
    *,
    project_root: Path,
    engine: str,
    target_name: str | None = None,
    mark_modified: bool = True,
    console_safe: bool = False,
) -> dict[str, Any]:
    manifest_file = manifest_paths(project_root)[0]
    manifest = load_manifest(manifest_file)
    entry = next((a for a in manifest.get("assets", []) if a.get("asset_id") == asset_id), None)
    if entry is None:
        raise KeyError(f"Asset '{asset_id}' not found in {manifest_file}. Fetch or ingest it first.")

    decision = classify_license(entry.get("spdx_license"), console_safe=console_safe)
    if not decision.allowed:
        raise ValueError(decision.reason)

    quarantined = [project_root / rel for rel in entry.get("quarantine_files", [])]
    missing = [str(p) for p in quarantined if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"Quarantined source files missing for '{asset_id}': {missing}")

    q_root = project_root / "assets_quarantine" / entry.get("provider", "local") / slugify_snake(asset_id)
    stage_dir, new_records = copy_quarantined_to_engine(
        quarantined,
        project_root=project_root,
        engine=engine,
        asset_type=entry.get("asset_type", "model"),
        asset_id=asset_id,
        provider=entry.get("provider", "local"),
        target_name=target_name,
        rename_primary=bool(target_name or engine == "unreal"),
        quarantine_root=q_root if q_root.is_dir() else None,
    )
    write_engine_sidecar(
        stage_dir,
        engine=engine,
        asset_id=asset_id,
        provider=entry.get("provider", "local"),
        asset_type=entry.get("asset_type", "model"),
        spdx_license=decision.spdx,
        raw_sha256=entry["raw_sha256"],
        staged_files=new_records,
        extra_notes={"copied_as": target_name or asset_id, "derived_from": asset_id},
    )

    if mark_modified:
        entry["modified"] = True
    seen = {d["path"] for d in entry.get("derived_outputs", [])}
    for rec in new_records:
        rec["copied_as"] = target_name or asset_id
        if rec["path"] not in seen:
            entry.setdefault("derived_outputs", []).append(rec)
            seen.add(rec["path"])
    save_manifest_and_notices(project_root, manifest)
    return {
        "asset_id": asset_id,
        "engine": engine,
        "stage_dir": stage_dir.relative_to(project_root).as_posix(),
        "files": new_records,
        "director_legal_flag": build_director_legal_flag(entry),
    }


BLENDER_CONVERT_SCRIPT = """
import bpy, mathutils, sys, os

args = sys.argv[sys.argv.index("--") + 1:]
src, dst, target_engine, ground_pivot = args[0], args[1], args[2], args[3] == "1"

bpy.ops.wm.read_factory_settings(use_empty=True)
ext_in = os.path.splitext(src)[1].lower()
if ext_in in (".glb", ".gltf"):
    bpy.ops.import_scene.gltf(filepath=src)
elif ext_in == ".fbx":
    bpy.ops.import_scene.fbx(filepath=src)
elif ext_in == ".obj":
    bpy.ops.wm.obj_import(filepath=src)
elif ext_in == ".blend":
    bpy.ops.wm.open_mainfile(filepath=src)
else:
    raise RuntimeError(f"Unsupported input format: {ext_in}")

# Remove stray cameras/lights before export
for obj in list(bpy.data.objects):
    if obj.type in ("CAMERA", "LIGHT"):
        bpy.data.objects.remove(obj, do_unlink=True)

bpy.ops.object.select_all(action="SELECT")
has_armature = any(o.type == "ARMATURE" for o in bpy.data.objects)
has_shape_keys = any(
    o.type == "MESH" and o.data is not None and getattr(o.data, "shape_keys", None) is not None
    for o in bpy.data.objects
)
if not has_armature:
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

if ground_pivot:
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if meshes:
        coords = [o.matrix_world @ mathutils.Vector(corner) for o in meshes for corner in o.bound_box]
        min_x = min(c.x for c in coords); max_x = max(c.x for c in coords)
        min_y = min(c.y for c in coords); max_y = max(c.y for c in coords)
        min_z = min(c.z for c in coords)
        offset = mathutils.Vector(((min_x + max_x) / 2.0, (min_y + max_y) / 2.0, min_z))
        for o in bpy.data.objects:
            if o.parent is None and o.type in ("MESH", "ARMATURE", "EMPTY"):
                o.location -= offset

os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
ext_out = os.path.splitext(dst)[1].lower()
if ext_out in (".glb", ".gltf"):
    bpy.ops.export_scene.gltf(
        filepath=dst,
        export_format="GLB" if ext_out == ".glb" else "GLTF_SEPARATE",
        export_yup=True,
        export_apply=not has_shape_keys,
        export_def_bones=True,
        use_selection=False,
    )
elif ext_out == ".fbx":
    scale = 100.0 if target_engine == "unreal" else 1.0
    bpy.ops.export_scene.fbx(
        filepath=dst,
        global_scale=scale,
        apply_scale_options="FBX_SCALE_ALL",
        axis_forward="-Z",
        axis_up="Y",
        add_leaf_bones=False,
        use_armature_deform_only=True,
        bake_anim=True,
        path_mode="COPY",
        embed_textures=True,
        mesh_smooth_type="FACE",
    )
else:
    raise RuntimeError(f"Unsupported output format: {ext_out}")
"""


def convert_model_local_blender(
    src: Path,
    dst: Path,
    *,
    engine: str,
    project_root: Path,
    asset_id: str | None = None,
    ground_pivot: bool = False,
    blender_bin: str | None = None,
) -> dict[str, Any]:
    exe = blender_bin or shutil.which("blender")
    if not exe:
        raise FileNotFoundError(
            "Local Blender binary not found on PATH. Install free Blender locally (https://www.blender.org) "
            "or pass --blender-bin /path/to/blender. (Never falls back to paid Cloud Blender.)"
        )
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(BLENDER_CONVERT_SCRIPT)
        script_path = Path(tf.name)
    try:
        cmd = [
            exe,
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(script_path),
            "--",
            str(src.resolve()),
            str(dst.resolve()),
            engine,
            "1" if ground_pivot else "0",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0 or not dst.is_file():
            raise RuntimeError(f"Local Blender conversion failed (code {proc.returncode}):\n{proc.stderr or proc.stdout}")
    finally:
        script_path.unlink(missing_ok=True)

    out_sha = sha256_file(dst)
    if asset_id:
        manifest = load_manifest(manifest_paths(project_root)[0])
        entry = next((a for a in manifest.get("assets", []) if a.get("asset_id") == asset_id), None)
        if entry is not None:
            rel = dst.resolve().relative_to(project_root.resolve()).as_posix()
            entry["modified"] = True
            entry.setdefault("derived_outputs", []).append(
                {"path": rel, "sha256": out_sha, "engine": engine, "source_file": src.name, "converted_via": "local_blender"}
            )
            save_manifest_and_notices(project_root, manifest)
    return {"source": str(src), "output": str(dst), "sha256": out_sha, "engine": engine}


def _is_ignored_or_first_party_path(
    fpath: Path,
    project_root: Path,
    first_party_prefixes: tuple[str, ...],
) -> bool:
    if fpath.name in IGNORED_ASSET_FILENAMES:
        return True
    if fpath.suffix.lower() in ENGINE_SIDECAR_SUFFIXES:
        return True
    rel = fpath.relative_to(project_root).as_posix()
    parts = set(fpath.relative_to(project_root).parts)
    if parts & IGNORED_ASSET_DIRS:
        return True
    for prefix in first_party_prefixes:
        norm_p = prefix.rstrip("/") + "/"
        if rel.startswith(norm_p):
            return True
    cur = fpath.parent
    marker_roots = tuple(
        (project_root / rel_root).resolve()
        for rel_root in ("game/assets", "game/public/assets", "game/web/public/assets")
    )
    try:
        cur_res = cur.resolve()
        matched_root = next(
            (mr for mr in marker_roots if cur_res == mr or mr in cur_res.parents),
            None,
        )
        while matched_root is not None and (cur_res == matched_root or matched_root in cur_res.parents):
            if (cur_res / ".first_party_assets").is_file():
                return True
            if cur_res == matched_root:
                break
            cur_res = cur_res.parent
    except OSError:
        pass
    return False


def verify_manifest(
    project_root: Path,
    *,
    console_safe: bool = False,
    allow_ai: bool = False,
    studio_mode: str | None = None,
) -> list[str]:
    errors: list[str] = []
    manifest_file, notices_file = manifest_paths(project_root)
    if not manifest_file.is_file():
        return [f"Missing manifest: {manifest_file}"]

    manifest = load_manifest(manifest_file)
    assets = manifest.get("assets", [])
    notices_text = notices_file.read_text(encoding="utf-8") if notices_file.is_file() else ""
    tracked_paths: set[str] = set()
    if studio_mode == "human_only":
        ai_permitted = False
    else:
        ai_permitted = allow_ai or studio_mode in {"ai_first_autonomous", "hybrid_ai"}

    for idx, entry in enumerate(assets):
        aid = entry.get("asset_id") or f"index-{idx}"
        spdx = entry.get("spdx_license")
        decision = classify_license(spdx, console_safe=console_safe)
        if not decision.allowed:
            errors.append(f"{aid}: {decision.reason}")
        rip_hits = check_ripped_or_fan_only_ip(
            texts=[
                str(aid),
                str(entry.get("title") or ""),
                str(entry.get("author_attribution") or ""),
                str(entry.get("canonical_url") or ""),
                str(entry.get("generator_model") or ""),
                str(entry.get("lora_provenance") or ""),
            ],
            filenames=[str(d.get("path") or "") for d in entry.get("derived_outputs", [])],
        )
        for hit in rip_hits:
            errors.append(f"{aid}: Tier 5 IP/Rip Red-List violation: {hit}")
        errors.extend(f"{aid}: {h}" for h in mcg.check_quarantine(entry, target_engine=str(entry.get("target_engine") or "auto"), console_safe=console_safe))
        for t_err in validate_license_terms_sidecar(decision.spdx, entry.get("license_terms")):
            errors.append(f"{aid}: {t_err}")
        gen_model = str(entry.get("generator_model") or "")
        is_ai_entry = bool(entry.get("ai_generated")) or decision.spdx == "LicenseRef-Studio-AI-Generated" or bool(gen_model.strip())
        if gen_model and is_blocked_ai_generator(gen_model):
            errors.append(f"{aid}: blocked non-commercial/litigated AI generator '{gen_model}'")
        if is_ai_entry and not gen_model.strip():
            errors.append(
                f"{aid}: ai_generated=true entry requires non-empty generator_model for commercial-safe AI provenance"
            )
        if is_ai_entry and not ai_permitted:
            errors.append(f"{aid}: flagged ai_generated=true (blocked unless --allow-ai or ai_first/hybrid mode is authorized)")
        if not entry.get("raw_sha256"):
            errors.append(f"{aid}: missing raw_sha256")
        if not entry.get("license_snapshot_sha256"):
            errors.append(f"{aid}: missing license_snapshot_sha256 (required by studio/ASSETS.md)")
        if "trademark_or_rfn_notes" not in entry:
            errors.append(f"{aid}: missing trademark_or_rfn_notes field (required by studio/ASSETS.md)")
        if decision.requires_attribution:
            if not notices_file.is_file():
                errors.append(f"{aid}: missing {notices_file} for attribution-required license {spdx}")
            elif aid not in notices_text:
                errors.append(f"{aid}: missing attribution block in {notices_file}")
        for out in entry.get("derived_outputs", []):
            rel = out.get("path", "")
            tracked_paths.add(rel)
            fpath = project_root / rel
            if fpath.suffix.lower() in UNSAFE_PICKLE_SUFFIXES:
                errors.append(f"{aid}: unsafe pickle/checkpoint file staged: {rel}")
            if not fpath.is_file():
                errors.append(f"{aid}: staged output missing on disk: {rel}")
            elif out.get("sha256") and sha256_file(fpath) != out["sha256"]:
                errors.append(f"{aid}: SHA-256 drift on {rel} (re-hash/record modified output)")

    configured_fp = tuple(manifest.get("first_party_dirs", DEFAULT_FIRST_PARTY_DIRS))
    tracked_norm = {p.lower() if sys.platform == "win32" else p for p in tracked_paths}
    seen_files: set[Path] = set()
    scan_roots = (
        ("game/assets", project_root / "game/assets"),
        ("game/public/assets", project_root / "game/public/assets"),
        ("game/web/public/assets", project_root / "game/web/public/assets"),
        ("game/unity/Assets/ThirdParty", project_root / "game/unity/Assets/ThirdParty"),
        ("game/unreal/Content/ThirdParty", project_root / "game/unreal/Content/ThirdParty"),
    )
    for label, managed_root in scan_roots:
        if not managed_root.is_dir():
            continue
        for fpath in sorted(managed_root.rglob("*")):
            if not fpath.is_file():
                continue
            resolved = fpath.resolve()
            if resolved in seen_files:
                continue
            seen_files.add(resolved)
            if _is_ignored_or_first_party_path(fpath, project_root, configured_fp):
                continue
            rel = fpath.relative_to(project_root).as_posix()
            rel_key = rel.lower() if sys.platform == "win32" else rel
            if rel_key not in tracked_norm:
                errors.append(f"Untracked file in {label}/: {rel} (not logged in manifest.spdx.json)")
    return errors


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="asset_pipeline.py",
        description="Zero-cost cross-engine (Godot 4 / Unity 6 / Unreal Engine 5) open-asset, VRM, retarget, kit & catalog pipeline.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("search", help="Capability-aware search across sanctioned open-licensed providers.")
    s.add_argument("query", nargs="?", default="", help="Search terms (e.g. 'crate', 'knight', 'medieval')")
    s.add_argument(
        "--provider",
        choices=("all", "patch", "polyhaven", "ambientcg", "curated", "kenney", "polypizza", "smithsonian", "sketchfab"),
        default="patch",
    )
    s.add_argument("--type", dest="asset_type", default="model", help="model|material|hdri|audio|music|sprite|shader|decal|all")
    s.add_argument(
        "--category",
        choices=("environment", "building", "character", "creature", "prop", "material", "hdri", "audio", "ui", "vfx"),
        default=None,
        help="Filter by semantic asset category",
    )
    s.add_argument("--rigged", action="store_true", help="Only return rigged/skinned assets")
    s.add_argument("--animated", action="store_true", help="Only return animated assets with clips")
    s.add_argument("--humanoid", action="store_true", help="Only return humanoid-retargetable rigs")
    s.add_argument("--modular-kit", action="store_true", help="Only return modular building/environment kits")
    s.add_argument("--license", dest="license_filter", default=None, help="Filter SPDX license (e.g. CC0-1.0)")
    s.add_argument("--source", dest="source_filter", default=None, help="Filter Patch upstream source (e.g. kenney, polyhaven, kaykit)")
    s.add_argument("--max-tris", type=int, default=None, help="Maximum triangle count")
    s.add_argument("--api-key", default=None, help="Optional API key/token for polypizza, sketchfab, or smithsonian")
    s.add_argument("--allow-ai", action="store_true", help="Include AI-generated assets (excluded by default)")
    s.add_argument("--console-safe", action="store_true", help="Hide Tier 4 CC-BY assets requiring console DRM waiver")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--json", dest="as_json", action="store_true")

    f = sub.add_parser("fetch", help="Download into quarantine, verify hash/SPDX/rig, and stage for target engine.")
    f.add_argument("asset_id", help="Provider asset ID (e.g. polyhaven:adjustable_wrench, kenney:city-kit, or ArmChair_01)")
    f.add_argument(
        "--provider",
        choices=("patch", "polyhaven", "ambientcg", "kenney", "polypizza", "smithsonian"),
        default="patch",
    )
    f.add_argument("--engine", choices=tuple(ENGINE_PROFILES.keys()), default="godot")
    f.add_argument("--project-root", type=Path, default=Path("."))
    f.add_argument("--variant", default="web", help="Patch variant (web, web-lod1, web-lod2, preview)")
    f.add_argument("--all-lods", action="store_true", help="Download all LOD variants on Patch")
    f.add_argument("--res", default="1k", help="Poly Haven resolution (1k, 2k, 4k)")
    f.add_argument("--format", dest="fmt", default="auto", help="Poly Haven model format (auto, gltf, fbx, blend)")
    f.add_argument("--attribute", default="1K-PNG", help="ambientCG ZIP attribute (e.g. 1K-PNG, 2K-JPG)")
    f.add_argument("--api-key", default=None, help="Optional API key for polypizza or smithsonian")
    f.add_argument("--as", dest="target_name", default=None, help="Custom target asset/folder name")
    f.add_argument("--console-safe", action="store_true", help="Block Tier 4 CC-BY assets")
    f.add_argument("--allow-ai", action="store_true", help="Allow ai=true assets")

    loc = sub.add_parser("ingest-local", help="Ingest a local file/folder/.vrm/zip with SPDX, VRM, VN3/UCL/VRoid, rig & AI provenance logging.")
    loc.add_argument("source_path", type=Path)
    loc.add_argument("--id", dest="asset_id", required=True)
    loc.add_argument("--type", dest="asset_type", default="model")
    loc.add_argument("--license", dest="spdx_license", required=True, help="SPDX ID, 'auto' (for VRM), or LicenseRef-VN3-Commercial / UCL / VRoid-Preset")
    loc.add_argument("--author", default="")
    loc.add_argument("--source-url", default="")
    loc.add_argument("--engine", choices=tuple(ENGINE_PROFILES.keys()), default="godot")
    loc.add_argument("--project-root", type=Path, default=Path("."))
    loc.add_argument("--as", dest="target_name", default=None)
    loc.add_argument("--console-safe", action="store_true")
    loc.add_argument("--ai-generated", action="store_true", help="Mark asset as AI-generated for Steam/EU AI Act provenance")
    loc.add_argument("--generator-model", default="", help="Verified commercial-safe AI generator model ID (e.g. TRELLIS.2, Rodin-Gen2)")
    loc.add_argument("--seed", "--ai-seed", dest="seed", type=int, default=None, help="Deterministic AI generation seed")
    loc.add_argument("--c2pa", "--c2pa-manifest", dest="c2pa", default="", help="C2PA provenance manifest URI/hash for EU AI Act Art. 50")
    loc.add_argument("--lora-provenance", default="", help="Optional LoRA/checkpoint provenance note (checked against IP red-list)")
    loc.add_argument("--trademark-notes", default="", help="Trademark, logo-scrub, or OFL-1.1-RFN rename notes")
    loc.add_argument("--license-snapshot-file", type=Path, default=None, help="Optional license text file to hash into license_snapshot_sha256")
    loc.add_argument("--license-terms", type=Path, default=None, help="Explicit JSON license-sheet sidecar (required for VN3/UCL/VRoid preset licenses)")
    loc.add_argument("--category", default=None, help="Semantic category (environment|building|character|creature|prop)")
    loc.add_argument("--tag", action="append", default=[], help="Searchable catalog tag (repeatable)")
    loc.add_argument("--modular-kit", action="store_true", help="Flag asset as modular building/environment kit")
    loc.add_argument("--kit-grid-m", type=float, default=None, help="Modular grid module size in meters")
    loc.add_argument("--entity-type", choices=("corporation", "individual"), default="corporation")
    loc.add_argument("--project-has-violence", action="store_true")
    loc.add_argument("--project-has-sexual", action="store_true")
    loc.add_argument("--project-has-political", action="store_true")
    loc.add_argument("--strict-rig", action="store_true", help="Hard-fail ingest if rig_pipeline.py finds skeletal errors")

    ins = sub.add_parser("inspect", help="Inspect a .glb/.gltf/.vrm for skeleton, bone map, clips, ARKit 52, VRM meta, kit bounds & rig QC.")
    ins.add_argument("asset_path", type=Path)
    ins.add_argument("--engine", choices=tuple(ENGINE_PROFILES.keys()), default="godot")
    ins.add_argument("--entity-type", choices=("corporation", "individual"), default="corporation")
    ins.add_argument("--project-has-violence", action="store_true")
    ins.add_argument("--project-has-sexual", action="store_true")
    ins.add_argument("--project-has-political", action="store_true")

    rt = sub.add_parser("retarget-anim", help="Map & retarget a CC0 humanoid animation library onto a target NPC skeleton via headless Blender 5.2.")
    rt.add_argument("target_npc", type=Path)
    rt.add_argument("anim_library", type=Path)
    rt.add_argument("output_path", type=Path)
    rt.add_argument("--engine", choices=("godot", "unity", "unreal", "web", "custom"), default="godot")
    rt.add_argument("--execute", action="store_true", help="Invoke local Blender CLI to bake retargeted clips & run rig/foot-slide QC")
    rt.add_argument("--emit-script", type=Path, default=None, help="Optional path to emit the headless Blender 5.2 bpy script")
    rt.add_argument("--blender-bin", default=None)

    nk = sub.add_parser("normalize-kit", help="Audit & normalize modular building/environment kit (grid, pivot, collision, LODs) -> kit_catalog.json.")
    nk.add_argument("kit_dir", type=Path)
    nk.add_argument("--kit-name", required=True)
    nk.add_argument("--project-root", type=Path, default=Path("."))
    nk.add_argument("--engine", choices=("godot", "unity", "unreal", "web", "custom"), default="godot")
    nk.add_argument("--grid-m", type=float, default=None, help="Expected modular grid size in meters (0.25|0.5|1.0|2.0|4.0)")
    nk.add_argument("--emit-script", type=Path, default=None)
    nk.add_argument("--output-catalog", type=Path, default=None)
    nk.add_argument("--execute", action="store_true")
    nk.add_argument("--blender-bin", default=None)

    ns = sub.add_parser("normalize-style", help="Normalize texture albedo to M0 pinned reference palette, [30-240 sRGB] PBR bounds & texel density.")
    ns.add_argument("src_png", type=Path)
    ns.add_argument("dst_png", type=Path)
    ns.add_argument("--m0-ref", type=Path, required=True, help="JSON file with palette_hex and optional target_texel_density_px_per_m")
    ns.add_argument("--strength", type=float, default=0.75)
    ns.add_argument("--surface-extent-m", type=float, default=None)

    cat = sub.add_parser("catalog", help="Build or query the local searchable game/assets/asset_catalog.json registry.")
    cat.add_argument("action", choices=("build", "query"))
    cat.add_argument("--project-root", type=Path, default=Path("."))
    cat.add_argument("--query", default="")
    cat.add_argument("--category", default=None)
    cat.add_argument("--tag", default=None)
    cat.add_argument("--max-tris", type=int, default=None)
    cat.add_argument("--rigged", action="store_true")
    cat.add_argument("--animated", action="store_true")
    cat.add_argument("--humanoid", action="store_true")
    cat.add_argument("--modular-kit", action="store_true")
    cat.add_argument("--max-tier", type=int, default=None)
    cat.add_argument("--engine", default=None)

    cp = sub.add_parser("copy", help="Copy a quarantined asset into another engine layout or editable variant with lineage.")
    cp.add_argument("asset_id", help="Tracked asset_id from game/assets/manifest.spdx.json")
    cp.add_argument("--engine", choices=tuple(ENGINE_PROFILES.keys()), required=True)
    cp.add_argument("--as", dest="target_name", default=None, help="New variant name (e.g. Crate_Ruined_01)")
    cp.add_argument("--project-root", type=Path, default=Path("."))
    cp.add_argument("--console-safe", action="store_true")
    cp.add_argument("--unmodified", action="store_true", help="Do not set modified=true on manifest entry")

    cv = sub.add_parser("convert", help="Convert 3D models locally via free Blender CLI (GLB <-> FBX, scale, pivot).")
    cv.add_argument("src", type=Path)
    cv.add_argument("dst", type=Path)
    cv.add_argument("--engine", choices=("godot", "unity", "unreal", "web", "custom"), required=True)
    cv.add_argument("--project-root", type=Path, default=Path("."))
    cv.add_argument("--asset-id", default=None, help="Optional manifest asset_id to attach converted derived_output")
    cv.add_argument("--ground-pivot", action="store_true", help="Move origin to bottom-center of bounding box")
    cv.add_argument("--blender-bin", default=None)

    vf = sub.add_parser("verify", help="Audit manifest.spdx.json, SHA-256 hashes, licenses, ripped-IP red-list & THIRD_PARTY_NOTICES.txt.")
    vf.add_argument("--project-root", type=Path, default=Path("."))
    vf.add_argument("--console-safe", action="store_true")
    vf.add_argument("--allow-ai", action="store_true")
    vf.add_argument(
        "--mode",
        dest="studio_mode",
        choices=("human_only", "hybrid_ai", "ai_first_autonomous"),
        default=None,
        help="Studio autonomy & AI-provenance mode (ai_first_autonomous/hybrid_ai permit vetted commercial-safe AI assets)",
    )

    lb = sub.add_parser("legal-brief", help="Generate Project Director legal disclosure & repercussions report for PRs and LLM responses.")
    lb.add_argument("--project-root", type=Path, default=Path("."))
    lb.add_argument("--format", dest="fmt", choices=("markdown", "json"), default="markdown")
    lb.add_argument("--output", type=Path, default=None)
    lb.add_argument("--fail-on-review-required", action="store_true")

    sub.add_parser("profiles", help="Print Godot 4, Unity 6, and Unreal Engine 5 staging & import contracts.")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "profiles":
        print(json.dumps(ENGINE_PROFILES, indent=2))
        return 0

    if args.command == "search":
        candidates: list[AssetCandidate] = []
        if args.provider == "all":
            providers = ["curated", "patch", "polyhaven", "ambientcg", "kenney", "smithsonian"]
            if os.environ.get("POLY_PIZZA_API_KEY"):
                providers.append("polypizza")
            if os.environ.get("SKETCHFAB_API_TOKEN"):
                providers.append("sketchfab")
        else:
            providers = [args.provider]
        single_key = args.api_key if args.provider != "all" else None
        for prov in providers:
            try:
                if prov == "curated":
                    candidates.extend(search_curated_packs(args.query, asset_type=args.asset_type, limit=args.limit))
                elif prov == "patch":
                    candidates.extend(
                        search_patch(
                            args.query,
                            asset_type=args.asset_type,
                            license_filter=args.license_filter,
                            allow_ai=args.allow_ai,
                            max_tris=args.max_tris,
                            source_filter=args.source_filter,
                            limit=args.limit,
                        )
                    )
                elif prov == "polyhaven":
                    candidates.extend(search_polyhaven(args.query, asset_type=args.asset_type, limit=args.limit))
                elif prov == "ambientcg":
                    candidates.extend(search_ambientcg(args.query, asset_type=args.asset_type, limit=args.limit))
                elif prov == "kenney":
                    candidates.extend(search_kenney_github(args.query, limit=args.limit))
                elif prov == "polypizza":
                    candidates.extend(search_polypizza(args.query, api_key=single_key, limit=args.limit))
                elif prov == "smithsonian":
                    candidates.extend(search_smithsonian(args.query, api_key=single_key, limit=args.limit))
                elif prov == "sketchfab":
                    candidates.extend(search_sketchfab(args.query, api_key=single_key, limit=args.limit))
            except Exception as exc:
                if args.provider != "all":
                    raise
                print(f"WARN: provider '{prov}' skipped ({exc})", file=sys.stderr)

        filtered = filter_candidates(
            candidates,
            console_safe=args.console_safe,
            allow_ai=args.allow_ai,
            rigged=args.rigged,
            animated=args.animated,
            humanoid=args.humanoid,
            modular_kit=args.modular_kit,
            category=args.category,
            max_tris=args.max_tris,
            license_filter=args.license_filter,
        )
        if args.as_json:
            print(json.dumps([asdict(c) for c in filtered], indent=2))
        else:
            for c in filtered:
                tris = f" | {c.triangles} tris" if c.triangles is not None else ""
                flags = []
                if c.rigged:
                    flags.append(f"rigged({c.bone_count or '?'}b)")
                if c.animated:
                    flags.append(f"anim({len(c.clips)}c)")
                if c.modular_kit:
                    flags.append(f"kit({c.kit_grid_m or '?'}m)")
                flag_str = f" | {','.join(flags)}" if flags else ""
                print(f"[{c.provider}] {c.asset_id} | {c.category}/{c.asset_type} | {c.spdx_license}{tris}{flag_str} | {c.title}")
        return 0

    if args.command == "fetch":
        if args.provider == "patch":
            res = fetch_patch_asset(
                args.asset_id,
                project_root=args.project_root,
                engine=args.engine,
                variant=args.variant,
                all_lods=args.all_lods,
                console_safe=args.console_safe,
                allow_ai=args.allow_ai,
                target_name=args.target_name,
            )
        elif args.provider == "polyhaven":
            res = fetch_polyhaven_asset(
                args.asset_id,
                project_root=args.project_root,
                engine=args.engine,
                resolution=args.res,
                fmt=args.fmt,
                target_name=args.target_name,
            )
        elif args.provider == "kenney":
            res = fetch_kenney_github_asset(
                args.asset_id,
                project_root=args.project_root,
                engine=args.engine,
                target_name=args.target_name,
                console_safe=args.console_safe,
            )
        elif args.provider == "polypizza":
            res = fetch_polypizza_asset(
                args.asset_id,
                project_root=args.project_root,
                engine=args.engine,
                api_key=args.api_key,
                target_name=args.target_name,
                console_safe=args.console_safe,
            )
        elif args.provider == "smithsonian":
            res = fetch_smithsonian_asset(
                args.asset_id,
                project_root=args.project_root,
                engine=args.engine,
                api_key=args.api_key,
                target_name=args.target_name,
            )
        else:
            res = fetch_ambientcg_asset(
                args.asset_id,
                project_root=args.project_root,
                engine=args.engine,
                attribute=args.attribute,
                target_name=args.target_name,
            )
        print(json.dumps(res, indent=2))
        if isinstance(res.get("director_legal_flag"), dict):
            print(format_director_legal_alert_stderr(res["director_legal_flag"]), file=sys.stderr)
        return 0

    if args.command == "ingest-local":
        snap_text = (
            args.license_snapshot_file.read_text(encoding="utf-8")
            if args.license_snapshot_file is not None
            else None
        )
        terms_doc = (
            json.loads(args.license_terms.read_text(encoding="utf-8"))
            if args.license_terms is not None
            else None
        )
        res = ingest_local_asset(
            args.source_path,
            project_root=args.project_root,
            engine=args.engine,
            asset_id=args.asset_id,
            asset_type=args.asset_type,
            spdx_license=args.spdx_license,
            author=args.author,
            source_url=args.source_url,
            console_safe=args.console_safe,
            target_name=args.target_name,
            ai_generated=args.ai_generated,
            generator_model=args.generator_model,
            seed=args.seed,
            c2pa=args.c2pa,
            lora_provenance=args.lora_provenance,
            trademark_or_rfn_notes=args.trademark_notes,
            license_snapshot_text=snap_text,
            license_terms=terms_doc,
            category=args.category,
            tags=args.tag,
            modular_kit=args.modular_kit,
            kit_grid_m=args.kit_grid_m,
            entity_type=args.entity_type,
            project_has_violence=args.project_has_violence,
            project_has_sexual=args.project_has_sexual,
            project_has_political=args.project_has_political,
            strict_rig=args.strict_rig,
        )
        print(json.dumps(res, indent=2))
        if isinstance(res.get("director_legal_flag"), dict):
            print(format_director_legal_alert_stderr(res["director_legal_flag"]), file=sys.stderr)
        return 0

    if args.command == "inspect":
        res = akr.inspect_3d_asset(
            args.asset_path,
            engine=args.engine,
            vrm_entity_type=args.entity_type,
            project_has_violence=args.project_has_violence,
            project_has_sexual=args.project_has_sexual,
            project_has_political=args.project_has_political,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("is_gltf") else 1

    if args.command == "retarget-anim":
        res = akr.retarget_animation_library(
            args.target_npc,
            args.anim_library,
            args.output_path,
            engine=args.engine,
            execute=args.execute,
            emit_script_path=args.emit_script,
            blender_bin=args.blender_bin,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("valid") else 1

    if args.command == "normalize-kit":
        res = akr.normalize_modular_kit(
            args.kit_dir,
            kit_name=args.kit_name,
            project_root=args.project_root,
            engine=args.engine,
            grid_m=args.grid_m,
            emit_script_path=args.emit_script,
            output_catalog_path=args.output_catalog,
            execute=args.execute,
            blender_bin=args.blender_bin,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("valid") else 1

    if args.command == "normalize-style":
        m0_doc = json.loads(args.m0_ref.read_text(encoding="utf-8"))
        res = akr.normalize_style_to_m0(
            args.src_png,
            args.dst_png,
            m0_reference=m0_doc,
            strength=args.strength,
            surface_extent_m=args.surface_extent_m,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("valid") else 1

    if args.command == "catalog":
        if args.action == "build":
            res = akr.build_local_asset_catalog(args.project_root)
            print(json.dumps(res, indent=2))
            return 0
        hits = akr.query_local_asset_catalog(
            args.project_root,
            query=args.query,
            category=args.category,
            tag=args.tag,
            max_tris=args.max_tris,
            rigged=args.rigged,
            animated=args.animated,
            humanoid=args.humanoid,
            modular_kit=args.modular_kit,
            max_tier=args.max_tier,
            engine=args.engine,
        )
        print(json.dumps(hits, indent=2))
        return 0

    if args.command == "copy":
        res = copy_asset(
            args.asset_id,
            project_root=args.project_root,
            engine=args.engine,
            target_name=args.target_name,
            mark_modified=not args.unmodified,
            console_safe=args.console_safe,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "convert":
        res = convert_model_local_blender(
            args.src,
            args.dst,
            engine=args.engine,
            project_root=args.project_root,
            asset_id=args.asset_id,
            ground_pivot=args.ground_pivot,
            blender_bin=args.blender_bin,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "verify":
        errors = verify_manifest(
            args.project_root,
            console_safe=args.console_safe,
            allow_ai=args.allow_ai,
            studio_mode=args.studio_mode,
        )
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        print("OK: manifest.spdx.json, SHA-256 hashes, SPDX gates, and THIRD_PARTY_NOTICES.txt verified.")
        return 0

    if args.command == "legal-brief":
        brief = generate_director_legal_brief(args.project_root)
        rendered = brief["markdown"] if args.fmt == "markdown" else (json.dumps(brief, indent=2) + "\n")
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        if brief["blocked_count"] > 0:
            return 1
        if args.fail_on_review_required and brief["review_required_count"] > 0:
            return 1
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
