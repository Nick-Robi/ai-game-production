from __future__ import annotations

import base64
import json
from pathlib import Path
import struct
from typing import Any


GLB_MAGIC = 0x46546C67
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942


def load_gltf_container(path: Path) -> tuple[dict[str, Any], list[bytes]]:
    raw = path.read_bytes()
    ext = path.suffix.lower()
    bin_chunk: bytes | None = None

    if ext in {".glb", ".vrm"} or (len(raw) >= 12 and struct.unpack_from("<I", raw, 0)[0] == GLB_MAGIC):
        if len(raw) < 20:
            raise ValueError(f"{path.name}: truncated GLB header (< 20 bytes)")
        magic, version, total_len = struct.unpack_from("<III", raw, 0)
        if magic != GLB_MAGIC:
            raise ValueError(f"{path.name}: invalid GLB magic 0x{magic:08x}")
        if version != 2:
            raise ValueError(f"{path.name}: unsupported GLB version {version} (expected 2)")
        if total_len > len(raw):
            raise ValueError(f"{path.name}: GLB header length {total_len} exceeds file size {len(raw)}")

        offset = 12
        json_bytes: bytes | None = None
        while offset + 8 <= total_len:
            chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
            offset += 8
            if offset + chunk_len > total_len:
                raise ValueError(f"{path.name}: chunk overruns GLB container")
            payload = raw[offset : offset + chunk_len]
            offset += chunk_len
            if chunk_type == CHUNK_JSON and json_bytes is None:
                json_bytes = payload
            elif chunk_type == CHUNK_BIN and bin_chunk is None:
                bin_chunk = payload
        if json_bytes is None:
            raise ValueError(f"{path.name}: GLB missing JSON chunk")
        doc = json.loads(json_bytes.decode("utf-8"))
    else:
        doc = json.loads(raw.decode("utf-8"))

    if not isinstance(doc, dict) or doc.get("asset", {}).get("version") != "2.0":
        raise ValueError(f"{path.name}: missing or unsupported glTF asset.version (expected '2.0')")

    buffers: list[bytes] = []
    exts_used = set(doc.get("extensionsUsed", [])) | set(doc.get("extensionsRequired", []))
    has_ext_buffer_codec = bool(exts_used & {"EXT_meshopt_compression", "KHR_draco_mesh_compression"})
    for idx, buf_def in enumerate(doc.get("buffers", [])):
        uri = buf_def.get("uri")
        if uri is None:
            if idx == 0 and bin_chunk is not None:
                buffers.append(bin_chunk)
            elif has_ext_buffer_codec or "EXT_meshopt_compression" in buf_def.get("extensions", {}):
                buffers.append(b"\x00" * int(buf_def.get("byteLength", 0)))
            else:
                raise ValueError(f"{path.name}: buffer[{idx}] has no URI and no GLB BIN chunk")
        elif uri.startswith("data:"):
            _, encoded = uri.split(",", 1)
            buffers.append(base64.b64decode(encoded))
        else:
            buf_path = (path.parent / uri).resolve()
            if not buf_path.is_file():
                raise ValueError(f"{path.name}: missing external buffer '{uri}'")
            buffers.append(buf_path.read_bytes())

    return doc, buffers
