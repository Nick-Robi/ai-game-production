from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
from typing import Any, Mapping, Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.character_retopo_pipeline import resolve_blender_binary
from scripts.modular_garment_worker import (
    MAX_SKIN_INFLUENCES,
    PLEAT_MAX_DIHEDRAL_DEG,
    RIGID_MAX_DIHEDRAL_DEG,
    RIGID_MAX_STRETCH_PCT,
    Vec3,
    _tri_normal_area,
    _triangulate_faces,
    _vadd,
    _vdot,
    _vmul,
    _vsub,
    apply_rigid_rivet_morph,
    bake_eroded_body_cull_mask,
    closest_point_on_triangle,
    compute_green_coordinates,
    compute_vertex_normals,
    deform_with_green_coordinates,
    measure_dihedral_angles_deg,
    measure_rigid_isometry,
    transfer_skin_weights_barycentric,
)
from scripts.pipeline_dag_cache import hash_canonical_mesh


def _as_vec3_list(raw: Sequence[Sequence[float]]) -> list[Vec3]:
    return [(float(v[0]), float(v[1]), float(v[2])) for v in raw]


def _as_face_list(raw: Sequence[Sequence[int]]) -> list[tuple[int, ...]]:
    return [tuple(int(i) for i in f) for f in raw]


def _nearest_surface_sample(pt: Vec3, verts: Sequence[Vec3], tris: Sequence[tuple[int, int, int]], vnormals: Sequence[Vec3]) -> tuple[Vec3, Vec3, float]:
    best_d = float("inf")
    best_q: Vec3 = verts[0]
    best_n: Vec3 = (0.0, 0.0, 1.0)
    for i0, i1, i2 in tris:
        q, uvw, d = closest_point_on_triangle(pt, verts[i0], verts[i1], verts[i2])
        if d < best_d:
            best_d = d
            best_q = q
            nx = uvw[0] * vnormals[i0][0] + uvw[1] * vnormals[i1][0] + uvw[2] * vnormals[i2][0]
            ny = uvw[0] * vnormals[i0][1] + uvw[1] * vnormals[i1][1] + uvw[2] * vnormals[i2][1]
            nz = uvw[0] * vnormals[i0][2] + uvw[1] * vnormals[i1][2] + uvw[2] * vnormals[i2][2]
            mag = math.sqrt(nx * nx + ny * ny + nz * nz)
            best_n = (nx / mag, ny / mag, nz / mag) if mag > 1e-12 else _tri_normal_area(verts[i0], verts[i1], verts[i2])[0]
    signed_d = _vdot(_vsub(pt, best_q), best_n)
    return best_q, best_n, signed_d


def compute_surface_clearance_mm(garment_verts: Sequence[Vec3], base_verts: Sequence[Vec3], base_faces: Sequence[Sequence[int]]) -> tuple[float, list[tuple[Vec3, Vec3, float]]]:
    tris = _triangulate_faces(base_faces)
    vnormals = compute_vertex_normals(base_verts, base_faces)
    samples = [_nearest_surface_sample(v, base_verts, tris, vnormals) for v in garment_verts]
    min_mm = min((s[2] * 1000.0 for s in samples), default=0.0)
    return min_mm, samples


def enforce_min_clearance(
    garment_verts: Sequence[Vec3],
    base_verts: Sequence[Vec3],
    base_faces: Sequence[Sequence[int]],
    min_clearance_mm: float = 1.5,
) -> tuple[list[Vec3], float]:
    target_m = float(min_clearance_mm) * 1e-3
    cur = list(garment_verts)
    final_mm = 0.0
    for _ in range(4):
        final_mm, samples = compute_surface_clearance_mm(cur, base_verts, base_faces)
        if final_mm >= min_clearance_mm:
            return cur, final_mm
        cur = [_vadd(v, _vmul(n, (target_m + 1e-4) - sd)) if sd < target_m else v for v, (_, n, sd) in zip(cur, samples)]
    final_mm, _ = compute_surface_clearance_mm(cur, base_verts, base_faces)
    return cur, final_mm


def _refit_cage_to_base(
    cage_v0: Sequence[Vec3],
    base_v0: Sequence[Vec3],
    base_f0: Sequence[Sequence[int]],
    base_v1: Sequence[Vec3],
    base_f1: Sequence[Sequence[int]],
) -> list[Vec3]:
    t0, t1 = _triangulate_faces(base_f0), _triangulate_faces(base_f1)
    n0, n1 = compute_vertex_normals(base_v0, base_f0), compute_vertex_normals(base_v1, base_f1)
    out: list[Vec3] = []
    for cv in cage_v0:
        q0, sn0, sd0 = _nearest_surface_sample(cv, base_v0, t0, n0)
        q1, sn1, _ = _nearest_surface_sample(q0, base_v1, t1, n1)
        shift = _vsub(q1, q0)
        normal_delta = _vmul(_vsub(sn1, sn0), max(0.0, sd0))
        out.append(_vadd(_vadd(cv, shift), normal_delta))
    return out


def _build_default_skin_weights(verts: Sequence[Vec3]) -> list[dict[str, float]]:
    return [{"spine": 0.5, "chest": 0.5} if v[2] >= 0.0 else {"hips": 1.0} for v in verts]


def _enclose_cage_pair(
    garment_verts: Sequence[Vec3],
    cage_v0: Sequence[Vec3],
    cage_v1: Sequence[Vec3],
    cage_faces: Sequence[Sequence[int]],
    margin_m: float = 0.03,
) -> tuple[list[Vec3], list[Vec3]]:
    _, samples = compute_surface_clearance_mm(garment_verts, cage_v0, cage_faces)
    max_sd = max((s[2] for s in samples), default=-margin_m)
    if max_sd <= -0.01:
        return list(cage_v0), list(cage_v1)
    inflate_m = max_sd + margin_m
    n0 = compute_vertex_normals(cage_v0, cage_faces)
    n1 = compute_vertex_normals(cage_v1, cage_faces)
    c0_out = [_vadd(v, _vmul(n, inflate_m)) for v, n in zip(cage_v0, n0)]
    c1_out = [_vadd(v, _vmul(n, inflate_m)) for v, n in zip(cage_v1, n1)]
    return c0_out, c1_out


def migrate_garment_to_base_version(
    garment: Mapping[str, Any],
    base_v0: Mapping[str, Any],
    base_v1: Mapping[str, Any],
    *,
    target_clearance_mm: float = 1.5,
    out_dir: Path | str | None = None,
    erode_px: int | None = None,
    max_pleat_drift_deg: float = PLEAT_MAX_DIHEDRAL_DEG,
) -> dict[str, Any]:
    g_verts = _as_vec3_list(garment["vertices"])
    g_faces = _as_face_list(garment["faces"])
    g_tris = _triangulate_faces(g_faces)
    b0_verts, b0_faces = _as_vec3_list(base_v0["vertices"]), _as_face_list(base_v0["faces"])
    b1_verts, b1_faces = _as_vec3_list(base_v1["vertices"]), _as_face_list(base_v1["faces"])
    cage_v0 = _as_vec3_list(base_v0["cage_vertices"])
    cage_faces = _as_face_list(base_v0["cage_faces"])
    if "cage_vertices" in base_v1 and len(base_v1["cage_vertices"]) == len(cage_v0):
        cage_v1 = _as_vec3_list(base_v1["cage_vertices"])
    else:
        cage_v1 = _refit_cage_to_base(cage_v0, b0_verts, b0_faces, b1_verts, b1_faces)

    enc_c0, enc_c1 = _enclose_cage_pair(g_verts, cage_v0, cage_v1, cage_faces)
    gc = compute_green_coordinates(g_verts, enc_c0, cage_faces)
    warped_verts = deform_with_green_coordinates(gc, enc_c1)
    migrated_verts, min_clearance_mm = enforce_min_clearance(warped_verts, b1_verts, b1_faces, min_clearance_mm=target_clearance_mm)

    ang0 = measure_dihedral_angles_deg(g_verts, g_faces)
    ang1 = measure_dihedral_angles_deg(migrated_verts, g_faces)
    drifts = [abs(ang1[e] - ang0[e]) for e in ang0 if e in ang1]
    mean_pleat_drift = (sum(drifts) / len(drifts)) if drifts else 0.0
    max_pleat_drift = max(drifts, default=0.0)

    b1_weights = base_v1.get("skin_weights") or _build_default_skin_weights(b1_verts)
    migrated_weights = transfer_skin_weights_barycentric(migrated_verts, b1_verts, b1_faces, b1_weights, max_influences=MAX_SKIN_INFLUENCES)
    max_inf = max((len(w) for w in migrated_weights), default=0)
    norm_err = max((abs(sum(w.values()) - 1.0) for w in migrated_weights), default=0.0)

    max_rigid_stretch = 0.0
    max_rigid_dihedral = 0.0
    migrated_hardware: list[dict[str, Any]] = []
    for hw in garment.get("rigid_hardware", ()):
        hw_verts = _as_vec3_list(hw["vertices"])
        hw_faces = _as_face_list(hw["faces"])
        ti = int(hw["anchor_triangle_index"])
        uvw = (float(hw["barycentric_uvw"][0]), float(hw["barycentric_uvw"][1]), float(hw["barycentric_uvw"][2]))
        i0, i1, i2 = g_tris[ti]
        tri_rest = (g_verts[i0], g_verts[i1], g_verts[i2])
        tri_def = (migrated_verts[i0], migrated_verts[i1], migrated_verts[i2])
        hw_migrated = apply_rigid_rivet_morph(hw_verts, tri_rest, tri_def, uvw)
        iso = measure_rigid_isometry(hw_verts, hw_migrated, hw_faces)
        max_rigid_stretch = max(max_rigid_stretch, float(iso["max_edge_stretch_pct"]))
        max_rigid_dihedral = max(max_rigid_dihedral, float(iso["max_dihedral_drift_deg"]))
        single_bone = str(hw.get("single_bone", "chest"))
        migrated_hardware.append({
            "id": str(hw.get("id", f"hardware_{len(migrated_hardware)}")),
            "anchor_triangle_index": ti,
            "barycentric_uvw": list(uvw),
            "single_bone": single_bone,
            "vertices": [list(v) for v in hw_migrated],
            "faces": [list(f) for f in hw_faces],
            "skin_weights": [{single_bone: 1.0} for _ in hw_migrated],
            "isometry": iso,
        })

    cull_regions = [str(r) for r in garment.get("body_cull_regions", ())]
    eff_erode = int(erode_px if erode_px is not None else garment.get("erode_px", 3))
    cull_png = (Path(out_dir) / "body_cull_mask_migrated.png") if out_dir is not None else None
    cull_meta: dict[str, Any] | None = None
    uv_preserved = True
    if cull_regions:
        cull_meta = bake_eroded_body_cull_mask(cull_regions, cull_png, width=128, height=128, erode_px=eff_erode)
        prev_mask = garment.get("body_cull_bitmask_32")
        if prev_mask is not None and int(prev_mask) != int(cull_meta["bitmask_32"]):
            uv_preserved = False

    errors: list[str] = []
    if max_pleat_drift > max_pleat_drift_deg:
        errors.append(f"max_pleat_drift_deg {max_pleat_drift:.4f} exceeds {max_pleat_drift_deg:.4f}")
    if max_rigid_stretch > RIGID_MAX_STRETCH_PCT:
        errors.append(f"max_rigid_stretch_pct {max_rigid_stretch:.4f} exceeds {RIGID_MAX_STRETCH_PCT:.4f}")
    if max_rigid_dihedral > RIGID_MAX_DIHEDRAL_DEG:
        errors.append(f"max_rigid_dihedral_drift_deg {max_rigid_dihedral:.4f} exceeds {RIGID_MAX_DIHEDRAL_DEG:.4f}")
    if min_clearance_mm < target_clearance_mm - 1e-4:
        errors.append(f"min_clearance_mm {min_clearance_mm:.4f} below {target_clearance_mm:.4f}")
    if max_inf > MAX_SKIN_INFLUENCES or norm_err > 1e-4:
        errors.append(f"skin weight contract violated (max_influences={max_inf}, norm_err={norm_err:.6f})")
    if not uv_preserved:
        errors.append("UV body-cull bitmask was not preserved across base-mesh migration")

    migrated_garment = {
        "garment_id": str(garment.get("garment_id", "garment")),
        "base_mesh_version": str(base_v1.get("base_version", "1.1.0")),
        "vertices": [[round(c, 6) for c in v] for v in migrated_verts],
        "faces": [list(f) for f in g_faces],
        "skin_weights": migrated_weights,
        "rigid_hardware": migrated_hardware,
        "body_cull_regions": cull_regions,
        "body_cull_mask": cull_meta,
    }
    report: dict[str, Any] = {
        "schema_version": "1.0.0",
        "from_version": str(base_v0.get("base_version", "1.0.0")),
        "to_version": str(base_v1.get("base_version", "1.1.0")),
        "base_v0_topology": {"vertices": len(b0_verts), "faces": len(b0_faces)},
        "base_v1_topology": {"vertices": len(b1_verts), "faces": len(b1_faces)},
        "garment_hash_before": hash_canonical_mesh(g_verts, g_faces),
        "garment_hash_after": hash_canonical_mesh(migrated_verts, g_faces),
        "mean_pleat_drift_deg": round(mean_pleat_drift, 6),
        "max_pleat_drift_deg": round(max_pleat_drift, 6),
        "max_rigid_stretch_pct": round(max_rigid_stretch, 6),
        "max_rigid_dihedral_drift_deg": round(max_rigid_dihedral, 6),
        "min_clearance_mm": round(min_clearance_mm, 6),
        "max_skin_influences": max_inf,
        "skin_weight_norm_error": round(norm_err, 8),
        "uv_cull_mask_preserved": uv_preserved,
        "body_cull_mask": cull_meta,
        "errors": errors,
        "valid": len(errors) == 0,
        "migrated_garment": migrated_garment,
    }
    if out_dir is not None:
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        (out_path / "migrated_garment.json").write_text(json.dumps(migrated_garment, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        summary = {k: v for k, v in report.items() if k != "migrated_garment"}
        (out_path / "migration_report.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def _extract_blender_base_payload(blend_path: Path, body_prefix: str = "BaseBody_", cage_name: str = "CanonicalCage_v1") -> dict[str, Any]:
    import bpy

    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    body = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(body_prefix))
    cage = bpy.data.objects[cage_name]
    vgroups = {vg.index: vg.name for vg in body.vertex_groups}
    skin_weights: list[dict[str, float]] = []
    for v in body.data.vertices:
        row = {vgroups[g.group]: float(g.weight) for g in v.groups if g.group in vgroups and vgroups[g.group] != "neck_seam_v1" and g.weight > 0.0}
        total = sum(row.values())
        skin_weights.append({k: w / total for k, w in row.items()} if total > 0.0 else {"hips": 1.0})
    return {
        "object_name": body.name,
        "vertices": [(v.co.x, v.co.y, v.co.z) for v in body.data.vertices],
        "faces": [tuple(p.vertices) for p in body.data.polygons],
        "cage_vertices": [(v.co.x, v.co.y, v.co.z) for v in cage.data.vertices],
        "cage_faces": [tuple(p.vertices) for p in cage.data.polygons],
        "skin_weights": skin_weights,
    }


def migrate_garment_between_blends(
    garment: Mapping[str, Any],
    blend_v0: Path | str,
    blend_v1: Path | str,
    *,
    out_dir: Path | str,
    target_clearance_mm: float = 1.5,
    erode_px: int = 3,
    blender_bin: Path | str | None = None,
) -> dict[str, Any]:
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)
    try:
        import bpy as _bpy
        _ = _bpy
        b0 = _extract_blender_base_payload(Path(blend_v0).resolve())
        b0["base_version"] = "1.0.0"
        b1 = _extract_blender_base_payload(Path(blend_v1).resolve())
        b1["base_version"] = "1.1.0"
        return migrate_garment_to_base_version(garment, b0, b1, target_clearance_mm=target_clearance_mm, out_dir=out_path, erode_px=erode_px)
    except ImportError:
        resolved = resolve_blender_binary(Path(blender_bin) if blender_bin is not None else None)
    if resolved is None:
        raise FileNotFoundError("Blender 5.2+ binary not found via blender_bin, BLENDER_BIN, or PATH")
    garment_json = out_path / "_garment_input.json"
    garment_json.write_text(json.dumps(dict(garment), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    cmd = [
        str(resolved), "--background", "--factory-startup", "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()), "--", "migrate",
        "--garment", str(garment_json), "--base-v0", str(Path(blend_v0).resolve()),
        "--base-v1", str(Path(blend_v1).resolve()), "--out-dir", str(out_path),
        "--target-clearance-mm", str(target_clearance_mm), "--erode-px", str(erode_px),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Blender garment migration failed ({proc.returncode}): {proc.stderr or proc.stdout}")
    return json.loads((out_path / "migration_report.json").read_text(encoding="utf-8"))


def _load_base_arg(path: Path, default_version: str) -> dict[str, Any]:
    if path.suffix.lower() == ".blend":
        data = _extract_blender_base_payload(path)
        data["base_version"] = default_version
        return data
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("base_version", default_version)
    return data


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if "--" in raw:
        raw = raw[raw.index("--") + 1 :]
    parser = argparse.ArgumentParser(prog="migrate_garments_to_base")
    sub = parser.add_subparsers(dest="command", required=True)
    mig = sub.add_parser("migrate")
    mig.add_argument("--garment", required=True, type=Path)
    mig.add_argument("--base-v0", required=True, type=Path)
    mig.add_argument("--base-v1", required=True, type=Path)
    mig.add_argument("--out-dir", required=True, type=Path)
    mig.add_argument("--target-clearance-mm", type=float, default=1.5)
    mig.add_argument("--erode-px", type=int, default=3)
    mig.add_argument("--blender-bin", default=None)
    args = parser.parse_args(raw)
    garment_data = json.loads(args.garment.read_text(encoding="utf-8"))
    if args.base_v0.suffix.lower() == ".blend" or args.base_v1.suffix.lower() == ".blend":
        report = migrate_garment_between_blends(
            garment_data, args.base_v0, args.base_v1,
            out_dir=args.out_dir, target_clearance_mm=args.target_clearance_mm,
            erode_px=args.erode_px, blender_bin=args.blender_bin,
        )
    else:
        b0 = _load_base_arg(args.base_v0, "1.0.0")
        b1 = _load_base_arg(args.base_v1, "1.1.0")
        report = migrate_garment_to_base_version(
            garment_data, b0, b1,
            target_clearance_mm=args.target_clearance_mm, out_dir=args.out_dir, erode_px=args.erode_px,
        )
    summary = {k: v for k, v in report.items() if k != "migrated_garment"}
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
