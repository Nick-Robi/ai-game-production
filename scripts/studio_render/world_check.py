import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from time import perf_counter
import zlib

if __package__:
    from .alpine import build
    from .fixture import write_new
    from .world_scene import LIGHTS, RIVER, SIZE
    from . import parity, world_metrics
else:
    from alpine import build
    from fixture import write_new
    from world_scene import LIGHTS, RIVER, SIZE
    import parity
    import world_metrics

HERE = Path(__file__).resolve().parent
VIEWS = list(range(5))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def layout(doc):
    meshes = doc["meshes"]
    nodes = doc["nodes"]
    instances = [n["mesh"] for n in nodes if "mesh" in n]
    counts = [sum(doc["accessors"][p["indices"]]["count"]//3 for p in m["primitives"]) for m in meshes]
    views = [n["matrix"] for n in nodes if "camera" in n]
    require([n["camera"] for n in nodes if "camera" in n] == VIEWS and
            all(c["type"] == "perspective" for c in doc["cameras"]), "missing perspective camera")
    require(views[0][:12] == views[1][:12] and len(set(tuple(v[12:15]) for v in views)) == 5, "camera baseline")
    require(len(instances) >= 300 and len(set(instances)) >= 12, "missing world instances")
    triangles = sum(counts[i] for i in instances)
    require(triangles > 100000, "insufficient geometry")
    return {"triangles": triangles, "objects": len(instances), "unique_meshes": len(set(instances)),
            "materials": len(doc["materials"]), "lights": len(doc["extensions"][LIGHTS]["lights"]),
            "cameras": len(views)}


def textured(world):
    def chunk(key, data):
        return struct.pack(">I", len(data))+key+data+struct.pack(">I", zlib.crc32(key+data))

    doc = world.doc
    header = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    raw = bytes.fromhex("00 3abcc6 178693 00 178693 3abcc6")
    image = (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", header)
             +chunk(b"IDAT", zlib.compress(raw, level=0))+chunk(b"IEND", b""))
    slot = world.paint[RIVER]
    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            if primitive["material"] != slot:
                continue
            fields = primitive["attributes"]
            xyz = doc["accessors"][fields["POSITION"]]
            base = doc["bufferViews"][xyz["bufferView"]]["byteOffset"]
            start = len(world.data)
            for i in range(xyz["count"]):
                x, _, z = struct.unpack_from("<fff", world.data, base+i*12)
                world.data.extend(struct.pack("<ff", x/4, z/4))
            fields["TEXCOORD_0"] = len(doc["accessors"])
            doc["accessors"].append({"bufferView": len(doc["bufferViews"]), "componentType": 5126,
                                     "count": xyz["count"], "type": "VEC2"})
            doc["bufferViews"].append({"buffer": 0, "byteOffset": start, "byteLength": len(world.data)-start,
                                       "target": 34962})
    doc["images"] = [{"mimeType": "image/png", "bufferView": len(doc["bufferViews"])}]
    doc["bufferViews"].append({"buffer": 0, "byteOffset": len(world.data), "byteLength": len(image)})
    world.data.extend(image+bytes(-len(image) % 4))
    doc["textures"] = [{"source": 0}]
    doc["materials"][slot]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
    return world.glb()


def variants(scene, heavy):
    yield "scene", scene.glb()
    intensity = scene.lights[0]["intensity"]
    scene.lights[0]["intensity"] = 0
    yield "relight", scene.glb()
    scene.lights[0]["intensity"] = intensity
    yield "texture", textured(scene)
    yield "heavy", heavy.glb()


def portable_digest(raw):
    length = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20+length], parse_float=lambda x: round(float(x), 6) or 0.)
    payload = bytearray(raw[28+length:])
    for view in doc["bufferViews"]:
        if view.get("target") != 34962:
            continue
        start = view["byteOffset"]
        for offset in range(start, start+view["byteLength"], 4):
            value, = struct.unpack_from("<f", payload, offset)
            struct.pack_into("<i", payload, offset, round(value*1e6))
    h = sha256(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode())
    h.update(payload)
    return h.hexdigest()


def verify_inputs(scene, report):
    controls = report["controls"]
    reference = report["reference"]
    require(controls["scene"]["sha256"] == reference["source_sha256"], "Blender input hash mismatch")
    for name, raw in variants(scene, build(over_limit=True)):
        info = controls[name]
        require(portable_digest(raw) == info["portable_sha256"], f"{name} content mismatch")
        if report["platform"] == sys.platform:
            require(sha256(raw).hexdigest() == info["sha256"], f"{name} byte mismatch")


def fixtures(root):
    scene = build()
    counts = layout(scene.doc)
    require(counts["triangles"] <= 500000, "base scene over geometry budget")
    heavy = build(over_limit=True)
    rejected = layout(heavy.doc)
    require(rejected["triangles"] > 500000, "expected a genuine over-budget fixture")
    for name, raw in variants(scene, heavy):
        write_new(root/(name+".glb"), raw)
    return counts, rejected


def call(client, name, **params):
    return json.loads(client.call(name, **params)["content"][0]["text"])


def rejected(client, name, expected, **params):
    result = client.send("tools/call", {"name": name, "arguments": params})
    require(result["isError"] and result["content"][0]["text"] == expected, "unexpected capability result")
    return expected


def batch(client, root, tag, **options):
    requests = [{"op": "render", "output": f"{tag}{i}.png", "camera": i,
                 "width": SIZE[0], "height": SIZE[1], **options} for i in VIEWS]
    require(not any((root / r["output"]).exists() for r in requests), "stale output")
    start = perf_counter()
    frames = call(client, "batch", calls=requests)
    wall = (perf_counter()-start)*1000
    for frame, req in zip(frames, requests, strict=True):
        image = root / req["output"]
        require(all(frame[k] == req[k] for k in ("width", "height", "output", "camera", "backend")) and
                frame["bytes"] == image.stat().st_size and frame["render_ms"] > 0, "frame mismatch")
    return {"wall_ms": wall, "frames": frames}


def native(root, backend):
    from probe import Client, isolated
    binary = HERE / "target" / ("wgpu" if backend == "gpu" else "") / "release" / (
        "studio-render.exe" if sys.platform == "win32" else "studio-render")
    client = Client([binary, "--root", root, "--mcp"], root, isolated(root, False))
    try:
        handshake = client.discover()
        loaded = call(client, "load", path="scene.glb")
        report = {"binary_sha256": digest(binary), "server": handshake["server"], "protocol": handshake["protocol"],
                  "import_ms": loaded.pop("import_ms"), "batches": {}, "limits": {}}
        require(call(client, "inspect") == loaded, "lost resident scene")
        runs = [(backend, {"shading": "flat"})]
        if backend == "cpu":
            runs.extend([("lit", {"shading": "lit"}), ("depth", {"pass": "depth"}),
                         ("ids", {"pass": "ids"}), ("normals", {"pass": "normals"})])
        for tag, options in runs:
            report["batches"][tag] = batch(client, root, tag, backend=backend, **options)
        for asset, message in (("texture", "images and textures unsupported"),
                               ("heavy", "invalid or excessive geometry")):
            report["limits"][asset] = rejected(client, "load", message, path=asset+".glb")
            require(call(client, "inspect") == loaded, "rejected asset replaced the scene")
        if backend == "gpu":
            report["limits"]["lit"] = rejected(client, "render", "GPU supports only flat color",
                                               output="gpu-lit.png", backend="gpu", shading="lit")
            require(not (root/"gpu-lit.png").exists(), "unsupported GPU output")
        else:
            call(client, "load", path="relight.glb")
            for mode in ("flat", "lit"):
                call(client, "render", width=SIZE[0], height=SIZE[1], camera=0, shading=mode,
                     output=f"relight-{mode}.png")
    finally:
        client.close()
    require(client.proc.returncode == 0, "server exit failed")
    return loaded, report


def save(path, data):
    write_new(path, (json.dumps(data, indent=2, allow_nan=False)+"\n").encode())


def validate_assets(root, counts):
    from probe import isolated
    env = isolated(root, blender=False)
    packer = shutil.which("gltfpack")
    if not packer:
        raise RuntimeError("gltfpack missing from PATH")
    report = {}
    for name in ("scene", "heavy", "texture", "relight"):
        asset = name+".glb"
        command = [sys.executable, "-IB", HERE.parent/"rig_pipeline.py", "validate", asset, "--engine", "custom"]
        check = subprocess.run(command, env=env, cwd=root, capture_output=True, timeout=60, check=True)
        status = json.loads(check.stdout)
        require(status["path"] == asset and status["valid"] and not status["errors"] and not status["warnings"],
                "fixture validation failed")
        save(root/(name+"-qa.json"), status)
        command = [packer, "-i", asset, "-o", name+"-qa.glb", "-kn", "-km", "-ke", "-noq", "-r", name+"-pack.json"]
        subprocess.run(command, env=env, cwd=root, capture_output=True, timeout=90, check=True)
        metrics = json.loads((root/(name+"-pack.json")).read_bytes())
        require(metrics["scene"]["textureCount"] == int(name == "texture") and
                metrics["render"]["triangleCount"] == counts[name]["triangles"], "fixture contents drift")
        report[name] = {"checker": metrics["generator"], "textures": metrics["scene"]["textureCount"],
                        "portable_sha256": portable_digest((root/asset).read_bytes()),
                        "triangles": metrics["render"]["triangleCount"], "sha256": digest(root/asset)}
    return report


def reference(root):
    from probe import isolated
    env = isolated(root.parent)
    args = [env["BLENDER_PATH"], "--background", "--factory-startup", "--disable-autoexec",
            "--python-exit-code", "1", "--python", HERE/"world_reference.py", "--", root]
    with (root.parent/"blender.log").open("xb") as log:
        subprocess.run(args, env=env, cwd=root.parent, stdout=log, stderr=log, timeout=360, check=True)
    return json.loads((root/"reference.json").read_bytes())


def sensitivity(root):
    import numpy as np
    before, mask, _ = world_metrics.color(root/"lit0.png")
    after, other_mask, _ = world_metrics.color(root/"relight-lit.png")
    require(np.array_equal(mask, other_mask) and digest(root/"cpu0.png") == digest(root/"relight-flat.png"),
            "light change altered geometry or flat frame")
    delta = before[mask, :3].astype(np.int16)-after[mask, :3]
    changed = float(np.mean(np.max(delta, axis=1) > 8))
    require(changed > .2 and delta.min() >= 0, "directional light had no reliable effect")
    return {"flat_unchanged": True, "fraction_darker_by_over_8": changed,
            "mean_visible_drop": float(delta.mean())}


def hidden_mesh(root, gpu):
    from fixture import generate
    from probe import isolated
    folder = root.parent/"visibility"
    scene = generate(folder)
    scene["scenes"][0]["nodes"].append(len(scene["nodes"]))
    scene["nodes"].append({"translation": [0, 0, 40], "mesh": 0})
    save(folder/"behind.gltf", scene)
    binary = HERE / "target" / ("wgpu" if gpu else "") / "release" / (
        "studio-render.exe" if sys.platform == "win32" else "studio-render")
    profiles = ["cpu", "gpu"] if gpu else ["cpu"]
    requests = []
    for i, asset in enumerate(("scene.gltf", "behind.gltf")):
        requests.append({"op": "load", "path": asset})
        requests.extend({"op": "render", "backend": k, "width": 1024, "height": 1024, "output": f"{k}{i}.png"}
                        for k in profiles)
    result = subprocess.run([binary, "--root", folder], cwd=folder, env=isolated(folder, False),
                            input="".join(json.dumps(r)+"\n" for r in requests), capture_output=True,
                            text=True, timeout=90, check=True)
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    require(len(rows) == len(requests) and all(row["ok"] for row in rows), "behind-camera render failed")
    extra = rows[1+len(profiles)]["result"]["triangles"]-rows[0]["result"]["triangles"]
    require(extra == 108, "missing hidden triangles")
    proof = {"extra_triangles": extra, "side": 1024}
    for k in profiles:
        pair = [parity.read(folder/f"{k}{i}.png", 1024)[2] for i in (0, 1)]
        require(pair[0] == pair[1], "invisible mesh changed the image")
        proof[k] = pair
    return proof


def collect(root, use_gpu):
    scene, heavy = fixtures(root)
    assets = validate_assets(root, {"scene": scene, "relight": scene, "texture": scene, "heavy": heavy})
    visibility = hidden_mesh(root, use_gpu)
    print("Visibility and GLB controls passed", flush=True)
    ref = reference(root)
    print("Blender reference captured", flush=True)
    models = {}
    for backend in (["cpu", "gpu"] if use_gpu else ["cpu"]):
        loaded, models[backend] = native(root, backend)
        require(all(value == loaded[key] for key, value in scene.items() if key != "unique_meshes"),
                "imported counts mismatch")
        save(root/(backend+"-loaded.json"), loaded)
        print(backend, loaded["triangles"], "triangles", loaded["objects"], "objects", flush=True)
    checks = world_metrics.verify(root, loaded, use_gpu)
    ref_info = {k: ref[k] for k in ("blender", "cycles", "workbench")}
    ref_info["source_sha256"] = ref["sha256"]["scene.glb"]
    if use_gpu:
        require(all(ref["workbench"]["adapter"] in f["adapter"] for f in models["gpu"]["batches"]["gpu"]["frames"]),
                "hardware mismatch")
    for name, asset in assets.items():
        require(digest(root/(name+".glb")) == asset["sha256"], "source changed")
    return {"schema": 1, "platform": sys.platform, "size": SIZE, "scene": scene, "controls": assets, "visibility": visibility,
            "reference": ref_info, "checks": checks, "light_change": sensitivity(root), "models": models,
            "images": {path.name: digest(path) for path in sorted(root.glob("*.png"))}}


def summary(report):
    data = {k: value for k, value in report.items() if k not in ("images", "models")}
    data["method"] = [
        "Alpine crossing. Original indexed GLB, no textures, five perspective cameras, two suns and two point lights.",
        "Flat frames from the selected backends are compared to Blender Workbench. Camera and lighting checks use rays through Blender geometry.",
        "The Cycles image uses the same scene and is a quality reference only. No lighting parity or speedup claim.",
        "Timings describe a single diagnostic run. No warmup or statistical comparison. QA copies never enter the renders."
    ]
    cargo = "cargo build --locked --release --manifest-path scripts/studio_render/Cargo.toml"
    run = ("uv run --offline --no-project --with numpy==2.5.5 --with pillow==13.0.0 "
           "python -B scripts/studio_render/world_check.py")
    data["commands"] = [cargo]
    if "gpu" in report["models"]:
        data["commands"].append(cargo+" --features gpu --target-dir scripts/studio_render/target/wgpu")
        run += " --gpu"
    data["commands"].append(run)
    data["outputs"] = len(report["images"])
    data["models"] = {}
    for name, model in report["models"].items():
        rows = {tag: {"wall_ms": batch["wall_ms"], "render_ms": [f["render_ms"] for f in batch["frames"]]}
                for tag, batch in model["batches"].items()}
        data["models"][name] = {**model, "batches": rows, "adapter": model["batches"][name]["frames"][0]["adapter"]}
    return data


def main():
    from probe import EVIDENCE
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu", action="store_true")
    args = parser.parse_args()
    parent = EVIDENCE/"world"
    parent.mkdir(exist_ok=True, parents=True)
    run = Path(tempfile.mkdtemp(prefix="run-", dir=parent))
    print(run.name, flush=True)
    root = run/"world"
    root.mkdir()
    report = collect(root, args.gpu)
    save(run/"report.json", report)
    save(run/"summary.json", summary(report))
    print("Checks passed", report["checks"]["parallax"], "Cycles difference", report["checks"]["cycles"])


if __name__ == "__main__":
    main()
