from __future__ import annotations

from collections import defaultdict, deque
import math
from pathlib import Path
from typing import Any

from scripts.asset_kit_transforms import _compute_node_world_matrices, _mat4_transform_point
from scripts import rig_pipeline as rp

GLTFPACK_QUANT_BITS = 14
GLTFPACK_WELD_M = 0.0017
GLTFPACK_NEAR_M = 0.0032
GLTFPACK_GAP_M = 0.0046
GLTFPACK_SINK_M = 0.0012


def _iter_gltf_primitives(path: Path) -> tuple[dict[str, Any], list[bytes], list[tuple[str, dict[str, Any], list[float] | None]]]:
    doc, buffers = rp.load_gltf_container(path)
    nodes, meshes, world_mats = doc.get("nodes") or [], doc.get("meshes") or [], _compute_node_world_matrices(doc)
    items: list[tuple[str, dict[str, Any], list[float] | None]] = []
    mesh_nodes = [i for i, nd in enumerate(nodes) if isinstance(nd.get("mesh"), int)]
    if mesh_nodes:
        for n_idx in mesh_nodes:
            m_idx = nodes[n_idx]["mesh"]
            if 0 <= m_idx < len(meshes):
                base = str(nodes[n_idx].get("name") or meshes[m_idx].get("name") or f"node_{n_idx}")
                items.extend((f"{base}[{p_idx}]" if p_idx else base, prim, world_mats[n_idx]) for p_idx, prim in enumerate(meshes[m_idx].get("primitives") or []))
    else:
        for m_idx, mesh in enumerate(meshes):
            base = str(mesh.get("name") or f"mesh_{m_idx}")
            items.extend((f"{base}[{p_idx}]" if p_idx else base, prim, None) for p_idx, prim in enumerate(mesh.get("primitives") or []))
    return doc, buffers, items


def _normalize_solids(source: Path | list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if isinstance(source, Path):
        doc, buffers, prims = _iter_gltf_primitives(source)
        for label, prim, wm in prims:
            pos_idx = (prim.get("attributes") or {}).get("POSITION")
            verts = rp.read_accessor(doc, buffers, pos_idx) if isinstance(pos_idx, int) else []
            if not verts:
                continue
            pts = [_mat4_transform_point(wm, (float(v[0]), float(v[1]), float(v[2]))) if wm is not None else (float(v[0]), float(v[1]), float(v[2])) for v in verts]
            out.append({"name": label, "min": tuple(min(p[c] for p in pts) for c in range(3)), "max": tuple(max(p[c] for p in pts) for c in range(3))})
        return out
    for idx, item in enumerate(source):
        name = str(item.get("name") or f"solid_{idx}")
        if "min" in item and "max" in item:
            lo, hi = tuple(float(c) for c in item["min"]), tuple(float(c) for c in item["max"])
        else:
            verts = item.get("vertices") or []
            if not verts:
                continue
            lo, hi = tuple(min(float(v[c]) for v in verts) for c in range(3)), tuple(max(float(v[c]) for v in verts) for c in range(3))
        out.append({"name": name, "min": lo, "max": hi})
    return out


def check_gltfpack_quantization_weld(
    source: Path | list[dict[str, Any]],
    *,
    weld_m: float = GLTFPACK_WELD_M,
    near_m: float = GLTFPACK_NEAR_M,
    gap_m: float = GLTFPACK_GAP_M,
    quant_bits: int = GLTFPACK_QUANT_BITS,
    sink_m: float = GLTFPACK_SINK_M,
) -> dict[str, Any]:
    # WHY(spec): glTF 2.0 KHR_mesh_quantization 14-bit grid (16383 steps) welds solids closer than 1.7 mm.
    try:
        boxes = _normalize_solids(source)
    except Exception as exc:
        return {"valid": False, "errors": [f"Failed to read solids: {exc}"], "warnings": [], "metrics": {}, "findings": []}
    if not boxes:
        return {"valid": False, "errors": ["No solid geometry bounds found for quantization weld check"], "warnings": [], "metrics": {}, "findings": []}

    max_extent = max(max(b["max"][c] for b in boxes) - min(b["min"][c] for b in boxes) for c in range(3))
    quant_step_m = max_extent / float(max(1, (1 << quant_bits) - 1))
    eff_weld_m = max(weld_m, quant_step_m)
    errors, warnings, findings = [], [], []
    weld_risk = touch_only = near_pairs = pairs = 0
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            pairs += 1
            gaps = [max(0.0, a["min"][c] - b["max"][c], b["min"][c] - a["max"][c]) for c in range(3)]
            overlaps = [min(a["max"][c], b["max"][c]) - max(a["min"][c], b["min"][c]) for c in range(3)]
            sep_m = math.sqrt(gaps[0] * gaps[0] + gaps[1] * gaps[1] + gaps[2] * gaps[2])
            if sep_m == 0.0:
                min_ov = min(overlaps)
                if min_ov < sink_m:
                    touch_only += 1
                    findings.append({"a": a["name"], "b": b["name"], "status": "touch_only", "separation_mm": 0.0, "overlap_mm": round(min_ov * 1000.0, 3)})
                    errors.append(f"{a['name']} <-> {b['name']}: touch-only contact ({min_ov * 1000.0:.2f} mm < {sink_m * 1000.0:.2f} mm sink) cracks/welds under {quant_bits}-bit quantization")
            elif sep_m < eff_weld_m:
                weld_risk += 1
                findings.append({"a": a["name"], "b": b["name"], "status": "weld_risk", "separation_mm": round(sep_m * 1000.0, 3)})
                errors.append(f"{a['name']} <-> {b['name']}: separation {sep_m * 1000.0:.2f} mm < {eff_weld_m * 1000.0:.2f} mm {quant_bits}-bit weld floor")
            elif sep_m < near_m:
                near_pairs += 1
                findings.append({"a": a["name"], "b": b["name"], "status": "near_flush", "separation_mm": round(sep_m * 1000.0, 3)})
                warnings.append(f"{a['name']} <-> {b['name']}: separation {sep_m * 1000.0:.2f} mm < NEAR {near_m * 1000.0:.2f} mm (settle to GAP {gap_m * 1000.0:.2f} mm)")
            elif sep_m < gap_m:
                findings.append({"a": a["name"], "b": b["name"], "status": "below_gap", "separation_mm": round(sep_m * 1000.0, 3)})
                warnings.append(f"{a['name']} <-> {b['name']}: separation {sep_m * 1000.0:.2f} mm < target GAP {gap_m * 1000.0:.2f} mm")
    return {
        "valid": len(errors) == 0, "errors": errors, "warnings": warnings, "findings": findings,
        "metrics": {
            "solids": len(boxes), "pairs_checked": pairs, "weld_risk_pairs": weld_risk, "touch_only_pairs": touch_only,
            "near_pairs": near_pairs, "quant_step_mm": round(quant_step_m * 1000.0, 4),
            "weld_floor_mm": round(eff_weld_m * 1000.0, 3), "near_mm": round(near_m * 1000.0, 3), "gap_mm": round(gap_m * 1000.0, 3),
        },
    }


def _extract_triangles(source: Path | dict[str, Any] | list[tuple[float, float, float]], triangles: list[tuple[int, int, int]] | None) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    if not isinstance(source, Path):
        if isinstance(source, dict):
            return [(float(v[0]), float(v[1]), float(v[2])) for v in source.get("vertices") or []], [(int(t[0]), int(t[1]), int(t[2])) for t in source.get("triangles") or []]
        return [(float(v[0]), float(v[1]), float(v[2])) for v in source], [(int(t[0]), int(t[1]), int(t[2])) for t in (triangles or [])]
    doc, buffers, prims = _iter_gltf_primitives(source)
    verts_out: list[tuple[float, float, float]] = []
    tris_out: list[tuple[int, int, int]] = []
    for _label, prim, wm in prims:
        pos_idx = (prim.get("attributes") or {}).get("POSITION")
        if not isinstance(pos_idx, int):
            continue
        raw_verts = rp.read_accessor(doc, buffers, pos_idx)
        base = len(verts_out)
        verts_out.extend(_mat4_transform_point(wm, (float(v[0]), float(v[1]), float(v[2]))) if wm is not None else (float(v[0]), float(v[1]), float(v[2])) for v in raw_verts)
        idx_acc = prim.get("indices")
        indices = [int(x[0]) for x in rp.read_accessor(doc, buffers, idx_acc)] if isinstance(idx_acc, int) else list(range(len(raw_verts)))
        mode = prim.get("mode", 4)
        if mode == 4:
            tris_out.extend((base + indices[k], base + indices[k + 1], base + indices[k + 2]) for k in range(0, len(indices) - 2, 3))
        elif mode == 5:
            tris_out.extend(((base + indices[k], base + indices[k + 1], base + indices[k + 2]) if k % 2 == 0 else (base + indices[k], base + indices[k + 2], base + indices[k + 1])) for k in range(len(indices) - 2))
        elif mode == 6:
            tris_out.extend((base + indices[0], base + indices[k], base + indices[k + 1]) for k in range(1, len(indices) - 1))
    return verts_out, tris_out


def check_shell_winding_consistency(
    source: Path | dict[str, Any] | list[tuple[float, float, float]],
    triangles: list[tuple[int, int, int]] | None = None,
    *,
    weld_eps: float = 1e-5,
) -> dict[str, Any]:
    try:
        raw_verts, raw_tris = _extract_triangles(source, triangles)
    except Exception as exc:
        return {"valid": False, "errors": [f"Failed to load mesh triangles: {exc}"], "warnings": [], "metrics": {}, "shells": []}

    inv_eps, key_to_id, welded, faces = 1.0 / max(weld_eps, 1e-12), {}, [], []
    for a, b, c in raw_tris:
        if not (0 <= a < len(raw_verts) and 0 <= b < len(raw_verts) and 0 <= c < len(raw_verts)):
            continue
        mapped = []
        for idx in (a, b, c):
            vx, vy, vz = raw_verts[idx]
            key = (round(vx * inv_eps), round(vy * inv_eps), round(vz * inv_eps))
            if (vid := key_to_id.get(key)) is None:
                vid = len(welded)
                key_to_id[key] = vid
                welded.append((vx, vy, vz))
            mapped.append(vid)
        if len(set(mapped)) == 3:
            faces.append((mapped[0], mapped[1], mapped[2]))
    n = len(faces)
    if n == 0:
        return {"valid": False, "errors": ["No non-degenerate triangles found for winding consistency check"], "warnings": [], "metrics": {}, "shells": []}

    edge_uses: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    for f_idx, (a, b, c) in enumerate(faces):
        for u, v in ((a, b), (b, c), (c, a)):
            edge_uses[(u, v) if u < v else (v, u)].append((f_idx, 1 if u < v else -1))

    doubled_adj: list[list[int]] = [[] for _ in range(2 * n)]
    geom_adj: list[list[int]] = [[] for _ in range(n)]
    non_manifold_edges = 0
    for uses in edge_uses.values():
        if len(uses) > 2:
            non_manifold_edges += 1
        elif len(uses) == 2:
            (f1, d1), (f2, d2) = uses
            geom_adj[f1].append(f2)
            geom_adj[f2].append(f1)
            for u, v in (((f1, f2), (f1 + n, f2 + n)) if d1 != d2 else ((f1, f2 + n), (f1 + n, f2))):
                doubled_adj[u].append(v)
                doubled_adj[v].append(u)

    comp, cid = [-1] * (2 * n), 0
    for node in range(2 * n):
        if comp[node] != -1:
            continue
        q, comp[node] = deque([node]), cid
        while q:
            for nxt in doubled_adj[q.popleft()]:
                if comp[nxt] == -1:
                    comp[nxt] = cid
                    q.append(nxt)
        cid += 1

    errors: list[str] = []
    warnings = [f"Detected {non_manifold_edges} non-manifold edge(s) shared by >2 faces"] if non_manifold_edges else []
    visited, shells_out = [False] * n, []
    closed_cnt = open_cnt = inv_closed = mixed_cnt = non_orient = 0
    for start in range(n):
        if visited[start]:
            continue
        q, visited[start], sfaces = deque([start]), True, []
        while q:
            cur = q.popleft()
            sfaces.append(cur)
            for nxt in geom_adj[cur]:
                if not visited[nxt]:
                    visited[nxt] = True
                    q.append(nxt)
        sid = len(shells_out)
        orientable = all(comp[f] != comp[f + n] for f in sfaces)
        sedges = {(u, v) if u < v else (v, u) for f in sfaces for u, v in ((faces[f][0], faces[f][1]), (faces[f][1], faces[f][2]), (faces[f][2], faces[f][0]))}
        b_edges = sum(1 for e in sedges if len(edge_uses[e]) == 1)
        is_closed = b_edges == 0 and all(len(edge_uses[e]) == 2 for e in sedges)
        closed_cnt += int(is_closed)
        open_cnt += int(not is_closed)
        if not orientable:
            non_orient += 1
            errors.append(f"Shell #{sid} ({len(sfaces)} tris): non-orientable face-adjacency graph")
            shells_out.append({"shell_id": sid, "triangles": len(sfaces), "closed": is_closed, "orientable": False, "consistent": False})
            continue
        anchor = comp[sfaces[0]]
        flipped = sum(1 for f in sfaces if comp[f] != anchor)
        consistent = flipped == 0
        svol = sum(
            (v0[0] * (v1[1] * v2[2] - v1[2] * v2[1]) + v0[1] * (v1[2] * v2[0] - v1[0] * v2[2]) + v0[2] * (v1[0] * v2[1] - v1[1] * v2[0])) / 6.0
            for f in sfaces for v0, v1, v2 in ((welded[faces[f][0]], welded[faces[f][1]], welded[faces[f][2]]),)
        )
        if not consistent:
            mixed_cnt += 1
            errors.append(f"Shell #{sid} ({len(sfaces)} tris): mixed winding ({min(flipped, len(sfaces) - flipped)} face(s) inverted relative to neighbors)")
        elif is_closed and svol < -1e-12:
            inv_closed += 1
            errors.append(f"Shell #{sid} ({len(sfaces)} tris): closed shell wound inside-out (signed volume {svol:.6f} < 0)")
        shells_out.append({"shell_id": sid, "triangles": len(sfaces), "closed": is_closed, "orientable": True, "consistent": consistent, "signed_volume": round(svol, 6) if is_closed else None, "boundary_edges": b_edges})

    return {
        "valid": len(errors) == 0, "errors": errors, "warnings": warnings, "shells": shells_out,
        "metrics": {"triangles": n, "shells": len(shells_out), "closed_shells": closed_cnt, "open_shells": open_cnt, "inverted_closed_shells": inv_closed, "mixed_winding_shells": mixed_cnt, "non_orientable_shells": non_orient, "non_manifold_edges": non_manifold_edges},
    }
