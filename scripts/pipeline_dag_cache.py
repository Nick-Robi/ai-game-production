from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
from typing import Any, NamedTuple

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.pipeline_mesh_order import order_coincident_vertices, quantize_coords

CACHE_STAGES: tuple[str, ...] = (
    "calibrated_views",
    "draped_raw",
    "retopo_solidified",
    "rigged_masked_morphed",
    "oracle_renders",
)
MANIFEST_NAME = "manifest.json"
MANIFEST_SCHEMA_VERSION = "1.0.0"
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
MORTON_MAX = (1 << 21) - 1
GLB_MAGIC, CHUNK_JSON, CHUNK_BIN = 0x46546C67, 0x4E4F534A, 0x004E4942
INDEX_FORMATS: dict[int, tuple[str, int]] = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4)}


class CanonicalMesh(NamedTuple):
    vertices: list[tuple[float, float, float]]
    faces: list[tuple[int, ...]]
    material_ids: list[int] | None


def _validate_stage(stage: str) -> str:
    if stage not in CACHE_STAGES:
        raise ValueError(f"Unknown cache stage {stage!r}; expected one of {CACHE_STAGES}")
    return stage


def _validate_key(key: str) -> str:
    if not isinstance(key, str) or not HEX64_RE.fullmatch(key):
        raise ValueError(f"Invalid SHA-256 cache key: {key!r}")
    return key


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
            total += len(chunk)
    return digest.hexdigest(), total


def _normalize_param(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Non-finite parameter value: {value!r}")
        return 0.0 if value == 0.0 else value
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, Mapping):
        return {str(k): _normalize_param(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, (list, tuple)):
        return [_normalize_param(v) for v in value]
    raise TypeError(f"Unsupported cache parameter type: {type(value).__name__}")


def _hash_input_entry(label: str, path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Cache input path does not exist: {path}")
    if path.is_file():
        digest, size = _sha256_file(path)
        return [{"label": label, "rel": path.name, "bytes": size, "sha256": digest}]
    if path.is_dir():
        entries: list[dict[str, Any]] = []
        for item in sorted(p for p in path.rglob("*") if p.is_file()):
            digest, size = _sha256_file(item)
            entries.append({"label": label, "rel": item.relative_to(path).as_posix(), "bytes": size, "sha256": digest})
        return entries
    raise ValueError(f"Unsupported cache input path type: {path}")


def compute_stage_key(
    stage: str,
    tool_semver: str,
    schema_semver: str,
    input_paths: Sequence[Path | str] | Mapping[str, Path | str],
    params: Mapping[str, Any],
) -> str:
    _validate_stage(stage)
    if not tool_semver or not isinstance(tool_semver, str):
        raise ValueError("tool_semver must be a non-empty string")
    if not schema_semver or not isinstance(schema_semver, str):
        raise ValueError("schema_semver must be a non-empty string")
    inputs: list[dict[str, Any]] = []
    if isinstance(input_paths, Mapping):
        for label, raw_path in sorted(input_paths.items(), key=lambda kv: str(kv[0])):
            inputs.extend(_hash_input_entry(str(label), Path(raw_path)))
    else:
        for idx, raw_path in enumerate(input_paths):
            inputs.extend(_hash_input_entry(f"input_{idx}", Path(raw_path)))
    payload = {
        "stage": stage,
        "tool_semver": tool_semver,
        "schema_semver": schema_semver,
        "inputs": inputs,
        "params": _normalize_param(dict(params)),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _safe_artifact_relpath(rel_name: str) -> Path:
    if not isinstance(rel_name, str) or not rel_name or "\0" in rel_name:
        raise ValueError(f"Invalid artifact relative path: {rel_name!r}")
    rel = Path(rel_name)
    if rel.anchor or not rel.parts or ".." in rel.parts or rel.parts[0].casefold() == MANIFEST_NAME.casefold():
        raise ValueError(f"Unsafe artifact relative path: {rel_name!r}")
    return rel


def cache_lookup(cache_dir: Path | str, stage: str, key: str) -> Path | None:
    _validate_stage(stage)
    _validate_key(key)
    entry_dir = (Path(cache_dir) / stage / key).resolve()
    manifest_path = entry_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(manifest, dict) or manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        return None
    artifacts = manifest.get("artifacts")
    if not artifacts:
        return None
    if manifest.get("stage") != stage or manifest.get("key") != key or not isinstance(artifacts, dict):
        return None
    for rel_name, meta in artifacts.items():
        if not isinstance(meta, dict) or type(meta.get("bytes")) is not int:
            return None
        if not isinstance(meta.get("sha256"), str) or not HEX64_RE.fullmatch(meta["sha256"]):
            return None
        try:
            rel = _safe_artifact_relpath(rel_name)
            target = (entry_dir / rel).resolve()
            if entry_dir not in target.parents or not target.is_file():
                return None
            actual_sha, actual_size = _sha256_file(target)
        except (OSError, ValueError, RuntimeError):
            return None
        if actual_sha != meta["sha256"] or actual_size != meta.get("bytes"):
            return None
    return entry_dir


def _replace_cache_entry(tmp_dir: Path, final_dir: Path) -> None:
    backup = Path(tempfile.mkdtemp(prefix=f".stale-{final_dir.name[:12]}-", dir=final_dir.parent))
    stale = backup / "entry"
    try:
        os.replace(final_dir, stale)
    except OSError:
        backup.rmdir()
        raise
    try:
        os.replace(tmp_dir, final_dir)
    except OSError:
        if not final_dir.exists():
            os.replace(stale, final_dir)
            backup.rmdir()
        raise
    shutil.rmtree(backup, ignore_errors=True)


def cache_store(cache_dir: Path | str, stage: str, key: str, artifacts: Mapping[str, bytes]) -> Path:
    _validate_stage(stage)
    _validate_key(key)
    if not isinstance(artifacts, Mapping) or not artifacts:
        raise ValueError("Cache entries require at least one artifact")
    stage_dir = Path(cache_dir) / stage
    stage_dir.mkdir(parents=True, exist_ok=True)
    final_dir = stage_dir / key
    tmp_dir = Path(tempfile.mkdtemp(prefix=f".tmp-{key[:12]}-", dir=stage_dir))
    try:
        manifest_artifacts: dict[str, dict[str, Any]] = {}
        for rel_name, raw_bytes in sorted(artifacts.items()):
            if not isinstance(raw_bytes, (bytes, bytearray, memoryview)):
                raise TypeError(f"Artifact {rel_name!r} payload must be bytes-like")
            payload = bytes(raw_bytes)
            rel = _safe_artifact_relpath(rel_name)
            dest = tmp_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                raise ValueError(f"Duplicate artifact path: {rel_name!r}")
            dest.write_bytes(payload)
            manifest_artifacts[rel.as_posix()] = {"sha256": hashlib.sha256(payload).hexdigest(), "bytes": len(payload)}
        manifest = {"schema_version": MANIFEST_SCHEMA_VERSION, "stage": stage, "key": key, "artifacts": manifest_artifacts}
        (tmp_dir / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")
        if final_dir.exists():
            if cache_lookup(cache_dir, stage, key) is not None:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return final_dir.resolve()
            _replace_cache_entry(tmp_dir, final_dir)
        else:
            os.replace(tmp_dir, final_dir)
        return final_dir.resolve()
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise


def _part1by2(n: int) -> int:
    n &= MORTON_MAX
    n = (n | (n << 32)) & 0x1F00000000FFFF
    n = (n | (n << 16)) & 0x1F0000FF0000FF
    n = (n | (n << 8)) & 0x100F00F00F00F00F
    n = (n | (n << 4)) & 0x10C30C30C30C30C3
    return (n | (n << 2)) & 0x1249249249249249


def morton3d(ix: int, iy: int, iz: int) -> int:
    cx = min(MORTON_MAX, max(0, int(ix)))
    cy = min(MORTON_MAX, max(0, int(iy)))
    cz = min(MORTON_MAX, max(0, int(iz)))
    return _part1by2(cx) | (_part1by2(cy) << 1) | (_part1by2(cz) << 2)


def _rotate_face_canonical(face: Sequence[int]) -> tuple[int, ...]:
    if not face:
        return ()
    min_pos = min(range(len(face)), key=lambda idx: face[idx])
    return tuple(face[min_pos:]) + tuple(face[:min_pos])


def canonicalize_mesh_order(
    vertices: Sequence[Sequence[float]],
    faces: Sequence[Sequence[int]],
    material_ids: Sequence[int] | None = None,
    step: float = 1e-5,
) -> CanonicalMesh:
    if material_ids is not None and len(material_ids) != len(faces):
        raise ValueError(f"material_ids length ({len(material_ids)}) != faces length ({len(faces)})")
    qverts = quantize_coords(vertices, step=step)
    if not qverts:
        return CanonicalMesh([], [], [] if material_ids is not None else None)
    mins = [min(v[a] for v in qverts) for a in range(3)]
    spans = [max(v[a] for v in qverts) - mins[a] for a in range(3)]
    keyed: list[tuple[int, float, float, float, int]] = []
    for old_idx, (qx, qy, qz) in enumerate(qverts):
        gx = int(round(((qx - mins[0]) / spans[0]) * MORTON_MAX)) if spans[0] > 0.0 else 0
        gy = int(round(((qy - mins[1]) / spans[1]) * MORTON_MAX)) if spans[1] > 0.0 else 0
        gz = int(round(((qz - mins[2]) / spans[2]) * MORTON_MAX)) if spans[2] > 0.0 else 0
        keyed.append((morton3d(gx, gy, gz), qx, qy, qz, old_idx))
    keyed.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    keyed = order_coincident_vertices(keyed, faces, material_ids)
    old_to_new = [0] * len(qverts)
    new_verts: list[tuple[float, float, float]] = []
    for new_idx, (_, qx, qy, qz, old_idx) in enumerate(keyed):
        old_to_new[old_idx] = new_idx
        new_verts.append((qx, qy, qz))
    remapped = [_rotate_face_canonical([old_to_new[int(vi)] for vi in face]) for face in faces]
    if material_ids is None:
        remapped.sort()
        return CanonicalMesh(new_verts, remapped, None)
    paired = sorted(zip(remapped, (int(m) for m in material_ids)), key=lambda item: (item[0], item[1]))
    return CanonicalMesh(new_verts, [item[0] for item in paired], [item[1] for item in paired])


def hash_canonical_mesh(
    vertices: Sequence[Sequence[float]],
    faces: Sequence[Sequence[int]],
    material_ids: Sequence[int] | None = None,
    step: float = 1e-5,
) -> str:
    canon = canonicalize_mesh_order(vertices, faces, material_ids=material_ids, step=step)
    digest = hashlib.sha256()
    digest.update(struct.pack("<II", len(canon.vertices), len(canon.faces)))
    for x, y, z in canon.vertices:
        digest.update(struct.pack("<ddd", x, y, z))
    for face in canon.faces:
        digest.update(struct.pack("<I", len(face)))
        for idx in face:
            digest.update(struct.pack("<I", idx))
    if canon.material_ids is not None:
        digest.update(b"MAT1")
        for mat in canon.material_ids:
            digest.update(struct.pack("<i", mat))
    return digest.hexdigest()


def extract_glb_geometry(
    path: Path | str,
    mesh_name: str | None = None,
) -> tuple[list[tuple[float, float, float]], list[tuple[int, ...]], list[int]]:
    raw = Path(path).read_bytes()
    if len(raw) < 20:
        raise ValueError(f"Truncated GLB file: {path}")
    magic, version, total_len = struct.unpack_from("<III", raw, 0)
    if magic != GLB_MAGIC or version != 2 or total_len > len(raw):
        raise ValueError(f"Invalid GLB header in {path}")
    offset, gltf, bin_blob = 12, None, b""
    while offset + 8 <= total_len:
        chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
        payload = raw[offset + 8 : offset + 8 + chunk_len]
        offset += 8 + chunk_len
        if chunk_type == CHUNK_JSON and gltf is None:
            gltf = json.loads(payload.decode("utf-8"))
        elif chunk_type == CHUNK_BIN and not bin_blob:
            bin_blob = payload
    if gltf is None:
        raise ValueError(f"Missing JSON chunk in {path}")
    accessors, views = gltf.get("accessors", []), gltf.get("bufferViews", [])
    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    material_ids: list[int] = []
    for mesh in gltf.get("meshes", []):
        if mesh_name is not None and mesh.get("name") != mesh_name:
            continue
        for prim in mesh.get("primitives", []):
            pos_idx = prim.get("attributes", {}).get("POSITION")
            if pos_idx is None:
                continue
            p_acc = accessors[pos_idx]
            p_view = views[p_acc["bufferView"]]
            p_stride = p_view.get("byteStride") or 12
            p_off = p_view.get("byteOffset", 0) + p_acc.get("byteOffset", 0)
            v_off = len(vertices)
            for i in range(p_acc["count"]):
                vertices.append(struct.unpack_from("<fff", bin_blob, p_off + i * p_stride))
            if "indices" in prim:
                i_acc = accessors[prim["indices"]]
                i_view = views[i_acc["bufferView"]]
                fmt, esize = INDEX_FORMATS[i_acc["componentType"]]
                i_off = i_view.get("byteOffset", 0) + i_acc.get("byteOffset", 0)
                i_stride = i_view.get("byteStride") or esize
                indices = [struct.unpack_from(f"<{fmt}", bin_blob, i_off + i * i_stride)[0] for i in range(i_acc["count"])]
            else:
                indices = list(range(p_acc["count"]))
            mat_id = int(prim.get("material", -1))
            for i in range(0, len(indices) - 2, 3):
                faces.append((v_off + indices[i], v_off + indices[i + 1], v_off + indices[i + 2]))
                material_ids.append(mat_id)
    return vertices, faces, material_ids


def _load_mesh_file(path: Path) -> tuple[list[tuple[float, float, float]], list[tuple[int, ...]], list[int] | None]:
    if path.suffix.lower() == ".glb":
        return extract_glb_geometry(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["vertices"], data["faces"], data.get("material_ids")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline_dag_cache")
    sub = parser.add_subparsers(dest="command", required=True)
    key_p = sub.add_parser("key")
    key_p.add_argument("--stage", required=True, choices=CACHE_STAGES)
    key_p.add_argument("--tool-semver", required=True)
    key_p.add_argument("--schema-semver", required=True)
    key_p.add_argument("--input", action="append", default=[])
    key_p.add_argument("--params-json", default="{}")
    det_p = sub.add_parser("verify-determinism")
    det_p.add_argument("--mesh-a", required=True)
    det_p.add_argument("--mesh-b", required=True)
    det_p.add_argument("--step", type=float, default=1e-5)
    args = parser.parse_args(argv)
    if args.command == "key":
        digest = compute_stage_key(args.stage, args.tool_semver, args.schema_semver, args.input, json.loads(args.params_json))
        print(json.dumps({"stage": args.stage, "key": digest}, sort_keys=True))
        return 0
    va, fa, ma = _load_mesh_file(Path(args.mesh_a))
    vb, fb, mb = _load_mesh_file(Path(args.mesh_b))
    ha, hb = hash_canonical_mesh(va, fa, ma, step=args.step), hash_canonical_mesh(vb, fb, mb, step=args.step)
    print(json.dumps({"deterministic": ha == hb, "hash_a": ha, "hash_b": hb}, sort_keys=True))
    return 0 if ha == hb else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
