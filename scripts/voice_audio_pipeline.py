#!/usr/bin/env python3

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import random
import re
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.pipeline_pcm_wav import read_pcm_wav, write_pcm_wav
from scripts.pipeline_voice_qc import (
    analyze_voice_acoustic_qc,
    audit_booth_clock,
    audit_cast_separation,
    detect_loop_seam_click,
    evaluate_picture_cut_batch,
    evaluate_picture_cut_cue,
    inspect_git_lfs_pointer,
)

SCHEMA_VERSION = "1.0.0"

ALLOWED_AUDIO_MODELS: dict[str, dict[str, str]] = {
    "elevenlabs-v3": {"runtime": "commercial_api", "license": "Commercial-API-Licensed-Voice", "domain": "tts_sts_audio_tags"},
    "elevenlabs-v4": {"runtime": "commercial_api", "license": "Commercial-API-Licensed-Voice", "domain": "tts_sts_audio_tags"},
    "elevenlabs-sfx": {"runtime": "commercial_api", "license": "Commercial-API-Clean", "domain": "sfx_generation"},
    "elevenlabs-music": {"runtime": "commercial_api", "license": "Commercial-API-Clean", "domain": "music_generation"},
    "indextts2": {"runtime": "local_rtx5080", "license": "Apache-2.0", "domain": "expressive_tts"},
    "qwen3-tts": {"runtime": "local_rtx5080", "license": "Apache-2.0", "domain": "multilingual_tts"},
    "cosyvoice-2": {"runtime": "local_rtx5080", "license": "Apache-2.0", "domain": "streaming_instruct_tts"},
    "cosyvoice-3": {"runtime": "local_rtx5080", "license": "Apache-2.0", "domain": "streaming_instruct_tts"},
    "chatterbox": {"runtime": "local_rtx5080", "license": "MIT", "domain": "expressive_tts"},
    "dia": {"runtime": "local_rtx5080", "license": "Apache-2.0", "domain": "multi_speaker_dialogue_tts"},
    "kokoro-82m": {"runtime": "local_rtx5080", "license": "Apache-2.0", "domain": "lightweight_ui_screenreader_tts"},
    "audio2face-3d": {"runtime": "local_rtx5080", "license": "NVIDIA-Open-Source", "domain": "arkit52_facial_visemes"},
    "rhubarb": {"runtime": "local_cpu", "license": "MIT", "domain": "2d_visemes"},
    "whisperx": {"runtime": "local_rtx5080", "license": "BSD-4-Clause", "domain": "forced_alignment_subtitles"},
    "stable-audio-open": {"runtime": "local_rtx5080", "license": "Stability-Community-Commercial", "domain": "sfx_foley"},
    "stable-audio-3": {"runtime": "local_rtx5080", "license": "Commercial-API-or-License", "domain": "sfx_music"},
    "ace-step-1.5": {"runtime": "local_rtx5080", "license": "MIT", "domain": "adaptive_music"},
    "bs-roformer": {"runtime": "local_rtx5080", "license": "MIT", "domain": "stem_separation"},
    "htdemucs": {"runtime": "local_rtx5080", "license": "MIT", "domain": "stem_separation"},
    "faust": {"runtime": "local_cpu", "license": "LGPL-compiler-unrestricted-output", "domain": "procedural_dsp"},
    "supercollider": {"runtime": "local_cpu", "license": "GPL-tool-unrestricted-output", "domain": "procedural_dsp"},
}

BLOCKED_AUDIO_MODELS: dict[str, str] = {
    "f5-tts": "CC-BY-NC-4.0 non-commercial license; use IndexTTS2, Qwen3-TTS, CosyVoice 2/3, Chatterbox, Dia, or ElevenLabs v3/v4.",
    "fish-speech": "CC-BY-NC-SA-4.0 non-commercial copyleft license; blocked for commercial games.",
    "mmaudio": "Non-commercial research license; use ElevenLabs SFX, Stable Audio Open/3, or Faust/SuperCollider DSP.",
    "suno": "Major-label copyright litigation & disputed commercial ownership; hard-blocked from shipping game builds.",
    "udio": "Major-label copyright litigation & disputed commercial ownership; hard-blocked from shipping game builds.",
    "hume-octave": "Deprecated/sunset voice API; migrate to ElevenLabs v3/v4 or local IndexTTS2/CosyVoice 3.",
    "openai-tts-1": "Legacy low-expressiveness deprecated TTS model; use ElevenLabs v3/v4 or local expressive stack.",
    "tts-1": "Legacy low-expressiveness deprecated TTS model; use ElevenLabs v3/v4 or local expressive stack.",
}

UNSAFE_WEIGHT_SUFFIXES = (".pkl", ".pickle", ".ckpt", ".pt", ".pth")


def canonical_audio_model_id(raw: str) -> str:
    return re.sub(r"[\s_\[\]()]+", "-", raw.strip().lower()).strip("-")


@dataclass(frozen=True)
class AudioModelDecision:
    model: str
    allowed: bool
    runtime: str
    license: str
    reason: str


def _matches_model_token(norm: str, token: str) -> bool:
    return bool(re.search(r"(?:^|[^a-z0-9])" + re.escape(token) + r"(?:$|[^a-z0-9])", norm))


def check_audio_model(model_name: str, *, weight_file: str = "") -> AudioModelDecision:
    raw = model_name.strip()
    norm = canonical_audio_model_id(raw)
    if weight_file and weight_file.lower().endswith(UNSAFE_WEIGHT_SUFFIXES):
        return AudioModelDecision(model=raw, allowed=False, runtime="blocked", license="UNSAFE_PICKLE", reason=f"Unsafe pickle checkpoint '{weight_file}'; require .safetensors or .onnx weights.")
    for blocked, reason in BLOCKED_AUDIO_MODELS.items():
        if norm == blocked or _matches_model_token(norm, blocked):
            return AudioModelDecision(model=raw, allowed=False, runtime="blocked", license="BLOCKED", reason=reason)
    if norm in ALLOWED_AUDIO_MODELS:
        info = ALLOWED_AUDIO_MODELS[norm]
        return AudioModelDecision(model=raw, allowed=True, runtime=info["runtime"], license=info["license"], reason=f"Approved 2026 commercial-safe audio/voice model ({info['domain']}).")
    return AudioModelDecision(model=raw, allowed=False, runtime="unknown", license="UNVERIFIED", reason=f"Audio/voice model '{raw}' is not on the verified commercial-safe allowlist.")


def _lin_to_dbfs(val: float) -> float:
    return -144.0 if val <= 1e-12 else 20.0 * math.log10(val)


def _approx_true_peak_4x(samples: list[float]) -> float:
    if not samples:
        return 0.0
    peak = max(abs(x) for x in samples)
    n = len(samples)
    if n < 4:
        return peak
    for i in range(1, n - 2):
        y0, y1, y2, y3 = samples[i - 1], samples[i], samples[i + 1], samples[i + 2]
        if max(abs(y1), abs(y2)) < peak * 0.65:
            continue
        for t in (0.25, 0.5, 0.75):
            t2 = t * t
            t3 = t2 * t
            interp = 0.5 * (
                (2.0 * y1)
                + (-y0 + y2) * t
                + (2.0 * y0 - 5.0 * y1 + 4.0 * y2 - y3) * t2
                + (-y0 + 3.0 * y1 - 3.0 * y2 + y3) * t3
            )
            a = abs(interp)
            if a > peak:
                peak = a
    return peak


def _apply_biquad(samples: list[float], b0: float, b1: float, b2: float, a1: float, a2: float) -> list[float]:
    out = [0.0] * len(samples)
    z1 = 0.0
    z2 = 0.0
    for i, x in enumerate(samples):
        y = b0 * x + z1
        z1 = b1 * x - a1 * y + z2
        z2 = b2 * x - a2 * y
        out[i] = y
    return out


def _k_weight_channel(samples: list[float], sample_rate: int) -> list[float]:
    fs = float(max(8000, sample_rate))
    # WHY(spec): ITU-R BS.1770-5 stage 1 head-effects high-shelf: +4 dB at 1681.97 Hz.
    f0_1 = 1681.974450955533
    g_db = 3.999843853973347
    q_1 = 0.7071752369554196
    k1 = math.tan(math.pi * f0_1 / fs)
    vh = 10.0 ** (g_db / 20.0)
    vb = vh ** 0.4996667741545416
    a0_1 = 1.0 + k1 / q_1 + k1 * k1
    b0_1 = (vh + vb * k1 / q_1 + k1 * k1) / a0_1
    b1_1 = 2.0 * (k1 * k1 - vh) / a0_1
    b2_1 = (vh - vb * k1 / q_1 + k1 * k1) / a0_1
    a1_1 = 2.0 * (k1 * k1 - 1.0) / a0_1
    a2_1 = (1.0 - k1 / q_1 + k1 * k1) / a0_1

    # WHY(spec): ITU-R BS.1770-5 stage 2 RLB high-pass at 38.14 Hz.
    f0_2 = 38.13547087602444
    q_2 = 0.5003270373238773
    k2 = math.tan(math.pi * f0_2 / fs)
    a0_2 = 1.0 + k2 / q_2 + k2 * k2
    b0_2 = 1.0
    b1_2 = -2.0
    b2_2 = 1.0
    a1_2 = 2.0 * (k2 * k2 - 1.0) / a0_2
    a2_2 = (1.0 - k2 / q_2 + k2 * k2) / a0_2

    stage1 = _apply_biquad(samples, b0_1, b1_1, b2_1, a1_1, a2_1)
    return _apply_biquad(stage1, b0_2, b1_2, b2_2, a1_2, a2_2)


def _gated_lkfs_estimate(channels: list[list[float]], sample_rate: int) -> float:
    n_frames = len(channels[0]) if channels else 0
    if n_frames == 0:
        return -144.0
    k_channels = [_k_weight_channel(ch, sample_rate) for ch in channels]
    win = max(1, int(sample_rate * 0.40))
    hop = max(1, int(sample_rate * 0.10))

    block_energies: list[float] = []
    if n_frames <= win:
        ms = sum(sum(x * x for x in ch) / n_frames for ch in k_channels)
        if ms > 1e-12:
            block_energies.append(ms)
    else:
        for start in range(0, n_frames - win + 1, hop):
            end = start + win
            ms = sum(sum(ch[i] * ch[i] for i in range(start, end)) / win for ch in k_channels)
            if ms > 1e-12 and (-0.691 + 10.0 * math.log10(ms)) > -70.0:
                block_energies.append(ms)

    if not block_energies:
        return -144.0
    ungated_mean = sum(block_energies) / len(block_energies)
    ungated_lkfs = -0.691 + 10.0 * math.log10(ungated_mean)
    rel_thresh_lkfs = ungated_lkfs - 10.0
    gated = [e for e in block_energies if (-0.691 + 10.0 * math.log10(e)) >= rel_thresh_lkfs]
    return round(-0.691 + 10.0 * math.log10(sum(gated) / len(gated)), 2)


def _stereo_phase_correlation(left: list[float], right: list[float]) -> float:
    num = sum(a * b for a, b in zip(left, right))
    den_l = sum(a * a for a in left)
    den_r = sum(b * b for b in right)
    denom = math.sqrt(den_l * den_r)
    if denom <= 1e-15:
        return 1.0
    return round(max(-1.0, min(1.0, num / denom)), 4)


def analyze_wav(
    path: Path,
    *,
    target_lkfs: float = -24.0,
    lkfs_tolerance: float = 2.0,
    pre_lossy: bool = False,
    check_vo_handles: bool = False,
    require_48k: bool = True,
    require_24bit: bool = False,
    require_mono: bool = False,
    check_f0_band: str | None = None,
    check_loop_seam: bool = False,
    max_seam_delta: float = 0.03,
    word_count: int | None = None,
    expected_frames: int | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not math.isfinite(target_lkfs) or not math.isfinite(lkfs_tolerance) or lkfs_tolerance < 0:
        return {"path": str(path), "valid": False, "errors": ["Invalid loudness threshold"], "warnings": [], "metrics": {}}
    if path.is_file():
        lfs = inspect_git_lfs_pointer(
            path,
            expected_channels=1 if require_mono else 1,
            expected_sampwidth=3 if require_24bit else 2,
            expected_sr=48000,
            expected_frames=expected_frames,
        )
        if lfs is not None:
            return {"path": str(path), "valid": lfs["valid"], "errors": lfs["errors"], "warnings": ["Unhydrated Git LFS v1 pointer; PCM DSP checks skipped"], "metrics": lfs["metrics"]}
    try:
        audio = read_pcm_wav(path)
    except Exception as exc:
        return {"path": str(path), "valid": False, "errors": [str(exc)], "warnings": [], "metrics": {}}

    sr = audio["sample_rate"]
    bits = audio["bit_depth"]
    n_ch = audio["n_channels"]
    channels: list[list[float]] = audio["channels"]
    n_frames = audio["n_frames"]

    if require_48k and sr != 48000:
        errors.append(f"Sample rate {sr} Hz != required 48000 Hz studio master rate")
    if require_24bit and bits != 24:
        errors.append(f"Bit depth {bits}-bit != required 24-bit PCM master")
    if require_mono and n_ch != 1:
        errors.append(f"Channel count {n_ch} != required mono (1) for dry VO stem")

    sample_peak = max((max(abs(s) for s in ch) for ch in channels if ch), default=0.0)
    true_peak = max((_approx_true_peak_4x(ch) for ch in channels), default=0.0)
    peak_dbfs = round(_lin_to_dbfs(sample_peak), 2)
    true_peak_dbtp = round(_lin_to_dbfs(true_peak), 2)
    lkfs = _gated_lkfs_estimate(channels, sr)

    max_dbtp = -2.0 if pre_lossy else -1.0
    if true_peak_dbtp > max_dbtp + 0.05:
        errors.append(
            f"True peak {true_peak_dbtp} dBTP exceeds ceiling {max_dbtp} dBTP ({'pre-Opus/Vorbis' if pre_lossy else 'PCM'})"
        )
    if abs(lkfs - target_lkfs) > lkfs_tolerance:
        errors.append(
            f"Integrated loudness {lkfs} LKFS outside target {target_lkfs} ± {lkfs_tolerance} LKFS"
        )

    phase_corr: float | None = None
    if n_ch == 2:
        phase_corr = _stereo_phase_correlation(channels[0], channels[1])
        if phase_corr < 0.0:
            errors.append(f"Stereo-to-mono phase cancellation detected (correlation r={phase_corr} < 0.0)")

    head_db: float | None = None
    tail_db: float | None = None
    if check_vo_handles:
        handle_frames = int(sr * 0.10)
        if n_frames < handle_frames * 3:
            errors.append(f"Clip too short ({audio['duration_ms']} ms) for 100-200 ms head/tail room-tone handles")
        else:
            heads = [math.sqrt(sum(x * x for x in ch[:handle_frames]) / handle_frames) for ch in channels]
            tails = [math.sqrt(sum(x * x for x in ch[-handle_frames:]) / handle_frames) for ch in channels]
            head_db = round(_lin_to_dbfs(max(heads)), 2)
            tail_db = round(_lin_to_dbfs(max(tails)), 2)
            if min(heads + tails) <= 1e-7:
                errors.append(
                    f"Digital silence (-inf dBFS) head/tail cut detected (head={head_db} dBFS, tail={tail_db} dBFS); use matched <= -60 dBFS room tone"
                )
            elif head_db > -60.0 or tail_db > -60.0:
                errors.append(
                    f"Room-tone handle noise floor exceeds -60 dBFS (head={head_db} dBFS, tail={tail_db} dBFS)"
                )

    qc_errs, qc_metrics = analyze_voice_acoustic_qc(channels, sr, f0_band=check_f0_band, word_count=word_count)
    errors.extend(qc_errs)
    if check_loop_seam and n_frames >= 2:
        click_found, s_delta, s_res, s_peak = detect_loop_seam_click(channels, max_seam_delta=max_seam_delta)
        qc_metrics.update({"seam_delta": round(s_delta, 5), "seam_residual": round(s_res, 5), "boundary_peak": round(s_peak, 5)})
        if click_found:
            errors.append(f"Loop-seam click/discontinuity detected (seam_delta={s_delta:.4f}, seam_residual={s_res:.4f} > {max_seam_delta})")

    return {
        "path": str(path), "valid": len(errors) == 0, "errors": errors, "warnings": warnings,
        "metrics": {
            "sample_rate": sr, "bit_depth": bits, "channels": n_ch, "duration_ms": audio["duration_ms"],
            "peak_dbfs": peak_dbfs, "true_peak_dbtp": true_peak_dbtp, "loudness_lkfs": lkfs,
            "stereo_phase_correlation": phase_corr, "head_handle_dbfs": head_db, "tail_handle_dbfs": tail_db,
            **qc_metrics,
        },
    }


def normalize_wav(
    src: Path,
    dst: Path,
    *,
    target_lkfs: float = -24.0,
    max_dbtp: float = -1.0,
    add_room_tone_ms: int = 0,
    room_tone_dbfs: float = -68.0,
    seed: int = 42,
) -> dict[str, Any]:
    audio = read_pcm_wav(src)
    sr = audio["sample_rate"]
    bits = audio["bit_depth"]
    channels: list[list[float]] = [list(ch) for ch in audio["channels"]]

    cur_lkfs = _gated_lkfs_estimate(channels, sr)
    gain_db = (target_lkfs - cur_lkfs) if cur_lkfs > -140.0 else 0.0
    gain = 10.0 ** (gain_db / 20.0)
    ceiling = 10.0 ** (max_dbtp / 20.0)

    scaled = [[s * gain for s in ch] for ch in channels]
    tp = max((_approx_true_peak_4x(ch) for ch in scaled), default=0.0)
    if tp > ceiling and tp > 1e-12:
        lim_scale = (ceiling * 0.995) / tp
        scaled = [[s * lim_scale for s in ch] for ch in scaled]

    if add_room_tone_ms > 0:
        rng = random.Random(seed)
        pad_n = int(sr * (add_room_tone_ms / 1000.0))
        amp = (10.0 ** (room_tone_dbfs / 20.0)) * math.sqrt(3.0)
        heads = [[rng.uniform(-amp, amp) for _ in range(pad_n)] for _ in range(len(scaled))]
        tails = [[rng.uniform(-amp, amp) for _ in range(pad_n)] for _ in range(len(scaled))]
        combined = [heads[c] + scaled[c] + tails[c] for c in range(len(scaled))]
        post_lkfs = _gated_lkfs_estimate(combined, sr)
        if post_lkfs > -140.0:
            trim_gain = 10.0 ** ((target_lkfs - post_lkfs) / 20.0)
            trimmed_body = [[s * trim_gain for s in ch] for ch in scaled]
            tp2 = max((_approx_true_peak_4x(ch) for ch in trimmed_body), default=0.0)
            if tp2 > ceiling and tp2 > 1e-12:
                lim2 = (ceiling * 0.995) / tp2
                trimmed_body = [[s * lim2 for s in ch] for ch in trimmed_body]
            scaled = [heads[c] + trimmed_body[c] + tails[c] for c in range(len(scaled))]
        else:
            scaled = combined

    write_pcm_wav(dst, scaled, sample_rate=sr, bit_depth=bits)
    return analyze_wav(
        dst,
        target_lkfs=target_lkfs,
        pre_lossy=(max_dbtp <= -1.9),
        check_vo_handles=(add_room_tone_ms >= 100),
        require_48k=False,
    )


RHUBARB_MOUTH_SHAPES = frozenset({"A", "B", "C", "D", "E", "F", "G", "H", "X"})
_VISEME_FRAME_META_KEYS = frozenset({
    "t", "t_ms", "time_ms", "timestamp_ms", "time", "t_s", "timestamp", "timestamp_s",
    "frame", "frame_index", "timeCode", "timecode", "weights", "blendshapes", "arkit",
    "arkit_52", "visemes", "line_id", "offset_ms", "viseme_offset_ms",
    "source_duration_ms", "dub_duration_ms", "duration_ms", "sync_mode",
})


def _safe_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def _extract_frame_time(frame: dict[str, Any]) -> tuple[bool, float | None]:
    for key in ("t_ms", "time_ms", "timestamp_ms", "time", "t_s", "timestamp", "timestamp_s", "t", "timeCode", "timecode", "frame", "frame_index"):
        if key in frame:
            value = _safe_float(frame[key])
            if value is not None and key.endswith("_ms"):
                value /= 1000
            return True, value
    return False, None


def _validate_viseme_timing_meta(meta: dict[str, Any], errors: list[str], metrics: dict[str, Any]) -> None:
    off_key = "offset_ms" if "offset_ms" in meta else ("viseme_offset_ms" if "viseme_offset_ms" in meta else None)
    if off_key is not None and meta[off_key] is not None:
        off_val = _safe_float(meta[off_key])
        metrics["offset_ms"] = off_val
        if off_val is None:
            errors.append(f"Invalid non-finite/non-numeric {off_key} '{meta[off_key]}'")
        elif off_val < -125.0 or off_val > 45.0:
            errors.append(
                f"{off_key}={off_val} violates ITU-R BT.1359-1 lip-sync bounds [-125, +45] ms"
            )

    has_src = "source_duration_ms" in meta and meta["source_duration_ms"] is not None
    dub_key = "dub_duration_ms" if ("dub_duration_ms" in meta and meta["dub_duration_ms"] is not None) else (
        "duration_ms" if (has_src and "duration_ms" in meta and meta["duration_ms"] is not None) else None
    )
    if has_src:
        src_dur = _safe_float(meta["source_duration_ms"])
        metrics["source_duration_ms"] = src_dur
        if src_dur is None or src_dur <= 0:
            errors.append(f"Invalid source_duration_ms '{meta['source_duration_ms']}' (must be finite > 0)")
            src_dur = None
    else:
        src_dur = None

    if dub_key is not None:
        dub_dur = _safe_float(meta[dub_key])
        metrics["dub_duration_ms"] = dub_dur
        if dub_dur is None or dub_dur <= 0:
            errors.append(f"Invalid {dub_key} '{meta[dub_key]}' (must be finite > 0)")
            dub_dur = None
    else:
        dub_dur = None

    sync_mode = str(meta.get("sync_mode", "strict_sync"))
    if src_dur is not None and dub_dur is not None and sync_mode != "wild_sync":
        drift = abs(dub_dur - src_dur) / src_dur
        metrics["dub_drift_pct"] = round(drift * 100.0, 2)
        if drift > 0.10:
            errors.append(
                f"strict_sync dub duration {dub_dur} ms drifts {drift:.1%} from source {src_dur} ms (> ±10% corridor)"
            )


def _audit_viseme_frames(frames: list[Any], errors: list[str]) -> tuple[int, int]:
    prev_t: float | None = None
    frame_basis = None
    total_weights = 0
    for idx, frame in enumerate(frames):
        if not isinstance(frame, dict):
            errors.append(f"Frame {idx}: expected JSON object")
            continue
        indexed = "frame" in frame or "frame_index" in frame
        if frame_basis is not None and frame_basis != indexed:
            errors.append(f"Frame {idx}: mixed frame and time units")
        frame_basis = indexed
        has_t, t_val = _extract_frame_time(frame)
        if not has_t or t_val is None or t_val < 0.0:
            errors.append(f"Frame {idx}: missing, negative, or non-finite timestamp")
        else:
            if prev_t is not None and t_val <= prev_t:
                errors.append(
                    f"Frame {idx}: non-monotonic timestamp {t_val} <= previous {prev_t}"
                )
            prev_t = t_val

        weights_obj: Any = None
        for wkey in ("weights", "blendshapes", "arkit", "arkit_52", "visemes"):
            if wkey in frame:
                weights_obj = frame[wkey]
                break
        if weights_obj is None:
            weights_obj = {k: v for k, v in frame.items() if k not in _VISEME_FRAME_META_KEYS}

        if not isinstance(weights_obj, dict) or not weights_obj:
            errors.append(f"Frame {idx}: missing or empty blendshape/viseme weights object")
            continue

        for ch_name, raw_w in weights_obj.items():
            w_val = _safe_float(raw_w)
            total_weights += 1
            if w_val is None:
                errors.append(f"Frame {idx} weight '{ch_name}': non-finite/non-numeric value {raw_w!r}")
            elif w_val < 0.0 or w_val > 1.0:
                errors.append(f"Frame {idx} weight '{ch_name}': value {w_val} outside [0.0, 1.0]")
    return len(frames), total_weights


def audit_viseme_sidecar(path: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    metrics: dict[str, Any] = {}
    if not path.is_file():
        return {"path": str(path), "format": "unknown", "valid": False, "errors": [f"Viseme file not found: {path}"], "warnings": [], "metrics": {}}

    try:
        raw_text = path.read_text(encoding="utf-8")
    except Exception as exc:
        return {"path": str(path), "format": "unknown", "valid": False, "errors": [f"Failed to read viseme file: {exc}"], "warnings": [], "metrics": {}}

    is_jsonl = path.suffix.lower() == ".jsonl"
    doc: Any = None
    if not is_jsonl:
        try:
            doc = json.loads(raw_text)
        except json.JSONDecodeError:
            is_jsonl = True

    if is_jsonl:
        fmt = "audio2face_jsonl"
        rows: list[dict[str, Any]] = []
        for line_no, line in enumerate(raw_text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                errors.append(f"Line {line_no}: invalid JSONL object ({exc})")
                continue
            if not isinstance(obj, dict):
                errors.append(f"Line {line_no}: JSONL entry must be a JSON object")
                continue
            rows.append(obj)
        if not rows:
            errors.append("Audio2Face JSONL contains zero frames")
        else:
            _validate_viseme_timing_meta(rows[0], errors, metrics)
            n_frames, n_weights = _audit_viseme_frames(rows, errors)
            metrics["frames"] = n_frames
            metrics["weights_checked"] = n_weights
        return {"path": str(path), "format": fmt, "valid": len(errors) == 0, "errors": errors, "warnings": warnings, "metrics": metrics}

    if isinstance(doc, list):
        fmt = "audio2face_json_list"
        if not doc:
            errors.append("Viseme frame list is empty")
        else:
            if isinstance(doc[0], dict):
                _validate_viseme_timing_meta(doc[0], errors, metrics)
            n_frames, n_weights = _audit_viseme_frames(doc, errors)
            metrics["frames"] = n_frames
            metrics["weights_checked"] = n_weights
        return {"path": str(path), "format": fmt, "valid": len(errors) == 0, "errors": errors, "warnings": warnings, "metrics": metrics}

    if not isinstance(doc, dict):
        return {"path": str(path), "format": "unknown", "valid": False, "errors": ["Viseme file root must be a JSON object or array"], "warnings": [], "metrics": {}}

    if "line_id" in doc:
        metrics["line_id"] = str(doc["line_id"])
    _validate_viseme_timing_meta(doc, errors, metrics)

    if "mouthCues" in doc:
        fmt = "rhubarb_mouth_cues"
        cues = doc.get("mouthCues")
        if not isinstance(cues, list) or not cues:
            errors.append("Rhubarb sidecar 'mouthCues' must be a non-empty list")
        else:
            prev_end: float | None = None
            for idx, cue in enumerate(cues):
                if not isinstance(cue, dict):
                    errors.append(f"mouthCues[{idx}]: expected object")
                    continue
                start = _safe_float(cue.get("start"))
                end = _safe_float(cue.get("end"))
                val = str(cue.get("value", ""))
                if start is None or end is None or start < 0.0 or end < 0.0:
                    errors.append(f"mouthCues[{idx}]: invalid negative or non-finite start/end")
                else:
                    if end < start:
                        errors.append(f"mouthCues[{idx}]: end ({end}) < start ({start})")
                    if prev_end is not None and start < prev_end - 1e-6:
                        errors.append(f"mouthCues[{idx}]: non-monotonic/overlapping start ({start}) < previous end ({prev_end})")
                    prev_end = end
                if val not in RHUBARB_MOUTH_SHAPES:
                    errors.append(f"mouthCues[{idx}]: invalid Rhubarb shape '{val}' (expected one of A-H, X)")
            metrics["mouth_cues"] = len(cues)
    elif "frames" in doc:
        fmt = "viseme_sidecar_json"
        frames = doc.get("frames")
        if not isinstance(frames, list) or not frames:
            errors.append("Viseme sidecar 'frames' must be a non-empty list")
        else:
            n_frames, n_weights = _audit_viseme_frames(frames, errors)
            metrics["frames"] = n_frames
            metrics["weights_checked"] = n_weights
    else:
        fmt = "viseme_sidecar_json"
        errors.append("Viseme sidecar missing required 'frames' or 'mouthCues' data")

    return {"path": str(path), "format": fmt, "valid": len(errors) == 0, "errors": errors, "warnings": warnings, "metrics": metrics}


def audit_music_loop(
    path: Path,
    *,
    bpm: float,
    beats_per_bar: int = 4,
    tolerance_ms: float = 25.0,
    max_seam_delta: float = 0.03,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not math.isfinite(max_seam_delta) or max_seam_delta < 0:
        return {"path": str(path), "valid": False, "errors": ["Invalid max_seam_delta"], "warnings": [], "metrics": {}}
    if not math.isfinite(bpm) or bpm <= 0:
        return {"path": str(path), "valid": False, "errors": [f"Invalid BPM={bpm} (must be finite > 0)"], "warnings": [], "metrics": {}}
    if beats_per_bar <= 0:
        return {"path": str(path), "valid": False, "errors": [f"Invalid beats_per_bar={beats_per_bar} (must be >= 1)"], "warnings": [], "metrics": {}}
    if not math.isfinite(tolerance_ms) or tolerance_ms < 0:
        return {"path": str(path), "valid": False, "errors": [f"Invalid tolerance_ms={tolerance_ms} (must be >= 0)"], "warnings": [], "metrics": {}}

    try:
        audio = read_pcm_wav(path)
    except Exception as exc:
        return {"path": str(path), "valid": False, "errors": [str(exc)], "warnings": [], "metrics": {}}

    sr = audio["sample_rate"]
    n_frames = audio["n_frames"]
    channels: list[list[float]] = audio["channels"]
    if n_frames < 2:
        return {"path": str(path), "valid": False, "errors": ["WAV clip has fewer than 2 samples"], "warnings": [], "metrics": {}}

    duration_ms = 1000.0 * n_frames / sr
    bar_ms = beats_per_bar * 60000.0 / bpm
    bars_exact = duration_ms / bar_ms
    nearest_bars = max(1, int(round(bars_exact)))
    expected_ms = nearest_bars * bar_ms
    drift_ms = duration_ms - expected_ms

    if abs(drift_ms) > tolerance_ms:
        errors.append(
            f"Music loop duration {duration_ms:.2f} ms drifts {drift_ms:+.2f} ms from {nearest_bars} integer bar(s) "
            f"at {bpm:g} BPM ({beats_per_bar}/4 = {expected_ms:.2f} ms, tolerance ±{tolerance_ms:g} ms)"
        )

    seam_click_detected, seam_delta, seam_residual, boundary_peak = detect_loop_seam_click(channels, max_seam_delta=max_seam_delta)
    if seam_click_detected:
        errors.append(
            f"Loop-seam click/discontinuity detected (seam_delta={seam_delta:.4f}, seam_residual={seam_residual:.4f} > {max_seam_delta}); "
            "trim loop endpoints to zero-crossings or apply seamless micro-crossfade"
        )
    return {
        "path": str(path), "valid": len(errors) == 0, "errors": errors, "warnings": warnings,
        "metrics": {
            "sample_rate": sr, "channels": audio["n_channels"], "duration_ms": round(duration_ms, 2),
            "bpm": bpm, "beats_per_bar": beats_per_bar, "bar_ms": round(bar_ms, 2),
            "bars_exact": round(bars_exact, 4), "nearest_bars": nearest_bars, "expected_duration_ms": round(expected_ms, 2),
            "drift_ms": round(drift_ms, 2), "seam_delta": round(seam_delta, 5),
            "seam_residual": round(seam_residual, 5), "boundary_peak": round(boundary_peak, 5),
        },
    }


def validate_voice_manifest(
    manifest_path: Path,
    *,
    studio_mode: str = "ai_first_autonomous",
    audio_root: Path | None = None,
    require_c2pa: bool = True,
    release_gate: bool = True,
) -> list[str]:
    if not manifest_path.is_file():
        return [f"Missing voice manifest: {manifest_path}"]
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []

    if not isinstance(doc, dict) or not isinstance(doc.get("lines"), list):
        return ["Voice manifest requires a lines array"]
    lines = doc["lines"]
    if not all(isinstance(row, dict) for row in lines):
        return ["Voice manifest lines must be JSON objects"]
    source_durations: dict[str, float] = {}
    efforts_counts: dict[tuple[str, str], set[str]] = {}
    referenced_files: set[str] = set()

    for idx, row in enumerate(lines):
        lid = str(row.get("line_id") or f"row_{idx}")
        for req in ("character_id", "line_id", "script_rev", "locale", "sync_mode", "rights_id", "status", "duration_ms"):
            if req not in row or row[req] is None or str(row[req]).strip() == "":
                errors.append(f"{lid}: missing required manifest field '{req}'")

        ai_prov = row.get("ai_provenance") if isinstance(row.get("ai_provenance"), dict) else {}
        status = str(row.get("status", ""))
        if release_gate and status == "scratch":
            errors.append(f"{lid}: status 'scratch' is hard-blocked at release (studio/VOICE.md)")
        if status == "approved_synthetic":
            if studio_mode == "human_only":
                errors.append(f"{lid}: status 'approved_synthetic' blocked under studio_mode='human_only'")
            gen_model = str(row.get("generator_model") or ai_prov.get("generator_model") or ai_prov.get("model") or "")
            weight_file = str(row.get("weight_file") or ai_prov.get("weight_file") or "")
            model_res = check_audio_model(gen_model, weight_file=weight_file)
            if not model_res.allowed:
                errors.append(f"{lid}: {model_res.reason}")
            likeness = [item["unauthorized_likeness"] for item in (row, ai_prov) if "unauthorized_likeness" in item]
            if any(value is not False for value in likeness):
                errors.append(f"{lid}: unauthorized real-person voice likeness prohibited (TN ELVIS / CA AB 2602 / NO FAKES)")
            declarations = [item["c2pa_signed"] for item in (row, ai_prov) if "c2pa_signed" in item]
            if any(type(value) is not bool for value in declarations) or (True in declarations and False in declarations):
                errors.append(f"{lid}: invalid or conflicting c2pa_signed declarations")
            c2pa_ok = bool(declarations) and all(value is True for value in declarations)
            if require_c2pa and not c2pa_ok:
                errors.append(f"{lid}: missing EU AI Act Art. 50 c2pa_signed provenance for approved_synthetic clip")
        elif status not in ("approved_human", "scratch", "approved_synthetic"):
            errors.append(f"{lid}: invalid status '{status}'")

        locale = str(row.get("locale", ""))
        dur_ms = _safe_float(row.get("duration_ms"))
        if "duration_ms" in row and row["duration_ms"] is not None and str(row["duration_ms"]).strip() != "" and (dur_ms is None or dur_ms <= 0):
            errors.append(f"{lid}: invalid duration_ms '{row.get('duration_ms')}' (must be > 0)")
        elif locale in ("en-US", "en") and dur_ms is not None and dur_ms > 0:
            source_durations[lid] = dur_ms

        if "source_duration_ms" in row and row["source_duration_ms"] is not None:
            inline_src = _safe_float(row["source_duration_ms"])
            if inline_src is None or inline_src <= 0:
                errors.append(f"{lid}: invalid source_duration_ms '{row['source_duration_ms']}' (must be > 0)")

        # WHY(spec): ITU-R BT.1359-1 lip-sync window: +45 ms audio lead to -125 ms audio lag.
        if "viseme_offset_ms" in row and row["viseme_offset_ms"] is not None:
            v_off = _safe_float(row["viseme_offset_ms"])
            if v_off is None:
                errors.append(f"{lid}: invalid non-numeric viseme_offset_ms '{row['viseme_offset_ms']}'")
            elif v_off > 45.0 or v_off < -125.0:
                errors.append(
                    f"{lid}: viseme_offset_ms={v_off} violates ITU-R BT.1359-1 bounds [-125, +45] ms"
                )

        if "loudness_lkfs" in row and row["loudness_lkfs"] is not None:
            lkfs = _safe_float(row["loudness_lkfs"])
            if lkfs is None:
                errors.append(f"{lid}: invalid non-numeric loudness_lkfs '{row['loudness_lkfs']}'")
            elif abs(lkfs - (-24.0)) > 1.5:
                errors.append(f"{lid}: VO loudness {lkfs} LKFS outside -24 ± 1.5 LKFS dialogue anchor")

        if "wer" in row and row["wer"] is not None:
            wer_val = _safe_float(row["wer"])
            if wer_val is None or wer_val < 0.0:
                errors.append(f"{lid}: invalid non-numeric/negative WhisperX wer '{row['wer']}'")
            elif wer_val > 0.05:
                errors.append(f"{lid}: WhisperX WER={wer_val:.4f} exceeds <= 0.05 intelligibility ceiling")

        if "speaker_sim" in row and row["speaker_sim"] is not None:
            sim_val = _safe_float(row["speaker_sim"])
            if sim_val is None or sim_val < 0.0 or sim_val > 1.0:
                errors.append(f"{lid}: invalid speaker_sim '{row['speaker_sim']}' (expected in [0.0, 1.0])")
            elif sim_val < 0.80:
                errors.append(f"{lid}: speaker_sim={sim_val:.4f} below >= 0.80 voice-consistency floor")

        if row.get("effort_cell"):
            ekey = (str(row.get("character_id", "")), str(row["effort_cell"]))
            takes = efforts_counts.setdefault(ekey, set())
            filename = row.get("filename")
            take = row.get("take")
            if isinstance(filename, str) and filename.strip():
                takes.add(Path(filename.strip()).as_posix())
            elif type(take) in (str, int) and str(take).strip():
                takes.add(f"{lid}_{str(take).strip()}")
            elif not release_gate:
                takes.add(f"{lid}_{idx}")

        fname = row.get("filename")
        if fname:
            if audio_root is not None:
                root = audio_root.resolve()
                candidate = (root / str(fname)).resolve()
                if not candidate.is_relative_to(root) or not candidate.is_file():
                    errors.append(f"{lid}: manifest references missing audio file '{fname}' or path outside audio root")
                else:
                    referenced_files.add(candidate.relative_to(root).as_posix())

    for row in lines:
        lid = str(row.get("line_id", ""))
        if row.get("sync_mode") not in ("strict_sync", "wild_sync"):
            errors.append(f"{lid}: invalid sync_mode")
        if row.get("sync_mode") == "strict_sync":
            inline_src = _safe_float(row.get("source_duration_ms"))
            src_dur = inline_src if (inline_src is not None and inline_src > 0) else (
                source_durations.get(lid) if row.get("locale") not in ("en-US", "en") else None
            )
            dub_dur = _safe_float(row.get("duration_ms"))
            if not src_dur and row.get("locale") not in ("en-US", "en"):
                errors.append(f"{lid}: strict_sync dub requires a source duration")
            if src_dur and src_dur > 0 and dub_dur is not None:
                drift = abs(dub_dur - src_dur) / src_dur
                if drift > 0.10:
                    errors.append(
                        f"{lid} ({row.get('locale')}): strict_sync dub duration {dub_dur} ms drifts {drift:.1%} from source {src_dur} ms (> ±10%)"
                    )

    for (char_id, cell), takes in sorted(efforts_counts.items()):
        if len(takes) < 4:
            errors.append(
                f"Efforts Matrix ({char_id}, {cell}): only {len(takes)} variations (minimum 4 non-repeating takes required)"
            )

    if audio_root is not None and audio_root.is_dir():
        for wav_file in sorted(audio_root.rglob("*.wav")):
            rel = wav_file.relative_to(audio_root).as_posix()
            if rel not in referenced_files:
                errors.append(f"Orphan WAV file not tracked in voice manifest: {rel}")

    return errors


def generate_godot_randomizer_tres(
    cue_id: str,
    res_paths: list[str],
    *,
    pitch_semitones: float = 0.75,
    volume_offset_db: float = 1.2,
    playback_mode: int = 1,
) -> str:
    if not res_paths:
        raise ValueError("res_paths must contain at least one audio stream resource path")
    safe_cue = re.sub(r"[^A-Za-z0-9_]+", "_", cue_id).strip("_") or "cue"
    lines = [
        f'[gd_resource type="AudioStreamRandomizer" load_steps={len(res_paths) + 1} format=3]',
        "",
    ]
    for idx, rp in enumerate(res_paths, start=1):
        lines.append(f'[ext_resource type="AudioStream" path="{rp}" id="{idx}_{safe_cue}"]')
    lines.extend([
        "",
        "[resource]",
        f"playback_mode = {playback_mode}",
        f"random_pitch = {round(2.0 ** (pitch_semitones / 12.0), 4)}",
        f"random_volume_offset_db = {round(volume_offset_db, 2)}",
        f"streams_count = {len(res_paths)}",
    ])
    for idx in range(len(res_paths)):
        lines.append(f'stream_{idx}/stream = ExtResource("{idx + 1}_{safe_cue}")')
        lines.append(f"stream_{idx}/weight = 1.0")
    return "\n".join(lines) + "\n"


def generate_wwise_waapi_payload(cues: list[dict[str, Any]]) -> dict[str, Any]:
    objects = []
    for cue in cues:
        cid = str(cue["cue_id"])
        prio = int(cue.get("priority", 50))
        bus = str(cue.get("bus", "SFX_Combat"))
        is_loop = bool(cue.get("loop", False))
        objects.append({
            "type": "RandomSequenceContainer",
            "name": cid,
            "@Priority": prio,
            "@BelowThresholdBehavior": 2 if is_loop else 0,
            "@VirtualQueueBehavior": 1 if is_loop else 0,
            "@OutputBus": f"\\Master-Mixer Hierarchy\\Default Work Unit\\Master Audio Bus\\{bus}",
            "children": [
                {"type": "Sound", "name": f"{cid}_var{i + 1:02d}", "audioFile": f}
                for i, f in enumerate(cue.get("files", []))
            ],
        })
    return {
        "schema_version": SCHEMA_VERSION,
        "uri": "ak.wwise.core.object.set",
        "args": {"objects": objects},
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="voice_audio_pipeline.py", description="2026 AI voice & audio QC, mastering, manifest & middleware CLI.")
    sub = p.add_subparsers(dest="command", required=True)

    cm = sub.add_parser("check-model", help="Verify commercial license safety of a voice/audio AI model.")
    cm.add_argument("model_name")
    cm.add_argument("--weight-file", default="")

    aw = sub.add_parser("analyze-wav", help="Audit PCM WAV loudness, true peak, stereo phase, YIN F0, spectral warmth/air, loop seam & LFS pointers.")
    aw.add_argument("wav_path", type=Path)
    aw.add_argument("--target-lkfs", type=float, default=-24.0)
    aw.add_argument("--tolerance", type=float, default=2.0)
    aw.add_argument("--pre-lossy", action="store_true")
    aw.add_argument("--check-vo-handles", action="store_true")
    aw.add_argument("--require-24bit", action="store_true")
    aw.add_argument("--require-mono", action="store_true")
    aw.add_argument("--check-f0-band", choices=("male", "contralto", "female"), default=None)
    aw.add_argument("--check-loop-seam", action="store_true")
    aw.add_argument("--max-seam-delta", type=float, default=0.03)
    aw.add_argument("--word-count", type=int, default=None)
    aw.add_argument("--expected-frames", type=int, default=None)

    nw = sub.add_parser("normalize-wav", help="Normalize PCM WAV to ASWG-R001A target LKFS & dBTP with optional room-tone handles.")
    nw.add_argument("src", type=Path)
    nw.add_argument("dst", type=Path)
    nw.add_argument("--target-lkfs", type=float, default=-24.0)
    nw.add_argument("--max-dbtp", type=float, default=-1.0)
    nw.add_argument("--add-room-tone-ms", type=int, default=0)

    vm = sub.add_parser("validate-manifest", help="Validate voice_manifest.json against studio/VOICE.md & Autonomy Mode.")
    vm.add_argument("manifest", type=Path)
    vm.add_argument("--mode", choices=("ai_first_autonomous", "hybrid_ai", "human_only"), default="ai_first_autonomous")
    vm.add_argument("--audio-root", type=Path, default=None)
    vm.add_argument("--no-require-c2pa", action="store_true")

    gt = sub.add_parser("generate-godot-tres", help="Generate Godot 4.7 AudioStreamRandomizer .tres file.")
    gt.add_argument("--cue-id", required=True)
    gt.add_argument("--stream", action="append", required=True, help="Godot res:// audio stream path (repeatable)")
    gt.add_argument("--output", type=Path, required=True)

    ww = sub.add_parser("generate-wwise-waapi", help="Generate Wwise WAAPI JSON batch from cue manifest JSON.")
    ww.add_argument("cues_json", type=Path)

    av = sub.add_parser("audit-viseme", help="Audit JSON sidecar, Audio2Face-3D ARKit 52 JSONL, or Rhubarb mouthCues.")
    av.add_argument("viseme_path", type=Path)

    al = sub.add_parser("audit-loop", help="Audit music WAV loop for integer-bar BPM quantization and zero-crossing seam continuity.")
    al.add_argument("wav_path", type=Path)
    al.add_argument("--bpm", type=float, required=True)
    al.add_argument("--beats-per-bar", type=int, default=4)
    al.add_argument("--tolerance-ms", type=float, default=25.0)
    al.add_argument("--max-seam-delta", type=float, default=0.03)

    cs = sub.add_parser("audit-cast-separation", help="Audit 6D z-score Euclidean cast acoustic separation (>= 0.78) across non-alias pairs.")
    cs.add_argument("profiles_json", type=Path)
    cs.add_argument("--min-distance", type=float, default=0.78)

    pc = sub.add_parser("eval-picture-cut", help="Evaluate word-anchored picture-cut cue modes (carry_across_cut/hold_reaction_tail/land_on_cut).")
    pc.add_argument("cues_json", type=Path)
    pc.add_argument("--wpm", type=float, default=150.0)

    cc = sub.add_parser("clock-check", help="Validate vocal-safety booth schedule (Blocks A-E, Block D 120 min cap, 600s/3000s hydration).")
    cc.add_argument("schedule_json", type=Path)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "check-model":
        res = check_audio_model(args.model_name, weight_file=args.weight_file)
        print(json.dumps(asdict(res), indent=2))
        return 0 if res.allowed else 1
    if args.command == "analyze-wav":
        res = analyze_wav(
            args.wav_path, target_lkfs=args.target_lkfs, lkfs_tolerance=args.tolerance,
            pre_lossy=args.pre_lossy, check_vo_handles=args.check_vo_handles,
            require_24bit=args.require_24bit, require_mono=args.require_mono,
            check_f0_band=args.check_f0_band, check_loop_seam=args.check_loop_seam,
            max_seam_delta=args.max_seam_delta, word_count=args.word_count,
            expected_frames=args.expected_frames,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-cast-separation":
        res = audit_cast_separation(json.loads(args.profiles_json.read_text(encoding="utf-8")), min_distance=args.min_distance)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "eval-picture-cut":
        res = evaluate_picture_cut_batch(json.loads(args.cues_json.read_text(encoding="utf-8")), wpm=args.wpm)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "clock-check":
        res = audit_booth_clock(json.loads(args.schedule_json.read_text(encoding="utf-8")))
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "normalize-wav":
        res = normalize_wav(
            args.src,
            args.dst,
            target_lkfs=args.target_lkfs,
            max_dbtp=args.max_dbtp,
            add_room_tone_ms=args.add_room_tone_ms,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "validate-manifest":
        errs = validate_voice_manifest(
            args.manifest,
            studio_mode=args.mode,
            audio_root=args.audio_root,
            require_c2pa=not args.no_require_c2pa,
        )
        if errs:
            for e in errs:
                print(f"ERROR: {e}", file=sys.stderr)
            return 1
        print("OK: voice manifest verified.")
        return 0
    if args.command == "generate-godot-tres":
        tres = generate_godot_randomizer_tres(args.cue_id, args.stream)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(tres, encoding="utf-8")
        print(f"Wrote {args.output}")
        return 0
    if args.command == "generate-wwise-waapi":
        cues = json.loads(args.cues_json.read_text(encoding="utf-8"))
        print(json.dumps(generate_wwise_waapi_payload(cues), indent=2))
        return 0
    if args.command == "audit-viseme":
        res = audit_viseme_sidecar(args.viseme_path)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-loop":
        res = audit_music_loop(
            args.wav_path,
            bpm=args.bpm,
            beats_per_bar=args.beats_per_bar,
            tolerance_ms=args.tolerance_ms,
            max_seam_delta=args.max_seam_delta,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
