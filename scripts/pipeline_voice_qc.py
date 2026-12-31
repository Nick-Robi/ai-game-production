from __future__ import annotations

import cmath
import math
from pathlib import Path
import re
import statistics
from typing import Any

F0_BANDS: dict[str, tuple[float, float]] = {"male": (80.0, 185.0), "contralto": (155.0, 240.0), "female": (175.0, 335.0)}
SOTTO_VOCE_VOICED_RATIO_MIN = 0.08
MAX_DC_OFFSET = 0.005
MIN_WARMTH_PCT = 3.0
MIN_AIR_PCT = 0.4
CAST_SEP_FEATURES = ("f0_min", "f0_modal_mean", "f0_expressive_max", "breathiness_h1_h2_db", "consonant_onset_ms", "wpm")
WEAK_CUT_WORDS = frozenset({"a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for", "with", "by", "from", "as", "is", "are", "was", "were", "be", "that", "this", "it", "if", "so"})
BOOTH_BLOCK_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3, "E": 4}
HIGH_STRAIN_CUES = frozenset({"crying", "shout", "scream", "death", "indignant_clipped_rise", "exertion_max"})
LFS_HEADER = b"version https://git-lfs.github.com/spec/v1"
LFS_OID_RE = re.compile(r"^oid sha256:([0-9a-f]{64})$")
LFS_SIZE_RE = re.compile(r"^size (\d+)$")


def _safe_num(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def inspect_git_lfs_pointer(path: Path, *, expected_channels: int = 1, expected_sampwidth: int = 2, expected_sr: int = 48000, expected_frames: int | None = None) -> dict[str, Any] | None:
    raw = path.read_bytes()[:512]
    if not raw.startswith(LFS_HEADER):
        return None
    try:
        lines = [ln.strip() for ln in raw.decode("utf-8").splitlines() if ln.strip()]
    except UnicodeDecodeError:
        return {"is_lfs": True, "valid": False, "errors": ["Malformed non-UTF-8 Git LFS pointer"], "metrics": {"git_lfs_pointer": True}}
    oid = next((m.group(1) for ln in lines[1:] if (m := LFS_OID_RE.match(ln))), None)
    size_bytes = next((int(m.group(1)) for ln in lines[1:] if (m := LFS_SIZE_RE.match(ln))), None)
    errors: list[str] = []
    if oid is None:
        errors.append("Git LFS v1 pointer missing valid 'oid sha256:<64-hex>'")
    if size_bytes is None or size_bytes <= 44:
        errors.append("Git LFS v1 pointer missing valid 'size' (> 44 bytes for PCM WAV)")
    frame_bytes, pcm_ok, inferred_frames, inferred_ms = max(1, expected_channels * expected_sampwidth), False, None, None
    if size_bytes is not None and size_bytes > 44:
        payload = size_bytes - 44
        if expected_frames is not None:
            exp_total = 44 + expected_frames * frame_bytes
            pcm_ok = size_bytes == exp_total
            if not pcm_ok:
                errors.append(f"Git LFS WAV size {size_bytes} != expected 44 + {expected_frames}*{frame_bytes} ({exp_total})")
        elif not (pcm_ok := (payload % frame_bytes == 0)):
            errors.append(f"Git LFS WAV payload size {payload} not aligned to {frame_bytes}-byte PCM frame")
        inferred_frames, inferred_ms = payload // frame_bytes, round(1000.0 * (payload // frame_bytes) / max(1, expected_sr), 2)
    return {"is_lfs": True, "valid": not errors, "errors": errors, "metrics": {"git_lfs_pointer": True, "lfs_oid_sha256": oid, "lfs_size_bytes": size_bytes, "lfs_pcm_size_valid": pcm_ok, "inferred_frames": inferred_frames, "inferred_duration_ms": inferred_ms}}


def detect_loop_seam_click(channels: list[list[float]], *, max_seam_delta: float = 0.03) -> tuple[bool, float, float, float]:
    seam_delta = max(abs(ch[0] - ch[-1]) for ch in channels)
    boundary_peak = max(max(abs(ch[0]), abs(ch[-1])) for ch in channels)
    seam_residual, click = 0.0, False
    for ch in channels:
        if len(ch) >= 4:
            step_res = abs((ch[0] - ch[-1]) - 0.5 * ((ch[-1] - ch[-2]) + (ch[1] - ch[0])))
            ch_res = max(step_res, abs(ch[1] - 2.0 * ch[0] + ch[-1]), abs(ch[0] - 2.0 * ch[-1] + ch[-2]))
            d2_vals = sorted(abs(ch[i + 1] - 2.0 * ch[i] + ch[i - 1]) for i in (list(range(4, min(36, len(ch) - 4))) + list(range(max(4, len(ch) - 36), len(ch) - 4)))) if len(ch) >= 16 else []
            interior_d2 = d2_vals[int(0.85 * (len(d2_vals) - 1))] if d2_vals else 0.0
            seam_residual = max(seam_residual, ch_res)
            click = click or ch_res > max(max_seam_delta, 2.5 * interior_d2)
        else:
            ch_res = abs(ch[0] - ch[-1])
            seam_residual = max(seam_residual, ch_res)
            click = click or ch_res > max_seam_delta
    return click, seam_delta, seam_residual, boundary_peak


def _fft_radix2(buf: list[complex]) -> list[complex]:
    n, out, j = len(buf), list(buf), 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j, bit = j ^ bit, bit >> 1
        j ^= bit
        if i < j:
            out[i], out[j] = out[j], out[i]
    size = 2
    while size <= n:
        half, w_step = size >> 1, cmath.exp(-2j * math.pi / size)
        for start in range(0, n, size):
            w = 1.0 + 0j
            for k in range(half):
                u, v = out[start + k], out[start + k + half] * w
                out[start + k], out[start + k + half], w = u + v, u - v, w * w_step
        size <<= 1
    return out


def estimate_spectral_warmth_air(mono: list[float], sample_rate: int) -> tuple[float, float]:
    fft_n = 1024
    if len(mono) < fft_n:
        return 0.0, 0.0
    hann = [0.5 * (1.0 - math.cos(2.0 * math.pi * i / (fft_n - 1))) for i in range(fft_n)]
    starts = list(range(0, len(mono) - fft_n + 1, fft_n // 2))
    active = [s for s in starts if math.sqrt(sum(x * x for x in mono[s : s + fft_n]) / fft_n) > 0.01] or starts[:1]
    picked = active[:: max(1, len(active) // 8)][:8]
    warmth_e = air_e = total_e = 0.0
    bin_hz = sample_rate / float(fft_n)
    for s in picked:
        spec = _fft_radix2([complex(mono[s + i] * hann[i], 0.0) for i in range(fft_n)])
        for k in range(1, fft_n // 2 + 1):
            p, freq = spec[k].real * spec[k].real + spec[k].imag * spec[k].imag, k * bin_hz
            total_e += p
            warmth_e += p if freq < 300.0 else 0.0
            air_e += p if freq > 4000.0 else 0.0
    return (0.0, 0.0) if total_e <= 1e-18 else (round(100.0 * warmth_e / total_e, 3), round(100.0 * air_e / total_e, 3))


def estimate_yin_median_f0(mono: list[float], sample_rate: int, *, f_min: float = 65.0, f_max: float = 420.0, threshold: float = 0.15) -> tuple[float | None, float, int]:
    decim = max(1, sample_rate // 8000)
    eff_sr = sample_rate / float(decim)
    sig = [sum(mono[i : i + decim]) / decim for i in range(0, len(mono) - decim + 1, decim)] if decim > 1 else list(mono)
    tau_min, tau_max = max(2, int(eff_sr / f_max)), max(4, int(eff_sr / f_min))
    win = max(tau_max * 2, 256)
    if len(sig) < win:
        return None, 0.0, 0
    starts, active_frames, voiced_f0s = list(range(0, len(sig) - win + 1, max(64, win // 2))), 0, []
    for s in starts[:: max(1, len(starts) // 32)][:32]:
        seg = sig[s : s + win]
        if math.sqrt(sum(x * x for x in seg) / win) < 0.015:
            continue
        active_frames, half, cmndf, running = active_frames + 1, win - tau_max, [1.0] * (tau_max + 1), 0.0
        for tau in range(1, tau_max + 1):
            acc = sum((seg[j] - seg[j + tau]) ** 2 for j in range(half))
            running += acc
            cmndf[tau] = (acc * tau / running) if running > 1e-18 else 1.0
        chosen = None
        for tau in range(tau_min, tau_max):
            if cmndf[tau] < threshold:
                while tau + 1 < tau_max and cmndf[tau + 1] < cmndf[tau]:
                    tau += 1
                chosen = tau
                break
        if chosen is not None:
            s0, s1, s2 = cmndf[chosen - 1], cmndf[chosen], cmndf[chosen + 1]
            denom = 2.0 * (2.0 * s1 - s2 - s0)
            better = chosen + ((s2 - s0) / denom if abs(denom) > 1e-12 else 0.0)
            if better > 0.0 and f_min <= (f0 := eff_sr / better) <= f_max:
                voiced_f0s.append(f0)
    return (round(statistics.median(voiced_f0s), 2) if voiced_f0s else None), round((len(voiced_f0s) / active_frames) if active_frames else 0.0, 4), active_frames


def analyze_voice_acoustic_qc(channels: list[list[float]], sample_rate: int, *, f0_band: str | None = None, word_count: int | None = None) -> tuple[list[str], dict[str, Any]]:
    n_frames = len(channels[0]) if channels else 0
    if n_frames == 0:
        return ["Empty PCM channel data"], {}
    mono = channels[0] if len(channels) == 1 else [sum(ch[i] for ch in channels) / len(channels) for i in range(n_frames)]
    dc_offset = round(abs(sum(mono) / n_frames), 6)
    errors: list[str] = []
    metrics: dict[str, Any] = {"dc_offset": dc_offset}
    if dc_offset > MAX_DC_OFFSET:
        errors.append(f"DC offset {dc_offset:.5f} exceeds <= {MAX_DC_OFFSET} ceiling")
    if word_count is not None and word_count > 0:
        dur_s = n_frames / float(max(1, sample_rate))
        min_d, max_d = max(1.15, word_count * 0.16), min(5.50, max(3.6, word_count * 0.62 + 0.8))
        metrics["word_duration_window_s"] = [round(min_d, 2), round(max_d, 2)]
        if dur_s < min_d or dur_s > max_d:
            errors.append(f"Clip duration {dur_s:.2f}s outside word-count window [{min_d:.2f}s, {max_d:.2f}s] for {word_count} words")
    if f0_band is not None:
        if f0_band not in F0_BANDS:
            return errors + [f"Unsupported f0_band '{f0_band}' (expected {sorted(F0_BANDS)})"], metrics
        warmth, air = estimate_spectral_warmth_air(mono, sample_rate)
        med_f0, voiced_ratio, active = estimate_yin_median_f0(mono, sample_rate)
        sotto_bypass = voiced_ratio < SOTTO_VOCE_VOICED_RATIO_MIN
        lo_hz, hi_hz = F0_BANDS[f0_band]
        metrics.update({"warmth_lt_300hz_pct": warmth, "air_gt_4khz_pct": air, "yin_median_f0_hz": med_f0, "voiced_ratio": voiced_ratio, "active_f0_frames": active, "sotto_voce_bypass": sotto_bypass, "f0_band": f0_band})
        if warmth < MIN_WARMTH_PCT:
            errors.append(f"Spectral warmth (<300 Hz) {warmth:.2f}% below >= {MIN_WARMTH_PCT}% floor")
        if air < MIN_AIR_PCT:
            errors.append(f"Spectral air (>4 kHz) {air:.2f}% below >= {MIN_AIR_PCT}% floor")
        if not sotto_bypass and (med_f0 is None or med_f0 < lo_hz or med_f0 > hi_hz):
            errors.append(f"YIN median F0 {med_f0} Hz outside {f0_band} band [{lo_hz}, {hi_hz}] Hz")
    return errors, metrics


def audit_cast_separation(doc: dict[str, Any], *, min_distance: float = 0.78) -> dict[str, Any]:
    if not math.isfinite(min_distance) or min_distance <= 0.0:
        return {"valid": False, "errors": ["min_distance must be finite > 0"], "metrics": {}}
    raw = doc.get("profiles", doc.get("cast", doc.get("characters"))) if isinstance(doc, dict) else None
    if not isinstance(raw, list) or len(raw) < 2:
        return {"valid": False, "errors": ["Cast separation audit requires >= 2 profile objects"], "metrics": {}}
    errors: list[str] = []
    parsed: list[tuple[str, str | None, list[float]]] = []
    for idx, row in enumerate(raw):
        if not isinstance(row, dict):
            errors.append(f"profiles[{idx}]: expected JSON object")
            continue
        cid = str(row.get("character_id") or row.get("id") or f"char_{idx}")
        alias = str(row.get("alias_of") or row.get("alias_group") or "").strip() or None
        src = row.get("acoustic_profile") if isinstance(row.get("acoustic_profile"), dict) else row
        vec: list[float] = []
        for feat in CAST_SEP_FEATURES:
            num = _safe_num(src.get(feat, src.get("wpm_conversational") if feat == "wpm" else None))
            if num is None:
                errors.append(f"{cid}: missing or non-finite feature '{feat}'")
                break
            vec.append(num)
        if len(vec) == 6:
            parsed.append((cid, alias, vec))
    if len(parsed) < 2:
        return {"valid": False, "errors": errors or ["Insufficient valid profiles"], "metrics": {}}
    n, means = len(parsed), [sum(p[2][d] for p in parsed) / len(parsed) for d in range(6)]
    stds = [math.sqrt(sum((p[2][d] - means[d]) ** 2 for p in parsed) / n) for d in range(6)]
    zvecs = [[(p[2][d] - means[d]) / stds[d] if stds[d] > 1e-12 else 0.0 for d in range(6)] for p in parsed]
    collisions, checked, min_pair = [], 0, None
    for i in range(n):
        a_id, a_al, _ = parsed[i]
        for j in range(i + 1, n):
            b_id, b_al, _ = parsed[j]
            if a_al == b_id or b_al == a_id or (a_al and a_al == b_al):
                continue
            checked += 1
            dist = math.sqrt(sum((zvecs[i][d] - zvecs[j][d]) ** 2 for d in range(6)))
            min_pair = dist if (min_pair is None or dist < min_pair) else min_pair
            if dist < min_distance:
                collisions.append({"pair": [a_id, b_id], "distance": round(dist, 4)})
                errors.append(f"Cast separation collision ({a_id}, {b_id}): z-distance {dist:.4f} < {min_distance:.2f}")
    return {"valid": not errors, "errors": errors, "metrics": {"profiles_checked": n, "non_alias_pairs_checked": checked, "min_distance_threshold": min_distance, "min_pair_distance": round(min_pair, 4) if min_pair is not None else None, "collisions": sorted(collisions, key=lambda c: c["distance"])}}


def evaluate_picture_cut_cue(text: str, *, budget_ms: float, estimate_ms: float | None = None, wpm: float = 150.0) -> dict[str, Any]:
    b_val, wpm_val = _safe_num(budget_ms), _safe_num(wpm)
    if b_val is None or b_val <= 0.0 or wpm_val is None or wpm_val <= 0.0:
        return {"valid": False, "errors": ["budget_ms and wpm must be finite > 0"], "cue": {}}
    words = [w for w in re.findall(r"[A-Za-z0-9'-]+", text or "") if w]
    e_val = _safe_num(estimate_ms) if estimate_ms is not None else (max(1, len(words)) / wpm_val) * 60000.0
    if e_val is None or e_val <= 0.0:
        return {"valid": False, "errors": ["estimate_ms must be finite > 0"], "cue": {}}
    if e_val > 1.1 * b_val:
        idx = min(len(words) - 1, max(0, int((b_val / e_val) * len(words)))) if words else 0
        while words and idx < len(words) - 1 and words[idx].lower().strip("'-") in WEAK_CUT_WORDS:
            idx += 1
        cue = {"mode": "carry_across_cut", "budget_ms": round(b_val, 2), "estimate_ms": round(e_val, 2), "overflow_ms": round(e_val - b_val, 2), "anchor_word_index": idx, "anchor_word": words[idx] if words else ""}
    elif e_val < 0.9 * b_val:
        cue = {"mode": "hold_reaction_tail", "budget_ms": round(b_val, 2), "estimate_ms": round(e_val, 2), "reaction_tail_ms": round(b_val - e_val, 2)}
    else:
        cue = {"mode": "land_on_cut", "budget_ms": round(b_val, 2), "estimate_ms": round(e_val, 2), "delta_ms": round(e_val - b_val, 2)}
    return {"valid": True, "errors": [], "cue": cue}


def evaluate_picture_cut_batch(doc: Any, *, wpm: float = 150.0) -> dict[str, Any]:
    if isinstance(doc, dict) and "text" in doc and "budget_ms" in doc:
        return evaluate_picture_cut_cue(str(doc["text"]), budget_ms=doc["budget_ms"], estimate_ms=doc.get("estimate_ms"), wpm=doc.get("wpm", wpm))
    rows = doc.get("cues", doc.get("lines")) if isinstance(doc, dict) else (doc if isinstance(doc, list) else None)
    if not isinstance(rows, list) or not rows:
        return {"valid": False, "errors": ["Expected cue object or non-empty list/cues array"], "cues": []}
    errors, cues = [], []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"cues[{idx}]: expected object")
            continue
        res = evaluate_picture_cut_cue(str(row.get("text", "")), budget_ms=row.get("budget_ms"), estimate_ms=row.get("estimate_ms"), wpm=row.get("wpm", wpm))
        errors.extend(f"cues[{idx}]: {e}" for e in res["errors"])
        cues.append({**({"line_id": row["line_id"]} if "line_id" in row else {}), **res["cue"]})
    return {"valid": not errors, "errors": errors, "cues": cues}


def audit_booth_clock(schedule: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(schedule, dict) or not isinstance(schedule.get("blocks"), list) or not schedule["blocks"]:
        return {"valid": False, "errors": ["Booth schedule requires a non-empty 'blocks' list"], "metrics": {}}
    errors: list[str] = []
    prev_ord, total_work_s, cont_s, max_cont_s, high_strain, breaks = -1, 0.0, 0.0, 0.0, False, 0
    for idx, blk in enumerate(schedule["blocks"]):
        if not isinstance(blk, dict):
            errors.append(f"blocks[{idx}]: expected object")
            continue
        dur_s = _safe_num(blk.get("duration_s"))
        if dur_s is None or dur_s < 0.0:
            errors.append(f"blocks[{idx}]: invalid duration_s {blk.get('duration_s')!r}")
            continue
        if str(blk.get("kind", "vocal")).strip().lower() == "hydration_break":
            breaks += 1
            if dur_s < 600.0:
                errors.append(f"blocks[{idx}]: hydration break {dur_s:.0f}s < mandatory 600s minimum")
            else:
                cont_s = 0.0
            continue
        code = str(blk.get("block", "")).strip().upper()
        if code not in BOOTH_BLOCK_ORDER:
            errors.append(f"blocks[{idx}]: invalid booth block '{code}' (expected A-E)")
            continue
        if BOOTH_BLOCK_ORDER[code] < prev_ord:
            errors.append(f"blocks[{idx}]: block '{code}' out of vocal-safety order (must progress A->E)")
        prev_ord = max(prev_ord, BOOTH_BLOCK_ORDER[code])
        has_strain = bool(blk.get("high_strain")) or bool({str(c).strip().lower() for c in (blk.get("cues") or [])} & HIGH_STRAIN_CUES)
        if has_strain and code != "D":
            errors.append(f"blocks[{idx}]: high-strain cues must be isolated to Block D (found in Block {code})")
        high_strain, total_work_s, cont_s = (high_strain or code == "D" or has_strain), total_work_s + dur_s, cont_s + dur_s
        max_cont_s = max(max_cont_s, cont_s)
        if cont_s > 3000.0:
            errors.append(f"blocks[{idx}]: continuous vocal work {cont_s:.0f}s exceeds 3000s limit without >=600s hydration break")
        if (post_b := _safe_num(blk.get("hydration_break_s"))) is not None and post_b > 0.0:
            breaks += 1
            cont_s = 0.0 if post_b >= 600.0 else cont_s
            if post_b < 600.0:
                errors.append(f"blocks[{idx}]: hydration_break_s {post_b:.0f}s < mandatory 600s minimum")
    cap_min = 120 if high_strain else 240
    total_min = round(total_work_s / 60.0, 2)
    if total_work_s > cap_min * 60.0:
        errors.append(f"Total vocal session {total_min:.1f} min exceeds {cap_min} min cap ({'Block D high-strain' if high_strain else 'standard'})")
    if high_strain and schedule.get("stress_notice_required") is False:
        errors.append("High-strain Block D session requires stress_notice_required=true")
    return {"valid": not errors, "errors": errors, "metrics": {"high_strain_session": high_strain, "session_cap_min": cap_min, "total_work_min": total_min, "max_continuous_s": round(max_cont_s, 1), "hydration_breaks": breaks}}
