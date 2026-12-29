from __future__ import annotations

import math
import statistics
from typing import Any


def _chi2_sf(chi2_val: float, df: int) -> float:
    if chi2_val <= 0.0:
        return 1.0
    if df <= 0:
        raise ValueError("df must be >= 1")
    if df == 1:
        return math.erfc(math.sqrt(chi2_val / 2.0))
    a = 0.5 * df
    x = 0.5 * chi2_val
    if x < a + 1.0:
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(200):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, min(1.0, 1.0 - p))
    tiny = 1e-30
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 200):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    q = h * math.exp(-x + a * math.log(x) - math.lgamma(a))
    return max(0.0, min(1.0, q))


def check_srm(
    observed_counts: list[int], expected_ratios: list[float], *, threshold_p: float = 0.001
) -> dict[str, Any]:
    if len(observed_counts) < 2 or len(observed_counts) != len(expected_ratios):
        raise ValueError("observed_counts and expected_ratios must match with >= 2 arms")
    total_n = sum(observed_counts)
    ratio_sum = sum(expected_ratios)
    if total_n <= 0 or ratio_sum <= 0:
        return {"total_n": total_n, "chi2": 0.0, "p_value": 1.0, "srm_detected": False}

    chi2_val = 0.0
    for obs, ratio in zip(observed_counts, expected_ratios):
        exp = total_n * (ratio / ratio_sum)
        if exp <= 0:
            raise ValueError("expected arm count must be > 0")
        chi2_val += ((obs - exp) ** 2) / exp

    p_val = _chi2_sf(chi2_val, len(observed_counts) - 1)
    return {
        "total_n": total_n,
        "chi2": round(chi2_val, 6),
        "p_value": round(p_val, 8),
        "srm_detected": p_val < threshold_p,
    }


def cuped_adjust(
    control_xy: list[tuple[float, float]],
    treatment_xy: list[tuple[float, float]],
) -> dict[str, Any]:
    pooled = control_xy + treatment_xy
    if len(pooled) < 4 or len(control_xy) < 2 or len(treatment_xy) < 2:
        raise ValueError("CUPED requires >= 2 observations per arm")

    xs = [x for x, _ in pooled]
    ys = [y for _, y in pooled]
    mu_x = statistics.fmean(xs)
    mu_y = statistics.fmean(ys)
    n = len(pooled)
    var_x = sum((x - mu_x) ** 2 for x in xs) / (n - 1)
    cov_xy = sum((x - mu_x) * (y - mu_y) for x, y in pooled) / (n - 1)
    theta = (cov_xy / var_x) if var_x > 1e-12 else 0.0

    ctrl_raw = [y for _, y in control_xy]
    trt_raw = [y for _, y in treatment_xy]
    ctrl_adj = [y - theta * (x - mu_x) for x, y in control_xy]
    trt_adj = [y - theta * (x - mu_x) for x, y in treatment_xy]

    var_raw_diff = (statistics.variance(ctrl_raw) / len(ctrl_raw)) + (
        statistics.variance(trt_raw) / len(trt_raw)
    )
    var_adj_diff = (statistics.variance(ctrl_adj) / len(ctrl_adj)) + (
        statistics.variance(trt_adj) / len(trt_adj)
    )
    reduction = max(0.0, 1.0 - (var_adj_diff / var_raw_diff)) if var_raw_diff > 1e-15 else 0.0

    return {
        "theta": round(theta, 6),
        "pooled_mean_x": round(mu_x, 6),
        "raw_effect": round(statistics.fmean(trt_raw) - statistics.fmean(ctrl_raw), 6),
        "cuped_effect": round(statistics.fmean(trt_adj) - statistics.fmean(ctrl_adj), 6),
        "raw_se": round(math.sqrt(max(0.0, var_raw_diff)), 6),
        "cuped_se": round(math.sqrt(max(0.0, var_adj_diff)), 6),
        "variance_reduction_pct": round(reduction * 100.0, 2),
        "control_adjusted": ctrl_adj,
        "treatment_adjusted": trt_adj,
    }


def msprt_test(
    control_vals: list[float],
    treatment_vals: list[float],
    *,
    tau: float = 0.2,
    alpha: float = 0.05,
) -> dict[str, Any]:
    if len(control_vals) < 2 or len(treatment_vals) < 2:
        raise ValueError("mSPRT requires >= 2 observations per arm")
    if tau <= 0 or not (0 < alpha < 1):
        raise ValueError("tau must be > 0 and alpha in (0, 1)")

    mean_c = statistics.fmean(control_vals)
    mean_t = statistics.fmean(treatment_vals)
    delta = mean_t - mean_c
    v_n = (statistics.variance(control_vals) / len(control_vals)) + (
        statistics.variance(treatment_vals) / len(treatment_vals)
    )
    if v_n <= 1e-15:
        significant = abs(delta) > 0
        return {
            "effect": round(delta, 6),
            "lambda_n": float("inf") if significant else 1.0,
            "always_valid_p": 0.0 if significant else 1.0,
            "ci_low": round(delta, 6),
            "ci_high": round(delta, 6),
            "significant": significant,
        }

    tau2 = tau * tau
    exponent = min(700.0, (tau2 * delta * delta) / (2.0 * v_n * (v_n + tau2)))
    lambda_n = math.sqrt(v_n / (v_n + tau2)) * math.exp(exponent)
    p_val = min(1.0, 1.0 / max(lambda_n, 1e-300))

    radius = math.sqrt(
        ((2.0 * v_n * (v_n + tau2)) / tau2)
        * math.log((1.0 / alpha) * math.sqrt((v_n + tau2) / v_n))
    )
    return {
        "effect": round(delta, 6),
        "lambda_n": round(lambda_n, 6),
        "always_valid_p": round(p_val, 8),
        "ci_low": round(delta - radius, 6),
        "ci_high": round(delta + radius, 6),
        "significant": p_val < alpha,
    }
