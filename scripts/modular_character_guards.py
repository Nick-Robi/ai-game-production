#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

UNREAL_ENGINE_ALIASES = frozenset({"unreal", "ue", "ue5", "unreal5", "unreal_engine", "unreal-engine"})
CONSOLE_TARGET_ALIASES = frozenset(
    {"console", "ps5", "ps4", "playstation", "xbox", "xsx", "xss", "switch", "switch2", "nintendo"}
)

SAFE_HARBOR_USAGE_RULES: dict[str, dict[str, Any]] = {
    "ue_metahuman": {
        "component": "UE 5.9 MetaHuman / Epic RigLogic, Speech2Face & Oodle assets",
        "risk_class": "proprietary_sdk", "commercial_allowed": True,
        "allowed_engines": ("unreal",), "console_safe": True, "offline_authoring_only": False,
        "required_channel": "Official Fab / Unreal Engine EULA",
        "rule": "Legally usable strictly inside Unreal Engine 5 via official Fab and Unreal Engine EULA (shipping Epic MetaHuman content in Unity or other engines triggers UE EULA 5% gross-revenue royalties over $1M); hard-blocked in Godot, Unity, Web, Custom engines, and clean-room cross-engine exports.",
    },
    "gpl3_nedo_blender": {
        "component": "GPL-3.0 nedo-blender and nedo_sim cloth baking add-ons",
        "risk_class": "copyleft_gpl", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": True,
        "required_channel": "Out-of-process offline Blender authoring only",
        "rule": "Legally usable strictly out-of-process during offline Blender authoring to emit clean vertex caches (.pc2/.mdd) or baked meshes; never embed nedo-blender or nedo_sim scripts or binaries into game/.",
    },
    "humanoit_v11_cuda_graph_cloth": {
        "component": "Humanoit v1.1 CUDA-graph cloth baking (Apache-2.0 NeDO-Metal + warp-lang + BSD PyTorch cu128)",
        "risk_class": "permissive_offline_authoring", "commercial_allowed": True,
        "allowed_engines": ("pc", "steam", "web", "godot", "unity", "unreal", "custom"),
        "console_safe": True, "offline_authoring_only": True,
        "required_channel": "GPL-free offline cloth baker (garment_cuda.py) emitting clean meshes/caches",
        "rule": "Use GPL-free Apache-2.0 NeDO-Metal, NVIDIA warp-lang, and BSD PyTorch cu128 for offline cloth baking; keep GPL-3.0 nedo_sim and nedo-blender strictly out-of-process and never bundle into game/.",
    },
    "humanoit_v11_mcp_51_tools": {
        "component": "Humanoit v1.1 51-tool interactive workstation MCP bridge",
        "risk_class": "authoring_workstation_only", "commercial_allowed": True,
        "allowed_engines": ("pc", "steam", "web", "godot", "unity", "unreal", "custom"),
        "console_safe": True, "offline_authoring_only": True,
        "required_channel": "Interactive workstation authoring only (never ship Epic MetaHuman assets in non-UE titles)",
        "rule": "Run the 51-tool Humanoit MCP server strictly on local authoring workstations; strip all Epic MetaHuman assets before exporting to non-Unreal Engine titles.",
    },
    "ccby_anatomy": {
        "component": "BodyParts3D (CC-BY-SA-2.1-JP share-alike / CC-BY-4.0 derivatives) and Infinite 3D Head Scan / LipScan (CC-BY-3.0)",
        "risk_class": "attribution_or_tpm", "commercial_allowed": True,
        "allowed_engines": ("pc", "steam", "web", "godot", "unity", "unreal", "custom"),
        "console_safe": False, "offline_authoring_only": False, "requires_attribution": True,
        "required_channel": "Non-DRM PC/Steam/Web with attribution, share-alike review (BodyParts3D CC-BY-SA-2.1-JP), and modification notice",
        "rule": "Usable strictly on non-DRM PC/Steam/Web targets with full author attribution, license link, modification notice, and counsel review of BodyParts3D CC-BY-SA-2.1-JP share-alike scope; hard-blocked on DRM consoles (--console-safe) without counsel TPM waiver.",
    },
    "triple_nc_safe_hair": {
        "component": "SAFE-Hair, USC-HairSalon, and jonathandinu/face-parsing",
        "risk_class": "non_commercial", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": False,
        "required_channel": "Internal non-commercial research only (never commercial)",
        "rule": "Triple non-commercial research-only models/datasets; never legally usable or redistributable in any commercial game build or clean-room export.",
    },
    "humanoit_library_non_mit": {
        "component": "Humanoit Content Library assets (Sora 05, Shadow Blonde, Footsie 2, Lexi v1, Starter v5, public/thumbs artwork)",
        "risk_class": "non_open_source", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": False,
        "required_channel": "Separate written publisher clearance required",
        "rule": "Excluded from Humanoit MIT code license and governed by Humanoit content terms; never ship, re-export, or redistribute without separate written clearance.",
    },
    "agpl_reference_only": {
        "component": "sdbds/qinglong-CPP3Dmodeling-skills (AGPL-3.0)",
        "risk_class": "copyleft_agpl", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": False,
        "required_channel": "Architectural reference only (zero code copying or vendoring)",
        "rule": "AGPL-3.0 reference repository for architectural study only; never copy, vendor, or port source code into tools/ or game/.",
    },
    "pending_review_addons": {
        "component": "Addons/stockings and Wazi_Normal_Tension (Stocking Tears derivative)",
        "risk_class": "non_open_source", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": False,
        "required_channel": "Distribution pending rights review (blocked)",
        "rule": "Third-party Sakura Rabbit Stocking Tears derivative marked distribution pending review; hard-blocked from clean-room extraction and shipping.",
    },
    "private_addons_textiles": {
        "component": "Addons/textiles private Nano Banana material maps",
        "risk_class": "non_open_source", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": False,
        "required_channel": "Private local references with zero redistribution clearance (blocked)",
        "rule": "Private images generated from user-provided fabric samples with no redistribution clearance; hard-blocked from source control, clean-room extraction, and shipping.",
    },
    "garmentcode_nested_binaries": {
        "component": "GarmentCode nested cairo_dlls/ (LGPL-3.0) and SMPL mannequin dummies (CC-BY-4.0 / SMPL)",
        "risk_class": "copyleft_lgpl_or_smpl", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": True,
        "required_channel": "Offline pattern authoring only (strip cairo_dlls/ and SMPL dummies before export)",
        "rule": "Never ship GarmentCode nested LGPL-3 cairo_dlls/ or CC-BY-4 SMPL dummies inside game/.",
    },
    "patent_xpbd_runtime_ban": {
        "component": "Runtime symplect3d-cloth (layered.rs) and any-hair-webgpu-xpbd",
        "risk_class": "patent_encumbered_runtime", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": True,
        "required_channel": "Offline authoring only; runtime blocked under active XPBD patent US11270041B2",
        "rule": "Active XPBD patent US11270041B2 blocks shipping symplect3d-cloth or any-hair-webgpu-xpbd in runtime game/ code.",
    },
    "runtime_effekseer_tbdr_ban": {
        "component": "Runtime EffekseerForUnity / effekseer-unity plugin",
        "risk_class": "runtime_tbdr_pse_bypass", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": True,
        "required_channel": "Offline Effekseer flipbook baking only (never ship runtime EffekseerForUnity)",
        "rule": "Runtime EffekseerForUnity triggers TBDR AddUnsafePass stalls and bypasses studio PSE flash audits; bake offline flipbooks instead.",
    },
    "blocked_anatomy_and_motion": {
        "component": "keemap (GPL), human-in-motion (ARR), z-anatomy/ecorche (CC-BY-SA), mobl-arms (NC), raw .bin/.ckpt 3D paint/rigging weights",
        "risk_class": "restricted_license_or_pickle", "commercial_allowed": False,
        "allowed_engines": (), "console_safe": False, "offline_authoring_only": False,
        "required_channel": "Blocked from commercial shipping and unsafe pickle loading",
        "rule": "Hard-block GPL keemap, ARR human-in-motion, CC-BY-SA z-anatomy/ecorche, NC mobl-arms, and raw .bin/.ckpt paint/rigging checkpoints.",
    },
}


def _rule(rule_id: str, code: str, risk_class: str, safe_harbor: str, expr: str, reason: str) -> dict[str, Any]:
    return {
        "rule_id": rule_id, "code": code, "risk_class": risk_class,
        "safe_harbor": safe_harbor, "pattern": re.compile(expr, re.IGNORECASE), "reason": reason,
    }


HUMANOIT_QUARANTINE_PATTERNS: tuple[dict[str, Any], ...] = (
    _rule("ue_metahuman_body_dna", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"(?:^|[/\\:\s'\"])body_model\.dna(?:$|[/\\:\s'\"])",
          "UE 5.9 MetaHuman body_model.dna requires official UE5/Fab EULA (blocked outside Unreal Engine)"),
    _rule("ue_metahuman_face_dna", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"(?:^|[/\\:\s'\"])skm_face\.dna(?:$|[/\\:\s'\"])",
          "UE 5.9 MetaHuman SKM_Face.dna requires official UE5/Fab EULA (blocked outside Unreal Engine)"),
    _rule("ue_metahuman_face_bin", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"(?:^|[/\\:\s'\"])face\.bin(?:$|[/\\:\s'\"])",
          "Proprietary Epic MetaHuman face.bin archive requires official UE5/Fab EULA (blocked outside Unreal Engine)"),
    _rule("ue_metahuman_speech2face", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"metahumanspeech2face",
          "Proprietary Epic MetaHumanSpeech2Face runtime/model requires official UE5/Fab EULA (blocked outside Unreal Engine)"),
    _rule("ue_metahuman_datadefs_h", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"(?:^|[/\\:\s'\"])datadefs\.h(?:$|[/\\:\s'\"])",
          "Proprietary Epic RigLogic/MetaHuman DataDefs.h header requires official UE5/Fab EULA (blocked outside Unreal Engine)"),
    _rule("ue_metahuman_solver_data", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"(?:^|[/\\:\s'\"])solver-data\.js(?:$|[/\\:\s'\"])",
          "Epic MetaHuman RBF corrective solver-data.js table requires official UE5/Fab EULA (blocked outside Unreal Engine)"),
    _rule("ue_metahuman_arkit_mapping", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"pa_metahuman_arkit_mapping\.uasset",
          "UE 5.9 PA_MetaHuman_ARKit_Mapping.uasset requires official UE5/Fab EULA (blocked outside Unreal Engine)"),
    _rule("ue_runtime_epic_path", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"(?:^|[/\\:\s'\"])(?:runtime|src)/epic(?:/|$)",
          "Restricted Runtime/epic/ or src/epic/ MetaHuman path blocked outside official Unreal Engine"),
    _rule("ue_engine_epic_tag", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"\bengine\s*:\s*epic\b",
          "Epic engine:epic MetaHuman target tag blocked outside official Unreal Engine"),
    _rule("ue_oodle_sdk", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"(?:^|[^a-z0-9])(?:oodle|oo2core)(?:$|[^a-z0-9])",
          "Proprietary Epic/RAD Oodle compression SDK blocked outside official Unreal Engine"),
    _rule("ue_epic_asset_packs", "QUARANTINE_EPIC_METAHUMAN", "proprietary_sdk", "ue_metahuman",
          r"(?:^|[/\\:\s'\"])epic[/\\:_-](?:character|skin|athletic|grooms)(?:$|[/\\:\s'\"\.])",
          "Epic MetaHuman character/skin/athletic/grooms pack blocked outside official Unreal Engine"),
    _rule("triple_nc_safe_hair", "QUARANTINE_TRIPLE_NC_HAIR", "non_commercial", "triple_nc_safe_hair",
          r"safe[-_\s]?hair",
          "Triple-NC SAFE-Hair model/data is strictly non-commercial research only"),
    _rule("triple_nc_usc_hairsalon", "QUARANTINE_TRIPLE_NC_HAIR", "non_commercial", "triple_nc_safe_hair",
          r"usc[-_\s]?hairsalon",
          "Triple-NC USC-HairSalon strand dataset is strictly non-commercial research only"),
    _rule("triple_nc_face_parsing", "QUARANTINE_TRIPLE_NC_HAIR", "non_commercial", "triple_nc_safe_hair",
          r"jonathandinu[/\\]face[-_\s]?parsing",
          "Triple-NC jonathandinu/face-parsing model is strictly non-commercial research only"),
    _rule("non_mit_sora_05", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT", "non_open_source", "humanoit_library_non_mit",
          r"\bsora[\s_-]*05\b",
          "Non-MIT Humanoit Content Library asset 'Sora 05' excluded from clean-room and commercial shipping"),
    _rule("non_mit_shadow_blonde", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT", "non_open_source", "humanoit_library_non_mit",
          r"\bshadow[\s_-]*blonde\b",
          "Non-MIT Humanoit Content Library asset 'Shadow Blonde' excluded from clean-room and commercial shipping"),
    _rule("non_mit_footsie_2", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT", "non_open_source", "humanoit_library_non_mit",
          r"\bfootsie[\s_-]*2\b",
          "Non-MIT Humanoit Content Library asset 'Footsie 2' excluded from clean-room and commercial shipping"),
    _rule("non_mit_lexi_v1", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT", "non_open_source", "humanoit_library_non_mit",
          r"(?:\blexi[\s_-]*v1\b|(?:^|[/\\:\s'\"])library/lexi\b)",
          "Non-MIT Humanoit Content Library asset 'Lexi v1' excluded from clean-room and commercial shipping"),
    _rule("non_mit_starter_v5", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT", "non_open_source", "humanoit_library_non_mit",
          r"\bstarter[\s_-]*v5\b",
          "Non-MIT Humanoit Content Library artwork 'Starter v5' excluded from clean-room and commercial shipping"),
    _rule("non_mit_public_thumbs", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT", "non_open_source", "humanoit_library_non_mit",
          r"(?:^|[/\\:\s'\"])public/thumbs/(?:(?:features|faces|bodies)/)?",
          "Non-MIT Humanoit public/thumbs/(features|faces|bodies)/ artwork excluded from clean-room and commercial shipping"),
    _rule("pending_review_addons_stockings", "QUARANTINE_PENDING_REVIEW", "non_open_source", "pending_review_addons",
          r"(?:^|[/\\:\s'\"])(?:addons/stockings|stocking-pack\.js)(?:$|[/\\:\s'\"])",
          "Pending-review Addons/stockings third-party pack hard-blocked from extraction and shipping"),
    _rule("pending_review_wazi_normal_tension", "QUARANTINE_PENDING_REVIEW", "non_open_source", "pending_review_addons",
          r"wazi_normal_tension",
          "Pending-review Wazi_Normal_Tension texture derivative hard-blocked from extraction and shipping"),
    _rule("private_addons_textiles", "QUARANTINE_PRIVATE_TEXTILES", "non_open_source", "private_addons_textiles",
          r"(?:^|[/\\:\s'\"])(?:addons/textiles|textile-pack\.js)(?:$|[/\\:\s'\"])",
          "Private Addons/textiles user fabric derivatives have zero redistribution clearance"),
    _rule("gpl3_nedo_blender", "QUARANTINE_GPL3_NEDO_BLENDER", "copyleft_gpl", "gpl3_nedo_blender",
          r"nedo[-_\s]?blender",
          "GPL-3.0 nedo-blender add-on is offline authoring only and hard-blocked from game/ shipping"),
    _rule("gpl3_nedo_sim", "QUARANTINE_GPL3_NEDO_SIM", "copyleft_gpl", "gpl3_nedo_blender",
          r"\bnedo_sim\b",
          "GPL-3.0 nedo_sim cloth solver must stay strictly out-of-process offline and is hard-blocked from game/ shipping"),
    _rule("ccby_bodyparts3d_lipscan", "QUARANTINE_CCBY_ANATOMY_CONSOLE", "attribution_or_tpm", "ccby_anatomy",
          r"(?:bodyparts3d|lipscan|infinite\s+3d\s+head\s+scan)",
          "CC-BY 3.0/4.0 BodyParts3D/LipScan anatomy blocked on DRM console targets (--console-safe)"),
    _rule("agpl_qinglong_reference_only", "QUARANTINE_AGPL_REFERENCE_ONLY", "copyleft_agpl", "agpl_reference_only",
          r"(?:qinglong[-_\s]?cpp3dmodeling|agpl[-_\s]?3\.0)",
          "AGPL-3.0 sdbds/qinglong-CPP3Dmodeling-skills is architectural reference only; never vendor or copy"),
    _rule("garmentcode_lgpl3_cairo_dlls", "QUARANTINE_LGPL3_CAIRO_DLLS", "copyleft_lgpl_or_smpl", "garmentcode_nested_binaries",
          r"(?:^|[/\\:\s'\"])cairo_dlls(?:/|$)",
          "GarmentCode nested LGPL-3.0 cairo_dlls/ binaries are hard-blocked from game/ shipping"),
    _rule("garmentcode_ccby4_smpl_dummies", "QUARANTINE_GARMENTCODE_SMPL", "copyleft_lgpl_or_smpl", "garmentcode_nested_binaries",
          r"(?:assets/bodies/[^/\s'\"]*smpl[^/\s'\"]*\.obj|garmentcode[^/\s'\"]*smpl)",
          "GarmentCode CC-BY-4 SMPL mannequin dummies are hard-blocked from game/ shipping"),
    _rule("gpl_keemap", "QUARANTINE_GPL_KEEMAP", "restricted_license_or_pickle", "blocked_anatomy_and_motion",
          r"(?:^|[^a-z0-9])keemap(?:$|[^a-z0-9])",
          "GPL Keemap retargeting add-on is hard-blocked from commercial shipping"),
    _rule("arr_human_in_motion", "QUARANTINE_ARR_MOTION", "restricted_license_or_pickle", "blocked_anatomy_and_motion",
          r"human[-_.\s]?in[-_.\s]?motion",
          "All-Rights-Reserved human-in-motion assets are hard-blocked"),
    _rule("ccby_sa_z_anatomy_ecorche", "QUARANTINE_CCBY_SA_ANATOMY", "restricted_license_or_pickle", "blocked_anatomy_and_motion",
          r"(?:z[-_\s]?anatomy|(?<![a-z0-9])ecorche(?![a-z0-9]))",
          "CC-BY-SA Z-Anatomy/ecorche share-alike anatomy is hard-blocked from commercial shipping"),
    _rule("nc_mobl_arms", "QUARANTINE_NC_MOBL_ARMS", "restricted_license_or_pickle", "blocked_anatomy_and_motion",
          r"mobl[-_\s]?arms",
          "Non-commercial MoBL-ARMS biomechanics model is hard-blocked"),
    _rule("patent_symplect3d_cloth", "QUARANTINE_PATENT_XPBD_RUNTIME", "patent_encumbered_runtime", "patent_xpbd_runtime_ban",
          r"(?:symplect3d[-_./]cloth|symplect3d[^\s'\"]*layered\.rs)",
          "Runtime symplect3d-cloth triggers active XPBD patent US11270041B2 (offline authoring only)"),
    _rule("patent_any_hair_webgpu_xpbd", "QUARANTINE_PATENT_XPBD_RUNTIME", "patent_encumbered_runtime", "patent_xpbd_runtime_ban",
          r"any[-_.]?hair[-_./]?webgpu[-_./]?xpbd",
          "Runtime any-hair-webgpu-xpbd triggers active XPBD patent US11270041B2 (offline authoring only)"),
    _rule("runtime_effekseer_unity", "QUARANTINE_RUNTIME_EFFEKSEER", "runtime_tbdr_pse_bypass", "runtime_effekseer_tbdr_ban",
          r"(?:effekseer[-_.]?unity|effekseerforunity)",
          "Runtime EffekseerForUnity violates TBDR/PSE budgets (bake offline flipbooks instead)"),
    _rule("unsafe_pickle_3d_paint_rig", "QUARANTINE_UNSAFE_PICKLE_3D", "restricted_license_or_pickle", "blocked_anatomy_and_motion",
          r"(?:paintpbr[-_.]?v2[-_.]?1|hunyuan3d[-_.]?2\.?1[-_.]?paint|hunyuan3d[-_.]?2[-_.]?paint|unirig[-_.]?ckpt|skintokens[-_.]?ckpt)",
          "Raw .bin/.ckpt 3D paint/rigging checkpoints are blocked until converted to .safetensors"),
)

MODULAR_GRADING_HARD_CAPS: dict[str, float] = {
    "garment_poke_through_in_rom": 2.9,
    "modular_seam_crack": 2.9,
    "rigid_hardware_warp": 2.9,
    "outline_normal_crack": 3.9,
    "marshmallow_fit_violation": 3.9,
    "unmerged_modular_drawcall_budget": 4.9,
    "license_quarantine_violation": 0.0,
}


def _collect_strings(value: Any, out: list[str]) -> None:
    if value is None or isinstance(value, (bool, int, float)):
        return
    if isinstance(value, Path):
        out.append(value.as_posix())
        return
    if isinstance(value, str):
        text = value.strip()
        if text:
            out.append(text.replace("\\", "/"))
        return
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(k, str) and k.strip():
                out.append(k.strip().replace("\\", "/"))
            _collect_strings(v, out)
        return
    if isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            _collect_strings(item, out)


def _normalize_engine(target_engine: str | None) -> str:
    norm = (target_engine or "auto").strip().lower()
    if norm in UNREAL_ENGINE_ALIASES:
        return "unreal"
    if norm in CONSOLE_TARGET_ALIASES:
        return "console"
    return norm


def check_quarantine(
    path_or_metadata: Any,
    target_engine: str = "auto",
    console_safe: bool = False,
) -> list[str]:
    samples: list[str] = []
    _collect_strings(path_or_metadata, samples)
    if not samples:
        return []

    eff_engine = _normalize_engine(target_engine)
    eff_console = bool(console_safe) or eff_engine == "console"
    blob = "\n".join(samples)
    violations: list[str] = []
    seen: set[str] = set()

    for rule in HUMANOIT_QUARANTINE_PATTERNS:
        if not rule["pattern"].search(blob):
            continue
        safe_key = rule["safe_harbor"]
        if safe_key == "ue_metahuman" and eff_engine == "unreal":
            continue
        if safe_key == "ccby_anatomy" and not eff_console:
            continue
        msg = f"{rule['code']}[{rule['rule_id']}]: {rule['reason']}"
        if msg not in seen:
            seen.add(msg)
            violations.append(msg)
    return violations
