#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from typing import Any
import zlib

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import rig_pipeline as rp
from scripts.visual_pipeline import PNG_SIG, decode_png

SCHEMA_VERSION = "1.0.0"

MODULAR_GRID_UNITS_M: tuple[float, ...] = (0.25, 0.5, 1.0, 2.0, 4.0)

HUMANOID_SLOT_PATTERNS: dict[str, tuple[str, ...]] = {
    "hips": (r"^hips$", r"pelvis", r"j_bip_c_hips", r"mixamorig:?hips", r"^root_hips$"),
    "spine": (r"^spine$", r"spine[_.-]?0?1", r"j_bip_c_spine", r"torso", r"abdomen"),
    "chest": (r"^chest$", r"spine[_.-]?0?2", r"upper[_.-]?chest", r"j_bip_c_chest", r"ribcage"),
    "neck": (r"^neck", r"j_bip_c_neck"),
    "head": (r"^head$", r"j_bip_c_head", r"mixamorig:?head"),
    "left_shoulder": (r"(?:^|[_.-])(?:left|l)[_.-]?(?:shoulder|clavicle)", r"(?:shoulder|clavicle)[_.-]?l$", r"j_bip_l_shoulder"),
    "left_lower_arm": (r"(?:^|[_.-])(?:left|l)[_.-]?(?:lower[_.-]?arm|forearm|elbow)", r"(?:lower[_.-]?arm|forearm)[_.-]?l$", r"j_bip_l_lowerarm"),
    "left_upper_arm": (r"(?:^|[_.-])(?:left|l)[_.-]?(?:upper[_.-]?arm|arm|shoulder_upper)", r"(?:^|[_.-])upper[_.-]?arm[_.-]?l$", r"^arm[_.-]?l$", r"j_bip_l_upperarm"),
    "left_hand": (r"(?:^|[_.-])(?:left|l)[_.-]?hand", r"hand[_.-]?l$", r"j_bip_l_hand"),
    "right_shoulder": (r"(?:^|[_.-])(?:right|r)[_.-]?(?:shoulder|clavicle)", r"(?:shoulder|clavicle)[_.-]?r$", r"j_bip_r_shoulder"),
    "right_lower_arm": (r"(?:^|[_.-])(?:right|r)[_.-]?(?:lower[_.-]?arm|forearm|elbow)", r"(?:lower[_.-]?arm|forearm)[_.-]?r$", r"j_bip_r_lowerarm"),
    "right_upper_arm": (r"(?:^|[_.-])(?:right|r)[_.-]?(?:upper[_.-]?arm|arm|shoulder_upper)", r"(?:^|[_.-])upper[_.-]?arm[_.-]?r$", r"^arm[_.-]?r$", r"j_bip_r_upperarm"),
    "right_hand": (r"(?:^|[_.-])(?:right|r)[_.-]?hand", r"hand[_.-]?r$", r"j_bip_r_hand"),
    "left_upper_leg": (r"(?:^|[_.-])(?:left|l)[_.-]?(?:upper[_.-]?leg|up[_.-]?leg|thigh)", r"(?:thigh|upleg|upper[_.-]?leg)[_.-]?l$", r"j_bip_l_upperleg"),
    "left_lower_leg": (r"(?:^|[_.-])(?:left|l)[_.-]?(?:lower[_.-]?leg|leg|shin|calf)", r"(?:calf|shin|lower[_.-]?leg)[_.-]?l$", r"j_bip_l_lowerleg"),
    "left_foot": (r"(?:^|[_.-])(?:left|l)[_.-]?foot", r"foot[_.-]?l$", r"j_bip_l_foot"),
    "right_upper_leg": (r"(?:^|[_.-])(?:right|r)[_.-]?(?:upper[_.-]?leg|up[_.-]?leg|thigh)", r"(?:thigh|upleg|upper[_.-]?leg)[_.-]?r$", r"j_bip_r_upperleg"),
    "right_lower_leg": (r"(?:^|[_.-])(?:right|r)[_.-]?(?:lower[_.-]?leg|leg|shin|calf)", r"(?:calf|shin|lower[_.-]?leg)[_.-]?r$", r"j_bip_r_lowerleg"),
    "right_foot": (r"(?:^|[_.-])(?:right|r)[_.-]?foot", r"foot[_.-]?r$", r"j_bip_r_foot"),
}

CORE_HUMANOID_SLOTS = frozenset({
    "hips", "spine", "head",
    "left_upper_arm", "right_upper_arm",
    "left_upper_leg", "right_upper_leg",
})

NON_HUMANOID_BONE_RE = re.compile(
    r"(?:hind[_.-]?leg|front[_.-]?paw|back[_.-]?paw|quadruped|hoof|tentacle|mandible|spider[_.-]?leg|insect[_.-]?leg|wing[_.-]?[0-9lr]|fin[_.-]?[0-9lr]|snout|muzzle|tail[_.-]?0?[3-9])",
    re.IGNORECASE,
)

ENGINE_HUMANOID_NAMES: dict[str, dict[str, str]] = {
    "godot": {
        "hips": "Hips", "spine": "Spine", "chest": "Chest", "neck": "Neck", "head": "Head",
        "left_shoulder": "LeftShoulder", "left_upper_arm": "LeftUpperArm", "left_lower_arm": "LeftLowerArm", "left_hand": "LeftHand",
        "right_shoulder": "RightShoulder", "right_upper_arm": "RightUpperArm", "right_lower_arm": "RightLowerArm", "right_hand": "RightHand",
        "left_upper_leg": "LeftUpperLeg", "left_lower_leg": "LeftLowerLeg", "left_foot": "LeftFoot",
        "right_upper_leg": "RightUpperLeg", "right_lower_leg": "RightLowerLeg", "right_foot": "RightFoot",
    },
    "unity": {
        "hips": "Hips", "spine": "Spine", "chest": "Chest", "neck": "Neck", "head": "Head",
        "left_shoulder": "LeftShoulder", "left_upper_arm": "LeftUpperArm", "left_lower_arm": "LeftLowerArm", "left_hand": "LeftHand",
        "right_shoulder": "RightShoulder", "right_upper_arm": "RightUpperArm", "right_lower_arm": "RightLowerArm", "right_hand": "RightHand",
        "left_upper_leg": "LeftUpperLeg", "left_lower_leg": "LeftLowerLeg", "left_foot": "LeftFoot",
        "right_upper_leg": "RightUpperLeg", "right_lower_leg": "RightLowerLeg", "right_foot": "RightFoot",
    },
    "unreal": {
        "hips": "pelvis", "spine": "spine_01", "chest": "spine_03", "neck": "neck_01", "head": "head",
        "left_shoulder": "clavicle_l", "left_upper_arm": "upperarm_l", "left_lower_arm": "lowerarm_l", "left_hand": "hand_l",
        "right_shoulder": "clavicle_r", "right_upper_arm": "upperarm_r", "right_lower_arm": "lowerarm_r", "right_hand": "hand_r",
        "left_upper_leg": "thigh_l", "left_lower_leg": "calf_l", "left_foot": "foot_l",
        "right_upper_leg": "thigh_r", "right_lower_leg": "calf_r", "right_foot": "foot_r",
    },
}

VRM_BONE_TO_CANONICAL: dict[str, str] = {
    "hips": "hips", "spine": "spine", "chest": "chest", "upperChest": "chest", "neck": "neck", "head": "head",
    "leftShoulder": "left_shoulder", "leftUpperArm": "left_upper_arm", "leftLowerArm": "left_lower_arm", "leftHand": "left_hand",
    "rightShoulder": "right_shoulder", "rightUpperArm": "right_upper_arm", "rightLowerArm": "right_lower_arm", "rightHand": "right_hand",
    "leftUpperLeg": "left_upper_leg", "leftLowerLeg": "left_lower_leg", "leftFoot": "left_foot",
    "rightUpperLeg": "right_upper_leg", "rightLowerLeg": "right_lower_leg", "rightFoot": "right_foot",
}

LOOP_CLIP_HINT_RE = re.compile(r"(?:-loop|-cycle|\bidle\b|\bwalk\b|\brun\b|\bsprint\b|\bswim\b|\bfly\b|\bcrouch_walk\b)", re.IGNORECASE)


VRM_DISALLOWED_LICENSE_RE = re.compile(
    r"(?:^|[^a-z])(?:cc[-_]?by[-_]?(?:nc|nd|sa)|by[-_](?:nc|nd|sa)|nc[-_]?sa|nc[-_]?nd|non[-_]?commercial|gpl|agpl)(?:$|[^a-z])",
    re.IGNORECASE,
)


def _quat_norm(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    x, y, z, w = q
    n = math.sqrt(x * x + y * y + z * z + w * w)
    if n <= 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return (x / n, y / n, z / n, w / n)


def _quat_slerp(
    q0: tuple[float, float, float, float],
    q1: tuple[float, float, float, float],
    alpha: float,
) -> tuple[float, float, float, float]:
    x0, y0, z0, w0 = _quat_norm(q0)
    x1, y1, z1, w1 = _quat_norm(q1)
    dot = x0 * x1 + y0 * y1 + z0 * z1 + w0 * w1
    if dot < 0.0:
        x1, y1, z1, w1 = -x1, -y1, -z1, -w1
        dot = -dot
    if dot > 0.9995:
        return _quat_norm((
            x0 + alpha * (x1 - x0),
            y0 + alpha * (y1 - y0),
            z0 + alpha * (z1 - z0),
            w0 + alpha * (w1 - w0),
        ))
    theta_0 = math.acos(max(-1.0, min(1.0, dot)))
    sin_0 = math.sin(theta_0)
    s0 = math.sin((1.0 - alpha) * theta_0) / sin_0
    s1 = math.sin(alpha * theta_0) / sin_0
    return _quat_norm((
        s0 * x0 + s1 * x1,
        s0 * y0 + s1 * y1,
        s0 * z0 + s1 * z1,
        s0 * w0 + s1 * w1,
    ))


def _trs_to_mat4(
    t: tuple[float, float, float],
    r: tuple[float, float, float, float],
    s: tuple[float, float, float],
) -> list[float]:
    qx, qy, qz, qw = _quat_norm(r)
    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz
    r00 = 1.0 - 2.0 * (yy + zz)
    r01 = 2.0 * (xy - wz)
    r02 = 2.0 * (xz + wy)
    r10 = 2.0 * (xy + wz)
    r11 = 1.0 - 2.0 * (xx + zz)
    r12 = 2.0 * (yz - wx)
    r20 = 2.0 * (xz - wy)
    r21 = 2.0 * (yz + wx)
    r22 = 1.0 - 2.0 * (xx + yy)
    sx, sy, sz = s
    tx, ty, tz = t
    return [
        r00 * sx, r01 * sy, r02 * sz, tx,
        r10 * sx, r11 * sy, r12 * sz, ty,
        r20 * sx, r21 * sy, r22 * sz, tz,
        0.0,      0.0,      0.0,      1.0,
    ]


def _mat4_mul(a: list[float], b: list[float]) -> list[float]:
    out = [0.0] * 16
    for row in range(4):
        r4 = row * 4
        a0, a1, a2, a3 = a[r4], a[r4 + 1], a[r4 + 2], a[r4 + 3]
        for col in range(4):
            out[r4 + col] = (
                a0 * b[col]
                + a1 * b[4 + col]
                + a2 * b[8 + col]
                + a3 * b[12 + col]
            )
    return out


def _mat4_transform_point(m: list[float], p: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = p
    return (
        m[0] * x + m[1] * y + m[2] * z + m[3],
        m[4] * x + m[5] * y + m[6] * z + m[7],
        m[8] * x + m[9] * y + m[10] * z + m[11],
    )


def _node_local_mat4(node: dict[str, Any], override: dict[str, Any] | None = None) -> list[float]:
    if override is None and isinstance(node.get("matrix"), list) and len(node["matrix"]) == 16:
        # WHY(spec): glTF node.matrix is column-major; it is converted to row-major here.
        cm = [float(v) for v in node["matrix"]]
        return [
            cm[0], cm[4], cm[8],  cm[12],
            cm[1], cm[5], cm[9],  cm[13],
            cm[2], cm[6], cm[10], cm[14],
            cm[3], cm[7], cm[11], cm[15],
        ]
    t_raw = (override or {}).get("translation", node.get("translation", (0.0, 0.0, 0.0)))
    r_raw = (override or {}).get("rotation", node.get("rotation", (0.0, 0.0, 0.0, 1.0)))
    s_raw = (override or {}).get("scale", node.get("scale", (1.0, 1.0, 1.0)))
    return _trs_to_mat4(
        (float(t_raw[0]), float(t_raw[1]), float(t_raw[2])),
        (float(r_raw[0]), float(r_raw[1]), float(r_raw[2]), float(r_raw[3])),
        (float(s_raw[0]), float(s_raw[1]), float(s_raw[2])),
    )


def _compute_node_world_matrices(
    doc: dict[str, Any],
    overrides: dict[int, dict[str, Any]] | None = None,
) -> dict[int, list[float]]:
    nodes = doc.get("nodes") or []
    parent_of: dict[int, int] = {}
    for p_idx, nd in enumerate(nodes):
        for ch in nd.get("children") or []:
            if isinstance(ch, int) and 0 <= ch < len(nodes):
                parent_of[ch] = p_idx

    world: dict[int, list[float]] = {}
    visiting: set[int] = set()

    def _resolve(idx: int) -> list[float]:
        if idx in world:
            return world[idx]
        if idx in visiting:
            return [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
        visiting.add(idx)
        local_m = _node_local_mat4(nodes[idx], (overrides or {}).get(idx))
        if idx in parent_of:
            wm = _mat4_mul(_resolve(parent_of[idx]), local_m)
        else:
            wm = local_m
        visiting.discard(idx)
        world[idx] = wm
        return wm

    for i in range(len(nodes)):
        _resolve(i)
    return world


def _match_canonical_slot(bone_name: str) -> str | None:
    low = bone_name.strip().lower()
    cleaned = re.sub(r"^(?:def-|mixamorig\d*:|bip001\s+|armature[._/]|valvebiped\.bip01_)", "", low)
    for slot, patterns in HUMANOID_SLOT_PATTERNS.items():
        for pat in patterns:
            if re.search(pat, cleaned) or re.search(pat, low):
                return slot
    return None


def audit_vrm_meta(
    doc: dict[str, Any],
    *,
    entity_type: str = "corporation",
    project_has_violence: bool = False,
    project_has_sexual: bool = False,
    project_has_political: bool = False,
    require_modification: bool = True,
) -> dict[str, Any]:
    exts = doc.get("extensions") or {}
    nodes = doc.get("nodes") or []
    errors: list[str] = []
    warnings: list[str] = []

    if "VRMC_vrm" in exts:
        vrm = exts["VRMC_vrm"]
        meta = vrm.get("meta") or {}
        spec_ver = str(vrm.get("specVersion") or "1.0")
        commercial = str(meta.get("commercialUsage") or "").strip()
        modification = str(meta.get("modification") or "").strip()
        allow_redist = meta.get("allowRedistribution")
        allow_violent = bool(meta.get("allowExcessivelyViolentUsage", False))
        allow_sexual = bool(meta.get("allowExcessivelySexualUsage", False))
        allow_political = bool(meta.get("allowPoliticalOrReligiousUsage", False))
        credit_notation = str(meta.get("creditNotation") or "required")
        license_url = str(meta.get("licenseUrl") or "")

        if license_url and VRM_DISALLOWED_LICENSE_RE.search(license_url):
            errors.append(
                f"VRM 1.0 licenseUrl='{license_url}' specifies a prohibited non-commercial/copyleft/no-derivatives clause"
            )
        if commercial not in ("personalProfit", "corporation"):
            errors.append(
                f"VRM 1.0 commercialUsage='{commercial or 'missing'}' disallows commercial game use (require 'personalProfit' or 'corporation')"
            )
        elif entity_type == "corporation" and commercial != "corporation":
            errors.append(
                f"VRM 1.0 commercialUsage='{commercial}' restricts usage to individual creators (entity_type='corporation' requires 'corporation')"
            )

        if require_modification and modification == "prohibited":
            errors.append(
                "VRM 1.0 modification='prohibited' conflicts with studio style/recolor/rig normalization requirement"
            )
        if allow_redist is False:
            warnings.append("VRM 1.0 allowRedistribution=false: ship strictly compiled/packaged inside game build (compiled_game_only)")
        if project_has_violence and not allow_violent:
            errors.append("VRM 1.0 allowExcessivelyViolentUsage=false conflicts with project violence rating")
        if project_has_sexual and not allow_sexual:
            errors.append("VRM 1.0 allowExcessivelySexualUsage=false conflicts with project sexual-content rating")
        if project_has_political and not allow_political:
            errors.append("VRM 1.0 allowPoliticalOrReligiousUsage=false conflicts with project political/religious content")

        vrm_bonemap: dict[str, str] = {}
        hbones = ((vrm.get("humanoid") or {}).get("humanBones")) or {}
        for bkey, binfo in hbones.items():
            if isinstance(binfo, dict) and isinstance(binfo.get("node"), int):
                nidx = binfo["node"]
                if 0 <= nidx < len(nodes):
                    canon = VRM_BONE_TO_CANONICAL.get(bkey)
                    if canon:
                        vrm_bonemap[canon] = str(nodes[nidx].get("name") or f"node_{nidx}")

        expr_obj = vrm.get("expressions") or {}
        preset_exprs = sorted((expr_obj.get("preset") or {}).keys())
        custom_exprs = sorted((expr_obj.get("custom") or {}).keys())
        spring_ext = exts.get("VRMC_springBone") or {}
        spring_count = len(spring_ext.get("springs") or [])

        spdx_mapped = (
            "CC-BY-NC-4.0" if VRM_DISALLOWED_LICENSE_RE.search(license_url) else (
                "CC0-1.0" if "cc0" in license_url.lower() else (
                    "CC-BY-4.0" if "by/4.0" in license_url.lower() else "LicenseRef-VRM-1.0-Commercial"
                )
            )
        )
        return {
            "is_vrm": True,
            "vrm_version": f"1.0 ({spec_ver})",
            "allowed": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "mapped_spdx": spdx_mapped,
            "title": str(meta.get("name") or ""),
            "authors": list(meta.get("authors") or []),
            "commercial_usage": commercial,
            "modification": modification,
            "allow_redistribution": allow_redist,
            "credit_notation": credit_notation,
            "license_url": license_url,
            "humanoid_bone_map": vrm_bonemap,
            "expressions": preset_exprs + custom_exprs,
            "viseme_expressions": [e for e in preset_exprs if e in ("aa", "ih", "ou", "ee", "oh")],
            "spring_bone_groups": spring_count,
        }

    if "VRM" in exts:
        vrm0 = exts["VRM"]
        meta = vrm0.get("meta") or {}
        spec_ver = str(vrm0.get("specVersion") or "0.0")
        commercial = str(meta.get("commercialUssageName", meta.get("commercialUsageName", ""))).strip()
        violent = str(meta.get("violentUssageName", meta.get("violentUsageName", ""))).strip()
        sexual = str(meta.get("sexualUssageName", meta.get("sexualUsageName", ""))).strip()
        lic_name = str(meta.get("licenseName") or "").strip()
        other_url = str(meta.get("otherLicenseUrl") or "")

        if commercial.lower() != "allow":
            errors.append(
                f"VRM 0.x commercialUssageName='{commercial or 'missing'}' disallows commercial game use (must be 'Allow')"
            )
        if lic_name.lower() in ("redistribution_prohibited", "other") and not other_url:
            errors.append(
                f"VRM 0.x licenseName='{lic_name}' blocks shipping or lacks verifiable otherLicenseUrl terms"
            )
        if VRM_DISALLOWED_LICENSE_RE.search(lic_name) or (other_url and VRM_DISALLOWED_LICENSE_RE.search(other_url)):
            errors.append(f"VRM 0.x licenseName='{lic_name}' includes prohibited NC/ND/SA/GPL clause")
        if project_has_violence and violent.lower() != "allow":
            errors.append(f"VRM 0.x violentUssageName='{violent or 'Disallow'}' conflicts with project violence rating")
        if project_has_sexual and sexual.lower() != "allow":
            errors.append(f"VRM 0.x sexualUssageName='{sexual or 'Disallow'}' conflicts with project sexual-content rating")

        vrm_bonemap = {}
        for hb in ((vrm0.get("humanoid") or {}).get("humanBones")) or []:
            if isinstance(hb, dict) and isinstance(hb.get("node"), int):
                nidx = hb["node"]
                canon = VRM_BONE_TO_CANONICAL.get(str(hb.get("bone") or ""))
                if canon and 0 <= nidx < len(nodes):
                    vrm_bonemap[canon] = str(nodes[nidx].get("name") or f"node_{nidx}")

        bs_groups = ((vrm0.get("blendShapeMaster") or {}).get("blendShapeGroups")) or []
        expr_names = [str(g.get("presetName") or g.get("name") or "") for g in bs_groups if isinstance(g, dict)]
        spring_groups = ((vrm0.get("secondaryAnimation") or {}).get("boneGroups")) or []

        lic_low = lic_name.lower()
        spdx_mapped = "CC0-1.0" if "cc0" in lic_low else (
            "CC-BY-4.0" if "cc_by" in lic_low else "LicenseRef-VRM-0.x-Commercial"
        )
        return {
            "is_vrm": True,
            "vrm_version": f"0.x ({spec_ver})",
            "allowed": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "mapped_spdx": spdx_mapped,
            "title": str(meta.get("title") or ""),
            "authors": [str(meta["author"])] if meta.get("author") else [],
            "commercial_usage": commercial,
            "license_name": lic_name,
            "other_license_url": other_url,
            "humanoid_bone_map": vrm_bonemap,
            "expressions": expr_names,
            "viseme_expressions": [e for e in expr_names if e.lower() in ("a", "i", "u", "e", "o")],
            "spring_bone_groups": len(spring_groups),
        }

    return {"is_vrm": False}


def inspect_3d_asset(
    path: Path,
    *,
    engine: str = "godot",
    vrm_entity_type: str = "corporation",
    project_has_violence: bool = False,
    project_has_sexual: bool = False,
    project_has_political: bool = False,
) -> dict[str, Any]:
    try:
        doc, buffers = rp.load_gltf_container(path)
    except Exception as exc:
        return {"path": str(path), "is_gltf": False, "error": str(exc)}

    nodes = doc.get("nodes") or []
    meshes = doc.get("meshes") or []
    skins = doc.get("skins") or []
    animations = doc.get("animations") or []
    accessors = doc.get("accessors") or []

    vrm_info = audit_vrm_meta(
        doc,
        entity_type=vrm_entity_type,
        project_has_violence=project_has_violence,
        project_has_sexual=project_has_sexual,
        project_has_political=project_has_political,
    )

    bone_names: list[str] = []
    joint_node_indices: set[int] = set()
    for skin in skins:
        for j in skin.get("joints") or []:
            if isinstance(j, int) and 0 <= j < len(nodes):
                joint_node_indices.add(j)
                bname = str(nodes[j].get("name") or f"node_{j}")
                if bname not in bone_names:
                    bone_names.append(bname)

    bone_map: dict[str, str] = dict(vrm_info.get("humanoid_bone_map") or {}) if vrm_info.get("is_vrm") else {}
    for bname in bone_names:
        slot = _match_canonical_slot(bname)
        if slot and slot not in bone_map:
            bone_map[slot] = bname

    non_humanoid_hits = [b for b in bone_names if NON_HUMANOID_BONE_RE.search(b)]
    missing_core_humanoid = sorted(CORE_HUMANOID_SLOTS - set(bone_map.keys()))

    if not skins:
        skeleton_profile = "unrigged"
        humanoid = False
        retarget_eligible = False
    elif non_humanoid_hits or len(missing_core_humanoid) > 0:
        skeleton_profile = "non_humanoid_creature"
        humanoid = False
        retarget_eligible = False
    elif vrm_info.get("is_vrm"):
        skeleton_profile = "humanoid_vrm"
        humanoid = True
        retarget_eligible = True
    elif any("mixamorig" in b.lower() for b in bone_names):
        skeleton_profile = "humanoid_mixamo"
        humanoid = True
        retarget_eligible = True
    else:
        skeleton_profile = "humanoid_standard"
        humanoid = True
        retarget_eligible = True

    engine_target_map: dict[str, dict[str, str]] = {}
    if humanoid:
        for eng_name, slot_to_eng in ENGINE_HUMANOID_NAMES.items():
            engine_target_map[eng_name] = {
                src_b: slot_to_eng[slot]
                for slot, src_b in bone_map.items()
                if slot in slot_to_eng
            }

    clips: list[dict[str, Any]] = []
    root_or_hips_nodes = {
        idx for idx in joint_node_indices
        if _match_canonical_slot(str(nodes[idx].get("name") or "")) == "hips"
        or str(nodes[idx].get("name") or "").lower() in ("root", "armature")
    }
    for a_idx, anim in enumerate(animations):
        aname = str(anim.get("name") or f"clip_{a_idx}")
        samplers = anim.get("samplers") or []
        channels = anim.get("channels") or []
        max_t = 0.0
        has_root_motion = False
        root_xz_disp_m = 0.0

        for ch in channels:
            s_idx = ch.get("sampler")
            if not isinstance(s_idx, int) or not (0 <= s_idx < len(samplers)):
                continue
            samp = samplers[s_idx]
            in_acc = samp.get("input")
            out_acc = samp.get("output")
            if isinstance(in_acc, int) and 0 <= in_acc < len(accessors):
                acc_max = accessors[in_acc].get("max")
                if isinstance(acc_max, list) and acc_max:
                    max_t = max(max_t, float(acc_max[0]))
                else:
                    try:
                        times = rp.read_accessor(doc, buffers, in_acc)
                        if times:
                            max_t = max(max_t, max(float(t[0]) for t in times))
                    except Exception:
                        pass

            target = ch.get("target") or {}
            if target.get("path") == "translation" and target.get("node") in root_or_hips_nodes:
                if isinstance(out_acc, int) and 0 <= out_acc < len(accessors):
                    try:
                        vals = rp.read_accessor(doc, buffers, out_acc)
                        if len(vals) >= 2:
                            dx = float(vals[-1][0]) - float(vals[0][0])
                            dz = float(vals[-1][2]) - float(vals[0][2])
                            disp = math.hypot(dx, dz)
                            root_xz_disp_m = max(root_xz_disp_m, disp)
                            if disp > 0.05:
                                has_root_motion = True
                    except Exception:
                        pass

        clips.append({
            "name": aname,
            "duration_s": round(max_t, 4),
            "duration_ms": round(max_t * 1000.0, 2),
            "loop_hint": bool(LOOP_CLIP_HINT_RE.search(aname)),
            "has_root_motion": has_root_motion,
            "root_xz_displacement_m": round(root_xz_disp_m, 4),
            "channels": len(channels),
        })

    morph_names: set[str] = set()
    total_tris = 0
    min_xyz = [float("inf"), float("inf"), float("inf")]
    max_xyz = [float("-inf"), float("-inf"), float("-inf")]

    mesh_local_bounds: dict[int, tuple[list[float], list[float]]] = {}
    for m_idx, mesh in enumerate(meshes):
        extras = mesh.get("extras") or {}
        for tname in extras.get("targetNames") or []:
            morph_names.add(str(tname))
        m_min = [float("inf"), float("inf"), float("inf")]
        m_max = [float("-inf"), float("-inf"), float("-inf")]
        for prim in mesh.get("primitives") or []:
            if "indices" in prim and 0 <= int(prim["indices"]) < len(accessors):
                total_tris += int(accessors[int(prim["indices"])].get("count", 0)) // 3
            pos_idx = (prim.get("attributes") or {}).get("POSITION")
            if isinstance(pos_idx, int) and 0 <= pos_idx < len(accessors):
                pos_acc = accessors[pos_idx]
                if "indices" not in prim:
                    total_tris += int(pos_acc.get("count", 0)) // 3
                pmin = pos_acc.get("min")
                pmax = pos_acc.get("max")
                if isinstance(pmin, list) and len(pmin) == 3 and isinstance(pmax, list) and len(pmax) == 3:
                    for c in range(3):
                        m_min[c] = min(m_min[c], float(pmin[c]))
                        m_max[c] = max(m_max[c], float(pmax[c]))
                else:
                    try:
                        verts = rp.read_accessor(doc, buffers, pos_idx)
                        for v in verts:
                            for c in range(3):
                                m_min[c] = min(m_min[c], float(v[c]))
                                m_max[c] = max(m_max[c], float(v[c]))
                    except Exception:
                        pass
        if all(math.isfinite(x) for x in m_min + m_max):
            mesh_local_bounds[m_idx] = (m_min, m_max)

    world_mats = _compute_node_world_matrices(doc)
    mesh_nodes_found = False
    for n_idx, nd in enumerate(nodes):
        m_idx = nd.get("mesh")
        if isinstance(m_idx, int) and m_idx in mesh_local_bounds:
            mesh_nodes_found = True
            lm_min, lm_max = mesh_local_bounds[m_idx]
            wm = world_mats[n_idx]
            for cx in (lm_min[0], lm_max[0]):
                for cy in (lm_min[1], lm_max[1]):
                    for cz in (lm_min[2], lm_max[2]):
                        wx, wy, wz = _mat4_transform_point(wm, (cx, cy, cz))
                        min_xyz[0] = min(min_xyz[0], wx)
                        min_xyz[1] = min(min_xyz[1], wy)
                        min_xyz[2] = min(min_xyz[2], wz)
                        max_xyz[0] = max(max_xyz[0], wx)
                        max_xyz[1] = max(max_xyz[1], wy)
                        max_xyz[2] = max(max_xyz[2], wz)

    if not mesh_nodes_found:
        for lm_min, lm_max in mesh_local_bounds.values():
            for c in range(3):
                min_xyz[c] = min(min_xyz[c], lm_min[c])
                max_xyz[c] = max(max_xyz[c], lm_max[c])

    asset_hdr = doc.get("asset") or {}
    embedded_meta_texts: list[str] = []
    for key in ("copyright", "generator"):
        if asset_hdr.get(key):
            embedded_meta_texts.append(str(asset_hdr[key]))
    if asset_hdr.get("extras"):
        embedded_meta_texts.append(json.dumps(asset_hdr["extras"], ensure_ascii=False))
    for sc in doc.get("scenes") or []:
        if sc.get("name"):
            embedded_meta_texts.append(str(sc["name"]))
    for m in meshes:
        if m.get("name"):
            embedded_meta_texts.append(str(m["name"]))
    for nd in nodes:
        if nd.get("name"):
            embedded_meta_texts.append(str(nd["name"]))
    if vrm_info.get("is_vrm"):
        if vrm_info.get("title"):
            embedded_meta_texts.append(str(vrm_info["title"]))
        embedded_meta_texts.extend(str(a) for a in (vrm_info.get("authors") or []))

    arkit_matches = sorted(morph_names & set(rp.ARKIT_52_BLENDSHAPES))

    dims_m: list[float] | None = None
    pivot_grounded = None
    detected_grid_m: float | None = None
    if all(math.isfinite(x) for x in min_xyz + max_xyz):
        dims_m = [round(max_xyz[c] - min_xyz[c], 4) for c in range(3)]
        pivot_grounded = abs(min_xyz[1]) <= 0.02
        horiz = [d for d in (dims_m[0], dims_m[2]) if d > 0.05]
        if horiz:
            for g in reversed(MODULAR_GRID_UNITS_M):
                if all(abs(d - round(d / g) * g) <= 0.05 and d >= g - 0.05 for d in horiz):
                    detected_grid_m = g
                    break

    rig_validation: dict[str, Any] | None = None
    if skins:
        rig_eng = engine if engine in ("godot", "unity", "unreal", "web", "custom") else "any"
        rig_validation = rp.inspect_rig(path, engine=rig_eng, require_skin=True, deform_only=True)

    return {
        "schema_version": SCHEMA_VERSION,
        "path": str(path),
        "is_gltf": True,
        "rigged": len(skins) > 0,
        "animated": len(clips) > 0,
        "humanoid": humanoid,
        "retarget_humanoid_eligible": retarget_eligible,
        "skeleton_profile": skeleton_profile,
        "bone_count": len(bone_names),
        "bone_names": bone_names,
        "bone_map": bone_map,
        "engine_bone_maps": engine_target_map,
        "non_humanoid_flags": non_humanoid_hits,
        "missing_core_humanoid_slots": missing_core_humanoid if skins else [],
        "clips": clips,
        "triangles": total_tris,
        "arkit52_count": len(arkit_matches),
        "arkit52_present": len(arkit_matches) >= 52,
        "morph_target_count": len(morph_names),
        "dims_m": dims_m,
        "bbox_min_m": [round(x, 4) for x in min_xyz] if dims_m is not None else None,
        "bbox_max_m": [round(x, 4) for x in max_xyz] if dims_m is not None else None,
        "pivot_grounded": pivot_grounded,
        "detected_kit_grid_m": detected_grid_m,
        "embedded_metadata_texts": embedded_meta_texts,
        "vrm": vrm_info,
        "rig_validation": {
            "valid": rig_validation["valid"],
            "errors": rig_validation["errors"],
            "warnings": rig_validation["warnings"],
        } if rig_validation is not None else None,
    }


BLENDER_RETARGET_SCRIPT = """
import bpy, json, mathutils, os, sys

args = sys.argv[sys.argv.index("--") + 1:]
target_path, anim_path, out_path, bone_map_json, target_engine = args[0], args[1], args[2], args[3], args[4]
hips_bone_arg = args[5] if len(args) > 5 else ""
bone_map = json.loads(bone_map_json)  # {target_bone: source_bone}

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=target_path)
target_objs = list(bpy.data.objects)
target_arm = next((o for o in target_objs if o.type == "ARMATURE"), None)
target_meshes = [o for o in target_objs if o.type == "MESH"]
if target_arm is None:
    raise RuntimeError("Target NPC has no Armature")

# Snapshot existing objects and actions so only animation-library clips are retargeted
before_objs = set(bpy.data.objects)
before_actions = set(bpy.data.actions)
bpy.ops.import_scene.gltf(filepath=anim_path)
source_objs = [o for o in bpy.data.objects if o not in before_objs]
source_arm = next((o for o in source_objs if o.type == "ARMATURE"), None)
if source_arm is None:
    raise RuntimeError("Animation library has no Armature")

src_actions = [a for a in bpy.data.actions if a not in before_actions]
if source_arm.animation_data and source_arm.animation_data.action and source_arm.animation_data.action not in src_actions:
    src_actions.append(source_arm.animation_data.action)
if not src_actions:
    raise RuntimeError("Animation library contains zero actions")

# Reset both armatures to clean rest pose to sample rest world rotations and pelvis height ratio
if target_arm.animation_data:
    target_arm.animation_data_clear()
target_arm.animation_data_create()
if source_arm.animation_data is None:
    source_arm.animation_data_create()
source_arm.animation_data.action = None

for arm_obj in (source_arm, target_arm):
    for pb in arm_obj.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)
bpy.context.view_layer.update()

# Topological parent-before-child ordering of mapped target bones
def _bone_depth(bone):
    d = 0
    cur = bone.parent
    while cur is not None:
        d += 1
        cur = cur.parent
    return d

valid_pairs = [
    (tgt_b, src_b)
    for tgt_b, src_b in bone_map.items()
    if tgt_b in target_arm.pose.bones and src_b in source_arm.pose.bones
]
valid_pairs.sort(key=lambda pair: _bone_depth(target_arm.data.bones[pair[0]]))

tgt_hips = hips_bone_arg if (hips_bone_arg and hips_bone_arg in bone_map and hips_bone_arg in target_arm.pose.bones) else next(
    (tb for tb, _sb in valid_pairs if "hips" in tb.lower() or "pelvis" in tb.lower()),
    valid_pairs[0][0] if valid_pairs else "",
)
src_hips = bone_map.get(tgt_hips, "")

src_rest_world_q = {}
tgt_rest_world_q = {}
for tb, sb in valid_pairs:
    src_rest_world_q[sb] = (source_arm.matrix_world @ source_arm.data.bones[sb].matrix_local).to_quaternion()
    tgt_rest_world_q[tb] = (target_arm.matrix_world @ target_arm.data.bones[tb].matrix_local).to_quaternion()

if tgt_hips and src_hips and tgt_hips in target_arm.data.bones and src_hips in source_arm.data.bones:
    src_hips_rest_pos = (source_arm.matrix_world @ source_arm.data.bones[src_hips].matrix_local).to_translation()
    tgt_hips_rest_pos = (target_arm.matrix_world @ target_arm.data.bones[tgt_hips].matrix_local).to_translation()
    hips_scale = max(0.2, min(5.0, tgt_hips_rest_pos.z / max(0.05, abs(src_hips_rest_pos.z))))
else:
    src_hips_rest_pos = mathutils.Vector((0.0, 0.0, 1.0))
    tgt_hips_rest_pos = mathutils.Vector((0.0, 0.0, 1.0))
    hips_scale = 1.0

tgt_arm_inv = target_arm.matrix_world.inverted()
tgt_arm_q_inv = target_arm.matrix_world.to_quaternion().inverted()

for act in list(src_actions):
    source_arm.animation_data.action = act
    if hasattr(act, "slots") and len(act.slots) > 0 and hasattr(source_arm.animation_data, "action_slot"):
        obj_slot = next((s for s in act.slots if getattr(s, "target_id_type", "") == "OBJECT"), act.slots[0])
        source_arm.animation_data.action_slot = obj_slot
    f_start = int(round(act.frame_range[0]))
    f_end = max(f_start + 1, int(round(act.frame_range[1])))

    baked = bpy.data.actions.new(name=f"retargeted_{act.name}")
    target_arm.animation_data.action = baked

    for f in range(f_start, f_end + 1):
        bpy.context.scene.frame_set(f)
        bpy.context.view_layer.update()
        # Reset unmapped bones cleanly to rest each frame
        for pb in target_arm.pose.bones:
            pb.location = (0.0, 0.0, 0.0)
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            pb.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()

        for tb, sb in valid_pairs:
            src_pb = source_arm.pose.bones[sb]
            tgt_pb = target_arm.pose.bones[tb]
            src_pose_w = source_arm.matrix_world @ src_pb.matrix
            # World-space rest-pose-compensated delta rotation: preserves target A/T-pose & bone rolls
            delta_world_q = src_pose_w.to_quaternion() @ src_rest_world_q[sb].inverted()
            tgt_world_q = delta_world_q @ tgt_rest_world_q[tb]
            tgt_arm_rot = (tgt_arm_q_inv @ tgt_world_q).to_matrix().to_4x4()

            if tb == tgt_hips:
                src_hips_pos = src_pose_w.to_translation()
                tgt_world_pos = tgt_hips_rest_pos + (src_hips_pos - src_hips_rest_pos) * hips_scale
                tgt_arm_pos = tgt_arm_inv @ tgt_world_pos
                tgt_pb.matrix = mathutils.Matrix.Translation(tgt_arm_pos) @ tgt_arm_rot
            else:
                cur_head = tgt_pb.matrix.translation.copy()
                tgt_pb.matrix = mathutils.Matrix.Translation(cur_head) @ tgt_arm_rot
            bpy.context.view_layer.update()

            tgt_pb.keyframe_insert(data_path="rotation_quaternion", frame=f)
            if tb == tgt_hips:
                tgt_pb.keyframe_insert(data_path="location", frame=f)

    trk = target_arm.animation_data.nla_tracks.new()
    trk.name = act.name
    strip = trk.strips.new(act.name, f_start, baked)
    if hasattr(baked, "slots") and len(baked.slots) > 0 and hasattr(strip, "action_slot"):
        strip.action_slot = baked.slots[0]
    target_arm.animation_data.action = None

# Remove source armature/meshes & source actions before clean export
for o in source_objs:
    bpy.data.objects.remove(o, do_unlink=True)
for a in src_actions:
    if a.users == 0:
        bpy.data.actions.remove(a)

bpy.ops.object.select_all(action="DESELECT")
target_arm.select_set(True)
for m in target_meshes:
    m.select_set(True)

has_shape_keys = any(m.data and getattr(m.data, "shape_keys", None) for m in target_meshes)
os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
ext_out = os.path.splitext(out_path)[1].lower()
if ext_out == ".fbx":
    bpy.ops.export_scene.fbx(
        filepath=out_path,
        use_selection=True,
        global_scale=100.0 if target_engine == "unreal" else 1.0,
        apply_scale_options="FBX_SCALE_ALL",
        axis_forward="-Z",
        axis_up="Y",
        use_armature_deform_only=True,
        add_leaf_bones=False,
        bake_anim=True,
        bake_anim_use_nla_strips=True,
    )
else:
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=not has_shape_keys,
        export_def_bones=True,
        export_skins=True,
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_force_sampling=True,
    )
"""


def _sample_gltf_track(
    times: list[float],
    values: list[tuple[float, ...]],
    t: float,
    *,
    path: str,
    interpolation: str = "LINEAR",
) -> tuple[float, ...]:
    n = len(times)
    if n == 0 or not values:
        return (0.0, 0.0, 0.0, 1.0) if path == "rotation" else (0.0, 0.0, 0.0)
    stride = 3 if interpolation == "CUBICSPLINE" and len(values) >= 3 * n else 1
    def _val_at(k: int) -> tuple[float, ...]:
        return values[k * stride + (1 if stride == 3 else 0)]

    if t <= times[0] or n == 1:
        return _val_at(0)
    if t >= times[-1]:
        return _val_at(n - 1)
    lo, hi = 0, n - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if times[mid] <= t:
            lo = mid
        else:
            hi = mid
    if interpolation == "STEP" or times[hi] <= times[lo]:
        return _val_at(lo)
    alpha = (t - times[lo]) / (times[hi] - times[lo])
    v0 = _val_at(lo)
    v1 = _val_at(hi)
    if path == "rotation" and len(v0) >= 4 and len(v1) >= 4:
        return _quat_slerp(
            (float(v0[0]), float(v0[1]), float(v0[2]), float(v0[3])),
            (float(v1[0]), float(v1[1]), float(v1[2]), float(v1[3])),
            alpha,
        )
    return tuple(float(a) + alpha * (float(b) - float(a)) for a, b in zip(v0, v1))


def validate_foot_slide_and_root_motion(path: Path, *, max_foot_slide_m: float = 0.01) -> dict[str, Any]:
    errors: list[str] = []
    try:
        doc, buffers = rp.load_gltf_container(path)
    except Exception as exc:
        return {"valid": False, "errors": [str(exc)], "metrics": {}}

    nodes = doc.get("nodes") or []
    animations = doc.get("animations") or []
    accessors = doc.get("accessors") or []

    vrm_info = audit_vrm_meta(doc)
    vrm_map = vrm_info.get("humanoid_bone_map") or {} if vrm_info.get("is_vrm") else {}
    vrm_foot_names = {vrm_map[s] for s in ("left_foot", "right_foot") if s in vrm_map}
    vrm_hips_name = vrm_map.get("hips")

    foot_nodes: set[int] = set()
    hips_nodes: set[int] = set()
    for i, nd in enumerate(nodes):
        name = str(nd.get("name") or "")
        slot = _match_canonical_slot(name)
        if slot in ("left_foot", "right_foot") or name in vrm_foot_names:
            foot_nodes.add(i)
        if slot == "hips" or (vrm_hips_name and name == vrm_hips_name) or name.lower() in ("root", "armature"):
            hips_nodes.add(i)

    max_stance_drift = 0.0
    clips_checked = 0
    fk_samples_evaluated = 0

    for anim in animations:
        clips_checked += 1
        aname = str(anim.get("name") or f"clip_{clips_checked}")
        samplers = anim.get("samplers") or []
        parsed_tracks: list[tuple[int, str, list[float], list[tuple[float, ...]], str]] = []
        time_set: set[float] = set()
        direct_foot_trans_nodes: set[int] = set()

        for ch in anim.get("channels") or []:
            tgt = ch.get("target") or {}
            n_idx = tgt.get("node")
            cpath = str(tgt.get("path") or "")
            if not isinstance(n_idx, int) or cpath not in ("translation", "rotation", "scale"):
                continue
            s_idx = ch.get("sampler")
            if not isinstance(s_idx, int) or not (0 <= s_idx < len(samplers)):
                continue
            samp = samplers[s_idx]
            in_acc = samp.get("input")
            out_acc = samp.get("output")
            if not (isinstance(in_acc, int) and isinstance(out_acc, int)):
                continue
            if not (0 <= in_acc < len(accessors) and 0 <= out_acc < len(accessors)):
                continue
            try:
                raw_t = rp.read_accessor(doc, buffers, in_acc)
                raw_v = rp.read_accessor(doc, buffers, out_acc)
            except Exception:
                continue
            times = [float(x[0]) for x in raw_t]
            vals = [tuple(float(c) for c in v) for v in raw_v]
            if not times or not vals:
                continue
            interp = str(samp.get("interpolation") or "LINEAR")
            parsed_tracks.append((n_idx, cpath, times, vals, interp))
            for tv in times:
                time_set.add(round(tv, 5))
            if cpath == "translation" and n_idx in foot_nodes:
                direct_foot_trans_nodes.add(n_idx)

        if not parsed_tracks or not foot_nodes:
            continue

        sample_times = sorted(time_set)
        if len(sample_times) < 2:
            continue

        foot_world_trajs: dict[int, list[tuple[float, float, float]]] = {fi: [] for fi in foot_nodes}
        hips_world_trajs: dict[int, list[tuple[float, float, float]]] = {hi: [] for hi in hips_nodes}
        for t in sample_times:
            overrides: dict[int, dict[str, Any]] = {}
            for n_idx, cpath, times, vals, interp in parsed_tracks:
                overrides.setdefault(n_idx, {})[cpath] = _sample_gltf_track(
                    times, vals, t, path=cpath, interpolation=interp
                )
            world_mats = _compute_node_world_matrices(doc, overrides)
            fk_samples_evaluated += 1
            for fi in foot_nodes:
                wm = world_mats[fi]
                foot_world_trajs[fi].append((wm[3], wm[7], wm[11]))
            for hi in hips_nodes:
                wm = world_mats[hi]
                hips_world_trajs[hi].append((wm[3], wm[7], wm[11]))

        root_xz_disp = 0.0
        for traj in hips_world_trajs.values():
            if len(traj) >= 2:
                root_xz_disp = max(root_xz_disp, math.hypot(traj[-1][0] - traj[0][0], traj[-1][2] - traj[0][2]))
                xs = [p[0] for p in traj]
                zs = [p[2] for p in traj]
                root_xz_disp = max(root_xz_disp, math.hypot(max(xs) - min(xs), max(zs) - min(zs)))

        is_idle_clip = "idle" in aname.lower()
        enforce_fk_slide = (root_xz_disp > 0.05) or bool(direct_foot_trans_nodes) or is_idle_clip
        if not enforce_fk_slide:
            continue

        clip_failed = False
        for fi, traj in foot_world_trajs.items():
            if len(traj) < 2:
                continue
            if not (root_xz_disp > 0.05 or is_idle_clip or fi in direct_foot_trans_nodes):
                continue
            min_y = min(p[1] for p in traj)
            stance_ceiling_y = max(0.05, min_y + 0.05)
            for k in range(1, len(traj)):
                x0, y0, z0 = traj[k - 1]
                x1, y1, z1 = traj[k]
                if y0 <= stance_ceiling_y and y1 <= stance_ceiling_y:
                    drift = math.hypot(x1 - x0, z1 - z0)
                    max_stance_drift = max(max_stance_drift, drift)
                    if drift > max_foot_slide_m and not clip_failed:
                        errors.append(
                            f"Clip '{aname}': FK stance-phase foot-slide {drift * 100:.2f} cm > {max_foot_slide_m * 100:.1f} cm budget"
                        )
                        clip_failed = True
                        break

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "clips_checked": clips_checked,
            "fk_samples_evaluated": fk_samples_evaluated,
            "max_stance_foot_slide_cm": round(max_stance_drift * 100.0, 3),
        },
    }


def retarget_animation_library(
    target_npc: Path,
    anim_library: Path,
    output_path: Path,
    *,
    engine: str = "godot",
    execute: bool = False,
    emit_script_path: Path | None = None,
    blender_bin: str | None = None,
) -> dict[str, Any]:
    tgt_info = inspect_3d_asset(target_npc, engine=engine)
    src_info = inspect_3d_asset(anim_library, engine=engine)
    errors: list[str] = []

    if not tgt_info.get("is_gltf"):
        errors.append(f"Target NPC '{target_npc}' is not a valid glTF/GLB/VRM: {tgt_info.get('error')}")
    if not src_info.get("is_gltf"):
        errors.append(f"Animation library '{anim_library}' is not a valid glTF/GLB: {src_info.get('error')}")
    if errors:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": errors}

    if not tgt_info["retarget_humanoid_eligible"]:
        errors.append(
            f"Target NPC '{target_npc.name}' classified as '{tgt_info['skeleton_profile']}' "
            f"(non_humanoid_flags={tgt_info['non_humanoid_flags']}, missing_core={tgt_info['missing_core_humanoid_slots']}): "
            "humanoid retargeting blocked for non-humanoid creatures — author bespoke Control Rig/IK clips manually."
        )
    if not src_info["retarget_humanoid_eligible"]:
        errors.append(
            f"Animation library '{anim_library.name}' classified as '{src_info['skeleton_profile']}': "
            "humanoid retargeting blocked for non-humanoid animation source."
        )
    if not src_info.get("clips"):
        errors.append(f"Animation library '{anim_library.name}' contains zero animation clips")

    paired_map: dict[str, str] = {}
    if not errors:
        for slot, tgt_bone in tgt_info["bone_map"].items():
            if slot in src_info["bone_map"]:
                paired_map[tgt_bone] = src_info["bone_map"][slot]
        if len(paired_map) < len(CORE_HUMANOID_SLOTS):
            errors.append(
                f"Insufficient overlapping humanoid bone slots between target and animation library ({len(paired_map)} mapped)"
            )

    if errors:
        return {
            "schema_version": SCHEMA_VERSION,
            "valid": False,
            "errors": errors,
            "target_profile": tgt_info.get("skeleton_profile"),
            "source_profile": src_info.get("skeleton_profile"),
        }

    engine_profile_map = ENGINE_HUMANOID_NAMES.get(engine, ENGINE_HUMANOID_NAMES["godot"])
    if emit_script_path is not None:
        emit_script_path.parent.mkdir(parents=True, exist_ok=True)
        emit_script_path.write_text(BLENDER_RETARGET_SCRIPT.lstrip(), encoding="utf-8")

    rig_post: dict[str, Any] | None = None
    foot_post: dict[str, Any] | None = None
    executed = False
    if execute:
        exe = blender_bin or shutil.which("blender")
        if not exe:
            return {
                "schema_version": SCHEMA_VERSION,
                "valid": False,
                "errors": ["Local Blender binary not found on PATH for --execute retargeting"],
                "paired_bone_map": paired_map,
            }
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
            tf.write(BLENDER_RETARGET_SCRIPT)
            script_tmp = Path(tf.name)
        try:
            cmd = [
                exe, "--background", "--factory-startup", "--python-exit-code", "1",
                "--python", str(script_tmp), "--",
                str(target_npc.resolve()),
                str(anim_library.resolve()),
                str(output_path.resolve()),
                json.dumps(paired_map),
                engine,
                str(tgt_info["bone_map"].get("hips", "")),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode != 0 or not output_path.is_file():
                return {
                    "schema_version": SCHEMA_VERSION,
                    "valid": False,
                    "errors": [f"Blender retargeting failed (code {proc.returncode}): {proc.stderr or proc.stdout}"],
                    "paired_bone_map": paired_map,
                }
            executed = True
        finally:
            script_tmp.unlink(missing_ok=True)

        if output_path.suffix.lower() in (".glb", ".gltf"):
            rig_post = rp.inspect_rig(
                output_path,
                engine=engine if engine in ("godot", "unity", "unreal", "web", "custom") else "any",
                require_skin=True,
            )
            foot_post = validate_foot_slide_and_root_motion(output_path)
            if not rig_post["valid"]:
                errors.extend(rig_post["errors"])
            if not foot_post["valid"]:
                errors.extend(foot_post["errors"])

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "engine": engine,
        "target_profile": tgt_info["skeleton_profile"],
        "source_profile": src_info["skeleton_profile"],
        "paired_bone_map": paired_map,
        "engine_retarget_profile": engine_profile_map,
        "clips_to_transfer": src_info["clips"],
        "script_emitted": str(emit_script_path) if emit_script_path else None,
        "executed": executed,
        "output_path": str(output_path),
        "rig_validation": rig_post,
        "foot_slide_validation": foot_post,
    }


BLENDER_KIT_NORMALIZE_SCRIPT = """
import bpy, mathutils, os, sys

args = sys.argv[sys.argv.index("--") + 1:]
src_glb, dst_glb, target_engine, grid_m = args[0], args[1], args[2], float(args[3])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src_glb)
for o in list(bpy.data.objects):
    if o.type in ("CAMERA", "LIGHT"):
        bpy.data.objects.remove(o, do_unlink=True)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
if not meshes:
    raise RuntimeError("No meshes found in modular kit piece")

# Clear parents keeping world transforms, apply rotation/scale, and snap bottom-center pivot to (0, 0, 0)
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
coords = [o.matrix_world @ mathutils.Vector(c) for o in meshes for c in o.bound_box]
min_x, max_x = min(c.x for c in coords), max(c.x for c in coords)
min_y, max_y = min(c.y for c in coords), max(c.y for c in coords)
min_z, max_z = min(c.z for c in coords), max(c.z for c in coords)
offset = mathutils.Vector(((min_x + max_x) / 2.0, (min_y + max_y) / 2.0, min_z))
for o in meshes:
    o.location -= offset
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

# Create engine-specific collision proxy box (-colonly for Godot, UCX_<Mesh>_00 for Unreal)
base_name = meshes[0].name
size_x, size_y, size_z = max(0.05, max_x - min_x), max(0.05, max_y - min_y), max(0.05, max_z - min_z)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, size_z / 2.0))
col_obj = bpy.context.active_object
col_obj.scale = (size_x, size_y, size_z)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
if target_engine == "godot":
    col_obj.name = f"{base_name}-colonly"
elif target_engine == "unreal":
    col_obj.name = f"UCX_{base_name}_00"
else:
    col_obj.name = f"{base_name}_Collider"

# Generate decimated LOD1 (50%) and LOD2 (25%) helper copies for all piece meshes when polycount warrants
for m_obj in list(meshes):
    poly_count = len(m_obj.data.polygons) if m_obj.data else 0
    for lod_idx, ratio in ((1, 0.5), (2, 0.25)):
        lod_obj = m_obj.copy()
        lod_obj.data = m_obj.data.copy()
        lod_obj.name = f"{m_obj.name}_LOD{lod_idx}"
        bpy.context.collection.objects.link(lod_obj)
        if poly_count > 24:
            mod = lod_obj.modifiers.new(name="Decimate", type="DECIMATE")
            mod.ratio = ratio

os.makedirs(os.path.dirname(os.path.abspath(dst_glb)), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=dst_glb, export_format="GLB", export_yup=True, export_apply=True)
"""


def _infer_kit_piece_role(name: str) -> str:
    low = name.lower()
    for role, kws in (
        ("wall", ("wall", "facade", "fence", "gate")),
        ("floor", ("floor", "tile", "ground", "road", "path", "sidewalk", "pavement")),
        ("roof", ("roof", "gable", "chimney", "shingle")),
        ("door", ("door", "arch", "portal", "entrance", "window")),
        ("stairs", ("stair", "ramp", "ladder", "bridge")),
        ("building", ("house", "tower", "building", "shop", "inn", "castle", "keep")),
        ("foliage", ("tree", "bush", "rock", "cliff", "grass", "plant")),
    ):
        if any(kw in low for kw in kws):
            return role
    return "prop"


def normalize_modular_kit(
    kit_dir: Path,
    *,
    kit_name: str,
    project_root: Path,
    engine: str = "godot",
    grid_m: float | None = None,
    emit_script_path: Path | None = None,
    output_catalog_path: Path | None = None,
    execute: bool = False,
    blender_bin: str | None = None,
) -> dict[str, Any]:
    if not kit_dir.is_dir():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"Kit directory not found: {kit_dir}"], "pieces": []}

    glb_files = sorted(
        p for p in kit_dir.rglob("*")
        if p.is_file()
        and p.suffix.lower() in (".glb", ".gltf")
        and "normalized" not in p.relative_to(kit_dir).parts
    )
    if not glb_files:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "errors": [f"No .glb/.gltf pieces found in {kit_dir}"], "pieces": []}

    if grid_m is not None and grid_m not in MODULAR_GRID_UNITS_M:
        return {
            "schema_version": SCHEMA_VERSION,
            "valid": False,
            "errors": [f"Unsupported modular grid_m={grid_m} (expected one of {MODULAR_GRID_UNITS_M})"],
            "pieces": [],
        }

    errors: list[str] = []
    warnings: list[str] = []
    pieces: list[dict[str, Any]] = []
    pieces_by_src: dict[Path, dict[str, Any]] = {}
    detected_grids: list[float] = []

    collision_suffix = "-colonly" if engine == "godot" else ("UCX_<Mesh>_00" if engine == "unreal" else "MeshCollider")

    for fp in glb_files:
        info = inspect_3d_asset(fp, engine=engine)
        if not info.get("is_gltf"):
            errors.append(f"{fp.name}: invalid glTF/GLB ({info.get('error')})")
            continue
        dims = info.get("dims_m")
        det_grid = info.get("detected_kit_grid_m")
        if det_grid is not None:
            detected_grids.append(det_grid)
        eff_grid = grid_m or det_grid
        grid_aligned = False
        if dims and eff_grid:
            horiz = [d for d in (dims[0], dims[2]) if d > 0.05]
            grid_aligned = bool(horiz) and all(abs(d - round(d / eff_grid) * eff_grid) <= 0.05 for d in horiz)
            if not grid_aligned:
                warnings.append(f"{fp.name}: footprint {dims[0]}x{dims[2]} m does not snap cleanly to {eff_grid} m grid")

        pivot_ok = bool(info.get("pivot_grounded"))
        if not pivot_ok and dims is not None:
            warnings.append(f"{fp.name}: bottom pivot min_y={info['bbox_min_m'][1]} m != 0.0 m (needs ground-pivot pass)")

        rel_path = fp.resolve().relative_to(project_root.resolve()).as_posix() if fp.resolve().is_relative_to(project_root.resolve()) else str(fp)
        piece_rec = {
            "piece_id": fp.stem,
            "role": _infer_kit_piece_role(fp.stem),
            "path": rel_path,
            "triangles": info.get("triangles", 0),
            "dims_m": dims,
            "pivot_grounded": pivot_ok,
            "detected_grid_m": det_grid,
            "grid_aligned": grid_aligned,
            "collision_proxy": f"{fp.stem}-colonly" if engine == "godot" else (f"UCX_{fp.stem}_00" if engine == "unreal" else f"{fp.stem}_Collider"),
            "lod_targets": ["LOD0", "LOD1_50pct", "LOD2_25pct"],
        }
        pieces.append(piece_rec)
        pieces_by_src[fp] = piece_rec

    if emit_script_path is not None:
        emit_script_path.parent.mkdir(parents=True, exist_ok=True)
        emit_script_path.write_text(BLENDER_KIT_NORMALIZE_SCRIPT.lstrip(), encoding="utf-8")

    normalized_count = 0
    if execute:
        exe = blender_bin or shutil.which("blender")
        if not exe:
            errors.append("Local Blender binary not found on PATH for --execute kit normalization")
        else:
            with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
                tf.write(BLENDER_KIT_NORMALIZE_SCRIPT)
                script_tmp = Path(tf.name)
            try:
                norm_dir = kit_dir / "normalized"
                norm_dir.mkdir(parents=True, exist_ok=True)
                target_g = grid_m or (detected_grids[0] if detected_grids else 2.0)
                for fp, piece_rec in pieces_by_src.items():
                    dst = norm_dir / f"{fp.stem}.glb"
                    proc = subprocess.run(
                        [exe, "--background", "--factory-startup", "--python-exit-code", "1",
                         "--python", str(script_tmp), "--", str(fp.resolve()), str(dst.resolve()), engine, str(target_g)],
                        capture_output=True, text=True, check=False,
                    )
                    if proc.returncode != 0:
                        errors.append(f"Blender normalize failed for {fp.name}: {proc.stderr or proc.stdout}")
                    else:
                        normalized_count += 1
                        if dst.is_file():
                            norm_info = inspect_3d_asset(dst, engine=engine)
                            piece_rec["normalized_path"] = (
                                dst.resolve().relative_to(project_root.resolve()).as_posix()
                                if dst.resolve().is_relative_to(project_root.resolve())
                                else str(dst)
                            )
                            piece_rec["normalized_pivot_grounded"] = bool(norm_info.get("pivot_grounded"))
                            piece_rec["normalized_dims_m"] = norm_info.get("dims_m")
            finally:
                script_tmp.unlink(missing_ok=True)

    resolved_grid = grid_m or (max(set(detected_grids), key=detected_grids.count) if detected_grids else None)
    catalog_doc = {
        "schema_version": SCHEMA_VERSION,
        "kit_name": kit_name,
        "engine": engine,
        "grid_m": resolved_grid,
        "collision_convention": collision_suffix,
        "piece_count": len(pieces),
        "pieces": pieces,
    }
    cat_out = output_catalog_path or (project_root / "game/assets/kit_catalog.json")
    cat_out.parent.mkdir(parents=True, exist_ok=True)
    existing = json.loads(cat_out.read_text(encoding="utf-8")) if cat_out.is_file() else {"schema_version": SCHEMA_VERSION, "kits": []}
    kits_list = [k for k in existing.get("kits", []) if k.get("kit_name") != kit_name]
    kits_list.append(catalog_doc)
    existing["kits"] = kits_list
    cat_out.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "kit_name": kit_name,
        "grid_m": resolved_grid,
        "piece_count": len(pieces),
        "normalized_count": normalized_count,
        "catalog_path": str(cat_out),
        "pieces": pieces,
    }


def _encode_png_rgba(path: Path, width: int, height: int, pixels: list[tuple[int, int, int, int]]) -> None:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        row_off = y * width
        for x in range(width):
            r, g, b, a = pixels[row_off + x]
            raw.extend((r, g, b, a))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(PNG_SIG + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))


def _parse_hex_rgb(h: str) -> tuple[int, int, int]:
    s = h.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        raise ValueError(f"Invalid hex swatch: {h!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def normalize_style_to_m0(
    src_png: Path,
    dst_png: Path,
    *,
    m0_reference: dict[str, Any],
    strength: float = 0.75,
    surface_extent_m: float | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    img = decode_png(src_png)
    w, h = img["width"], img["height"]
    pixels: list[tuple[int, int, int, int]] = img["pixels"]

    raw_palette = m0_reference.get("palette_hex") or m0_reference.get("palette") or []
    palette_rgb = [_parse_hex_rgb(str(c)) for c in raw_palette]
    strength_clamped = max(0.0, min(1.0, float(strength)))

    clamped_before = 0
    out_pixels: list[tuple[int, int, int, int]] = []
    for r, g, b, a in pixels:
        if a < 16:
            out_pixels.append((r, g, b, a))
            continue
        if max(r, g, b) < 30 or min(r, g, b) > 240:
            clamped_before += 1
        nr = max(30, min(240, r))
        ng = max(30, min(240, g))
        nb = max(30, min(240, b))
        if palette_rgb and strength_clamped > 0.0:
            best_c = min(
                palette_rgb,
                key=lambda c: (
                    (2.0 + ((nr + c[0]) * 0.5) / 256.0) * (nr - c[0]) ** 2
                    + 4.0 * (ng - c[1]) ** 2
                    + (2.0 + (255.0 - (nr + c[0]) * 0.5) / 256.0) * (nb - c[2]) ** 2
                ),
            )
            nr = max(30, min(240, int(round(nr * (1.0 - strength_clamped) + best_c[0] * strength_clamped))))
            ng = max(30, min(240, int(round(ng * (1.0 - strength_clamped) + best_c[1] * strength_clamped))))
            nb = max(30, min(240, int(round(nb * (1.0 - strength_clamped) + best_c[2] * strength_clamped))))
        out_pixels.append((nr, ng, nb, a))

    _encode_png_rgba(dst_png, w, h, out_pixels)

    target_td = m0_reference.get("target_texel_density_px_per_m")
    observed_td: float | None = None
    if surface_extent_m is not None and surface_extent_m > 0:
        observed_td = round(max(w, h) / float(surface_extent_m), 2)
        if target_td is not None and float(target_td) > 0:
            t_val = float(target_td)
            ratio = observed_td / t_val
            if ratio < 0.75 or ratio > 1.25:
                errors.append(
                    f"Texel density {observed_td} px/m deviates > ±25% from M0 target {t_val} px/m (surface={surface_extent_m} m)"
                )

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "source": str(src_png),
        "output": str(dst_png),
        "metrics": {
            "width": w,
            "height": h,
            "pbr_out_of_bounds_pixels_fixed": clamped_before,
            "palette_swatches": len(palette_rgb),
            "strength": strength_clamped,
            "observed_texel_density_px_per_m": observed_td,
            "target_texel_density_px_per_m": target_td,
        },
    }


def build_local_asset_catalog(project_root: Path) -> dict[str, Any]:
    manifest_file = project_root / "game/assets/manifest.spdx.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.is_file() else {"assets": []}
    kit_file = project_root / "game/assets/kit_catalog.json"
    kit_doc = json.loads(kit_file.read_text(encoding="utf-8")) if kit_file.is_file() else {"kits": []}

    records: list[dict[str, Any]] = []
    for entry in manifest.get("assets", []):
        derived = entry.get("derived_outputs") or []
        engines = sorted({str(d.get("engine")) for d in derived if d.get("engine")})
        rig_meta = entry.get("rig_animation") or {}
        records.append({
            "asset_id": entry.get("asset_id"),
            "provider": entry.get("provider"),
            "title": entry.get("title") or entry.get("asset_id"),
            "asset_type": entry.get("asset_type", "model"),
            "category": entry.get("category") or entry.get("asset_type", "prop"),
            "tags": list(entry.get("tags") or []),
            "spdx_license": entry.get("spdx_license", "UNKNOWN"),
            "license_tier": entry.get("license_tier", 5),
            "ai_generated": bool(entry.get("ai_generated", False)),
            "triangles": entry.get("triangles", rig_meta.get("triangles")),
            "rigged": bool(entry.get("rigged", rig_meta.get("rigged", False))),
            "animated": bool(entry.get("animated", rig_meta.get("animated", False))),
            "humanoid": bool(entry.get("humanoid", rig_meta.get("humanoid", False))),
            "skeleton_profile": rig_meta.get("skeleton_profile", "unrigged"),
            "bone_count": rig_meta.get("bone_count", 0),
            "clips": [c.get("name") for c in (rig_meta.get("clips") or [])],
            "modular_kit": bool(entry.get("modular_kit", False)),
            "kit_grid_m": entry.get("kit_grid_m", rig_meta.get("detected_kit_grid_m")),
            "engines": engines,
            "staged_paths": [d.get("path") for d in derived if d.get("path")],
        })

    catalog = {
        "schema_version": SCHEMA_VERSION,
        "generated_by": "scripts/asset_kit_retarget.py",
        "asset_count": len(records),
        "kit_count": len(kit_doc.get("kits", [])),
        "assets": records,
        "kits": kit_doc.get("kits", []),
    }
    out_path = project_root / "game/assets/asset_catalog.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
    return catalog


def query_local_asset_catalog(
    project_root: Path,
    *,
    query: str = "",
    category: str | None = None,
    tag: str | None = None,
    max_tris: int | None = None,
    rigged: bool = False,
    animated: bool = False,
    humanoid: bool = False,
    modular_kit: bool = False,
    max_tier: int | None = None,
    engine: str | None = None,
) -> list[dict[str, Any]]:
    cat_path = project_root / "game/assets/asset_catalog.json"
    catalog = json.loads(cat_path.read_text(encoding="utf-8")) if cat_path.is_file() else build_local_asset_catalog(project_root)

    terms = [t.lower() for t in query.split() if t.strip()]
    results: list[dict[str, Any]] = []
    for rec in catalog.get("assets", []):
        if category and str(rec.get("category", "")).lower() != category.lower():
            continue
        if tag and tag.lower() not in [str(t).lower() for t in (rec.get("tags") or [])]:
            continue
        if max_tris is not None and rec.get("triangles") is not None and int(rec["triangles"]) > max_tris:
            continue
        if rigged and not rec.get("rigged"):
            continue
        if animated and not rec.get("animated"):
            continue
        if humanoid and not rec.get("humanoid"):
            continue
        if modular_kit and not rec.get("modular_kit"):
            continue
        if max_tier is not None and int(rec.get("license_tier", 5)) > max_tier:
            continue
        if engine and engine.lower() not in [e.lower() for e in (rec.get("engines") or [])]:
            continue
        if terms:
            hay = " ".join([
                str(rec.get("asset_id") or ""),
                str(rec.get("title") or ""),
                str(rec.get("category") or ""),
                " ".join(str(t) for t in (rec.get("tags") or [])),
                " ".join(str(c) for c in (rec.get("clips") or [])),
            ]).lower()
            if not all(t in hay for t in terms):
                continue
        results.append(rec)
    return results
