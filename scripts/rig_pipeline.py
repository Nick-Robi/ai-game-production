#!/usr/bin/env python3

from __future__ import annotations

import argparse
import base64
import json
import math
from pathlib import Path
import re
import struct
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.option1_3d_guards import check_gltf_engine_extensions
from scripts.vrm1_rig_guards import apply_vrm1_rig_guards

GLB_MAGIC = 0x46546C67
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942

COMPONENT_FORMATS: dict[int, tuple[str, int]] = {
    5120: ("b", 1),
    5121: ("B", 1),
    5122: ("h", 2),
    5123: ("H", 2),
    5125: ("I", 4),
    5126: ("f", 4),
}

TYPE_COUNTS: dict[str, int] = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}

NON_DEFORM_BONE_RE = re.compile(
    r"(?:^(?:CTRL|CTL|MCH|ORG|TGT|WGT|IK|FK|Pole)[-_.])"
    r"|(?:[-_.](?:CTRL|CTL|MCH|ORG|TGT|WGT|IK|FK|Pole)(?:[-_.]|$))"
    r"|(?:_end$)",
    re.IGNORECASE,
)

ARKIT_52_BLENDSHAPES: tuple[str, ...] = (
    "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight",
    "cheekPuff", "cheekSquintLeft", "cheekSquintRight",
    "eyeBlinkLeft", "eyeBlinkRight", "eyeLookDownLeft", "eyeLookDownRight",
    "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight",
    "eyeLookUpLeft", "eyeLookUpRight", "eyeSquintLeft", "eyeSquintRight",
    "eyeWideLeft", "eyeWideRight",
    "jawForward", "jawLeft", "jawOpen", "jawRight",
    "mouthClose", "mouthDimpleLeft", "mouthDimpleRight", "mouthFrownLeft", "mouthFrownRight",
    "mouthFunnel", "mouthLeft", "mouthLowerDownLeft", "mouthLowerDownRight",
    "mouthPressLeft", "mouthPressRight", "mouthPucker", "mouthRight",
    "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper",
    "mouthSmileLeft", "mouthSmileRight", "mouthStretchLeft", "mouthStretchRight",
    "mouthUpperUpLeft", "mouthUpperUpRight",
    "noseSneerLeft", "noseSneerRight",
    "tongueOut",
)

IDENTITY_MATRIX: tuple[float, ...] = (
    1.0, 0.0, 0.0, 0.0,
    0.0, 1.0, 0.0, 0.0,
    0.0, 0.0, 1.0, 0.0,
    0.0, 0.0, 0.0, 1.0,
)


def load_gltf_container(path: Path) -> tuple[dict[str, Any], list[bytes]]:
    raw = path.read_bytes()
    ext = path.suffix.lower()
    bin_chunk: bytes | None = None

    if ext in {".glb", ".vrm"} or (len(raw) >= 12 and struct.unpack_from("<I", raw, 0)[0] == GLB_MAGIC):
        if len(raw) < 20:
            raise ValueError(f"{path.name}: truncated GLB header (< 20 bytes)")
        magic, version, total_len = struct.unpack_from("<III", raw, 0)
        if magic != GLB_MAGIC:
            raise ValueError(f"{path.name}: invalid GLB magic 0x{magic:08x}")
        if version != 2:
            raise ValueError(f"{path.name}: unsupported GLB version {version} (expected 2)")
        if total_len > len(raw):
            raise ValueError(f"{path.name}: GLB header length {total_len} exceeds file size {len(raw)}")

        offset = 12
        json_bytes: bytes | None = None
        while offset + 8 <= total_len:
            chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
            offset += 8
            if offset + chunk_len > total_len:
                raise ValueError(f"{path.name}: chunk overruns GLB container")
            payload = raw[offset : offset + chunk_len]
            offset += chunk_len
            if chunk_type == CHUNK_JSON and json_bytes is None:
                json_bytes = payload
            elif chunk_type == CHUNK_BIN and bin_chunk is None:
                bin_chunk = payload
        if json_bytes is None:
            raise ValueError(f"{path.name}: GLB missing JSON chunk")
        doc = json.loads(json_bytes.decode("utf-8"))
    else:
        doc = json.loads(raw.decode("utf-8"))

    if not isinstance(doc, dict) or doc.get("asset", {}).get("version") != "2.0":
        raise ValueError(f"{path.name}: missing or unsupported glTF asset.version (expected '2.0')")

    buffers: list[bytes] = []
    exts_used = set(doc.get("extensionsUsed", [])) | set(doc.get("extensionsRequired", []))
    has_ext_buffer_codec = bool(exts_used & {"EXT_meshopt_compression", "KHR_draco_mesh_compression"})
    for idx, buf_def in enumerate(doc.get("buffers", [])):
        uri = buf_def.get("uri")
        if uri is None:
            if idx == 0 and bin_chunk is not None:
                buffers.append(bin_chunk)
            elif has_ext_buffer_codec or "EXT_meshopt_compression" in buf_def.get("extensions", {}):
                buffers.append(b"\x00" * int(buf_def.get("byteLength", 0)))
            else:
                raise ValueError(f"{path.name}: buffer[{idx}] has no URI and no GLB BIN chunk")
        elif uri.startswith("data:"):
            _, encoded = uri.split(",", 1)
            buffers.append(base64.b64decode(encoded))
        else:
            buf_path = (path.parent / uri).resolve()
            if not buf_path.is_file():
                raise ValueError(f"{path.name}: missing external buffer '{uri}'")
            buffers.append(buf_path.read_bytes())

    return doc, buffers


def _dequantize(value: int | float, component_type: int, normalized: bool) -> float:
    if not normalized or component_type == 5126:
        return float(value)
    if component_type == 5121:
        return value / 255.0
    if component_type == 5123:
        return value / 65535.0
    if component_type == 5120:
        return max(value / 127.0, -1.0)
    if component_type == 5122:
        return max(value / 32767.0, -1.0)
    return float(value)


def read_accessor(doc: dict[str, Any], buffers: list[bytes], accessor_idx: int) -> list[tuple[float, ...]]:
    accessors = doc.get("accessors", [])
    if not (0 <= accessor_idx < len(accessors)):
        raise ValueError(f"accessor[{accessor_idx}] out of range")
    acc = accessors[accessor_idx]

    comp_type = acc["componentType"]
    acc_type = acc["type"]
    count = int(acc["count"])
    normalized = bool(acc.get("normalized", False))
    if comp_type not in COMPONENT_FORMATS or acc_type not in TYPE_COUNTS:
        raise ValueError(f"accessor[{accessor_idx}] unsupported format ({comp_type}, {acc_type})")

    fmt_char, comp_bytes = COMPONENT_FORMATS[comp_type]
    num_comps = TYPE_COUNTS[acc_type]
    elem_bytes = comp_bytes * num_comps
    unpack_fmt = f"<{num_comps}{fmt_char}"

    if "bufferView" not in acc:
        rows: list[tuple[float, ...]] = [tuple(0.0 for _ in range(num_comps)) for _ in range(count)]
    else:
        bvs = doc.get("bufferViews", [])
        bv_idx = int(acc["bufferView"])
        if not (0 <= bv_idx < len(bvs)):
            raise ValueError(f"accessor[{accessor_idx}] bufferView[{bv_idx}] out of range")
        bv = bvs[bv_idx]
        if "EXT_meshopt_compression" in bv.get("extensions", {}):
            raise ValueError(f"accessor[{accessor_idx}] uses EXT_meshopt_compression compressed bufferView")
        buf_idx = int(bv.get("buffer", -1))
        if not (0 <= buf_idx < len(buffers)):
            raise ValueError(f"accessor[{accessor_idx}] buffer[{buf_idx}] out of range")
        buf = buffers[buf_idx]
        bv_offset = int(bv.get("byteOffset", 0))
        acc_offset = int(acc.get("byteOffset", 0))
        stride = int(bv.get("byteStride", elem_bytes))
        start = bv_offset + acc_offset
        end_needed = start + (count - 1) * stride + elem_bytes if count > 0 else start
        if end_needed > len(buf):
            raise ValueError(f"accessor[{accessor_idx}] overruns buffer bounds ({end_needed} > {len(buf)})")

        rows = []
        for i in range(count):
            raw_tuple = struct.unpack_from(unpack_fmt, buf, start + i * stride)
            rows.append(tuple(_dequantize(v, comp_type, normalized) for v in raw_tuple))

    if "sparse" in acc:
        sparse = acc["sparse"]
        sp_count = int(sparse["count"])
        idx_info = sparse["indices"]
        val_info = sparse["values"]
        idx_comp = int(idx_info["componentType"])
        if idx_comp not in COMPONENT_FORMATS:
            raise ValueError(f"accessor[{accessor_idx}].sparse unsupported index type {idx_comp}")
        idx_fmt, idx_bytes = COMPONENT_FORMATS[idx_comp]

        bvs = doc.get("bufferViews", [])
        idx_bv_i = int(idx_info.get("bufferView", -1))
        val_bv_i = int(val_info.get("bufferView", -1))
        if not (0 <= idx_bv_i < len(bvs)) or not (0 <= val_bv_i < len(bvs)):
            raise ValueError(f"accessor[{accessor_idx}].sparse bufferView out of range")
        idx_bv = bvs[idx_bv_i]
        val_bv = bvs[val_bv_i]
        if "EXT_meshopt_compression" in idx_bv.get("extensions", {}) or "EXT_meshopt_compression" in val_bv.get("extensions", {}):
            raise ValueError(f"accessor[{accessor_idx}].sparse uses EXT_meshopt_compression bufferView")

        idx_buf_i = int(idx_bv.get("buffer", -1))
        val_buf_i = int(val_bv.get("buffer", -1))
        if not (0 <= idx_buf_i < len(buffers)) or not (0 <= val_buf_i < len(buffers)):
            raise ValueError(f"accessor[{accessor_idx}].sparse buffer out of range")
        idx_buf = buffers[idx_buf_i]
        val_buf = buffers[val_buf_i]
        idx_start = int(idx_bv.get("byteOffset", 0)) + int(idx_info.get("byteOffset", 0))
        val_start = int(val_bv.get("byteOffset", 0)) + int(val_info.get("byteOffset", 0))
        val_stride = int(val_bv.get("byteStride", elem_bytes))

        if idx_start + sp_count * idx_bytes > len(idx_buf):
            raise ValueError(f"accessor[{accessor_idx}].sparse.indices overruns buffer")
        val_end = val_start + (sp_count - 1) * val_stride + elem_bytes if sp_count > 0 else val_start
        if val_end > len(val_buf):
            raise ValueError(f"accessor[{accessor_idx}].sparse.values overruns buffer")

        idx_unpack = f"<{idx_fmt}"
        for s_i in range(sp_count):
            target_row = int(struct.unpack_from(idx_unpack, idx_buf, idx_start + s_i * idx_bytes)[0])
            if not (0 <= target_row < count):
                raise ValueError(f"accessor[{accessor_idx}].sparse index {target_row} out of bounds ({count})")
            raw_tuple = struct.unpack_from(unpack_fmt, val_buf, val_start + s_i * val_stride)
            rows[target_row] = tuple(_dequantize(v, comp_type, normalized) for v in raw_tuple)

    return rows


def _mat4_det_3x3_upper(m: tuple[float, ...]) -> float:
    # WHY(spec): glTF MAT4 is column-major: col0=(m0,m1,m2), col1=(m4,m5,m6), col2=(m8,m9,m10).
    a00, a10, a20 = m[0], m[1], m[2]
    a01, a11, a21 = m[4], m[5], m[6]
    a02, a12, a22 = m[8], m[9], m[10]
    return (
        a00 * (a11 * a22 - a21 * a12)
        - a01 * (a10 * a22 - a20 * a12)
        + a02 * (a10 * a21 - a20 * a11)
    )


def _node_has_non_identity_trs(node: dict[str, Any], eps: float = 1e-4) -> bool:
    if "matrix" in node:
        mat = node["matrix"]
        return any(abs(float(a) - b) > eps for a, b in zip(mat, IDENTITY_MATRIX))
    t = node.get("translation", [0.0, 0.0, 0.0])
    r = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    s = node.get("scale", [1.0, 1.0, 1.0])
    if any(abs(float(x)) > eps for x in t):
        return True
    if any(abs(float(a) - b) > eps for a, b in zip(r, (0.0, 0.0, 0.0, 1.0))) and any(
        abs(float(a) - b) > eps for a, b in zip(r, (0.0, 0.0, 0.0, -1.0))
    ):
        return True
    if any(abs(float(x) - 1.0) > eps for x in s):
        return True
    return False


def _accessor_uses_meshopt(doc: dict[str, Any], accessor_idx: int) -> bool:
    accessors = doc.get("accessors", [])
    if not (0 <= accessor_idx < len(accessors)):
        return False
    acc = accessors[accessor_idx]
    bvs = doc.get("bufferViews", [])

    def bv_has_meshopt(bv_idx: int | None) -> bool:
        if bv_idx is None or not (0 <= bv_idx < len(bvs)):
            return False
        return "EXT_meshopt_compression" in bvs[bv_idx].get("extensions", {})

    if bv_has_meshopt(acc.get("bufferView")):
        return True
    sparse = acc.get("sparse")
    if isinstance(sparse, dict):
        if bv_has_meshopt((sparse.get("indices") or {}).get("bufferView")):
            return True
        if bv_has_meshopt((sparse.get("values") or {}).get("bufferView")):
            return True
    return False


def inspect_rig(
    path: Path,
    *,
    max_influences: int = 4,
    max_bones: int = 256,
    deform_only: bool = True,
    require_skin: bool = False,
    check_arkit52: bool = False,
    engine: str = "any",
    weight_tolerance: float = 2e-3,
    allow_unverified_meshopt: bool = False,
    allow_split_actions: bool = False,
    vrm1: bool = False, check_outline_normals: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    unverified_checks: list[str] = []

    try:
        doc, buffers = load_gltf_container(path)
    except Exception as exc:
        return {"path": str(path), "valid": False, "errors": [str(exc)], "warnings": [], "summary": {}}

    exts_req = set(doc.get("extensionsRequired", []))
    exts_used = set(doc.get("extensionsUsed", [])) | exts_req
    ext_errs, ext_warns = check_gltf_engine_extensions(exts_used, exts_req, engine, path.name)
    errors.extend(ext_errs)
    warnings.extend(ext_warns)

    nodes = doc.get("nodes", [])
    meshes = doc.get("meshes", [])
    skins = doc.get("skins", [])
    animations = doc.get("animations", [])

    parent_map: dict[int, int] = {}
    for p_idx, node in enumerate(nodes):
        for c_idx in node.get("children", []):
            if c_idx in parent_map:
                errors.append(f"node[{c_idx}]: multiple parents detected (invalid DAG)")
            parent_map[c_idx] = p_idx

    if require_skin and not skins:
        errors.append(f"{path.name}: expected at least 1 skin, found 0")

    skin_summaries: list[dict[str, Any]] = []
    for s_idx, skin in enumerate(skins):
        joints: list[int] = list(skin.get("joints", []))
        joint_set = set(joints)
        bone_count = len(joints)
        if bone_count == 0:
            errors.append(f"skin[{s_idx}]: empty joints array")
            continue
        if bone_count > max_bones:
            errors.append(f"skin[{s_idx}]: bone count {bone_count} exceeds max_bones budget ({max_bones})")

        root_joints = [j for j in joints if parent_map.get(j) not in joint_set]
        if len(root_joints) > 1:
            root_names = [nodes[j].get("name", f"node_{j}") for j in root_joints if 0 <= j < len(nodes)]
            errors.append(f"skin[{s_idx}]: multi-root deform skeleton ({len(root_joints)} roots: {root_names[:5]})")

        leaked_helpers: list[str] = []
        sheared_bones: list[str] = []
        for j in joints:
            if not (0 <= j < len(nodes)):
                errors.append(f"skin[{s_idx}]: joint node index {j} out of range")
                continue
            bnode = nodes[j]
            bname = bnode.get("name", f"node_{j}")
            if deform_only and NON_DEFORM_BONE_RE.search(bname):
                leaked_helpers.append(bname)
            s = bnode.get("scale", [1.0, 1.0, 1.0])
            if max(abs(float(s[0]) - float(s[1])), abs(float(s[1]) - float(s[2]))) > 1e-4:
                if any(c in joint_set for c in bnode.get("children", [])):
                    sheared_bones.append(bname)

        if leaked_helpers:
            errors.append(
                f"skin[{s_idx}]: non-deform helper/leaf bones leaked into export ({leaked_helpers[:6]})"
            )
        if sheared_bones:
            errors.append(
                f"skin[{s_idx}]: non-uniform scale on parent deform bones induces child shear ({sheared_bones[:6]})"
            )

        if "inverseBindMatrices" in skin:
            ibm_idx = int(skin["inverseBindMatrices"])
            if _accessor_uses_meshopt(doc, ibm_idx):
                unverified_checks.append(f"skin[{s_idx}].inverseBindMatrices (EXT_meshopt_compression)")
            else:
                try:
                    ibms = read_accessor(doc, buffers, ibm_idx)
                    if len(ibms) != bone_count:
                        errors.append(
                            f"skin[{s_idx}]: inverseBindMatrices count ({len(ibms)}) != joints count ({bone_count})"
                        )
                    for b_i, mat in enumerate(ibms):
                        if any(not math.isfinite(v) for v in mat):
                            errors.append(f"skin[{s_idx}]: NaN/Inf in inverseBindMatrix[{b_i}]")
                            break
                        if abs(_mat4_det_3x3_upper(mat)) < 1e-8:
                            errors.append(f"skin[{s_idx}]: singular/collapsed inverseBindMatrix[{b_i}]")
                            break
                except ValueError as exc:
                    errors.append(f"skin[{s_idx}]: {exc}")

        skin_summaries.append(
            {
                "name": skin.get("name", f"skin_{s_idx}"),
                "bones": bone_count,
                "roots": [nodes[j].get("name", f"node_{j}") for j in root_joints if 0 <= j < len(nodes)],
            }
        )

    total_vertices = 0
    morph_names_found: set[str] = set()
    for n_idx, node in enumerate(nodes):
        if "skin" in node and "mesh" in node:
            n_name = node.get("name", f"node_{n_idx}")
            if _node_has_non_identity_trs(node):
                errors.append(
                    f"node[{n_idx}] ('{n_name}'): skinned mesh node has non-identity local TRS "
                    "(violates glTF 2.0 skinning invariance)"
                )
            anc = parent_map.get(n_idx)
            if anc is not None:
                warnings.append(
                    f"node[{n_idx}] ('{n_name}'): skinned mesh is parented under node[{anc}] "
                    "(NODE_SKINNED_MESH_NON_ROOT)"
                )
            while anc is not None:
                if _node_has_non_identity_trs(nodes[anc]):
                    errors.append(
                        f"node[{n_idx}] ('{n_name}'): ancestor node[{anc}] of skinned mesh has non-identity TRS"
                    )
                    break
                anc = parent_map.get(anc)

            s_idx = int(node["skin"])
            m_idx = int(node["mesh"])
            if not (0 <= s_idx < len(skins)) or not (0 <= m_idx < len(meshes)):
                errors.append(f"node[{n_idx}]: invalid skin ({s_idx}) or mesh ({m_idx}) index")
                continue

            joint_limit = len(skins[s_idx].get("joints", []))
            mesh = meshes[m_idx]
            target_names = mesh.get("extras", {}).get("targetNames", [])
            if isinstance(target_names, list):
                morph_names_found.update(str(t) for t in target_names)

            for p_idx, prim in enumerate(mesh.get("primitives", [])):
                attrs = prim.get("attributes", {})
                if "POSITION" in attrs:
                    pos_idx = int(attrs["POSITION"])
                    accessors_list = doc.get("accessors", [])
                    if 0 <= pos_idx < len(accessors_list):
                        total_vertices += int(accessors_list[pos_idx].get("count", 0))
                    else:
                        errors.append(f"mesh[{m_idx}].prim[{p_idx}]: POSITION accessor[{pos_idx}] out of range")
                if "JOINTS_0" not in attrs or "WEIGHTS_0" not in attrs:
                    errors.append(f"mesh[{m_idx}].prim[{p_idx}]: skinned primitive missing JOINTS_0 or WEIGHTS_0")
                    continue
                if max_influences <= 4 and ("JOINTS_1" in attrs or "WEIGHTS_1" in attrs):
                    errors.append(
                        f"mesh[{m_idx}].prim[{p_idx}]: contains 8-bone JOINTS_1/WEIGHTS_1 stream "
                        f"(exceeds --max-influences {max_influences})"
                    )
                skin_attr_indices = [int(attrs["JOINTS_0"]), int(attrs["WEIGHTS_0"])]
                if "JOINTS_1" in attrs:
                    skin_attr_indices.append(int(attrs["JOINTS_1"]))
                if "WEIGHTS_1" in attrs:
                    skin_attr_indices.append(int(attrs["WEIGHTS_1"]))
                if any(_accessor_uses_meshopt(doc, idx) for idx in skin_attr_indices):
                    unverified_checks.append(f"mesh[{m_idx}].prim[{p_idx}].skin_weights (EXT_meshopt_compression)")
                    continue
                try:
                    j0 = read_accessor(doc, buffers, int(attrs["JOINTS_0"]))
                    w0 = read_accessor(doc, buffers, int(attrs["WEIGHTS_0"]))
                    j1 = read_accessor(doc, buffers, int(attrs["JOINTS_1"])) if "JOINTS_1" in attrs else None
                    w1 = read_accessor(doc, buffers, int(attrs["WEIGHTS_1"])) if "WEIGHTS_1" in attrs else None
                except ValueError as exc:
                    errors.append(f"mesh[{m_idx}].prim[{p_idx}]: {exc}")
                    continue

                if len(j0) != len(w0):
                    errors.append(f"mesh[{m_idx}].prim[{p_idx}]: JOINTS_0/WEIGHTS_0 count mismatch")
                    continue

                bad_sum_v: int | None = None
                bad_idx_v: int | None = None
                over_inf_v: int | None = None
                for v_i in range(len(w0)):
                    weights = list(w0[v_i]) + (list(w1[v_i]) if w1 else [])
                    joints_v = list(j0[v_i]) + (list(j1[v_i]) if j1 else [])
                    active = [w for w in weights if w > 1e-6]
                    if len(active) > max_influences and over_inf_v is None:
                        over_inf_v = v_i
                    w_sum = sum(weights)
                    if (any(w < -1e-5 or not math.isfinite(w) for w in weights) or abs(w_sum - 1.0) > weight_tolerance) and bad_sum_v is None:
                        bad_sum_v = v_i
                    for j_val, w_val in zip(joints_v, weights):
                        j_int = int(round(j_val))
                        if j_int < 0 or (w_val > 0.0 and j_int >= joint_limit):
                            if bad_idx_v is None:
                                bad_idx_v = v_i
                if over_inf_v is not None:
                    errors.append(
                        f"mesh[{m_idx}].prim[{p_idx}]: vertex[{over_inf_v}] exceeds {max_influences} active bone influences"
                    )
                if bad_sum_v is not None:
                    errors.append(
                        f"mesh[{m_idx}].prim[{p_idx}]: vertex[{bad_sum_v}] weights not normalized to 1.0 (±{weight_tolerance})"
                    )
                if bad_idx_v is not None:
                    errors.append(
                        f"mesh[{m_idx}].prim[{p_idx}]: vertex[{bad_idx_v}] references out-of-bounds joint index (>= {joint_limit})"
                    )

    for m_idx, mesh in enumerate(meshes):
        tnames = mesh.get("extras", {}).get("targetNames", [])
        if isinstance(tnames, list):
            morph_names_found.update(str(t) for t in tnames)
        for p_idx, prim in enumerate(mesh.get("primitives", [])):
            for t_idx, target in enumerate(prim.get("targets", [])):
                if "POSITION" in target:
                    pos_t_idx = int(target["POSITION"])
                    if _accessor_uses_meshopt(doc, pos_t_idx):
                        unverified_checks.append(
                            f"mesh[{m_idx}].prim[{p_idx}].target[{t_idx}] (EXT_meshopt_compression)"
                        )
                        continue
                    try:
                        deltas = read_accessor(doc, buffers, pos_t_idx)
                        if deltas and all(abs(d[0]) < 1e-7 and abs(d[1]) < 1e-7 and abs(d[2]) < 1e-7 for d in deltas):
                            warnings.append(f"mesh[{m_idx}].prim[{p_idx}].target[{t_idx}]: all-zero dead morph target")
                    except ValueError as exc:
                        errors.append(f"mesh[{m_idx}].prim[{p_idx}].target[{t_idx}]: {exc}")

    missing_arkit: list[str] = []
    if check_arkit52:
        missing_arkit = [name for name in ARKIT_52_BLENDSHAPES if name not in morph_names_found]
        if missing_arkit:
            errors.append(
                f"ARKit 52 audit failed: missing {len(missing_arkit)}/52 shapes (e.g. {missing_arkit[:5]})"
            )

    all_skin_roots = {
        j
        for skin in skins
        for j in skin.get("joints", [])
        if parent_map.get(j) not in set(skin.get("joints", []))
    }
    clip_summaries: list[dict[str, Any]] = []
    for a_idx, anim in enumerate(animations):
        a_name = anim.get("name", f"anim_{a_idx}")
        samplers = anim.get("samplers", [])
        max_time: float | None = None
        min_time: float | None = None
        for ch_idx, ch in enumerate(anim.get("channels", [])):
            s_i = int(ch.get("sampler", -1))
            if not (0 <= s_i < len(samplers)):
                errors.append(f"animation[{a_idx}] ('{a_name}'): channel[{ch_idx}] sampler[{s_i}] out of range")
                continue
            sampler = samplers[s_i]
            interp = sampler.get("interpolation", "LINEAR")
            target = ch.get("target", {})
            t_path = target.get("path", "")
            t_node = target.get("node")

            in_idx = int(sampler["input"])
            out_idx = int(sampler["output"])
            if _accessor_uses_meshopt(doc, in_idx) or _accessor_uses_meshopt(doc, out_idx):
                unverified_checks.append(
                    f"animation[{a_idx}]('{a_name}').channel[{ch_idx}] (EXT_meshopt_compression)"
                )
                continue
            try:
                times = [row[0] for row in read_accessor(doc, buffers, in_idx)]
                vals = read_accessor(doc, buffers, out_idx)
            except ValueError as exc:
                errors.append(f"animation[{a_idx}] ('{a_name}'): {exc}")
                continue

            if times:
                finite_times = [t for t in times if math.isfinite(t)]
                if finite_times:
                    t_lo, t_hi = min(finite_times), max(finite_times)
                    min_time = t_lo if min_time is None else min(min_time, t_lo)
                    max_time = t_hi if max_time is None else max(max_time, t_hi)
            for k in range(len(times)):
                if not math.isfinite(times[k]):
                    errors.append(f"animation[{a_idx}] ('{a_name}'): NaN/Inf timestamp in sampler[{s_i}]")
                    break
                if k > 0 and times[k] < times[k - 1]:
                    errors.append(f"animation[{a_idx}] ('{a_name}'): non-monotonic timestamps in sampler[{s_i}]")
                    break

            for row in vals:
                if any(not math.isfinite(v) for v in row):
                    errors.append(f"animation[{a_idx}] ('{a_name}'): NaN/Inf keyframe value in channel[{ch_idx}]")
                    break

            if t_path == "rotation":
                value_rows = vals[1::3] if interp == "CUBICSPLINE" else vals
                for row in value_rows:
                    norm = math.sqrt(sum(c * c for c in row))
                    if abs(norm - 1.0) > 2e-3:
                        errors.append(
                            f"animation[{a_idx}] ('{a_name}'): non-unit quaternion (norm={norm:.4f}) in channel[{ch_idx}]"
                        )
                        break

            if t_path == "scale" and t_node in all_skin_roots:
                value_rows = vals[1::3] if interp == "CUBICSPLINE" else vals
                if any(any(abs(c - 1.0) > 1e-3 for c in row) for row in value_rows):
                    errors.append(
                        f"animation[{a_idx}] ('{a_name}'): animated scale on root bone node[{t_node}] (breaks capsule root motion)"
                    )

        duration_ms = round(max(0.0, (max_time - min_time) if (min_time is not None and max_time is not None) else 0.0) * 1000.0, 2)
        clip_summaries.append(
            {
                "name": a_name,
                "duration_ms": duration_ms,
                "ticks_60hz": round(duration_ms / (1000.0 / 60.0), 2),
                "ticks_120hz": round(duration_ms / (1000.0 / 120.0), 2),
                "loop_convention": a_name.endswith(("-loop", "-cycle")),
                "channels": len(anim.get("channels", [])),
            }
        )

    anim_groups: dict[str, list[str]] = {}
    for c in clip_summaries:
        cname = c["name"]
        base = re.sub(r"\.\d{3}$", "", cname)
        anim_groups.setdefault(base, []).append(cname)
    for base, members in sorted(anim_groups.items()):
        if len(members) <= 1:
            continue
        for cname in sorted(members):
            if re.match(r"^.+?\.\d{3}$", cname):
                sibling = base if base in members else sorted(m for m in members if m != cname)[0]
                msg = (
                    f"Split animation clip '{cname}' alongside '{sibling}' "
                    "(in Blender 4.4+/5.x Slotted Actions, push Armature + ShapeKey slots onto matching NLA_TRACKS)"
                )
                if allow_split_actions:
                    warnings.append(msg)
                else:
                    errors.append(msg)

    if unverified_checks:
        msg = (
            f"{path.name}: EXT_meshopt_compression prevented raw verification of "
            f"{len(unverified_checks)} skeletal/morph/animation accessors ({unverified_checks[:4]}); "
            "validate the uncompressed source .glb before meshopt packing or pass --allow-unverified-meshopt"
        )
        if allow_unverified_meshopt:
            warnings.append(msg)
        else:
            errors.append(msg)

    report = {
        "path": str(path),
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "extensions_required": sorted(exts_req),
            "nodes": len(nodes),
            "meshes": len(meshes),
            "skins": skin_summaries,
            "skinned_vertices": total_vertices,
            "morph_targets_named": len(morph_names_found),
            "arkit52_missing": len(missing_arkit) if check_arkit52 else None,
            "animations": clip_summaries,
            "unverified_checks": unverified_checks,
        },
    }
    return apply_vrm1_rig_guards(report, doc, buffers, path, {"vrm1": vrm1, "check_outline_normals": check_outline_normals, "engine": engine})


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rig_pipeline.py",
        description="Zero-dependency glTF 2.0 (.glb/.gltf) skeletal rig, skinning, morph & animation validator.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    for cmd_name, cmd_help in (
        ("validate", "Validate glTF 2.0 skeletal, weight, morph & animation contracts (exits non-zero on error)."),
        ("inspect", "Print JSON summary of skeleton, skinning, morph targets & animation clip ms/tick timings."),
    ):
        sp = sub.add_parser(cmd_name, help=cmd_help)
        sp.add_argument("target", type=Path, help="Path to a .glb/.gltf file or directory of assets")
        sp.add_argument("--max-influences", type=int, default=4, help="Max active bone influences/vertex (default: 4)")
        sp.add_argument("--max-bones", type=int, default=256, help="Max deform bones per skin (default: 256)")
        sp.add_argument(
            "--deform-only",
            action="store_true",
            default=True,
            help="Enforce clean deform-only bone names in skin.joints (default: enabled)",
        )
        sp.add_argument(
            "--allow-helper-bones",
            action="store_true",
            help="Allow CTRL-/MCH-/ORG-/*_end helper bone names inside skin.joints",
        )
        sp.add_argument("--require-skin", action="store_true", help="Fail if file contains zero skins")
        sp.add_argument("--check-arkit52", action="store_true", help="Require all 52 Apple ARKit blendshape names")
        sp.add_argument(
            "--engine",
            choices=("any", "godot", "unity", "unreal", "web", "custom"),
            default="any",
            help="Enforce target engine glTF extension & skinning compatibility (godot|unity|unreal|web|custom)",
        )
        sp.add_argument("--allow-unverified-meshopt", action="store_true", help="Downgrade unverified EXT_meshopt_compression skeletal/anim buffers from error to warning")
        sp.add_argument("--allow-split-actions", action="store_true", help="Downgrade Blender Slotted-Action .001 split animation clips from error to warning")
        sp.add_argument("--vrm1", action="store_true", help="Enforce VRM 1.0 (VRMC_vrm/MToon/SpringBone) & gltfpack guard")
        sp.add_argument("--check-outline-normals", action="store_true", help="Enforce TEXCOORD_2 octahedral outline normal continuity")
    return p


def _collect_targets(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted([p for p in target.rglob("*") if p.suffix.lower() in {".glb", ".gltf", ".vrm"}])
    raise FileNotFoundError(f"Target not found: {target}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    files = _collect_targets(args.target)
    if not files:
        print(f"No .glb/.gltf/.vrm files found under {args.target}", file=sys.stderr)
        return 1

    results = [
        inspect_rig(
            f,
            max_influences=args.max_influences,
            max_bones=args.max_bones,
            deform_only=not args.allow_helper_bones,
            require_skin=args.require_skin,
            check_arkit52=args.check_arkit52,
            engine=args.engine,
            allow_unverified_meshopt=args.allow_unverified_meshopt,
            allow_split_actions=args.allow_split_actions,
            vrm1=args.vrm1, check_outline_normals=args.check_outline_normals,
        )
        for f in files
    ]
    print(json.dumps(results if len(results) > 1 else results[0], indent=2))
    if args.command == "validate" and any(not r["valid"] for r in results):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
