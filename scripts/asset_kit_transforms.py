from __future__ import annotations

import math
from typing import Any


def _quat_norm(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    x, y, z, w = q
    n = math.sqrt(x * x + y * y + z * z + w * w)
    if n <= 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return (x / n, y / n, z / n, w / n)


def _quat_slerp(
    q0: tuple[float, float, float, float],
    q1: tuple[float, float, float, float],
    alpha: float,
) -> tuple[float, float, float, float]:
    x0, y0, z0, w0 = _quat_norm(q0)
    x1, y1, z1, w1 = _quat_norm(q1)
    dot = x0 * x1 + y0 * y1 + z0 * z1 + w0 * w1
    if dot < 0.0:
        x1, y1, z1, w1 = -x1, -y1, -z1, -w1
        dot = -dot
    if dot > 0.9995:
        return _quat_norm((
            x0 + alpha * (x1 - x0),
            y0 + alpha * (y1 - y0),
            z0 + alpha * (z1 - z0),
            w0 + alpha * (w1 - w0),
        ))
    theta_0 = math.acos(max(-1.0, min(1.0, dot)))
    sin_0 = math.sin(theta_0)
    s0 = math.sin((1.0 - alpha) * theta_0) / sin_0
    s1 = math.sin(alpha * theta_0) / sin_0
    return _quat_norm((
        s0 * x0 + s1 * x1,
        s0 * y0 + s1 * y1,
        s0 * z0 + s1 * z1,
        s0 * w0 + s1 * w1,
    ))


def _trs_to_mat4(
    t: tuple[float, float, float],
    r: tuple[float, float, float, float],
    s: tuple[float, float, float],
) -> list[float]:
    qx, qy, qz, qw = _quat_norm(r)
    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz
    r00 = 1.0 - 2.0 * (yy + zz)
    r01 = 2.0 * (xy - wz)
    r02 = 2.0 * (xz + wy)
    r10 = 2.0 * (xy + wz)
    r11 = 1.0 - 2.0 * (xx + zz)
    r12 = 2.0 * (yz - wx)
    r20 = 2.0 * (xz - wy)
    r21 = 2.0 * (yz + wx)
    r22 = 1.0 - 2.0 * (xx + yy)
    sx, sy, sz = s
    tx, ty, tz = t
    return [
        r00 * sx, r01 * sy, r02 * sz, tx,
        r10 * sx, r11 * sy, r12 * sz, ty,
        r20 * sx, r21 * sy, r22 * sz, tz,
        0.0,      0.0,      0.0,      1.0,
    ]


def _mat4_mul(a: list[float], b: list[float]) -> list[float]:
    out = [0.0] * 16
    for row in range(4):
        r4 = row * 4
        a0, a1, a2, a3 = a[r4], a[r4 + 1], a[r4 + 2], a[r4 + 3]
        for col in range(4):
            out[r4 + col] = (
                a0 * b[col]
                + a1 * b[4 + col]
                + a2 * b[8 + col]
                + a3 * b[12 + col]
            )
    return out


def _mat4_transform_point(m: list[float], p: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = p
    return (
        m[0] * x + m[1] * y + m[2] * z + m[3],
        m[4] * x + m[5] * y + m[6] * z + m[7],
        m[8] * x + m[9] * y + m[10] * z + m[11],
    )


def _node_local_mat4(node: dict[str, Any], override: dict[str, Any] | None = None) -> list[float]:
    if override is None and isinstance(node.get("matrix"), list) and len(node["matrix"]) == 16:
        # WHY(spec): glTF node.matrix is column-major; it is converted to row-major here.
        cm = [float(v) for v in node["matrix"]]
        return [
            cm[0], cm[4], cm[8],  cm[12],
            cm[1], cm[5], cm[9],  cm[13],
            cm[2], cm[6], cm[10], cm[14],
            cm[3], cm[7], cm[11], cm[15],
        ]
    t_raw = (override or {}).get("translation", node.get("translation", (0.0, 0.0, 0.0)))
    r_raw = (override or {}).get("rotation", node.get("rotation", (0.0, 0.0, 0.0, 1.0)))
    s_raw = (override or {}).get("scale", node.get("scale", (1.0, 1.0, 1.0)))
    return _trs_to_mat4(
        (float(t_raw[0]), float(t_raw[1]), float(t_raw[2])),
        (float(r_raw[0]), float(r_raw[1]), float(r_raw[2]), float(r_raw[3])),
        (float(s_raw[0]), float(s_raw[1]), float(s_raw[2])),
    )


def _compute_node_world_matrices(
    doc: dict[str, Any],
    overrides: dict[int, dict[str, Any]] | None = None,
) -> dict[int, list[float]]:
    nodes = doc.get("nodes") or []
    parent_of: dict[int, int] = {}
    for p_idx, nd in enumerate(nodes):
        for ch in nd.get("children") or []:
            if isinstance(ch, int) and 0 <= ch < len(nodes):
                parent_of[ch] = p_idx

    world: dict[int, list[float]] = {}
    visiting: set[int] = set()

    def _resolve(idx: int) -> list[float]:
        if idx in world:
            return world[idx]
        if idx in visiting:
            return [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
        visiting.add(idx)
        local_m = _node_local_mat4(nodes[idx], (overrides or {}).get(idx))
        if idx in parent_of:
            wm = _mat4_mul(_resolve(parent_of[idx]), local_m)
        else:
            wm = local_m
        visiting.discard(idx)
        world[idx] = wm
        return wm

    for i in range(len(nodes)):
        _resolve(i)
    return world
