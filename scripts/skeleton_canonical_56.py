from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

SCHEMA_VERSION = "1.0.0"
SKELETON_PROFILE = "canonical_56_plus_8"

_FINGER_SPECS: tuple[tuple[str, tuple[str, str, str]], ...] = (
    ("Thumb", ("Metacarpal", "Proximal", "Distal")),
    ("Index", ("Proximal", "Intermediate", "Distal")),
    ("Middle", ("Proximal", "Intermediate", "Distal")),
    ("Ring", ("Proximal", "Intermediate", "Distal")),
    ("Little", ("Proximal", "Intermediate", "Distal")),
)

_TORSO_HEAD_BONES: tuple[str, ...] = (
    "root", "hips", "spine", "chest", "upperChest",
    "neck", "head", "jaw", "leftEye", "rightEye",
)


def _build_side_arm_bones(side: str) -> tuple[str, ...]:
    base = [f"{side}Shoulder", f"{side}UpperArm", f"{side}LowerArm", f"{side}Hand"]
    for fname, segs in _FINGER_SPECS:
        for seg in segs:
            base.append(f"{side}{fname}{seg}")
    return tuple(base)


def _build_side_leg_bones(side: str) -> tuple[str, ...]:
    return (f"{side}UpperLeg", f"{side}LowerLeg", f"{side}Foot", f"{side}Toes")


CANONICAL_56_BONES: tuple[str, ...] = (
    _TORSO_HEAD_BONES
    + _build_side_arm_bones("left")
    + _build_side_arm_bones("right")
    + _build_side_leg_bones("left")
    + _build_side_leg_bones("right")
)

SIBLING_TWIST_8_BONES: tuple[str, ...] = (
    "leftUpperArmTwist", "leftLowerArmTwist", "rightUpperArmTwist", "rightLowerArmTwist",
    "leftUpperLegTwist", "leftLowerLegTwist", "rightUpperLegTwist", "rightLowerLegTwist",
)

CANONICAL_64_BONES: tuple[str, ...] = CANONICAL_56_BONES + SIBLING_TWIST_8_BONES
CANONICAL_64_SET: frozenset[str] = frozenset(CANONICAL_64_BONES)

TWIST_ALIAS_TO_CANONICAL: dict[str, str] = {
    "upperArmTwist_L": "leftUpperArmTwist",
    "lowerArmTwist_L": "leftLowerArmTwist",
    "upperArmTwist_R": "rightUpperArmTwist",
    "lowerArmTwist_R": "rightLowerArmTwist",
    "thighTwist_L": "leftUpperLegTwist",
    "calfTwist_L": "leftLowerLegTwist",
    "thighTwist_R": "rightUpperLegTwist",
    "calfTwist_R": "rightLowerLegTwist",
}

VRM1_HUMANOID_55_BONES: tuple[str, ...] = tuple(b for b in CANONICAL_56_BONES if b != "root")
VRM1_ANIME_54_BONES: tuple[str, ...] = tuple(b for b in VRM1_HUMANOID_55_BONES if b != "jaw")

HUMANOIT_CAD_28_CANONICAL: tuple[str, ...] = (
    "hips", "spine", "chest", "upperChest", "neck", "head",
    "leftShoulder", "leftUpperArm", "leftLowerArm", "leftHand",
    "rightShoulder", "rightUpperArm", "rightLowerArm", "rightHand",
    "leftUpperLeg", "leftLowerLeg", "leftFoot",
    "rightUpperLeg", "rightLowerLeg", "rightFoot",
) + SIBLING_TWIST_8_BONES


def _build_parent_map() -> dict[str, str | None]:
    parents: dict[str, str | None] = {
        "root": None, "hips": "root", "spine": "hips", "chest": "spine",
        "upperChest": "chest", "neck": "upperChest", "head": "neck",
        "jaw": "head", "leftEye": "head", "rightEye": "head",
    }
    for side in ("left", "right"):
        parents[f"{side}Shoulder"] = "upperChest"
        parents[f"{side}UpperArm"] = f"{side}Shoulder"
        parents[f"{side}LowerArm"] = f"{side}UpperArm"
        parents[f"{side}Hand"] = f"{side}LowerArm"
        parents[f"{side}UpperArmTwist"] = f"{side}UpperArm"
        parents[f"{side}LowerArmTwist"] = f"{side}LowerArm"
        for fname, segs in _FINGER_SPECS:
            prev = f"{side}Hand"
            for seg in segs:
                bname = f"{side}{fname}{seg}"
                parents[bname] = prev
                prev = bname
        parents[f"{side}UpperLeg"] = "hips"
        parents[f"{side}LowerLeg"] = f"{side}UpperLeg"
        parents[f"{side}Foot"] = f"{side}LowerLeg"
        parents[f"{side}Toes"] = f"{side}Foot"
        parents[f"{side}UpperLegTwist"] = f"{side}UpperLeg"
        parents[f"{side}LowerLegTwist"] = f"{side}LowerLeg"
    return parents


BONE_PARENT_MAP: dict[str, str | None] = _build_parent_map()

CONNECTED_SPINE_BONES: frozenset[str] = frozenset({"spine", "chest", "upperChest", "neck", "head"})
BONE_USE_CONNECT_MAP: dict[str, bool] = {
    bone: (bone in CONNECTED_SPINE_BONES) for bone in CANONICAL_64_BONES
}


def _pascal_name(camel: str) -> str:
    return camel[0].upper() + camel[1:]


def _build_unity_map() -> dict[str, str]:
    mapping = {b: _pascal_name(b) for b in CANONICAL_64_BONES}
    for side, prefix in (("left", "Left"), ("right", "Right")):
        mapping[f"{side}ThumbMetacarpal"] = f"{prefix}ThumbProximal"
        mapping[f"{side}ThumbProximal"] = f"{prefix}ThumbIntermediate"
    return mapping


def _build_unreal_map() -> dict[str, str]:
    mapping: dict[str, str] = {
        "root": "root", "hips": "pelvis", "spine": "spine_01", "chest": "spine_03",
        "upperChest": "spine_05", "neck": "neck_01", "head": "head",
        "jaw": "jaw", "leftEye": "eye_l", "rightEye": "eye_r",
    }
    finger_ue = (("Thumb", "thumb"), ("Index", "index"), ("Middle", "middle"), ("Ring", "ring"), ("Little", "pinky"))
    for side, sfx in (("left", "l"), ("right", "r")):
        mapping[f"{side}Shoulder"] = f"clavicle_{sfx}"
        mapping[f"{side}UpperArm"] = f"upperarm_{sfx}"
        mapping[f"{side}LowerArm"] = f"lowerarm_{sfx}"
        mapping[f"{side}Hand"] = f"hand_{sfx}"
        mapping[f"{side}UpperArmTwist"] = f"upperarm_twist_01_{sfx}"
        mapping[f"{side}LowerArmTwist"] = f"lowerarm_twist_01_{sfx}"
        for fname, ue_f in finger_ue:
            segs = ("Metacarpal", "Proximal", "Distal") if fname == "Thumb" else ("Proximal", "Intermediate", "Distal")
            for idx, seg in enumerate(segs, start=1):
                mapping[f"{side}{fname}{seg}"] = f"{ue_f}_0{idx}_{sfx}"
        mapping[f"{side}UpperLeg"] = f"thigh_{sfx}"
        mapping[f"{side}LowerLeg"] = f"calf_{sfx}"
        mapping[f"{side}Foot"] = f"foot_{sfx}"
        mapping[f"{side}Toes"] = f"ball_{sfx}"
        mapping[f"{side}UpperLegTwist"] = f"thigh_twist_01_{sfx}"
        mapping[f"{side}LowerLegTwist"] = f"calf_twist_01_{sfx}"
    return mapping


def _build_mhr_map() -> dict[str, str]:
    mapping: dict[str, str] = {
        "root": "body_world", "hips": "root", "spine": "c_spine0", "chest": "c_spine1",
        "upperChest": "c_spine2", "neck": "c_neck", "head": "c_head",
        "jaw": "c_jaw", "leftEye": "l_eye", "rightEye": "r_eye",
    }
    finger_mhr = (("Thumb", "thumb", 0), ("Index", "index", 1), ("Middle", "middle", 1), ("Ring", "ring", 1), ("Little", "pinky", 1))
    for side, pfx in (("left", "l"), ("right", "r")):
        mapping[f"{side}Shoulder"] = f"{pfx}_clavicle"
        mapping[f"{side}UpperArm"] = f"{pfx}_uparm"
        mapping[f"{side}LowerArm"] = f"{pfx}_lowarm"
        mapping[f"{side}Hand"] = f"{pfx}_wrist"
        mapping[f"{side}UpperArmTwist"] = f"{pfx}_uparm_twist"
        mapping[f"{side}LowerArmTwist"] = f"{pfx}_lowarm_twist"
        for fname, mf, start_idx in finger_mhr:
            segs = ("Metacarpal", "Proximal", "Distal") if fname == "Thumb" else ("Proximal", "Intermediate", "Distal")
            for offset, seg in enumerate(segs):
                mapping[f"{side}{fname}{seg}"] = f"{pfx}_{mf}{start_idx + offset}"
        mapping[f"{side}UpperLeg"] = f"{pfx}_upleg"
        mapping[f"{side}LowerLeg"] = f"{pfx}_lowleg"
        mapping[f"{side}Foot"] = f"{pfx}_foot"
        mapping[f"{side}Toes"] = f"{pfx}_ball"
        mapping[f"{side}UpperLegTwist"] = f"{pfx}_upleg_twist"
        mapping[f"{side}LowerLegTwist"] = f"{pfx}_lowleg_twist"
    return mapping


CANONICAL_TO_ENGINE: dict[str, dict[str, str]] = {
    "canonical": {b: b for b in CANONICAL_64_BONES},
    "vrm1": {b: b for b in CANONICAL_64_BONES},
    "godot": {b: _pascal_name(b) for b in CANONICAL_64_BONES},
    "unity": _build_unity_map(),
    "unreal": _build_unreal_map(),
    "three_vrm": {b: f"Normalized_{b}" for b in CANONICAL_64_BONES},
    "mhr": _build_mhr_map(),
}

ENGINE_TO_CANONICAL: dict[str, dict[str, str]] = {
    eng: {v: k for k, v in tbl.items()} for eng, tbl in CANONICAL_TO_ENGINE.items()
}

ENGINE_STANDARDS: tuple[str, ...] = tuple(CANONICAL_TO_ENGINE.keys())
EXTERNAL_ENGINE_STANDARDS: tuple[str, ...] = tuple(e for e in ENGINE_STANDARDS if e != "canonical")

HUMANOIT_CAD_28_MHR: tuple[str, ...] = tuple(
    CANONICAL_TO_ENGINE["mhr"][b] for b in HUMANOIT_CAD_28_CANONICAL
)

PROFILE_ALLOWED_CANONICAL: dict[str, frozenset[str]] = {
    "full": CANONICAL_64_SET,
    "canonical_56": frozenset(CANONICAL_56_BONES),
    "vrm1_55": frozenset(VRM1_HUMANOID_55_BONES),
    "vrm1_anime_54": frozenset(VRM1_ANIME_54_BONES),
    "humanoit_cad_28": frozenset(HUMANOIT_CAD_28_CANONICAL),
}


def get_profile_bones(engine: str, profile: str = "full") -> tuple[str, ...]:
    if engine not in CANONICAL_TO_ENGINE:
        raise ValueError(f"Unknown engine standard {engine!r}; expected one of {ENGINE_STANDARDS}")
    if profile not in PROFILE_ALLOWED_CANONICAL:
        raise ValueError(f"Unknown skeleton profile {profile!r}; expected one of {tuple(PROFILE_ALLOWED_CANONICAL)}")
    allowed = PROFILE_ALLOWED_CANONICAL[profile]
    tbl = CANONICAL_TO_ENGINE[engine]
    return tuple(tbl[b] for b in CANONICAL_64_BONES if b in allowed)


def get_humanoit_cad_28_mapping() -> dict[str, str]:
    mhr_tbl = CANONICAL_TO_ENGINE["mhr"]
    return {b: mhr_tbl[b] for b in HUMANOIT_CAD_28_CANONICAL}


def remap_bone_name(
    name: str,
    source_engine: str,
    target_engine: str,
    *,
    profile: str = "full",
) -> str:
    if source_engine not in ENGINE_TO_CANONICAL:
        raise ValueError(f"Unknown source_engine {source_engine!r}; expected one of {ENGINE_STANDARDS}")
    if target_engine not in CANONICAL_TO_ENGINE:
        raise ValueError(f"Unknown target_engine {target_engine!r}; expected one of {ENGINE_STANDARDS}")
    if profile not in PROFILE_ALLOWED_CANONICAL:
        raise ValueError(f"Unknown skeleton profile {profile!r}; expected one of {tuple(PROFILE_ALLOWED_CANONICAL)}")
    src_map = ENGINE_TO_CANONICAL[source_engine]
    if name in src_map:
        canonical = src_map[name]
    elif source_engine == "canonical" and name in TWIST_ALIAS_TO_CANONICAL:
        canonical = TWIST_ALIAS_TO_CANONICAL[name]
    else:
        raise KeyError(f"Bone {name!r} not found in engine standard {source_engine!r}")
    if canonical not in PROFILE_ALLOWED_CANONICAL[profile]:
        raise KeyError(f"Bone {name!r} (canonical {canonical!r}) excluded by profile {profile!r}")
    return CANONICAL_TO_ENGINE[target_engine][canonical]


def validate_bijective_mapping() -> dict[str, Any]:
    errors: list[str] = []
    engine_counts: dict[str, int] = {}
    if len(CANONICAL_56_BONES) != 56:
        errors.append(f"Expected 56 core bones, got {len(CANONICAL_56_BONES)}")
    if len(SIBLING_TWIST_8_BONES) != 8:
        errors.append(f"Expected 8 twist bones, got {len(SIBLING_TWIST_8_BONES)}")
    if len(CANONICAL_64_SET) != 64:
        errors.append(f"Expected 64 unique canonical bones, got {len(CANONICAL_64_SET)}")
    for eng, fwd in CANONICAL_TO_ENGINE.items():
        rev = ENGINE_TO_CANONICAL[eng]
        engine_counts[eng] = len(fwd)
        if set(fwd.keys()) != CANONICAL_64_SET:
            errors.append(f"{eng}: key set mismatch with CANONICAL_64_BONES")
        if len(rev) != len(fwd):
            errors.append(f"{eng}: non-injective forward map ({len(rev)} unique targets for {len(fwd)} bones)")
        for bone in CANONICAL_64_BONES:
            mapped = fwd.get(bone)
            if mapped is None or rev.get(mapped) != bone:
                errors.append(f"{eng}: round-trip failed for {bone!r} -> {mapped!r}")
    return {
        "valid": len(errors) == 0,
        "bone_count": len(CANONICAL_64_BONES),
        "core_count": len(CANONICAL_56_BONES),
        "twist_count": len(SIBLING_TWIST_8_BONES),
        "engines": engine_counts,
        "errors": errors,
    }


_END_LEAK_RE = re.compile(r"_end$", re.IGNORECASE)
_CHAIN_SEG_RE = re.compile(r"(?:_Tip|[_.-]\d+)$")
_TRAILING_NUM_RE = re.compile(r"(\d+)$")


def _chain_prefix(bone_name: str) -> str:
    if bone_name.endswith("_Tip"):
        return bone_name[:-4]
    stripped = _CHAIN_SEG_RE.sub("", bone_name)
    return stripped if stripped else bone_name


def _chain_sort_key(bone_name: str) -> tuple[int, int, str]:
    if bone_name.endswith("_Tip"):
        return (2, 0, bone_name)
    match = _TRAILING_NUM_RE.search(bone_name)
    if match is not None:
        return (1, int(match.group(1)), bone_name)
    return (0, 0, bone_name)


def classify_spring_bones(
    bone_names: Iterable[str],
    *,
    parent_map: Mapping[str, str | None] | None = None,
    max_chains: int = 16,
    max_dynamic_joints: int = 64,
) -> dict[str, Any]:
    ordered = list(dict.fromkeys(bone_names))
    canonical: list[str] = []
    end_leaks: list[str] = []
    secondary: list[str] = []
    for name in ordered:
        if _END_LEAK_RE.search(name):
            end_leaks.append(name)
        elif name in CANONICAL_64_SET:
            canonical.append(name)
        else:
            secondary.append(name)

    chains: list[dict[str, Any]] = []
    if parent_map is not None:
        sec_set = set(secondary)
        children: dict[str, list[str]] = {b: [] for b in secondary}
        roots: list[str] = []
        for b in secondary:
            pr = parent_map.get(b)
            if pr in sec_set:
                children[pr].append(b)
            else:
                roots.append(b)
        for root in roots:
            stack: list[list[str]] = [[root]]
            while stack:
                path = stack.pop(0)
                kids = children.get(path[-1], [])
                if not kids:
                    leaf = path[-1]
                    cid = _chain_prefix(leaf if leaf.endswith("_Tip") else path[0])
                    chains.append({"chain_id": cid, "root_bone": path[0], "bones": path, "leaf_bone": leaf})
                else:
                    for k in kids:
                        if k not in path:
                            stack.append(path + [k])
    else:
        grouped: dict[str, list[str]] = {}
        for b in secondary:
            grouped.setdefault(_chain_prefix(b), []).append(b)
        for cid, members in grouped.items():
            ordered_chain = sorted(members, key=_chain_sort_key)
            chains.append({
                "chain_id": cid,
                "root_bone": ordered_chain[0],
                "bones": ordered_chain,
                "leaf_bone": ordered_chain[-1],
            })

    missing_tip_chains = [c["chain_id"] for c in chains if not c["leaf_bone"].endswith("_Tip")]
    dynamic_joint_count = len(secondary)
    errors: list[str] = []
    unreachable = set(secondary).difference(bone for chain in chains for bone in chain["bones"])
    if unreachable:
        errors.append(f"Parent cycle leaves spring joints unreachable: {', '.join(sorted(unreachable))}")
    if end_leaks:
        errors.append(f"Rejected *_end bone leak(s): {', '.join(end_leaks)}")
    if missing_tip_chains:
        errors.append(f"Spring chain(s) missing *_Tip leaf bone: {', '.join(missing_tip_chains)}")
    if len(chains) > max_chains:
        errors.append(f"Spring chain count {len(chains)} exceeds LOD0 cap {max_chains}")
    if dynamic_joint_count > max_dynamic_joints:
        errors.append(f"Spring dynamic joint count {dynamic_joint_count} exceeds LOD0 cap {max_dynamic_joints}")

    return {
        "valid": len(errors) == 0,
        "canonical_bones": canonical,
        "chains": chains,
        "chain_count": len(chains),
        "dynamic_joint_count": dynamic_joint_count,
        "max_chains": max_chains,
        "max_dynamic_joints": max_dynamic_joints,
        "end_leaks": end_leaks,
        "missing_tip_chains": missing_tip_chains,
        "errors": errors,
    }
