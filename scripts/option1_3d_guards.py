from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.character_retopo_guards import CHARACTER_RETOPO_APPROVED_MODELS, CHARACTER_RETOPO_BLOCKED_MODELS
from scripts.extended_3d_guards import apply_extended_3d_guards
from scripts.transitive_license_audit import BLOCKED_NC_COMPONENTS

OPTION1_COMMERCIAL_MODELS: dict[str, dict[str, Any]] = {
    "pixal3d-cpp": {
        "runtime": "local_rtx5080",
        "license": "MIT-with-Meta-DINOv3-AUP",
        "domain": "image_to_3d_ggml",
        "min_vram_gb": 10,
        "recommended_vram_gb": 16,
        "note": "Mainline Option 1 C++/GGML runtime (TRELLIS.2-4B 1-view + Pixal3D 4-view, --webp off, MIT BiRefNet + MIT xatlas, zero nvdiffrast); local RTX 5080 or colab CLI Linux GPU burst; Meta DINOv3 §1(b)(v) bars firearms/military assets",
    },
    "pixal3d": {
        "runtime": "local_rtx5080",
        "license": "MIT-with-Meta-DINOv3-AUP",
        "domain": "multiview_to_3d",
        "min_vram_gb": 10,
        "recommended_vram_gb": 16,
        "note": "Run via pixal3d-cpp (--webp off) to avoid NC nvdiffrast and BRIA RMBG 2.0; Meta DINOv3 §1(b)(v) bars firearms/military assets",
    },
    "trellis.2": {
        "runtime": "local_rtx5080",
        "license": "MIT-with-Meta-DINOv3-AUP",
        "domain": "image_to_3d",
        "min_vram_gb": 10,
        "recommended_vram_gb": 16,
        "note": "Run via pixal3d-cpp (--webp off, MIT BiRefNet) or nvdiffrast-free ComfyUI; never pull NC briaai/RMBG-2.0 or nvdiffrast; Meta DINOv3 §1(b)(v) bars firearms/military assets",
    },
    "sam-2": {"runtime": "local_rtx5080", "license": "Apache-2.0", "domain": "2d_segmentation", "min_vram_gb": 4},
    "flux.2-klein-4b": {
        "runtime": "local_rtx5080",
        "license": "Apache-2.0",
        "domain": "2d_stage0_concept",
        "min_vram_gb": 5,
        "note": "Mainline Option 1 Apache-2.0 local 2D/Stage 0 model (Qwen3-4B Apache-2.0 encoder); never substitute NC flux.2-klein-9b or flux.2-dev",
    },
    "qwen-image-edit-2511": {
        "runtime": "local_rtx5080",
        "license": "Apache-2.0",
        "domain": "2d_stage0_edit",
        "min_vram_gb": 10,
        "note": "Apache-2.0 local Stage 0 turnaround/pose editor (GGUF); never substitute NC qwen-image-2.1",
    },
    "qwen-image-edit": {
        "runtime": "local_rtx5080",
        "license": "Apache-2.0",
        "domain": "2d_stage0_edit",
        "min_vram_gb": 10,
        "note": "Alias for Apache-2.0 qwen-image-edit-2511; never substitute NC qwen-image-2.1",
    },
    "ic-light-v1": {
        "runtime": "local_rtx5080",
        "license": "Apache-2.0",
        "domain": "2d_stage0_relight",
        "min_vram_gb": 6,
        "note": "Apache-2.0 SD 1.5 Stage 0 shadow-removal relighting; never substitute NC ic-light-v2",
    },
    "mv-adapter": {"runtime": "local_rtx5080", "license": "Apache-2.0", "domain": "2d_multiview_turnaround", "min_vram_gb": 8},
    "skintokens": {
        "runtime": "local_rtx5080",
        "license": "MIT",
        "domain": "auto_rigging",
        "min_vram_gb": 14,
        "recommended_vram_gb": 16,
        "note": "MIT UniRig successor; >=14 GB VRAM on RTX 5080 or burst via colab CLI Linux GPU to avoid Windows sm_120 flash-attn build friction",
    },
    "kimodo-soma": {
        "runtime": "local_or_colab_gpu",
        "license": "NVIDIA-Open-Model-License",
        "domain": "3d_motion_gen",
        "min_vram_gb": 3,
        "recommended_vram_gb": 17,
        "note": "Commercial SOMA/G1-RP weights only (block NC kimodo-smplx); runs natively on colab CLI Linux L4/A100 (~17 GB) or locally with TEXT_ENCODER_DEVICE=cpu (~3 GB) + HF Meta-Llama-3 token",
    },
    "audio2face-3d": {"runtime": "local_rtx5080", "license": "NVIDIA-Open-Model-License", "domain": "3d_facial_viseme", "min_vram_gb": 4},
    "hidream-i1-full": {
        "runtime": "local_rtx5080",
        "license": "MIT-with-Meta-Llama-3.1-Community-Encoder",
        "domain": "2d_concept_fp8",
        "min_vram_gb": 12,
        "note": "Requires gated Meta Llama-3.1-8B encoder (700M MAU / Built with Meta Llama 3 notice); prefer pure Apache-2.0 flux.2-klein-4b or flux.1-schnell",
    },
    "blender-5.3-bpy": {"runtime": "local_rtx5080", "license": "GPL-tool-unrestricted-output", "domain": "3d_dcc", "min_vram_gb": 4},
    "gemini-nano-banana-2.1": {
        "runtime": "commercial_api",
        "license": "Commercial-API-Google-Ultra",
        "domain": "2d_stage0_concept_turnaround",
        "min_vram_gb": 0,
        "note": "Paid Gemini API / Google AI Ultra monthly GenAI & Cloud credits (use paid billing project key, not free consumer tier)",
    },
    "nano-banana-pro": {
        "runtime": "commercial_api",
        "license": "Commercial-API-Google-Ultra",
        "domain": "2d_stage0_concept_turnaround",
        "min_vram_gb": 0,
        "note": "Paid Gemini API / Google AI Ultra monthly GenAI & Cloud credits (use paid billing project key, not free consumer tier)",
    },
    "hi3d-v3.0": {
        "runtime": "commercial_api",
        "license": "Commercial-API-OnHold-M0",
        "domain": "3d_mesh_pbr_hero",
        "min_vram_gb": 0,
        "note": "Option 3 ON-HOLD paid commercial tier (Rapidata #1 Elo 1378; 2048^3 + 8K PBR); requires M0 owner budget approval and browser verification of hi3d.ai ToS §4.3 before enabling",
    },
    "meshy-7.5": {
        "runtime": "commercial_api",
        "license": "Commercial-API-OnHold-M0",
        "domain": "3d_mesh_pbr_rig",
        "min_vram_gb": 0,
        "note": "Option 3 ON-HOLD paid Pro/API tier (Rapidata #2; add_low_poly + auto-rig + official MIT MCP); requires M0 owner budget approval and browser ToS check (free tier CC-BY-4.0 blocked for shipping)",
    },
    "meshy-7.1": {
        "runtime": "commercial_api",
        "license": "Commercial-API-OnHold-M0",
        "domain": "3d_mesh_pbr_rig",
        "min_vram_gb": 0,
        "note": "Option 3 ON-HOLD paid Pro/API tier (Rapidata #2 Elo 1297); requires M0 owner budget approval and browser ToS check",
    },
    "hy-3d-3.6": {
        "runtime": "commercial_api",
        "license": "Commercial-API-Tencent-Cloud-TokenHub",
        "domain": "3d_highpoly_pbr_anime",
        "min_vram_gb": 0,
        "note": "Option 3 ON-HOLD paid commercial tier via Tencent Cloud International TokenHub / HY 3D Global API (no EU/UK/SK Community License exclusion; requires per-project Tencent Cloud account & M0 budget sign-off)",
    },
    "hunyuan3d-3.6": {
        "runtime": "commercial_api",
        "license": "Commercial-API-Tencent-Cloud-TokenHub",
        "domain": "3d_highpoly_pbr_anime",
        "min_vram_gb": 0,
        "note": "Alias for Option 3 ON-HOLD hy-3d-3.6 via Tencent Cloud International TokenHub / HY 3D Global API",
    },
    "hy-3d-3.1": {
        "runtime": "commercial_api",
        "license": "Commercial-API-Tencent-Cloud-TokenHub",
        "domain": "3d_mesh_pbr",
        "min_vram_gb": 0,
        "note": "Option 3 ON-HOLD Tencent Cloud HY 3D Global API v3.1 (legacy cloud version)",
    },
    "hunyuan3d-3.1": {
        "runtime": "commercial_api",
        "license": "Commercial-API-Tencent-Cloud-TokenHub",
        "domain": "3d_mesh_pbr",
        "min_vram_gb": 0,
        "note": "Alias for hy-3d-3.1 via Tencent Cloud HY 3D Global API",
    },
    "hy-3d-3.0": {
        "runtime": "commercial_api",
        "license": "Commercial-API-Tencent-Cloud-TokenHub",
        "domain": "3d_mesh_pbr",
        "min_vram_gb": 0,
        "note": "Option 3 ON-HOLD Tencent Cloud HY 3D Global API v3.0 (supports legacy LowPoly/Sketch modes)",
    },
    "hunyuan3d-3.0": {
        "runtime": "commercial_api",
        "license": "Commercial-API-Tencent-Cloud-TokenHub",
        "domain": "3d_mesh_pbr",
        "min_vram_gb": 0,
        "note": "Alias for hy-3d-3.0 via Tencent Cloud HY 3D Global API",
    },
}

OPTION1_BLOCKED_MODELS: dict[str, str] = {
    "flux.1-kontext-dev": "Non-commercial research license; use Apache-2.0 flux.2-klein-4b, flux.1-schnell, or paid Gemini API gemini-nano-banana-2.1 (Google AI Ultra credits).",
    "flux1-kontext-dev": "Non-commercial research license; use Apache-2.0 flux.2-klein-4b, flux.1-schnell, or paid Gemini API gemini-nano-banana-2.1 (Google AI Ultra credits).",
    "flux.2-klein-9b": "FLUX Non-Commercial license; use Apache-2.0 flux.2-klein-4b or paid Gemini API gemini-nano-banana-2.1.",
    "flux2-klein-9b": "FLUX Non-Commercial license; use Apache-2.0 flux.2-klein-4b or paid Gemini API gemini-nano-banana-2.1.",
    "flux.2-dev": "FLUX Non-Commercial license; use Apache-2.0 flux.2-klein-4b or paid Gemini API gemini-nano-banana-2.1.",
    "flux2-dev": "FLUX Non-Commercial license; use Apache-2.0 flux.2-klein-4b or paid Gemini API gemini-nano-banana-2.1.",
    "qwen-image-2.1": "Qwen Research Non-Commercial license; use Apache-2.0 qwen-image-edit-2511 or flux.2-klein-4b.",
    "qwen-image-2": "Qwen Research Non-Commercial license; use Apache-2.0 qwen-image-edit-2511 or flux.2-klein-4b.",
    "ic-light-v2": "IC-Light v2 (FLUX) weights are non-commercial only; use Apache-2.0 ic-light-v1 (SD 1.5) or paid Gemini API gemini-nano-banana-2.1.",
    "nvdiffrast": "NVIDIA Source Code License (1-Way Commercial) is non-commercial research/evaluation only; use raven38/pixal3d.cpp (MIT C++/GGML, zero nvdiffrast) instead of stock Python TRELLIS.2/Pixal3D.",
    "nvdiffrec": BLOCKED_NC_COMPONENTS["nvdiffrec"]["reason"],
    "partfield": "NVIDIA License §3.3 prohibits commercial use (non-commercial research only); use Blender SLIM UV unwrap, TexTools-Blender, or MIT xatlas.",
    "partuv": "Embeds NVIDIA PartField (non-commercial §3.3) and fails on RTX 5080 sm_120; use Blender SLIM UV unwrap, TexTools-Blender, or MIT xatlas.",
    "hy-motion-1.0": "Tencent HY-Motion 1.0 Community License excludes EU, UK, and South Korea + 1M MAU cap (and requires 24 GB VRAM); use NVIDIA Kimodo (kimodo-soma) via colab CLI GPU burst / local CPU offload, CC0 Quaternius, or Blender 5.2+/5.3 Slotted Actions.",
    "hy-motion": "Tencent HY-Motion 1.0 Community License excludes EU, UK, and South Korea + 1M MAU cap (and requires 24 GB VRAM); use kimodo-soma or CC0 Quaternius.",
    "kimodo-smplx": "NVIDIA Kimodo SMPL-X weights are non-commercial research-only; use commercial-clear kimodo-soma (SOMA/G1-RP under NVIDIA Open Model License).",
    "ultrashape-1.0": "Non-commercial research license; use MIT pixal3d-cpp or Option 3 on-hold hi3d-v3.0/meshy-7.5.",
    "zero123++": "CC-BY-NC non-commercial license; use Apache-2.0 mv-adapter or paid Gemini API gemini-nano-banana-2.1.",
    "meshy-6": "Superseded legacy Meshy 6 model; use mainlined Option 1 MIT pixal3d-cpp or Option 3 on-hold meshy-7.5.",
    "hunyuan3d-2.1-paint": "BLOCKED (paintpbr-v2-1 ships .bin/.ckpt-only weights violating zero-pickle policy + EU/UK/KR exclusions); use Blender PBR bake, Material Maker CLI (MIT), or Option 3 hy-3d-3.6.",
    "paintpbr-v2-1": "BLOCKED (Hunyuan3D-2.1 paintpbr-v2-1 ships .bin/.ckpt-only weights violating zero-pickle policy); use Material Maker CLI (MIT) or Option 3 hy-3d-3.6.",
    "hunyuan3d-2-paint": "BLOCKED (Hunyuan3D-2 paint ships .bin text encoder weights violating zero-pickle policy + EU/UK/KR exclusions); use Material Maker CLI (MIT) or Option 3 hy-3d-3.6.",
    "hunyuan3d-2.0": "Regional commercial license exclusions (EU, UK, South Korea) & 1M MAU cap under Community License; use mainlined Option 1 MIT pixal3d-cpp (TRELLIS.2/Pixal3D) or Option 3 on-hold hy-3d-3.6 (Tencent Cloud TokenHub commercial API) for worldwide shipping.",
    "hunyuan3d-2.1": "Regional commercial license exclusions (EU, UK, South Korea) & 1M MAU cap under Community License; use mainlined Option 1 MIT pixal3d-cpp (TRELLIS.2/Pixal3D) or Option 3 on-hold hy-3d-3.6 (Tencent Cloud TokenHub commercial API) for worldwide shipping.",
    "hunyuan3d-2mv": "Regional commercial license exclusions (EU, UK, South Korea) & 1M MAU cap under Community License; use mainlined Option 1 MIT pixal3d-cpp or Option 3 on-hold hy-3d-3.6 for worldwide shipping.",
    "hunyuan3d-2mini": "Regional commercial license exclusions (EU, UK, South Korea) & 1M MAU cap under Community License; use mainlined Option 1 MIT pixal3d-cpp or Option 3 on-hold hy-3d-3.6 for worldwide shipping.",
    "hunyuan3d-2": "Regional commercial license exclusions (EU, UK, South Korea) & 1M MAU cap under Community License; use mainlined Option 1 MIT pixal3d-cpp (TRELLIS.2/Pixal3D) or Option 3 on-hold hy-3d-3.6 (Tencent Cloud TokenHub commercial API) for worldwide shipping.",
    "kiln": "Paper-only (arXiv:2611.37349, CC BY-NC-ND 4.0) with no released code, weights, or commercial API; static non-character architectural watchlist only once commercial-safe .safetensors/API ships (never deforming characters); use Blender 5.2+ QRemeshify / QuadriFlow + Geometry Script.",
    "lato.2": "BLOCKED (ships unsafe .pt pickle weights vflow.pt/offset_head.pt and requires NC nvdiffrast); use Blender 5.2+ QRemeshify / QuadriFlow + Geometry Script.",
    "lato-2": "BLOCKED (alias for LATO.2: ships unsafe .pt pickle weights and requires NC nvdiffrast); use Blender 5.2+ QRemeshify / QuadriFlow + Geometry Script.",
    "squadgen": "BLOCKED (ships unsafe .pth pickle weights sqvae_geomae.pth/sqdiffuse.pth and depends on NC nvdiffrast); use Blender 5.2+ QRemeshify / QuadriFlow + Geometry Script.",
    "meshflow": "BLOCKED (ships unsafe .pth pickle weights model.pth); use Blender 5.2+ QRemeshify / QuadriFlow + Geometry Script.",
}

OPTION1_COMMERCIAL_MODELS.update(CHARACTER_RETOPO_APPROVED_MODELS)
OPTION1_BLOCKED_MODELS.update(CHARACTER_RETOPO_BLOCKED_MODELS)
apply_extended_3d_guards(OPTION1_COMMERCIAL_MODELS, OPTION1_BLOCKED_MODELS)

PROP_ENV_GRADING_ANCHOR: dict[str, Any] = {
    "label": "3D Hero Prop, Hard-Surface & Modular Environment Kit",
    "benchmark_10": (
        "Cyberpunk 2077 / The Last of Us Part II / Forza flagship prop & modular kit craft "
        "(real-world 1m metrics, watertight grid seams, consistent texel density, crisp bevel/normal/ORM bakes, zero baked lighting in albedo)"
    ),
    "discard_below_4": (
        "Melted raw AI triangle soup, floating detached sub-shells, baked shadows in albedo, or broken modular pivots/UVs"
    ),
    "critical_cap_flags": [
        "improper_texture_mapping",
        "uv_stretch_or_overlap",
        "inverted_or_broken_normals",
        "z_fighting",
        "floating_or_detached_parts",
        "broken_skin_weights",
        "unverified_evidence",
        "placeholder_or_stub_artifact",
        "critical_contract_violation",
    ],
    "other_cap_flags": [
        "retro_low_poly_sm64_tier",
        "raw_ai_triangle_soup",
        "non_manifold_or_open_holes",
        "baked_lighting_in_albedo",
        "silhouette_mismatch",
    ],
}


def build_stage0_canonical_workflow(
    preset: str,
    *,
    prompt: str,
    seed: int = 42,
    width: int = 1024,
    height: int = 1024,
    schema_version: str = "1.0.0",
) -> dict[str, Any]:
    nodes: dict[str, Any] = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux2-klein-4b-fp8.safetensors", "weight_dtype": "fp8_e4m3fn"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b_fp8.safetensors", "type": "flux2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0], "seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "BiRefNetMatting", "inputs": {"images": ["9", 0], "model_name": "birefnet-general.safetensors"}},
        "11": {"class_type": "SaveImage", "inputs": {"images": ["10", 0], "filename_prefix": f"studio_{preset}_{seed}"}},
    }
    return {
        "schema_version": schema_version,
        "hardware_profile": "RTX_5080_16GB_SM120_FP8",
        "preset": preset,
        "generator_model": "FLUX.2-klein-4B",
        "model_license": "Apache-2.0",
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "seed": seed,
        "nodes": nodes,
    }


STAGE0_CANONICAL_WORKFLOW_BUILDER = build_stage0_canonical_workflow


def load_all_mcp_servers(root: Path) -> tuple[dict[str, dict[str, Any]], list[tuple[str, str]]]:
    servers: dict[str, dict[str, Any]] = {}
    errors: list[tuple[str, str]] = []
    sources: list[tuple[str, Path]] = []
    settings_path = root / ".gemini/settings.json"
    if settings_path.is_file():
        sources.append((".gemini/settings.json", settings_path))
    plugins_dir = root / ".agents/plugins"
    if plugins_dir.is_dir():
        for p_mcp in sorted(plugins_dir.glob("*/mcp_config.json")):
            sources.append((p_mcp.relative_to(root).as_posix(), p_mcp))

    for rel_src, cfg_path in sources:
        is_plugin = rel_src != ".gemini/settings.json"
        disabled, pdesc = False, ""
        if is_plugin and (cfg_path.parent / "plugin.json").is_file():
            try:
                pmeta = json.loads((cfg_path.parent / "plugin.json").read_text(encoding="utf-8"))
                if not isinstance(pmeta, dict) or type(pmeta.get("disabled", False)) is not bool:
                    raise ValueError("Expected plugin object with a boolean disabled flag")
                disabled = pmeta.get("disabled", False)
                pdesc = str(pmeta.get("description", "")).strip()
            except (OSError, ValueError) as exc:
                errors.append(((cfg_path.parent / "plugin.json").relative_to(root).as_posix(), str(exc)))
                continue
        try:
            doc = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append((rel_src, str(exc)))
            continue
        raw_servers = doc.get("mcpServers") if isinstance(doc, dict) else None
        if not isinstance(raw_servers, dict):
            continue
        for sname, scfg in sorted(raw_servers.items()):
            if not isinstance(sname, str) or not isinstance(scfg, dict) or sname in servers:
                continue
            servers[sname] = {
                "config": scfg,
                "source": rel_src,
                "command": str(scfg.get("command", "") or scfg.get("url", "") or scfg.get("httpUrl", "")).strip(),
                "description": str(scfg.get("description", "") or pdesc).strip(),
                "opt_in_disabled": disabled if is_plugin else False,
                "plugin_name": cfg_path.parent.name if is_plugin else "",
            }
    return servers, errors


def check_gltf_engine_extensions(
    extensions_used: set[str],
    extensions_required: set[str],
    engine: str | None,
    asset_name: str,
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if engine == "godot":
        bad = sorted((extensions_required & {"EXT_meshopt_compression", "KHR_mesh_quantization"}) | (extensions_used & {"EXT_texture_webp"}))
        if bad:
            errors.append(
                f"{asset_name}: extensions {bad} rejected by stock Godot 4.x GLTFDocument "
                "(export uncompressed PNG-textured .glb with --webp off for Godot Editor/runtime ingest)"
            )
    elif engine == "unity":
        bad = sorted((extensions_required & {"KHR_meshopt_compression"}) | (extensions_used & {"EXT_texture_webp"}))
        if bad:
            errors.append(
                f"{asset_name}: extensions {bad} incompatible with Unity 6 glTFast 6.2 "
                "(export with --webp off; use EXT_meshopt_compression only when MESHOPT package is installed)"
            )
    elif engine == "unreal":
        bad = sorted((extensions_required & {"EXT_meshopt_compression"}) | (extensions_used & {"EXT_texture_webp"}))
        if bad:
            errors.append(
                f"{asset_name}: extensions {bad} rejected by stock Unreal 5.8 Interchange "
                "(export uncompressed PNG-textured .glb with --webp off)"
            )
    elif engine == "web":
        if "EXT_meshopt_compression" in extensions_used:
            warnings.append(f"{asset_name}: uses EXT_meshopt_compression — ensure MeshoptDecoder is registered on Three.js GLTFLoader")
        if "KHR_draco_mesh_compression" in extensions_used:
            warnings.append(f"{asset_name}: uses KHR_draco_mesh_compression — ensure DRACOLoader WASM path is bundled in Vite public/")
        if "EXT_texture_webp" in extensions_used:
            warnings.append(f"{asset_name}: uses EXT_texture_webp — prefer KTX2 BasisU (-tc/-tu) for WebGPU/WebGL2 VRAM efficiency")
    return errors, warnings


def check_dinov3_weapon_advisory(generator_model: str, canonicalizer: Callable[[str], str]) -> tuple[str | None, str | None]:
    gen_norm = canonicalizer(generator_model) if generator_model else ""
    if gen_norm in ("pixal3d-cpp", "pixal3d.cpp", "pixal3d", "trellis.2"):
        return (
            "Meta DINOv3 §1(b)(v) AUP: Do NOT use pixal3d-cpp/TRELLIS.2 for firearms, illegal weapons, or military/warfare assets (author weapons via Blender Geometry Script or Option 3 paid APIs).",
            f"Meta DINOv3 §1(b)(v) firearms/military AUP check required for '{generator_model}'",
        )
    return None, None


def collect_provenance_records(
    project_root: Path,
    vis_file: Path,
    loader: Callable[..., tuple[list[dict[str, Any]], list[str]]],
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if vis_file.is_file():
        recs, _ = loader(vis_file, allow_single=False)
        records.extend(recs)
    shard_dir = project_root / "game/assets/provenance"
    if shard_dir.is_dir():
        for sf in sorted(shard_dir.rglob("*.provenance.json")):
            recs, _ = loader(sf, allow_single=True)
            records.extend(recs)
    return records
