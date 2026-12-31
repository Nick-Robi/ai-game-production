import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from queue import Empty
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
from time import perf_counter
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUTPUT = ROOT / "artifacts" / "renderer" / "previews"
MIB = 1024 * 1024
PASSES = ("shadowed", "lit", "flat", "depth", "ids", "normals")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def save(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def elapsed(start):
    return round((perf_counter()-start)*1000, 4)


def inspect_path(path, directory=False):
    p = Path(path)
    require(not p.drive or p.is_absolute(), "drive-relative path")
    try:
        parts = (p if p.is_absolute() else ROOT/p).relative_to(ROOT).parts
    except ValueError:
        raise ValueError("use a file in this worktree") from None
    require(parts and parts[0].lower() not in (".git", "tools"), "invalid project path")
    target = ROOT
    for i, part in enumerate(parts):
        require(part not in (".", "..") and ":" not in part and not part.endswith((" ", ".")),
                "invalid path component")
        target /= part
        if directory and not target.exists():
            target.mkdir()
        info = target.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 1024,
                "links or reparse points are not allowed")
        if directory or i+1 != len(parts):
            require(stat.S_ISDIR(info.st_mode), "expected a local directory")
        else:
            require(stat.S_ISREG(info.st_mode), "expected a regular file")
    require(target.resolve(strict=True) == target, "unexpected path alias")
    return target, info


def local(path, max_bytes=256*MIB):
    target, info = inspect_path(path)
    require(info.st_nlink == 1 and 0 < info.st_size <= max_bytes,
            "expected a nonempty unlinked file within the size limit")
    return target


def parse(argv):
    parser = argparse.ArgumentParser(description=(
        "Preview a trusted, self-contained worktree .blend or a captured .glb. Paths are relative to the "
        "repository root. Use a trusted Blender installation on PATH. Autoexec is off, Blender has no sandbox. "
        "Output goes to a new directory under artifacts/renderer/previews."))
    parser.add_argument("source", type=Path)
    parser.add_argument("--engine", choices=("rust", "workbench", "cycles"), default="rust",
                        help="Blender reference engines render only on explicit request")
    parser.add_argument("--scene", default="", help="Blender scene name (default active)")
    parser.add_argument("--frames", nargs="+", type=int, default=[], help="Blender frame numbers (default saved frame)")
    parser.add_argument("--cameras", nargs="+", default=[], help="Blender camera names, or zero-based GLB indices")
    parser.add_argument("--width", type=int, default=960, help="4 to 2048 pixels for Blender, 1 to 2048 for GLB")
    parser.add_argument("--height", type=int, default=540, help="4 to 2048 pixels for Blender, 1 to 2048 for GLB")
    parser.add_argument("--passes", nargs="+", choices=PASSES, help="Rust only, defaults to lit on CPU")
    parser.add_argument("--materials", action="store_true",
                        help="CPU only. Capture Principled materials and UV textures, or replay a material GLB. "
                             "Use flat for albedo, lit for direct lighting and shadowed for cast shadows.")
    parser.add_argument("--antialias", action="store_true",
                        help="Render four samples per pixel on CPU. Color passes only, up to 1024 per side. "
                             "Each sample counts toward the 16 Mi pixel limit.")
    parser.add_argument("--gpu", action="store_true", help="use the optional flat Vulkan/DX12 build")
    parser.add_argument("--baseline", type=Path, help="compare deterministic Rust PNGs with a prior report.json")
    args = parser.parse_args(argv)
    glb = args.source.suffix.lower() == ".glb"
    require(glb or args.source.suffix.lower() == ".blend", "expected .blend or .glb")
    require(not glb or (args.engine == "rust" and not args.scene and not args.frames),
            "GLB replay uses Rust and a single frozen pose")
    require(args.engine == "rust" or not (args.gpu or args.passes or args.baseline), "Rust-only option")
    require(not args.materials or (args.engine == "rust" and not args.gpu), "materials require the Rust CPU renderer")
    if glb:
        require(all(c.isascii() and c.isdecimal() and len(c) <= 4 and str(int(c)) == c for c in args.cameras),
                "GLB cameras are zero-based indices")
    args.passes = args.passes or (["flat"] if args.gpu else ["lit"])
    if args.antialias:
        require(args.engine == "rust" and not args.gpu and set(args.passes) <= set(PASSES[:3]),
                "antialiasing requires Rust CPU color passes")
        require(max(args.width, args.height) <= 1024, "antialiasing allows up to 1024 pixels per side")
    require(not args.gpu or args.passes == ["flat"], "GPU supports flat color only")
    require(all(1 <= dim <= 2048 for dim in (args.width, args.height)), "dimensions must be 1 to 2048")
    require(glb or min(args.width, args.height) >= 4, "Blender requires at least 4 pixels per side")
    require(all(-1048574 <= f <= 1048574 for f in args.frames), "invalid Blender frame")
    require(all(len(c) <= 255 and c.isprintable() for c in args.cameras+[args.scene] if c)
            and all(args.cameras), "invalid scene or camera name")
    for values in (args.cameras, args.frames, args.passes):
        require(len(set(values)) == len(values), "duplicate frame, camera or pass")
    count = max(1, len(args.cameras))*max(1, len(args.frames))*len(args.passes)
    samples = count*args.width*args.height*(4 if args.antialias else 1)
    require(count <= 32 and samples <= 16*MIB, "exceeded 32 images or 16 Mi pixels")
    return args


def launch(exe, scene):
    return [exe, "--background", "--factory-startup", "--disable-autoexec", "--offline-mode",
            "--threads", "4", scene, "--python-exit-code", "1", "--python", HERE/"blend_capture.py"]


def capture(root, source, request):
    from probe import isolated
    env = isolated(root, blender=False)
    exe = shutil.which("blender")
    require(exe, "Blender missing. GLB replay does not require Blender.")
    binary = Path(exe).resolve(strict=True)
    require(binary.name.lower() in ("blender.exe", "blender") and not binary.is_relative_to(ROOT),
            "expected an installed Blender executable")
    save(root/"request.json", request)
    start = perf_counter()
    proc = subprocess.run(launch(binary, source), cwd=root, env=env, timeout=240, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if proc.returncode or (root/"error.json").exists():
        message = "Blender could not capture this scene"
        if (root/"error.json").is_file():
            message = json.loads(local(root/"error.json", max_bytes=8192).read_bytes())["error"]
        raise ValueError(message)
    data = json.loads(local(root/"capture.json", max_bytes=4*MIB).read_bytes())
    data["process_ms"] = elapsed(start)
    validate_capture(data, request)
    return data


def validate_capture(data, request):
    frames = data["frames"]
    require(data["engine"] == request["engine"] and data["blender"] and
            len(frames) == (len(request["frames"]) or 1), "incomplete Blender capture")
    for index, frame in enumerate(frames):
        require(type(frame["frame"]) is int and (not request["frames"] or frame["frame"] == request["frames"][index]),
                "wrong capture frame")
        names = frame["cameras"]
        require(isinstance(names, list) and (names == request["cameras"] if request["cameras"] else len(names) == 1)
                and all(isinstance(name, str) and name for name in names), "wrong capture cameras")
        require(isinstance(frame["warnings"], list) and math.isfinite(frame["capture_ms"])
                and frame["capture_ms"] >= 0, "invalid capture diagnostics")
        require(request["engine"] != "rust" or frame["evaluation"] == "RENDER", "expected render-time geometry")


def png(root, name, width, height, kind):
    path = local(root/name, max_bytes=20*MIB)
    raw = path.read_bytes()
    mode = (16, 4) if kind == "depth" else (8, 6)
    require(raw[:16] == b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" and
            raw[16:29] == struct.pack(">IIBBBBB", width, height, *mode, 0, 0, 0), "unexpected preview format")
    payload = bytearray()
    offset = 8
    while offset+12 <= len(raw):
        length, key = struct.unpack_from(">I4s", raw, offset)
        end = offset+8+length
        require(end+4 <= len(raw) and zlib.crc32(raw[offset+4:end]) == int.from_bytes(raw[end:end+4]), "damaged PNG")
        if key == b"IDAT":
            payload.extend(raw[offset+8:end])
        offset = end+4
        if key == b"IEND":
            break
    stride = width*4+1
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(payload, stride*height+1)
    require(offset == len(raw) and raw[-8:-4] == b"IEND" and decoder.eof and not decoder.unused_data
            and len(pixels) == stride*height and max(pixels[::stride]) <= 4, "incomplete PNG")
    # WHY(spec): PNG filters leave a zero alpha channel entirely zero in every filtered scanline.
    require(any(any(pixels[i+4:i+stride:4]) for i in range(0, len(pixels), stride)), "fully transparent render")
    return {"output": name, "pass": kind, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def rpc(client, op, **params):
    data = client.send("tools/call", {"name": op, "arguments": params})
    result = data["content"][0]["text"]
    if data["isError"]:
        if op == "load" and result == "images and textures unsupported" and not params.get("materials"):
            raise ValueError("Use --materials for embedded PNG textures on CPU.")
        raise ValueError("Rust "+op+" failed. "+result)
    return json.loads(result)


def release(backend):
    require(backend in ("gpu", "cpu"), "unknown build")
    name = "studio-render.exe" if os.name == "nt" else "studio-render"
    binary = HERE/"target"/("wgpu" if backend == "gpu" else "")/"release"/name
    try:
        return inspect_path(binary)[0]
    except FileNotFoundError:
        raise ValueError("build the locked studio-render release first") from None


def render(root, frames, args, snapshot):
    from probe import Client, isolated
    from inventory import MATRIX, contract, read
    backend = "gpu" if args.gpu else "cpu"
    binary = release(backend)
    start = perf_counter()
    client = Client([binary, "--root", root, "--mcp"], root, isolated(root, False))
    try:
        info = client.discover()
        runtime = {"backend": backend, "server": info["server"], "start_mcp_ms": elapsed(start),
                   "protocol": info["protocol"], "sha256": digest(binary)}
        require({k: contract(v) for k, v in info["tools"].items()} == read(MATRIX)["native_signatures"][backend],
                "native schema drift. Rebuild the locked release.")
        for i, frame in enumerate(frames):
            path = local(root/f"f{i}.glb", max_bytes=32*MIB)
            options = {"materials": True} if args.materials else {}
            loaded = rpc(client, "load", path=path.name, **options)
            require(loaded.get("material_mode", False) is args.materials, "unexpected material profile")
            if args.materials and not snapshot:
                require(frame["texture_count"] == loaded["texture_count"], "material capture mismatch")
            frame.update(snapshot=path.name, sha256=digest(path), loaded=loaded)
            if not snapshot:
                auto = frame.get("auto_camera", False)
                require(loaded["auto_camera"] is auto and loaded["cameras"] == len(frame["cameras"]), "camera lost")
                require(not auto or (not args.cameras and frame["cameras"] == ["[Auto]"]), "unexpected camera override")
            calls, tags = [], []
            for j, camera in enumerate(frame["cameras"]):
                for tag in args.passes:
                    options = {"shading": tag} if tag in PASSES[:3] else {"pass": tag}
                    if args.antialias:
                        options["antialias"] = True
                    calls.append({"op": "render", "backend": backend, "camera": int(camera) if snapshot else j,
                                  "output": f"f{i}-c{j}-{tag}.png", "width": args.width, "height": args.height, **options})
                    tags.append(tag)
            start = perf_counter()
            results = rpc(client, "batch", calls=calls)
            frame["batch_ms"] = elapsed(start)
            frame["images"] = []
            for item, call, tag in zip(results, calls, tags, strict=True):
                require(item.get("antialias", False) is args.antialias, "unexpected sampling mode")
                record = png(root, call["output"], args.width, args.height, tag)
                require(all(item[k] == call[k] for k in ("camera", "output", "width", "height", "backend"))
                        and item["bytes"] == record["bytes"] and item["render_ms"] > 0, "render result mismatch")
                frame["images"].append({**item, **record})
        return runtime
    finally:
        client.close()


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate baseline field")
    return result


def baseline(path, settings, snapshot):
    prior = local(path, max_bytes=8*MIB)
    require(prior.parent.parent == OUTPUT and prior.name == "report.json" and prior.parent.name.startswith("run-"),
            "expected a preview baseline report")
    try:
        data = json.loads(prior.read_bytes(), object_pairs_hook=unique)
        require(isinstance(data, dict) and data["schema"] == 1 and data["status"] == "PASS" and
                data["settings"] == settings and not data.get("changed"), "incompatible baseline")
        require(data["directory"] == prior.parent.relative_to(ROOT).as_posix() and
                data["rust"]["backend"] == ("gpu" if settings["gpu"] else "cpu"), "wrong baseline job")
        frames = data["frames"]
        passes = settings["passes"]
        require(len(frames) == (len(settings["frames"]) or 1), "incomplete baseline")
        for i, frame in enumerate(frames):
            require((frame["frame"] is None) == snapshot and
                    len(frame["cameras"]) == (len(settings["cameras"]) or 1), "baseline view mismatch")
            require(len(frame["images"]) == len(frame["cameras"])*len(passes), "missing baseline image")
            for n, image in enumerate(frame["images"]):
                view, kind = divmod(n, len(passes))
                filename = f"f{i}-c{view}-{passes[kind]}.png"
                require(image["output"] == filename and image["pass"] == passes[kind] and
                        digest(local(prior.parent/filename, max_bytes=20*MIB)) == image["sha256"], "stale baseline")
    except (AttributeError, KeyError, OSError, RecursionError, TypeError, ValueError):
        raise ValueError("invalid, stale or incompatible baseline") from None
    return data


def compare(report, earlier):
    require(earlier["status"] == "PASS" and earlier["schema"] == report["schema"]
            and earlier["settings"] == report["settings"], "incompatible baseline")
    changed = []
    for old, new in zip(earlier["frames"], report["frames"], strict=True):
        require((old["frame"], old["cameras"]) == (new["frame"], new["cameras"]), "baseline view mismatch")
        for a, b in zip(old["images"], new["images"], strict=True):
            require(a["output"] == b["output"], "baseline output mismatch")
            if a["sha256"] != b["sha256"]:
                changed.append(b["output"])
    return changed


def preview(args):
    start = perf_counter()
    snapshot = args.source.suffix.lower() == ".glb"
    source = local(args.source, max_bytes=(32 if snapshot else 256)*MIB)
    request = {k: getattr(args, k) for k in ("scene", "engine", "frames", "cameras", "width", "height")}
    if args.materials:
        request["materials"] = True
    settings = {**request, "gpu": args.gpu, "passes": args.passes if args.engine == "rust" else []}
    if args.antialias:
        settings["antialias"] = True
    if args.baseline is not None:
        earlier = baseline(args.baseline, settings, snapshot)
    root = Path(tempfile.mkdtemp(prefix="run-", dir=inspect_path(OUTPUT, directory=True)[0]))
    original = digest(source)
    report = {"schema": 1, "settings": settings, "source_sha256": original, "directory": root.relative_to(ROOT).as_posix()}
    if snapshot:
        with source.open("rb") as src, (root/"f0.glb").open("xb") as dst:
            shutil.copyfileobj(src, dst)
        require(digest(root/"f0.glb") == original, "snapshot changed during copy")
        report["frames"] = [{"frame": None, "cameras": args.cameras or ["0"], "warnings": ["Frozen GLB pose"]}]
    else:
        report.update(capture(root, source, request))
    if args.engine == "rust":
        report["rust"] = render(root, report["frames"], args, snapshot)
    else:
        for i, frame in enumerate(report["frames"]):
            frame["images"] = [png(root, f"f{i}-c{j}.png", args.width, args.height, args.engine)
                               for j in range(len(frame["cameras"]))]
    require(original == digest(source), "source file changed")
    report["elapsed_ms"] = elapsed(start)
    if args.baseline is not None:
        report["changed"] = compare(report, earlier)
    report["status"] = "FAIL" if report.get("changed") else "PASS"
    save(root/"report.json", report)
    return report


def main():
    try:
        report = preview(parse(sys.argv[1:]))
        print(json.dumps({k: v for k, v in report.items() if k != "frames"} | {
            "images": [img["output"] for f in report["frames"] for img in f["images"]],
            "warnings": sorted({msg for f in report["frames"] for msg in f["warnings"]}),
            "snapshots": [f["snapshot"] for f in report["frames"] if "snapshot" in f]}))
        return int(report["status"] != "PASS")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired, Empty, zlib.error) as exc:
        reason = str(exc) if type(exc) is ValueError else "preview failed. Check inputs, local builds and tool availability."
        print(json.dumps({"status": "FAIL", "error": reason}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
