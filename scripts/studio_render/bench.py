import argparse
from contextlib import ExitStack
import hashlib
import json
import math
from pathlib import Path
import platform
from queue import Queue
import shutil
from statistics import median
import subprocess
import sys
import tempfile
from threading import Thread
from time import perf_counter_ns

from fixture import generate, write_new
from parity import GATES, verify
from probe import EVIDENCE, isolated

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "blender_reference.py"


def ms(start):
    return (perf_counter_ns() - start) / 1e6


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def version(*command):
    return subprocess.check_output(command, text=True, timeout=20).strip()


def processor():
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    return platform.processor() or platform.machine()


class Worker:
    def __init__(self, name, executable, root, env, engine, motion=False):
        self.name, self.root = name, root
        self.engine = engine
        self.motion = motion
        self.queue = Queue()
        command = [executable, "--root", root]
        if name == "blender":
            command = [env["BLENDER_PATH"], "--background", "--factory-startup", "--disable-autoexec",
                       "--python-exit-code", "1", "--python", REFERENCE, "--", root]
        self.start = perf_counter_ns()
        self.proc = subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        Thread(target=self.receive, daemon=True).start()

    def receive(self):
        for line in self.proc.stdout:
            if self.name != "blender":
                self.queue.put(line)
            elif line.startswith(b"BENCH "):
                self.queue.put(line[6:])
        self.queue.put(None)

    def call(self, **request):
        self.proc.stdin.write((json.dumps(request) + "\n").encode())
        self.proc.stdin.flush()
        line = self.queue.get(timeout=90)
        if not line:
            raise RuntimeError(f"{self.name} exited before response")
        reply = json.loads(line)
        if not reply["ok"]:
            if request["op"] == "inspect" and reply["error"] == "load a scene first":
                return {}
            raise RuntimeError(f"{self.name} {request['op']} failed: {reply['error']}")
        return reply["result"]

    def load(self):
        self.info = self.call(op="inspect")
        self.startup_ms = ms(self.start)
        start = perf_counter_ns()
        options = {"engine": self.engine, "motion": self.motion} if self.name == "blender" else {}
        self.geometry = self.call(op="load", path="scene.glb", **options)
        self.load_ms = ms(start)

    def batch(self, label, size, cameras, cold=False):
        calls = [{"op": "render", "camera": i, "width": size, "height": size, "shading": "flat",
                  "backend": self.name, "output": f"{self.name}{label}c{i}.png"} for i in cameras]
        if self.motion:
            for call in calls:
                call.update(animation=0, time=call["camera"]/4, camera=0)
        if any((self.root / call["output"]).exists() for call in calls):
            raise ValueError("output already present")
        start = perf_counter_ns()
        frames = self.call(op="batch", calls=calls)
        batch_ms = ms(start)
        total_ms = ms(self.start) if cold else batch_ms
        if len(frames) != len(calls) or any(
                frame["output"] != call["output"] or frame["camera"] != call["camera"]
                or (self.motion and (frame["time"] != call["time"] or frame["animation"] != 0 or frame["sample_ms"] <= 0))
                or frame["render_ms"] <= 0 or frame["encode_ms"] <= 0
                or (self.name != "blender" and frame["backend"] != self.name)
                or (self.name == "gpu" and frame["readback_ms"] <= 0)
                for call, frame in zip(calls, frames)):
            raise ValueError("missing or mismatched frame")
        return {"total_ms": total_ms, "batch_ms": batch_ms, "frames": frames, "geometry": self.geometry,
                "startup_ms": self.startup_ms if cold else None, "load_ms": self.load_ms if cold else None,
                "info": self.info}

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
            raise
        finally:
            self.proc.stdout.close()
        if self.proc.returncode:
            raise RuntimeError(f"{self.name} exit {self.proc.returncode}")


def order(names, index):
    rotation = index // 2 % len(names)
    result = names[rotation:] + names[:rotation]
    return result[::-1] if index % 2 else result


def trials(root, opts, binary, names, motion):
    env = isolated(root)
    for i in range(opts.cold):
        rows = {}
        for name in order(names, i):
            worker = Worker(name, binary, root, env, opts.engine, opts.motion)
            try:
                worker.load()
                rows[name] = worker.batch(f"cold{i}", opts.size, [i % 4], cold=True)
            finally:
                worker.close()
        yield "cold", rows
    with ExitStack() as stack:
        workers = {}
        for name in names:
            worker = Worker(name, binary, root, env, opts.engine, opts.motion)
            stack.callback(worker.close)
            worker.load()
            workers[name] = worker
        rows = {name: worker.batch("pre", opts.size, range(4)) for name, worker in workers.items()}
        yield "warmup", rows
        for i in range(opts.warm):
            for mode, cameras in (("warm", [i % 4]), ("batch", [(i+j) % 4 for j in range(4)])):
                sequence = order(names, i + (mode == "batch"))
                yield mode, {name: workers[name].batch(f"{mode}{i}", opts.size, cameras) for name in sequence}
        if opts.motion:
            check_poses(workers, motion)


def check_poses(workers, motion):
    from motion_check import check_mesh
    for name, worker in workers.items():
        errors = []
        for slot in range(4):
            op = {"op": "verify_pose"} if name == "blender" else {"op": "inspect", "mesh_node": motion["node"]}
            data = worker.call(**op, animation=0, time=slot/4)
            expected = motion["samples"][slot/4]["corners"]["Picker"]
            errors.append(check_mesh(expected, data["mesh"]["positions"]))
        motion["errors"][name] = max(errors)


def stats(values):
    return {"median": median(values), "p95": sorted(values)[math.ceil(.95*len(values)) - 1]}


def summarize(samples, names):
    result = {}
    for mode in ("cold", "warm", "batch"):
        section = {}
        for name in names:
            rows = [s["rows"][name] for s in samples if s["mode"] == mode]
            times = [r["total_ms"] for r in rows]
            frames = [frame for r in rows for frame in r["frames"]]
            phases = {key: stats([frame[key] for frame in frames]) for key in (
                "sample_ms", "render_ms", "readback_ms", "encode_ms", "write_ms") if frames[0].get(key) is not None}
            if mode == "cold":
                phases["startup_ms"] = stats([r["startup_ms"] for r in rows])
                phases["import_ms"] = stats([r["geometry"]["import_ms"] for r in rows])
                phases["load_request_ms"] = stats([r["load_ms"] for r in rows])
            section[name] = {"count": len(rows), "wall_ms": stats(times), "stages_ms": phases,
                             "fps": 1000 * len(frames)/sum(times)}
            if name != "blender":
                section[name]["median_ratio"] = section["blender"]["wall_ms"]["median"]/median(times)
        result[mode] = section
    return result


def portable(metadata, samples):
    frame_keys = ("camera", "render_ms", "readback_ms", "encode_ms", "write_ms")
    if metadata["settings"].get("motion"):
        frame_keys = (*frame_keys, "animation", "time", "sample_ms")
    stages = ("total_ms", "startup_ms", "load_ms", "batch_ms")
    initial = samples[0]["rows"]
    devices = {name: {k: v for k, v in row["frames"][0].items()
                      if k in ("adapter", "engine", "driver", "api", "samples", "filter_width")}
               for name, row in initial.items()}
    data = {**metadata, "devices": devices, "blender": initial["blender"]["info"],
            "geometry": {k: v for k, v in initial["blender"]["geometry"].items() if k != "import_ms"},
            "columns": [*stages, "import_ms", list(frame_keys)],
            "rows": [], "max_bounds_error": 0, "verified_outputs": 0}
    for sample in samples:
        item = {"mode": sample["mode"], "order": sample["order"]}
        for name, row in sample["rows"].items():
            check = sample["checks"][name]
            data["max_bounds_error"] = max(check["bounds_error"], data["max_bounds_error"])
            data["verified_outputs"] += len(check["pixels_sha256"])
            frames = [[frame[k] for k in frame_keys] for frame in row["frames"]]
            load = row["geometry"]["import_ms"] if sample["mode"] == "cold" else None
            item[name] = [*(row[key] for key in stages), load, frames]
        data["rows"].append(item)
    return data


def run(opts):
    directory = HERE / "target" / opts.target / "release"
    binary = directory / ("studio-render.exe" if sys.platform == "win32" else "studio-render")
    if not binary.is_file() or not shutil.which("blender"):
        raise RuntimeError("build the locked release and put Blender on PATH")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    parent = EVIDENCE / "motion" if opts.motion else EVIDENCE
    parent.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="bench-", dir=parent))
    print(root.name, flush=True)
    motion = {}
    if opts.motion:
        from motion_check import fixture
        ref, nodes = fixture("picker", root / "data")
        motion = {"node": nodes["Picker"], "samples": {s["time"]: s for s in ref["samples"]}, "errors": {}}
    else:
        generate(root / "data")
    root /= "data"
    names = ["blender", "cpu", "gpu"] if opts.gpu else ["blender", "cpu"]
    metadata = {
        "schema": 1, "status": "FAIL", "settings": vars(opts), "gates": GATES,
        "workload": ("Picker, one orthographic view, clip 0 sampled at 0, .25, .5 and .75 seconds, "
                     if opts.motion else "Beacon, four perspective views, ") +
                    "flat base colors, no light evaluation, transparent film, "
                    "Standard sRGB, lossless RGBA8 PNG. " +
                    ("Cycles CPU, emission only, one sample, zero bounces, Gaussian 0.01px, persistent data, "
                     "no denoise. Rust CPU, center sample. Closed opaque meshes." if opts.engine == "cycles" else
                     "Workbench vs Rust CPU (different device) and optional wgpu, cull back faces, no AA."),
        "timing": "Monotonic ms to file close and reply. Cold from spawn through first view, includes readiness "
                  "round trip, import, diagnostics and lazy GPU init. Warm after one four-frame batch. Same host, "
                  "serial alternating order, rotating samples. No OS cache flush. Nearest-rank p95. Median ratio "
                  "Blender/Rust. Blender render includes any device readback, save_render "
                  "includes encode + write. Null means fused, never zero. Per-frame stages. Warm excludes load.",
        "system": platform.platform(), "cpu": processor(), "rustc": version("rustc", "--version"),
        "python": platform.python_version(), "source_sha256": digest(root / "scene.glb"), "binary_sha256": digest(binary),
        "lock_sha256": digest(HERE / "Cargo.lock"), "commands": [
            "cargo build --release --locked --manifest-path scripts/studio_render/Cargo.toml" +
            (" --features gpu" if opts.gpu else "") +
            (f" --target-dir scripts/studio_render/target/{opts.target}" if opts.target else ""),
            "studio-render --root <run>/data",
            "blender --background --factory-startup --disable-autoexec --python-exit-code 1 "
            "--python scripts/studio_render/blender_reference.py -- <run>/data",
            "uv run --no-project --with numpy==2.5.5 --with pillow==13.0.0 python -B scripts/studio_render/bench.py "
            + " ".join(sys.argv[1:])]}
    samples = []
    try:
        with (root.parent / "samples.jsonl").open("x", encoding="utf8") as log:
            for mode, rows in trials(root, opts, binary, names, motion):
                sample = {"mode": mode, "order": list(rows), "rows": rows}
                try:
                    sample["checks"] = verify(root, rows, opts.size)
                    if opts.motion:
                        from parity import compare, read
                        for frame in rows["blender"]["frames"]:
                            source = motion["samples"][frame["time"]]["frame"]
                            compare(read(root / f"blender{source}.png", opts.size), read(root / frame["output"], opts.size))
                finally:
                    print(json.dumps(sample), file=log, flush=True)
                samples.append(sample)
                if mode == "cold" or len(samples) % 10 == 0:
                    print(mode, len(samples), {k: round(v["total_ms"], 2) for k, v in rows.items()}, flush=True)
        if opts.motion:
            metadata["max_pose_error_m"] = motion["errors"]
        metadata["summary"] = summarize(samples, names)
        metrics = [m for s in samples for c in s["checks"].values() for m in c["frames"]]
        metadata["worst"] = {k: (min if k in ("iou", "psnr_db") else max)(m[k] for m in metrics) for k in metrics[0]}
        metadata["status"] = "PASS" if opts.cold >= 5 and opts.warm >= 20 else "SMOKE"
    finally:
        write_new(root.parent / "report.json", json.dumps(metadata, indent=2).encode())
    write_new(root.parent / "portable.json", json.dumps(portable(metadata, samples)).encode())
    print(metadata["status"], metadata["worst"])
    for mode, section in metadata["summary"].items():
        print(mode, {k: v["wall_ms"] for k, v in section.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cold", type=int, default=6)
    parser.add_argument("--warm", type=int, default=24)
    parser.add_argument("--size", type=int, default=384, choices=(192, 384, 768, 1024))
    parser.add_argument("--target", default="", choices=("", "wgpu"))
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--motion", action="store_true")
    parser.add_argument("--engine", choices=("cycles", "workbench"), default="workbench")
    options = parser.parse_args()
    if options.motion and options.size != 384:
        parser.error("the motion reference uses 384px frames")
    if options.gpu and options.engine == "cycles":
        parser.error("use CPU only for Cycles CPU comparison")
    if not 1 <= options.cold <= 50 or not 1 <= options.warm <= 200:
        parser.error("expected 1..50 cold and 1..200 warm trials")
    run(options)
