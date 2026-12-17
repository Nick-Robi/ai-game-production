#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import re
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import asset_pipeline as ap
from scripts import visual_pipeline as vp

SCHEMA_VERSION = "1.0.0"
CREDIT_USD = 0.02
NEW_USER_TRIAL_CREDITS = 100
COMMUNITY_LICENSE_EXCLUDED_REGIONS = frozenset({"EU", "UK", "KR", "SOUTH_KOREA"})
COMMUNITY_LICENSE_MAU_CAP = 1_000_000

TOKENHUB_ENDPOINTS: dict[str, str] = {
    "intl-sg": "https://tokenhub-intl.tencentcloudmaas.com/v1",
    "us-sv": "https://tokenhub-us.tencentcloudmaas.com/v1",
    "cn-gz": "https://tokenhub.tencentcloudmaas.com/v1",
}

CLASSIC_AI3D_ENDPOINTS: dict[str, str] = {
    "intl-sg": "https://hunyuan.intl.tencentcloudapi.com",
    "us-sv": "https://ai3d.intl.tencentcloudapi.com",
    "cn-gz": "https://ai3d.tencentcloudapi.com",
}

HUNYUAN3D_VERSIONS: dict[str, dict[str, Any]] = {
    "hy-3d-3.6": {
        "display_name": "Tencent Hunyuan3D 3.6 (Hy3D 3.6)",
        "track": "cloud_commercial_api",
        "license_id": "Commercial-API-Tencent-Cloud-TokenHub",
        "license_summary": "Tencent Cloud International Terms of Service + HY 3D Global API Online Terms + DPSA (no EU/UK/South Korea Community License exclusion; no 1M MAU community cap).",
        "regional_exclusions": [],
        "mau_cap": None,
        "auth_env_vars": ["TENCENT_TOKENHUB_API_KEY"],
        "alt_auth_env_vars": ["TENCENTCLOUD_SECRET_ID", "TENCENTCLOUD_SECRET_KEY"],
        "default_max_faces": 2_000_000,
        "pbr_max_res": "8K",
        "export_formats": ["glb", "fbx", "obj", "usdz"],
        "anime_strengths": [
            "Unified VAE + DiT sparse latent geometry & PBR texture synthesis reduces clay-like artifacts",
            "High-poly detail up to 2M faces preserves sharp anime facial contours, hair clusters, and garment folds",
            "Cleaner part hierarchy and HY-3D-Component separation for anime hair, outfits, armor plates, and accessories",
            "Modular API add-ons: Retopology, Texture Edit, Component Split, Rigging, UV Unfold, Format Convert",
        ],
        "engine_compatibility": {
            "godot": "Import cleaned .glb via Blender 5.2 retopo/delight + godot-vrm / MToon toon shader",
            "unity": "Import cleaned .glb (glTFast) or .fbx (Humanoid) + lilToon / MToon URP shader",
            "unreal": "Import cleaned .glb (Interchange) or 100x cm .fbx + IK Rig + Toon Material Instance",
            "web": "Import cleaned .glb with Meshopt/KTX2 + Three.js MeshToonMaterial",
            "custom": "Import cleaned glTF 2.0 .glb with linear ORM maps",
        },
        "recommended_for_global_commercial": True,
    },
    "hy-3d-3.1": {
        "display_name": "Tencent Hunyuan3D 3.1 (Cloud API)",
        "track": "cloud_commercial_api",
        "license_id": "Commercial-API-Tencent-Cloud-TokenHub",
        "license_summary": "Tencent Cloud International HY 3D Global API commercial terms (no LowPoly/Sketch mode in 3.1).",
        "regional_exclusions": [],
        "mau_cap": None,
        "auth_env_vars": ["TENCENT_TOKENHUB_API_KEY"],
        "alt_auth_env_vars": ["TENCENTCLOUD_SECRET_ID", "TENCENTCLOUD_SECRET_KEY"],
        "default_max_faces": 1_500_000,
        "pbr_max_res": "4K",
        "export_formats": ["glb", "fbx", "obj"],
        "anime_strengths": ["Previous commercial cloud generation tier; kept for legacy pipeline parity"],
        "engine_compatibility": {
            "godot": "Import cleaned .glb via Blender 5.2",
            "unity": "Import cleaned .glb/.fbx",
            "unreal": "Import cleaned .glb/.fbx",
            "web": "Import cleaned .glb",
            "custom": "Import cleaned .glb",
        },
        "recommended_for_global_commercial": True,
    },
    "hy-3d-3.0": {
        "display_name": "Tencent Hunyuan3D 3.0 (Cloud API)",
        "track": "cloud_commercial_api",
        "license_id": "Commercial-API-Tencent-Cloud-TokenHub",
        "license_summary": "Tencent Cloud International HY 3D Global API commercial terms; supports legacy LowPoly and Sketch modes.",
        "regional_exclusions": [],
        "mau_cap": None,
        "auth_env_vars": ["TENCENT_TOKENHUB_API_KEY"],
        "alt_auth_env_vars": ["TENCENTCLOUD_SECRET_ID", "TENCENTCLOUD_SECRET_KEY"],
        "default_max_faces": 1_000_000,
        "pbr_max_res": "4K",
        "export_formats": ["glb", "fbx", "obj"],
        "anime_strengths": ["Supports LowPoly and Sketch modes via SubmitHunyuanTo3DProJob (Model=3.0)"],
        "engine_compatibility": {
            "godot": "Import cleaned .glb via Blender 5.2",
            "unity": "Import cleaned .glb/.fbx",
            "unreal": "Import cleaned .glb/.fbx",
            "web": "Import cleaned .glb",
            "custom": "Import cleaned .glb",
        },
        "recommended_for_global_commercial": True,
    },
    "hunyuan3d-2.1": {
        "display_name": "Tencent Hunyuan3D 2.1 (Local Open Weights)",
        "track": "local_community_weights",
        "license_id": "LicenseRef-Tencent-Hunyuan-3D-2.1-Community",
        "license_summary": "Tencent Hunyuan Community License: HARD EXCLUSION in EU, UK, and South Korea; 1,000,000 MAU cap; no training other AI models on outputs; .safetensors weights only.",
        "regional_exclusions": ["EU", "UK", "KR"],
        "mau_cap": COMMUNITY_LICENSE_MAU_CAP,
        "auth_env_vars": [],
        "alt_auth_env_vars": [],
        "default_max_faces": 500_000,
        "pbr_max_res": "4K",
        "export_formats": ["glb", "obj"],
        "anime_strengths": ["Local RTX 5080 PBR texture synthesis and ComfyUI/Blender add-on compatibility (non-EU/UK/KR only)"],
        "engine_compatibility": {
            "godot": "Local Blender add-on / ComfyUI -> .glb (blocked for EU/UK/KR shipping without enterprise license)",
            "unity": "Local Blender add-on / ComfyUI -> .glb/.fbx (non-EU/UK/KR only)",
            "unreal": "Local Blender add-on / ComfyUI -> .glb/.fbx (non-EU/UK/KR only)",
            "web": "Local .glb (non-EU/UK/KR only)",
            "custom": "Local .glb (non-EU/UK/KR only)",
        },
        "recommended_for_global_commercial": False,
    },
    "hunyuan3d-2.0": {
        "display_name": "Tencent Hunyuan3D 2.0 (Legacy Region-Restricted Community License — Submodule Removed)",
        "track": "local_community_weights",
        "cost_model": "$0 local GPU inference (royalty-free weights; 6 GB VRAM shape / 16 GB shape+texture)",
        "license_id": "LicenseRef-Tencent-Hunyuan-3D-2.0-Community",
        "license_summary": "Royalty-free ($0) local weights under Tencent Hunyuan 3D 2.0 Community License: HARD EXCLUSION in EU, UK, and South Korea; 1,000,000 MAU cap; no training other AI models on outputs; official blender_addon.py included in pinned submodule.",
        "regional_exclusions": ["EU", "UK", "KR"],
        "mau_cap": COMMUNITY_LICENSE_MAU_CAP,
        "auth_env_vars": [],
        "alt_auth_env_vars": [],
        "default_max_faces": 300_000,
        "pbr_max_res": "2K",
        "export_formats": ["glb", "obj"],
        "anime_strengths": ["$0 local GPU prototyping with pinned submodule, official blender_addon.py, Gradio UI, FastAPI server, and ComfyUI wrapper"],
        "engine_compatibility": {
            "godot": "Local blender_addon.py / Gradio -> .glb (blocked for EU/UK/KR shipping without enterprise license)",
            "unity": "Local blender_addon.py / Gradio -> .glb/.fbx (non-EU/UK/KR only)",
            "unreal": "Local blender_addon.py / Gradio -> .glb/.fbx (non-EU/UK/KR only)",
            "web": "Local .glb (non-EU/UK/KR only)",
            "custom": "Local .glb (non-EU/UK/KR only)",
        },
        "recommended_for_global_commercial": False,
    },
    "hunyuan3d-2mv": {
        "display_name": "Tencent Hunyuan3D 2mv (Free Local Multiview Shape Model — 1.1B)",
        "track": "local_community_weights",
        "cost_model": "$0 local GPU inference (royalty-free weights; 6 GB VRAM shape / 16 GB with Hunyuan3D-Paint)",
        "license_id": "LicenseRef-Tencent-Hunyuan-3D-2.0-Community",
        "license_summary": "Royalty-free ($0) local multiview weights under Tencent Hunyuan 3D 2.0 Community License: HARD EXCLUSION in EU, UK, and South Korea; 1,000,000 MAU cap.",
        "regional_exclusions": ["EU", "UK", "KR"],
        "mau_cap": COMMUNITY_LICENSE_MAU_CAP,
        "auth_env_vars": [],
        "alt_auth_env_vars": [],
        "default_max_faces": 300_000,
        "pbr_max_res": "2K",
        "export_formats": ["glb", "obj"],
        "anime_strengths": ["Best $0 local model for 3-view anime character turnarounds (front/side/back) with Turbo + FlashVDM support"],
        "engine_compatibility": {
            "godot": "Local Gradio / Python -> Blender 5.2 -> .glb (non-EU/UK/KR only)",
            "unity": "Local Gradio / Python -> Blender 5.2 -> .glb/.fbx (non-EU/UK/KR only)",
            "unreal": "Local Gradio / Python -> Blender 5.2 -> .glb/.fbx (non-EU/UK/KR only)",
            "web": "Local .glb (non-EU/UK/KR only)",
            "custom": "Local .glb (non-EU/UK/KR only)",
        },
        "recommended_for_global_commercial": False,
    },
    "hunyuan3d-2mini": {
        "display_name": "Tencent Hunyuan3D 2mini (Free Local Lightweight Shape Model — 0.6B)",
        "track": "local_community_weights",
        "cost_model": "$0 local GPU inference (royalty-free 0.6B weights; <=6 GB VRAM shape)",
        "license_id": "LicenseRef-Tencent-Hunyuan-3D-2.0-Community",
        "license_summary": "Royalty-free ($0) local lightweight weights under Tencent Hunyuan 3D 2.0 Community License: HARD EXCLUSION in EU, UK, and South Korea; 1,000,000 MAU cap.",
        "regional_exclusions": ["EU", "UK", "KR"],
        "mau_cap": COMMUNITY_LICENSE_MAU_CAP,
        "auth_env_vars": [],
        "alt_auth_env_vars": [],
        "default_max_faces": 200_000,
        "pbr_max_res": "2K",
        "export_formats": ["glb", "obj"],
        "anime_strengths": ["Fastest $0 local blockout/prop generator on low-VRAM GPUs with Turbo + FlashVDM"],
        "engine_compatibility": {
            "godot": "Local Gradio / Python -> .glb (non-EU/UK/KR only)",
            "unity": "Local Gradio / Python -> .glb/.fbx (non-EU/UK/KR only)",
            "unreal": "Local Gradio / Python -> .glb/.fbx (non-EU/UK/KR only)",
            "web": "Local .glb (non-EU/UK/KR only)",
            "custom": "Local .glb (non-EU/UK/KR only)",
        },
        "recommended_for_global_commercial": False,
    },
}

MODEL_ALIASES: dict[str, str] = {
    "hy-3d-3.6": "hy-3d-3.6",
    "hunyuan3d-3.6": "hy-3d-3.6",
    "hunyuan-3d-3.6": "hy-3d-3.6",
    "3.6": "hy-3d-3.6",
    "hy-3d-3.1": "hy-3d-3.1",
    "hunyuan3d-3.1": "hy-3d-3.1",
    "3.1": "hy-3d-3.1",
    "hy-3d-3.0": "hy-3d-3.0",
    "hunyuan3d-3.0": "hy-3d-3.0",
    "3.0": "hy-3d-3.0",
    "hunyuan3d-2.1": "hunyuan3d-2.1",
    "hy-3d-2.1": "hunyuan3d-2.1",
    "2.1": "hunyuan3d-2.1",
    "hunyuan3d-2.0": "hunyuan3d-2.0",
    "hunyuan3d-2": "hunyuan3d-2.0",
    "2.0": "hunyuan3d-2.0",
    "hunyuan3d-2mv": "hunyuan3d-2mv",
    "hy-3d-2mv": "hunyuan3d-2mv",
    "2mv": "hunyuan3d-2mv",
    "hunyuan3d-2mini": "hunyuan3d-2mini",
    "hy-3d-2mini": "hunyuan3d-2mini",
    "2mini": "hunyuan3d-2mini",
}

TASK_CREDIT_COSTS: dict[str, int] = {
    "single-image": 55,
    "multi-image": 75,
    "text-to-3d": 55,
    "geometry-only": 30,
    "ultra-highpoly": 100,
}

ADDON_CREDIT_COSTS: dict[str, int] = {
    "retopology": 50,
    "texture": 30,
    "component": 30,
    "rigging": 10,
    "uv": 10,
    "format": 5,
}

ANIME_PRESETS: dict[str, dict[str, Any]] = {
    "anime-hero": {
        "target_tris": 30000,
        "lod_ratios": [1.0, 0.55, 0.25, 0.10],
        "tex_resolution": 2048,
        "recommended_task": "multi-image",
        "recommended_addons": ["component", "uv"],
        "pose_requirement": "30-45 degree A-pose with empty hands, separated hair silhouette, flat orthographic front/side/back views",
        "shader_targets": {
            "godot": "godot-vrm / MToon (MIT) with 2-band cel ramp + face SDF shadow mask",
            "unity": "lilToon (MIT) or UniVRM MToon10 on URP with Rim/MatCap + inverted-hull outline",
            "unreal": "Unlit/Stylized Toon Material Instance with stepped lighting ramp + Sobel/inverted-hull outline",
            "web": "Three.js MeshToonMaterial with 3-step DataTexture gradientMap + KTX2 textures",
            "custom": "Cel/Toon ramp shader over delighted [30-240 sRGB] diffuse + face normal/SDF map",
        },
    },
    "anime-npc": {
        "target_tris": 12000,
        "lod_ratios": [1.0, 0.50, 0.20],
        "tex_resolution": 1024,
        "recommended_task": "single-image",
        "recommended_addons": ["rigging", "uv"],
        "pose_requirement": "30-45 degree A-pose with clean silhouette for humanoid retargeting",
        "shader_targets": {
            "godot": "MToon (MIT) shared material atlas",
            "unity": "lilToon (MIT) / URP Toon",
            "unreal": "Shared Toon Material Instance",
            "web": "Three.js MeshToonMaterial + Meshopt",
            "custom": "Shared cel/toon pipeline",
        },
    },
    "anime-prop": {
        "target_tris": 3500,
        "lod_ratios": [1.0, 0.45, 0.15],
        "tex_resolution": 1024,
        "recommended_task": "single-image",
        "recommended_addons": ["uv"],
        "pose_requirement": "Clean neutral-lit reference image on solid background with zero perspective distortion",
        "shader_targets": {
            "godot": "StandardMaterial3D or Stylized Toon ORM + -convcolonly hull",
            "unity": "URP Lit / lilToon + convex MeshCollider",
            "unreal": "UE5 Interchange ORM Material + UCX_ convex hull",
            "web": "Three.js MeshStandardMaterial / MeshToonMaterial + KTX2",
            "custom": "glTF 2.0 ORM PBR or cel-ramp shader",
        },
    },
    "environment-prop": {
        "target_tris": 5000,
        "lod_ratios": [1.0, 0.50, 0.20, 0.08],
        "tex_resolution": 2048,
        "recommended_task": "single-image",
        "recommended_addons": ["retopology", "uv"],
        "pose_requirement": "Orthographic/flat-lit reference; keep modular grid pieces on 0.25/0.5/1/2/4 m bounds",
        "shader_targets": {
            "godot": "StandardMaterial3D ORM [30-240 sRGB] + -colonly",
            "unity": "URP Lit MaskMap/ORM + MeshCollider",
            "unreal": "UE5 Nanite or LOD0-LOD3 Material + UCX_",
            "web": "Three.js MeshStandardMaterial + KTX2 + Meshopt",
            "custom": "glTF 2.0 linear ORM PBR",
        },
    },
}

ENGINE_GUIDES: dict[str, dict[str, Any]] = {
    "godot": {
        "engine": "Godot 4.7+",
        "preferred_format": "glb (uncompressed for stock GLTFDocument)",
        "staged_root": "game/assets/models/<snake_name>/ (or game/assets/original/characters/)",
        "scale_and_axis": "1 unit = 1 m, +Y up, -Z forward, OpenGL +Y normals, bottom-center pivot (0,0,0)",
        "collision": "Attach -colonly or -convcolonly Blender child nodes; dynamic anime characters use CapsuleShape3D",
        "anime_shading": "Pair delighted [30-240 sRGB] albedo + ORM with MIT godot-vrm / MToon shader, 2-step cel ramp, inverted-hull outline, and SpringBone/SkeletonModifier3D hair & skirt physics",
        "hunyuan_version_note": "Both Hy3D 3.6 (cloud API) and legacy Hunyuan3D-2/2.1 (local) import via standard .glb after mandatory Blender 5.2 retopo/rig cleanup; no official native Godot editor plugin exists.",
    },
    "unity": {
        "engine": "Unity 6 (6000.3 LTS)",
        "preferred_format": "glb (via free com.unity.cloud.gltfast) or fbx (Humanoid rig)",
        "staged_root": "game/unity/Assets/ThirdParty/Hunyuan3d/Models/<PascalName>/",
        "scale_and_axis": "1 unit = 1 m, +Y up, +Z forward, OpenGL +Y normals",
        "collision": "Attach primitive/convex MeshCollider or CharacterController capsule on prefab root",
        "anime_shading": "Switch FBX rig to Humanoid (Avatar config + Mixamo/UniRig compatibility); assign MIT lilToon or UniVRM MToon10 on URP with shadow ramp, rim light, and MagicaCloth/SpringBone hair physics",
        "hunyuan_version_note": "Both Hy3D 3.6 and legacy Hunyuan3D-2/2.1 import via .fbx/.glb after Blender 5.2 cleanup; no official built-in Unity plugin exists.",
    },
    "unreal": {
        "engine": "Unreal Engine 5 (UE 5.8)",
        "preferred_format": "glb (UE5 Interchange native auto-scales 1m->100cm & flips +Y->-Y normals) or fbx (100x cm scale)",
        "staged_root": "game/unreal/Content/ThirdParty/Hunyuan3d/Models/SM_<PascalName>/",
        "scale_and_axis": "1 unit = 1 cm, +Z up, DirectX -Y green-channel normals",
        "collision": "Convex hulls named UCX_<MeshName>_00; characters use PhysicsAsset + CapsuleComponent",
        "anime_shading": "Map skeletal mesh via UE5 IK Rig to UE5 Mannequin; plug delighted albedo/ORM/normal maps into stylized Toon Material Instance (stepped shading + Fresnel rim + PostProcess or inverted-hull outline) and KawaiiPhysics/AnimDynamics for hair",
        "hunyuan_version_note": "Both Hy3D 3.6 and legacy Hunyuan3D-2/2.1 import via Interchange .glb or 100x .fbx after Blender 5.2 cleanup; no official built-in UE5 plugin exists.",
    },
    "web": {
        "engine": "Web (Three.js r187 / TypeScript / Vite / WebGL2 / WebGPU)",
        "preferred_format": "glb with self-hosted Meshopt & KTX2 (UASTC normals/ORM, ETC1S diffuse)",
        "staged_root": "game/public/assets/models/<snake_name>/",
        "scale_and_axis": "1 unit = 1 m, +Y up, right-handed, OpenGL +Y normals",
        "collision": "Separate low-poly collider metadata for Rapier/Jolt-WASM",
        "anime_shading": "Load with GLTFLoader + SkeletonUtils.clone; apply MeshToonMaterial or custom GLSL cel shader with 3-step NearestFilter DataTexture ramp",
        "hunyuan_version_note": "Both Hy3D 3.6 and legacy Hunyuan3D-2/2.1 target Web via cleaned & Meshopt/KTX2-compressed .glb.",
    },
    "custom": {
        "engine": "Custom / Self-Made Engine (C++ / Rust / Zig / SDL3 / wgpu)",
        "preferred_format": "glb (glTF 2.0 standard)",
        "staged_root": "game/assets/models/<snake_name>/",
        "scale_and_axis": "1 unit = 1 m, +Y up right-handed default (declare normal_convention in engine_manifest.json)",
        "collision": "Dedicated low-poly convex hull mesh or sidecar JSON",
        "anime_shading": "Consume glTF 2.0 baseColor + linear ORM + optional face SDF texture in custom cel/toon pass",
        "hunyuan_version_note": "Standard glTF 2.0 .glb output works uniformly across Hy3D 3.6 and legacy 2.x.",
    },
}


def resolve_hunyuan_model(raw: str) -> str:
    norm = re.sub(r"[\s_\[\]()]+", "-", raw.strip().lower()).strip("-")
    if norm in MODEL_ALIASES:
        return MODEL_ALIASES[norm]
    raise ValueError(
        f"Unknown Hunyuan3D version '{raw}'. Supported versions: {', '.join(sorted(HUNYUAN3D_VERSIONS))}"
    )


def _normalize_regions(raw_regions: str | list[str]) -> list[str]:
    if isinstance(raw_regions, str):
        items = [part.strip().upper().replace(" ", "_") for part in raw_regions.split(",") if part.strip()]
    else:
        items = [str(part).strip().upper().replace(" ", "_") for part in raw_regions if str(part).strip()]
    normalized: list[str] = []
    alias_map = {
        "WORLDWIDE": ["US", "EU", "UK", "JP", "KR"],
        "GLOBAL": ["US", "EU", "UK", "JP", "KR"],
        "EUROPE": ["EU"],
        "UNITED_KINGDOM": ["UK"],
        "GB": ["UK"],
        "SOUTH_KOREA": ["KR"],
        "KOREA": ["KR"],
    }
    for item in items:
        for mapped in alias_map.get(item, [item]):
            if mapped not in normalized:
                normalized.append(mapped)
    return normalized or ["US", "EU", "UK", "JP", "KR"]


def run_preflight(
    model: str = "hy-3d-3.6",
    *,
    regions: str | list[str] = "US,EU,UK,JP,KR",
    expected_mau: int = 100_000,
    studio_mode: str = "ai_first_autonomous",
    region_endpoint: str = "intl-sg",
    enterprise_license_id: str = "",
) -> dict[str, Any]:
    canonical = resolve_hunyuan_model(model)
    spec = HUNYUAN3D_VERSIONS[canonical]
    region_list = _normalize_regions(regions)
    errors: list[str] = []
    warnings: list[str] = []

    if region_endpoint not in TOKENHUB_ENDPOINTS:
        errors.append(
            f"Unsupported region endpoint '{region_endpoint}' (choose one of: {', '.join(sorted(TOKENHUB_ENDPOINTS))})"
        )

    if studio_mode == "human_only":
        errors.append(
            "PRODUCTION.md studio_mode='human_only' prohibits shipping generative AI 3D assets (switch to ai_first_autonomous or hybrid_ai at M0 if authorized by project owner)."
        )

    tokenhub_key_set = bool(os.environ.get("TENCENT_TOKENHUB_API_KEY", "").strip())
    classic_keys_set = bool(
        os.environ.get("TENCENTCLOUD_SECRET_ID", "").strip()
        and os.environ.get("TENCENTCLOUD_SECRET_KEY", "").strip()
    )
    credentials_ready = tokenhub_key_set or classic_keys_set

    if spec["track"] == "local_community_weights":
        blocked_hits = [r for r in region_list if r in COMMUNITY_LICENSE_EXCLUDED_REGIONS]
        if blocked_hits and not enterprise_license_id.strip():
            errors.append(
                f"{canonical} uses {spec['license_id']} which EXCLUDES {', '.join(blocked_hits)}. "
                f"Use hy-3d-3.6 via Tencent Cloud International TokenHub commercial API, local MIT TRELLIS.2, "
                f"or pass --enterprise-license-id after acquiring a direct commercial license from hunyuan3d@tencent.com."
            )
        if expected_mau > COMMUNITY_LICENSE_MAU_CAP and not enterprise_license_id.strip():
            errors.append(
                f"{canonical} Community License caps commercial use at {COMMUNITY_LICENSE_MAU_CAP:,} MAU "
                f"(planned: {expected_mau:,}); acquire an enterprise commercial license or use hy-3d-3.6 TokenHub API."
            )
        warnings.append(
            "Local weights security rule: download .safetensors checkpoints only from official Hugging Face tencent/Hunyuan3D-* repos (never load .pkl/.ckpt/.pt)."
        )
    else:
        if not credentials_ready:
            warnings.append(
                "No local Tencent Cloud API credentials detected (TENCENT_TOKENHUB_API_KEY or TENCENTCLOUD_SECRET_ID+TENCENTCLOUD_SECRET_KEY). "
                "License & credentials cannot be auto-granted by an AI agent; complete manual account/ToS activation below before live API calls."
            )
        warnings.append(
            "Commercial shipping disclosures required: log visual_provenance.json + human_authorship_ledger.json (USCO Part 2), "
            "C2PA provenance (EU AI Act Art. 50), and Steam Jan 16, 2026 Pre-Generated AI disclosure."
        )

    vp_check = vp.check_visual_model(canonical)
    license_acquisition_steps = (
        [
            "1. Create or sign in to a Tencent Cloud International account at https://www.tencentcloud.com/ (an AI agent cannot legally accept clickwrap Terms of Service on your behalf).",
            "2. Open Tencent Cloud TokenHub (or HY 3D Global Console) and accept the Tencent Cloud International Terms of Service, Tencent HY 3D Global API Online Terms, and DPSA.",
            "3. Claim the New User Free Trial Package if eligible (100 free credits for hy-3d-3.6 valid 1 year; 1 credit = $0.02 USD; failed/moderated jobs cost 0 credits) or enable postpaid/prepaid credit billing.",
            "4. Generate a TokenHub API key scoped to hy-3d-3.6 (or Tencent Cloud SecretId/SecretKey for classic SubmitHunyuanTo3DProJob) and store it strictly in local env / encrypted CI secrets: TENCENT_TOKENHUB_API_KEY (never commit to Git).",
            "5. Log the activation date, account tier, and approved scope in PRODUCTION.md at M0 with policy_analyst.",
        ]
        if spec["track"] == "cloud_commercial_api"
        else [
            "1. Verify target release territories exclude EU, UK, and South Korea AND total product MAU <= 1,000,000.",
            "2. Legacy local Hunyuan3D-2 submodule is removed from this studio template (EU/UK/SK Community License exclusion); prefer Option 1 MIT pixal3d-cpp for worldwide $0 generation, or clone upstream externally only for non-EU/UK/SK prototyping with .safetensors weights.",
            "3. For global releases including EU/UK/South Korea or >1M MAU, switch to hy-3d-3.6 via Tencent Cloud International TokenHub or negotiate a direct enterprise license via hunyuan3d@tencent.com.",
        ]
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "model": canonical,
        "display_name": spec["display_name"],
        "track": spec["track"],
        "license_id": spec["license_id"],
        "license_summary": spec["license_summary"],
        "visual_pipeline_allowed_by_default": vp_check.allowed,
        "studio_mode": studio_mode,
        "target_regions": region_list,
        "expected_mau": expected_mau,
        "enterprise_license_id": enterprise_license_id.strip() or None,
        "region_endpoint": region_endpoint,
        "tokenhub_base_url": TOKENHUB_ENDPOINTS.get(region_endpoint),
        "classic_ai3d_url": CLASSIC_AI3D_ENDPOINTS.get(region_endpoint),
        "credentials_detected": {
            "TENCENT_TOKENHUB_API_KEY": tokenhub_key_set,
            "TENCENTCLOUD_SECRET_ID_AND_KEY": classic_keys_set,
            "ready_for_live_api": credentials_ready,
        },
        "errors": errors,
        "warnings": warnings,
        "license_acquisition_steps": license_acquisition_steps,
    }


def estimate_cost(
    task: str = "multi-image",
    *,
    addons: list[str] | None = None,
    count: int = 1,
    apply_trial_credits: bool = True,
) -> dict[str, Any]:
    if task not in TASK_CREDIT_COSTS:
        raise ValueError(f"Unsupported task '{task}' (choose from: {', '.join(sorted(TASK_CREDIT_COSTS))})")
    if count < 1:
        raise ValueError("count must be >= 1")
    clean_addons: list[str] = []
    for raw_a in addons or []:
        a = raw_a.strip().lower()
        if not a:
            continue
        if a not in ADDON_CREDIT_COSTS:
            raise ValueError(f"Unsupported add-on '{a}' (choose from: {', '.join(sorted(ADDON_CREDIT_COSTS))})")
        if a not in clean_addons:
            clean_addons.append(a)

    base_credits = TASK_CREDIT_COSTS[task]
    addon_credits = sum(ADDON_CREDIT_COSTS[a] for a in clean_addons)
    credits_per_asset = base_credits + addon_credits
    total_credits = credits_per_asset * count
    trial_applied = min(total_credits, NEW_USER_TRIAL_CREDITS) if apply_trial_credits else 0
    billable_credits = max(0, total_credits - trial_applied)

    return {
        "schema_version": SCHEMA_VERSION,
        "model": "hy-3d-3.6",
        "credit_usd": CREDIT_USD,
        "task": task,
        "base_credits_per_asset": base_credits,
        "addons": {a: ADDON_CREDIT_COSTS[a] for a in clean_addons},
        "credits_per_asset": credits_per_asset,
        "usd_per_asset": round(credits_per_asset * CREDIT_USD, 2),
        "asset_count": count,
        "total_credits": total_credits,
        "gross_usd": round(total_credits * CREDIT_USD, 2),
        "new_user_trial_credits_applied": trial_applied,
        "billable_credits": billable_credits,
        "estimated_billable_usd": round(billable_credits * CREDIT_USD, 2),
        "failed_job_credit_cost": 0,
    }


def build_generation_request(
    *,
    model: str = "hy-3d-3.6",
    api_style: str = "tokenhub",
    region_endpoint: str = "intl-sg",
    preset: str = "anime-hero",
    prompt: str = "",
    image_paths: list[Path] | None = None,
    image_urls: list[str] | None = None,
    export_format: str = "glb",
    enable_pbr: bool = True,
    max_faces: int | None = None,
    addons: list[str] | None = None,
) -> dict[str, Any]:
    canonical = resolve_hunyuan_model(model)
    spec = HUNYUAN3D_VERSIONS[canonical]
    if spec["track"] != "cloud_commercial_api":
        raise ValueError(
            f"build-request only targets cloud API versions (hy-3d-3.6, hy-3d-3.1, hy-3d-3.0); got '{canonical}'."
        )
    if region_endpoint not in TOKENHUB_ENDPOINTS:
        raise ValueError(f"Unsupported region_endpoint '{region_endpoint}'")
    if preset not in ANIME_PRESETS:
        raise ValueError(f"Unsupported preset '{preset}' (choose from: {', '.join(sorted(ANIME_PRESETS))})")
    if export_format not in spec["export_formats"]:
        raise ValueError(f"Unsupported export_format '{export_format}' for {canonical} (allowed: {spec['export_formats']})")

    imgs = image_paths or []
    urls = [u.strip() for u in (image_urls or []) if u.strip()]
    if prompt.strip() and (imgs or urls) and api_style == "classic-ai3d":
        raise ValueError(
            "Classic SubmitHunyuanTo3DProJob requires Prompt OR ImageBase64/ImageUrl mutually exclusively."
        )
    if not prompt.strip() and not imgs and not urls:
        raise ValueError("Provide at least --prompt, --image, or --image-url.")

    texts_to_screen = [prompt, *(str(p) for p in imgs), *urls]
    rip_violations = ap.check_ripped_or_fan_only_ip(texts=texts_to_screen, filenames=[p.name for p in imgs])
    if rip_violations:
        raise ValueError(f"Anime IP / Rip Red-List blocked generation request: {'; '.join(rip_violations)}")

    encoded_images: list[dict[str, Any]] = []
    for img_path in imgs:
        if not img_path.is_file():
            raise FileNotFoundError(f"Reference image not found: {img_path}")
        raw = img_path.read_bytes()
        if len(raw) > 6 * 1024 * 1024:
            raise ValueError(f"Reference image '{img_path.name}' exceeds 6 MB API upload ceiling ({len(raw)} bytes)")
        encoded_images.append(
            {
                "filename": img_path.name,
                "size_bytes": len(raw),
                "sha256": vp.sha256_file(img_path),
                "base64_preview": base64.b64encode(raw[:24]).decode("ascii") + "...",
                "base64_length": len(base64.b64encode(raw)),
            }
        )

    preset_cfg = ANIME_PRESETS[preset]
    task_kind = "multi-image" if (len(imgs) + len(urls)) > 1 else ("single-image" if (imgs or urls) else "text-to-3d")
    cost_est = estimate_cost(task_kind, addons=addons or preset_cfg["recommended_addons"], count=1)

    if api_style == "classic-ai3d":
        model_ver = canonical.replace("hy-3d-", "")
        payload: dict[str, Any] = {
            "Action": "SubmitHunyuanTo3DProJob",
            "Version": "2023-09-01",
            "Region": "ap-singapore" if region_endpoint == "intl-sg" else ("na-siliconvalley" if region_endpoint == "us-sv" else "ap-guangzhou"),
            "Model": model_ver,
            "EnablePBR": enable_pbr,
            "ResultFormat": export_format.upper(),
        }
        if max_faces is not None:
            payload["FaceCount"] = max_faces
        if prompt.strip():
            payload["Prompt"] = prompt.strip()[:1024]
        elif urls:
            payload["ImageUrl"] = urls[0]
        elif encoded_images:
            payload["ImageBase64"] = f"<base64:{encoded_images[0]['filename']}:{encoded_images[0]['base64_length']}chars>"
        endpoint = CLASSIC_AI3D_ENDPOINTS[region_endpoint]
        auth_scheme = "TC3-HMAC-SHA256 (TENCENTCLOUD_SECRET_ID / TENCENTCLOUD_SECRET_KEY)"
    else:
        content_parts: list[dict[str, Any]] = []
        if prompt.strip():
            content_parts.append({"type": "text", "text": prompt.strip()[:1024]})
        for u in urls:
            content_parts.append({"type": "image_url", "image_url": {"url": u}})
        for ei in encoded_images:
            content_parts.append(
                {
                    "type": "image_base64_ref",
                    "filename": ei["filename"],
                    "sha256": ei["sha256"],
                    "base64_length": ei["base64_length"],
                }
            )
        payload = {
            "model": canonical,
            "task_mode": task_kind,
            "enable_pbr": enable_pbr,
            "export_format": export_format,
            "max_faces": max_faces or spec["default_max_faces"],
            "addons": list(addons if addons is not None else preset_cfg["recommended_addons"]),
            "messages": [{"role": "user", "content": content_parts}],
        }
        endpoint = f"{TOKENHUB_ENDPOINTS[region_endpoint]}/chat/completions"
        auth_scheme = "Authorization: Bearer $TENCENT_TOKENHUB_API_KEY"

    return {
        "schema_version": SCHEMA_VERSION,
        "model": canonical,
        "api_style": api_style,
        "endpoint": endpoint,
        "auth_scheme": auth_scheme,
        "preset": preset,
        "anime_preset_guidance": preset_cfg,
        "reference_images": encoded_images,
        "cost_estimate": cost_est,
        "payload": payload,
    }


def execute_tokenhub_request(request_bundle: dict[str, Any], *, timeout_s: int = 60) -> dict[str, Any]:
    api_key = os.environ.get("TENCENT_TOKENHUB_API_KEY", "").strip()
    if not api_key:
        raise PermissionError(
            "Cannot execute live TokenHub call: TENCENT_TOKENHUB_API_KEY is not set. "
            "Run `python scripts/hunyuan3d_pipeline.py preflight` for license & API key setup steps."
        )
    if request_bundle.get("api_style") != "tokenhub":
        raise ValueError("--execute currently supports --api-style tokenhub only.")
    endpoint = str(request_bundle["endpoint"])
    if not endpoint.startswith("https://"):
        raise ValueError(f"Refusing non-HTTPS endpoint: {endpoint}")
    body = json.dumps(request_bundle["payload"]).encode("utf-8")
    req = Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "GameStudioHunyuan3DPipeline/1.0",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return {"status": resp.status, "response": json.loads(raw)}
    except HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"TokenHub HTTP {exc.code}: {err_body}") from exc
    except URLError as exc:
        raise RuntimeError(f"TokenHub network error: {exc.reason}") from exc


def emit_blender_cleanup_script(
    *,
    engine: str = "godot",
    preset: str = "anime-hero",
    target_tris: int | None = None,
    add_collision_hull: bool = False,
) -> str:
    if engine not in ENGINE_GUIDES:
        raise ValueError(f"Unsupported engine '{engine}'")
    if preset not in ANIME_PRESETS:
        raise ValueError(f"Unsupported preset '{preset}'")
    budget_tris = target_tris or int(ANIME_PRESETS[preset]["target_tris"])
    export_ext = "fbx" if engine == "unreal" else "glb"
    scale_val = 100.0 if engine == "unreal" else 1.0
    col_suffix = "-convcolonly" if engine == "godot" else ("UCX_" if engine == "unreal" else "")

    lines = [
        "import bpy",
        "import bmesh",
        "import mathutils",
        "import os",
        "import sys",
        "",
        "argv = sys.argv[sys.argv.index('--') + 1:]",
        "src_path = argv[0]",
        "dst_path = argv[1]",
        f"TARGET_TRIS = {budget_tris}",
        f"TARGET_ENGINE = {engine!r}",
        f"DEFAULT_EXPORT_EXT = {export_ext!r}",
        f"FBX_SCALE = {scale_val}",
        f"ADD_COLLISION_HULL = {bool(add_collision_hull)!r}",
        f"COLLISION_MARKER = {col_suffix!r}",
        "",
        "bpy.ops.wm.read_factory_settings(use_empty=True)",
        "ext_in = os.path.splitext(src_path)[1].lower()",
        "if ext_in in ('.glb', '.gltf'):",
        "    bpy.ops.import_scene.gltf(filepath=src_path)",
        "elif ext_in == '.fbx':",
        "    bpy.ops.import_scene.fbx(filepath=src_path)",
        "elif ext_in == '.obj':",
        "    bpy.ops.wm.obj_import(filepath=src_path)",
        "else:",
        "    raise RuntimeError(f'Unsupported Hunyuan3D input format: {ext_in}')",
        "",
        "for obj in list(bpy.data.objects):",
        "    if obj.type in ('CAMERA', 'LIGHT'):",
        "        bpy.data.objects.remove(obj, do_unlink=True)",
        "",
        "meshes = [o for o in bpy.data.objects if o.type == 'MESH']",
        "if not meshes:",
        "    raise RuntimeError('No mesh objects imported from Hunyuan3D file')",
        "",
        "total_tris = sum(len(m.data.loop_triangles) if m.data.loop_triangles else len(m.data.polygons) * 2 for m in meshes)",
        "for m in meshes:",
        "    m.data.calc_loop_triangles()",
        "total_tris = sum(len(m.data.loop_triangles) for m in meshes)",
        "ratio = min(1.0, float(TARGET_TRIS) / float(max(1, total_tris)))",
        "",
        "for m in meshes:",
        "    bpy.context.view_layer.objects.active = m",
        "    bm = bmesh.new()",
        "    bm.from_mesh(m.data)",
        "    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)",
        "    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)",
        "    bm.to_mesh(m.data)",
        "    bm.free()",
        "    if ratio < 0.98:",
        "        dec = m.modifiers.new(name='HunyuanBudgetDecimate', type='DECIMATE')",
        "        dec.ratio = max(0.01, ratio)",
        "        bpy.ops.object.modifier_apply(modifier=dec.name)",
        "",
        "has_armature = any(o.type == 'ARMATURE' for o in bpy.data.objects)",
        "bpy.ops.object.select_all(action='SELECT')",
        "if not has_armature:",
        "    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)",
        "",
        "coords = [o.matrix_world @ mathutils.Vector(corner) for o in meshes for corner in o.bound_box]",
        "min_x = min(c.x for c in coords)",
        "max_x = max(c.x for c in coords)",
        "min_y = min(c.y for c in coords)",
        "max_y = max(c.y for c in coords)",
        "min_z = min(c.z for c in coords)",
        "offset = mathutils.Vector(((min_x + max_x) / 2.0, (min_y + max_y) / 2.0, min_z))",
        "for o in bpy.data.objects:",
        "    if o.parent is None and o.type in ('MESH', 'ARMATURE', 'EMPTY'):",
        "        o.location -= offset",
        "",
        "if ADD_COLLISION_HULL and COLLISION_MARKER:",
        "    hull_src = meshes[0].copy()",
        "    hull_src.data = meshes[0].data.copy()",
        "    hull_name = f'UCX_{meshes[0].name}_00' if COLLISION_MARKER == 'UCX_' else f'{meshes[0].name}{COLLISION_MARKER}'",
        "    hull_src.name = hull_name",
        "    bpy.context.collection.objects.link(hull_src)",
        "    bm = bmesh.new()",
        "    bm.from_mesh(hull_src.data)",
        "    bmesh.ops.convex_hull(bm, input=bm.verts)",
        "    bm.to_mesh(hull_src.data)",
        "    bm.free()",
        "",
        "os.makedirs(os.path.dirname(os.path.abspath(dst_path)), exist_ok=True)",
        "ext_out = os.path.splitext(dst_path)[1].lower().lstrip('.') or DEFAULT_EXPORT_EXT",
        "if ext_out in ('glb', 'gltf'):",
        "    bpy.ops.export_scene.gltf(",
        "        filepath=dst_path,",
        "        export_format='GLB' if ext_out == 'glb' else 'GLTF_SEPARATE',",
        "        export_yup=True,",
        "        export_def_bones=True,",
        "        use_selection=False,",
        "    )",
        "elif ext_out == 'fbx':",
        "    bpy.ops.export_scene.fbx(",
        "        filepath=dst_path,",
        "        global_scale=FBX_SCALE,",
        "        apply_scale_options='FBX_SCALE_ALL',",
        "        axis_forward='-Z',",
        "        axis_up='Y',",
        "        add_leaf_bones=False,",
        "        use_armature_deform_only=True,",
        "        path_mode='COPY',",
        "        embed_textures=True,",
        "    )",
        "else:",
        "    raise RuntimeError(f'Unsupported export format: {ext_out}')",
        "",
        "final_tris = sum(len(o.data.loop_triangles) for o in bpy.data.objects if o.type == 'MESH' and (o.data.calc_loop_triangles() or True))",
        "print(f'HUNYUAN3D_CLEANUP_OK engine={TARGET_ENGINE} tris={final_tris} out={dst_path}')",
    ]
    return "\n".join(lines) + "\n"


def register_hunyuan_asset(
    source_path: Path,
    *,
    project_root: Path,
    asset_id: str,
    model: str = "hy-3d-3.6",
    engine: str = "godot",
    category: str = "character",
    prompt: str = "",
    seed: int = 0,
    c2pa_uri: str = "",
    c2pa_signed: bool = False,
    human_actions: list[str] | None = None,
    studio_mode: str = "ai_first_autonomous",
    target_name: str | None = None,
) -> dict[str, Any]:
    canonical = resolve_hunyuan_model(model)
    check = vp.check_visual_model(canonical)
    if not check.allowed:
        raise ValueError(f"Model '{canonical}' blocked by visual_pipeline gate: {check.reason}")

    ingested = ap.ingest_local_asset(
        source_path,
        project_root=project_root,
        engine=engine,
        asset_id=asset_id,
        asset_type="model",
        spdx_license="LicenseRef-Studio-AI-Generated",
        author=f"Tencent {HUNYUAN3D_VERSIONS[canonical]['display_name']} (Commercial Cloud API)",
        source_url="https://www.tencentcloud.com/",
        target_name=target_name,
        ai_generated=True,
        generator_model=canonical,
        seed=seed,
        c2pa=c2pa_uri,
        category=category,
        trademark_or_rfn_notes="Original anime/game design verified clean of third-party IP; Steam Jan 2026 Pre-Generated AI & EU AI Act Art. 50 disclosure tracked.",
    )
    staged_rel = Path(ingested["derived_outputs"][0]["path"])
    staged_full = project_root / staged_rel
    prov_record = vp.record_visual_provenance(
        project_root,
        asset_id=asset_id,
        asset_path=staged_full,
        generator_model=canonical,
        prompt_text=prompt,
        seed=seed,
        c2pa_signed=bool(c2pa_signed or c2pa_uri),
        human_authorship_actions=human_actions or ["blender_5_2_retopology", "delighting_pbr_calibration"],
        studio_mode=studio_mode,
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "asset_id": asset_id,
        "model": canonical,
        "staged_asset": ingested,
        "visual_provenance": prov_record,
        "director_legal_flag": ingested.get("director_legal_flag"),
    }


FREE_LOCAL_VARIANTS: dict[str, dict[str, Any]] = {
    "2mv": {
        "model_id": "hunyuan3d-2mv",
        "hf_repo": "tencent/Hunyuan3D-2mv",
        "subfolder_standard": "hunyuan3d-dit-v2-mv",
        "subfolder_turbo": "hunyuan3d-dit-v2-mv-turbo",
        "texgen_repo": "tencent/Hunyuan3D-2",
        "params": "1.1B shape + 1.3B paint",
        "vram_gb": "6 GB shape / 16 GB shape+texture",
        "best_for": "Best $0 local option for anime characters using 3-view orthographic turnarounds (front/side/back)",
    },
    "2.0": {
        "model_id": "hunyuan3d-2.0",
        "hf_repo": "tencent/Hunyuan3D-2",
        "subfolder_standard": "hunyuan3d-dit-v2-0",
        "subfolder_turbo": "hunyuan3d-dit-v2-0-turbo",
        "texgen_repo": "tencent/Hunyuan3D-2",
        "params": "1.1B shape + 1.3B paint + 1.3B delight",
        "vram_gb": "6 GB shape / 16 GB shape+texture",
        "best_for": "Standard $0 local single-image shape + texture + built-in delighting via pinned submodule",
    },
    "2mini": {
        "model_id": "hunyuan3d-2mini",
        "hf_repo": "tencent/Hunyuan3D-2mini",
        "subfolder_standard": "hunyuan3d-dit-v2-mini",
        "subfolder_turbo": "hunyuan3d-dit-v2-mini-turbo",
        "texgen_repo": "tencent/Hunyuan3D-2",
        "params": "0.6B shape + 1.3B paint",
        "vram_gb": "<=6 GB shape / 12-16 GB shape+texture",
        "best_for": "Fastest $0 local prop/blockout iteration on constrained VRAM GPUs",
    },
    "2.1": {
        "model_id": "hunyuan3d-2.1",
        "hf_repo": "tencent/Hunyuan3D-2.1",
        "subfolder_standard": "hunyuan3d-dit-v2-1",
        "subfolder_turbo": "hunyuan3d-dit-v2-1",
        "texgen_repo": "tencent/Hunyuan3D-2.1",
        "params": "3.0B shape + 1.3B PBR paint",
        "vram_gb": "10-12 GB shape / 16 GB shape+PBR (--low_vram_mode)",
        "best_for": "Highest-quality $0 local PBR texture synthesis (metallic/roughness/albedo) from Tencent-Hunyuan/Hunyuan3D-2.1",
    },
}


def get_free_local_guide(variant: str = "all", *, turbo: bool = True) -> dict[str, Any]:
    if variant != "all" and variant not in FREE_LOCAL_VARIANTS:
        raise ValueError(f"Unsupported local variant '{variant}' (choose from: all, {', '.join(FREE_LOCAL_VARIANTS)})")
    selected_keys = list(FREE_LOCAL_VARIANTS.keys()) if variant == "all" else [variant]
    variants_out: dict[str, Any] = {}
    for key in selected_keys:
        spec = FREE_LOCAL_VARIANTS[key]
        subfolder = spec["subfolder_turbo"] if turbo else spec["subfolder_standard"]
        flash_flag = " --enable_flashvdm" if turbo and key != "2.1" else ""
        gradio_cmd = (
            f"python gradio_app.py --model_path {spec['hf_repo']} "
            f"--subfolder {subfolder} --texgen_model_path {spec['texgen_repo']} "
            f"--low_vram_mode{flash_flag}"
            if key != "2.1"
            else "git clone https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1 && cd Hunyuan3D-2.1 && python gradio_app.py --low_vram_mode"
        )
        variants_out[key] = {
            **spec,
            "gradio_command": gradio_cmd,
            "python_snippet": (
                "from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline\n"
                "from hy3dgen.texgen import Hunyuan3DPaintPipeline\n"
                f"shape_pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained('{spec['hf_repo']}', subfolder='{subfolder}')\n"
                "mesh = shape_pipe(image='turnaround_front.png')[0]\n"
                f"paint_pipe = Hunyuan3DPaintPipeline.from_pretrained('{spec['texgen_repo']}')\n"
                "textured = paint_pipe(mesh, image='turnaround_front.png')\n"
                "textured.export('raw_output.glb')"
            ),
        }
    return {
        "schema_version": SCHEMA_VERSION,
        "cost_usd": 0.0,
        "summary": "Legacy Hunyuan3D-2.x local submodule was removed from this studio template due to EU/UK/SK Community License exclusions; use Option 1 MIT pixal3d-cpp (TRELLIS.2/Pixal3D) for $0 worldwide shipping or Option 3 on-hold commercial TokenHub hy-3d-3.6.",
        "pinned_submodule_path": None,
        "setup_commands": [
            "git clone https://github.com/Tencent-Hunyuan/Hunyuan3D-2 && cd Hunyuan3D-2",
            "python -m venv .venv && .venv/Scripts/activate",
            "pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128",
            "pip install -r requirements.txt && pip install -e .",
        ],
        "local_api_and_blender_addon": {
            "start_server": "python api_server.py --host 127.0.0.1 --port 8080",
            "blender_addon_file": "blender_addon.py (upstream Tencent-Hunyuan/Hunyuan3D-2)",
            "blender_steps": [
                "1. Only use outside EU/UK/SK under <=1M MAU or with Tencent enterprise license; otherwise use Option 1 MIT pixal3d-cpp.",
                "2. Run python scripts/hunyuan3d_pipeline.py emit-blender-cleanup --engine <godot|unity|unreal|web|custom> before exporting to game/.",
            ],
            "comfyui_option": "Use .safetensors weights only (never .pkl/.ckpt/.pt); prefer Option 1 pixal3d-cpp for global shipping.",
        },
        "free_hosted_options": [
            "Official Hunyuan3D Web Studio (https://3d.hunyuan.tencent.com) — free daily web generations for quick prototyping",
            "Hugging Face Space (https://huggingface.co/spaces/tencent/Hunyuan3D-2) — free zero-GPU browser demo",
            "Tencent Cloud International TokenHub — 100-credit new-user free trial for Option 3 on-hold commercial hy-3d-3.6 (valid 1 year)",
        ],
        "variants": variants_out,
        "legal_boundaries": {
            "license_file": "https://github.com/Tencent-Hunyuan/Hunyuan3D-2/blob/main/LICENSE",
            "royalty_free_permitted": "Free ($0) for local prototyping and commercial use in permitted territories (e.g. US, Canada, Japan) up to 1,000,000 MAU.",
            "hard_restrictions": [
                "EXCLUDES European Union (EU), United Kingdom (UK), and South Korea (KR) for both model AND Outputs (LICENSE Section 1.l & 5.c).",
                "Caps commercial product scale at 1,000,000 MAU without an enterprise license (hunyuan3d@tencent.com).",
                "Prohibits using Outputs to train other non-Hunyuan AI models (Section 5.b).",
                "Requires Notice text attribution when redistributing Tencent Hunyuan 3D 2.0 Works (Section 3.d).",
            ],
            "worldwide_free_alternative": "For $0 local/Colab 3D generation with ZERO EU/UK/KR or MAU restrictions, use mainlined Option 1 MIT pixal3d-cpp (TRELLIS.2-4B + Pixal3D, --webp off, zero nvdiffrast).",
            "worldwide_hunyuan_3_6_option": "For Hunyuan3D 3.6 anime quality shipped worldwide (including EU/UK/KR), enable Option 3 on-hold Tencent Cloud International TokenHub commercial API (hy-3d-3.6).",
        },
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hunyuan3d_pipeline.py",
        description="Tencent Hunyuan3D 3.6 (TokenHub commercial API) & free local 2.x/3.x preflight, cost, request, Blender 5.2 cleanup, engine guide, and provenance CLI.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    lg = sub.add_parser("local-guide", help="Print $0 free local setup, Gradio, FastAPI, Blender add-on, and legal boundary guide for Hunyuan3D-2/2mv/2mini/2.1.")
    lg.add_argument("--variant", choices=("all", *FREE_LOCAL_VARIANTS.keys()), default="all")
    lg.add_argument("--no-turbo", action="store_true")

    pf = sub.add_parser("preflight", help="Audit Hunyuan3D version license, EU/UK/KR territorial eligibility, MAU cap, and API credentials.")
    pf.add_argument("--model", default="hy-3d-3.6")
    pf.add_argument("--regions", default="US,EU,UK,JP,KR")
    pf.add_argument("--expected-mau", type=int, default=100_000)
    pf.add_argument("--mode", choices=("ai_first_autonomous", "hybrid_ai", "human_only"), default="ai_first_autonomous")
    pf.add_argument("--region-endpoint", choices=tuple(TOKENHUB_ENDPOINTS.keys()), default="intl-sg")
    pf.add_argument("--enterprise-license-id", default="")

    ec = sub.add_parser("estimate-cost", help="Estimate Tencent Cloud TokenHub credit & USD cost for hy-3d-3.6 workflows.")
    ec.add_argument("--task", choices=tuple(TASK_CREDIT_COSTS.keys()), default="multi-image")
    ec.add_argument("--addon", action="append", default=[])
    ec.add_argument("--count", type=int, default=1)
    ec.add_argument("--no-trial", action="store_true")

    br = sub.add_parser("build-request", help="Build (and optionally execute) a validated TokenHub or classic AI3D request for hy-3d-3.6/3.1/3.0.")
    br.add_argument("--model", default="hy-3d-3.6")
    br.add_argument("--api-style", choices=("tokenhub", "classic-ai3d"), default="tokenhub")
    br.add_argument("--region-endpoint", choices=tuple(TOKENHUB_ENDPOINTS.keys()), default="intl-sg")
    br.add_argument("--preset", choices=tuple(ANIME_PRESETS.keys()), default="anime-hero")
    br.add_argument("--prompt", default="")
    br.add_argument("--image", dest="images", type=Path, action="append", default=[])
    br.add_argument("--image-url", dest="image_urls", action="append", default=[])
    br.add_argument("--export-format", choices=("glb", "fbx", "obj", "usdz"), default="glb")
    br.add_argument("--no-pbr", action="store_true")
    br.add_argument("--max-faces", type=int, default=None)
    br.add_argument("--addon", action="append", default=None)
    br.add_argument("--output", type=Path, default=None)
    br.add_argument("--execute", action="store_true")

    bc = sub.add_parser("emit-blender-cleanup", help="Emit a headless Blender 5.2 LTS bpy cleanup/retopo/export script for Hunyuan3D outputs.")
    bc.add_argument("--engine", choices=tuple(ENGINE_GUIDES.keys()), default="godot")
    bc.add_argument("--preset", choices=tuple(ANIME_PRESETS.keys()), default="anime-hero")
    bc.add_argument("--target-tris", type=int, default=None)
    bc.add_argument("--add-collision-hull", action="store_true")
    bc.add_argument("--output", type=Path, default=None)

    eg = sub.add_parser("engine-guide", help="Print Hunyuan3D 3.6 & legacy 2.x import/anime-shader guide for target engine(s).")
    eg.add_argument("--engine", choices=("all", *ENGINE_GUIDES.keys()), default="all")

    rg = sub.add_parser("register-asset", help="Stage a cleaned Hunyuan3D asset into game/ with visual_provenance, USCO ledger, and Director legal flag.")
    rg.add_argument("source_path", type=Path)
    rg.add_argument("--id", dest="asset_id", required=True)
    rg.add_argument("--model", default="hy-3d-3.6")
    rg.add_argument("--engine", choices=("godot", "unity", "unreal", "web", "custom"), default="godot")
    rg.add_argument("--category", choices=("character", "creature", "prop", "building", "environment"), default="character")
    rg.add_argument("--prompt", default="")
    rg.add_argument("--seed", type=int, default=0)
    rg.add_argument("--c2pa", default="")
    rg.add_argument("--c2pa-signed", action="store_true")
    rg.add_argument("--human-action", action="append", default=[])
    rg.add_argument("--mode", choices=("ai_first_autonomous", "hybrid_ai", "human_only"), default="ai_first_autonomous")
    rg.add_argument("--as", dest="target_name", default=None)
    rg.add_argument("--project-root", type=Path, default=Path("."))

    sub.add_parser("versions", help="Print the complete Hunyuan3D version comparison matrix (3.6, 3.1, 3.0, 2.1, 2.0).")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "versions":
        print(json.dumps({"schema_version": SCHEMA_VERSION, "versions": HUNYUAN3D_VERSIONS}, indent=2))
        return 0

    if args.command == "local-guide":
        print(json.dumps(get_free_local_guide(args.variant, turbo=not args.no_turbo), indent=2))
        return 0

    if args.command == "preflight":
        res = run_preflight(
            args.model,
            regions=args.regions,
            expected_mau=args.expected_mau,
            studio_mode=args.mode,
            region_endpoint=args.region_endpoint,
            enterprise_license_id=args.enterprise_license_id,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1

    if args.command == "estimate-cost":
        res = estimate_cost(
            args.task,
            addons=args.addon,
            count=args.count,
            apply_trial_credits=not args.no_trial,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "build-request":
        bundle = build_generation_request(
            model=args.model,
            api_style=args.api_style,
            region_endpoint=args.region_endpoint,
            preset=args.preset,
            prompt=args.prompt,
            image_paths=args.images,
            image_urls=args.image_urls,
            export_format=args.export_format,
            enable_pbr=not args.no_pbr,
            max_faces=args.max_faces,
            addons=args.addon,
        )
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
        if args.execute:
            live = execute_tokenhub_request(bundle)
            print(json.dumps({"request": bundle, "live_response": live}, indent=2))
            return 0
        print(json.dumps(bundle, indent=2))
        return 0

    if args.command == "emit-blender-cleanup":
        script_text = emit_blender_cleanup_script(
            engine=args.engine,
            preset=args.preset,
            target_tris=args.target_tris,
            add_collision_hull=args.add_collision_hull,
        )
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(script_text, encoding="utf-8")
            print(json.dumps({"written": str(args.output), "engine": args.engine, "preset": args.preset}, indent=2))
            return 0
        print(script_text, end="")
        return 0

    if args.command == "engine-guide":
        if args.engine == "all":
            print(json.dumps({"schema_version": SCHEMA_VERSION, "engines": ENGINE_GUIDES, "anime_presets": ANIME_PRESETS}, indent=2))
        else:
            print(json.dumps({"schema_version": SCHEMA_VERSION, "engine": ENGINE_GUIDES[args.engine], "anime_presets": ANIME_PRESETS}, indent=2))
        return 0

    if args.command == "register-asset":
        res = register_hunyuan_asset(
            args.source_path,
            project_root=args.project_root,
            asset_id=args.asset_id,
            model=args.model,
            engine=args.engine,
            category=args.category,
            prompt=args.prompt,
            seed=args.seed,
            c2pa_uri=args.c2pa,
            c2pa_signed=args.c2pa_signed,
            human_actions=args.human_action or None,
            studio_mode=args.mode,
            target_name=args.target_name,
        )
        print(json.dumps(res, indent=2))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
