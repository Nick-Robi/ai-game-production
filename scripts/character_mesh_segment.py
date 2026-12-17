from __future__ import annotations

from collections import defaultdict, deque
import math
from typing import Any

PART_TAXONOMY: dict[str, dict[str, Any]] = {
    "head_skin": {"face_set_id": 101, "strategy": "preserve_model_first", "budget_share": 0.14},
    "face_zone": {"face_set_id": 102, "strategy": "preserve_model_first", "budget_share": 0.08},
    "hair": {"face_set_id": 103, "strategy": "decimate_qem", "budget_share": 0.20},
    "collar": {"face_set_id": 104, "strategy": "quad_feature", "budget_share": 0.06},
    "torso_outfit": {"face_set_id": 105, "strategy": "quad_feature", "budget_share": 0.22},
    "body_skin": {"face_set_id": 106, "strategy": "quad_organic", "budget_share": 0.08},
    "skirt_ribbons": {"face_set_id": 107, "strategy": "decimate_qem", "budget_share": 0.10},
    "hands": {"face_set_id": 108, "strategy": "decimate_qem", "budget_share": 0.04},
    "boots": {"face_set_id": 109, "strategy": "quad_feature", "budget_share": 0.05},
    "accessories": {"face_set_id": 110, "strategy": "decimate_qem", "budget_share": 0.03},
}

ANATOMICAL_PROFILES: dict[str, dict[str, Any]] = {
    "stylized_humanoid": {
        "head_z_min": 0.80,
        "neck_z_min": 0.74,
        "neck_z_max": 0.84,
        "torso_z_min": 0.46,
        "skirt_z_min": 0.26,
        "boots_z_max": 0.32,
        "hand_x_abs_min": 0.14,
        "hand_z_band": (0.42, 0.62),
        "eye_z_band": (0.86, 0.93),
        "eye_x_abs_max": 0.08,
    },
    "realistic_humanoid": {
        "head_z_min": 0.85,
        "neck_z_min": 0.80,
        "neck_z_max": 0.88,
        "torso_z_min": 0.50,
        "skirt_z_min": 0.30,
        "boots_z_max": 0.28,
        "hand_x_abs_min": 0.16,
        "hand_z_band": (0.44, 0.60),
        "eye_z_band": (0.89, 0.94),
        "eye_x_abs_max": 0.06,
    },
    "chibi": {
        "head_z_min": 0.58,
        "neck_z_min": 0.52,
        "neck_z_max": 0.62,
        "torso_z_min": 0.28,
        "skirt_z_min": 0.16,
        "boots_z_max": 0.20,
        "hand_x_abs_min": 0.15,
        "hand_z_band": (0.68, 0.82),
        "eye_z_band": (0.68, 0.84),
        "eye_x_abs_max": 0.14,
    },
    "custom": None,
}
ANATOMICAL_PROFILES["custom"] = dict(ANATOMICAL_PROFILES["stylized_humanoid"])


def _vec_sub(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _vec_dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vec_cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _vec_norm(v: tuple[float, float, float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def normalize_positions(positions: list[tuple[float, float, float]]) -> tuple[list[tuple[float, float, float]], dict[str, Any]]:
    if not positions:
        raise ValueError("Cannot normalize empty vertex list")
    xs = [p[0] for p in positions]
    ys = [p[1] for p in positions]
    zs = [p[2] for p in positions]
    min_z = min(zs)
    max_z = max(zs)
    height = max(max_z - min_z, 1e-6)
    mid_x = 0.5 * (min(xs) + max(xs))
    mid_y = 0.5 * (min(ys) + max(ys))
    normed = [((p[0] - mid_x) / height, (p[1] - mid_y) / height, (p[2] - min_z) / height) for p in positions]
    meta = {
        "height": height,
        "center_x": mid_x,
        "center_y": mid_y,
        "min_z": min_z,
        "max_z": max_z,
    }
    return normed, meta


def compute_face_geometry(
    positions: list[tuple[float, float, float]],
    faces: list[tuple[int, int, int]],
) -> dict[str, Any]:
    centroids: list[tuple[float, float, float]] = []
    normals: list[tuple[float, float, float]] = []
    areas: list[float] = []
    edge_owners: dict[tuple[int, int], list[int]] = defaultdict(list)

    for f_idx, (i0, i1, i2) in enumerate(faces):
        p0, p1, p2 = positions[i0], positions[i1], positions[i2]
        centroids.append(((p0[0] + p1[0] + p2[0]) / 3.0, (p0[1] + p1[1] + p2[1]) / 3.0, (p0[2] + p1[2] + p2[2]) / 3.0))
        cross = _vec_cross(_vec_sub(p1, p0), _vec_sub(p2, p0))
        length = _vec_norm(cross)
        areas.append(0.5 * length)
        if length > 1e-12:
            normals.append((cross[0] / length, cross[1] / length, cross[2] / length))
        else:
            normals.append((0.0, 0.0, 1.0))
        for a, b in ((i0, i1), (i1, i2), (i2, i0)):
            edge_owners[(a, b) if a < b else (b, a)].append(f_idx)

    edges_adj: dict[int, list[tuple[int, float, float]]] = defaultdict(list)
    for (va, vb), owner_list in edge_owners.items():
        if len(owner_list) != 2:
            continue
        f_a, f_b = owner_list
        edge_len = max(_vec_norm(_vec_sub(positions[vb], positions[va])), 1e-6)
        dot_n = max(-1.0, min(1.0, _vec_dot(normals[f_a], normals[f_b])))
        dihedral = math.acos(dot_n)
        edges_adj[f_a].append((f_b, dihedral, edge_len))
        edges_adj[f_b].append((f_a, dihedral, edge_len))

    return {"centroids": centroids, "normals": normals, "areas": areas, "edges_adj": edges_adj}


def _color_distance(c1: tuple[float, float, float], c2: tuple[float, float, float]) -> float:
    return math.sqrt((c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2)


def classify_face_priors(
    norm_centroids: list[tuple[float, float, float]],
    normals: list[tuple[float, float, float]],
    colors: list[tuple[float, float, float]] | None = None,
    multiview_votes: list[dict[str, float]] | None = None,
    profile: str = "stylized_humanoid",
    protected_eye_faces: set[int] | None = None,
) -> tuple[list[dict[str, float]], set[int]]:
    cfg = ANATOMICAL_PROFILES.get(profile, ANATOMICAL_PROFILES["stylized_humanoid"])
    labels = tuple(PART_TAXONOMY.keys())
    scores: list[dict[str, float]] = []
    eye_mask_faces: set[int] = set(protected_eye_faces or set())

    for idx, ((cx, cy, cz), (nx, ny, nz)) in enumerate(zip(norm_centroids, normals)):
        s = {lbl: 0.05 for lbl in labels}
        front_facing = ny < -0.25
        in_eye_band = cfg["eye_z_band"][0] <= cz <= cfg["eye_z_band"][1] and abs(cx) <= cfg["eye_x_abs_max"]
        if idx in eye_mask_faces or (cz >= cfg["head_z_min"] and front_facing and in_eye_band):
            eye_mask_faces.add(idx)
            # WHY(invariant): Keep painted anime `eyes` inside `face_zone` UV/material mask rather than cutting geometric holes.
            s["face_zone"] += 6.0
        elif cz >= cfg["head_z_min"]:
            if front_facing and abs(cx) <= 0.11 and cz < 0.96:
                s["face_zone"] += 3.2
                s["head_skin"] += 1.4
            elif ny > 0.15 or nz > 0.45 or cz > 0.94 or abs(cx) > 0.10:
                s["hair"] += 3.2
            else:
                s["head_skin"] += 2.6
        elif cfg["neck_z_min"] <= cz < cfg["neck_z_max"]:
            if abs(nx) < 0.45 and abs(cx) < 0.09:
                s["collar"] += 2.6
                s["head_skin"] += 0.9
            else:
                s["torso_outfit"] += 2.0
        elif cz >= cfg["torso_z_min"]:
            if abs(cx) >= cfg["hand_x_abs_min"] and cfg["hand_z_band"][0] <= cz <= cfg["hand_z_band"][1]:
                s["hands"] += 2.8
            elif abs(cx) <= 0.13 and cz >= cfg["torso_z_min"] + 0.08:
                s["torso_outfit"] += 2.8
            else:
                s["torso_outfit"] += 2.1
                s["body_skin"] += 0.9
        elif cz >= cfg["skirt_z_min"]:
            s["skirt_ribbons"] += 2.6
            s["torso_outfit"] += 1.1
        elif cz <= cfg["boots_z_max"]:
            s["boots"] += 3.1
        else:
            s["body_skin"] += 2.0
            s["skirt_ribbons"] += 1.2

        if colors is not None and idx < len(colors):
            r, g, b = colors[idx]
            warm_skin = r > 0.55 and g > 0.38 and r >= b + 0.12
            if warm_skin and cz >= cfg["head_z_min"] and front_facing:
                s["face_zone"] += 1.2
            elif warm_skin and cz < cfg["neck_z_max"]:
                s["body_skin"] += 1.2

        if multiview_votes is not None and idx < len(multiview_votes):
            votes = multiview_votes[idx]
            for v_lbl, v_wt in votes.items():
                if v_lbl == "eyes":
                    eye_mask_faces.add(idx)
                    s["face_zone"] += 3.5 * float(v_wt)
                elif v_lbl in s:
                    if cz < cfg["neck_z_min"] and v_lbl in ("head_skin", "face_zone"):
                        continue
                    if cz > cfg["torso_z_min"] and v_lbl == "boots":
                        continue
                    s[v_lbl] += 4.0 * float(v_wt)

        scores.append(s)
    return scores, eye_mask_faces


def smooth_labels_mrf(
    faces: list[tuple[int, int, int]],
    edges_adj: dict[int, list[tuple[int, float, float]]],
    unary_scores: list[dict[str, float]],
    areas: list[float],
    colors: list[tuple[float, float, float]] | None = None,
    lam: float = 1.2,
    theta_0: float = 0.45,
    sigma_c: float = 0.18,
    min_island_ratio: float = 0.002,
    protected_eye_faces: set[int] | None = None,
) -> list[str]:
    n_faces = len(faces)
    if n_faces == 0:
        return []
    labels_all = tuple(PART_TAXONOMY.keys())
    eye_set = protected_eye_faces or set()
    assigned = [max(labels_all, key=lambda l: unary_scores[i].get(l, 0.0)) for i in range(n_faces)]
    for f_eye in eye_set:
        if 0 <= f_eye < n_faces:
            assigned[f_eye] = "face_zone"

    for _ in range(4):
        changed = False
        for i in range(n_faces):
            if i in eye_set:
                continue
            neighbors = edges_adj.get(i, ())
            best_lbl = assigned[i]
            best_score = -1e18
            for cand in labels_all:
                u_term = unary_scores[i].get(cand, 0.0)
                pair_penalty = 0.0
                for nb, dihedral, edge_len in neighbors:
                    if assigned[nb] != cand:
                        crease_w = math.exp(-dihedral / max(theta_0, 1e-4))
                        col_w = 1.0
                        if colors is not None and i < len(colors) and nb < len(colors):
                            col_w = math.exp(-_color_distance(colors[i], colors[nb]) / max(sigma_c, 1e-4))
                        pair_penalty += lam * edge_len * crease_w * col_w
                total = u_term - pair_penalty
                if total > best_score:
                    best_score = total
                    best_lbl = cand
            if best_lbl != assigned[i]:
                assigned[i] = best_lbl
                changed = True
        if not changed:
            break

    total_area = max(sum(areas), 1e-8)
    visited = [False] * n_faces
    for start in range(n_faces):
        if visited[start]:
            continue
        lbl = assigned[start]
        comp: list[int] = []
        queue = deque([start])
        visited[start] = True
        border_counts: dict[str, int] = defaultdict(int)
        while queue:
            cur = queue.popleft()
            comp.append(cur)
            for nb, _, _ in edges_adj.get(cur, ()):
                if assigned[nb] == lbl and not visited[nb]:
                    visited[nb] = True
                    queue.append(nb)
                elif assigned[nb] != lbl:
                    border_counts[assigned[nb]] += 1
        comp_area = sum(areas[idx] for idx in comp)
        if border_counts and comp_area < min_island_ratio * total_area and not any(idx in eye_set for idx in comp):
            replacement = max(border_counts.items(), key=lambda item: item[1])[0]
            for idx in comp:
                assigned[idx] = replacement

    return assigned


def build_segmentation_plan(
    positions: list[tuple[float, float, float]],
    faces: list[tuple[int, int, int]],
    colors: list[tuple[float, float, float]] | None = None,
    multiview_votes: list[dict[str, float]] | None = None,
    profile: str = "stylized_humanoid",
    target_tris: int = 24000,
    protected_eye_faces: set[int] | None = None,
) -> dict[str, Any]:
    norm_pos, bounds_meta = normalize_positions(positions)
    geom = compute_face_geometry(norm_pos, faces)
    unary, eye_faces = classify_face_priors(
        geom["centroids"],
        geom["normals"],
        colors=colors,
        multiview_votes=multiview_votes,
        profile=profile,
        protected_eye_faces=protected_eye_faces,
    )
    face_labels = smooth_labels_mrf(
        faces,
        geom["edges_adj"],
        unary,
        geom["areas"],
        colors=colors,
        protected_eye_faces=eye_faces,
    )
    part_counts: dict[str, int] = defaultdict(int)
    for lbl in face_labels:
        part_counts[lbl] += 1
    face_set_ids = [PART_TAXONOMY[lbl]["face_set_id"] for lbl in face_labels]

    parts_summary: dict[str, dict[str, Any]] = {}
    for lbl, count in sorted(part_counts.items()):
        meta = PART_TAXONOMY[lbl]
        parts_summary[lbl] = {
            "face_set_id": meta["face_set_id"],
            "strategy": meta["strategy"],
            "source_faces": count,
            "target_faces": max(120, int(round(target_tris * meta["budget_share"]))),
        }

    return {
        "schema_version": "1.0.0",
        "profile": profile,
        "bounds": bounds_meta,
        "face_labels": face_labels,
        "face_set_ids": face_set_ids,
        "protected_eye_faces": sorted(eye_faces),
        "parts": parts_summary,
    }
