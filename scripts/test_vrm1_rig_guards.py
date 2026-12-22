from __future__ import annotations

import copy
import json
import math
import struct
import tempfile
import unittest
from pathlib import Path

from scripts import rig_pipeline as rp
from scripts import vrm1_rig_guards as vg
from scripts.outline_and_material_baker import bake_vrm_smooth_normals, encode_texcoord2_octahedral_outlines
from scripts.skeleton_canonical_56 import BONE_PARENT_MAP, VRM1_ANIME_54_BONES


def _pack_glb(doc: dict, bin_payload: bytes) -> bytes:
    jraw = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    jraw += b" " * ((-len(jraw)) % 4)
    bin_payload += b"\x00" * ((-len(bin_payload)) % 4)
    total = 12 + 8 + len(jraw) + 8 + len(bin_payload)
    return (
        struct.pack("<III", rp.GLB_MAGIC, 2, total)
        + struct.pack("<II", len(jraw), rp.CHUNK_JSON) + jraw
        + struct.pack("<II", len(bin_payload), rp.CHUNK_BIN) + bin_payload
    )


def _split_mirrored_cube() -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], list[tuple[float, float, float]], list[tuple[float, float, float, float]]]:
    specs = (
        ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), ((-1, -1, 1), (0, -1, 1), (0, 1, 1), (-1, 1, 1)), -1.0),
        ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), ((0, -1, 1), (1, -1, 1), (1, 1, 1), (0, 1, 1)), 1.0),
        ((0.0, 0.0, -1.0), (-1.0, 0.0, 0.0), ((1, -1, -1), (0, -1, -1), (0, 1, -1), (1, 1, -1)), 1.0),
        ((0.0, 0.0, -1.0), (-1.0, 0.0, 0.0), ((0, -1, -1), (-1, -1, -1), (-1, 1, -1), (0, 1, -1)), -1.0),
        ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), ((1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)), 1.0),
        ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), ((-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)), -1.0),
        ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0), ((-1, 1, 1), (0, 1, 1), (0, 1, -1), (-1, 1, -1)), -1.0),
        ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0), ((0, 1, 1), (1, 1, 1), (1, 1, -1), (0, 1, -1)), 1.0),
        ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), ((-1, -1, -1), (0, -1, -1), (0, -1, 1), (-1, -1, 1)), -1.0),
        ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), ((0, -1, -1), (1, -1, -1), (1, -1, 1), (0, -1, 1)), 1.0),
    )
    verts, faces, normals, tangents = [], [], [], []
    for n, t, quad, tw in specs:
        base = len(verts)
        for p in quad:
            verts.append((float(p[0]), float(p[1]), float(p[2])))
            normals.append(n)
            tangents.append((t[0], t[1], t[2], tw))
        faces.extend(((base, base + 1, base + 2), (base, base + 2, base + 3)))
    return verts, faces, normals, tangents


class _BinBuilder:
    def __init__(self) -> None:
        self.parts: list[bytes] = []
        self.bvs: list[dict] = []
        self.accs: list[dict] = []

    def add(self, raw: bytes, comp: int, count: int, atype: str) -> int:
        raw += b"\x00" * ((-len(raw)) % 4)
        off = sum(len(p) for p in self.parts)
        self.parts.append(raw)
        bv_i = len(self.bvs)
        self.bvs.append({"buffer": 0, "byteOffset": off, "byteLength": len(raw)})
        acc_i = len(self.accs)
        self.accs.append({"bufferView": bv_i, "componentType": comp, "count": count, "type": atype})
        return acc_i

    def blob(self) -> bytes:
        return b"".join(self.parts)


def _build_vrm1_fixture(
    *, drop_bones: tuple[str, ...] = (), spring_chains: int = 2, spring_leaf_suffix: str = "_Tip",
    cracked_mtoon_normals: bool = False, strip_vrm: bool = False, generator: str = "StudioVRM1Exporter 1.0",
    extra_exts: tuple[str, ...] = (), commercial_usage: str = "corporation", hips_rotation: list[float] | None = None,
) -> tuple[dict, bytes]:
    bb = _BinBuilder()
    verts, faces, hard_normals, _ = _split_mirrored_cube()
    normals = hard_normals if cracked_mtoon_normals else bake_vrm_smooth_normals(verts, faces)["smooth_normals"]
    pos_acc = bb.add(b"".join(struct.pack("<3f", *v) for v in verts), 5126, len(verts), "VEC3")
    nrm_acc = bb.add(b"".join(struct.pack("<3f", *n) for n in normals), 5126, len(normals), "VEC3")
    j0_acc = bb.add(struct.pack("<4B", 0, 0, 0, 0) * len(verts), 5121, len(verts), "VEC4")
    w0_acc = bb.add(struct.pack("<4f", 1.0, 0.0, 0.0, 0.0) * len(verts), 5126, len(verts), "VEC4")

    nodes: list[dict] = []
    name_to_idx: dict[str, int] = {}
    for bname in VRM1_ANIME_54_BONES:
        name_to_idx[bname] = len(nodes)
        nd: dict = {"name": bname}
        if bname == "hips" and hips_rotation is not None:
            nd["rotation"] = hips_rotation
        nodes.append(nd)
    for bname in VRM1_ANIME_54_BONES:
        parent = BONE_PARENT_MAP.get(bname)
        if parent in name_to_idx:
            nodes[name_to_idx[parent]].setdefault("children", []).append(name_to_idx[bname])

    springs, head_idx = [], name_to_idx["head"]
    for c_i in range(spring_chains):
        j1_i, j2_i = len(nodes), len(nodes) + 1
        nodes.extend([{"name": f"hair_c{c_i:02d}_01", "children": [j2_i]}, {"name": f"hair_c{c_i:02d}{spring_leaf_suffix}"}])
        nodes[head_idx].setdefault("children", []).append(j1_i)
        springs.append({"name": f"HairChain_{c_i:02d}", "joints": [{"node": j1_i}, {"node": j2_i}], "colliderGroups": [0]})

    joint_indices = list(range(len(nodes)))
    ibm_acc = bb.add(struct.pack("<16f", *rp.IDENTITY_MATRIX) * len(joint_indices), 5126, len(joint_indices), "MAT4")
    nodes.append({"name": "AnimeBody", "mesh": 0, "skin": 0})
    hbones = {b: {"node": name_to_idx[b]} for b in VRM1_ANIME_54_BONES if b not in drop_bones}
    exts_used = [e for e in (["VRMC_vrm", "VRMC_materials_mtoon", "VRMC_springBone"] + list(extra_exts)) if not (strip_vrm and e == "VRMC_vrm")]
    extensions: dict = {
        "VRMC_springBone": {
            "specVersion": "1.0",
            "colliders": [{"node": head_idx, "shape": {"sphere": {"offset": [0.0, 0.0, 0.0], "radius": 0.11}}}],
            "colliderGroups": [{"name": "Head", "colliders": [0]}],
            "springs": springs,
        },
    }
    if not strip_vrm:
        extensions["VRMC_vrm"] = {
            "specVersion": "1.0",
            "meta": {
                "name": "HeroAnime54", "version": "1.0", "authors": ["Studio"], "licenseUrl": "https://vrm.dev/licenses/1.0/",
                "commercialUsage": commercial_usage, "allowRedistribution": True, "modification": "allowModification",
            },
            "humanoid": {"humanBones": hbones},
            "expressions": {"preset": {"happy": {"isBinary": False, "morphTargetBinds": []}}},
            "lookAt": {"type": "bone", "offsetFromHeadBone": [0.0, 0.06, 0.0]},
        }

    blob = bb.blob()
    doc: dict = {
        "asset": {"version": "2.0", "generator": generator},
        "extensionsUsed": exts_used,
        "buffers": [{"byteLength": len(blob)}], "bufferViews": bb.bvs, "accessors": bb.accs, "textures": [{"source": 0}],
        "materials": [{"name": "MToonBody", "extensions": {"VRMC_materials_mtoon": {
            "specVersion": "1.0", "shadeColorFactor": [0.7, 0.55, 0.55], "outlineWidthMode": "worldCoordinates",
            "outlineWidthFactor": 0.002, "outlineColorFactor": [0.18, 0.12, 0.14], "outlineWidthMultiplyTexture": {"index": 0},
        }}}],
        "nodes": nodes,
        "meshes": [{"name": "BodyMesh", "primitives": [{"material": 0, "attributes": {"POSITION": pos_acc, "NORMAL": nrm_acc, "JOINTS_0": j0_acc, "WEIGHTS_0": w0_acc}}]}],
        "skins": [{"name": "Anime54Skin", "joints": joint_indices, "skeleton": 0, "inverseBindMatrices": ibm_acc}],
        "extensions": extensions,
    }
    if extra_exts:
        doc["extensionsRequired"] = list(extra_exts)
    return doc, blob


def _build_engine_outline_glb(
    *, flip_tw_index: int | None = None, bone_count: int = 8, bone_texture_skinning: bool = False,
    skinned_prim_count: int = 1, neck_ring_count: int = 24, neck_pos_delta: float = 0.0,
    neck_normal_deg: float = 0.0, neck_weight_delta: float = 0.0, outline_channel_extra: str | None = None,
) -> tuple[dict, bytes]:
    bb = _BinBuilder()
    verts, faces, normals, tangents = _split_mirrored_cube()
    tc2 = encode_texcoord2_octahedral_outlines(verts, faces, normals, tangents)["texcoord2"]
    tans_out = list(tangents)
    if flip_tw_index is not None:
        t = tans_out[flip_tw_index]
        tans_out[flip_tw_index] = (t[0], t[1], t[2], -t[3])

    ring_pos, ring_nrm, ring_tan, ring_tc2, head_ring_idx, body_ring_idx = [], [], [], [], [], []
    base_ring_start = len(verts)
    for k in range(neck_ring_count):
        ang = 2.0 * math.pi * (k / neck_ring_count)
        px, py, pz, nx, ny, nz = 0.046 * math.sin(ang), 1.335, 0.048 * math.cos(ang), math.sin(ang), 0.0, math.cos(ang)
        head_ring_idx.append(base_ring_start + len(ring_pos))
        ring_pos.append((px, py, pz))
        ring_nrm.append((nx, ny, nz))
        ring_tan.append((math.cos(ang), 0.0, -math.sin(ang), 1.0))
        ring_tc2.append((0.0, 0.0))

        tilt = math.radians(neck_normal_deg) if k == 0 else 0.0
        body_ring_idx.append(base_ring_start + len(ring_pos))
        ring_pos.append((px, py, pz + (neck_pos_delta if k == 0 else 0.0)))
        ring_nrm.append((nx * math.cos(tilt) + nz * math.sin(tilt), ny, -nx * math.sin(tilt) + nz * math.cos(tilt)))
        ring_tan.append((math.cos(ang), 0.0, -math.sin(ang), 1.0))
        ring_tc2.append((0.0, 0.0))

    all_pos, all_nrm, all_tan, all_tc2 = verts + ring_pos, normals + ring_nrm, tans_out + ring_tan, tc2 + ring_tc2
    v_n = len(all_pos)
    pos_acc = bb.add(b"".join(struct.pack("<3f", *v) for v in all_pos), 5126, v_n, "VEC3")
    nrm_acc = bb.add(b"".join(struct.pack("<3f", *n) for n in all_nrm), 5126, v_n, "VEC3")
    tan_acc = bb.add(b"".join(struct.pack("<4f", *t) for t in all_tan), 5126, v_n, "VEC4")
    tc2_acc = bb.add(b"".join(struct.pack("<2f", *uv) for uv in all_tc2), 5126, v_n, "VEC2")
    j0_acc = bb.add(struct.pack("<4B", 0, 1, 0, 0) * v_n, 5121, v_n, "VEC4")
    w_rows = [
        struct.pack("<4f", 0.65 + neck_weight_delta, 0.35 - neck_weight_delta, 0.0, 0.0) if (i == body_ring_idx[0] and neck_weight_delta != 0.0)
        else struct.pack("<4f", 0.65, 0.35, 0.0, 0.0)
        for i in range(v_n)
    ]
    w0_acc = bb.add(b"".join(w_rows), 5126, v_n, "VEC4")

    nodes: list[dict] = [
        {"name": "neck" if i == 0 else ("chest" if i == 1 else f"bone_{i:03d}"), **({"children": [i + 1]} if i + 1 < bone_count else {})}
        for i in range(bone_count)
    ]
    ibm_acc = bb.add(struct.pack("<16f", *rp.IDENTITY_MATRIX) * bone_count, 5126, bone_count, "MAT4")
    nodes.append({"name": "EngineHero", "mesh": 0, "skin": 0})
    attrs = {"POSITION": pos_acc, "NORMAL": nrm_acc, "TANGENT": tan_acc, "TEXCOORD_2": tc2_acc, "JOINTS_0": j0_acc, "WEIGHTS_0": w0_acc}
    extras: dict = {
        "bone_texture_skinning": bone_texture_skinning, "neck_seam_archetype": "stylized_anime_vrm",
        "neck_seam_head_ring": {"mesh": 0, "primitive": 0, "indices": head_ring_idx},
        "neck_seam_body_ring": {"mesh": 0, "primitive": 0, "indices": body_ring_idx},
    }
    if outline_channel_extra is not None:
        extras["outline_channel"] = outline_channel_extra
    blob = bb.blob()
    doc = {
        "asset": {"version": "2.0"}, "buffers": [{"byteLength": len(blob)}], "bufferViews": bb.bvs, "accessors": bb.accs,
        "nodes": nodes, "meshes": [{"name": "HeroMesh", "primitives": [{"attributes": dict(attrs)} for _ in range(skinned_prim_count)]}],
        "skins": [{"name": "HeroSkin", "joints": list(range(bone_count)), "skeleton": 0, "inverseBindMatrices": ibm_acc}], "extras": extras,
    }
    return doc, blob


class Vrm1RigGuardsTests(unittest.TestCase):
    def test_valid_vrm1_and_engine_outline_glb_pass_with_cli_discovery(self) -> None:
        vrm_doc, vrm_blob = _build_vrm1_fixture()
        errs, warns = vg.validate_vrm1_extensions(vrm_doc, vrm_blob, require_vrm1=True, is_vrm_file=True)
        self.assertEqual((errs, warns), ([], []))
        glb_doc, glb_blob = _build_engine_outline_glb()
        g_errs, _ = vg.validate_vrm1_extensions(glb_doc, glb_blob, target_engine="web", require_outline_normals=True)
        self.assertEqual(g_errs, [])

        with tempfile.TemporaryDirectory() as tmp:
            vrm_dir = Path(tmp) / "vrm_pack"
            vrm_dir.mkdir()
            vrm_path = vrm_dir / "hero_anime54.vrm"
            vrm_path.write_bytes(_pack_glb(vrm_doc, vrm_blob))
            self.assertEqual(rp._collect_targets(vrm_dir), [vrm_path])
            self.assertEqual(rp.main(["validate", str(vrm_dir), "--vrm1"]), 0)
            glb_path = Path(tmp) / "hero_engine.glb"
            glb_path.write_bytes(_pack_glb(glb_doc, glb_blob))
            self.assertEqual(rp.main(["validate", str(glb_path), "--engine", "web", "--check-outline-normals"]), 0)

    def test_failure_1_missing_required_humanoid_bone_and_rest_rotation(self) -> None:
        doc, blob = _build_vrm1_fixture(drop_bones=("hips", "head"))
        errs, _ = vg.validate_vrm1_extensions(doc, blob, require_vrm1=True, is_vrm_file=True)
        self.assertTrue(any("missing required humanoid bone" in e and "hips" in e and "head" in e for e in errs), errs)

        rot_doc, rot_blob = _build_vrm1_fixture(hips_rotation=[0.0, 0.7071, 0.0, 0.7071])
        r_errs, _ = vg.validate_vrm1_extensions(rot_doc, rot_blob, require_vrm1=True, is_vrm_file=True)
        self.assertTrue(any("non-identity rest pose rotation" in e for e in r_errs), r_errs)

        nc_doc, nc_blob = _build_vrm1_fixture(commercial_usage="personalNonProfit")
        nc_errs, _ = vg.validate_vrm1_extensions(nc_doc, nc_blob, require_vrm1=True, is_vrm_file=True)
        self.assertTrue(any("commercialUsage" in e for e in nc_errs), nc_errs)

    def test_failure_2_spring_bone_end_leak_and_missing_tip(self) -> None:
        doc, blob = _build_vrm1_fixture(spring_leaf_suffix="_end")
        errs, _ = vg.validate_vrm1_extensions(doc, blob, require_vrm1=True, is_vrm_file=True)
        self.assertTrue(any("*_end leaf leak" in e for e in errs), errs)
        self.assertTrue(any("missing explicit *_Tip" in e for e in errs), errs)

    def test_failure_3_stripped_vrm_and_gltfpack_contaminated_vrm(self) -> None:
        doc, blob = _build_vrm1_fixture(
            strip_vrm=True, generator="gltfpack 0.21",
            extra_exts=("EXT_meshopt_compression", "KHR_mesh_quantization", "KHR_texture_basisu"),
        )
        errs, _ = vg.validate_vrm1_extensions(doc, blob, require_vrm1=True, is_vrm_file=True)
        joined = "\n".join(errs)
        self.assertIn("gltfpack generator", joined)
        self.assertIn("EXT_meshopt_compression", joined)
        self.assertIn("missing VRMC_vrm", joined)

    def test_failure_4_cracked_vrm_mtoon_seam_normal(self) -> None:
        doc, blob = _build_vrm1_fixture(cracked_mtoon_normals=True)
        errs, _ = vg.validate_vrm1_extensions(doc, blob, require_vrm1=True, is_vrm_file=True)
        self.assertTrue(any("VRM MToon seam NORMAL continuity" in e for e in errs), errs)

    def test_failure_5_flipped_tw_mirrored_texcoord2_and_color0_ban(self) -> None:
        doc, blob = _build_engine_outline_glb(flip_tw_index=1)
        errs, _ = vg.validate_outline_normals(doc, blob, require_outline_normals=True)
        self.assertTrue(any("TEXCOORD_2 octahedral outline seam crack" in e for e in errs), errs)

        m_doc, m_blob = _build_engine_outline_glb()
        tc2_acc = m_doc["accessors"][m_doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_2"]]
        off = m_doc["bufferViews"][tc2_acc["bufferView"]]["byteOffset"] + 8
        ex, ey = struct.unpack_from("<2f", m_blob, off)
        bad_blob = bytearray(m_blob)
        struct.pack_into("<2f", bad_blob, off, ex, -ey)
        m_errs, _ = vg.validate_outline_normals(m_doc, bytes(bad_blob), require_outline_normals=True)
        self.assertTrue(any("TEXCOORD_2 octahedral outline seam crack" in e and "mirrored_tw=True" in e for e in m_errs), m_errs)

        c0_doc, c0_blob = _build_engine_outline_glb(outline_channel_extra="COLOR_0")
        c0_errs, _ = vg.validate_outline_normals(c0_doc, c0_blob)
        self.assertTrue(any("COLOR_0" in e for e in c0_errs), c0_errs)

    def test_failure_6_neck_seam_position_normal_weight_and_count_mismatch(self) -> None:
        pos_doc, pos_blob = _build_engine_outline_glb(neck_pos_delta=2e-5)
        self.assertTrue(any("position delta" in e for e in vg.validate_neck_seam_in_gltf(pos_doc, pos_blob)[0]))
        nrm_doc, nrm_blob = _build_engine_outline_glb(neck_normal_deg=2.0)
        self.assertTrue(any("normal dot" in e for e in vg.validate_neck_seam_in_gltf(nrm_doc, nrm_blob)[0]))
        wt_doc, wt_blob = _build_engine_outline_glb(neck_weight_delta=1e-4)
        self.assertTrue(any("weight L_inf" in e for e in vg.validate_neck_seam_in_gltf(wt_doc, wt_blob)[0]))
        cnt_doc, cnt_blob = _build_engine_outline_glb(neck_ring_count=20)
        self.assertTrue(any("ring counts" in e for e in vg.validate_neck_seam_in_gltf(cnt_doc, cnt_blob)[0]))

    def test_failure_7_over_16_spring_chains_at_lod0(self) -> None:
        doc, blob = _build_vrm1_fixture(spring_chains=17)
        errs, _ = vg.validate_vrm1_extensions(doc, blob, require_vrm1=True, is_vrm_file=True)
        self.assertTrue(any("spring chain count 17 exceeds LOD0 cap 16" in e for e in errs), errs)

    def test_failure_8_webgl2_bone_overflow_and_drawcall_cap(self) -> None:
        doc_65, blob_65 = _build_engine_outline_glb(bone_count=65, bone_texture_skinning=False)
        errs_65, _ = vg.validate_vrm1_extensions(doc_65, blob_65, target_engine="web")
        self.assertTrue(any("exceeds web uniform budget (64)" in e for e in errs_65), errs_65)

        doc_tex = copy.deepcopy(doc_65)
        doc_tex["extras"]["bone_texture_skinning"] = True
        self.assertEqual(vg.validate_vrm1_extensions(doc_tex, blob_65, target_engine="web")[0], [])

        doc_dc, blob_dc = _build_engine_outline_glb(skinned_prim_count=5)
        errs_dc, _ = vg.validate_vrm1_extensions(doc_dc, blob_dc, target_engine="web", max_draw_calls=4)
        self.assertTrue(any("draw-call budget exceeded" in e for e in errs_dc), errs_dc)


if __name__ == "__main__":
    unittest.main()
