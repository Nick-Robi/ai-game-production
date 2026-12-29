from __future__ import annotations

from pathlib import Path
import struct
from typing import Any
import wave


def read_pcm_wav(path: Path) -> dict[str, Any]:
    with wave.open(str(path), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sampwidth not in (2, 3):
        raise ValueError(f"{path.name}: unsupported WAV sample width {sampwidth * 8}-bit (expected 16-bit or 24-bit PCM)")
    if n_channels < 1 or n_channels > 2:
        raise ValueError(f"{path.name}: unsupported channel count {n_channels} (expected mono or stereo)")

    channels: list[list[float]] = [[] for _ in range(n_channels)]
    if sampwidth == 2:
        total_samples = n_frames * n_channels
        unpacked = struct.unpack(f"<{total_samples}h", raw)
        inv = 1.0 / 32768.0
        for idx, val in enumerate(unpacked):
            channels[idx % n_channels].append(val * inv)
    else:
        inv = 1.0 / 8388608.0
        step = 3 * n_channels
        for f_i in range(n_frames):
            base = f_i * step
            for ch in range(n_channels):
                off = base + ch * 3
                b0, b1, b2 = raw[off], raw[off + 1], raw[off + 2]
                ival = b0 | (b1 << 8) | (b2 << 16)
                if ival & 0x800000:
                    ival -= 0x1000000
                channels[ch].append(ival * inv)

    return {
        "channels": channels,
        "n_channels": n_channels,
        "bit_depth": sampwidth * 8,
        "sample_rate": framerate,
        "n_frames": n_frames,
        "duration_ms": round(1000.0 * n_frames / max(1, framerate), 2),
    }


def write_pcm_wav(path: Path, channels: list[list[float]], *, sample_rate: int = 48000, bit_depth: int = 24) -> None:
    if bit_depth not in (16, 24):
        raise ValueError("bit_depth must be 16 or 24")
    n_channels = len(channels)
    n_frames = len(channels[0]) if channels else 0
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = bytearray()
    if bit_depth == 16:
        for i in range(n_frames):
            for ch in range(n_channels):
                s = max(-1.0, min(0.999969, channels[ch][i]))
                buf.extend(struct.pack("<h", int(round(s * 32767.0))))
    else:
        for i in range(n_frames):
            for ch in range(n_channels):
                s = max(-1.0, min(0.9999998, channels[ch][i]))
                ival = int(round(s * 8388607.0))
                if ival < 0:
                    ival += 0x1000000
                buf.extend((ival & 0xFF, (ival >> 8) & 0xFF, (ival >> 16) & 0xFF))

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(n_channels)
        wf.setsampwidth(bit_depth // 8)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(buf))
