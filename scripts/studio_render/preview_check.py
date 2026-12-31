import argparse
import json
from math import ceil
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter

from bench import processor
from inventory import MATRIX, contract, read, validate
from preview import HERE, ROOT, digest, elapsed, release, require, save
import preview_metrics as metrics
from probe import Client, EVIDENCE, isolated
import world_check
import world_metrics

SIZE = (960, 540)
VIEWS = ["--cameras", "Gallery", "Plan", "--frames", "1", "25"]
MODES = ["--passes", "flat", "lit", "shadowed"]
RUN = [sys.executable, "-B", str(HERE/"preview.py")]


def build_sources(folder):
    env = isolated(folder)
    cmd = [env["BLENDER_PATH"], "--background", "--factory-startup", "--disable-autoexec", "--offline-mode",
           "--threads", "4", "--python-exit-code", "1", "--python", HERE/"observatory.py"]
    with (folder/"author.log").open("xb") as log:
        subprocess.run(cmd, cwd=folder, env=env, check=True, stdout=log, stderr=log, timeout=120)


def discovery(folder):
    matrix = read(MATRIX)
    validate(matrix)
    profiles = {}
    for profile in ("cpu", "gpu"):
        exe = release(profile)
        client = Client([exe, "--root", folder, "--mcp"], folder, isolated(folder, False))
        try:
            info = client.discover()
            save(folder/(profile+"-discovery.json"), info)
            observed = {name: contract(schema) for name, schema in info["tools"].items()}
            require(observed == matrix["native_signatures"][profile], "native contract mismatch")
            choices = info["tools"]["batch"]["properties"]["calls"]["items"]["properties"]["shading"]["enum"]
            require(choices == ["flat", "lit", "shadowed"], "missing nested shadow support")
            profiles[profile] = {"binary": digest(exe), "server": info["server"], "protocol": info["protocol"],
                                 "signatures": {k: v["schema_sha256"] for k, v in observed.items()}}
        finally:
            client.close()
    return profiles


def execute(folder, source, options=(), changed=False, error=None):
    source_hash = digest(source)
    env = isolated(folder, False)
    if source.suffix == ".glb":
        env["PATH"] = ""
        require(shutil.which("blender", path=env["PATH"]) is None, "unexpected Blender on replay path")
    start = perf_counter()
    result = subprocess.run([*RUN, source, *options], cwd=ROOT, capture_output=True, env=env, timeout=300)
    wall = elapsed(start)
    brief = json.loads(result.stdout)
    require(digest(source) == source_hash, "source modified")
    if error is not None:
        require(result.returncode == 1 and brief["status"] == "FAIL" and error in brief["error"], "wrong rejection")
        return brief["error"]
    require(result.returncode == int(changed) and brief["status"] == ("FAIL" if changed else "PASS"), str(brief))
    out = ROOT/brief["directory"]
    report = read(out/"report.json")
    require(report["source_sha256"] == source_hash and report["status"] == brief["status"], "wrong source or result")
    require(all(digest(out/r["output"]) == r["sha256"] for f in report["frames"] for r in f["images"]),
            "preview image digest mismatch")
    report["command_ms"] = wall
    return out, report


def check_snapshot(folder, path, triangles):
    env = isolated(folder, False)
    qa = [sys.executable, "-IB", HERE.parent/"rig_pipeline.py", "validate", path.name, "--engine", "custom"]
    result = subprocess.run(qa, env=env, cwd=path.parent, check=True, capture_output=True, timeout=60)
    status = json.loads(result.stdout)
    require(status["valid"] and not status["errors"] and not status["warnings"], "snapshot failed asset QA")
    tag = path.parent.name+"-"+path.stem
    save(folder/(tag+"-qa.json"), status)
    packed = folder/(tag+".glb")
    cmd = ["gltfpack", "-i", path, "-o", packed, "-kn", "-km", "-ke", "-noq", "-r", folder/(tag+".json")]
    subprocess.run(cmd, env=env, cwd=folder, check=True, capture_output=True, timeout=90)
    report = read(folder/(tag+".json"))
    require(report["render"]["triangleCount"] == triangles, "packed triangle count differs")
    return report["generator"]


def replay(folder, native):
    path, original = native
    replay, fresh = execute(folder, path/"f0.glb", MODES)
    actual = fresh["frames"][0]["images"]
    require("blender" not in fresh and [v["sha256"] for v in actual] ==
            [i["sha256"] for i in original["frames"][0]["images"] if i["camera"] == 0], "snapshot pixels drift")
    baseline = [*MODES, "--baseline", replay/"report.json"]
    same = execute(folder, path/"f0.glb", baseline)[1]
    other = execute(folder, path/"f1.glb", baseline, changed=True)[1]
    require(not same["changed"] and set(other["changed"]) == {i["output"] for i in actual}, "false visual gate")
    return {"changed": other["changed"], "stable": not same["changed"], "blender_in_path": False,
            "command_ms": [fresh["command_ms"], same["command_ms"]], "default_camera": actual[0]["camera"]}


def describe(pair):
    _, report = pair
    frames = report["frames"]
    return {"source": report["source_sha256"], "engine": report["engine"], "scene": report["scene"],
            "blender": report["blender"], "command_ms": report["command_ms"], "blender_ms": report["process_ms"],
            "renderer": report.get("rust"), "warnings": frames[0]["warnings"],
            "frames": [{**{k: f[k] for k in ("frame", "cameras", "evaluation", "capture_ms", "render_ms",
                                              "export_ms", "triangles", "mesh_nodes", "instances", "sha256") if k in f},
                        "import_ms": f.get("loaded", {}).get("import_ms"), "images": f["images"]} for f in frames]}


def river(folder):
    root = folder/"world"
    root.mkdir()
    world_check.fixtures(root)
    world_check.reference(root)
    loaded, _ = world_check.native(root, "cpu")
    save(root/"cpu-loaded.json", loaded)
    world_metrics.verify(root, loaded, False)
    options = ["--width", "1280", "--height", "720", *MODES, "depth", "normals", "ids"]
    cpu = execute(folder, root/"scene.glb", options)
    return cpu, metrics.alpine(root, cpu[0])


def distribution(samples):
    return {"median_ms": median(samples), "p95_ms": sorted(samples)[ceil(.95*len(samples))-1]}


def measure(folder, source, count):
    runs = []
    routes = {"rust": ["--gpu"], "blender": ["--engine", "workbench"]}
    for n in range(count):
        order = list(routes)[::1 if n%2 == 0 else -1]
        jobs = {k: execute(folder, source, VIEWS+routes[k]) for k in order}
        views = metrics.check_views(jobs["rust"], jobs["blender"], SIZE)
        row = {"order": order, "views": views}
        for name, (path, data) in jobs.items():
            save(folder/f"timing-{n}-{name}.json", data)
            row[name] = {"command_ms": data["command_ms"], "blender_process_ms": data["process_ms"],
                         "mcp_setup_ms": data.get("rust", {}).get("start_mcp_ms"),
                         "views": [{"frame": f["frame"], "capture_ms": f["capture_ms"],
                                    "frame_set_ms": f["frame_set_ms"], "render_ms": f["render_ms"],
                                    "export_ms": f["export_ms"], "import_ms": f.get("loaded", {}).get("import_ms"),
                                    "batch_ms": f.get("batch_ms"),
                                    "rust_ms": [[im[k] for k in ("render_ms", "readback_ms", "encode_ms", "write_ms")]
                                                for im in f["images"] if "render_ms" in im]} for f in data["frames"]]}
            row[name]["adapter"] = data["frames"][0]["images"][0].get("adapter")
        runs.append(row)
        print("Recorded matched flat batch", n+1, flush=True)
    stats = {}
    for name in routes:
        stats[name] = distribution([row[name]["command_ms"] for row in runs])
        stats[name]["median_images_per_second"] = 4000/stats[name]["median_ms"]
    return {"workload": "Fresh CLI per batch. Two cameras at two frames. Totals include opening the saved scene.",
            "phases": "Rust capture render_ms is Blender graph evaluation, export_ms writes GLB. Blender reference "
                      "render_ms includes pixel rendering, export_ms saves PNGs. Rust arrays are draw/readback/encode/write.",
            "order": "alternating", "size": list(SIZE), "summary": stats, "samples": runs}


def collect(folder, repeats):
    profiles = discovery(folder)
    build_sources(folder)
    clock = folder/"observatory.blend"
    rotor = folder/"rotor.blend"
    jobs = {}
    for key, source, options in [
            ("clock", clock, VIEWS+MODES), ("flat", clock, VIEWS+["--engine", "workbench"]),
            ("gpu", clock, VIEWS+["--gpu"]), ("cycles", clock, ["--engine", "cycles"]),
            ("rotor", rotor, MODES), ("rotor_ref", rotor, ["--engine", "workbench"]),
            ("auto", folder/"unframed.blend", ["--passes", "flat"]),
            ("marker", clock, ["--frames", "25", "--passes", "flat"])]:
        jobs[key] = execute(folder, source, options)
        print(key, jobs[key][0].name, flush=True)
    views = {k: metrics.check_views(jobs[k], jobs[ref], SIZE)
             for k, ref in (("clock","flat"), ("rotor","rotor_ref"), ("gpu","flat"))}
    for name in ("clock", "gpu", "rotor"):
        out, report = jobs[name]
        for frame in report["frames"]:
            require(frame["warnings"] and frame["sha256"] == digest(out/frame["snapshot"]), "missing snapshot")
            packer = check_snapshot(folder, out/frame["snapshot"], frame["triangles"])
    second = jobs["rotor"][1]["frames"][0]
    require(second["frame"] == 17 and second["cameras"] == ["Rotor"] and second["instances"] == 9
            and second["triangles"] == 2872, "lost saved defaults, render modifier, or instances")
    require(jobs["marker"][1]["frames"][0]["cameras"] == ["Helios"], "camera marker not evaluated")
    auto = jobs["auto"][1]["frames"][0]
    require(auto["auto_camera"] and auto["loaded"]["auto_camera"] and auto["cameras"] == ["[Auto]"]
            and auto["triangles"] == second["triangles"] and auto["warnings"], "auto-frame mismatch")
    reference = jobs["cycles"][1]
    require(reference["frames"][0]["cameras"] == ["Gallery"] and reference["frames"][0]["frame"] == 1
            and reference["source_sha256"] == digest(clock) and reference["engine"] == "cycles", "wrong Cycles pose")
    a = metrics.image(jobs["clock"][0]/"f0-c0-shadowed.png", SIZE)
    b = metrics.image(jobs["cycles"][0]/"f0-c0.png", SIZE, True)
    gap = world_metrics.cycles_gap(a, b)
    negative = execute(folder, rotor, ["--cameras", "Absent"], error="Missing camera")
    check = replay(folder, jobs["clock"])
    print("Verified saved files, Blender reference pairs, replay and baseline controls", flush=True)
    alpine, shadows = river(folder)
    save(folder/"paths.json", {k: str(p.relative_to(ROOT).as_posix()) for k, (p, _) in {**jobs, "world": alpine}.items()})
    report = {"schema": 1, "status": "PASS", "size": SIZE, "profiles": profiles, "checker": packer,
              "cpu": processor(), "host": platform.system()+" "+platform.version(),
              "captures": {k: describe(job) for k, job in jobs.items()}, "views": views, "clock_cycles": gap,
              "missing_camera": negative, "replay": check, "world": shadows,
              "sources": {p.name: digest(p) for p in [clock, rotor, folder/"unframed.blend"]},
              "scripts": {name: hashlib_sha(HERE/name) for name in ("observatory.py", "preview.py",
                                                                   "blend_geometry.py", "blend_capture.py")}}
    if repeats:
        report["benchmark"] = measure(folder, clock, repeats)
    return report


def hashlib_sha(path):
    import hashlib
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", type=int, default=0, help="additional alternating cold flat batches per backend")
    args = parser.parse_args()
    require(args.benchmark == 0 or 4 <= args.benchmark <= 20, "use zero or 4 to 20 runs")
    parent = EVIDENCE/"offload"
    parent.mkdir(parents=True, exist_ok=True)
    job = Path(tempfile.mkdtemp(prefix="run-", dir=parent))
    print(job.name, flush=True)
    evidence = collect(job, args.benchmark)
    save(job/"report.json", evidence)
    print("PASS. Shadowed river ratio", evidence["world"]["shadowed"]["cpu_ratio"])
