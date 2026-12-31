import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
from queue import Queue
import shutil
import subprocess
import sys
import tempfile
from threading import Thread

from fixture import generate, write_new
from inventory import has_text, validate_reopened

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "artifacts" / "renderer"
PIN = "b207bcc9b5f129d49792cd3f620544d633c2808b"


def isolated(root, blender=True):
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR", "COMSPEC", "PATHEXT") if k in os.environ}
    env.update(dict.fromkeys(("TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                              "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "BLENDER_USER_RESOURCES"), str(root)))
    if blender:
        env["BLENDER_PATH"] = str(Path(shutil.which("blender")).resolve())
    env["PYTHONUTF8"] = env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class Client:
    def __init__(self, command, root, env):
        self.proc = subprocess.Popen(command, env=env, cwd=root, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.q = Queue()
        self.seq = 0
        Thread(target=self.receive, daemon=True).start()

    def receive(self):
        for line in self.proc.stdout:
            self.q.put(line)
        self.q.put(None)

    def send(self, method, params=None, notification=False):
        request = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notification:
            self.seq += 1
            request["id"] = self.seq
        self.proc.stdin.write((json.dumps(request) + "\n").encode())
        self.proc.stdin.flush()
        while not notification:
            line = self.q.get(timeout=90)
            if not line:
                raise RuntimeError("server closed before response")
            response = json.loads(line)
            if response.get("id") == self.seq:
                if "error" in response:
                    raise RuntimeError(f"{method} failed: {response['error']['code']}")
                return response["result"]

    def discover(self):
        info = self.send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                        "clientInfo": {"name": "studio-discovery", "version": "1"}})
        self.send("notifications/initialized", notification=True)
        listed = self.send("tools/list")
        if listed.get("nextCursor"):
            raise RuntimeError("incomplete discovery")
        return {"protocol": info["protocolVersion"], "server": info["serverInfo"],
                "tools": {x["name"]: x["inputSchema"] for x in listed["tools"]}}

    def call(self, tool, **arguments):
        result = self.send("tools/call", {"name": tool, "arguments": arguments})
        if result.get("isError"):
            raise RuntimeError(f"fixture failed for {tool}")
        return result

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc.stdout.close()


def check_png(path, expected_colors=10):
    sys.path.insert(0, str(ROOT))
    from scripts.visual_pipeline import decode_png
    image = decode_png(path)
    if (image["width"], image["height"]) != (96, 96) or len(set(image["pixels"])) < expected_colors:
        raise ValueError("expected a nonblank 96x96 render")
    return {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "size": [96, 96],
            "pixel_sha256": hashlib.sha256(bytes(v for px in image["pixels"] for v in px)).hexdigest(),
            "unique_colors": len(set(image["pixels"]))}


READBACK = """
import bpy
import json
import sys
scene = bpy.context.scene
cube = bpy.data.objects['Cube']
tree = cube.active_material.node_tree
bsdf = next(node for node in tree.nodes if node.type == 'BSDF_PRINCIPLED')
scene.frame_set(1)
first = list(cube.location)
scene.frame_set(12)
last = list(cube.location)
preview = bpy.data.images.load(sys.argv[-1])
roughness = bpy.data.images.load(sys.argv[-2])
result = dict(faces=len(cube.data.polygons), uv=cube.data.uv_layers.active.name,
              modifier=cube.modifiers['Edge'].type, segments=cube.modifiers['Edge'].segments,
              material=cube.active_material.name, rgb=[round(v, 3) for v in bsdf.inputs['Base Color'].default_value[:3]],
              keys=[first, last], frames=[scene.frame_start, scene.frame_end], fps=scene.render.fps,
              camera=scene.camera.name, resolution=[scene.render.resolution_x, scene.render.resolution_y],
              wire=list(preview.size), wire_range=round(max(preview.pixels[::4])-min(preview.pixels[::4]), 3),
              baked=list(roughness.size), bake_peak=round(max(roughness.pixels[::4]), 3))
print('READBACK ' + json.dumps(result))
"""


def readback(root, env, model, wire, baked):
    result = subprocess.run([env["BLENDER_PATH"], "--background", "--factory-startup", "--disable-autoexec",
                             model, "--python-exit-code", "1", "--python-expr", READBACK, "--", baked, wire],
                            env=env, cwd=root, capture_output=True, text=True, timeout=90, check=True)
    return json.loads(next(line[9:] for line in result.stdout.splitlines() if line.startswith("READBACK ")))


def authoring(client, target, root, output, env, version):
    def call(tool, **args):
        return client.call(tool, **args, **target)

    def expect(tool, token, **args):
        response = call(tool, **args)
        if not has_text(response, token):
            raise ValueError(f"unexpected {tool} response")
        return response

    cube = ["Cube"]
    expect("inspect", "float[3]", action="docs", query="bpy.types.Object.location")
    expect("measure", "0 error(s), 0 warning(s)", action="check", objects=cube, profile="game")
    expect("uv", "coverage 37.5%", method="audit", objects=cube)
    call("set", target="object:Cube", values={"location": [1, 0, 0]})
    expect("scene", "loc (1, 0, 0)", name="Cube", fields=["loc", "dims"])
    call("undo", steps=1)
    expect("scene", "loc (0, 0, 0)", name="Cube", fields=["loc", "dims"])
    call("mesh_edit", op="triangulate", objects=cube)
    expect("inspect", "12 faces, 12 tris", action="mesh", object="Cube")
    call("modifier", action="add", type="BEVEL", objects=cube, name="Edge", props={"width": .04, "segments": 2})
    expect("modifier", "Edge (BEVEL)", action="list", objects=cube)
    call("material", action="set", name="Indigo", base_color=[.2, .4, .8], objects=cube)
    expect("nodes", "ShaderNodeBsdfPrincipled", action="get", target="material:Indigo")
    call("animate", action="range", frame_start=1, frame_end=12, fps=24)
    keys = [{"path": "location", "frame": frame, "value": [x, 0, 0]} for frame, x in [(1, 0), (12, 1)]]
    call("animate", action="key", target="object:Cube", keys=keys)
    expect("animate", "location[0]: 2 key(s)", action="get", target="object:Cube")
    call("stage", targets=cube, camera="iso", resolution=[96, 96])
    look = expect("look", "front, iso", view="angles", angles=["front", "iso"], shading="wireframe",
                  targets=cube, size=96)
    image = next(part for part in look["content"] if part["type"] == "image")
    suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[image["mimeType"]]
    wire = output / f"wire-{version}{suffix}"
    write_new(wire, base64.b64decode(image["data"], validate=True))
    baked, model = root / "roughness.png", root / "model.blend"
    call("bake", object="Cube", kind="roughness", samples=1, size=64, output=str(baked))
    saved = call("file", action="save_copy", path=str(model), verify=True)["structuredContent"]
    if saved["sha256"] != hashlib.sha256(model.read_bytes()).hexdigest():
        raise ValueError("saved Blender digest mismatch")
    actual = readback(root, env, model, wire, baked)
    validate_reopened(actual)
    write_new(output / f"roughness-{version}.png", baked.read_bytes())
    return actual


def guarded(launcher, root, version, output, command, env):
    instance = launcher.call("session", action="launch", headless=True, factory_startup=True)["structuredContent"]
    pid = instance["pid"]
    if type(pid) is not int or pid < 1 or not instance["headless"]:
        raise ValueError("headless launch not confirmed")
    client = None
    try:
        if instance["server"]["exec_policy"] != "guarded" or instance["bridge_version"] != version:
            raise ValueError("guarded bridge mismatch")
        client = Client([*command, "--pid", str(pid)], root, env)
        client.discover()
        target = {"instance": pid} if version == "0.6.0" else {}
        before = client.call("scene", fields=["tris"], **target)["structuredContent"]
        cube = next(row for row in before["objects"] if row["name"] == "Cube")
        mesh = client.call("inspect", action="mesh", object="Cube", world=True, **target)
        bounds = client.call("measure", action="bounds", objects=["Cube"], **target)
        if cube["tris"] != 12 or not has_text(mesh, "8 verts") or not has_text(bounds, "size (2, 2, 2)"):
            raise ValueError("unexpected factory geometry")
        step = {"op": "object", "args": {"action": "create", "kind": "cube", "name": "Studied", "location": [3, 0, 0]}}
        batch = client.call("batch", steps=[step], atomic=True, expected_revision=before["revision"],
                            **target)["structuredContent"]
        after = client.call("scene", name="Studied", fields=["loc", "dims"], **target)
        if not batch["committed"] or batch["revision_after"] <= before["revision"] or not has_text(after, "loc (3, 0, 0)"):
            raise ValueError("batch readback failed")
        stale = client.send("tools/call", {"name": "batch", "arguments": {
            "steps": [step], "atomic": True, "expected_revision": before["revision"], **target}})
        current = client.call("scene", fields=["tris"], **target)["structuredContent"]
        if not stale.get("isError") or current["total"] != before["total"] + 1:
            raise ValueError("stale revision mutation was not rejected")
        path = root / "camera.png"
        client.call("render", action="configure", film_transparent=True, **target)
        client.call("render", action="run", resolution=[96, 96], engine="BLENDER_WORKBENCH",
                    output=str(path), **target)
        png = check_png(path)
        write_new(output / f"guarded-{version}.png", path.read_bytes())
        reopened = authoring(client, target, root, output, env, version)
        return {"blender": instance["blender_version"], "policy": "guarded", "triangles": cube["tris"],
                "inspect": mesh["content"][0]["text"], "measure": bounds["content"][0]["text"],
                "before": before["revision"], "after": current["revision"], "objects": current["total"],
                "created": "Studied", "location": [3, 0, 0], "stale_rejected": True, "render": png, "reopened": reopened}
    finally:
        if client is not None:
            client.close()
        closed = launcher.call("session", action="close", pid=pid)
        if not has_text(closed, f"Closed pid {pid}"):
            raise RuntimeError("disposable session closure not confirmed")


def saved(client, root, env, output):
    path = root / "fixture.blend"
    code = ("import bpy, sys; bpy.ops.mesh.primitive_cube_add(location=(3,0,0)); "
            "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])")
    subprocess.run([env["BLENDER_PATH"], "--background", "--factory-startup", "--disable-autoexec",
                    "--python-exit-code", "1", "--python-expr", code, "--", path], cwd=root,
                   env=env, stdout=subprocess.DEVNULL, check=True, timeout=90)
    before = hashlib.sha256(path.read_bytes()).digest()
    info = client.call("get_blendfile_summary_datablocks_for_cli", blend_file=str(path))
    identifier = "bpy.types.Object.location"
    docs = client.call("get_runtime_python_api_docs_for_cli", blend_file=str(path), identifier=identifier)
    counts = info["structuredContent"]["datablock_counts"]
    summaries = {name: client.call(f"get_blendfile_summary_{name}_for_cli", blend_file=str(path))["structuredContent"]
                 for name in ("missing_files", "of_linked_libraries", "path_info", "usage_guess")}
    file = summaries["path_info"]
    if (any(s["status"] != "ok" for s in summaries.values()) or summaries["missing_files"]["missing_files"]
            or summaries["of_linked_libraries"]["total_library_count"] != 0
            or not file["is_saved"] or file["is_dirty"] or file["file_size_bytes"] != path.stat().st_size
            or not summaries["usage_guess"]["usage_guesses"]):
        raise ValueError("saved file summaries differ from the self-contained fixture")
    rna = docs["structuredContent"]
    if (counts["objects"], counts["meshes"]) != (4, 2) or not rna["found"] or (
            rna["identifier"], rna["type"], rna["array_length"]) != (identifier, "FLOAT", 3):
        raise ValueError("saved geometry or API introspection not verified")
    result = client.call("get_local_render_as_image_for_cli", blend_file=str(path), width=96, height=96,
                         samples=1, timeout_seconds=60, frame=1, frame_count=1)
    image = next(item for item in result["content"] if item["type"] == "image")
    preview = output / "blender_cli.png"
    write_new(preview, base64.b64decode(image["data"], validate=True))
    if before != hashlib.sha256(path.read_bytes()).digest():
        raise ValueError("saved fixture modified")
    return {"commit": PIN, "counts": counts, "api": identifier, "runtime": rna["runtime"],
            "verified_summaries": ["datablocks", *summaries],
            "property_type": "FLOAT[3]", "source_unchanged": True, "render": check_png(preview)}


def native(binary, output):
    root = output / "native"
    generate(root)
    client = Client([binary, "--root", root, "--mcp"], root, isolated(root, blender=False))
    try:
        report = client.discover()

        def call(name, **args):
            return json.loads(client.call(name, **args)["content"][0]["text"])

        scenes = [call("load", path=name) for name in ("scene.gltf", "inline.gltf", "scene.glb")]
        scene = call("inspect")
        if scene["triangles"] != 3432 or any(item["bounds"] != scene["bounds"] for item in scenes):
            raise ValueError("GLB/glTF mismatch")
        call("render", output="flat.png", width=96, height=96)
        passes = ["color", "depth", "normals", "ids"]
        calls = [{"op": "render", "output": name + ".png", "pass": name, "shading": "lit"} for name in passes]
        batch = call("batch", calls=calls)
        orbit = call("turntable", frames=8, output="spin.png", width=96, height=96)
        checks = [check_png(root / item["output"], expected_colors=5) for item in orbit]
        if len({check["pixel_sha256"] for check in checks}) != 8 or len(batch) != len(passes):
            raise ValueError("incomplete native outputs")
        report["fixture"] = {"scene": scene, "batch": batch, "turntable": checks}
        write_new(output / "native.json", json.dumps(report, indent=2).encode())
        print("native", report["server"], len(report["tools"]), flush=True)
    finally:
        client.close()


def probe(rust, cli, output):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=EVIDENCE, prefix="probe-") as folder:
        root = Path(folder)
        env = isolated(root)
        if rust:
            version = subprocess.check_output([rust, "--version"], env=env, text=True, timeout=10).split()[-1]
            if version not in {"0.5.0", "0.6.0"}:
                raise ValueError("unreviewed guarded version")
            tag = f"guarded-{version}"
            command = [rust, "--exec", "guarded", "--factory-startup", "--blender", env["BLENDER_PATH"]]
        else:
            commit = subprocess.check_output(["git", "-C", cli, "rev-parse", "HEAD"], text=True, timeout=10).strip()
            if commit != PIN:
                raise ValueError("unexpected blender_cli revision")
            tag = "blender_cli"
            loader = "import sys; sys.path.insert(0,sys.argv.pop()); from blmcp import main; sys.exit(main())"
            command = [sys.executable, "-IB", "-c", loader, cli]
        client = Client(command, root, env)
        try:
            report = client.discover()
            print(tag, report["server"], len(report["tools"]), flush=True)
            report["fixture"] = (guarded(client, root, version, output, command, env)
                                 if rust else saved(client, root, env, output))
            print(report["fixture"], flush=True)
            write_new(output / f"{tag}.json", json.dumps(report, indent=2).encode())
        finally:
            client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rust", action="append", type=Path, default=[])
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--native", type=Path)
    args = parser.parse_args()
    if not (args.rust or args.cli or args.native):
        parser.error("specify at least one of --native, --rust or --cli")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    destination = Path(tempfile.mkdtemp(dir=EVIDENCE, prefix="probe-results-"))
    print(destination.name, flush=True)
    if args.native:
        native(args.native.resolve(strict=True), destination)
    for exe in args.rust:
        probe(exe.resolve(strict=True), None, destination)
    if args.cli:
        probe(None, args.cli.resolve(strict=True), destination)
