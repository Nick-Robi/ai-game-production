from __future__ import annotations

import importlib
from pathlib import Path
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

UNSAFE_CHECKPOINT_SUFFIXES: tuple[str, ...] = (".pkl", ".pickle", ".ckpt", ".pt", ".pth", ".bin")

CHARACTER_RETOPO_APPROVED_MODELS: dict[str, dict[str, Any]] = {
    "florence-2-large": {
        "runtime": "local_rtx5080",
        "license": "MIT",
        "domain": "2d_phrase_grounding_safetensors",
        "min_vram_gb": 4,
        "note": "MIT open-vocab multi-view grounding (.safetensors only via use_safetensors=True)",
    },
    "grounding-dino-base": {
        "runtime": "local_rtx5080",
        "license": "Apache-2.0",
        "domain": "2d_detection_safetensors",
        "min_vram_gb": 4,
        "note": "Apache-2.0 open-vocab part anchoring (avoid NVIDIA nv-grounding-dino; use_safetensors=True)",
    },
    "sam-2.1": {
        "runtime": "local_rtx5080",
        "license": "Apache-2.0",
        "domain": "2d_video_segmentation_safetensors",
        "min_vram_gb": 4,
        "note": "Apache-2.0 Meta SAM 2.1 turntable mask propagation (.safetensors/ONNX only; never load raw .pt)",
    },
    "hysts-anime-face-detector": {
        "runtime": "local_rtx5080",
        "license": "MIT",
        "domain": "2d_anime_facial_landmarks",
        "min_vram_gb": 2,
        "note": "MIT 28-keypoint anime landmark detector (.safetensors); authoring-only landmark guidance",
    },
    "holopart": {
        "runtime": "local_or_colab_gpu",
        "license": "MIT",
        "domain": "3d_amodal_part_completion",
        "min_vram_gb": 12,
        "recommended_vram_gb": 24,
        "note": "MIT VAST-AI HoloPart amodal occluded shell completion (Diffusers .safetensors only; local RTX 5080 or colab G4)",
    },
    "qremeshify-quadwild-bimdf": {
        "runtime": "local_cpu",
        "license": "GPL-tool-unrestricted-output",
        "domain": "3d_quad_retopology_authoring",
        "min_vram_gb": 0,
        "note": "GPL-3.0 authoring tool strictly outside game/; outputs unrestricted .glb/.fbx meshes",
    },
    "instant-meshes": {
        "runtime": "local_cpu",
        "license": "BSD-3-Clause",
        "domain": "3d_quad_retopology_fallback",
        "min_vram_gb": 0,
        "note": "BSD-3-Clause standalone headless retopology CLI",
    },
}

CHARACTER_RETOPO_BLOCKED_MODELS: dict[str, str] = {
    "p3-sam": "Tencent Hunyuan3D Community License excludes EU/UK/KR and ships unsafe p3sam.pt pickle weights; use clean-room multi-view SAM 2.1 + bmesh MRF.",
    "hunyuan3d-part": "Tencent Hunyuan3D Community License excludes EU/UK/KR and ships .pt pickle checkpoints; use clean-room multi-view SAM 2.1 + HoloPart.",
    "x-part": "Tencent Hunyuan3D-Part / X-Part carries EU/UK/KR territorial exclusions and unsafe .pt weights.",
    "partpacker": "NVIDIA Non-Commercial License and .pt pickle weights; use MIT HoloPart on clean-room Stage-1 masks.",
    "samesh": "gtangg12/SAMesh repository has NO explicit open-source LICENSE (all rights reserved); use clean-room Blender Triangle-ID + SAM 2.1 + MRF.",
    "segformer-b2-clothes": "Base NVIDIA SegFormer weights carry non-commercial restrictions + ATR dataset risk; use Florence-2-large + GroundingDINO + SAM 2.1.",
    "schp": "SCHP ships .pth pickle checkpoints trained on restricted academic LIP/ATR datasets; use MIT/Apache-2.0 multi-view stack.",
    "insightface": "InsightFace pre-trained weights are non-commercial research-only; use MIT hysts-anime-face-detector for anime landmarks.",
    "edgerunner": "NVIDIA Source Code License prohibits commercial use; use Blender 5.2+ QRemeshify / QuadriFlow / QEM.",
    "bpt": "Tencent Hunyuan Community License excludes EU/UK/KR + .ckpt weights + coarse 8K ceiling; use per-part hybrid retopo.",
    "exoside-quad-remesher-headless": "Exoside EULA prohibits automated server/headless pipeline usage without custom commercial SDK license; use QRemeshify or QuadriFlow.",
}


def canonicalize_model_name(raw: str) -> str:
    return "-".join(part for part in raw.strip().lower().replace("_", "-").replace("[", " ").replace("]", " ").split() if part)


def check_weight_path_safety(weight_paths: list[str] | tuple[str, ...]) -> list[str]:
    errors: list[str] = []
    for raw_path in weight_paths:
        suffix = Path(raw_path).suffix.lower()
        if suffix not in {".safetensors", ".gguf", ".onnx"}:
            errors.append(
                f"Unsafe checkpoint format '{raw_path}' ({suffix}): only .safetensors, .gguf, or .onnx weights are allowed."
            )
    return errors


def audit_character_retopo_config(
    engine: str | None,
    models: list[str] | tuple[str, ...],
    extensions_used: set[str] | None = None,
    extensions_required: set[str] | None = None,
    asset_name: str = "character",
    weight_paths: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    o1_mod = importlib.import_module("scripts.option1_3d_guards")
    errors: list[str] = []
    warnings: list[str] = []
    blocked_lookup = {**o1_mod.OPTION1_BLOCKED_MODELS, **CHARACTER_RETOPO_BLOCKED_MODELS}
    approved_lookup = {**o1_mod.OPTION1_COMMERCIAL_MODELS, **CHARACTER_RETOPO_APPROVED_MODELS}
    for model_name in models:
        key = model_name.strip().lower().replace(" ", "-").replace("_", "-")
        if key in blocked_lookup:
            errors.append(f"Blocked model '{model_name}': {blocked_lookup[key]}")
        elif key not in approved_lookup:
            warnings.append(f"Model '{model_name}' not pre-registered in approved character retopo catalog; verify SPDX before shipping.")
    errors.extend(check_weight_path_safety(weight_paths))
    ext_errs, ext_warns = o1_mod.check_gltf_engine_extensions(
        set(extensions_used or set()),
        set(extensions_required or set()),
        engine,
        asset_name,
    )
    errors.extend(ext_errs)
    warnings.extend(ext_warns)
    return {
        "schema_version": "1.0.0",
        "valid": len(errors) == 0,
        "engine": engine or "generic",
        "asset_name": asset_name,
        "errors": errors,
        "warnings": warnings,
    }
