from __future__ import annotations

import json
from pathlib import Path
import struct
from typing import Any


def _audit_steampipe_config(config_path: Path, schema_version: str) -> dict[str, Any]:
    # WHY(platform): Steam SteamPipe delta patching needs 1 MB alignment and no outer compression or encryption.
    if not config_path.is_file():
        return {"schema_version": schema_version, "valid": False, "errors": [f"SteamPipe config not found: {config_path}"], "metrics": {}}
    doc = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        return {"schema_version": schema_version, "valid": False, "errors": ["SteamPipe config root must be a JSON object"], "metrics": {}}

    errors: list[str] = []

    def _check_entry(label: str, cfg: dict[str, Any]) -> None:
        align = cfg.get("chunk_align_bytes")
        if isinstance(align, bool) or align != 1048576:
            errors.append(
                f"{label}: chunk_align_bytes={align!r} != required 1048576 (1 MB SteamPipe delta-chunk boundary)"
            )
        if cfg.get("outer_compression") is not False:
            errors.append(
                f"{label}: outer_compression={cfg.get('outer_compression')!r} must be false (outer zip/zstd defeats SteamPipe chunk deduplication)"
            )
        if cfg.get("outer_encryption") is not False:
            errors.append(
                f"{label}: outer_encryption={cfg.get('outer_encryption')!r} must be false (outer archive encryption randomizes chunks and causes full-archive redownloads)"
            )

    archives = doc.get("archives")
    if isinstance(archives, list) and archives:
        for idx, arc in enumerate(archives):
            if not isinstance(arc, dict):
                errors.append(f"archives[{idx}]: expected object")
                continue
            _check_entry(str(arc.get("name", f"archives[{idx}]")), arc)
    else:
        _check_entry("steampipe", doc)

    return {
        "schema_version": schema_version,
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "archives_checked": len(archives) if isinstance(archives, list) and archives else 1,
            "chunk_align_bytes": doc.get("chunk_align_bytes"),
            "outer_compression": doc.get("outer_compression"),
            "outer_encryption": doc.get("outer_encryption"),
        },
    }


def audit_elf_16kb_alignment(so_path: Path) -> dict[str, Any]:
    # WHY(platform): Android 15+ 16 KB page devices load only ELF .so files whose PT_LOAD segments have p_align >= 16384.
    data = so_path.read_bytes()
    if len(data) < 64 or data[:4] != b"\x7fELF":
        return {"path": str(so_path), "valid": False, "errors": [f"{so_path.name}: not a valid ELF binary"], "segments": []}
    ei_class = data[4]
    ei_data = data[5]
    if ei_class != 2:
        return {"path": str(so_path), "valid": False, "errors": [f"{so_path.name}: expected 64-bit ELF (EI_CLASS=2, got {ei_class})"], "segments": []}
    if ei_data not in (1, 2):
        return {"path": str(so_path), "valid": False, "errors": [f"{so_path.name}: invalid ELF endianness EI_DATA={ei_data}"], "segments": []}
    endian = "<" if ei_data == 1 else ">"

    e_phoff = struct.unpack_from(f"{endian}Q", data, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from(f"{endian}HH", data, 54)
    if e_phentsize < 56 or e_phoff + e_phentsize * e_phnum > len(data):
        return {"path": str(so_path), "valid": False, "errors": [f"{so_path.name}: invalid ELF64 program header table"], "segments": []}

    errors: list[str] = []
    segments: list[dict[str, Any]] = []
    pt_load_found = 0
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type, _p_flags, p_offset, p_vaddr, _p_paddr, _p_filesz, _p_memsz, p_align = struct.unpack_from(
            f"{endian}IIQQQQQQ", data, off
        )
        if p_type == 1:
            pt_load_found += 1
            is_pow2 = p_align > 0 and (p_align & (p_align - 1)) == 0
            aligned = is_pow2 and (p_align >= 16384) and ((p_offset % 16384) == (p_vaddr % 16384))
            segments.append({"index": i, "p_align": p_align, "p_offset": p_offset, "p_vaddr": p_vaddr, "aligned_16kb": aligned})
            if not aligned:
                errors.append(
                    f"{so_path.name}: PT_LOAD[{i}] fails Android 15+ 16 KB alignment (p_align={p_align}, pow2={is_pow2}, offset%16K={p_offset % 16384}, vaddr%16K={p_vaddr % 16384})"
                )

    if pt_load_found == 0:
        errors.append(f"{so_path.name}: zero PT_LOAD segments found")

    return {"path": str(so_path), "valid": len(errors) == 0, "errors": errors, "segments": segments}
