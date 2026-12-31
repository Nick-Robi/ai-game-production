from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.blender_character_worker import build_export_kwargs, build_quadriflow_kwargs, resolve_qremeshify_dir
from scripts.character_face_wrap import distinct_paths, load_contract_landmarks, read_glb, remap_glb_uv1
from scripts.character_mesh_segment import ANATOMICAL_PROFILES, PART_TAXONOMY
from scripts.character_retopo_guards import audit_character_retopo_config
from scripts.rig_pipeline import inspect_rig

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKER_SCRIPT = Path(__file__).resolve().with_name("blender_character_worker.py")
ENGINE_CHOICES = ("godot", "unity", "unreal", "web", "custom")
PROFILE_CHOICES = tuple(ANATOMICAL_PROFILES.keys())


def _valid_uv_landmarks(path: Path | None, contract: Path | None) -> bool:
    if not path or not path.is_file():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return False
    points = data.get("landmarks_3d") or data.get("landmarks") or data
    if not isinstance(points, dict):
        return False
    shared = points.keys() & load_contract_landmarks(contract).keys()
    return len(shared) >= 3 and all(
        isinstance(points[key], list) and len(points[key]) == 2
        and all(type(v) in (int, float) and math.isfinite(v) for v in points[key]) for key in shared
    )


def resolve_blender_binary(explicit: Path | None = None) -> Path | None:
    if explicit is not None:
        return explicit if explicit.is_file() else None
    env_bin = os.environ.get("BLENDER_BIN", "").strip()
    if env_bin:
        env_path = Path(env_bin)
        if env_path.is_file():
            return env_path
    found = shutil.which("blender")
    if found:
        return Path(found)
    prog_files = os.environ.get("ProgramFiles")
    candidates: list[Path] = []
    if prog_files:
        for ver in ("Blender 5.3", "Blender 5.2"):
            candidates.append(Path(prog_files) / "Blender Foundation" / ver / "blender.exe")
    candidates.extend([
        Path("/Applications/Blender.app/Contents/MacOS/Blender"),
        Path("/usr/bin/blender"),
    ])
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def probe_optional_native_libs() -> dict[str, bool]:
    # WHY(platform): Linux and Windows CI Python runtimes omit optional native mesh wheels (igl, pymeshlab, xatlas).
    return {name: importlib.util.find_spec(name) is not None for name in ("igl", "pymeshlab", "xatlas")}


def check_nonempty_glb_geometry(gltf_doc: dict[str, Any]) -> list[str]:
    meshes, accessors = gltf_doc.get("meshes") or [], gltf_doc.get("accessors") or []
    if not meshes:
        return ["GLB contains zero meshes (empty geometry inverts BVH bounds)"]
    errs: list[str] = []
    for m_i, mesh in enumerate(meshes):
        prims = mesh.get("primitives") or []
        if not prims:
            errs.append(f"mesh[{m_i}] contains zero primitives")
            continue
        for p_i, prim in enumerate(prims):
            pos_i = (prim.get("attributes") or {}).get("POSITION")
            if type(pos_i) is not int or not (0 <= pos_i < len(accessors)) or int(accessors[pos_i].get("count", 0)) <= 0:
                errs.append(f"mesh[{m_i}].prim[{p_i}] has 0 vertices (empty geometry inverts BVH bounds)")
    return errs


def build_pipeline_plan(
    *,
    engine: str,
    profile: str,
    target_tris: int,
    use_qremeshify: bool,
    allow_web_webp: bool = False,
) -> dict[str, Any]:
    qremesh_dir = resolve_qremeshify_dir(REPO_ROOT)
    blender_bin = resolve_blender_binary()
    parts = {
        name: {
            "face_set_id": meta["face_set_id"],
            "strategy": meta["strategy"],
            "target_faces": max(120, int(round(target_tris * meta["budget_share"]))),
        }
        for name, meta in PART_TAXONOMY.items()
    }
    native_libs = probe_optional_native_libs()
    return {
        "schema_version": "1.0.0",
        "engine": engine,
        "profile": profile,
        "target_tris": target_tris,
        "blender_binary": str(blender_bin) if blender_bin else None,
        "qremeshify_dir": str(qremesh_dir) if (qremesh_dir and use_qremeshify) else None,
        "optional_native_libs": native_libs,
        "uv_fallback": "xatlas" if native_libs["xatlas"] else "stdlib_lscm_fallback",
        "quadriflow_defaults": build_quadriflow_kwargs(target_faces=max(120, target_tris // 5)),
        "webp_permitted": bool(engine == "web" and allow_web_webp),
        "parts": parts,
    }


def run_blender_worker_job(
    *,
    input_mesh: Path,
    output_glb: Path,
    engine: str,
    profile: str,
    target_tris: int,
    use_qremeshify: bool,
    stage: str = "run-all",
    allow_web_webp: bool = False,
    landmarks_out: Path | None = None,
    report_out: Path | None = None,
    blender_bin: Path | None = None,
    contract_path: Path | None = None,
    landmarks_json: Path | None = None,
    landmark_space: str = "position",
    skip_rig_validate: bool = False,
    review_dir: Path | None = None,
) -> dict[str, Any]:
    distinct_paths([input_mesh, contract_path, landmarks_json], [output_glb, landmarks_out, report_out])
    if contract_path is not None and landmark_space == "uv0" and not _valid_uv_landmarks(landmarks_json, contract_path):
        raise ValueError("UV0 requires matching 2D landmarks")
    resolved_blender = resolve_blender_binary(blender_bin)
    if resolved_blender is None:
        raise FileNotFoundError("Blender 5.2+ executable not found via --blender-bin, BLENDER_BIN, or PATH")
    if not input_mesh.is_file():
        raise FileNotFoundError(f"Input mesh not found: {input_mesh}")

    output_glb.parent.mkdir(parents=True, exist_ok=True)
    destination = output_glb.resolve()
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        tmp_dir = Path(tmp)
        output_glb = tmp_dir / "candidate.glb"
        lm_path = tmp_dir / "landmarks.json"
        rep_path = tmp_dir / "worker_report.json"
        job_path = tmp_dir / "job.json"
        job_payload = {
            "input_mesh": str(input_mesh.resolve()),
            "review_dir": str(review_dir.resolve()) if review_dir else None,
            "output_glb": str(output_glb.resolve()),
            "repo_root": str(REPO_ROOT),
            "engine": engine,
            "profile": profile,
            "stage": stage,
            "target_tris": int(target_tris),
            "use_qremeshify": bool(use_qremeshify),
            "allow_web_webp": bool(allow_web_webp),
            "landmarks_out": str(lm_path.resolve()),
            "report_out": str(rep_path.resolve()),
        }
        job_path.write_text(json.dumps(job_payload, indent=2), encoding="utf-8")
        cmd = [
            str(resolved_blender),
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(WORKER_SCRIPT),
            "--",
            str(job_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Blender worker failed (rc={proc.returncode}): {proc.stderr[-1200:] or proc.stdout[-1200:]}")
        report = json.loads(rep_path.read_text(encoding="utf-8"))

        if contract_path is not None:
            uv1_info = remap_glb_uv1(
                output_glb,
                tmp_dir / "mapped.glb",
                contract_path=contract_path,
                landmarks_json=landmarks_json or lm_path,
                landmark_space=landmark_space,
            )
            output_glb = tmp_dir / "mapped.glb"
            uv1_info["out_glb"] = str(destination)
            report["uv1_remap"] = uv1_info

        gltf_doc, _ = read_glb(output_glb)
        geom_errs = check_nonempty_glb_geometry(gltf_doc)
        if geom_errs:
            raise RuntimeError(f"Empty mesh guard failed: {geom_errs}")
        exts_used = set(gltf_doc.get("extensionsUsed") or [])
        exts_req = set(gltf_doc.get("extensionsRequired") or [])
        models_used = ["qremeshify-quadwild-bimdf"] if use_qremeshify else ["blender-5.3-bpy"]
        guard_res = audit_character_retopo_config(
            engine=engine,
            models=models_used,
            extensions_used=exts_used,
            extensions_required=exts_req,
            asset_name=destination.name,
        )
        report["guard_audit"] = guard_res
        if not guard_res["valid"]:
            raise RuntimeError(f"Character retopo guard validation failed: {guard_res['errors']}")

        if not skip_rig_validate:
            rig_res = inspect_rig(output_glb, require_skin=False, engine=engine)
            report["rig_validation"] = rig_res
            if not rig_res["valid"]:
                raise RuntimeError(f"Rig/glTF engine check failed: {rig_res['errors']}")
        report["output_glb"] = str(destination)
        report["review_status"] = "HOLD"
        if landmarks_out:
            landmarks_out.write_bytes(lm_path.read_bytes())
        if report_out:
            report_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        output_glb.replace(destination)
    return report


def _add_common_engine_flags(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--engine", choices=ENGINE_CHOICES, default="godot")
    sp.add_argument("--profile", choices=PROFILE_CHOICES, default="stylized_humanoid")
    sp.add_argument("--target-tris", type=int, default=24000)
    sp.add_argument("--no-qremeshify", action="store_true")
    sp.add_argument("--allow-web-webp", action="store_true")
    sp.add_argument("--blender-bin", type=Path, default=None)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="character_retopo_pipeline.py",
        description="Engine-agnostic Model-First headless Blender 5.2+ character segmentation, hybrid quad retopo, and face UV1/normal polish CLI.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    sp_plan = sub.add_parser("plan", help="Emit deterministic part segmentation, retopo routing, and toolchain plan JSON.")
    _add_common_engine_flags(sp_plan)

    for cmd_name, cmd_help in (
        ("segment", "Run headless sanitization and semantic anatomical part tagging on a character mesh."),
        ("retopo", "Run full part-class hybrid retopology and custom normal transfer into an engine-safe GLB."),
        ("face-polish", "Polish facial custom normals and export layered eye/brow/mouth socket anchors."),
        ("run-all", "Execute full segmentation, hybrid retopology, face polish, UV1 remap, and glTF engine audit."),
    ):
        sp = sub.add_parser(cmd_name, help=cmd_help)
        sp.add_argument("input_mesh", type=Path)
        sp.add_argument("output_glb", type=Path)
        _add_common_engine_flags(sp)
        sp.add_argument("--contract", type=Path, default=None)
        sp.add_argument("--landmarks", type=Path, default=None)
        sp.add_argument("--landmarks-out", type=Path, default=None)
        sp.add_argument("--report-out", type=Path, default=None)
        sp.add_argument("--review-dir", type=Path, help="Publish staged PLY previews to a local Blender viewer")
        sp.add_argument("--landmark-space", choices=("position", "uv0"), default="position")
        sp.add_argument("--skip-rig-validate", action="store_true")

    sp_uv = sub.add_parser("remap-uv1", help="Non-destructively write TEXCOORD_1 via Thin-Plate Spline while keeping POSITION and TEXCOORD_0 byte-identical.")
    sp_uv.add_argument("input_glb", type=Path)
    sp_uv.add_argument("output_glb", type=Path)
    sp_uv.add_argument("--contract", type=Path, default=None)
    sp_uv.add_argument("--landmarks", type=Path, default=None)
    sp_uv.add_argument("--landmark-space", choices=("position", "uv0"), default="position")
    sp_uv.add_argument("--no-flip-v", action="store_true")

    sp_audit = sub.add_parser("audit", help="Audit an existing GLB and optional model/weight list for commercial license and engine compatibility.")
    sp_audit.add_argument("glb_path", type=Path)
    sp_audit.add_argument("--engine", choices=ENGINE_CHOICES, default="godot")
    sp_audit.add_argument("--model", dest="models", action="append", default=[])
    sp_audit.add_argument("--weight", dest="weights", action="append", default=[])
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "plan":
        payload = build_pipeline_plan(
            engine=args.engine,
            profile=args.profile,
            target_tris=args.target_tris,
            use_qremeshify=not args.no_qremeshify,
            allow_web_webp=args.allow_web_webp,
        )
        print(json.dumps(payload, indent=2))
        return 0

    if args.command == "remap-uv1":
        distinct_paths([args.input_glb, args.contract, args.landmarks], [args.output_glb])
        if args.landmark_space == "uv0" and not _valid_uv_landmarks(args.landmarks, args.contract):
            print(json.dumps({"valid": False, "errors": ["UV0 requires matching 2D landmarks"]}))
            return 1
        res = remap_glb_uv1(
            args.input_glb,
            args.output_glb,
            contract_path=args.contract,
            landmarks_json=args.landmarks,
            landmark_space=args.landmark_space,
            flip_v_for_gltf=not args.no_flip_v,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "audit":
        gltf_doc, _ = read_glb(args.glb_path)
        res = audit_character_retopo_config(
            engine=args.engine,
            models=args.models or ["qremeshify-quadwild-bimdf"],
            extensions_used=set(gltf_doc.get("extensionsUsed") or []),
            extensions_required=set(gltf_doc.get("extensionsRequired") or []),
            asset_name=args.glb_path.name,
            weight_paths=args.weights,
        )
        geom_errs = check_nonempty_glb_geometry(gltf_doc) if gltf_doc else []
        if geom_errs:
            res["errors"].extend(geom_errs)
            res["valid"] = False
        for weight in args.weights:
            if Path(weight).suffix.lower() not in (".safetensors", ".gguf", ".onnx") and not any(weight in msg for msg in res["errors"]):
                res["errors"].append(f"Unsupported weight format: {weight}")
                res["valid"] = False
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1

    res = run_blender_worker_job(
        input_mesh=args.input_mesh,
        output_glb=args.output_glb,
        engine=args.engine,
        profile=args.profile,
        target_tris=args.target_tris,
        use_qremeshify=not args.no_qremeshify,
        stage=args.command,
        allow_web_webp=args.allow_web_webp,
        landmarks_out=args.landmarks_out,
        report_out=args.report_out,
        blender_bin=args.blender_bin,
        contract_path=args.contract,
        landmarks_json=args.landmarks,
        landmark_space=args.landmark_space,
        skip_rig_validate=args.skip_rig_validate,
        review_dir=args.review_dir,
    )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
