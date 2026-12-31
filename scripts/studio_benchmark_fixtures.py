from __future__ import annotations

import math
from pathlib import Path
import struct
from typing import Any
import wave
import zlib


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def build_solid_png(
    width: int,
    height: int,
    color: tuple[int, ...],
    *,
    secondary_band_color: tuple[int, ...] | None = None,
) -> bytes:
    is_rgba = len(color) == 4
    color_type = 6 if is_rgba else 2
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    row_a = b"\x00" + bytes(color) * width
    if secondary_band_color is None:
        raw = row_a * height
    else:
        row_b = b"\x00" + bytes(secondary_band_color) * width
        half = height // 2
        raw = (row_a * half) + (row_b * (height - half))
    idat = zlib.compress(raw, level=1)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def build_ppm(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    return header + bytes(rgb) * (width * height)


def build_wav_sine(
    path: Path,
    *,
    duration_s: float = 1.0,
    sample_rate: int = 48000,
    channels: int = 1,
    freq_hz: float = 1000.0,
    amplitude: float = 0.0966,
    antiphase: bool = False,
) -> Path:
    total_frames = int(round(duration_s * sample_rate))
    max_int16 = 32767
    if freq_hz == 1000.0 and sample_rate == 48000:
        period = 48
        one_cycle = bytearray()
        for i in range(period):
            s = math.sin(2.0 * math.pi * i / period) * amplitude
            v = max(-max_int16, min(max_int16, int(round(s * max_int16))))
            if channels == 1:
                one_cycle.extend(struct.pack("<h", v))
            else:
                v2 = -v if antiphase else v
                one_cycle.extend(struct.pack("<hh", v, v2))
        reps, rem = divmod(total_frames, period)
        frame_bytes = bytes(one_cycle) * reps + bytes(one_cycle[: rem * 2 * channels])
    else:
        buf = bytearray()
        two_pi_f = 2.0 * math.pi * freq_hz / sample_rate
        for i in range(total_frames):
            v = max(-max_int16, min(max_int16, int(round(math.sin(two_pi_f * i) * amplitude * max_int16))))
            if channels == 1:
                buf.extend(struct.pack("<h", v))
            else:
                buf.extend(struct.pack("<hh", v, -v if antiphase else v))
        frame_bytes = bytes(buf)

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(frame_bytes)
    return path


def build_elf64_so(p_align: int) -> bytes:
    e_ident = b"\x7fELF\x02\x01\x01" + b"\x00" * 9
    ehdr = struct.pack(
        "<HHIQQQIHHHHHH",
        3, 183, 1, 0, 64, 0, 0, 64, 56, 1, 0, 0, 0,
    )
    phdr = struct.pack("<IIQQQQQQ", 1, 5, 0, 0, 0, 120, 120, p_align)
    return e_ident + ehdr + phdr


def build_sfnt_name_font(name_records: dict[int, str]) -> bytes:
    items = sorted(name_records.items())
    count = len(items)
    string_offset = 6 + 12 * count
    rec_buf = bytearray()
    str_buf = bytearray()
    for name_id, text in items:
        encoded = text.encode("utf-16-be")
        rec_buf.extend(struct.pack(">HHHHHH", 3, 1, 0x0409, name_id, len(encoded), len(str_buf)))
        str_buf.extend(encoded)
    name_table = struct.pack(">HHH", 0, count, string_offset) + bytes(rec_buf) + bytes(str_buf)
    padded_table = name_table + b"\x00" * ((4 - len(name_table) % 4) % 4)
    offset_table = struct.pack(">IHHHH", 0x00010000, 1, 16, 0, 0)
    table_dir = struct.pack(">4sIII", b"name", 0, 28, len(name_table))
    return offset_table + table_dir + padded_table


def build_cube_lut(*, corrupt: bool = False) -> str:
    lines = ['TITLE "Studio_M0_Neutral"', "LUT_3D_SIZE 2", "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0"]
    entries = [
        "0.000000 0.000000 0.000000",
        "1.000000 0.000000 0.000000",
        "0.000000 1.000000 0.000000",
        "1.000000 1.000000 0.000000",
        "0.000000 0.000000 1.000000",
        "1.000000 0.000000 1.000000",
        "0.000000 1.000000 1.000000",
        "1.000000 1.000000 1.000000",
    ]
    if corrupt:
        entries = entries[:5] + ["NaN 1.000000 1.000000"]
    return "\n".join(lines + entries) + "\n"



def _voice_manifest_doc(status_val: str) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "lines": [
            {
                "character_id": "npc_01",
                "line_id": "dlg.intro.001",
                "script_rev": "1",
                "locale": "en-US",
                "performer_id": "ai_parametric_01",
                "take": 1,
                "sync_mode": "strict_sync",
                "rights_id": "rights_ai_parametric_01",
                "transcript": "Systems online.",
                "duration_ms": 1200,
                "source_duration_ms": 1200,
                "loudness_lkfs": -24.0,
                "status": status_val,
                "generator_model": "qwen3-tts",
                "c2pa_signed": True,
                "ai_provenance": {
                    "model": "qwen3-tts",
                    "rights_id": "rights_ai_parametric_01",
                    "c2pa": "urn:uuid:11111111-2222-4333-8444-555555555555",
                    "wer": 0.01,
                    "speaker_sim": 0.92,
                },
            }
        ],
    }


def _compliance_bundle() -> dict[str, Any]:
    return {
        "steam": {
            "backend_code_ai_only": False,
            "pre_generated_ai": True,
            "pre_generated_disclosed": True,
            "live_generated_ai": False,
            "adult_only_live_gen": False,
        },
        "eu_ai_act": {
            "c2pa_preserved": True,
            "fictional_art50_4_disclosed": True,
            "undisclosed_real_human_marketing_deepfake": False,
        },
        "mobile_and_indie": {
            "google_play_in_app_ai_reporting": True,
            "apple_section_1_2_ugc_reporting": True,
            "apple_section_2_5_19_disclosed": True,
            "apple_privacy_manifest_verified": True,
            "itch_io_ai_disclosure": True,
        },
        "human_authorship_ledger": [
            {
                "asset_id": "slice_level_01",
                "prompt_only": False,
                "claim_copyright": True,
                "human_selection_arrangement": True,
                "perceptible_human_edits": ["retopo", "uv_layout", "lighting_grade"],
            }
        ],
        "voice_likeness": {
            "parametric_voice_design": True,
            "real_person_clone": False,
            "written_rider_id": "N/A",
        },
        "publishing": {
            "short_descriptions": {
                "en-US": "Tactical roguelite dungeon crawler with deterministic combat and procedural rooms.",
                "de-DE": "Taktischer Roguelite-Dungeon-Crawler mit deterministischem Kampf und prozeduralen Räumen.",
                "ja-JP": "決定論的バトルと自動生成ダンジョンを備えた戦術ローグライト。",
            },
            "tags": [
                "Roguelite", "Tactical", "Turn-Based", "Deckbuilder", "Dungeon Crawler",
                "Grid-Based Movement", "Procedural Generation", "Replay Value", "Singleplayer",
                "Stylized", "Sci-Fi", "Resource Management", "Controller", "Moddable", "Isometric",
            ],
            "trailer_gameplay_onset_s": 2.5,
            "ftc_ad_disclosure": True,
            "eu_cpc_real_money_parity": True,
        },
        "short_description_by_locale": {
            "en-US": "Tactical roguelite dungeon crawler with deterministic combat and procedural rooms.",
            "de-DE": "Taktischer Roguelite-Dungeon-Crawler mit deterministischem Kampf und prozeduralen Räumen.",
            "ja-JP": "決定論的バトルと自動生成ダンジョンを備えた戦術ローグライト。",
        },
        "steam_tags": [
            "Roguelite", "Tactical", "Turn-Based", "Deckbuilder", "Dungeon Crawler",
            "Grid-Based Movement", "Procedural Generation", "Replay Value", "Singleplayer",
            "Stylized", "Sci-Fi", "Resource Management", "Controller", "Moddable", "Isometric",
        ],
        "trailer_gameplay_onset_s": 2.5,
        "ftc_ad_disclosure": True,
        "eu_cpc_real_money_parity": True,
    }
