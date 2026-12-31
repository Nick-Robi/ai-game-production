from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import importlib
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import sys
from typing import Any
import zlib

APPROVED_REPO_ID = "wgsxm/PartCrafter"
PINNED_COMMIT = "3d773bf02fad51c7ab31a5615573fec93b287b30"
PINNED_WEIGHTS_REVISION = "69a0ffc1dad5e48e7e5ed91c0609f2b1276eb31f"
ALLOWED_DOWNLOAD_PATTERNS = ("*.json", "*.safetensors")
IGNORED_DOWNLOAD_PATTERNS = ("*.pt", "*.pth", "*.ckpt", "*.bin", "*.pkl", "*.pickle", "*RMBG*", "*rmbg*")
ALLOWED_WEIGHT_EXTS = frozenset({".json", ".safetensors"})
REQUIRED_WEIGHT_FILES = (
    "image_encoder_dinov2/model.safetensors",
    "transformer/diffusion_pytorch_model.safetensors",
    "vae/diffusion_pytorch_model.safetensors",
)
FORBIDDEN_FLAGS = frozenset({
    "--rmbg", "--part_suggest", "--part-suggest", "--style_transfer", "--style-transfer",
    "--part_provider", "--part-provider", "--part_model", "--part-model",
    "--style_provider", "--style-provider", "--style_model", "--style-model",
})
FORBIDDEN_MODULE_TOKENS = ("briarmbg", "inference_partcrafter", "vlm_utils", "style_transfer_utils")
MAX_NUM_PARTS = 16
PNG_SIG = b"\x89PNG\r\n\x1a\n"
SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_forbidden_cli_args(argv: list[str]) -> list[str]:
    return [
        f"Blocked flag '{tok}': never invoke BRIA RMBG (--rmbg) or external Gemini VLM/edit flags (--part_suggest/--style_transfer); pre-matte with MIT BiRefNet and pass explicit --num-parts."
        for tok in argv
        if tok.split("=", 1)[0].strip().lower() in FORBIDDEN_FLAGS
    ]


def validate_repo_id(repo_id: str) -> list[str]:
    if repo_id.strip() == APPROVED_REPO_ID:
        return []
    return [f"Blocked repo_id '{repo_id}': only '{APPROVED_REPO_ID}' (.safetensors) is permitted; PartCrafter-Scene (3D-FRONT) and briaai/RMBG-1.4 are blocked."]


def validate_revision(revision: str | None) -> list[str]:
    if revision is None or SHA40_RE.fullmatch(revision.strip()):
        return []
    return [f"Invalid --revision '{revision}': must be a 40-character hexadecimal commit SHA (branch/PR refs like refs/pr/N are blocked)."]


def is_inside_game_tree(path: Path, project_root: Path | None = None) -> bool:
    resolved = path.resolve()
    parts = resolved.parts[1:]
    if project_root is not None and resolved.is_relative_to(project_root.resolve()):
        parts = resolved.relative_to(project_root.resolve()).parts
    return any(p.strip().rstrip(". ").lower() == "game" for p in parts)


def verify_repo_commit(partcrafter_repo: Path, *, allow_unpinned_repo: bool = False) -> str:
    if (partcrafter_repo / ".git").exists():
        proc = subprocess.run(
            ["git", "-C", str(partcrafter_repo), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10,
        )
        if proc.returncode == 0:
            actual = proc.stdout.strip().lower()
            if actual == PINNED_COMMIT:
                return actual
            if allow_unpinned_repo:
                return f"unpinned:{actual}"
            raise ValueError(f"PartCrafter repo HEAD {actual} does not match pinned commit {PINNED_COMMIT}")
    if allow_unpinned_repo:
        return "unpinned:non_git_directory"
    raise ValueError(f"Cannot verify pinned commit {PINNED_COMMIT} in non-git directory {partcrafter_repo.as_posix()}; checkout pinned commit or pass --allow-unpinned-repo")


def inspect_png_alpha(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"valid": False, "errors": [f"Input image not found: {path.as_posix()}"]}
    raw = path.read_bytes()
    if len(raw) < 33 or raw[:8] != PNG_SIG:
        return {"valid": False, "errors": [f"{path.name}: expected PNG image (pre-matted RGBA from MIT BiRefNet)"]}
    offset = 8
    width = height = color_type = 0
    has_trns = has_idat = has_iend = False
    chunk_idx = 0
    errors: list[str] = []
    while offset + 8 <= len(raw):
        chunk_len, chunk_type = struct.unpack_from(">I4s", raw, offset)
        offset += 8
        if offset + chunk_len + 4 > len(raw):
            return {"valid": False, "errors": [f"{path.name}: truncated PNG chunk {chunk_type!r}"]}
        payload = raw[offset : offset + chunk_len]
        expected_crc = struct.unpack_from(">I", raw, offset + chunk_len)[0]
        offset += chunk_len + 4
        if (zlib.crc32(chunk_type + payload) & 0xFFFFFFFF) != expected_crc:
            errors.append(f"{path.name}: PNG CRC mismatch in chunk {chunk_type.decode('latin1', errors='replace')}")
            break
        if chunk_idx == 0 and chunk_type != b"IHDR":
            errors.append(f"{path.name}: first PNG chunk must be IHDR")
            break
        chunk_idx += 1
        if chunk_type == b"IHDR" and len(payload) >= 13:
            width, height, _bit_depth, color_type = struct.unpack_from(">IIBB", payload, 0)
        elif chunk_type == b"tRNS":
            has_trns = True
        elif chunk_type == b"IDAT":
            has_idat = True
        elif chunk_type == b"IEND":
            has_iend = True
            break
    if not has_idat:
        errors.append(f"{path.name}: PNG missing IDAT image data chunk")
    if not has_iend:
        errors.append(f"{path.name}: PNG missing IEND terminator chunk")
    if width < 64 or height < 64:
        errors.append(f"{path.name}: image dimensions {width}x{height} below 64x64 minimum")
    has_alpha = color_type in (4, 6) or has_trns
    return {
        "valid": not errors, "width": width, "height": height,
        "color_type": color_type, "has_alpha": has_alpha, "errors": errors,
    }


def scan_weights_dir(weights_dir: Path, *, require_weights: bool = False) -> list[str]:
    errors: list[str] = []
    if not weights_dir.exists():
        if require_weights:
            errors.append(f"Weights directory not found: {weights_dir.as_posix()}")
        return errors
    if not weights_dir.is_dir():
        return [f"Weights path is not a directory: {weights_dir.as_posix()}"]
    for item in sorted(weights_dir.rglob("*")):
        rel = item.relative_to(weights_dir).as_posix()
        rel_low = rel.lower()
        if any(tok in rel_low for tok in ("rmbg", "briarmbg", "inference_partcrafter")):
            errors.append(f"Blocked non-commercial BRIA RMBG / stock script artifact in weights dir: {rel}")
        if item.is_file() and not rel_low.startswith(".cache/huggingface/"):
            if item.suffix.lower() not in ALLOWED_WEIGHT_EXTS:
                errors.append(f"Zero-pickle allowlist violation in weights dir: {rel} (only .json and .safetensors allowed)")
    if require_weights:
        for req in REQUIRED_WEIGHT_FILES:
            if not (weights_dir / req).is_file():
                errors.append(f"Missing required safetensors weight file: {req}")
    return errors


def assert_no_forbidden_modules() -> None:
    loaded = [n for n in list(sys.modules) if any(t in n.lower() for t in FORBIDDEN_MODULE_TOKENS)]
    if loaded:
        raise RuntimeError(f"Blocked PartCrafter subcomponent module(s) loaded in memory: {sorted(loaded)}")


def preflight_check(
    *, input_image: Path, num_parts: int, weights_dir: Path, output_dir: Path | None = None,
    project_root: Path | None = None, repo_id: str = APPROVED_REPO_ID,
    require_weights: bool = False, allow_opaque_rgb: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    errors.extend(validate_repo_id(repo_id))
    if not isinstance(num_parts, int) or isinstance(num_parts, bool) or not (1 <= num_parts <= MAX_NUM_PARTS):
        errors.append(f"Explicit --num-parts must be an integer in [1, {MAX_NUM_PARTS}] (got {num_parts!r})")
    img_info = inspect_png_alpha(input_image)
    errors.extend(img_info.get("errors", []))
    if img_info.get("valid") and not img_info.get("has_alpha") and not allow_opaque_rgb:
        errors.append(
            f"{input_image.name}: missing PNG alpha channel; pre-matte with MIT BiRefNet first (or pass --allow-opaque-rgb only for pre-matted white-bg studio renders; never use BRIA RMBG)"
        )
    errors.extend(scan_weights_dir(weights_dir, require_weights=require_weights))
    if is_inside_game_tree(weights_dir, project_root=project_root):
        errors.append(f"Weights directory must stay strictly outside game/: {weights_dir.as_posix()}")
    if output_dir is not None and is_inside_game_tree(output_dir, project_root=project_root):
        errors.append(
            f"Raw PartCrafter output directory must stay strictly outside game/ until Blender retopo/UV/PBR bake completes: {output_dir.as_posix()}"
        )
    return {
        "valid": not errors, "repo_id": repo_id, "pinned_commit": PINNED_COMMIT,
        "num_parts": num_parts, "input_image": input_image.as_posix(),
        "image_info": img_info, "weights_dir": weights_dir.as_posix(), "errors": errors,
    }


def download_weights(
    weights_dir: Path, *, repo_id: str = APPROVED_REPO_ID,
    revision: str = PINNED_WEIGHTS_REVISION, project_root: Path | None = None,
) -> dict[str, Any]:
    errors = validate_repo_id(repo_id) + validate_revision(revision)
    if errors:
        raise ValueError("; ".join(errors))
    if is_inside_game_tree(weights_dir, project_root=project_root):
        raise ValueError(f"Weights directory must stay strictly outside game/: {weights_dir.as_posix()}")
    weights_dir.mkdir(parents=True, exist_ok=True)
    hf_hub = importlib.import_module("huggingface_hub")
    kwargs: dict[str, Any] = {
        "repo_id": APPROVED_REPO_ID, "revision": revision.strip(), "local_dir": str(weights_dir),
        "allow_patterns": list(ALLOWED_DOWNLOAD_PATTERNS), "ignore_patterns": list(IGNORED_DOWNLOAD_PATTERNS),
    }
    hf_hub.snapshot_download(**kwargs)
    scan_errors = scan_weights_dir(weights_dir, require_weights=True)
    if scan_errors:
        raise RuntimeError("; ".join(scan_errors))
    return {
        "valid": True, "repo_id": APPROVED_REPO_ID, "revision": revision.strip(),
        "weights_dir": weights_dir.as_posix(),
        "allow_patterns": list(ALLOWED_DOWNLOAD_PATTERNS), "ignore_patterns": list(IGNORED_DOWNLOAD_PATTERNS),
        "weight_sha256s": {rel: sha256_file(weights_dir / rel) for rel in REQUIRED_WEIGHT_FILES},
    }


def _prepare_rgb_image(image_path: Path) -> Any:
    pil_image = importlib.import_module("PIL.Image")
    img = pil_image.open(image_path)
    if img.mode in ("RGBA", "LA") or "transparency" in img.info:
        rgba = img.convert("RGBA")
        bg = pil_image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return pil_image.alpha_composite(bg, rgba).convert("RGB")
    return img.convert("RGB")


def run_partcrafter(
    *, partcrafter_repo: Path, weights_dir: Path, input_image: Path, output_dir: Path, num_parts: int,
    seed: int = 0, num_tokens: int = 1024, num_inference_steps: int = 50, guidance_scale: float = 7.0,
    max_num_expanded_coords: int = 1000000000, use_flash_decoder: bool = False,
    device: str = "cuda", dtype_name: str = "float16", allow_opaque_rgb: bool = False,
    allow_unpinned_repo: bool = False, weights_revision: str | None = None, project_root: Path | None = None,
) -> dict[str, Any]:
    pre = preflight_check(
        input_image=input_image, num_parts=num_parts, weights_dir=weights_dir, output_dir=output_dir,
        project_root=project_root, require_weights=True, allow_opaque_rgb=allow_opaque_rgb,
    )
    rev_errors = validate_revision(weights_revision)
    if not pre["valid"] or rev_errors:
        raise ValueError("; ".join(pre["errors"] + rev_errors))
    if is_inside_game_tree(partcrafter_repo, project_root=project_root):
        raise ValueError(f"PartCrafter repo must stay strictly outside game/: {partcrafter_repo.as_posix()}")
    pipe_file = partcrafter_repo / "src/pipelines/pipeline_partcrafter.py"
    if not pipe_file.is_file():
        raise FileNotFoundError(f"Missing PartCrafterPipeline implementation: {pipe_file.as_posix()}")
    verified_commit = verify_repo_commit(partcrafter_repo, allow_unpinned_repo=allow_unpinned_repo)

    assert_no_forbidden_modules()
    repo_str = str(partcrafter_repo.resolve())
    added_path = repo_str not in sys.path
    if added_path:
        sys.path.insert(0, repo_str)
    try:
        torch = importlib.import_module("torch")
        importlib.import_module("trimesh")
        pipe_mod = importlib.import_module("src.pipelines.pipeline_partcrafter")
        data_utils = importlib.import_module("src.utils.data_utils")
        assert_no_forbidden_modules()

        torch_dtype = getattr(torch, dtype_name)
        pipe = pipe_mod.PartCrafterPipeline.from_pretrained(str(weights_dir), use_safetensors=True).to(device, torch_dtype)
        assert_no_forbidden_modules()
        torch.manual_seed(seed)
        img_rgb = _prepare_rgb_image(input_image)
        gen = torch.Generator(device=getattr(pipe, "device", device)).manual_seed(seed)
        with torch.no_grad():
            outputs = list(
                pipe(
                    image=[img_rgb] * num_parts, attention_kwargs={"num_parts": num_parts},
                    num_tokens=num_tokens, generator=gen, num_inference_steps=num_inference_steps,
                    guidance_scale=guidance_scale, max_num_expanded_coords=max_num_expanded_coords,
                    use_flash_decoder=use_flash_decoder,
                ).meshes
            )
        assert_no_forbidden_modules()

        if len(outputs) != num_parts:
            raise ValueError(f"Expected {num_parts} mesh parts, received {len(outputs)}")
        for idx, mesh in enumerate(outputs):
            if not callable(getattr(mesh, "export", None)):
                raise ValueError(f"Missing mesh for part {idx}")
            if hasattr(mesh, "faces") or hasattr(mesh, "vertices") or hasattr(mesh, "area"):
                area = getattr(mesh, "area", None)
                if area is None or not math.isfinite(area) or area <= 0:
                    raise ValueError(f"Empty or degenerate mesh for part {idx}")

        output_dir.mkdir(parents=True, exist_ok=True)
        part_entries: list[dict[str, Any]] = []
        for idx, mesh in enumerate(outputs):
            part_name = f"part_{idx:02d}.glb"
            mesh.export(str(output_dir / part_name))
            part_entries.append({"index": idx, "file": part_name})

        composite_name = "object.glb"
        merged_mesh = data_utils.get_colored_mesh_composition(outputs)
        merged_mesh.export(str(output_dir / composite_name))

        receipt = {
            "schema_version": "1.0.0", "generator_model": "partcrafter", "repo_id": APPROVED_REPO_ID,
            "expected_pinned_commit": PINNED_COMMIT, "verified_repo_commit": verified_commit,
            "weights_revision": weights_revision.strip() if weights_revision else "unverified_local_weights",
            "weight_sha256s": {rel: sha256_file(weights_dir / rel) for rel in REQUIRED_WEIGHT_FILES},
            "rmbg_used": False, "bria_rmbg_imported": False, "part_suggest_used": False, "style_transfer_used": False,
            "matting_source": "caller_prematted_rgba" if not allow_opaque_rgb else "caller_opaque_rgb_override",
            "num_parts": num_parts, "seed": seed, "input_image": input_image.as_posix(),
            "input_sha256": sha256_file(input_image), "weights_dir": weights_dir.as_posix(),
            "parts": part_entries, "composite_file": composite_name,
            "next_required_stage": "blender_retopo_uv_pbr_bake_before_game",
            "generated_at_utc": datetime.now(UTC).isoformat(),
        }
        (output_dir / "partcrafter_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        return receipt
    finally:
        if added_path and repo_str in sys.path:
            sys.path.remove(repo_str)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="partcrafter_clean_wrapper.py",
        description="Clean MIT PartCrafterPipeline wrapper enforcing safetensors-only weights, MIT BiRefNet pre-matting, explicit --num-parts, and zero BRIA RMBG / external Gemini API calls.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p_pre = sub.add_parser("preflight", help="Validate PNG alpha, explicit --num-parts, safetensors-only weights dir, and outside-game staging paths.")
    for opt, kw in (
        ("--input-image", {"type": Path, "required": True}), ("--num-parts", {"type": int, "required": True}),
        ("--weights-dir", {"type": Path, "required": True}), ("--output-dir", {"type": Path, "default": None}),
        ("--project-root", {"type": Path, "default": None}), ("--repo-id", {"type": str, "default": APPROVED_REPO_ID}),
        ("--require-weights", {"action": "store_true"}), ("--allow-opaque-rgb", {"action": "store_true"}),
    ):
        p_pre.add_argument(opt, **kw)
    p_dl = sub.add_parser("download-weights", help="Download safetensors-only wgsxm/PartCrafter weights without pulling non-commercial briaai/RMBG-1.4 or pickle files.")
    for opt, kw in (
        ("--weights-dir", {"type": Path, "required": True}), ("--repo-id", {"type": str, "default": APPROVED_REPO_ID}),
        ("--revision", {"type": str, "default": PINNED_WEIGHTS_REVISION}), ("--project-root", {"type": Path, "default": None}),
    ):
        p_dl.add_argument(opt, **kw)
    p_gen = sub.add_parser("generate", help="Run PartCrafterPipeline directly on a pre-matted PNG and export multi-part GLB + provenance receipt outside game/.")
    for opt, kw in (
        ("--partcrafter-repo", {"type": Path, "required": True}), ("--weights-dir", {"type": Path, "required": True}),
        ("--input-image", {"type": Path, "required": True}), ("--output-dir", {"type": Path, "required": True}),
        ("--num-parts", {"type": int, "required": True}), ("--seed", {"type": int, "default": 0}),
        ("--num-tokens", {"type": int, "default": 1024}), ("--num-inference-steps", {"type": int, "default": 50}),
        ("--guidance-scale", {"type": float, "default": 7.0}), ("--max-num-expanded-coords", {"type": int, "default": 1000000000}),
        ("--use-flash-decoder", {"action": "store_true"}), ("--device", {"type": str, "default": "cuda"}),
        ("--dtype", {"type": str, "default": "float16", "choices": ("float16", "bfloat16", "float32")}),
        ("--allow-opaque-rgb", {"action": "store_true"}), ("--allow-unpinned-repo", {"action": "store_true"}),
        ("--weights-revision", {"type": str, "default": None}), ("--project-root", {"type": Path, "default": None}),
    ):
        p_gen.add_argument(opt, **kw)
    return parser


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    flag_errors = check_forbidden_cli_args(raw_argv)
    if flag_errors:
        print(json.dumps({"valid": False, "errors": flag_errors}, indent=2))
        return 2
    args = build_parser().parse_args(raw_argv)
    kw = {k: v for k, v in vars(args).items() if k != "command"}
    try:
        if args.command == "preflight":
            res = preflight_check(**kw)
            print(json.dumps(res, indent=2))
            return 0 if res["valid"] else 1
        if args.command == "download-weights":
            res = download_weights(**kw)
        else:
            kw["dtype_name"] = kw.pop("dtype")
            res = run_partcrafter(**kw)
        print(json.dumps(res, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)]}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
