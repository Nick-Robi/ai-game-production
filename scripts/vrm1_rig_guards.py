from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.outline_and_material_baker import (
    FORBIDDEN_OUTLINE_CHANNEL, SKINNED_SEAM_MIN_DOT, VRM_SEAM_MIN_DOT,
    _check_seam_continuity, _dot3, _normalize3, _weld_groups,
    decode_skinned_outline_normal, skin_normal_and_tangent,
)
from scripts.vrm_neck_vertices import inline_vertices
from scripts.skeleton_canonical_56 import VRM1_HUMANOID_55_BONES

VRM1_REQUIRED_15_BONES: tuple[str, ...] = (
    "hips", "spine", "head",
    "leftUpperLeg", "leftLowerLeg", "leftFoot", "rightUpperLeg", "rightLowerLeg", "rightFoot",
    "leftUpperArm", "leftLowerArm", "leftHand", "rightUpperArm", "rightLowerArm", "rightHand",
)
VRM1_ALLOWED_55_SET: frozenset[str] = frozenset(VRM1_HUMANOID_55_BONES)
GLTF_PACK_FORBIDDEN_EXTS: frozenset[str] = frozenset({"EXT_meshopt_compression", "KHR_mesh_quantization", "KHR_texture_basisu"})
MTOON_OUTLINE_MODES: frozenset[str] = frozenset({"worldCoordinates", "screenCoordinates", "none"})
SPRING_MAX_CHAINS_LOD0, SPRING_MAX_JOINTS_LOD0 = 16, 64
WEB_UNIFORM_BONE_CAP, WEB_BONE_TEX_CAP = 64, 128
NECK_SEAM_MAX_POS_M, NECK_SEAM_MIN_DOT, NECK_SEAM_MAX_WEIGHT = 1e-5, 0.99995, 1e-5
NECK_SEAM_ALLOWED_COUNTS: frozenset[int] = frozenset({24, 32})
SYNTHETIC_TWIST_90: tuple[tuple[float, float, float], ...] = ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
_END_LEAK_RE = re.compile(r"_end$", re.IGNORECASE)


def _as_buffers(bin_chunk: bytes | bytearray | memoryview | Sequence[bytes] | None) -> list[bytes]:
    if bin_chunk is None:
        return []
    return [bytes(bin_chunk)] if isinstance(bin_chunk, (bytes, bytearray, memoryview)) else [bytes(b) for b in bin_chunk]


def _read_acc(doc: Mapping[str, Any], buffers: Sequence[bytes], idx: int) -> list[tuple[float, ...]]:
    from scripts.rig_pipeline import read_accessor
    return read_accessor(doc, list(buffers), idx)


def _is_color3(val: Any) -> bool:
    return isinstance(val, (list, tuple)) and len(val) == 3 and all(isinstance(c, (int, float)) and math.isfinite(c) and 0.0 <= float(c) <= 1.0 for c in val)


def _node_has_non_identity_rotation(node: Mapping[str, Any], eps: float = 1e-4) -> bool:
    if "matrix" in node:
        m = [float(x) for x in node["matrix"]]
        return len(m) != 16 or any(abs(a - b) > eps for a, b in zip((m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10]), (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)))
    rot = node.get("rotation")
    if rot is None:
        return False
    if not isinstance(rot, (list, tuple)) or len(rot) != 4:
        return True
    rf = tuple(float(x) for x in rot)
    return any(abs(a - b) > eps for a, b in zip(rf, (0.0, 0.0, 0.0, 1.0))) and any(abs(a - b) > eps for a, b in zip(rf, (0.0, 0.0, 0.0, -1.0)))


def _collect_forbidden_vrm_exts(doc: Mapping[str, Any]) -> list[str]:
    found: set[str] = set()
    for key in ("extensionsUsed", "extensionsRequired"):
        found.update(set(doc.get(key, [])) & GLTF_PACK_FORBIDDEN_EXTS)
    for item in list(doc.get("bufferViews", [])) + list(doc.get("textures", [])):
        found.update(set(item.get("extensions", {}).keys()) & GLTF_PACK_FORBIDDEN_EXTS)
    for mesh in doc.get("meshes", []):
        for prim in mesh.get("primitives", []):
            found.update(set(prim.get("extensions", {}).keys()) & GLTF_PACK_FORBIDDEN_EXTS)
    return sorted(found)


def _validate_vrm_core(doc: Mapping[str, Any], nodes: Sequence[Mapping[str, Any]], allow_nc: bool, errors: list[str], warnings: list[str]) -> None:
    vrm = doc.get("extensions", {}).get("VRMC_vrm")
    if not isinstance(vrm, dict):
        errors.append("VRMC_vrm: missing or malformed VRMC_vrm extension object")
        return
    if vrm.get("specVersion") != "1.0":
        errors.append(f"VRMC_vrm: specVersion {vrm.get('specVersion')!r} != '1.0'")
    hbones = vrm.get("humanoid", {}).get("humanBones") if isinstance(vrm.get("humanoid"), dict) else None
    if not isinstance(hbones, dict):
        errors.append("VRMC_vrm: missing humanoid.humanBones map")
    else:
        missing = [b for b in VRM1_REQUIRED_15_BONES if b not in hbones]
        if missing:
            errors.append(f"VRMC_vrm: missing required humanoid bone(s): {', '.join(missing)}")
        unknown = sorted(set(hbones.keys()) - VRM1_ALLOWED_55_SET)
        if unknown:
            errors.append(f"VRMC_vrm: unknown humanoid bone(s): {', '.join(unknown[:6])}")
        seen: dict[int, str] = {}
        for bname, bdef in hbones.items():
            ni = bdef.get("node") if isinstance(bdef, dict) else None
            if not isinstance(ni, int) or isinstance(ni, bool) or not (0 <= ni < len(nodes)):
                errors.append(f"VRMC_vrm: humanoid bone {bname!r} has invalid node index {ni!r}")
                continue
            if ni in seen:
                errors.append(f"VRMC_vrm: humanoid bones {seen[ni]!r} and {bname!r} share node[{ni}]")
            seen[ni] = bname
            if _node_has_non_identity_rotation(nodes[ni]):
                errors.append(f"VRMC_vrm: humanoid bone {bname!r} (node[{ni}]) has non-identity rest pose rotation")

    expr, look_at, meta = vrm.get("expressions"), vrm.get("lookAt"), vrm.get("meta")
    if expr is None:
        warnings.append("VRMC_vrm: missing expressions block")
    elif not isinstance(expr, dict) or any(g in expr and not isinstance(expr[g], dict) for g in ("preset", "custom")):
        errors.append("VRMC_vrm: malformed expressions block")
    if look_at is None:
        warnings.append("VRMC_vrm: missing lookAt block")
    elif not isinstance(look_at, dict) or ("type" in look_at and look_at["type"] not in {"bone", "expression"}):
        errors.append(f"VRMC_vrm: invalid lookAt block ({look_at!r})")
    if not isinstance(meta, dict):
        errors.append("VRMC_vrm: missing meta object")
        return
    usage = str(meta.get("commercialUsage", ""))
    if not allow_nc and usage != "corporation":
        errors.append(f"VRMC_vrm: meta.commercialUsage {usage!r} is not cleared for commercial games (expected 'corporation')")
    if meta.get("allowRedistribution") is False or str(meta.get("redistribution", "")).lower() == "disallowed":
        errors.append("VRMC_vrm: meta disallows redistribution")
    if str(meta.get("modification", "")).lower() in {"prohibited", "disallowed"}:
        errors.append(f"VRMC_vrm: meta.modification {meta.get('modification')!r} disallows modification")


def _validate_mtoon_materials(doc: Mapping[str, Any], buffers: Sequence[bytes], errors: list[str]) -> None:
    textures, outlined_mats = doc.get("textures", []), set()
    for m_i, mat in enumerate(doc.get("materials", [])):
        mtoon = mat.get("extensions", {}).get("VRMC_materials_mtoon")
        if mtoon is None:
            continue
        if not isinstance(mtoon, dict):
            errors.append(f"material[{m_i}]: malformed VRMC_materials_mtoon")
            continue
        if mtoon.get("specVersion") != "1.0":
            errors.append(f"material[{m_i}]: VRMC_materials_mtoon specVersion {mtoon.get('specVersion')!r} != '1.0'")
        if not _is_color3(mtoon.get("shadeColorFactor")):
            errors.append(f"material[{m_i}]: VRMC_materials_mtoon invalid or missing shadeColorFactor")
        mode = mtoon.get("outlineWidthMode", "none")
        if mode not in MTOON_OUTLINE_MODES:
            errors.append(f"material[{m_i}]: VRMC_materials_mtoon invalid outlineWidthMode {mode!r}")
        elif mode != "none":
            outlined_mats.add(m_i)
            if not _is_color3(mtoon.get("outlineColorFactor")):
                errors.append(f"material[{m_i}]: VRMC_materials_mtoon invalid or missing outlineColorFactor")
            owt = mtoon.get("outlineWidthMultiplyTexture")
            if not isinstance(owt, dict) or type(owt.get("index")) is not int or not 0 <= owt["index"] < len(textures):
                errors.append(f"material[{m_i}]: VRMC_materials_mtoon missing/invalid outlineWidthMultiplyTexture with outlines enabled")
    for mesh_i, mesh in enumerate(doc.get("meshes", [])):
        for prim_i, prim in enumerate(mesh.get("primitives", [])):
            if prim.get("material") not in outlined_mats:
                continue
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs or "NORMAL" not in attrs:
                errors.append(f"mesh[{mesh_i}].prim[{prim_i}]: MToon outline primitive missing POSITION or NORMAL")
                continue
            try:
                pos, nrm = _read_acc(doc, buffers, int(attrs["POSITION"])), _read_acc(doc, buffers, int(attrs["NORMAL"]))
            except ValueError as exc:
                errors.append(f"mesh[{mesh_i}].prim[{prim_i}]: {exc}")
                continue
            min_dot, _ = _check_seam_continuity(pos, nrm, eps=1e-6)
            if min_dot < VRM_SEAM_MIN_DOT:
                errors.append(f"mesh[{mesh_i}].prim[{prim_i}]: VRM MToon seam NORMAL continuity {min_dot:.6f} < {VRM_SEAM_MIN_DOT}")


def _validate_spring_bones(doc: Mapping[str, Any], nodes: Sequence[Mapping[str, Any]], errors: list[str]) -> None:
    sb = doc.get("extensions", {}).get("VRMC_springBone")
    if sb is None:
        return
    if not isinstance(sb, dict) or sb.get("specVersion") != "1.0":
        errors.append("VRMC_springBone: malformed extension or specVersion != '1.0'")
        return
    colliders, cgroups, springs = sb.get("colliders", []), sb.get("colliderGroups", []), sb.get("springs", [])
    if not (isinstance(colliders, list) and isinstance(cgroups, list) and isinstance(springs, list)):
        errors.append("VRMC_springBone: colliders, colliderGroups, and springs must be arrays")
        return
    for c_i, col in enumerate(colliders):
        ni, shape = (col.get("node"), col.get("shape")) if isinstance(col, dict) else (None, None)
        if type(ni) is not int or not (0 <= ni < len(nodes)) or not isinstance(shape, dict) or not ({"sphere", "capsule"} & set(shape.keys())):
            errors.append(f"VRMC_springBone: collider[{c_i}] invalid node or missing sphere/capsule shape")
    for g_i, grp in enumerate(cgroups):
        c_idxs = grp.get("colliders", []) if isinstance(grp, dict) else None
        if not isinstance(c_idxs, list) or any(type(ci) is not int or not (0 <= ci < len(colliders)) for ci in c_idxs):
            errors.append(f"VRMC_springBone: colliderGroup[{g_i}] references invalid collider index")
    if len(springs) > SPRING_MAX_CHAINS_LOD0:
        errors.append(f"VRMC_springBone: spring chain count {len(springs)} exceeds LOD0 cap {SPRING_MAX_CHAINS_LOD0}")
    total_joints, end_leaks, missing_tips = 0, [], []
    for s_i, sp in enumerate(springs):
        joints = sp.get("joints", []) if isinstance(sp, dict) else None
        if not isinstance(joints, list) or not joints:
            errors.append(f"VRMC_springBone: spring[{s_i}] has empty joints array")
            continue
        sp_cgs = sp.get("colliderGroups", [])
        if not isinstance(sp_cgs, list) or any(type(gi) is not int or not (0 <= gi < len(cgroups)) for gi in sp_cgs):
            errors.append(f"VRMC_springBone: spring[{s_i}] references invalid colliderGroup index")
        total_joints += len(joints)
        leaf_name = ""
        for j_e in joints:
            jn = j_e.get("node") if isinstance(j_e, dict) else None
            if type(jn) is not int or not (0 <= jn < len(nodes)):
                errors.append(f"VRMC_springBone: spring[{s_i}] joint node {jn!r} out of range")
                continue
            jname = str(nodes[jn].get("name", ""))
            if _END_LEAK_RE.search(jname):
                end_leaks.append(jname)
            leaf_name = jname
        if not leaf_name.endswith("_Tip"):
            missing_tips.append(f"spring[{s_i}]({leaf_name})")
    if total_joints > SPRING_MAX_JOINTS_LOD0:
        errors.append(f"VRMC_springBone: dynamic joint count {total_joints} exceeds LOD0 cap {SPRING_MAX_JOINTS_LOD0}")
    if end_leaks:
        errors.append(f"VRMC_springBone: rejected *_end leaf leak(s): {', '.join(end_leaks[:6])}")
    if missing_tips:
        errors.append(f"VRMC_springBone: spring chain(s) missing explicit *_Tip leaf node: {', '.join(missing_tips[:6])}")


def validate_outline_normals(
    gltf_json: Mapping[str, Any], bin_chunk: bytes | bytearray | memoryview | Sequence[bytes] | None, *, require_outline_normals: bool = False,
) -> tuple[list[str], list[str]]:
    errors, buffers, accs = [], _as_buffers(bin_chunk), gltf_json.get("accessors", [])

    def check_c0(ex: Any, scope: str) -> None:
        if isinstance(ex, Mapping) and str(ex.get("outline_channel", "")).upper() == FORBIDDEN_OUTLINE_CHANNEL:
            errors.append(f"{scope}: outline_channel='COLOR_0' is forbidden; bake octahedral outlines into TEXCOORD_2 FLOAT32")

    check_c0(gltf_json.get("extras"), "root")
    for m_i, mesh in enumerate(gltf_json.get("meshes", [])):
        check_c0(mesh.get("extras"), f"mesh[{m_i}]")
        for p_i, prim in enumerate(mesh.get("primitives", [])):
            scope, attrs = f"mesh[{m_i}].prim[{p_i}]", prim.get("attributes", {})
            check_c0(prim.get("extras"), scope)
            if "TEXCOORD_2" not in attrs:
                if require_outline_normals:
                    errors.append(f"{scope}: missing TEXCOORD_2 octahedral outline normal stream")
                continue
            tc2_i = int(attrs["TEXCOORD_2"])
            if not (0 <= tc2_i < len(accs)) or accs[tc2_i].get("type") != "VEC2" or accs[tc2_i].get("componentType") != 5126:
                errors.append(f"{scope}: TEXCOORD_2 must be VEC2 FLOAT32 (componentType 5126)")
                continue
            tan_i = int(attrs["TANGENT"]) if "TANGENT" in attrs else -1
            if not all(k in attrs for k in ("POSITION", "NORMAL", "TANGENT")) or not (0 <= tan_i < len(accs)) or accs[tan_i].get("type") != "VEC4":
                errors.append(f"{scope}: TEXCOORD_2 outline validation requires POSITION, NORMAL, and TANGENT (VEC4)")
                continue
            try:
                pos, nrm = _read_acc(gltf_json, buffers, int(attrs["POSITION"])), _read_acc(gltf_json, buffers, int(attrs["NORMAL"]))
                tan, tc2 = _read_acc(gltf_json, buffers, tan_i), _read_acc(gltf_json, buffers, tc2_i)
            except ValueError as exc:
                errors.append(f"{scope}: {exc}")
                continue
            if not (len(pos) == len(nrm) == len(tan) == len(tc2)) or any(abs(abs(t[3]) - 1.0) > 1e-3 for t in tan):
                errors.append(f"{scope}: vertex count mismatch or invalid TANGENT.w (must be +-1)")
                continue
            decoded = [decode_skinned_outline_normal(uv2, *skin_normal_and_tangent(n_v, t_v, SYNTHETIC_TWIST_90)) for n_v, t_v, uv2 in zip(nrm, tan, tc2)]
            min_dot, worst_pair, mirrored = 1.0, None, False
            for grp in _weld_groups(pos, eps=1e-6):
                for a_k, vi in enumerate(grp):
                    for vj in grp[a_k + 1 :]:
                        d = _dot3(decoded[vi], decoded[vj])
                        if d < min_dot:
                            min_dot, worst_pair, mirrored = d, (vi, vj), tan[vi][3] * tan[vj][3] < 0.0
            if min_dot < SKINNED_SEAM_MIN_DOT:
                errors.append(f"{scope}: TEXCOORD_2 octahedral outline seam crack (dot={min_dot:.6f} < {SKINNED_SEAM_MIN_DOT}, pair={worst_pair}, mirrored_tw={mirrored})")
    return errors, []


def _extract_neck_ring(spec: Any, doc: Mapping[str, Any], buffers: Sequence[bytes], default_mesh: int) -> list[dict[str, Any]]:
    if isinstance(spec, Mapping) and "vertices" in spec:
        return inline_vertices(spec["vertices"])
    if isinstance(spec, list) and spec and isinstance(spec[0], Mapping):
        return inline_vertices(spec)
    if isinstance(spec, list):
        mesh_i, prim_i, idxs = default_mesh, 0, [int(x) for x in spec]
    elif isinstance(spec, Mapping):
        mesh_i, prim_i = int(spec.get("mesh", default_mesh)), int(spec.get("primitive", 0))
        raw_i = spec.get("indices", spec.get("vertex_indices", []))
        idxs = [int(x) for x in raw_i] if isinstance(raw_i, list) else []
    else:
        raise ValueError("neck_seam ring spec must be a vertex list, index list, or {mesh, primitive, indices} object")
    meshes, nodes, skins = doc.get("meshes", []), doc.get("nodes", []), doc.get("skins", [])
    if not (0 <= mesh_i < len(meshes)) or not (0 <= prim_i < len(meshes[mesh_i].get("primitives", []))):
        raise ValueError(f"neck_seam mesh[{mesh_i}].prim[{prim_i}] out of range")
    attrs = meshes[mesh_i]["primitives"][prim_i].get("attributes", {})
    pos, nrm = _read_acc(doc, buffers, int(attrs["POSITION"])), _read_acc(doc, buffers, int(attrs["NORMAL"]))
    j0 = _read_acc(doc, buffers, int(attrs["JOINTS_0"])) if "JOINTS_0" in attrs else None
    w0 = _read_acc(doc, buffers, int(attrs["WEIGHTS_0"])) if "WEIGHTS_0" in attrs else None
    joint_names = next(
        ([str(nodes[j].get("name", f"joint_{k}")) if 0 <= j < len(nodes) else f"joint_{k}" for k, j in enumerate(skins[int(n["skin"])].get("joints", []))]
         for n in nodes if n.get("mesh") == mesh_i and "skin" in n and 0 <= int(n["skin"]) < len(skins)),
        [],
    )
    ring: list[dict[str, Any]] = []
    for vi in idxs:
        if not (0 <= vi < len(pos)) or not (0 <= vi < len(nrm)):
            raise ValueError(f"neck_seam vertex index {vi} out of range")
        wmap: dict[str, float] = {}
        if j0 is not None and w0 is not None:
            for jv, wv in zip(j0[vi], w0[vi]):
                if wv > 0.0:
                    ji = int(round(jv))
                    bn = joint_names[ji] if 0 <= ji < len(joint_names) else f"joint_{ji}"
                    wmap[bn] = wmap.get(bn, 0.0) + float(wv)
        ring.append({"xyz_m": pos[vi], "normal_xyz": nrm[vi], "weights": wmap})
    return ring


def validate_neck_seam_in_gltf(gltf_json: Mapping[str, Any], bin_chunk: bytes | bytearray | memoryview | Sequence[bytes] | None) -> tuple[list[str], list[str]]:
    extras = gltf_json.get("extras")
    if not isinstance(extras, Mapping):
        return [], []
    h_spec, b_spec = extras.get("neck_seam_head_ring"), extras.get("neck_seam_body_ring")
    if h_spec is None and b_spec is None:
        return [], []
    if h_spec is None or b_spec is None:
        return ["neck_seam: both extras.neck_seam_head_ring and extras.neck_seam_body_ring must be present"], []
    errors, buffers = [], _as_buffers(bin_chunk)
    try:
        head_ring = _extract_neck_ring(h_spec, gltf_json, buffers, 0)
        body_ring = _extract_neck_ring(b_spec, gltf_json, buffers, 1 if len(gltf_json.get("meshes", [])) > 1 else 0)
    except (KeyError, ValueError, IndexError, TypeError, OverflowError) as exc:
        return [f"neck_seam: {exc}"], []
    arch = str(extras.get("neck_seam_archetype", "")).strip()
    expected = {24} if arch == "stylized_anime_vrm" else ({32} if arch == "realistic_mhr" else NECK_SEAM_ALLOWED_COUNTS)
    if len(head_ring) not in expected or len(body_ring) not in expected or len(head_ring) != len(body_ring):
        errors.append(f"neck_seam: ring counts head={len(head_ring)}, body={len(body_ring)} invalid (expected equal in {sorted(expected)})")
    max_pos, min_dot, max_w = 0.0, 1.0, 0.0
    for hv, bv in zip(head_ring, body_ring):
        hp, bp = hv["xyz_m"], bv["xyz_m"]
        max_pos = max(max_pos, math.sqrt((hp[0] - bp[0]) ** 2 + (hp[1] - bp[1]) ** 2 + (hp[2] - bp[2]) ** 2))
        min_dot = min(min_dot, _dot3(_normalize3(hv["normal_xyz"]), _normalize3(bv["normal_xyz"])))
        hw, bw = hv.get("weights", {}), bv.get("weights", {})
        for bn in set(hw.keys()) | set(bw.keys()):
            max_w = max(max_w, abs(float(hw.get(bn, 0.0)) - float(bw.get(bn, 0.0))))
    if max_pos > NECK_SEAM_MAX_POS_M:
        errors.append(f"neck_seam: position delta {max_pos:.2e} m exceeds {NECK_SEAM_MAX_POS_M:.2e} m")
    if min_dot < NECK_SEAM_MIN_DOT:
        errors.append(f"neck_seam: normal dot {min_dot:.6f} below {NECK_SEAM_MIN_DOT}")
    if max_w > NECK_SEAM_MAX_WEIGHT:
        errors.append(f"neck_seam: weight L_inf delta {max_w:.2e} exceeds {NECK_SEAM_MAX_WEIGHT:.2e}")
    if "neck_seam_uv_dilation_px" in extras and int(extras["neck_seam_uv_dilation_px"]) < 16:
        errors.append(f"neck_seam: UV dilation {extras['neck_seam_uv_dilation_px']} px < 16 px")
    if extras.get("neck_seam_shared_skin_lut") is False:
        errors.append("neck_seam: shared_skin_lut must be true")
    if "neck_seam_grazing_luminance_delta_pct" in extras and float(extras["neck_seam_grazing_luminance_delta_pct"]) > 1.5:
        errors.append(f"neck_seam: grazing luminance delta {extras['neck_seam_grazing_luminance_delta_pct']}% > 1.5%")
    return errors, []


def validate_vrm1_extensions(
    gltf_json: Mapping[str, Any], bin_chunk: bytes | bytearray | memoryview | Sequence[bytes] | None, *,
    require_vrm1: bool = False, is_vrm_file: bool = False, target_engine: str = "auto",
    max_draw_calls: int = 4, allow_noncommercial_vrm: bool = False, require_outline_normals: bool = False,
) -> tuple[list[str], list[str]]:
    errors, warnings, buffers = [], [], _as_buffers(bin_chunk)
    exts = gltf_json.get("extensions", {}) if isinstance(gltf_json.get("extensions"), Mapping) else {}
    exts_used = set(gltf_json.get("extensionsUsed", [])) | set(gltf_json.get("extensionsRequired", []))
    nodes, meshes = gltf_json.get("nodes", []), gltf_json.get("meshes", [])
    if is_vrm_file or require_vrm1 or ("VRMC_vrm" in exts) or ("VRMC_vrm" in exts_used):
        gen = str(gltf_json.get("asset", {}).get("generator", ""))
        if "gltfpack" in gen.lower():
            errors.append(f"VRM 1.0 hard block: gltfpack generator ({gen!r}) is forbidden on VRM avatars")
        bad_exts = _collect_forbidden_vrm_exts(gltf_json)
        if bad_exts:
            errors.append(f"VRM 1.0 hard block: forbidden compression extension(s) {bad_exts} on VRM avatar")
        if "VRMC_vrm" not in exts:
            errors.append("VRM 1.0 hard block: missing VRMC_vrm extension (stripped or invalid VRM 1.0 avatar)")
        else:
            _validate_vrm_core(gltf_json, nodes, allow_noncommercial_vrm, errors, warnings)
    _validate_mtoon_materials(gltf_json, buffers, errors)
    _validate_spring_bones(gltf_json, nodes, errors)
    for fn_errs, fn_warns in (
        validate_outline_normals(gltf_json, buffers, require_outline_normals=require_outline_normals),
        validate_neck_seam_in_gltf(gltf_json, buffers),
    ):
        errors.extend(fn_errs)
        warnings.extend(fn_warns)
    eng = (target_engine or "auto").strip().lower()
    extras = gltf_json.get("extras") if isinstance(gltf_json.get("extras"), Mapping) else {}
    if eng in {"web", "webgl", "webgl2", "mobile"}:
        bone_tex = extras.get("bone_texture_skinning") is True
        bone_cap = WEB_BONE_TEX_CAP if bone_tex else WEB_UNIFORM_BONE_CAP
        for s_i, skin in enumerate(gltf_json.get("skins", [])):
            bcnt = len(skin.get("joints", []))
            if bcnt > bone_cap:
                errors.append(f"skin[{s_i}]: active bone count {bcnt} exceeds {eng} {'bone-texture' if bone_tex else 'uniform'} budget ({bone_cap})")
    skinned_prims = sum(len(meshes[int(n["mesh"])].get("primitives", [])) for n in nodes if "skin" in n and "mesh" in n and 0 <= int(n["mesh"]) < len(meshes))
    if skinned_prims > max_draw_calls:
        errors.append(f"draw-call budget exceeded: {skinned_prims} unmerged skinned primitives > {max_draw_calls}")
    return errors, warnings


def apply_vrm1_rig_guards(
    report: dict[str, Any], gltf: Mapping[str, Any], bin_blob: bytes | bytearray | memoryview | Sequence[bytes] | None, path: Path, args: Any = None,
) -> dict[str, Any]:
    get_opt = (lambda k, d: args.get(k, d)) if isinstance(args, Mapping) else (lambda k, d: getattr(args, k, d))
    errs, warns = validate_vrm1_extensions(
        gltf, bin_blob, require_vrm1=bool(get_opt("vrm1", False)), is_vrm_file=path.suffix.lower() == ".vrm",
        target_engine=str(get_opt("engine", "auto")), max_draw_calls=int(get_opt("max_draw_calls", 4)),
        require_outline_normals=bool(get_opt("check_outline_normals", False)),
    )
    report["errors"].extend(errs)
    report["warnings"].extend(warns)
    report["valid"] = len(report["errors"]) == 0
    return report
