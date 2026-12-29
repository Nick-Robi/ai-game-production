from __future__ import annotations

import argparse
from collections import deque
import json
import math
from pathlib import Path
import random
import sys
import tempfile
from typing import Any, Callable, Mapping, Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.calibration_diff_oracle import _boundary_indices, _chamfer_dt, _compute_normal_error_deg, _compute_ssi_depth_error, audit_multimodal_diff, encode_png
from scripts.parametric_3d_dsl import build_primitive, lint_recipe_source, validate_recipe_dict, verify_manifold_mesh
from scripts.optimizer_identity import builder_identity
from scripts.pipeline_dag_cache import cache_lookup, cache_store, compute_stage_key, hash_canonical_mesh

DRIVER_SEMVER, SCHEMA_SEMVER, MAX_OUTER_CALLS = "1.0.0", "1.0.0", 4
VIEW_PRESETS: dict[str, tuple[float, float]] = {
    "front": (0.0, 0.0), "right": (90.0, 0.0), "back": (180.0, 0.0), "left": (-90.0, 0.0),
    "head_front": (0.0, 0.0), "head_right": (90.0, 0.0), "head_back": (180.0, 0.0), "head_left": (-90.0, 0.0),
    "body_front": (0.0, 0.0), "body_right": (90.0, 0.0), "body_back": (180.0, 0.0), "body_left": (-90.0, 0.0),
    "oblique_pos35": (35.0, 35.0), "oblique_neg35": (-35.0, 35.0),
}


def _camera_basis(az_deg: float, el_deg: float) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    az, el = math.radians(az_deg), math.radians(el_deg)
    ce, se = math.cos(el), math.sin(el)
    vz = (ce * math.sin(az), se, ce * math.cos(az))
    rlen = math.hypot(vz[2], -vz[0])
    right = (vz[2] / rlen, 0.0, -vz[0] / rlen) if rlen > 1e-9 else (1.0, 0.0, 0.0)
    up = (vz[1] * right[2] - vz[2] * right[1], vz[2] * right[0] - vz[0] * right[2], vz[0] * right[1] - vz[1] * right[0])
    return right, up, vz


def _default_mesh_landmarks(vertices: Sequence[Sequence[float]]) -> list[tuple[float, float, float]]:
    if not vertices:
        return [(0.0, 0.0, 0.0)]
    n = float(len(vertices))
    cent = (sum(v[0] for v in vertices) / n, sum(v[1] for v in vertices) / n, sum(v[2] for v in vertices) / n)
    return [cent, tuple(min(vertices, key=lambda v: v[0])), tuple(max(vertices, key=lambda v: v[0])), tuple(min(vertices, key=lambda v: v[1])), tuple(max(vertices, key=lambda v: v[1])), tuple(min(vertices, key=lambda v: v[2])), tuple(max(vertices, key=lambda v: v[2]))]


def _pixels_to_rgba(pixels: Sequence[tuple[int, int, int, int]]) -> bytes:
    buf = bytearray(len(pixels) * 4)
    for idx, px in enumerate(pixels):
        buf[idx * 4 : idx * 4 + 4] = bytes(px)
    return bytes(buf)


def render_mesh_view(mesh: Mapping[str, Any], *, view_id: str = "front", azimuth_deg: float | None = None, elevation_deg: float | None = None, width: int = 64, height: int = 64, mm_per_px: float = 2.0, center_xyz: Sequence[float] = (0.0, 0.0, 0.0), z_span_mm: float | None = None, landmarks_3d: Sequence[Sequence[float]] | None = None) -> dict[str, Any]:
    if azimuth_deg is None or elevation_deg is None:
        if view_id not in VIEW_PRESETS:
            raise ValueError(f"Unknown view_id {view_id!r}")
        p_az, p_el = VIEW_PRESETS[view_id]
        az, el = (p_az if azimuth_deg is None else float(azimuth_deg)), (p_el if elevation_deg is None else float(elevation_deg))
    else:
        az, el = float(azimuth_deg), float(elevation_deg)
    right, up, vz = _camera_basis(az, el)
    cx, cy, cz = float(center_xyz[0]), float(center_xyz[1]), float(center_xyz[2])
    inv_s, half_w, half_h = 1.0 / float(mm_per_px), (width - 1) * 0.5, (height - 1) * 0.5
    verts, norms = mesh["vertices"], mesh["normals"]
    proj: list[tuple[float, float, float]] = []
    cam_n: list[tuple[float, float, float]] = []
    for (vx, vy, vzp), (nx, ny, nz) in zip(verts, norms):
        dx, dy, dz = vx - cx, vy - cy, vzp - cz
        proj.append((half_w + (dx * right[0] + dy * right[1] + dz * right[2]) * inv_s, half_h - (dx * up[0] + dy * up[1] + dz * up[2]) * inv_s, dx * vz[0] + dy * vz[1] + dz * vz[2]))
        cam_n.append((nx * right[0] + ny * right[1] + nz * right[2], nx * up[0] + ny * up[1] + nz * up[2], nx * vz[0] + ny * vz[1] + nz * vz[2]))
    n_px = width * height
    zbuf, mask, norm_px = [-1e30] * n_px, [False] * n_px, [(128, 128, 255, 0)] * n_px
    for i0, i1, i2 in mesh["faces"]:
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = proj[i0], proj[i1], proj[i2]
        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        if area >= -1e-9:
            continue
        inv_a = 1.0 / area
        min_x, max_x = max(0, int(math.floor(min(x0, x1, x2)))), min(width - 1, int(math.ceil(max(x0, x1, x2))))
        min_y, max_y = max(0, int(math.floor(min(y0, y1, y2)))), min(height - 1, int(math.ceil(max(y0, y1, y2))))
        if min_x > max_x or min_y > max_y:
            continue
        n0, n1, n2 = cam_n[i0], cam_n[i1], cam_n[i2]
        dx0, dx1, dx2 = y1 - y2, y2 - y0, y0 - y1
        for py in range(min_y, max_y + 1):
            row = py * width
            e0 = (x1 - min_x) * (y2 - py) - (y1 - py) * (x2 - min_x)
            e1 = (x2 - min_x) * (y0 - py) - (y2 - py) * (x0 - min_x)
            e2 = (x0 - min_x) * (y1 - py) - (y0 - py) * (x1 - min_x)
            for px in range(min_x, max_x + 1):
                if e0 <= 1e-5 and e1 <= 1e-5 and e2 <= 1e-5:
                    w0, w1 = e0 * inv_a, e1 * inv_a
                    w2 = 1.0 - w0 - w1
                    zval, idx = w0 * z0 + w1 * z1 + w2 * z2, row + px
                    if zval > zbuf[idx]:
                        zbuf[idx], mask[idx] = zval, True
                        nxv, nyv, nzv = w0 * n0[0] + w1 * n1[0] + w2 * n2[0], w0 * n0[1] + w1 * n1[1] + w2 * n2[1], w0 * n0[2] + w1 * n1[2] + w2 * n2[2]
                        nl = math.sqrt(nxv * nxv + nyv * nyv + nzv * nzv)
                        if nl > 1e-9:
                            nxv, nyv, nzv = nxv / nl, nyv / nl, nzv / nl
                        norm_px[idx] = (max(0, min(255, int(round((nxv * 0.5 + 0.5) * 255.0)))), max(0, min(255, int(round((nyv * 0.5 + 0.5) * 255.0)))), max(0, min(255, int(round((nzv * 0.5 + 0.5) * 255.0)))), 255)
                e0, e1, e2 = e0 + dx0, e1 + dx1, e2 + dx2
    span = float(z_span_mm) if z_span_mm is not None else max(width, height) * float(mm_per_px)
    half_z = max(1.0, span * 0.5)
    inv_2z = 1.0 / (2.0 * half_z)
    sil_px = [(220, 220, 220, 255) if m else (0, 0, 0, 0) for m in mask]
    depth_px = [(g, g, g, 255) if m else (0, 0, 0, 0) for m, z in zip(mask, zbuf) for g in (max(0, min(255, int(round(max(0.0, min(1.0, (z + half_z) * inv_2z)) * 255.0)))),)]
    lm3 = landmarks_3d if landmarks_3d is not None else _default_mesh_landmarks(verts)
    lm2 = [[round(half_w + ((p[0] - cx) * right[0] + (p[1] - cy) * right[1] + (p[2] - cz) * right[2]) * inv_s, 4), round(half_h - ((p[0] - cx) * up[0] + (p[1] - cy) * up[1] + (p[2] - cz) * up[2]) * inv_s, 4)] for p in lm3]
    return {"view_id": view_id, "azimuth_deg": az, "elevation_deg": el, "width": width, "height": height, "mm_per_px": float(mm_per_px), "center_xyz": [cx, cy, cz], "z_span_mm": span, "mask": mask, "silhouette_pixels": sil_px, "normal_pixels": norm_px, "depth_buffer": zbuf, "depth_pixels": depth_px, "landmarks_2d": lm2}


def render_mesh_ortho_and_oblique(mesh: Mapping[str, Any], *, views: Sequence[str | Mapping[str, Any]] = ("front", "right", "oblique_pos35", "oblique_neg35"), width: int = 64, height: int = 64, mm_per_px: float = 2.0, center_xyz: Sequence[float] = (0.0, 0.0, 0.0), z_span_mm: float | None = None, landmarks_3d: Sequence[Sequence[float]] | None = None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for item in views:
        if isinstance(item, str):
            out[item] = render_mesh_view(mesh, view_id=item, width=width, height=height, mm_per_px=mm_per_px, center_xyz=center_xyz, z_span_mm=z_span_mm, landmarks_3d=landmarks_3d)
        else:
            vid = str(item["view_id"])
            out[vid] = render_mesh_view(mesh, view_id=vid, azimuth_deg=item.get("azimuth_deg"), elevation_deg=item.get("elevation_deg"), width=int(item.get("width", width)), height=int(item.get("height", height)), mm_per_px=float(item.get("mm_per_px", mm_per_px)), center_xyz=item.get("center_xyz", center_xyz), z_span_mm=item.get("z_span_mm", z_span_mm), landmarks_3d=landmarks_3d)
    return out


def _prepare_target_cache(target_views: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for vid, view in target_views.items():
        w, h = int(view["width"]), int(view["height"])
        b_ref = _boundary_indices(view["mask"], w, h)
        out[vid] = {"view": view, "b_ref": b_ref, "dt_ref": _chamfer_dt(b_ref, w, h) if b_ref else []}
    return out


def _score_view_pair(ref_entry: Mapping[str, Any], ren_view: Mapping[str, Any]) -> dict[str, float]:
    ref = ref_entry["view"]
    w, h, mpp = int(ref["width"]), int(ref["height"]), float(ref["mm_per_px"])
    ref_m, ren_m = ref["mask"], ren_view["mask"]
    tp, union = sum(1 for a, b in zip(ref_m, ren_m) if a and b), sum(1 for a, b in zip(ref_m, ren_m) if a or b)
    soft_iou = 1.0 - ((tp / union) if union > 0 else 0.0)
    b_ref, dt_ref, b_ren = ref_entry["b_ref"], ref_entry["dt_ref"], _boundary_indices(ren_m, w, h)
    if not b_ref and not b_ren:
        chamfer_mm = 0.0
    elif not b_ref or not b_ren:
        chamfer_mm = math.hypot(w, h) * mpp
    else:
        dt_ren = _chamfer_dt(b_ren, w, h)
        chamfer_mm = 0.5 * ((sum(dt_ren[i] for i in b_ref) / len(b_ref)) + (sum(dt_ref[i] for i in b_ren) / len(b_ren))) * mpp
    active = [a and b for a, b in zip(ref_m, ren_m)] if tp > 0 else [a or b for a, b in zip(ref_m, ren_m)]
    norm_deg = _compute_normal_error_deg(ref["normal_pixels"], ren_view["normal_pixels"], active)[0] if tp > 0 else 180.0
    ssi_l1 = _compute_ssi_depth_error(ref["depth_pixels"], ren_view["depth_pixels"], active)["l1"] if tp > 0 else 1.0
    lm_ref, lm_ren = ref.get("landmarks_2d") or [], ren_view.get("landmarks_2d") or []
    lm_mm = (sum(math.hypot(p[0] - r[0], p[1] - r[1]) * mpp for r, p in zip(lm_ref, lm_ren)) / len(lm_ref)) if lm_ref and len(lm_ref) == len(lm_ren) else 0.0
    loss = 0.30 * soft_iou + 0.25 * (chamfer_mm / 25.0) + 0.20 * (norm_deg / 180.0) + 0.15 * ssi_l1 + 0.10 * (lm_mm / 25.0)
    return {"loss": loss, "soft_iou_loss": soft_iou, "chamfer_mm": chamfer_mm, "cos_normal_deg": norm_deg, "ssi_depth_l1": ssi_l1, "landmark_mm": lm_mm}


def _largest_blob_mm2(mask: Sequence[bool], width: int, height: int, mm_per_px: float) -> tuple[float, list[float] | None]:
    visited, best_px = [False] * (width * height), []
    for y in range(height):
        for x in range(width):
            idx = y * width + x
            if not mask[idx] or visited[idx]:
                continue
            q, comp = deque([(x, y)]), []
            visited[idx] = True
            while q:
                cx, cy = q.popleft()
                comp.append((cx, cy))
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if 0 <= nx < width and 0 <= ny < height and mask[ny * width + nx] and not visited[ny * width + nx]:
                        visited[ny * width + nx] = True
                        q.append((nx, ny))
            if len(comp) > len(best_px):
                best_px = comp
    if not best_px:
        return 0.0, None
    return round(len(best_px) * mm_per_px * mm_per_px, 4), [round(sum(p[0] for p in best_px) / len(best_px), 3), round(sum(p[1] for p in best_px) / len(best_px), 3)]


class BatchedCMAES:
    def __init__(self, initial_norm: Sequence[float], *, pop_size: int = 20, sigma0: float = 0.22, seed: int = 42) -> None:
        self.dim = len(initial_norm)
        self.lam = max(16, min(32, int(pop_size)))
        self.mu = self.lam // 2
        raw_w = [math.log(self.mu + 0.5) - math.log(i + 1) for i in range(self.mu)]
        w_sum = sum(raw_w)
        self.weights = [w / w_sum for w in raw_w]
        self.mueff = 1.0 / sum(w * w for w in self.weights)
        n = float(self.dim)
        self.cc = (4.0 + self.mueff / n) / (n + 4.0 + 2.0 * self.mueff / n)
        self.cs = (self.mueff + 2.0) / (n + self.mueff + 5.0)
        c1 = 2.0 / ((n + 1.3) ** 2 + self.mueff)
        cmu = min(1.0 - c1, 2.0 * (self.mueff - 2.0 + 1.0 / self.mueff) / ((n + 2.0) ** 2 + self.mueff))
        scale = (n + 2.0) / 3.0
        self.c1, self.cmu = min(1.0, c1 * scale), min(1.0 - min(1.0, c1 * scale), cmu * scale)
        self.damps = 1.0 + 2.0 * max(0.0, math.sqrt((self.mueff - 1.0) / (n + 1.0)) - 1.0) + self.cs
        self.chi_n = math.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
        self.mean = [max(0.0, min(1.0, float(v))) for v in initial_norm]
        self.sigma = max(1e-3, min(0.5, float(sigma0)))
        self.diag_c, self.p_c, self.p_s = [1.0] * self.dim, [0.0] * self.dim, [0.0] * self.dim
        self.rng, self.best_x, self.best_loss = random.Random(seed), list(self.mean), float("inf")

    def ask(self) -> list[list[float]]:
        stds = [math.sqrt(c) for c in self.diag_c]
        return [[max(0.0, min(1.0, self.mean[i] + self.sigma * stds[i] * self.rng.gauss(0.0, 1.0))) for i in range(self.dim)] for _ in range(self.lam)]

    def tell(self, candidates: Sequence[Sequence[float]], losses: Sequence[float]) -> float:
        order = sorted(range(len(losses)), key=lambda i: losses[i])
        if losses[order[0]] < self.best_loss:
            self.best_loss, self.best_x = float(losses[order[0]]), list(candidates[order[0]])
        old_mean = list(self.mean)
        self.mean = [sum(self.weights[k] * candidates[order[k]][i] for k in range(self.mu)) for i in range(self.dim)]
        inv_sig, stds = 1.0 / max(self.sigma, 1e-12), [math.sqrt(c) for c in self.diag_c]
        y_w = [(self.mean[i] - old_mean[i]) * inv_sig for i in range(self.dim)]
        cs_f = math.sqrt(self.cs * (2.0 - self.cs) * self.mueff)
        for i in range(self.dim):
            self.p_s[i] = (1.0 - self.cs) * self.p_s[i] + cs_f * (y_w[i] / max(stds[i], 1e-8))
        ps_norm = math.sqrt(sum(v * v for v in self.p_s))
        hsig = 1.0 if ps_norm / self.chi_n < 1.4 + 2.0 / (self.dim + 1.0) else 0.0
        cc_f = math.sqrt(self.cc * (2.0 - self.cc) * self.mueff)
        for i in range(self.dim):
            self.p_c[i] = (1.0 - self.cc) * self.p_c[i] + hsig * cc_f * y_w[i]
            rank_mu = sum(self.weights[k] * (((candidates[order[k]][i] - old_mean[i]) * inv_sig) ** 2) for k in range(self.mu))
            self.diag_c[i] = max(1e-8, min(4.0, (1.0 - self.c1 - self.cmu) * self.diag_c[i] + self.c1 * (self.p_c[i] ** 2) + self.cmu * rank_mu))
        self.sigma = max(1e-4, min(0.5, self.sigma * math.exp((self.cs / self.damps) * (ps_norm / self.chi_n - 1.0))))
        return self.best_loss


def _run_oracle_audit(target_views: Mapping[str, Mapping[str, Any]], rendered_views: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="closed_loop_oracle_") as tmp:
        root = Path(tmp)
        for vid, ref in target_views.items():
            ren, w, h = rendered_views[vid], int(ref["width"]), int(ref["height"])
            paths: dict[str, Path] = {}
            for key, src in (("ref_sil", ref["silhouette_pixels"]), ("ren_sil", ren["silhouette_pixels"]), ("ref_norm", ref["normal_pixels"]), ("ren_norm", ren["normal_pixels"]), ("ref_depth", ref["depth_pixels"]), ("ren_depth", ren["depth_pixels"])):
                p = root / f"{vid}_{key}.png"
                p.write_bytes(encode_png(w, h, _pixels_to_rgba(src)))
                paths[key] = p
            results[vid] = audit_multimodal_diff(paths["ref_sil"], paths["ren_sil"], mm_per_px=float(ref["mm_per_px"]), mask_mode="alpha", ref_normal_path=paths["ref_norm"], ren_normal_path=paths["ren_norm"], ref_depth_path=paths["ref_depth"], ren_depth_path=paths["ren_depth"], landmarks_ref_2d=ref.get("landmarks_2d"), landmarks_proj_2d=ren.get("landmarks_2d"), vertical_bands=0)["metrics"]
    return results


def _view_spec_list(views: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [{"view_id": vid, "azimuth_deg": v["azimuth_deg"], "elevation_deg": v["elevation_deg"], "width": v["width"], "height": v["height"], "mm_per_px": v["mm_per_px"], "center_xyz": v["center_xyz"], "z_span_mm": v.get("z_span_mm")} for vid, v in views.items()]


def optimize_component(component_id: str, build_fn: Callable[[Sequence[float]], dict[str, Any]], initial_params: Sequence[float], bounds: Sequence[tuple[float, float]], target_views: Mapping[str, Mapping[str, Any]], *, max_gens: int = 50, pop_size: int = 20, sigma0: float = 0.22, seed: int = 42, cache_dir: Path | str | None = None, outer_calls_used: int = 0, stagnation_window: int = 5, stagnation_tol: float = 1e-3, early_stop_chamfer_mm: float = 0.45, eval_views: Mapping[str, Mapping[str, Any]] | None = None, run_oracle_audit: bool = True, builder_version: str | None = None) -> dict[str, Any]:
    if outer_calls_used < 0 or outer_calls_used > MAX_OUTER_CALLS:
        raise ValueError(f"outer_calls_used must be in [0, {MAX_OUTER_CALLS}], got {outer_calls_used}")
    if len(initial_params) != len(bounds) or not bounds:
        raise ValueError("initial_params and bounds must be non-empty and equal length")
    stage_key: str | None = None
    identity = builder_identity(build_fn, builder_version) if cache_dir is not None else None
    if identity is not None:
        params = {"component_id": component_id, "initial_params": list(map(float, initial_params)), "bounds": bounds,
                  "max_gens": max_gens, "pop_size": pop_size, "sigma0": sigma0, "seed": seed, "outer_calls_used": outer_calls_used,
                  "targets": list(target_views.items()), "evaluation": list((eval_views or {}).items()), "builder": identity,
                  "stagnation": (stagnation_window, stagnation_tol), "early_stop": early_stop_chamfer_mm, "audit": run_oracle_audit}
        try:
            stage_key = compute_stage_key("oracle_renders", DRIVER_SEMVER, SCHEMA_SEMVER, [], params)
        except (TypeError, ValueError, RecursionError):
            stage_key = None
    if stage_key is not None:
        hit = cache_lookup(cache_dir, "oracle_renders", stage_key)
        if hit is not None:
            cached = json.loads((hit / "result.json").read_text(encoding="utf-8"))
            cached["cache_hit"] = True
            return cached
    lo = [float(b[0]) for b in bounds]
    spans = [max(1e-9, float(b[1]) - float(b[0])) for b in bounds]
    init_norm = [max(0.0, min(1.0, (float(v) - lo[i]) / spans[i])) for i, v in enumerate(initial_params)]
    prep_targets, target_specs = _prepare_target_cache(target_views), _view_spec_list(target_views)
    cma = BatchedCMAES(init_norm, pop_size=pop_size, sigma0=sigma0, seed=seed)
    denorm = lambda u: [lo[i] + u[i] * spans[i] for i in range(len(lo))]
    loss_history: list[float] = []
    stagnated, best_ch, best_nm = False, float("inf"), 180.0
    for gen in range(1, max_gens + 1):
        pop = cma.ask()
        if gen == 1:
            pop[0] = list(init_norm)
        losses: list[float] = []
        incumbent = cma.best_loss
        for cand in pop:
            mesh = build_fn(denorm(cand))
            if mesh.get("non_manifold_edges", 0) > 0 or mesh.get("degenerate_faces", 0) > 0:
                lv, ch, nm = 10.0, 999.0, 180.0
            else:
                ren = render_mesh_ortho_and_oblique(mesh, views=target_specs)
                sc = [_score_view_pair(prep_targets[vid], ren[vid]) for vid in target_views]
                n_v = float(len(sc))
                lv, ch, nm = sum(s["loss"] for s in sc) / n_v, sum(s["chamfer_mm"] for s in sc) / n_v, sum(s["cos_normal_deg"] for s in sc) / n_v
            losses.append(lv)
            if lv < incumbent:
                incumbent, best_ch, best_nm = lv, ch, nm
        cma.tell(pop, losses)
        loss_history.append(round(cma.best_loss, 6))
        if len(loss_history) >= stagnation_window and (loss_history[-stagnation_window] - loss_history[-1]) < stagnation_tol:
            stagnated = True
            if gen >= max(16, stagnation_window * 3):
                break
        if best_ch <= early_stop_chamfer_mm and best_nm <= 5.0 and gen >= 6:
            break
    best_params = [round(v, 6) for v in denorm(cma.best_x)]
    best_mesh = build_fn(best_params)
    topo = verify_manifold_mesh(best_mesh["vertices"], best_mesh["faces"])
    best_ren = render_mesh_ortho_and_oblique(best_mesh, views=target_specs)
    target_metrics = {vid: _score_view_pair(prep_targets[vid], best_ren[vid]) for vid in target_views}
    mean_ortho_ch = round(sum(m["chamfer_mm"] for m in target_metrics.values()) / len(target_metrics), 4)
    mean_norm_deg = round(sum(m["cos_normal_deg"] for m in target_metrics.values()) / len(target_metrics), 4)
    eval_metrics: dict[str, dict[str, float]] = {}
    mean_eval_ch = 0.0
    if eval_views:
        prep_eval = _prepare_target_cache(eval_views)
        eval_ren = render_mesh_ortho_and_oblique(best_mesh, views=_view_spec_list(eval_views))
        eval_metrics = {vid: _score_view_pair(prep_eval[vid], eval_ren[vid]) for vid in eval_views}
        mean_eval_ch = round(sum(m["chamfer_mm"] for m in eval_metrics.values()) / len(eval_metrics), 4)
    fn_blob_mm2, fp_blob_mm2, fn_view, fn_cent = 0.0, 0.0, None, None
    for vid, ref in target_views.items():
        w, h, mpp = int(ref["width"]), int(ref["height"]), float(ref["mm_per_px"])
        area_fn, cent_fn = _largest_blob_mm2([a and not b for a, b in zip(ref["mask"], best_ren[vid]["mask"])], w, h, mpp)
        area_fp, _ = _largest_blob_mm2([b and not a for a, b in zip(ref["mask"], best_ren[vid]["mask"])], w, h, mpp)
        if area_fn > fn_blob_mm2:
            fn_blob_mm2, fn_view, fn_cent = area_fn, vid, cent_fn
        fp_blob_mm2 = max(fp_blob_mm2, area_fp)
    action = "converged_no_action" if (mean_ortho_ch <= 1.5 and mean_norm_deg <= 12.0) else ("add_secondary_primitive" if fn_blob_mm2 >= 60.0 else ("prune_or_trim_primitive" if fp_blob_mm2 >= 60.0 else ("reparameterize_or_widen_bounds" if stagnated else "continue_inner_cmaes")))
    delta_5 = round(loss_history[-stagnation_window] - loss_history[-1], 6) if len(loss_history) >= stagnation_window else 0.0
    result: dict[str, Any] = {
        "component_id": component_id, "generations_run": len(loss_history), "best_loss": round(cma.best_loss, 6),
        "best_params": best_params, "loss_history": loss_history, "canonical_mesh_sha256": hash_canonical_mesh(best_mesh["vertices"], best_mesh["faces"]),
        "topology": topo, "mean_ortho_chamfer_mm": mean_ortho_ch, "mean_normal_error_deg": mean_norm_deg,
        "mean_eval_chamfer_mm": mean_eval_ch, "target_view_metrics": target_metrics, "eval_view_metrics": eval_metrics,
        "oracle_audit": _run_oracle_audit(target_views, best_ren) if run_oracle_audit else {},
        "outer_loop_handoff": {
            "component_id": component_id, "stagnated": stagnated, "stagnation_window_gens": stagnation_window,
            "delta_loss_5gen": delta_5, "fn_blob_mm2": fn_blob_mm2, "fp_blob_mm2": fp_blob_mm2,
            "fn_centroid_view": fn_view, "fn_centroid_xy": fn_cent, "recommended_primitive_action": action,
            "outer_calls_used": outer_calls_used, "max_outer_calls": MAX_OUTER_CALLS, "outer_budget_remaining": MAX_OUTER_CALLS - outer_calls_used,
        },
        "cache_key": stage_key, "cache_hit": False,
    }
    if cache_dir is not None and stage_key is not None:
        artifacts = {"result.json": (json.dumps(result, indent=2, sort_keys=True) + "\n").encode("utf-8")}
        for vid, rv in best_ren.items():
            artifacts[f"{vid}_sil.png"] = encode_png(rv["width"], rv["height"], _pixels_to_rgba(rv["silhouette_pixels"]))
        cache_store(cache_dir, "oracle_renders", stage_key, artifacts)
    return result


def _spec_builder_from_json(spec: Mapping[str, Any]) -> Callable[[Sequence[float]], dict[str, Any]]:
    template, mapping = dict(spec["template"]), list(spec["param_mapping"])

    def _build(vec: Sequence[float]) -> dict[str, Any]:
        cfg = json.loads(json.dumps(template))
        for val, path in zip(vec, mapping):
            cur: Any = cfg
            for key in path[:-1]:
                cur = cur[key]
            cur[path[-1]] = float(val)
        return build_primitive(cfg)

    return _build


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="closed_loop_3d_driver")
    sub = parser.add_subparsers(dest="command", required=True)
    lint_p = sub.add_parser("lint-dsl")
    lint_p.add_argument("recipe_path", type=Path)
    opt_p = sub.add_parser("optimize")
    opt_p.add_argument("--spec", type=Path, required=True)
    opt_p.add_argument("--cache-dir", type=Path, default=None)
    opt_p.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.command == "lint-dsl":
        raw = args.recipe_path.read_text(encoding="utf-8")
        res = validate_recipe_dict(json.loads(raw)) if args.recipe_path.suffix.lower() == ".json" else lint_recipe_source(raw)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    build_fn = _spec_builder_from_json(spec)
    gt_mesh = build_fn(spec["target_params"])
    views = tuple(spec.get("views", ("front", "right")))
    w, h, mpp = int(spec.get("width", 64)), int(spec.get("height", 64)), float(spec.get("mm_per_px", 2.0))
    targets = render_mesh_ortho_and_oblique(gt_mesh, views=views, width=w, height=h, mm_per_px=mpp, center_xyz=spec.get("center_xyz", (0.0, 0.0, 0.0)))
    res = optimize_component(str(spec.get("component_id", "component")), build_fn, spec["initial_params"], [tuple(b) for b in spec["bounds"]], targets, max_gens=int(spec.get("max_gens", 45)), pop_size=int(spec.get("pop_size", 20)), sigma0=float(spec.get("sigma0", 0.22)), seed=int(spec.get("seed", 42)), cache_dir=args.cache_dir, outer_calls_used=int(spec.get("outer_calls_used", 0)))
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0 if res["topology"]["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
