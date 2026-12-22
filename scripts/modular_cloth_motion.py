import math

REQUIRED_CUDA_GRAPHS = ("forces", "initial", "recording")
ALLOWED_WEIGHT_LICENSES = ("Apache-2.0", "MIT")
FORBIDDEN_MODULE_TOKENS = ("nedo_sim", "nedo-blender", "nedo_blender")
FORBIDDEN_LICENSE_TOKENS = ("gpl-3.0", "gpl-2.0", "gplv3", "gplv2", "agpl")
SPRING_RESTORING_STIFFNESS = 24.0
FOLD_AREA_EPS = -1e-12


def _smooth(x):
    t = 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)
    return t * t * (3.0 - 2.0 * t)


def _fade(d, inner, outer):
    return 1.0 - _smooth((d - inner) / (outer - inner))


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mid(a, b):
    return (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]), 0.5 * (a[2] + b[2]))


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _normalize(v):
    length = _norm(v)
    if length <= 1e-15:
        return (0.0, 0.0, 0.0)
    inv = 1.0 / length
    return (v[0] * inv, v[1] * inv, v[2] * inv)


def _subdivide_quartic(coeffs):
    b0, b1, b2, b3, b4 = coeffs
    q0, q1, q2, q3 = 0.5 * (b0 + b1), 0.5 * (b1 + b2), 0.5 * (b2 + b3), 0.5 * (b3 + b4)
    s0, s1, s2 = 0.5 * (q0 + q1), 0.5 * (q1 + q2), 0.5 * (q2 + q3)
    t0, t1 = 0.5 * (s0 + s1), 0.5 * (s1 + s2)
    mid = 0.5 * (t0 + t1)
    return (b0, q0, s0, t0, mid), (mid, t1, s2, q3, b4), mid


def _min_quartic_bernstein(coeffs, max_depth):
    best_val, best_t = (coeffs[0], 0.0) if coeffs[0] <= coeffs[4] else (coeffs[4], 1.0)
    if min(coeffs) >= best_val - 1e-12:
        return best_val, best_t
    stack = [(coeffs, 0.0, 1.0, 0)]
    while stack:
        c, u, v, depth = stack.pop()
        if min(c) >= best_val - 1e-12:
            continue
        left, right, mid_val = _subdivide_quartic(c)
        mid_t = 0.5 * (u + v)
        if mid_val < best_val:
            best_val, best_t = mid_val, mid_t
        if depth + 1 >= max_depth:
            continue
        pairs = [(min(left), left, u, mid_t), (min(right), right, mid_t, v)]
        if pairs[0][0] <= pairs[1][0]:
            pairs.reverse()
        for child_min, child_c, cu, cv in pairs:
            if child_min < best_val - 1e-12:
                stack.append((child_c, cu, cv, depth + 1))
    return best_val, best_t


def _reference_normal_controls(n0, n2, rest_normal):
    if rest_normal is not None:
        r = _normalize(rest_normal)
        return r, r, r
    u0, u2 = _normalize(n0), _normalize(n2)
    u0_zero, u2_zero = _dot(u0, u0) <= 1e-24, _dot(u2, u2) <= 1e-24
    if u0_zero and u2_zero:
        zero = (0.0, 0.0, 0.0)
        return zero, zero, zero
    if u0_zero:
        return u2, u2, u2
    if u2_zero or _dot(u0, u2) < 0.0:
        return u0, u0, u0
    return u0, _mid(u0, u2), u2


def swept_folds(verts_t0, verts_t1, triangles, rest_normals=None, max_depth=10):
    if len(verts_t0) != len(verts_t1):
        raise ValueError("verts_t0 and verts_t1 must have identical length")
    if not triangles:
        return {"valid": True, "folded_triangles": [], "min_signed_area": 0.0, "worst_t": 0.0}
    if rest_normals is not None and len(rest_normals) != len(triangles):
        raise ValueError("rest_normals length must match triangles length")
    folded = []
    min_signed_area, worst_t = math.inf, 0.0
    for idx, (i, j, k) in enumerate(triangles):
        a0, b0, c0 = verts_t0[i], verts_t0[j], verts_t0[k]
        a1, b1, c1 = verts_t1[i], verts_t1[j], verts_t1[k]
        n0 = _cross(_sub(b0, a0), _sub(c0, a0))
        n2 = _cross(_sub(b1, a1), _sub(c1, a1))
        am, bm, cm = _mid(a0, a1), _mid(b0, b1), _mid(c0, c1)
        n_mid = _cross(_sub(bm, am), _sub(cm, am))
        n1 = (
            2.0 * n_mid[0] - 0.5 * (n0[0] + n2[0]),
            2.0 * n_mid[1] - 0.5 * (n0[1] + n2[1]),
            2.0 * n_mid[2] - 0.5 * (n0[2] + n2[2]),
        )
        rest_n = rest_normals[idx] if rest_normals is not None else None
        r0, r1, r2 = _reference_normal_controls(n0, n2, rest_n)
        coeffs = (
            0.5 * _dot(n0, r0),
            0.25 * (_dot(n0, r1) + _dot(n1, r0)),
            (_dot(n0, r2) + 4.0 * _dot(n1, r1) + _dot(n2, r0)) / 12.0,
            0.25 * (_dot(n1, r2) + _dot(n2, r1)),
            0.5 * _dot(n2, r2),
        )
        if min(coeffs) >= 0.0 and min(coeffs) >= min_signed_area:
            continue
        tri_min, tri_t = _min_quartic_bernstein(coeffs, max_depth)
        if tri_min < FOLD_AREA_EPS:
            folded.append(idx)
        if tri_min < min_signed_area:
            min_signed_area, worst_t = tri_min, tri_t
    return {
        "valid": len(folded) == 0,
        "folded_triangles": folded,
        "min_signed_area": min_signed_area,
        "worst_t": worst_t,
    }


def audit_swept_folds_sequence(frames, triangles, rest_normals=None, max_depth=10):
    if len(frames) < 2 or not triangles:
        return {
            "valid": True,
            "swept_fold_count": 0,
            "failed_frame_pairs": [],
            "min_signed_area": 0.0,
            "worst_frame_pair": None,
            "worst_t": 0.0,
        }
    total_folds, failed_pairs = 0, []
    min_area, worst_pair, worst_t = math.inf, None, 0.0
    for idx in range(len(frames) - 1):
        res = swept_folds(frames[idx], frames[idx + 1], triangles, rest_normals, max_depth)
        if not res["valid"]:
            total_folds += len(res["folded_triangles"])
            failed_pairs.append((idx, idx + 1))
        if res["min_signed_area"] < min_area:
            min_area, worst_pair, worst_t = res["min_signed_area"], (idx, idx + 1), res["worst_t"]
    return {
        "valid": total_folds == 0,
        "swept_fold_count": total_folds,
        "failed_frame_pairs": failed_pairs,
        "min_signed_area": min_area,
        "worst_frame_pair": worst_pair,
        "worst_t": worst_t,
    }


def weld_index_seams(vertices, seam_vertex_pairs):
    n = len(vertices)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for u, v in seam_vertex_pairs:
        if not (0 <= u < n and 0 <= v < n):
            raise IndexError(f"Seam vertex index out of range: ({u}, {v})")
        ru, rv = find(u), find(v)
        if ru != rv:
            parent[max(ru, rv)] = min(ru, rv)

    groups = {}
    for idx in range(n):
        groups.setdefault(find(idx), []).append(idx)

    welded_vertices, vertex_map = [], [0] * n
    for new_idx, root in enumerate(sorted(groups)):
        members = groups[root]
        inv = 1.0 / len(members)
        welded_vertices.append((
            sum(vertices[m][0] for m in members) * inv,
            sum(vertices[m][1] for m in members) * inv,
            sum(vertices[m][2] for m in members) * inv,
        ))
        for m in members:
            vertex_map[m] = new_idx
    return welded_vertices, vertex_map


def _max_frame_delta(frame_a, frame_b):
    if len(frame_a) != len(frame_b):
        raise ValueError("Frame vertex counts must match")
    return max((_norm(_sub(pa, pb)) for pa, pb in zip(frame_a, frame_b)), default=0.0)


def bake_moving_frame_inertia(
    frame_verts, root_accels, dt=1.0 / 120.0, overlap_frames=6, damping=0.92
):
    n_frames = len(frame_verts)
    if n_frames != len(root_accels):
        raise ValueError("frame_verts and root_accels must have identical length")
    if dt <= 0.0 or not (0.0 <= damping <= 1.0) or overlap_frames < 0:
        raise ValueError("Invalid dt, damping, or overlap_frames")
    if n_frames == 0:
        return []
    if n_frames == 1:
        return [[(float(p[0]), float(p[1]), float(p[2])) for p in frame_verts[0]]]

    closed_loop = _max_frame_delta(frame_verts[0], frame_verts[-1]) <= 1e-6
    period = n_frames - 1 if closed_loop else n_frames
    eff_overlap = min(overlap_frames, period)
    n_verts = len(frame_verts[0])

    offsets = []
    vx = vy = vz = 0.0
    ox = oy = oz = 0.0
    for step in range(period + eff_overlap):
        ax, ay, az = root_accels[step % period]
        vx = (vx - dt * ax - dt * SPRING_RESTORING_STIFFNESS * ox) * damping
        vy = (vy - dt * ay - dt * SPRING_RESTORING_STIFFNESS * oy) * damping
        vz = (vz - dt * az - dt * SPRING_RESTORING_STIFFNESS * oz) * damping
        ox, oy, oz = ox + dt * vx, oy + dt * vy, oz + dt * vz
        offsets.append((ox, oy, oz))

    blended = list(offsets[:period])
    for j in range(eff_overlap):
        w = 0.5 * (1.0 + math.cos(math.pi * j / eff_overlap))
        ox0, oy0, oz0 = offsets[j]
        ox1, oy1, oz1 = offsets[period + j]
        blended[j] = (
            (1.0 - w) * ox0 + w * ox1,
            (1.0 - w) * oy0 + w * oy1,
            (1.0 - w) * oz0 + w * oz1,
        )
    if closed_loop:
        blended.append(blended[0])

    result = []
    for f_idx, frame in enumerate(frame_verts):
        if len(frame) != n_verts:
            raise ValueError("All frames must have identical vertex counts")
        dx, dy, dz = blended[f_idx]
        result.append([(p[0] + dx, p[1] + dy, p[2] + dz) for p in frame])
    return result


def compute_cuff_band_indentation(
    vertices, normals, axis_origin, axis_dir, half_width_m, limit_m=0.0026, load=0.8, softness=0.7
):
    if half_width_m <= 0.0 or limit_m < 0.0:
        raise ValueError("half_width_m must be positive and limit_m non-negative")
    if normals is not None and len(normals) != len(vertices):
        raise ValueError("normals length must match vertices length")
    ax = _normalize(axis_dir)
    if _dot(ax, ax) <= 1e-24:
        raise ValueError("axis_dir must be non-zero")

    depth = limit_m * (-math.expm1(-12.0 * max(0.0, float(load)) * max(0.0, float(softness))))
    displaced = []
    for idx, p in enumerate(vertices):
        rel = _sub(p, axis_origin)
        h = _dot(rel, ax)
        x = abs(h) / half_width_m
        radial = (rel[0] - h * ax[0], rel[1] - h * ax[1], rel[2] - h * ax[2])
        r = _norm(radial)
        if r < 0.001 or x >= 3.45 or depth <= 0.0:
            displaced.append((float(p[0]), float(p[1]), float(p[2])))
            continue
        bed = _fade(x, 0.22, 1.67)
        shoulder = _smooth((x - 0.78) / 1.14) * _fade(x, 1.92, 3.45)
        amount = min(depth, 0.105 * r, 0.62 * half_width_m) * (bed - 0.14 * shoulder)
        rad_hat = (radial[0] / r, radial[1] / r, radial[2] / r)
        if normals is not None:
            n_hat = _normalize(normals[idx])
            dvec = n_hat if _dot(n_hat, rad_hat) > 0.0 else rad_hat
        else:
            dvec = rad_hat
        displaced.append((p[0] - amount * dvec[0], p[1] - amount * dvec[1], p[2] - amount * dvec[2]))
    return displaced


def build_csr_adjacency_with_self_loops(edges, num_vertices):
    if num_vertices < 0:
        raise ValueError("num_vertices must be non-negative")
    adj = [{i} for i in range(num_vertices)]
    for u, v in edges:
        if not (0 <= u < num_vertices and 0 <= v < num_vertices):
            raise IndexError(f"Edge vertex out of range: ({u}, {v})")
        adj[u].add(v)
        adj[v].add(u)
    row_ptr, neighbors, inv_degree = [0], [], []
    for i in range(num_vertices):
        nbrs = sorted(adj[i])
        neighbors.extend(nbrs)
        row_ptr.append(len(neighbors))
        inv_degree.append(1.0 / len(nbrs))
    return {
        "row_ptr": row_ptr,
        "neighbors": neighbors,
        "inv_degree": inv_degree,
        "num_vertices": num_vertices,
    }


def _collect_strings(obj, out):
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for val in obj.values():
            _collect_strings(val, out)
    elif isinstance(obj, (list, tuple, set)):
        for item in obj:
            _collect_strings(item, out)


def validate_cleanroom_cuda_graph_config(config):
    if not isinstance(config, dict):
        return {
            "valid": False,
            "status": "FAIL",
            "errors": ["config must be a dict"],
            "required_graphs": REQUIRED_CUDA_GRAPHS,
        }
    errors = []
    precision = config.get("float32_matmul_precision")
    if precision != "highest":
        errors.append(f"float32_matmul_precision must be 'highest', got {precision!r}")
    if config.get("allow_tf32") is True:
        errors.append("allow_tf32 must be False (TF32 prohibited)")
    graphs = tuple(config.get("cuda_graph_names", ()))
    if graphs != REQUIRED_CUDA_GRAPHS:
        errors.append(f"cuda_graph_names must equal {REQUIRED_CUDA_GRAPHS}, got {graphs!r}")
    weights_license = config.get("weights_license")
    if weights_license not in ALLOWED_WEIGHT_LICENSES:
        errors.append(f"weights_license must be in {ALLOWED_WEIGHT_LICENSES}, got {weights_license!r}")

    strings = []
    _collect_strings(config, strings)
    for text in strings:
        low = text.lower()
        for token in FORBIDDEN_MODULE_TOKENS:
            if token in low:
                errors.append(f"Forbidden GPL-3.0 dependency token detected: {token}")
        if "gpl-free" not in low:
            for token in FORBIDDEN_LICENSE_TOKENS:
                if token in low:
                    errors.append(f"Forbidden copyleft license token detected: {token}")

    return {
        "valid": len(errors) == 0,
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "required_graphs": REQUIRED_CUDA_GRAPHS,
        "precision": precision,
        "weights_license": weights_license,
    }
