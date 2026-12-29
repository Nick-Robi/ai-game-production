from __future__ import annotations

import math
from typing import Any


def _tps_kernel(d2: float, dim: int) -> float:
    if dim == 2:
        return d2 * math.log(d2) if d2 > 1e-24 else 0.0
    return math.sqrt(max(d2, 0.0))


def _solve_linear_system(mat_a: list[list[float]], rhs: list[list[float]]) -> list[list[float]]:
    n = len(mat_a)
    cols = len(rhs[0])
    aug = [list(mat_a[r]) + list(rhs[r]) for r in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[piv][col]) < 1e-14:
            aug[piv][col] = 1e-12
        aug[col], aug[piv] = aug[piv], aug[col]
        inv = 1.0 / aug[col][col]
        for j in range(col, n + cols):
            aug[col][j] *= inv
        for r in range(n):
            if r == col or abs(aug[r][col]) < 1e-16:
                continue
            factor = aug[r][col]
            for j in range(col, n + cols):
                aug[r][j] -= factor * aug[col][j]
    return [aug[r][n:] for r in range(n)]


def fit_tps(src_pts: list[tuple[float, ...]], dst_uv: list[tuple[float, float]], reg: float = 1e-7) -> dict[str, Any]:
    n = len(src_pts)
    if not n or n != len(dst_uv):
        raise ValueError("Expected corresponding source and destination landmarks")
    dim = len(src_pts[0])
    if dim not in (2, 3) or any(len(p) != dim for p in src_pts) or any(len(uv) != 2 for uv in dst_uv):
        raise ValueError("Inconsistent TPS landmark dimensions")
    if n < dim + 1:
        raise ValueError(f"Need at least {dim + 1} landmarks for {dim}D TPS, got {n}")
    center = [sum(p[d] for p in src_pts) / n for d in range(dim)]
    centered = [[p[d] - center[d] for d in range(dim)] for p in src_pts]
    mean_r2 = sum(sum(v * v for v in row) for row in centered) / n
    scale = max(math.sqrt(mean_r2), 1e-6)
    ctrl = [[row[d] / scale for d in range(dim)] for row in centered]

    size = n + dim + 1
    sys_mat = [[0.0] * size for _ in range(size)]
    for i in range(n):
        for j in range(n):
            d2 = sum((ctrl[i][d] - ctrl[j][d]) ** 2 for d in range(dim))
            sys_mat[i][j] = _tps_kernel(d2, dim) + (reg if i == j else 0.0)
        sys_mat[i][n] = 1.0
        sys_mat[n][i] = 1.0
        for d in range(dim):
            sys_mat[i][n + 1 + d] = ctrl[i][d]
            sys_mat[n + 1 + d][i] = ctrl[i][d]
    rhs = [[dst_uv[i][0], dst_uv[i][1]] for i in range(n)] + [[0.0, 0.0] for _ in range(dim + 1)]
    sol = _solve_linear_system(sys_mat, rhs)
    return {"ctrl": ctrl, "center": center, "scale": scale, "dim": dim, "weights": sol[:n], "affine": sol[n:]}
