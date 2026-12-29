from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

Vec3 = tuple[float, float, float]
Quat = tuple[float, float, float, float]
Tangent4 = tuple[float, float, float, float]

CANONICAL_TWIST_BONE_PARENTS: dict[str, str] = {
    "leftUpperArmTwist": "leftUpperArm", "leftLowerArmTwist": "leftLowerArm",
    "rightUpperArmTwist": "rightUpperArm", "rightLowerArmTwist": "rightLowerArm",
    "leftUpperLegTwist": "leftUpperLeg", "leftLowerLegTwist": "leftLowerLeg",
    "rightUpperLegTwist": "rightUpperLeg", "rightLowerLegTwist": "rightLowerLeg",
}
CANONICAL_NECK_SEAM_BONES: frozenset[str] = frozenset({"upperChest", "neck", "leftShoulder", "rightShoulder"})
CANONICAL_LIMB_CHAINS: dict[str, tuple[str, str, str]] = {
    "left_arm": ("leftUpperArm", "leftLowerArm", "leftHand"), "right_arm": ("rightUpperArm", "rightLowerArm", "rightHand"),
    "left_leg": ("leftUpperLeg", "leftLowerLeg", "leftFoot"), "right_leg": ("rightUpperLeg", "rightLowerLeg", "rightFoot"),
}
_ID_Q: Quat = (0.0, 0.0, 0.0, 1.0)

def _v3(s: Sequence[float]) -> Vec3:
    return (float(s[0]), float(s[1]), float(s[2]))

def _v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

def _v_dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

def _v_cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])

def _v_norm(a: Vec3) -> Vec3:
    n = math.sqrt(_v_dot(a, a))
    return (0.0, 0.0, 0.0) if n <= 1e-12 else (a[0] / n, a[1] / n, a[2] / n)

def _q_norm(q: Sequence[float]) -> Quat:
    x, y, z, w = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    n = math.sqrt(x * x + y * y + z * z + w * w)
    return _ID_Q if n <= 1e-12 or not math.isfinite(n) else (x / n, y / n, z / n, w / n)

def _q_mul(a: Quat, b: Quat) -> Quat:
    ax, ay, az, aw, bx, by, bz, bw = a[0], a[1], a[2], a[3], b[0], b[1], b[2], b[3]
    return (
        aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz,
    )

def _q_slerp(a: Sequence[float], b: Sequence[float], t: float) -> Quat:
    qa, qb = _q_norm(a), _q_norm(b)
    dot = qa[0] * qb[0] + qa[1] * qb[1] + qa[2] * qb[2] + qa[3] * qb[3]
    if dot < 0.0:
        qb, dot = (-qb[0], -qb[1], -qb[2], -qb[3]), -dot
    if dot > 0.999999:
        u = 1.0 - t
        return _q_norm((u * qa[0] + t * qb[0], u * qa[1] + t * qb[1], u * qa[2] + t * qb[2], u * qa[3] + t * qb[3]))
    theta = math.acos(max(-1.0, min(1.0, dot)))
    inv_s = 1.0 / math.sin(theta)
    s0, s1 = math.sin((1.0 - t) * theta) * inv_s, math.sin(t * theta) * inv_s
    return _q_norm((s0 * qa[0] + s1 * qb[0], s0 * qa[1] + s1 * qb[1], s0 * qa[2] + s1 * qb[2], s0 * qa[3] + s1 * qb[3]))

def _q_from_unit_vectors(u: Vec3, v: Vec3) -> Quat:
    dot = max(-1.0, min(1.0, _v_dot(u, v)))
    if dot < -0.999999:
        axis = _v_cross((1.0, 0.0, 0.0), u)
        ax, ay, az = _v_norm(axis if _v_dot(axis, axis) >= 1e-12 else _v_cross((0.0, 1.0, 0.0), u))
        return (ax, ay, az, 0.0)
    cx, cy, cz = _v_cross(u, v)
    return _q_norm((cx, cy, cz, 1.0 + dot))

def _mat_mul_point(mat: Sequence[Any], p: Vec3) -> Vec3:
    x, y, z = p
    if len(mat) in (3, 4) and isinstance(mat[0], (list, tuple)):
        return tuple(float(mat[r][0]) * x + float(mat[r][1]) * y + float(mat[r][2]) * z + float(mat[r][3]) for r in range(3))
    if len(mat) in (12, 16):
        return tuple(float(mat[4 * r]) * x + float(mat[4 * r + 1]) * y + float(mat[4 * r + 2]) * z + float(mat[4 * r + 3]) for r in range(3))
    raise ValueError("Unsupported matrix shape; expected 3x4, 4x4, flat-12, or flat-16")

def best_four_qp(gram_matrix: Sequence[Any], n_bones: int) -> list[float]:
    if n_bones <= 0:
        return []
    g = [float(gram_matrix[r][c]) for r in range(n_bones) for c in range(n_bones)] if gram_matrix and isinstance(gram_matrix[0], (list, tuple)) else [float(gram_matrix[idx]) for idx in range(n_bones * n_bones)]
    best, wx, wy, wz, wt, bi, bj, bk, bl = math.inf, 0.0, 0.0, 0.0, 0.0, -1, -1, -1, -1
    for i in range(n_bones):
        a, r = i * n_bones, g[i * n_bones + i]
        if r < best:
            best, wx, wy, wz, wt, bi, bj, bk, bl = r, 1.0, 0.0, 0.0, 0.0, i, -1, -1, -1
        for j in range(i + 1, n_bones):
            b, u = j * n_bones, r - g[a + j]
            aa = g[b + j] - r + 2.0 * u
            if not (aa > 1e-15):
                continue
            f, e = u / aa, r - u * (u / aa)
            if 0.0 < f < 1.0 and e < best:
                best, wx, wy, wz, wt, bi, bj, bk, bl = e, 1.0 - f, f, 0.0, 0.0, i, j, -1, -1
            for k in range(j + 1, n_bones):
                c, v = k * n_bones, r - g[a + k]
                bb, dd = g[b + k] - r + u + v, g[c + k] - r + 2.0 * v
                d_val = bb / aa
                q_val = dd - bb * d_val
                if not (q_val > 1e-15):
                    continue
                s = v - bb * f
                h = s / q_val
                g_val, beta = f - d_val * h, e - s * h
                if g_val > 0.0 and h > 0.0 and g_val + h < 1.0 and beta < best:
                    best, wx, wy, wz, wt, bi, bj, bk, bl = beta, 1.0 - g_val - h, g_val, h, 0.0, i, j, k, -1
                for l_idx in range(k + 1, n_bones):
                    m, p = l_idx * n_bones, r - g[a + l_idx]
                    cc, ee, ff = g[b + l_idx] - r + u + p, g[c + l_idx] - r + v + p, g[m + l_idx] - r + 2.0 * p
                    hh = cc / aa
                    uu = ee - hh * bb
                    vv = uu / q_val
                    ww = ff - cc * hh - uu * vv
                    if not (ww > 1e-15):
                        continue
                    rr = p - cc * g_val - ee * h
                    tt = rr / ww
                    if not (0.0 < tt < 1.0):
                        continue
                    zz, yy = h - vv * tt, g_val + (d_val * vv - hh) * tt
                    xx = 1.0 - tt - zz - yy
                    if xx > 0.0 and yy > 0.0 and zz > 0.0 and (err := beta - rr * tt) < best:
                        best, wx, wy, wz, wt, bi, bj, bk, bl = err, xx, yy, zz, tt, i, j, k, l_idx
    out = [0.0] * n_bones
    for idx, val in ((bi, wx), (bj, wy), (bk, wz), (bl, wt)):
        if idx >= 0:
            out[idx] = val
    total = sum(out)
    return [val / total for val in out] if total > 0.0 and abs(total - 1.0) > 1e-12 else out

def _extract_pose_frames(bone_ids: Sequence[Any], pose_matrices: Any) -> list[list[Sequence[Any]]]:
    if isinstance(pose_matrices, Mapping):
        return [list(pose_matrices[bid]) for bid in bone_ids]
    poses = list(pose_matrices)
    if not poses:
        return [[] for _ in bone_ids]
    if isinstance(poses[0], Mapping):
        return [[pose[bid] for pose in poses] for bid in bone_ids]
    return [[pose[bid] if isinstance(bid, int) and bid < len(pose) else pose[i] for pose in poses] for i, bid in enumerate(bone_ids)]

def reduce_vertex_weights_pose_aware(
    rest_pos: Sequence[float], bone_ids: Sequence[Any], raw_weights: Sequence[float],
    pose_matrices: Any, neck_seam_penalty: float = 0.0,
) -> tuple[list[Any], list[float]]:
    n = len(bone_ids)
    if n == 0 or n != len(raw_weights):
        raise ValueError("bone_ids and raw_weights must be non-empty and of equal length")
    raw = [max(0.0, float(w)) for w in raw_weights]
    raw_sum = sum(raw)
    if raw_sum <= 1e-15:
        raise ValueError("raw_weights must have positive sum")
    raw = [w / raw_sum for w in raw]
    if n <= 4:
        pairs = sorted(((bid, w) for bid, w in zip(bone_ids, raw) if w > 1e-12), key=lambda it: it[1], reverse=True)
        norm = sum(w for _, w in pairs)
        return ([bid for bid, _ in pairs], [w / norm for _, w in pairs])
    v_rest, frames = _v3(rest_pos), _extract_pose_frames(bone_ids, pose_matrices)
    n_poses = len(frames[0]) if frames else 0
    dim = 3 * n_poses
    rows, target = [[0.0] * dim for _ in range(n)], [0.0] * dim
    for a, wa in enumerate(raw):
        for p in range(n_poses):
            px, py, pz = _mat_mul_point(frames[a][p], v_rest)
            b = 3 * p
            rows[a][b], rows[a][b + 1], rows[a][b + 2] = px, py, pz
            target[b], target[b + 1], target[b + 2] = target[b] + wa * px, target[b + 1] + wa * py, target[b + 2] + wa * pz
    for ra in rows:
        for k in range(dim):
            ra[k] -= target[k]
    has_seam = any(isinstance(bid, str) and bid in CANONICAL_NECK_SEAM_BONES for bid in bone_ids)
    pen = [
        1e-9 + (float(neck_seam_penalty) if neck_seam_penalty > 0.0 and ((isinstance(bid, str) and bid in CANONICAL_NECK_SEAM_BONES) or not has_seam) else 0.0)
        for bid in bone_ids
    ]
    gram = [0.0] * (n * n)
    for a in range(n):
        ra, pa, wa = rows[a], pen[a], raw[a]
        for c in range(a + 1):
            val = sum(ra[k] * rows[c][k] for k in range(dim)) + (pa if a == c else 0.0) - pa * wa - pen[c] * raw[c]
            gram[a * n + c] = gram[c * n + a] = val
    solved = best_four_qp(gram, n)
    pairs = sorted(((bone_ids[i], solved[i]) for i in range(n) if solved[i] > 1e-12), key=lambda it: it[1], reverse=True)[:4]
    norm = sum(w for _, w in pairs)
    return ([bid for bid, _ in pairs], [w / norm for _, w in pairs])

def factor_skin_ldlt(wtw_matrix: Sequence[Any], reg_scale: float = 1.003, reg_diag: float = 0.02) -> Any:
    if wtw_matrix and isinstance(wtw_matrix[0], (list, tuple)):
        n = len(wtw_matrix)
        mat = [float(wtw_matrix[r][c]) for r in range(n) for c in range(n)]
    else:
        n = math.isqrt(len(wtw_matrix))
        if n * n != len(wtw_matrix):
            raise ValueError("wtw_matrix must be square")
        mat = [float(v) for v in wtw_matrix]
    for i in range(n):
        mat[i * n + i] = mat[i * n + i] * reg_scale + reg_diag
    indices, values, start, inv_diag = [], [], [0] * (n + 1), [0.0] * n
    for k in range(n):
        o, d = k * n, mat[k * n + k]
        if not (d > 0.0) or not math.isfinite(d):
            raise ValueError("The animation skin matrix is singular")
        v = inv_diag[k] = 1.0 / d
        active = [i for i in range(k + 1, n) if abs(mat[o + i]) > 1e-14]
        for a_idx, i in enumerate(active):
            factor, row_i = mat[o + i] * v, i * n
            indices.append(3 * i)
            values.append(factor)
            for j in active[a_idx:]:
                mat[row_i + j] -= factor * mat[o + j]
        start[k + 1] = len(indices)

    def _solve(rhs: Sequence[Any]) -> Any:
        structured = bool(rhs) and isinstance(rhs[0], (list, tuple))
        buf = [float(c) for vec in rhs for c in vec] if structured else [float(v) for v in rhs]
        if len(buf) != 3 * n:
            raise ValueError(f"Expected RHS of length {3 * n}, got {len(buf)}")
        for i in range(n):
            j = 3 * i
            x, y, z = buf[j], buf[j + 1], buf[j + 2]
            for t in range(start[i], start[i + 1]):
                k_idx, w = indices[t], values[t]
                buf[k_idx], buf[k_idx + 1], buf[k_idx + 2] = buf[k_idx] - w * x, buf[k_idx + 1] - w * y, buf[k_idx + 2] - w * z
        for i in range(n - 1, -1, -1):
            j, inv_i = 3 * i, inv_diag[i]
            x, y, z = buf[j] * inv_i, buf[j + 1] * inv_i, buf[j + 2] * inv_i
            for t in range(start[i], start[i + 1]):
                k_idx, w = indices[t], values[t]
                x, y, z = x - w * buf[k_idx], y - w * buf[k_idx + 1], z - w * buf[k_idx + 2]
            buf[j], buf[j + 1], buf[j + 2] = x, y, z
        return [(buf[3 * i], buf[3 * i + 1], buf[3 * i + 2]) for i in range(n)] if structured else buf

    return _solve

def solve_joint_translation_residuals(
    weights_sparse: Sequence[Sequence[tuple[int, float]]], target_deltas_3d: Sequence[Sequence[float]],
    n_joints: int, max_delta_m: float = 0.008, reg_scale: float = 1.003, reg_diag: float = 0.02,
) -> list[Vec3]:
    if len(weights_sparse) != len(target_deltas_3d):
        raise ValueError("weights_sparse and target_deltas_3d must have equal length")
    if n_joints <= 0:
        return []
    wtw, rhs = [0.0] * (n_joints * n_joints), [0.0] * (3 * n_joints)
    for row, delta in zip(weights_sparse, target_deltas_3d):
        dx, dy, dz = float(delta[0]), float(delta[1]), float(delta[2])
        for j, wj in row:
            wf, base = float(wj), 3 * j
            rhs[base], rhs[base + 1], rhs[base + 2] = rhs[base] + dx * wf, rhs[base + 1] + dy * wf, rhs[base + 2] + dz * wf
            for k, wk in row:
                if k >= j:
                    prod = wf * float(wk)
                    wtw[j * n_joints + k] += prod
                    if k != j:
                        wtw[k * n_joints + j] += prod
    solved, out, limit = factor_skin_ldlt(wtw, reg_scale=reg_scale, reg_diag=reg_diag)(rhs), [], max(0.0, float(max_delta_m))
    for i in range(n_joints):
        x, y, z = solved[3 * i], solved[3 * i + 1], solved[3 * i + 2]
        sq = x * x + y * y + z * z
        s = limit / math.sqrt(sq) if limit > 0.0 and sq > limit * limit else 1.0
        out.append((0.0, 0.0, 0.0) if sq <= 1e-16 else (x * s, y * s, z * s))
    return out

def decompose_swing_twist(quat_xyzw: Sequence[float], axis: Sequence[float] = (1.0, 0.0, 0.0)) -> tuple[Quat, Quat]:
    q, ax = _q_norm(quat_xyzw), _v_norm(_v3(axis))
    if _v_dot(ax, ax) <= 1e-12:
        raise ValueError("axis must be non-zero")
    proj = q[0] * ax[0] + q[1] * ax[1] + q[2] * ax[2]
    norm_t = math.sqrt(proj * proj + q[3] * q[3])
    if norm_t < 1e-12:
        return (q, _ID_Q)
    inv = 1.0 / norm_t
    twist: Quat = (ax[0] * proj * inv, ax[1] * proj * inv, ax[2] * proj * inv, q[3] * inv)
    return (_q_norm(_q_mul(q, (-twist[0], -twist[1], -twist[2], twist[3]))), twist)

def _solve_linear_scaled_pivot(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    n, m, b = len(rhs), [row[:] for row in matrix], rhs[:]
    scales = [max((abs(v) for v in row), default=0.0) for row in m]
    if any(s < 1e-15 for s in scales):
        raise ValueError("Degenerate pose regression matrix")
    inv_s = [1.0 / s for s in scales]
    for col in range(n):
        best_score, pivot = max(((inv_s[r] * abs(m[r][col]), r) for r in range(col, n)), key=lambda it: (it[0], it[1]))
        if not math.isfinite(best_score) or best_score < 1e-12:
            raise ValueError("Degenerate pose regression matrix")
        if pivot != col:
            m[pivot], m[col], b[pivot], b[col], inv_s[pivot], inv_s[col] = m[col], m[pivot], b[col], b[pivot], inv_s[col], inv_s[pivot]
        diag = m[col][col]
        for r in range(col + 1, n):
            factor = m[r][col] / diag
            m[r][col] = 0.0
            for k in range(col + 1, n):
                m[r][k] -= factor * m[col][k]
            b[r] -= factor * b[col]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (b[r] - sum(m[r][k] * x[k] for k in range(r + 1, n))) / m[r][r]
    return x

def solve_swing_rbf_weights(
    driver_quats: Sequence[Sequence[float]], query_quat: Sequence[float], radius_rad: float = 0.6,
    axis: Sequence[float] = (1.0, 0.0, 0.0), normalize: bool = True, cut: float = 0.0,
) -> list[float]:
    if not driver_quats:
        return []
    if radius_rad <= 0.0:
        raise ValueError("radius_rad must be positive")
    inv_r2, targets, qs = -1.0 / (radius_rad * radius_rad), [decompose_swing_twist(q, axis)[0] for q in driver_quats], decompose_swing_twist(query_quat, axis)[0]

    def _k(a: Quat, b: Quat) -> float:
        d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]
        return math.exp(math.acos(max(-1.0, min(1.0, 2.0 * d * d - 1.0))) * inv_r2)

    weights = [min(1.0, max(0.0, v)) for v in _solve_linear_scaled_pivot([[_k(a, b) for b in targets] for a in targets], [_k(qs, t) for t in targets])]
    total = sum(weights)
    if total > 0.0 and (normalize or total > 1.0):
        weights = [val / total for val in weights]
    return [val if val > cut else 0.0 for val in weights] if cut > 0.0 else weights

def drive_twist_swing_helper(
    parent_quat: Sequence[float], twist_weight: float = 0.5, swing_weight: float = 0.0,
    axis: Sequence[float] = (1.0, 0.0, 0.0),
) -> Quat:
    swing_q, twist_q = decompose_swing_twist(parent_quat, axis)
    tw, sw = float(twist_weight), float(swing_weight)
    out_twist = _q_slerp(_ID_Q, twist_q if tw >= 0.0 else (-twist_q[0], -twist_q[1], -twist_q[2], twist_q[3]), abs(tw))
    out_swing = _q_slerp(_ID_Q, swing_q if sw >= 0.0 else (-swing_q[0], -swing_q[1], -swing_q[2], swing_q[3]), abs(sw))
    return _q_norm(_q_mul(out_twist, out_swing) if (tw < 0.0 and sw < 0.0) else _q_mul(out_swing, out_twist))

def mirror_quat_x(quat_xyzw: Sequence[float]) -> Quat:
    x, y, z, w = _q_norm(quat_xyzw)
    return (x, -y, -z, w)

def solve_two_bone_limb_ik(
    root_pos: Sequence[float], mid_pos: Sequence[float], end_pos: Sequence[float],
    target_pos: Sequence[float], pole_dir: Sequence[float],
) -> dict[str, Any]:
    root, mid, end, target, pole = _v3(root_pos), _v3(mid_pos), _v3(end_pos), _v3(target_pos), _v3(pole_dir)
    upper, lower = _v_sub(mid, root), _v_sub(end, mid)
    u, l = math.sqrt(_v_dot(upper, upper)), math.sqrt(_v_dot(lower, lower))
    if u <= 1e-9 or l <= 1e-9:
        raise ValueError("Limb segments must have positive length")
    span = _v_sub(target, root)
    raw_dist, min_reach, max_reach = math.sqrt(_v_dot(span, span)), abs(u - l), u + l
    axis = _v_norm(span) if raw_dist > 1e-12 else _v_norm(_v_sub(end, root))
    axis = axis if _v_dot(axis, axis) > 1e-12 else (0.0, -1.0, 0.0)
    dist = max(1e-9 if min_reach == 0.0 else min_reach, min(max_reach, raw_dist))
    along = (u * u - l * l + dist * dist) / (2.0 * dist)
    height, dp = math.sqrt(max(0.0, u * u - along * along)), _v_dot(pole, axis)
    bend = (pole[0] - axis[0] * dp, pole[1] - axis[1] * dp, pole[2] - axis[2] * dp)
    if _v_dot(bend, bend) < 1e-12:
        du = _v_dot(upper, axis)
        bend = (upper[0] - axis[0] * du, upper[1] - axis[1] * du, upper[2] - axis[2] * du)
    bn = _v_norm(bend if _v_dot(bend, bend) >= 1e-12 else _v_cross((0.0, 1.0, 0.0) if abs(axis[1]) < 0.9 else (1.0, 0.0, 0.0), axis))
    new_upper = (axis[0] * along + bn[0] * height, axis[1] * along + bn[1] * height, axis[2] * along + bn[2] * height)
    clamped_span = (axis[0] * dist, axis[1] * dist, axis[2] * dist)
    return {
        "root_pos": root, "mid_pos": (root[0] + new_upper[0], root[1] + new_upper[1], root[2] + new_upper[2]),
        "end_pos": (root[0] + clamped_span[0], root[1] + clamped_span[1], root[2] + clamped_span[2]),
        "upper_rot": _q_from_unit_vectors(_v_norm(upper), _v_norm(new_upper)),
        "lower_rot": _q_from_unit_vectors(_v_norm(lower), _v_norm(_v_sub(clamped_span, new_upper))),
        "upper_length": u, "lower_length": l, "clamped": raw_dist > max_reach or raw_dist < min_reach,
    }

def solve_foot_lock_lift(
    hip_pos: Sequence[float], knee_pos: Sequence[float], ankle_pos: Sequence[float],
    left_sole_y: float, right_sole_y: float, min_gap_m: float = 0.0002,
) -> dict[str, Any]:
    hip, knee, ankle, gap = _v3(hip_pos), _v3(knee_pos), _v3(ankle_pos), float(left_sole_y) - float(right_sole_y)
    if abs(gap) < min_gap_m:
        return {"applied": False, "lift_side": None, "gap_m": gap, "lift_m": 0.0, "residual_gap_m": abs(gap), "hip_pos": hip, "knee_pos": knee, "ankle_pos": ankle, "hip_rot": _ID_Q, "knee_rot": _ID_Q, "lifted_sole_y": min(float(left_sole_y), float(right_sole_y))}
    lift_side, lift_target = ("right" if gap > 0.0 else "left"), (ankle[0], ankle[1] + abs(gap), ankle[2])
    upper, ns = _v_sub(knee, hip), _v_norm(_v_sub(lift_target, hip))
    du = _v_dot(upper, ns)
    pole = (upper[0] - ns[0] * du, upper[1] - ns[1] * du, upper[2] - ns[2] * du)
    ik = solve_two_bone_limb_ik(hip, knee, ankle, lift_target, pole if _v_dot(pole, pole) >= 1e-12 else (0.0, 0.0, 1.0))
    actual_lift = ik["end_pos"][1] - ankle[1]
    base_sole = float(right_sole_y) if lift_side == "right" else float(left_sole_y)
    return {"applied": True, "lift_side": lift_side, "gap_m": gap, "lift_m": actual_lift, "residual_gap_m": abs(abs(gap) - actual_lift), "hip_pos": ik["root_pos"], "knee_pos": ik["mid_pos"], "ankle_pos": ik["end_pos"], "hip_rot": ik["upper_rot"], "knee_rot": ik["lower_rot"], "lifted_sole_y": base_sole + actual_lift}

def repair_degenerate_tangents(normals: Sequence[Sequence[float]], tangents: Sequence[Sequence[float]]) -> list[Tangent4]:
    if len(normals) != len(tangents):
        raise ValueError("normals and tangents must have equal length")
    repaired: list[Tangent4] = []
    for n_raw, t_raw in zip(normals, tangents):
        tx, ty, tz = float(t_raw[0]), float(t_raw[1]), float(t_raw[2])
        sign_w = -1.0 if (len(t_raw) >= 4 and math.isfinite(float(t_raw[3])) and float(t_raw[3]) < 0.0) else 1.0
        p = _v_norm(_v3(n_raw))
        t = (tx, ty, tz)
        if all(math.isfinite(c) for c in t) and abs(_v_dot(t, t) - 1.0) <= 0.01:
            projection = _v_dot(p, t)
            if abs(projection) < 1.0 - 1e-8:
                direction = _v_sub(t, tuple(projection * c for c in p))
                if _v_dot(direction, direction) > 1e-12:
                    repaired.append((*_v_norm(direction), sign_w))
                    continue
        u = _v_norm(_v_cross((0.0, 1.0, 0.0) if abs(p[1]) < 0.9 else (1.0, 0.0, 0.0), p if _v_dot(p, p) > 1e-12 else (0.0, 0.0, 1.0)))
        repaired.append((u[0], u[1], u[2], sign_w))
    return repaired
