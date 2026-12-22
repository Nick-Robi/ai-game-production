from __future__ import annotations

import math
from pathlib import Path
import sys
from typing import Any, Mapping

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.skeleton_canonical_56 import (
    BONE_PARENT_MAP,
    BONE_USE_CONNECT_MAP,
    CANONICAL_64_BONES,
    CANONICAL_64_SET,
    SKELETON_PROFILE,
)

SCHEMA_VERSION = "1.0.0"

ARCHETYPE_PROPORTIONS: dict[str, dict[str, float]] = {
    "stylized_anime_vrm": {"height_m": 1.62, "shoulder_half_w": 0.175, "hip_half_w": 0.088, "arm_length": 0.54, "head_scale": 1.08, "a_pose_deg": 35.0},
    "realistic_mhr": {"height_m": 1.75, "shoulder_half_w": 0.205, "hip_half_w": 0.098, "arm_length": 0.60, "head_scale": 0.96, "a_pose_deg": 35.0},
}


def _d2r(deg: float) -> float:
    return round(math.radians(deg), 6)


def _deg(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0) -> tuple[float, float, float]:
    return (_d2r(rx), _d2r(ry), _d2r(rz))


def _build_fist_clench_pose() -> dict[str, tuple[float, float, float]]:
    pose: dict[str, tuple[float, float, float]] = {"leftLowerArm": _deg(45.0), "rightLowerArm": _deg(45.0)}
    finger_curls = (
        ("Thumb", ("Metacarpal", "Proximal", "Distal"), (30.0, 50.0, 65.0)),
        ("Index", ("Proximal", "Intermediate", "Distal"), (80.0, 95.0, 60.0)),
        ("Middle", ("Proximal", "Intermediate", "Distal"), (85.0, 100.0, 65.0)),
        ("Ring", ("Proximal", "Intermediate", "Distal"), (85.0, 100.0, 65.0)),
        ("Little", ("Proximal", "Intermediate", "Distal"), (85.0, 95.0, 60.0)),
    )
    for side, sgn in (("left", 1.0), ("right", -1.0)):
        for fname, segs, angles in finger_curls:
            for seg, deg in zip(segs, angles):
                pose[f"{side}{fname}{seg}"] = (
                    _deg(deg, sgn * 25.0, -sgn * 20.0) if (fname == "Thumb" and seg == "Metacarpal") else _deg(0.0, 0.0, -sgn * deg)
                )
    return pose


MODULAR_ROM_POSES_12: dict[str, dict[str, tuple[float, float, float]]] = {
    "neutral_a": {},
    "squat_120": {
        "hips": _deg(18.0), "spine": _deg(16.0), "chest": _deg(12.0), "upperChest": _deg(8.0),
        "leftUpperLeg": _deg(-110.0, 0.0, 8.0), "rightUpperLeg": _deg(-110.0, 0.0, -8.0),
        "leftUpperLegTwist": _deg(0.0, 10.0), "rightUpperLegTwist": _deg(0.0, -10.0),
        "leftLowerLeg": _deg(120.0), "rightLowerLeg": _deg(120.0),
        "leftFoot": _deg(-24.0), "rightFoot": _deg(-24.0),
        "leftUpperArm": _deg(-55.0, 0.0, -15.0), "rightUpperArm": _deg(-55.0, 0.0, 15.0),
        "leftLowerArm": _deg(-20.0), "rightLowerArm": _deg(-20.0),
    },
    "high_kick_110": {
        "hips": _deg(-10.0, 14.0, -8.0), "spine": _deg(-6.0, -10.0), "chest": _deg(-4.0, -8.0),
        "leftUpperLeg": _deg(-110.0, 8.0, 12.0), "leftUpperLegTwist": _deg(0.0, 15.0),
        "leftLowerLeg": _deg(8.0), "leftFoot": _deg(25.0),
        "rightUpperLeg": _deg(12.0, 0.0, -4.0), "rightLowerLeg": _deg(6.0),
        "leftUpperArm": _deg(25.0, 0.0, -30.0), "rightUpperArm": _deg(-35.0, 0.0, 25.0),
    },
    "overhead_reach_150": {
        "spine": _deg(-6.0), "chest": _deg(-8.0), "upperChest": _deg(-6.0),
        "leftShoulder": _deg(0.0, 0.0, 24.0), "rightShoulder": _deg(0.0, 0.0, -24.0),
        "leftUpperArm": _deg(0.0, -20.0, 126.0), "rightUpperArm": _deg(0.0, 20.0, -126.0),
        "leftUpperArmTwist": _deg(0.0, -30.0), "rightUpperArmTwist": _deg(0.0, 30.0),
        "leftLowerArm": _deg(-10.0), "rightLowerArm": _deg(-10.0),
    },
    "torso_twist_75": {
        "hips": _deg(0.0, -8.0), "spine": _deg(0.0, 22.0), "chest": _deg(0.0, 26.0), "upperChest": _deg(0.0, 27.0),
        "neck": _deg(0.0, -12.0), "head": _deg(0.0, -16.0),
        "leftShoulder": _deg(0.0, 10.0), "rightShoulder": _deg(0.0, -10.0),
    },
    "forearm_pronation_90": {
        "leftUpperArm": _deg(-20.0, 0.0, -12.0), "rightUpperArm": _deg(-20.0, 0.0, 12.0),
        "leftLowerArm": _deg(-85.0, 45.0), "rightLowerArm": _deg(-85.0, -45.0),
        "leftLowerArmTwist": _deg(0.0, 90.0), "rightLowerArmTwist": _deg(0.0, -90.0),
        "leftHand": _deg(8.0, 15.0), "rightHand": _deg(8.0, -15.0),
    },
    "fist_clench": _build_fist_clench_pose(),
    "seated_idle": {
        "hips": _deg(-6.0), "spine": _deg(6.0), "chest": _deg(4.0),
        "leftUpperLeg": _deg(-90.0, 0.0, 4.0), "rightUpperLeg": _deg(-90.0, 0.0, -4.0),
        "leftLowerLeg": _deg(90.0), "rightLowerLeg": _deg(90.0),
        "leftLowerLegTwist": _deg(0.0, 4.0), "rightLowerLegTwist": _deg(0.0, -4.0),
        "leftFoot": _deg(4.0), "rightFoot": _deg(4.0),
        "leftUpperArm": _deg(-24.0, 0.0, -22.0), "rightUpperArm": _deg(-24.0, 0.0, 22.0),
        "leftLowerArm": _deg(-62.0), "rightLowerArm": _deg(-62.0),
    },
    "neck_yaw_45": {"neck": _deg(0.0, 20.0), "head": _deg(0.0, 25.0), "leftEye": _deg(0.0, 10.0), "rightEye": _deg(0.0, 10.0)},
    "neck_pitch_35": {"neck": _deg(15.0), "head": _deg(20.0), "leftEye": _deg(8.0), "rightEye": _deg(8.0)},
    "shoulder_shrug_cross": {
        "leftShoulder": _deg(12.0, 18.0, 26.0), "rightShoulder": _deg(12.0, -18.0, -26.0),
        "leftUpperArm": _deg(-68.0, 42.0, -35.0), "rightUpperArm": _deg(-68.0, -42.0, 35.0),
        "leftUpperArmTwist": _deg(0.0, 35.0), "rightUpperArmTwist": _deg(0.0, -35.0),
        "leftLowerArm": _deg(-95.0), "rightLowerArm": _deg(-95.0),
    },
    "arkit_extreme_smile_blink_jaw": {
        "neck": _deg(-4.0, 6.0), "head": _deg(-6.0, 8.0, 4.0), "jaw": _deg(26.0),
        "leftEye": _deg(-6.0, 8.0), "rightEye": _deg(-6.0, 8.0),
    },
}

MODULAR_ROM_BLENDSHAPES_12: dict[str, dict[str, float]] = {
    name: ({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 1.0, "jawOpen": 1.0, "mouthSmileLeft": 1.0, "mouthSmileRight": 1.0} if name == "arkit_extreme_smile_blink_jaw" else {})
    for name in MODULAR_ROM_POSES_12
}


def _finite_vec3(value: Any, label: str) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{label}: expected 3 coordinates")
    coords = tuple(float(v) for v in value)
    if not all(math.isfinite(c) for c in coords):
        raise ValueError(f"{label}: coordinates must be finite")
    return coords


def build_canonical_bone_layout(
    archetype: str = "stylized_anime_vrm",
    joint_positions: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    if archetype not in ARCHETYPE_PROPORTIONS:
        raise ValueError(f"Unknown archetype {archetype!r}; expected one of {tuple(ARCHETYPE_PROPORTIONS)}")
    cfg = ARCHETYPE_PROPORTIONS[archetype]
    h, sw, hw, al = cfg["height_m"], cfg["shoulder_half_w"], cfg["hip_half_w"], cfg["arm_length"]
    ca, sa, sh_z = math.cos(math.radians(cfg["a_pose_deg"])), math.sin(math.radians(cfg["a_pose_deg"])), 0.805 * h
    by_name: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]] = {
        "root": ((0.0, 0.0, 0.0), (0.0, 0.0, 0.08 * h)),
        "hips": ((0.0, 0.0, 0.51 * h), (0.0, 0.0, 0.57 * h)),
        "spine": ((0.0, 0.0, 0.57 * h), (0.0, 0.0, 0.65 * h)),
        "chest": ((0.0, 0.0, 0.65 * h), (0.0, 0.0, 0.74 * h)),
        "upperChest": ((0.0, 0.0, 0.74 * h), (0.0, 0.0, 0.82 * h)),
        "neck": ((0.0, 0.0, 0.82 * h), (0.0, 0.0, 0.875 * h)),
        "head": ((0.0, 0.0, 0.875 * h), (0.0, 0.0, 0.99 * h)),
        "jaw": ((0.0, -0.025 * h, 0.895 * h), (0.0, -0.06 * h, 0.875 * h)),
        "leftEye": ((0.022 * h, -0.045 * h, 0.935 * h), (0.022 * h, -0.072 * h, 0.935 * h)),
        "rightEye": ((-0.022 * h, -0.045 * h, 0.935 * h), (-0.022 * h, -0.072 * h, 0.935 * h)),
    }
    fingers = (
        ("Thumb", ("Metacarpal", "Proximal", "Distal"), -0.018, -0.014),
        ("Index", ("Proximal", "Intermediate", "Distal"), -0.012, 0.008),
        ("Middle", ("Proximal", "Intermediate", "Distal"), -0.004, 0.012),
        ("Ring", ("Proximal", "Intermediate", "Distal"), 0.004, 0.010),
        ("Little", ("Proximal", "Intermediate", "Distal"), 0.012, 0.006),
    )
    for side, sgn in (("left", 1.0), ("right", -1.0)):
        p_sh, p_ua = (sgn * 0.045 * h, 0.0, sh_z), (sgn * sw, 0.0, sh_z)
        p_la = (p_ua[0] + sgn * 0.48 * al * ca, 0.0, p_ua[2] - 0.48 * al * sa)
        p_ha = (p_ua[0] + sgn * 0.90 * al * ca, 0.0, p_ua[2] - 0.90 * al * sa)
        p_ht = (p_ua[0] + sgn * al * ca, 0.0, p_ua[2] - al * sa)
        by_name[f"{side}Shoulder"] = (p_sh, p_ua)
        by_name[f"{side}UpperArm"] = (p_ua, p_la)
        by_name[f"{side}LowerArm"] = (p_la, p_ha)
        by_name[f"{side}Hand"] = (p_ha, p_ht)
        by_name[f"{side}UpperArmTwist"] = (tuple(0.5 * (a + b) for a, b in zip(p_ua, p_la)), p_la)
        by_name[f"{side}LowerArmTwist"] = (tuple(0.5 * (a + b) for a, b in zip(p_la, p_ha)), p_ha)
        for fname, segs, y_off, f_ext in fingers:
            base = (p_ha[0] + sgn * (0.04 + f_ext) * ca, y_off, p_ha[2] - (0.04 + f_ext) * sa)
            for idx, seg in enumerate(segs):
                hd = (base[0] + sgn * idx * 0.018 * ca, y_off, base[2] - idx * 0.018 * sa)
                tl = (base[0] + sgn * (idx + 1) * 0.018 * ca, y_off, base[2] - (idx + 1) * 0.018 * sa)
                by_name[f"{side}{fname}{seg}"] = (hd, tl)
        p_ul = (sgn * hw, 0.0, 0.50 * h)
        p_ll = (sgn * hw, 0.0, 0.275 * h)
        p_ft = (sgn * hw, 0.0, 0.055 * h)
        p_to = (sgn * hw, -0.085 * h, 0.025 * h)
        p_tt = (sgn * hw, -0.125 * h, 0.020 * h)
        by_name[f"{side}UpperLeg"] = (p_ul, p_ll)
        by_name[f"{side}LowerLeg"] = (p_ll, p_ft)
        by_name[f"{side}Foot"] = (p_ft, p_to)
        by_name[f"{side}Toes"] = (p_to, p_tt)
        by_name[f"{side}UpperLegTwist"] = ((sgn * hw, 0.0, 0.388 * h), p_ll)
        by_name[f"{side}LowerLegTwist"] = ((sgn * hw, 0.0, 0.165 * h), p_ft)

    if joint_positions is not None:
        unknown = sorted(set(joint_positions.keys()) - CANONICAL_64_SET)
        if unknown:
            raise KeyError(f"Unknown joint_positions bone(s): {', '.join(unknown)}")
        for bname, override in joint_positions.items():
            cur_hd, cur_tl = by_name[bname]
            if isinstance(override, Mapping):
                new_hd = _finite_vec3(override["head"], f"{bname}.head") if "head" in override else cur_hd
                new_tl = _finite_vec3(override["tail"], f"{bname}.tail") if "tail" in override else tuple(
                    new_hd[i] + (cur_tl[i] - cur_hd[i]) for i in range(3)
                )
            else:
                new_hd = _finite_vec3(override, bname)
                new_tl = tuple(new_hd[i] + (cur_tl[i] - cur_hd[i]) for i in range(3))
            if math.dist(new_hd, new_tl) < 1e-5:
                raise ValueError(f"Zero-length bone override for {bname!r}")
            by_name[bname] = (new_hd, new_tl)

    return [
        {
            "name": bname,
            "parent": BONE_PARENT_MAP[bname],
            "head": [round(c, 5) for c in by_name[bname][0]],
            "tail": [round(c, 5) for c in by_name[bname][1]],
            "use_connect": BONE_USE_CONNECT_MAP[bname],
            "use_deform": True,
            "roll": 0.0,
        }
        for bname in CANONICAL_64_BONES
    ]


def build_canonical_armature_in_blender(
    name: str,
    archetype: str = "stylized_anime_vrm",
    joint_positions: Mapping[str, Any] | None = None,
    *,
    target_mesh: Any = None,
) -> Any:
    import bpy  # WHY(platform): Defer bpy import so canonical_rig_preset imports cleanly on headless Linux CI.
    from mathutils import Vector

    specs = build_canonical_bone_layout(archetype=archetype, joint_positions=joint_positions)
    arm_data = bpy.data.armatures.new(name)
    arm_obj = bpy.data.objects.new(name, arm_data)
    bpy.context.collection.objects.link(arm_obj)
    prev_active = bpy.context.view_layer.objects.active
    prev_selected = list(bpy.context.selected_objects)
    for obj in prev_selected:
        obj.select_set(False)
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        created: dict[str, Any] = {}
        for spec in specs:
            eb = arm_data.edit_bones.new(spec["name"])
            eb.head = Vector(spec["head"])
            eb.tail = Vector(spec["tail"])
            eb.use_deform = True
            eb.roll = float(spec["roll"])
            created[spec["name"]] = eb
        for spec in specs:
            pr = spec["parent"]
            if pr is not None:
                eb = created[spec["name"]]
                eb.parent = created[pr]
                eb.use_connect = bool(BONE_USE_CONNECT_MAP[spec["name"]])
    finally:
        if arm_obj.mode == "EDIT":
            bpy.ops.object.mode_set(mode="OBJECT")
        arm_obj.select_set(False)
        for obj in prev_selected:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = prev_active

    arm_obj["skeleton_profile"] = SKELETON_PROFILE
    arm_obj["archetype"] = archetype
    if target_mesh is not None:
        existing_groups = set(target_mesh.vertex_groups.keys())
        for bname in CANONICAL_64_BONES:
            if bname not in existing_groups:
                target_mesh.vertex_groups.new(name=bname)
        arm_mod = next((m for m in target_mesh.modifiers if m.type == "ARMATURE"), None)
        if arm_mod is None:
            arm_mod = target_mesh.modifiers.new("CanonicalArmature", "ARMATURE")
        arm_mod.object = arm_obj
        arm_mod.use_deform_preserve_volume = True
    bpy.context.view_layer.update()
    return arm_obj


def _update_blender_view_layer() -> None:
    try:
        import bpy  # WHY(platform): Update Blender depsgraph only when running inside Blender runtime.
    except ImportError:
        return
    if getattr(bpy, "context", None) is not None and getattr(bpy.context, "view_layer", None) is not None:
        bpy.context.view_layer.update()


def reset_pose(armature: Any, *, mesh_obj: Any = None) -> dict[str, Any]:
    reset_bones: list[str] = []
    for pbone in armature.pose.bones:
        pbone.rotation_mode = "XYZ"
        pbone.rotation_euler = (0.0, 0.0, 0.0)
        reset_bones.append(pbone.name)
    reset_keys: list[str] = []
    if mesh_obj is not None and getattr(mesh_obj.data, "shape_keys", None) is not None:
        key_blocks = mesh_obj.data.shape_keys.key_blocks
        all_rom_keys = {k for vals in MODULAR_ROM_BLENDSHAPES_12.values() for k in vals}
        for kname in sorted(all_rom_keys):
            if kname in key_blocks:
                key_blocks[kname].value = 0.0
                reset_keys.append(kname)
    _update_blender_view_layer()
    return {"pose_name": "neutral_a", "reset_bones": reset_bones, "reset_shape_keys": reset_keys}


def apply_rom_pose(armature: Any, pose_name: str, *, mesh_obj: Any = None) -> dict[str, Any]:
    if pose_name not in MODULAR_ROM_POSES_12:
        raise KeyError(f"Unknown ROM pose {pose_name!r}; expected one of {tuple(MODULAR_ROM_POSES_12)}")
    reset_pose(armature, mesh_obj=mesh_obj)
    pose_map = MODULAR_ROM_POSES_12[pose_name]
    pose_bones = {pb.name: pb for pb in armature.pose.bones}
    applied_bones: list[str] = []
    missing_bones: list[str] = []
    for bname, euler in pose_map.items():
        if bname in pose_bones:
            pose_bones[bname].rotation_mode = "XYZ"
            pose_bones[bname].rotation_euler = tuple(float(v) for v in euler)
            applied_bones.append(bname)
        else:
            missing_bones.append(bname)
    applied_keys: list[str] = []
    if mesh_obj is not None and getattr(mesh_obj.data, "shape_keys", None) is not None:
        key_blocks = mesh_obj.data.shape_keys.key_blocks
        for kname, weight in MODULAR_ROM_BLENDSHAPES_12.get(pose_name, {}).items():
            if kname in key_blocks:
                key_blocks[kname].value = float(weight)
                applied_keys.append(kname)
    _update_blender_view_layer()
    return {
        "pose_name": pose_name,
        "applied_bones": applied_bones,
        "missing_bones": missing_bones,
        "applied_shape_keys": applied_keys,
    }
