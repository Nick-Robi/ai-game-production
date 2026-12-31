from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
SCRATCH = HERE / "target" / "offload-w2"
REQUEST = {"engine": "rust", "scene": "", "frames": [], "cameras": [], "width": 240, "height": 160}


class CaptureTests(unittest.TestCase):
    def test_auto_camera_selection(self):
        from scripts.studio_render.blend_capture import select_cameras
        scene = SimpleNamespace(camera=None, objects={"Mesh": SimpleNamespace(type="MESH")})
        self.assertEqual(select_cameras(scene, [], "rust"), [])
        for engine, names in (("rust", ["Missing"]), ("rust", ["Mesh"]), ("workbench", []), ("cycles", [])):
            with self.subTest(engine=engine, names=names), self.assertRaisesRegex(ValueError, "Missing camera"):
                select_cameras(scene, names, engine)
        scene.camera = SimpleNamespace(type="CAMERA", name="[Auto]")
        self.assertEqual(select_cameras(scene, [], "rust"), [scene.camera])

    def test_limits(self):
        from scripts.studio_render.blend_capture import read_request
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=SCRATCH) as tmp:
            path = Path(tmp) / "request.json"
            path.write_text(json.dumps(REQUEST), encoding="utf8")
            self.assertEqual(read_request(path), REQUEST)
            invalid = [{"frames": [True]}, {"scene": 1}, {"frames": [1, 1]}, {"engine": "other"},
                       {"cameras": [""]}, {"width": 2}, {"height": 2049}, {"width": 8.5},
                       {"frames": list(range(33))}, {"width": 2048, "height": 2048, "frames": list(range(5))},
                       {"output": "../escape.png"}]
            for mutation in invalid:
                path.write_text(json.dumps({**REQUEST, **mutation}), encoding="utf8")
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    read_request(path)

    def test_projection(self):
        from scripts.studio_render.blend_geometry import projection
        lens = SimpleNamespace(type="PERSP", shift_x=0, shift_y=0, clip_start=0.5, clip_end=500)
        cam = SimpleNamespace(data=lens, calc_matrix_camera=lambda graph, x, y: [[2, 0], [0, 2*x/y]])
        result = projection(cam, None, 240, 160)["perspective"]
        self.assertEqual(result["aspectRatio"], 1.5)
        self.assertAlmostEqual(result["yfov"], 2*math.atan(1/3))
        lens.type = "ORTHO"
        result = projection(cam, None, 240, 160)["orthographic"]
        self.assertEqual(result["xmag"], 0.5)
        self.assertAlmostEqual(result["ymag"], 1/3)
        lens.shift_x = 0.1
        with self.assertRaisesRegex(ValueError, "lens shift"):
            projection(cam, None, 240, 160)

    def test_light_and_opacity(self):
        from scripts.studio_render.blend_geometry import Snapshot, punctual
        lamp = SimpleNamespace(type="SPOT", energy=2, exposure=1, color=(1, 1, 1), spot_size=1,
                               spot_blend=0, use_custom_distance=True, cutoff_distance=5)
        item = punctual(lamp, set())
        self.assertEqual((item["intensity"], item["range"]), (4, 5))
        self.assertLess(item["spot"]["innerConeAngle"], item["spot"]["outerConeAngle"])
        data = Snapshot()
        idx = data.material(SimpleNamespace(diffuse_color=[0.2, 0.1, 0.8, 0.25]))
        self.assertEqual(data.doc["materials"][idx]["alphaMode"], "MASK")
        self.assertTrue(any("opacity" in warning for warning in data.warnings))


def make_fixture():
    import bpy
    scene = bpy.context.scene
    cube = scene.objects["Cube"]
    cube.hide_viewport = True
    cube.scale = (-1.0, 0.8, 1.2)
    accent = bpy.data.materials.new("Accent")
    accent.diffuse_color = (1, 0, 0, 1)
    cube.data.materials.append(accent)
    cube.data.polygons[1].material_index = 1
    array = cube.modifiers.new("Final copies", "ARRAY")
    array.count, array.show_viewport = 2, False
    bpy.ops.object.text_add(location=(0, 0, 1.5))
    bpy.context.object.data.body = "A"
    bpy.ops.mesh.primitive_plane_add()
    bpy.context.object.hide_render = True
    main = scene.camera
    main.data.lens, main.data.sensor_width = 36, 36
    plan = main.copy()
    plan.data = main.data.copy()
    plan.name = "Plan"
    plan.data.type, plan.data.ortho_scale = "ORTHO", 6
    scene.collection.objects.link(plan)
    scene.timeline_markers.new("Start", frame=1).camera = main
    scene.timeline_markers.new("Switch", frame=9).camera = plan
    scene.frame_set(7)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd() / "fixture.blend"))
    for marker in scene.timeline_markers:
        marker.camera = None
    scene.camera = None
    bpy.data.objects.remove(main, do_unlink=True)
    bpy.data.objects.remove(plan, do_unlink=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd() / "camera-less.blend"))
    image = bpy.data.images.new("Unpacked", width=4, height=4)
    image.use_fake_user = True
    image.source, image.filepath = "FILE", "//unpacked.png"
    bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd() / "external.blend"))


def invoke(root, script, source=None, success=True):
    from probe import isolated
    env = isolated(root)
    cmd = [env["BLENDER_PATH"], "--background", "--factory-startup", "--disable-autoexec",
           "--offline-mode", "--threads", "4"]
    if source:
        cmd.append(source)
    cmd.extend(["--python-exit-code", "1", "--python", script])
    if not source:
        cmd.extend(["--", "--fixture"])
    with (root / "blender.log").open("xb") as stream:
        proc = subprocess.run(cmd, cwd=root, env=env, timeout=90, stdout=stream, stderr=stream)
    if (proc.returncode == 0) != success:
        raise AssertionError(f"Unexpected Blender exit {proc.returncode} in {root}")


def check_snapshot(path):
    case = unittest.TestCase()
    raw = path.read_bytes()
    magic, version, size, length, chunk = struct.unpack_from("<4sIII4s", raw)
    case.assertEqual((magic, version, size, chunk), (b"glTF", 2, len(raw), b"JSON"))
    doc = json.loads(raw[20:20+length])
    cube = next(n for n in doc["nodes"] if n["name"] == "Cube")
    parts = doc["meshes"][cube["mesh"]]["primitives"]
    case.assertEqual(len(parts), 2)
    case.assertEqual(doc["materials"][parts[1]["material"]]["pbrMetallicRoughness"]["baseColorFactor"], [1, 0, 0, 1])
    case.assertEqual(sum(doc["accessors"][p["indices"]]["count"] for p in parts), 24*3)
    case.assertTrue(all("NORMAL" in p["attributes"] for p in parts))
    names = [n["name"] for n in doc["nodes"]]
    case.assertNotIn("Plane", names)
    case.assertEqual(names.count("Text"), 1)
    case.assertEqual(names[:2], ["Plan", "Camera"])
    case.assertAlmostEqual(doc["cameras"][0]["orthographic"]["xmag"], 3, places=5)
    case.assertAlmostEqual(doc["cameras"][1]["perspective"]["yfov"], 2*math.atan(1/3), places=5)


def smoke():
    case = unittest.TestCase()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    root = Path(mkdtemp(dir=SCRATCH))
    print(root, flush=True)
    invoke(root, Path(__file__).resolve())
    source = root / "fixture.blend"
    original = sha256(source.read_bytes()).digest()

    def capture(job, source=source, error=None, **options):
        folder = root / job
        folder.mkdir()
        (folder / "request.json").write_text(json.dumps({**REQUEST, **options}), encoding="utf8")
        invoke(folder, HERE / "blend_capture.py", source, success=error is None)
        if error:
            case.assertIn(error, json.loads((folder / "error.json").read_bytes())["error"])
            case.assertFalse((folder / "capture.json").exists())
            return None
        return json.loads((folder / "capture.json").read_bytes())["frames"]

    cameras = ["Plan", "Camera"]
    frame, = capture("saved", cameras=cameras)
    case.assertEqual((frame["evaluation"], frame["frame"], frame["cameras"]), ("RENDER", 7, cameras))
    case.assertIs(frame["auto_camera"], False)
    check_snapshot(root / "saved" / "f0.glb")
    frames = capture("markers", frames=[7, 9])
    case.assertEqual([f["cameras"] for f in frames], [["Camera"], ["Plan"]])
    case.assertTrue((root / "markers" / "f1.glb").is_file())
    for engine in ("workbench", "cycles"):
        capture(engine, engine=engine, cameras=cameras)
        pngs = [(root / engine / f"f0-c{i}.png").read_bytes() for i in range(2)]
        case.assertNotEqual(pngs[0], pngs[1])
        for png in pngs:
            case.assertEqual(png[16:26], struct.pack(">IIBB", 240, 160, 8, 6))
    capture("bad-camera", error="Missing camera", cameras=["Missing"])
    capture("external", source=root / "external.blend", error="External files")
    empty = root / "camera-less.blend"
    before = sha256(empty.read_bytes()).digest()
    frames = capture("auto", source=empty, frames=[7, 9])
    case.assertEqual([f["frame"] for f in frames], [7, 9])
    for i, frame in enumerate(frames):
        case.assertIs(frame["auto_camera"], True)
        case.assertEqual(frame["cameras"], ["[Auto]"])
        case.assertTrue(any("automatic" in w for w in frame["warnings"]))
        raw = (root / "auto" / f"f{i}.glb").read_bytes()
        doc = json.loads(raw[20:20+struct.unpack_from("<I", raw, 12)[0]])
        case.assertNotIn("cameras", doc)
        case.assertFalse(any("camera" in n for n in doc["nodes"]))
    capture("absent", source=empty, cameras=["Camera"], error="Missing camera")
    for engine in ("workbench", "cycles"):
        capture("absent-" + engine, source=empty, engine=engine, error="Missing camera")
    case.assertEqual(before, sha256(empty.read_bytes()).digest())
    case.assertEqual(original, sha256(source.read_bytes()).digest())
    print("PASS", flush=True)


if __name__ == "__main__":
    if sys.argv[-1] == "--fixture":
        make_fixture()
    elif sys.argv[-1] == "--smoke":
        smoke()
    else:
        unittest.main()
