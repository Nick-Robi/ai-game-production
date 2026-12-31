#!/usr/bin/env python3
from __future__ import annotations
import hashlib, itertools, json, os, re, struct, zlib
from datetime import datetime, timedelta, timezone; from pathlib import Path; from typing import Any
MAX_INPUT_BYTES, MAX_IMAGE_PIXELS, MAX_JSON_DEPTH = 64 * 1024 * 1024, 32 * 1024 * 1024, 64
PNG_SIG, PPM_WS, PNG_CHANNELS = b"\x89PNG\r\n\x1a\n", frozenset((9, 10, 11, 12, 13, 32)), {0: 1, 2: 3, 4: 2, 6: 4}
PPM_TOK_RE = re.compile(rb"(?:[ \t\r\n\f\v]+|#[^\r\n]*(?:\r?\n|$))*([^\s#]+)")
PPM_COMMENT_RE = re.compile(rb"#[^\r\n]*")
class _FrameKey(str): pass
def _is_int(v: Any) -> bool: return isinstance(v, int) and not isinstance(v, bool)
def _no_nan(tok: str) -> Any: raise ValueError(f"non_finite_json_constant:{tok}")
no_nan = _no_nan
def canon_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
def sha256_json(obj: Any) -> str: return hashlib.sha256(canon_bytes(obj)).hexdigest()
def _check_json_depth(obj: Any, limit: int = MAX_JSON_DEPTH) -> None:
    st: list[tuple[Any, int]] = [(obj, 1)]
    while st:
        cur, d = st.pop()
        if d > limit: raise ValueError("json_max_depth_exceeded")
        vals = cur.values() if isinstance(cur, dict) else (cur if isinstance(cur, list) else ())
        st.extend((v, d + 1) for v in vals if isinstance(v, (dict, list)))
def load_json(path: Path | str, label: str) -> dict[str, Any]:
    if not (p := Path(path)).is_file(): raise ValueError(f"missing_file:{label}:{p}")
    try: data = json.loads(p.read_text(encoding="utf-8"), parse_constant=_no_nan)
    except RecursionError as exc: raise ValueError("json_max_depth_exceeded") from exc
    if not isinstance(data, dict): raise ValueError(f"json_root_not_object:{label}:{p}")
    _check_json_depth(data); return data
def parse_utc(raw: str | datetime) -> datetime:
    try:
        dt = raw if isinstance(raw, datetime) else (
            datetime.fromisoformat(f"{raw[:-1]}+00:00" if raw.endswith("Z") else raw)
            if isinstance(raw, str) and raw.strip() else None)
        if dt is not None and dt.tzinfo is not None: return dt.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc: raise ValueError("invalid_now_utc") from exc
    raise ValueError("invalid_now_utc")
def utc_window(now_utc: str | datetime | None, ttl_h: int = 168) -> tuple[str, str]:
    dt = datetime.now(timezone.utc) if now_utc is None else parse_utc(now_utc)
    try: return dt.strftime("%Y-%m-%dT%H:%M:%SZ"), (dt + timedelta(hours=ttl_h)).strftime("%Y-%m-%dT%H:%M:%SZ")
    except OverflowError as exc: raise ValueError("invalid_now_utc") from exc
def validate_path(path: Path | str, label: str) -> Path:
    if not isinstance(path, (Path, str)): raise ValueError(f"invalid_path:{label}")
    raw = str(path)
    if not raw or not raw.strip() or "\x00" in raw: raise ValueError(f"invalid_path:{label}")
    return Path(raw)
def require_file(path: Path | str, label: str) -> Path:
    p = validate_path(path, label)
    try:
        if p.is_dir(): raise ValueError(f"path_is_directory:{label}:{p}")
        if not p.is_file(): raise ValueError(f"missing_file:{label}:{p}")
        if p.stat().st_size > MAX_INPUT_BYTES: raise ValueError(f"file_too_large:{label}:{p}")
    except OSError as exc: raise ValueError(f"path_access_error:{label}:{exc}") from exc
    return p
def _read_bytes(path: Path | str, label: str) -> tuple[Path, bytes]:
    p = require_file(path, label)
    try: return p, p.read_bytes()
    except OSError as exc: raise ValueError(f"read_error:{label}:{exc}") from exc
def load_json_obj(path: Path | str, label: str) -> dict[str, Any]:
    p = require_file(path, label)
    try: data = json.loads(p.read_text(encoding="utf-8"), parse_constant=_no_nan)
    except (OSError, ValueError, UnicodeError) as exc: raise ValueError(f"invalid_json:{label}:{exc}") from exc
    if not isinstance(data, dict): raise ValueError(f"json_root_not_object:{label}:{p}")
    return data
def load_trace(trace: dict[str, Any] | Path | str, base_dir: Path | None) -> tuple[dict[str, Any], Path | None]:
    if isinstance(trace, dict): return trace, base_dir
    if isinstance(trace, (Path, str)):
        p = require_file(trace, "trace"); return load_json_obj(p, "trace"), (base_dir or p.parent)
    raise ValueError("invalid_trace_type")
def resolve_frame(raw: Any, base_dir: Path | None) -> Path:
    if not isinstance(raw, str) or not raw.strip(): raise ValueError("invalid_frame_path:empty")
    p = validate_path(raw, "frame_path")
    if not p.is_absolute() and base_dir is not None:
        cand = base_dir / p
        try: return cand if cand.exists() else (p if p.exists() else cand)
        except OSError as exc: raise ValueError(f"path_access_error:frame_path:{exc}") from exc
    return p
_LOAD_ERRS = (ValueError, OSError, zlib.error, struct.error, TypeError)
def _lookup_frame_key(raw: Any, base_dir: Path | None, known: Any,
                      frame_refs: dict[str, tuple[str, str | None]] | None = None) -> tuple[Path, str]:
    if isinstance(raw, _FrameKey): return Path(str(raw)), str(raw)
    s = str(raw) if isinstance(raw, Path) else raw
    if frame_refs is not None and isinstance(s, str) and s in frame_refs:
        bk = frame_refs[s][0]; return Path(bk), bk
    if known and isinstance(s, str) and s in known: return Path(s), s
    resolved = resolve_frame(s, base_dir); key = str(resolved.resolve())
    if known and key not in known and base_dir is not None and isinstance(s, str):
        if not (p := Path(s)).is_absolute() and (ck := str((base_dir / p).resolve())) in known:
            return (base_dir / p).resolve(), ck
    return resolved, key
def load_cached_frame(raw: Any, base_dir: Path | None, cache: dict[Any, dict[str, Any]],
                      frame_errors: dict[str, str] | None = None,
                      frame_refs: dict[str, tuple[str, str | None]] | None = None) -> dict[str, Any]:
    kn = set(cache) | (set(frame_errors) if frame_errors else set())
    resolved, key = _lookup_frame_key(raw, base_dir, kn, frame_refs=frame_refs)
    if key in cache: return cache[key]
    if resolved in cache: return cache[resolved]
    if frame_errors and key in frame_errors: raise ValueError(frame_errors[key])
    img = load_frame(resolved); cache[key] = img; return img
def _iter_scenario_frame_raws(sc: Any) -> list[Any]:
    if not isinstance(sc, dict): return []
    out = [x["frame_path"] for k in ("steps", "action_tape", "trajectory_checkpoints", "trajectory_events")
           if isinstance(xs := sc.get(k), list) for x in xs if isinstance(x, dict) and "frame_path" in x]
    if isinstance(rev := sc.get("revisit_trace"), dict) and isinstance(vs := rev.get("visits"), list):
        out.extend(v["frame_path"] for v in vs if isinstance(v, dict) and "frame_path" in v)
    pcs = ([sc["health_potion_cycle"]] if isinstance(sc.get("health_potion_cycle"), dict) else []) + (
        [c for c in sc["health_potion_cycles"] if isinstance(c, dict)]
        if isinstance(sc.get("health_potion_cycles"), list) else [])
    for c in pcs:
        out.extend(c[k] for k in ("before_frame_path", "frame_path", "reloaded_frame_path") if c.get(k) is not None)
        out.extend(s["frame_path"] for k in ("before", "after", "reloaded")
                   if isinstance(s := c.get(k), dict) and s.get("frame_path") is not None)
        if isinstance(rls := c.get("reloads"), list):
            out.extend(r["frame_path"] for r in rls if isinstance(r, dict) and r.get("frame_path") is not None)
    return out
def _preload_manifest(
    sc: Any, base: Path | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, str], dict[str, tuple[str, str | None]]]:
    cache: dict[str, dict[str, Any]] = {}; errors: dict[str, str] = {}
    bindings: dict[str, tuple[str, str | None]] = {}
    for raw in _iter_scenario_frame_raws(sc):
        if not isinstance(raw, str) or not raw.strip() or raw in bindings: continue
        try: rp = resolve_frame(raw, base).resolve(); key = str(rp)
        except (ValueError, OSError) as exc:
            ek = f"<unresolved:{raw}>"; errors[ek] = str(exc); bindings[raw] = (ek, None); continue
        if key not in cache and key not in errors:
            try: cache[key] = load_frame(rp)
            except _LOAD_ERRS as exc: errors[key] = str(exc)
        sha = cache[key].get("frame_sha256") if key in cache else None
        bindings[raw] = (key, sha if isinstance(sha, str) and sha else None)
    return cache, errors, bindings
def preload_scenario_frames(sc: Any, base: Path | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    return _preload_manifest(sc, base)[:2]
def _replay_deps_changed(rep_sc: Any, base: Path | None, orig_refs: dict[str, tuple[str, str | None]] | None,
                         fresh_cache: dict[str, dict[str, Any]], fresh_errors: dict[str, str],
                         fresh_refs: dict[str, tuple[str, str | None]] | None = None) -> bool:
    if fresh_errors: return True
    for raw in _iter_scenario_frame_raws(rep_sc):
        if not isinstance(raw, str) or not raw.strip() or orig_refs is None or raw not in orig_refs: return True
        ok_key, ok_sha = orig_refs[raw]
        if not ok_sha: return True
        if fresh_refs is not None and raw in fresh_refs: fk = fresh_refs[raw][0]
        else:
            try: fk = str(resolve_frame(raw, base).resolve())
            except (ValueError, OSError): return True
        if fk != ok_key or fk not in fresh_cache or fresh_cache[fk].get("frame_sha256") != ok_sha: return True
    return False
def _res_fp(raw: Any, base: Path | None, frame_refs: dict[str, tuple[str, str | None]] | None = None) -> Any:
    if isinstance(raw, _FrameKey): return raw
    if isinstance(raw, Path): return raw if str(raw).strip() else Path("")
    if not isinstance(raw, str) or not raw.strip(): return Path("")
    if frame_refs is not None and raw in frame_refs: return _FrameKey(frame_refs[raw][0])
    try: return resolve_frame(raw, base)
    except (ValueError, OSError):
        p = Path(raw); return (base.resolve() / p) if (not p.is_absolute() and base is not None) else p
def _norm_fp(p: Any, frame_refs: Any = None) -> Any:
    if isinstance(p, _FrameKey): return os.path.normcase(str(p))
    if not (isinstance(p, (Path, str)) and str(p).strip()): return None
    try: return os.path.normcase(str(p)) if frame_refs is not None else Path(p).resolve()
    except OSError: return Path(p)
def _dedup_fps(raws: list[Any], base: Path | None,
               frame_refs: dict[str, tuple[str, str | None]] | None = None) -> list[Any]:
    out, seen = [], set()
    for r in (x for x in raws if x is not None):
        if not str(rp := _res_fp(r, base, frame_refs)).strip(): out.append(Path(""))
        elif (k := _norm_fp(rp, frame_refs)) not in seen: seen.add(k); out.append(rp)
    return out
def _resolve_img(p: Any, base: Path | None, fc: Any, fe: Any, multi: bool,
                 frame_refs: dict[str, tuple[str, str | None]] | None = None) -> Any:
    if p is None or not str(p).strip(): return p
    if isinstance(p, _FrameKey):
        key = str(p)
        if fc is not None and key in fc: return fc[key]
        if fe is not None and key in fe: return ValueError(fe[key])
        if fc is not None or fe is not None: return ValueError(f"missing_pinned_frame:{key}")
        p = Path(key)
    elif fc is not None or fe is not None:
        try:
            kn = (set(fc) if fc else set()) | (set(fe) if fe else set())
            p, key = _lookup_frame_key(p, base, kn, frame_refs=frame_refs)
        except (ValueError, OSError) as exc: return ValueError(str(exc))
        if fc is not None and key in fc: return fc[key]
        if fe is not None and key in fe: return ValueError(fe[key])
    try: return load_frame(p) if multi else p
    except (ValueError, OSError): return p
def preload_step_frames(
    steps: Any, base: Path | None = None, *, frame_cache: dict[str, dict[str, Any]] | None = None,
    frame_errors: dict[str, str] | None = None, frame_refs: dict[str, tuple[str, str | None]] | None = None,
) -> tuple[list[dict[str, Any] | None], dict[int, str]]:
    if not isinstance(steps, list): return [], {}
    frames: list[dict[str, Any] | None] = []; errors: dict[int, str] = {}
    fc, fe = (dict(frame_cache) if frame_cache is not None else {}), (dict(frame_errors) if frame_errors else {})
    for idx, step in enumerate(steps):
        if not isinstance(step, dict) or "frame_path" not in step: frames.append(None); continue
        if not isinstance(raw := step["frame_path"], str) or not raw.strip():
            frames.append(None); errors[idx] = "invalid_frame_path:empty"; continue
        try: rp, key = _lookup_frame_key(raw, base, set(fc) | set(fe), frame_refs=frame_refs)
        except (ValueError, OSError) as exc: frames.append(None); errors[idx] = str(exc); continue
        if key not in fc and key not in fe:
            try: fc[key] = load_frame(rp)
            except _LOAD_ERRS as exc: fe[key] = str(exc)
        if key in fc: frames.append(fc[key])
        else: frames.append(None); errors[idx] = fe[key]
    return frames, errors
def validate_img_dict(frame: dict[str, Any]) -> dict[str, Any]:
    w, h, pixels = frame.get("width"), frame.get("height"), frame.get("pixels")
    if not _is_int(w) or not _is_int(h) or w <= 0 or h <= 0: raise ValueError("invalid_frame_dimensions")
    if not isinstance(pixels, (list, tuple)) or len(pixels) != w * h: raise ValueError("invalid_frame_pixels")
    for px in pixels:
        if not isinstance(px, (list, tuple)) or len(px) != 4 or not all(_is_int(c) and 0 <= c <= 255 for c in px):
            raise ValueError("invalid_frame_pixel_entry")
    out: dict[str, Any] = {"width": w, "height": h, "pixels": pixels}
    if isinstance(fsha := frame.get("frame_sha256"), str) and fsha: out["frame_sha256"] = fsha
    return out
def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
def _unfilter_row(filt: int, raw_row: bytes, prev: bytearray, bpp: int, name: str) -> bytearray:
    cur, stride = bytearray(raw_row), len(raw_row)
    if filt == 0: return cur
    if filt == 1:
        for i in range(bpp, stride): cur[i] = (cur[i] + cur[i - bpp]) & 0xFF
    elif filt == 2:
        for i in range(stride): cur[i] = (cur[i] + prev[i]) & 0xFF
    elif filt == 3:
        for i in range(stride): cur[i] = (cur[i] + (((cur[i - bpp] if i >= bpp else 0) + prev[i]) >> 1)) & 0xFF
    elif filt == 4:
        for i in range(stride):
            a, c = (cur[i - bpp], prev[i - bpp]) if i >= bpp else (0, 0)
            cur[i] = (cur[i] + _paeth(a, prev[i], c)) & 0xFF
    else: raise ValueError(f"invalid_png_filter:{name}:{filt}")
    return cur
def _parse_trns(data: bytes, ct: int, name: str) -> tuple[int, ...]:
    if ct in (4, 6): raise ValueError("invalid_trns_chunk_for_alpha_png")
    if ct == 2:
        if len(data) != 6: raise ValueError(f"invalid_png_trns_length:{name}:{len(data)}")
        vals = struct.unpack(">HHH", data)
    elif ct == 0:
        if len(data) != 2: raise ValueError(f"invalid_png_trns_length:{name}:{len(data)}")
        vals = struct.unpack(">H", data)
    else: raise ValueError(f"unsupported_png_trns:{name}:ct={ct}")
    if any(v > 255 for v in vals): raise ValueError(f"invalid_png_trns_value:{name}:{vals}")
    return vals
def _row_to_rgba(row: bytearray, ct: int, trns: tuple[int, ...] | None = None) -> list[tuple[int, int, int, int]]:
    if ct == 6: return [(row[i], row[i + 1], row[i + 2], row[i + 3]) for i in range(0, len(row), 4)]
    if ct == 2:
        return [(row[i], row[i + 1], row[i + 2], 255 if trns is None or (row[i], row[i + 1], row[i + 2]) != trns else 0)
                for i in range(0, len(row), 3)]
    if ct == 4: return [(row[i], row[i], row[i], row[i + 1]) for i in range(0, len(row), 2)]
    if trns is None: return [(v, v, v, 255) for v in row]
    tg = trns[0]
    return [(v, v, v, 0 if v == tg else 255) for v in row]
def _rgb_seq_to_rgba(seq: Any) -> list[tuple[int, int, int, int]]:
    return list(zip(seq[0::3], seq[1::3], seq[2::3], itertools.repeat(255)))
def _parse_ihdr(data: bytes, name: str) -> tuple[int, int, int]:
    if len(data) != 13: raise ValueError(f"invalid_png_ihdr_length:{name}:{len(data)}")
    w, h, depth, ct, comp, filt_m, interlace = struct.unpack(">IIBBBBB", data)
    if w <= 0 or h <= 0 or w * h > MAX_IMAGE_PIXELS: raise ValueError(f"invalid_png_dimensions:{name}:{w}x{h}")
    if depth != 8 or ct not in PNG_CHANNELS or comp != 0 or filt_m != 0 or interlace != 0:
        raise ValueError(f"unsupported_png_ihdr:{name}:depth={depth}:ct={ct}:i={interlace}")
    return w, h, ct
def _decompress_idat(idat_parts: list[bytes], expected_len: int, name: str) -> bytes:
    if expected_len > MAX_INPUT_BYTES: raise ValueError(f"png_uncompressed_too_large:{name}")
    try:
        dobj = zlib.decompressobj()
        dec = dobj.decompress(b"".join(idat_parts), expected_len + 1)
        if dobj.unconsumed_tail: raise ValueError(f"png_decompressed_too_large:{name}")
        dec += dobj.flush()
    except zlib.error as exc: raise ValueError(f"invalid_png_zlib:{name}:{exc}") from exc
    if not dobj.eof or dobj.unused_data: raise ValueError(f"invalid_png_zlib_stream:{name}")
    if len(dec) != expected_len: raise ValueError(f"png_decompressed_length_mismatch:{name}:{len(dec)}!={expected_len}")
    return dec
def decode_png_bytes(raw: bytes, name: str = "frame.png") -> dict[str, Any]:
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 8 or raw[:8] != PNG_SIG:
        raise ValueError(f"invalid_png_signature:{name}")
    offset, total, ihdr, ihdr_ct, trns = 8, len(raw), None, -1, None
    idat_parts: list[bytes] = []
    idat_ended, seen_iend, cidx = False, False, 0
    while offset < total:
        if offset + 12 > total: raise ValueError(f"truncated_png_chunk_header:{name}")
        clen, ctype = struct.unpack_from(">I4s", raw, offset)
        if not all((65 <= b <= 90) or (97 <= b <= 122) for b in ctype):
            raise ValueError(f"invalid_png_chunk_type:{name}:{ctype!r}")
        if clen > 0x7FFFFFFF: raise ValueError(f"invalid_png_chunk_length:{name}:{clen}")
        d_start = offset + 8; d_end, crc_end = d_start + clen, d_start + clen + 4
        if crc_end > total: raise ValueError(f"truncated_png_chunk:{name}:{ctype.decode('ascii')}")
        data = bytes(raw[d_start:d_end])
        if (zlib.crc32(ctype + data) & 0xFFFFFFFF) != struct.unpack_from(">I", raw, d_end)[0]:
            raise ValueError(f"png_crc_mismatch:{name}:{ctype.decode('ascii')}")
        offset = crc_end
        if cidx == 0:
            if ctype != b"IHDR": raise ValueError(f"png_ihdr_not_first:{name}")
            ihdr = _parse_ihdr(data, name); ihdr_ct = ihdr[2]
        elif ctype == b"IHDR": raise ValueError(f"png_duplicate_ihdr:{name}")
        elif ctype == b"IDAT":
            if idat_ended: raise ValueError(f"png_non_consecutive_idat:{name}")
            idat_parts.append(data)
        elif ctype == b"IEND":
            if clen != 0: raise ValueError(f"invalid_png_iend_length:{name}:{clen}")
            seen_iend = True; break
        elif (ctype[0] & 0x20) == 0:
            raise ValueError(f"unknown_critical_png_chunk:{ctype.decode('ascii', 'replace')}")
        elif ctype == b"tRNS":
            if idat_parts: raise ValueError(f"png_trns_after_idat:{name}")
            if trns is not None: raise ValueError(f"png_duplicate_trns:{name}")
            trns = _parse_trns(data, ihdr_ct, name)
        elif idat_parts: idat_ended = True
        cidx += 1
    if ihdr is None: raise ValueError(f"missing_png_ihdr:{name}")
    if not seen_iend: raise ValueError(f"missing_png_iend:{name}")
    if offset != total: raise ValueError(f"trailing_bytes_after_iend:{name}:{total - offset}")
    if not idat_parts: raise ValueError(f"missing_png_idat:{name}")
    w, h, ct = ihdr; bpp = PNG_CHANNELS[ct]; stride = w * bpp
    dec = _decompress_idat(idat_parts, h * (1 + stride), name)
    prev, pixels, pos = bytearray(stride), [], 0
    for _ in range(h):
        cur = _unfilter_row(dec[pos], dec[pos + 1 : pos + 1 + stride], prev, bpp, name)
        pos += 1 + stride; pixels.extend(_row_to_rgba(cur, ct, trns)); prev = cur
    return {"width": w, "height": h, "pixels": pixels}
def decode_ppm_bytes(raw: bytes, name: str = "frame.ppm") -> dict[str, Any]:
    toks, pos = [], 0
    for _ in range(4):
        m = PPM_TOK_RE.match(raw, pos)
        if not m: raise ValueError(f"truncated_ppm_header:{name}")
        toks.append(m.group(1)); pos = m.end()
    if toks[0] not in (b"P6", b"P3"): raise ValueError(f"unsupported_ppm_magic:{name}:{toks[0]!r}")
    if not all(tok.isdigit() for tok in toks[1:4]): raise ValueError(f"invalid_ppm_header:{name}")
    w, h, maxval = int(toks[1]), int(toks[2]), int(toks[3])
    if w <= 0 or h <= 0 or w * h > MAX_IMAGE_PIXELS: raise ValueError(f"invalid_ppm_dimensions:{name}:{w}x{h}")
    if maxval != 255: raise ValueError(f"unsupported_ppm_maxval:{name}:{maxval}")
    n_samples = w * h * 3
    if toks[0] == b"P6":
        if pos >= len(raw) or raw[pos] not in PPM_WS: raise ValueError(f"invalid_p6_separator:{name}")
        crlf = raw[pos : pos + 2] == b"\r\n" and len(raw) - (pos + 2) == n_samples
        payload = raw[pos + (2 if crlf else 1) :]
        if len(payload) != n_samples: raise ValueError(f"invalid_p6_payload_length:{name}:{len(payload)}!={n_samples}")
        return {"width": w, "height": h, "pixels": _rgb_seq_to_rgba(payload)}
    parts = PPM_COMMENT_RE.sub(b" ", raw[pos:]).split()
    if len(parts) != n_samples: raise ValueError(f"invalid_p3_sample_count:{name}:{len(parts)}!={n_samples}")
    vals = []
    for tok in parts:
        if not tok.isdigit(): raise ValueError(f"invalid_p3_sample:{name}")
        v = int(tok)
        if v > 255: raise ValueError(f"out_of_range_p3_sample:{name}:{v}")
        vals.append(v)
    return {"width": w, "height": h, "pixels": _rgb_seq_to_rgba(vals)}
def decode_png(path: Path | str) -> dict[str, Any]:
    p, raw = _read_bytes(path, "png"); img = decode_png_bytes(raw, p.name)
    img["frame_sha256"] = hashlib.sha256(raw).hexdigest(); return img
def load_frame(path: Path | str) -> dict[str, Any]:
    p, raw = _read_bytes(path, "image"); sha = hashlib.sha256(raw).hexdigest()
    if raw[:8] == PNG_SIG: img = decode_png_bytes(raw, p.name)
    elif raw[:2] in (b"P6", b"P3") and (len(raw) == 2 or raw[2] in PPM_WS or raw[2] == 35):
        img = decode_ppm_bytes(raw, p.name)
    else: raise ValueError(f"unsupported_image_format:{p.name}")
    img["frame_sha256"] = sha; return img
load_rgba_image = load_frame
def frame_mae_images(a: dict[str, Any], b: dict[str, Any]) -> float:
    if a["width"] != b["width"] or a["height"] != b["height"]:
        raise ValueError(f"frame_dimension_mismatch:{a['width']}x{a['height']}!={b['width']}x{b['height']}")
    pa, pb = a["pixels"], b["pixels"]
    if not pa or len(pa) != len(pb): raise ValueError("invalid_frame_pixels")
    return sum(abs(x[0] - y[0]) + abs(x[1] - y[1]) + abs(x[2] - y[2]) for x, y in zip(pa, pb)) / (len(pa) * 765.0)
def write_ppm_p6(path: Path | str, width: int, height: int, pixels: list[tuple[int, int, int, int]]) -> None:
    p = validate_path(path, "ppm_output")
    if not _is_int(width) or not _is_int(height) or width <= 0 or height <= 0: raise ValueError("invalid_ppm_dim")
    if not isinstance(pixels, (list, tuple)) or len(pixels) != width * height:
        got = len(pixels) if isinstance(pixels, (list, tuple)) else "bad"
        raise ValueError(f"pixel_count_mismatch:{got}!={width * height}")
    body = bytearray()
    for px in pixels:
        if not isinstance(px, (list, tuple)) or len(px) < 3 or not all(_is_int(px[c]) for c in (0, 1, 2)):
            raise ValueError("invalid_ppm_pixel")
        body.extend((max(0, min(255, px[0])), max(0, min(255, px[1])), max(0, min(255, px[2]))))
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(f"P6\n{width} {height}\n255\n".encode("ascii") + bytes(body))
    except OSError as exc: raise ValueError(f"write_error:ppm_output:{exc}") from exc
DEFAULT_ROI, DEFAULT_FILL_RGB, CHEST_OPEN_RGB = (8, 10, 64, 12), (220, 40, 40), (240, 210, 60)
CHEST_CLOSED_RGB = (110, 80, 50); _PPM_CACHE: dict[tuple[Any, ...], tuple[bytes, str]] = {}
def render_hud_frame_cached(path: Path | str, hp_ratio: float, **kw: Any) -> tuple[Path, str]:
    g, out_p = kw.get, Path(path); w, h = int(g("width", 80)), int(g("height", 32))
    roi = (rx, ry, rw, rh) = g("roi", DEFAULT_ROI); bg, fg = g("bg_rgb", (25, 28, 36)), g("fill_rgb", DEFAULT_FILL_RGB)
    mg, co = g("marker_rgb", (60, 140, 220)), g("chest_open")
    if min(w, h, rw, rh) <= 0 or min(rx, ry) < 0 or rx + rw > w or ry + rh > h:
        raise ValueError(f"invalid_render_roi:roi={roi}:frame={w}x{h}")
    fw = round(rw * max(0.0, min(1.0, float(hp_ratio))))
    if (key := (w, h, roi, fw, bg, fg, mg, co)) in _PPM_CACHE:
        raw, dig = _PPM_CACHE[key]; out_p.parent.mkdir(parents=True, exist_ok=True); out_p.write_bytes(raw)
        return out_p, dig
    px, f_px, m_px = [(*bg, 255)] * (w * h), (*fg, 255), (*mg, 255)
    for y in range(h):
        if y < ry - 1 or y > ry + rh: px[y * w + 2 : y * w + max(2, w - 2)] = [m_px] * max(0, w - 4)
        if ry <= y < ry + rh and fw > 0: px[y * w + rx : y * w + rx + fw] = [f_px] * fw
    if co is not None and rx >= 6 and ry + 4 <= h:
        c_px = (*(CHEST_OPEN_RGB if co else CHEST_CLOSED_RGB), 255)
        for cy in range(ry + 2, min(h, ry + 6)): px[cy * w + 2 : cy * w + 6] = [c_px] * 4
    write_ppm_p6(out_p, w, h, px); raw = out_p.read_bytes()
    _PPM_CACHE[key] = (raw, dig := hashlib.sha256(raw).hexdigest()); return out_p, dig
def render_hud_frame(path: Path | str, hp_ratio: float, **kw: Any) -> Path:
    return render_hud_frame_cached(path, hp_ratio, **kw)[0]
