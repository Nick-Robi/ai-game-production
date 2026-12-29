from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.character_studio.output_checks import output_stamp, require_updated, write_checked
from scripts.character_retopo_pipeline import resolve_blender_binary
from scripts.pipeline_dag_cache import hash_canonical_mesh, quantize_coords

ARCHETYPES: dict[str, dict[str, Any]] = {
    "stylized_anime_vrm": {"height_m": 1.62, "neck_ring_verts": 24, "trunk_substeps": 1, "arm_segments": 8, "leg_segments": 10, "shoulder_half_w": 0.175, "hip_half_w": 0.088, "arm_length": 0.54, "head_scale": 1.08, "max_tris": 12000},
    "realistic_mhr": {"height_m": 1.75, "neck_ring_verts": 32, "trunk_substeps": 2, "arm_segments": 12, "leg_segments": 14, "shoulder_half_w": 0.205, "hip_half_w": 0.098, "arm_length": 0.60, "head_scale": 0.96, "max_tris": 24000},
}
UV_QUADRANTS_4K: dict[str, Any] = {
    "resolution": [4096, 4096],
    "quadrants": {
        "Q0_head_face": {"uv_rect": [0.0, 0.5, 0.5, 1.0], "px_rect": [0, 2048, 2048, 4096], "slots": ["head", "face", "eyes", "mouth"]},
        "Q1_torso_body": {"uv_rect": [0.5, 0.5, 1.0, 1.0], "px_rect": [2048, 2048, 4096, 4096], "slots": ["neck", "torso", "pelvis"]},
        "Q2_limbs_hands": {"uv_rect": [0.0, 0.0, 0.5, 0.5], "px_rect": [0, 0, 2048, 2048], "slots": ["arms", "hands", "legs", "feet"]},
        "Q3_garment_acc": {"uv_rect": [0.5, 0.0, 1.0, 0.5], "px_rect": [2048, 0, 4096, 2048], "slots": ["hair", "garments", "accessories"]},
    },
}
CULL_REGIONS_24: tuple[tuple[str, str], ...] = (
    ("head_crown", "Q0_head_face"), ("head_face", "Q0_head_face"), ("neck", "Q1_torso_body"), ("chest_upper", "Q1_torso_body"),
    ("chest_lower", "Q1_torso_body"), ("back_upper", "Q1_torso_body"), ("back_lower", "Q1_torso_body"), ("abdomen", "Q1_torso_body"),
    ("pelvis_front", "Q1_torso_body"), ("pelvis_back", "Q1_torso_body"), ("shoulder_left", "Q2_limbs_hands"), ("shoulder_right", "Q2_limbs_hands"),
    ("upper_arm_left", "Q2_limbs_hands"), ("upper_arm_right", "Q2_limbs_hands"), ("forearm_left", "Q2_limbs_hands"), ("forearm_right", "Q2_limbs_hands"),
    ("hand_left", "Q2_limbs_hands"), ("hand_right", "Q2_limbs_hands"), ("thigh_left", "Q2_limbs_hands"), ("thigh_right", "Q2_limbs_hands"),
    ("shin_left", "Q2_limbs_hands"), ("shin_right", "Q2_limbs_hands"), ("foot_left", "Q2_limbs_hands"), ("foot_right", "Q2_limbs_hands"),
)
TWIST_BONE_NAMES: tuple[str, ...] = (
    "leftUpperArmTwist", "leftLowerArmTwist", "rightUpperArmTwist", "rightLowerArmTwist",
    "leftUpperLegTwist", "leftLowerLegTwist", "rightUpperLegTwist", "rightLowerLegTwist",
)
BODY_SHAPE_KEYS: tuple[str, ...] = ("body_waist_width", "body_hip_width", "body_bust_size", "body_neck_width")
ARKIT_FIXTURE_KEYS: tuple[str, ...] = ("eyeBlinkLeft", "eyeBlinkRight", "jawOpen", "mouthSmileLeft", "mouthSmileRight")
HUMANOIT_GAUGES_VERTEX_OFFSET = 24049


def build_cull_atlas_metadata() -> list[dict[str, Any]]:
    by_quad: dict[str, list[tuple[int, str]]] = {}
    for idx, (name, quad) in enumerate(CULL_REGIONS_24):
        by_quad.setdefault(quad, []).append((idx, name))
    records: list[dict[str, Any]] = []
    for quad, items in by_quad.items():
        u0, v0, u1, v1 = UV_QUADRANTS_4K["quadrants"][quad]["uv_rect"]
        cols = max(1, math.ceil(math.sqrt(len(items))))
        rows = max(1, math.ceil(len(items) / cols))
        du, dv = (u1 - u0) / cols, (v1 - v0) / rows
        pu, pv = du * 0.04, dv * 0.04
        for i, (rid, name) in enumerate(items):
            c, r = i % cols, i // cols
            rect = [round(u0 + c * du + pu, 6), round(v0 + r * dv + pv, 6), round(u0 + (c + 1) * du - pu, 6), round(v0 + (r + 1) * dv - pv, 6)]
            records.append({"region_id": rid, "name": name, "quadrant": quad, "uv_rect": rect})
    return sorted(records, key=lambda item: item["region_id"])


def build_bone_specs(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    h, sw, hw, al = cfg["height_m"], cfg["shoulder_half_w"], cfg["hip_half_w"], cfg["arm_length"]
    ca, sa, sh_z = math.cos(math.radians(35.0)), math.sin(math.radians(35.0)), 0.805 * h
    bones: list[dict[str, Any]] = []

    def add(name: str, parent: str | None, head: tuple[float, float, float], tail: tuple[float, float, float], connect: bool) -> None:
        bones.append({"name": name, "parent": parent, "head": [round(c, 5) for c in head], "tail": [round(c, 5) for c in tail], "use_connect": connect, "use_deform": True})
    for row in (
        ("root", None, (0.0, 0.0, 0.0), (0.0, 0.0, 0.08 * h), False), ("hips", "root", (0.0, 0.0, 0.51 * h), (0.0, 0.0, 0.57 * h), False),
        ("spine", "hips", (0.0, 0.0, 0.57 * h), (0.0, 0.0, 0.65 * h), True), ("chest", "spine", (0.0, 0.0, 0.65 * h), (0.0, 0.0, 0.74 * h), True),
        ("upperChest", "chest", (0.0, 0.0, 0.74 * h), (0.0, 0.0, 0.82 * h), True), ("neck", "upperChest", (0.0, 0.0, 0.82 * h), (0.0, 0.0, 0.875 * h), True),
        ("head", "neck", (0.0, 0.0, 0.875 * h), (0.0, 0.0, 0.99 * h), True), ("jaw", "head", (0.0, -0.025 * h, 0.895 * h), (0.0, -0.06 * h, 0.875 * h), False),
        ("leftEye", "head", (0.022 * h, -0.045 * h, 0.935 * h), (0.022 * h, -0.072 * h, 0.935 * h), False),
        ("rightEye", "head", (-0.022 * h, -0.045 * h, 0.935 * h), (-0.022 * h, -0.072 * h, 0.935 * h), False),
    ):
        add(*row)

    fingers = (("Thumb", ("Metacarpal", "Proximal", "Distal"), -0.018, -0.014), ("Index", ("Proximal", "Intermediate", "Distal"), -0.012, 0.008), ("Middle", ("Proximal", "Intermediate", "Distal"), -0.004, 0.012), ("Ring", ("Proximal", "Intermediate", "Distal"), 0.004, 0.010), ("Little", ("Proximal", "Intermediate", "Distal"), 0.012, 0.006))
    for side, sgn in (("left", 1.0), ("right", -1.0)):
        p_sh, p_ua = (sgn * 0.045 * h, 0.0, sh_z), (sgn * sw, 0.0, sh_z)
        p_la = (p_ua[0] + sgn * 0.48 * al * ca, 0.0, p_ua[2] - 0.48 * al * sa)
        p_ha = (p_ua[0] + sgn * 0.90 * al * ca, 0.0, p_ua[2] - 0.90 * al * sa)
        p_ht = (p_ua[0] + sgn * al * ca, 0.0, p_ua[2] - al * sa)
        for nm, pr, hd, tl in (
            (f"{side}Shoulder", "upperChest", p_sh, p_ua), (f"{side}UpperArm", f"{side}Shoulder", p_ua, p_la),
            (f"{side}LowerArm", f"{side}UpperArm", p_la, p_ha), (f"{side}Hand", f"{side}LowerArm", p_ha, p_ht),
            (f"{side}UpperArmTwist", f"{side}UpperArm", tuple(0.5 * (a + b) for a, b in zip(p_ua, p_la)), p_la),
            (f"{side}LowerArmTwist", f"{side}LowerArm", tuple(0.5 * (a + b) for a, b in zip(p_la, p_ha)), p_ha),
        ):
            add(nm, pr, hd, tl, False)
        for fname, segs, y_off, f_ext in fingers:
            parent_name = f"{side}Hand"
            base = (p_ha[0] + sgn * (0.04 + f_ext) * ca, y_off, p_ha[2] - (0.04 + f_ext) * sa)
            for s_idx, seg in enumerate(segs):
                bname = f"{side}{fname}{seg}"
                add(bname, parent_name, (base[0] + sgn * s_idx * 0.018 * ca, y_off, base[2] - s_idx * 0.018 * sa), (base[0] + sgn * (s_idx + 1) * 0.018 * ca, y_off, base[2] - (s_idx + 1) * 0.018 * sa), False)
                parent_name = bname
        p_ul, p_ll, p_ft, p_to, p_tt = (sgn * hw, 0.0, 0.50 * h), (sgn * hw, 0.0, 0.275 * h), (sgn * hw, 0.0, 0.055 * h), (sgn * hw, -0.085 * h, 0.025 * h), (sgn * hw, -0.125 * h, 0.020 * h)
        for nm, pr, hd, tl in (
            (f"{side}UpperLeg", "hips", p_ul, p_ll), (f"{side}LowerLeg", f"{side}UpperLeg", p_ll, p_ft),
            (f"{side}Foot", f"{side}LowerLeg", p_ft, p_to), (f"{side}Toes", f"{side}Foot", p_to, p_tt),
            (f"{side}UpperLegTwist", f"{side}UpperLeg", (sgn * hw, 0.0, 0.388 * h), p_ll),
            (f"{side}LowerLegTwist", f"{side}LowerLeg", (sgn * hw, 0.0, 0.165 * h), p_ft),
        ):
            add(nm, pr, hd, tl, False)
    return bones


def build_collision_capsules(bone_specs: list[dict[str, Any]], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    by_name, h = {b["name"]: b for b in bone_specs}, cfg["height_m"]
    specs = (("Head", "head", 0.068 * h * cfg["head_scale"]), ("Neck", "neck", 0.036 * h), ("UpperChest", "upperChest", 0.085 * h), ("Pelvis", "hips", 0.082 * h), ("LeftShoulder", "leftShoulder", 0.044 * h), ("RightShoulder", "rightShoulder", 0.044 * h), ("LeftUpperArm", "leftUpperArm", 0.036 * h), ("RightUpperArm", "rightUpperArm", 0.036 * h), ("LeftThigh", "leftUpperLeg", 0.052 * h), ("RightThigh", "rightUpperLeg", 0.052 * h))
    return [{"name": c, "bone": b, "p0": by_name[b]["head"], "p1": by_name[b]["tail"], "radius": round(r, 5)} for c, b, r in specs]


def _walk_boundary_loop(boundary_edges: list[Any]) -> list[Any]:
    adj: dict[Any, list[Any]] = {}
    for e in boundary_edges:
        adj.setdefault(e.verts[0], []).append(e.verts[1])
        adj.setdefault(e.verts[1], []).append(e.verts[0])
    start = min(adj, key=lambda v: (round(v.co.z, 5), round(v.co.x, 5), round(v.co.y, 5)))
    ordered, prev, cur = [start], None, start
    while (nxt := next(v for v in adj[cur] if v != prev)) != start:
        ordered.append(nxt)
        prev, cur = cur, nxt
    return ordered


def _extrude_quad_limb(bm: Any, bmesh: Any, Vector: Any, hole_faces: list[Any], stations: list[tuple[tuple[float, float, float], float, float]], axis_hint: tuple[float, float, float], up_hint: tuple[float, float, float]) -> None:
    bmesh.ops.delete(bm, geom=hole_faces, context="FACES")
    ring = _walk_boundary_loop([e for e in bm.edges if e.is_boundary])
    n_loop = len(ring)
    center0 = sum((v.co for v in ring), Vector((0.0, 0.0, 0.0))) / float(n_loop)
    ax = Vector(axis_hint).normalized()
    u_vec = (Vector(up_hint) - ax * Vector(up_hint).dot(ax)).normalized()
    v_vec = ax.cross(u_vec).normalized()
    angles = [math.atan2((v.co - center0).dot(v_vec), (v.co - center0).dot(u_vec)) for v in ring]
    prev_ring = ring
    for center, ru, rv in stations:
        cvec = Vector(center)
        new_ring = [bm.verts.new(cvec + u_vec * (math.cos(a) * ru) + v_vec * (math.sin(a) * rv)) for a in angles]
        for i in range(n_loop):
            bm.faces.new((prev_ring[i], prev_ring[(i + 1) % n_loop], new_ring[(i + 1) % n_loop], new_ring[i]))
        prev_ring = new_ring
    cvert = bm.verts.new(Vector(stations[-1][0]) + ax * (stations[-1][1] * 0.45))
    for i in range(0, n_loop, 2):
        bm.faces.new((prev_ring[i], prev_ring[(i + 1) % n_loop], prev_ring[(i + 2) % n_loop], cvert))


def _classify_cull_region(co: tuple[float, float, float], h: float, sw: float) -> str:
    x, y, z = co
    zf = z / h
    if zf >= 0.818:
        return "head_crown" if zf >= 0.945 else ("head_face" if zf >= 0.872 else "neck")
    side = "left" if x >= 0.0 else "right"
    if abs(x) > sw * 0.92 and zf >= 0.45:
        return f"shoulder_{side}" if abs(x) < sw + 0.09 else (f"upper_arm_{side}" if abs(x) < sw + 0.28 else (f"forearm_{side}" if abs(x) < sw + 0.45 else f"hand_{side}"))
    if zf < 0.495:
        return f"thigh_{side}" if zf >= 0.275 else (f"shin_{side}" if zf >= 0.065 else f"foot_{side}")
    if zf >= 0.635:
        return ("chest_upper" if y <= 0.0 else "back_upper") if zf >= 0.72 else ("chest_lower" if y <= 0.0 else "back_lower")
    return "abdomen" if zf >= 0.56 else ("pelvis_front" if y <= 0.0 else "pelvis_back")


def _build_mannequin_object(bpy: Any, bmesh: Any, Vector: Any, name: str, cfg: dict[str, Any], bump_shoulder_loops: bool, off: float, atlas_by_name: dict[str, dict[str, Any]]) -> dict[str, Any]:
    h, n_ring, sw, hw, hs = cfg["height_m"], cfg["neck_ring_verts"], cfg["shoulder_half_w"], cfg["hip_half_w"], cfg["head_scale"]
    k = n_ring // 4
    base_prof = [
        (0.495, hw * 1.48, 0.078 * h, 0.0, "pelvis_bot"), (0.535, hw * 1.56, 0.084 * h, 0.0, "hips"),
        (0.595, hw * 1.24, 0.068 * h, 0.0, "waist"), (0.655, hw * 1.38, 0.074 * h, -0.004 * h, "chest_low"),
        (0.715, sw * 0.90, 0.080 * h, -0.008 * h, "chest_mid"), (0.765, sw * 0.96, 0.072 * h, 0.0, "sh_low"),
        (0.805, sw * 0.98, 0.066 * h, 0.0, "sh_mid"), (0.822, sw * 0.72, 0.056 * h, 0.0, "sh_high"),
        (0.840, 0.036 * h, 0.036 * h, 0.0, "neck_seam"), (0.870, 0.035 * h, 0.035 * h, 0.0, "neck_top"),
        (0.895, 0.052 * h * hs, 0.058 * h * hs, -0.008 * h, "jaw"), (0.935, 0.064 * h * hs, 0.070 * h * hs, -0.004 * h, "eyes"),
        (0.972, 0.058 * h * hs, 0.064 * h * hs, 0.0, "head_top"),
    ]
    sub, profile = cfg["trunk_substeps"], []
    for idx, (zf, rx, ry, y_off, tag) in enumerate(base_prof):
        profile.append((zf, rx, ry, y_off, tag))
        if idx + 1 < len(base_prof) and sub > 1 and tag not in ("sh_low", "sh_mid", "neck_seam"):
            nz, nrx, nry, ny, _ = base_prof[idx + 1]
            profile.extend((zf + (nz - zf) * (s / sub), rx + (nrx - rx) * (s / sub), ry + (nry - ry) * (s / sub), y_off + (ny - y_off) * (s / sub), f"m{idx}_{s}") for s in range(1, sub))

    bm, rings, tag_ring = bmesh.new(), [], {}
    for r_idx, (zf, rx, ry, y_off, tag) in enumerate(profile):
        tag_ring[tag] = r_idx
        rings.append([bm.verts.new(((rx + off) * math.cos(-0.5 * math.pi - 2.0 * math.pi * i / n_ring), (ry + off) * math.sin(-0.5 * math.pi - 2.0 * math.pi * i / n_ring) + y_off, zf * h)) for i in range(n_ring)])
    trunk_faces = {(r, i): bm.faces.new((rings[r][i], rings[r + 1][i], rings[r + 1][(i + 1) % n_ring], rings[r][(i + 1) % n_ring])) for r in range(len(rings) - 1) for i in range(n_ring)}
    half = k // 2
    perim = [(gx, 0) for gx in range(half, 0, -1)] + [(0, gy) for gy in range(k)] + [(gx, k) for gx in range(k)] + [(k, gy) for gy in range(k, 0, -1)] + [(gx, 0) for gx in range(k, half, -1)]

    def build_cap(target_ring: list[Any], z_base: float, rx: float, ry: float, dome_dz: float, flip: bool) -> dict[tuple[int, int], Any]:
        grid = {coord: target_ring[i] for i, coord in enumerate(perim)}
        for gx in range(1, k):
            for gy in range(1, k):
                u, v = 2.0 * gx / k - 1.0, 2.0 * gy / k - 1.0
                dx, dy = u * math.sqrt(max(0.0, 1.0 - 0.5 * v * v)), v * math.sqrt(max(0.0, 1.0 - 0.5 * u * u))
                grid[(gx, gy)] = bm.verts.new((dx * rx, dy * ry, z_base + dome_dz * math.sqrt(max(0.0, 1.0 - dx * dx - dy * dy))))
        return {(gx, gy): bm.faces.new((grid[(gx, gy + 1)], grid[(gx + 1, gy + 1)], grid[(gx + 1, gy)], grid[(gx, gy)]) if flip else (grid[(gx, gy)], grid[(gx + 1, gy)], grid[(gx + 1, gy + 1)], grid[(gx, gy + 1)])) for gx in range(k) for gy in range(k)}

    build_cap(rings[-1], profile[-1][0] * h, profile[-1][1] + off, profile[-1][2] + off, 0.032 * h + off, False)
    pelvis_faces = build_cap(rings[0], profile[0][0] * h, profile[0][1] + off, profile[0][2] + off, -(0.018 * h + off), True)

    sh_r0, arm_segs = tag_ring["sh_low"], cfg["arm_segments"] + (2 if (bump_shoulder_loops and off == 0.0) else 0)
    ca, sa = math.cos(math.radians(35.0)), math.sin(math.radians(35.0))
    for sgn, col_base in ((1.0, 3 * k - 1), (-1.0, k - 1)):
        hole = [trunk_faces[(sh_r0 + dr, (col_base + dc) % n_ring)] for dr in (0, 1) for dc in (0, 1)]
        sts = [((sgn * (sw + (s / arm_segs) * cfg["arm_length"] * ca), 0.0, 0.79 * h - (s / arm_segs) * cfg["arm_length"] * sa), (0.044 - 0.018 * (s / arm_segs)) * h + off * 0.7, ((0.044 - 0.018 * (s / arm_segs)) * h + off * 0.7) * 0.92) for s in range(1, arm_segs + 1)]
        _extrude_quad_limb(bm, bmesh, Vector, hole, sts, (sgn * ca, 0.0, -sa), (0.0, 0.0, 1.0))

    leg_segs = cfg["leg_segments"]
    leg_slots = ((1.0, (4, 5), (2, 3)), (-1.0, (0, 1), (2, 3))) if k == 6 else ((1.0, (5, 6), (3, 4)), (-1.0, (1, 2), (3, 4)))
    for sgn, gxs, gys in leg_slots:
        hole = [pelvis_faces[(gx, gy)] for gx in gxs for gy in gys]
        sts = [((sgn * hw, -0.095 * h * max(0.0, (s / leg_segs - 0.85) / 0.15), (0.48 - 0.455 * (s / leg_segs)) * h - (off if s == leg_segs else 0.0)), (0.056 - 0.024 * (s / leg_segs)) * h + off * 0.7, ((0.056 - 0.024 * (s / leg_segs)) * h + off * 0.7) * (1.25 if s / leg_segs > 0.88 else 0.95)) for s in range(1, leg_segs + 1)]
        _extrude_quad_limb(bm, bmesh, Vector, hole, sts, (0.0, 0.0, -1.0), (0.0, -1.0, 0.0))

    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    for fn in (bm.verts.index_update, bm.edges.index_update, bm.faces.index_update, bm.normal_update):
        fn()
    non_manifold, non_quads = sum(1 for e in bm.edges if not e.is_manifold), sum(1 for f in bm.faces if len(f.verts) != 4)
    if non_manifold or non_quads:
        raise RuntimeError(f"{name}: topology check failed (non_manifold={non_manifold}, non_quads={non_quads})")

    uv_layer, region_counts = bm.loops.layers.uv.new("UVMap"), {r: 0 for r, _ in CULL_REGIONS_24}
    for face in bm.faces:
        cent = face.calc_center_median()
        rname = _classify_cull_region((cent.x, cent.y, cent.z), h, sw)
        region_counts[rname] += 1
        u0, v0, u1, v1 = atlas_by_name[rname]["uv_rect"]
        for loop, uv in zip(face.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
            loop[uv_layer].uv = uv

    neck_vs, waist_vs = rings[tag_ring["neck_seam"]], rings[tag_ring["waist"]]
    neck_indices, waist_indices = [v.index for v in neck_vs], [v.index for v in waist_vs]
    neck_positions = [list(p) for p in quantize_coords([(v.co.x, v.co.y, v.co.z) for v in neck_vs])]
    neck_normals = [list(n) for n in quantize_coords([(v.normal.x, v.normal.y, v.normal.z) for v in neck_vs])]
    verts_raw = [(v.co.x, v.co.y, v.co.z) for v in bm.verts]
    faces_raw = [tuple(v.index for v in f.verts) for f in bm.faces]
    geom_hash = hash_canonical_mesh(verts_raw, faces_raw)
    mesh_data = bpy.data.meshes.new(name)
    bm.to_mesh(mesh_data)
    bm.free()
    mesh_data.update()
    obj = bpy.data.objects.new(name, mesh_data)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(bpy.data.materials.new(f"{name}_Mat"))
    return {
        "object": obj, "vertex_count": len(mesh_data.vertices), "face_count": len(mesh_data.polygons),
        "tri_count": len(mesh_data.polygons) * 2, "non_manifold_edges": non_manifold, "non_quad_faces": non_quads,
        "geometry_sha256": geom_hash, "neck_indices": neck_indices, "neck_positions": neck_positions,
        "neck_normals": neck_normals, "waist_indices": waist_indices, "region_face_counts": region_counts,
        "bbox_min": [round(min(p[i] for p in verts_raw), 5) for i in range(3)], "bbox_max": [round(max(p[i] for p in verts_raw), 5) for i in range(3)],
    }


def _create_armature_and_bind(bpy: Any, mesh_obj: Any, bone_specs: list[dict[str, Any]], neck_indices: list[int]) -> Any:
    arm_data = bpy.data.armatures.new("CanonicalArmature_v1")
    arm_obj = bpy.data.objects.new("CanonicalArmature_v1", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    created: dict[str, Any] = {}
    for s in bone_specs:
        eb = arm_data.edit_bones.new(s["name"])
        eb.head, eb.tail, eb.use_deform = tuple(s["head"]), tuple(s["tail"]), True
        created[s["name"]] = eb
    for s in bone_specs:
        if s["parent"] is not None:
            created[s["name"]].parent = created[s["parent"]]
            created[s["name"]].use_connect = bool(s["use_connect"])
    bpy.ops.object.mode_set(mode="OBJECT")
    vgroups = {s["name"]: mesh_obj.vertex_groups.new(name=s["name"]) for s in bone_specs}
    mesh_obj.vertex_groups.new(name="neck_seam_v1").add(neck_indices, 1.0, "REPLACE")
    skin_bones = [(s["name"], 0.5 * (s["head"][0] + s["tail"][0]), 0.5 * (s["head"][1] + s["tail"][1]), 0.5 * (s["head"][2] + s["tail"][2])) for s in bone_specs if s["name"] != "root" and "Twist" not in s["name"]]
    for v in mesh_obj.data.vertices:
        top = sorted(((v.co.x - mx) ** 2 + (v.co.y - my) ** 2 + (v.co.z - mz) ** 2, bn) for bn, mx, my, mz in skin_bones)[:4]
        inv = [1.0 / (d + 1e-4) for d, _ in top]
        total = sum(inv)
        for w, (_, bn) in zip(inv, top):
            vgroups[bn].add([v.index], w / total, "REPLACE")
    mesh_obj.modifiers.new("Armature", "ARMATURE").object = arm_obj
    return arm_obj


def _shape_delta(kname: str, x: float, y: float, z: float, h: float) -> tuple[float, float, float]:
    zf = z / h
    gauss = {"body_waist_width": (0.595, 0.045, 0.12, 0.10), "body_hip_width": (0.530, 0.045, 0.14, 0.08), "body_neck_width": (0.845, 0.025, 0.10, 0.10)}
    if kname in gauss:
        zc, sig, sx, sy = gauss[kname]
        w = math.exp(-((zf - zc) / sig) ** 2)
        return (x * sx * w, y * sy * w, 0.0)
    if kname == "body_bust_size" and y < 0.0:
        return (0.0, -0.025 * h * math.exp(-((zf - 0.72) / 0.045) ** 2), 0.0)
    arkit = {
        "eyeBlinkLeft": (0.005, 1.0, 0.92, 0.96, 0.0, 0.0, -0.006),
        "eyeBlinkRight": (-1.0, -0.005, 0.92, 0.96, 0.0, 0.0, -0.006),
        "jawOpen": (-1.0, 1.0, 0.875, 0.915, 0.0, 0.004, -0.014),
        "mouthSmileLeft": (0.005, 1.0, 0.89, 0.925, 0.006, 0.0, 0.005),
        "mouthSmileRight": (-1.0, -0.005, 0.89, 0.925, -0.006, 0.0, 0.005),
    }
    if kname in arkit and y < 0.0:
        x0, x1, z0, z1, dx, dy, dz = arkit[kname]
        if x0 <= x <= x1 and z0 <= zf <= z1:
            return (dx * h, dy * h, dz * h)
    return (0.0, 0.0, 0.0)


def _add_shape_keys(mesh_obj: Any, cfg: dict[str, Any]) -> list[str]:
    h, keys = cfg["height_m"], list(BODY_SHAPE_KEYS + ARKIT_FIXTURE_KEYS)
    mesh_obj.shape_key_add(name="Basis", from_mix=False)
    for kname in keys:
        sk = mesh_obj.shape_key_add(name=kname, from_mix=False)
        for v_idx, v in enumerate(mesh_obj.data.vertices):
            dx, dy, dz = _shape_delta(kname, v.co.x, v.co.y, v.co.z, h)
            sk.data[v_idx].co = (v.co.x + dx, v.co.y + dy, v.co.z + dz)
    return keys


def _build_in_blender(out_dir: Path, archetype: str, base_version: str, bump_shoulder_loops: bool) -> dict[str, Any]:
    import bmesh
    import bpy
    from mathutils import Vector

    cfg, h = ARCHETYPES[archetype], ARCHETYPES[archetype]["height_m"]
    out_dir.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    atlas, bone_specs = build_cull_atlas_metadata(), build_bone_specs(cfg)
    atlas_map = {i["name"]: i for i in atlas}
    body = _build_mannequin_object(bpy, bmesh, Vector, f"BaseBody_{archetype}", cfg, bump_shoulder_loops, 0.0, atlas_map)
    cage = _build_mannequin_object(bpy, bmesh, Vector, "CanonicalCage_v1", cfg, False, 0.032, atlas_map)
    arm_obj = _create_armature_and_bind(bpy, body["object"], bone_specs, body["neck_indices"])
    shape_keys = _add_shape_keys(body["object"], cfg)
    stem = f"base_mesh_{archetype}_v{base_version}"
    blend_path, glb_path, sidecar_path = (out_dir / f"{stem}.blend").resolve(), (out_dir / f"{stem}.glb").resolve(), (out_dir / "canonical_domain_v1.json").resolve()
    write_checked(bpy.ops.wm.save_as_mainfile, blend_path)
    bpy.ops.object.select_all(action="DESELECT")
    for o in (arm_obj, body["object"]):
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    write_checked(bpy.ops.export_scene.gltf, glb_path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False, export_texcoords=True, export_normals=True, export_materials="EXPORT", export_skins=True, export_def_bones=True, export_morph=True, export_morph_normal=True, export_animations=False)
    for item in atlas:
        item["face_count"] = body["region_face_counts"][item["name"]]
    sidecar = {
        "schema_version": "1.0.0", "domain_id": "CanonicalDomain_v1", "archetype": archetype, "base_version": base_version,
        "bump_shoulder_loops": bool(bump_shoulder_loops), "artifacts": {"blend": blend_path.name, "glb": glb_path.name},
        "mesh_metrics": {k: body[k] for k in ("vertex_count", "face_count", "tri_count", "non_manifold_edges", "non_quad_faces", "geometry_sha256")},
        "armature": {"name": arm_obj.name, "core_bone_count": 56, "twist_bone_count": len(TWIST_BONE_NAMES), "deform_bone_count": len(bone_specs), "twist_bones": list(TWIST_BONE_NAMES), "bones": bone_specs},
        "neck_seam_v1": {"ring_vertex_count": len(body["neck_indices"]), "winding": "clockwise_top_down", "vertex_indices": body["neck_indices"], "positions": body["neck_positions"], "welded_normals": body["neck_normals"], "tolerances": {"max_position_delta_m": 1e-5, "min_normal_dot": 0.99995, "max_weight_linf_delta": 1e-5, "min_uv_dilation_px": 16, "max_grazing_luminance_delta_pct": 1.5, "shared_skin_lut_required": True}},
        "uv_atlas_4k": UV_QUADRANTS_4K, "body_cull_regions_24": atlas,
        "shape_keys": {"body_customization": list(BODY_SHAPE_KEYS), "arkit_fixtures": list(ARKIT_FIXTURE_KEYS), "all": shape_keys},
        "canonical_cage_v1": {"object_name": "CanonicalCage_v1", "vertex_count": cage["vertex_count"], "face_count": cage["face_count"], "non_manifold_edges": cage["non_manifold_edges"], "geometry_sha256": cage["geometry_sha256"], "bbox_min": cage["bbox_min"], "bbox_max": cage["bbox_max"]},
        "humanoit_adapter": {"gauges_vertex_offset": HUMANOIT_GAUGES_VERTEX_OFFSET, "body": {"anchor": {"bone": "hips", "position": [0.0, 0.0, round(0.51 * h, 5)], "waist_z": round(0.595 * h, 5), "neck_z": round(0.840 * h, 5)}, "regions": {i["name"]: {"region_id": i["region_id"], "face_count": i["face_count"]} for i in atlas}, "waist_loop_indices": body["waist_indices"]}},
        "collision_capsules": build_collision_capsules(bone_specs, cfg),
    }
    sidecar_path.write_text(json.dumps(sidecar, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")
    return sidecar


def build_canonical_base(out_dir: Path | str, archetype: str = "stylized_anime_vrm", base_version: str = "1.0.0", bump_shoulder_loops: bool = False, blender_bin: Path | str | None = None) -> dict[str, Any]:
    if archetype not in ARCHETYPES:
        raise ValueError(f"Unknown archetype {archetype!r}; expected one of {tuple(ARCHETYPES.keys())}")
    target_dir = Path(out_dir).resolve()
    try:
        import bpy as _bpy  # WHY(platform): Detect in-process Blender runtime without requiring bpy on headless Linux CI.
        _ = _bpy
        return _build_in_blender(target_dir, archetype, base_version, bump_shoulder_loops)
    except ImportError:
        resolved = resolve_blender_binary(Path(blender_bin) if blender_bin is not None else None)
    if resolved is None:
        raise FileNotFoundError("Blender 5.2+ binary not found via blender_bin, BLENDER_BIN, or PATH")
    cmd = [str(resolved), "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(Path(__file__).resolve()), "--", "--out-dir", str(target_dir), "--archetype", archetype, "--base-version", base_version] + (["--bump-shoulder-loops"] if bump_shoulder_loops else [])
    sidecar = target_dir / "canonical_domain_v1.json"
    before = output_stamp(sidecar)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Blender canonical base build failed ({proc.returncode}): {proc.stderr or proc.stdout}")
    require_updated(sidecar, before)
    return json.loads(sidecar.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    raw = sys.argv[1:] if argv is None else argv
    if "--" in raw:
        raw = raw[raw.index("--") + 1 :]
    p = argparse.ArgumentParser(prog="canonical_base_fixture")
    for opt, kw in (("--out-dir", {"required": True}), ("--archetype", {"default": "stylized_anime_vrm", "choices": tuple(ARCHETYPES.keys())}), ("--base-version", {"default": "1.0.0"}), ("--bump-shoulder-loops", {"action": "store_true"}), ("--blender-bin", {"default": None})):
        p.add_argument(opt, **kw)
    args = p.parse_args(raw)
    res = build_canonical_base(args.out_dir, args.archetype, args.base_version, args.bump_shoulder_loops, args.blender_bin)
    print(json.dumps({"archetype": res["archetype"], "base_version": res["base_version"], "geometry_sha256": res["mesh_metrics"]["geometry_sha256"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
