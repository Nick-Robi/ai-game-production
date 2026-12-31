import argparse
from binascii import crc32
from collections import Counter, defaultdict
import hashlib
from io import BytesIO
from itertools import product
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

if __package__:
    from . import parity
    from .motion_fixture import FPS, SIZE
else:
    import parity
    from motion_fixture import FPS, SIZE

HERE = Path(__file__).resolve().parent
FRAMES = {"picker": list(range(0, 25, 3)), "drop": list(range(0, 37, 4)), "midway": list(range(24))}
TOLERANCE = 1e-4


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_timeline(kind, ref):
    samples = ref["samples"]
    require([s["frame"] for s in samples] == FRAMES[kind], "incomplete reference timeline")
    offset = .5 if kind == "midway" else 0
    require(ref["fps"] == FPS and all(s["time"] == (s["frame"]+offset)/FPS for s in samples), "invalid sample times")
    if kind == "drop":
        solver = ref["solver"]
        require(solver["max_bake_error_m"] <= 1e-5 and len(solver["heights"]) == 3, "invalid physics bake")
        for track in solver["heights"].values():
            require(len(track) == 37 and all(map(math.isfinite, track)), "incomplete physics track")
            hit = next((i for i, z in enumerate(track) if z < .55), None)
            require(hit and track[0] - track[hit] >= .8 and max(track[hit:]) >= .60, "no contact and rebound")


def topology(points):
    triangles = Counter()
    for i in range(0, len(points), 3):
        a, b, c = points[i:i+3]
        triangles[min((a, b, c), (b, c, a), (c, a, b))] += 1
    return triangles


def check_mesh(expected, actual):
    require(len(expected) == len(actual) > 0 and len(expected) % 3 == 0, "incomplete mesh")
    reference = list(map(tuple, expected))
    grid = defaultdict(list)
    def cell(p):
        require(len(p) == 3 and all(map(math.isfinite, p)), "invalid corner")
        return tuple(math.floor(x/TOLERANCE) for x in p)
    for p in set(reference):
        grid[cell(p)].append(p)
    closest = {}
    worst = 0.
    for q in set(map(tuple, actual)):
        x, y, z = cell(q)
        neighbors = (p for i, j, k in product((-1, 0, 1), repeat=3)
                     for p in grid.get((x+i, y+j, z+k), ()))
        error, closest[q] = min(((math.dist(q, p), p) for p in neighbors), default=(math.inf, None))
        require(error <= TOLERANCE, f"world corner mismatch {q}")
        worst = max(worst, error)
    require(topology(reference) == topology([closest[tuple(p)] for p in actual]), "mesh connectivity or winding")
    return worst


def validate_rig(kind, root):
    from probe import isolated
    qa = [sys.executable, "-IB", HERE.parent / "rig_pipeline.py", "validate", "scene.glb", "--engine", "custom"]
    if kind in ("picker", "midway"):
        qa.append("--require-skin")
    result = subprocess.run(qa, capture_output=True, cwd=root, env=isolated(root, blender=False), timeout=60)
    result.check_returncode()
    status = json.loads(result.stdout)
    require(status["path"] == "scene.glb" and status["valid"] and not status["warnings"] and not status["errors"],
            "rig validation failed")
    with (root / "qa.json").open("xb") as output:
        output.write(result.stdout)


def fixture(kind, root):
    from probe import isolated
    env = isolated(root.parent)
    command = [env["BLENDER_PATH"], "--background", "--factory-startup", "--disable-autoexec",
               "--python-exit-code", "1", "--python", HERE / "motion_fixture.py", "--", kind, root]
    with (root.parent / (kind + ".log")).open("xb") as log:
        subprocess.run(command, check=True, timeout=120, env=env, cwd=root.parent, stdout=log, stderr=log)
    validate_rig(kind, root)
    ref = json.loads((root / "reference.json").read_text(encoding="utf8"))
    validate_timeline(kind, ref)
    raw = (root / "scene.glb").read_bytes()
    gltf = json.loads(raw[20:20+struct.unpack_from("<I", raw, 12)[0]])
    nodes = {n["name"]: i for i, n in enumerate(gltf["nodes"]) if "mesh" in n}
    require(all(nodes.keys() == s["corners"].keys() for s in ref["samples"]), "mesh name mismatch")
    return ref, nodes


def call(client, action, **params):
    return json.loads(client.call(action, **params)["content"][0]["text"])


def verify_pose(response, time):
    require(response["animation"] == 0 and response["time"] == time and
            math.isfinite(response["sample_ms"]) and response["sample_ms"] >= 0, "incorrect sample metadata")


def inspect(client, sample, nodes):
    points, errors = [], []
    for name, index in nodes.items():
        data = call(client, "inspect", mesh_node=index, animation=0, time=sample["time"])
        verify_pose(data, sample["time"])
        mesh = data["mesh"]
        expected = sample["corners"][name]
        require(not mesh["truncated"] and mesh["triangles"] * 3 == len(expected)
                and mesh["node"] == index, "missing mesh corners")
        errors.append(check_mesh(expected, mesh["positions"]))
        points.extend(expected)
    bounds = [[f(axis) for axis in zip(*points)] for f in (min, max)]
    error = parity.geometry(data, {"triangles": len(points)//3, "bounds": bounds,
                                   "objects": len(nodes), "lights": 1, "cameras": 1})
    return {"max_corner_m": max(errors), "max_bounds_m": error, "corners": len(points)}


def depth_stream(raw):
    require(raw[12:16] == b"IHDR" and raw[24:29] == bytes([16, 4, 0, 0, 0]), "expected 16-bit GA")
    require(crc32(raw[12:29]) == int.from_bytes(raw[29:33]), "bad depth header")
    # WHY(invariant): `depth_codes` needs both bytes of each sample. RGBA8 preserves the GA16 PNG filter stride.
    header = raw[12:24] + bytes([8, 6, 0, 0, 0])
    return BytesIO(raw[:12] + header + struct.pack(">I", crc32(header)) + raw[33:])


def depth_codes(high, low):
    return high*256 + low


def extras(client, root, backend, nodes, frame, sample):
    import numpy as np
    from PIL import Image
    pose = {"animation": 0, "time": sample["time"]}
    frames = call(client, "turntable", output=backend+"orbit.png", backend=backend, frames=4, **pose)
    hashes = []
    for result in frames:
        verify_pose(result, sample["time"])
        hashes.append(parity.read(root / result["output"], SIZE)[2])
    require(len(hashes) == 4 and hashes[0] == frame[2], "turntable first frame mismatch")
    parity.unique(hashes)
    if backend != "cpu":
        return
    for kind in ("depth", "normals", "ids"):
        path = root / (kind+".png")
        result = call(client, "render", output=path.name, **{"pass": kind}, **pose)
        verify_pose(result, sample["time"])
        with Image.open(depth_stream(path.read_bytes()) if kind == "depth" else path) as raw:
            data = np.asarray(raw.convert("RGBA"))
        mask = frame[1]
        require(np.array_equal(data[:, :, 3], mask*255), "incorrect pass silhouette")
        colors = data[mask, :3].astype(np.int32)
        if kind == "ids":
            ids = colors @ [1, 256, 65536]
            require(set(ids) == {n+1 for n in nodes.values()}, "node ID mismatch")
        elif kind == "normals":
            length = np.linalg.norm(colors*(2/255)-1, axis=1)
            require(np.all(np.abs(length-1) < .008), "invalid encoded normals")
        else:
            require(np.array_equal(data[:, :, 2], data[:, :, 3]) and
                    np.ptp(depth_codes(colors[:, 0], colors[:, 1])) > 0, "invalid depth")


def check_rejection(client, root, rest):
    calls = [{"op": "render", "animation": i, "time": .5, "output": f"invalid{i}.png"} for i in (0, 999)]
    result = client.send("tools/call", {"name": "batch", "arguments": {"calls": calls}})
    require(result["isError"] and not any((root / item["output"]).exists() for item in calls), "partial invalid batch")
    require(call(client, "inspect") == rest, "rest changed after sampling")


def check_cli(binary, root, first_node, sample, expected):
    from probe import isolated
    requests = [{"op": "load", "path": "scene.glb"}, {"op": "inspect", "mesh_node": first_node,
                 "animation": 0, "time": sample["time"]}, {"op": "inspect", "animation": 0},
                {"op": "inspect", "animation": 0, "time": -1}, {"op": "inspect"}]
    lines = "".join(json.dumps(r)+"\n" for r in requests)
    result = subprocess.run([binary, "--root", root], input=lines, cwd=root, env=isolated(root, blender=False),
                            capture_output=True, text=True, check=True, timeout=45)
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    require([row["ok"] for row in rows] == [True, True, False, False, True], "CLI contract")
    verify_pose(rows[1]["result"], sample["time"])
    check_mesh(expected, rows[1]["result"]["mesh"]["positions"])
    require(rows[4]["result"]["bounds"] == rows[0]["result"]["bounds"], "CLI lost rest bounds")


def render_suite(client, root, backend, kind, ref, nodes):
    from inventory import contract, MATRIX, NATIVE, read
    info = client.discover()
    require(set(info["tools"]) == NATIVE and info["server"]["version"] == "0.2.0", "wrong release build")
    signatures = {name: contract(schema) for name, schema in sorted(info["tools"].items())}
    require(signatures == read(MATRIX)["native_signatures"][backend], "native stdio schema drift")
    loaded = call(client, "load", path="scene.glb")
    rest = call(client, "inspect")
    require(rest == {k:v for k, v in loaded.items() if k != "import_ms"}, "inspect mismatch")
    counts = [rest[key] for key in ("skins", "joints", "morph_targets")]
    require(counts == ([0, 0, 0] if kind == "drop" else [1, 4, 1]), "unexpected rig counts")
    require(set(rest["mesh_nodes"]) == set(nodes.values()), "mesh node list mismatch")
    samples = ref["samples"]
    require(rest["animations"] == [{"index": 0, "channels": 6 if kind == "drop" else 13,
            "start": 0, "end": 1.5 if kind == "drop" else 1}], "animation mismatch")
    calls = [{"op": "render", "output": f"{backend}{s['frame']}.png", "backend": backend, "width": SIZE,
              "height": SIZE, "animation": 0, "time": s["time"]} for s in samples]
    frames = call(client, "batch", calls=calls)
    report = []
    for request, result, sample in zip(calls, frames, samples, strict=True):
        verify_pose(result, sample["time"])
        require(result["output"] == request["output"] and result["backend"] == backend, "wrong output")
        geometry = inspect(client, sample, nodes)
        expected = parity.read(root / f"blender{sample['frame']}.png", SIZE)
        actual = parity.read(root / request["output"], SIZE)
        report.append({**geometry, "frame": sample["frame"], "sha256": actual[2], "reference_sha256": expected[2],
                       "pixels": parity.compare(expected, actual), "timing": result})
        if sample == samples[len(samples)//2]:
            extras(client, root, backend, nodes, actual, sample)
    for key in ("sha256", "reference_sha256"):
        hashes = [s[key] for s in report]
        if kind == "picker":
            require(hashes.pop() == hashes[0], "loop discontinuity")
        parity.unique(hashes)
    check_rejection(client, root, rest)
    return {"signatures": signatures, "server": info["server"], "rest": rest, "frames": report}


def evaluate(root, backend, kind, ref, nodes):
    from probe import Client, isolated
    binary = HERE / "target" / ("wgpu" if backend == "gpu" else "") / "release" / (
        "studio-render.exe" if sys.platform == "win32" else "studio-render")
    sample = ref["samples"][len(ref["samples"])//2]
    name = next(iter(nodes))
    check_cli(binary, root, nodes[name], sample, sample["corners"][name])
    client = Client([binary, "--root", root, "--mcp"], root, isolated(root, blender=False))
    try:
        result = render_suite(client, root, backend, kind, ref, nodes)
    finally:
        client.close()
    require(client.proc.returncode == 0, "MCP failure on exit")
    result["binary_sha256"] = digest(binary)
    return result


def summary(report):
    summary = {"schema": 1, "release": "0.2.0", "size": [SIZE, SIZE], "fps": FPS,
               "reference": "Blender evaluated world triangles and Workbench flat RGBA8, Standard, no AA",
               "gates": {**parity.GATES, "max_corner_m": TOLERANCE}, "fixtures": {}}
    for name, scene in report.items():
        data = {k: scene[k] for k in ("blender", "glb_sha256", "max_bake_error_m")}
        data["subframe"] = .5 if name == "midway" else 0
        data["source"] = "Blender reimport of picker GLB" if name == "midway" else "Blender before export"
        for backend, model in scene["models"].items():
            samples = model["frames"]
            data[backend] = {
                "binary_sha256": model["binary_sha256"], "adapter": samples[0]["timing"]["adapter"],
                "frames": [s["frame"] for s in samples], "triangles": model["rest"]["triangles"],
                "corners": sum(s["corners"] for s in samples),
                "max_corner_m": max(s["max_corner_m"] for s in samples),
                "max_bounds_m": max(s["max_bounds_m"] for s in samples),
                "worst": {k: (min if k in ("iou", "psnr_db") else max)(s["pixels"][k] for s in samples)
                          for k in samples[0]["pixels"]}}
        summary["fixtures"][name] = data
    return summary


def run(gpu):
    from probe import EVIDENCE
    from fixture import write_new
    parent = EVIDENCE / "motion"
    parent.mkdir(exist_ok=True, parents=True)
    directory = Path(tempfile.mkdtemp(prefix="run-", dir=parent))
    print(directory.name, flush=True)
    report = {}
    for kind in FRAMES:
        root = directory / kind
        ref, nodes = fixture(kind, root)
        row = {"blender": ref["blender"], "glb_sha256": digest(root / "scene.glb"),
               "max_bake_error_m": (ref["solver"] or {}).get("max_bake_error_m"), "models": {}}
        if kind == "midway":
            require(row["glb_sha256"] == report["picker"]["glb_sha256"], "midpoint source drift")
        for backend in (["cpu", "gpu"] if gpu else ["cpu"]):
            row["models"][backend] = evaluate(root, backend, kind, ref, nodes)
            print("PASS", kind, backend, len(ref["samples"]), flush=True)
        require(row["glb_sha256"] == digest(root / "scene.glb"), "fixture changed")
        report[kind] = row
    write_new(directory / "report.json", json.dumps(report, indent=2).encode())
    write_new(directory / "summary.json", json.dumps(summary(report), indent=2).encode())


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--gpu", action="store_true")
    run(args.parse_args().gpu)
