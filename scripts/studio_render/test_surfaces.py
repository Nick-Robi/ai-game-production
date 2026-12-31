from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from unittest import TestCase

from scripts.studio_render import inventory, preview, surface_metrics

HERE = Path(__file__).resolve().parent
SOURCES = {"atelier_maps.py", "atelier.py", "preview.py", "blend_capture.py", "blend_geometry.py",
           "blend_materials.py", "blend_images.py", "surface_check.py", "surface_metrics.py"}


class MaterialContract(TestCase):
    def test_opt_in(self):
        for source in ("studio.blend", "snapshot.glb"):
            self.assertFalse(preview.parse([source]).materials)
            args = preview.parse([source,"--materials"])
            self.assertTrue(args.materials)
            self.assertEqual(args.passes, ["lit"])
            with self.assertRaisesRegex(ValueError, "Rust CPU"):
                preview.parse([source,"--materials","--gpu"])
        for engine in ("cycles","workbench"):
            with self.assertRaisesRegex(ValueError, "Rust CPU"):
                preview.parse(["studio.blend","--engine",engine,"--materials"])

    def test_observed_contract(self):
        matrix = inventory.read(inventory.MATRIX)
        inventory.validate(matrix)
        self.assertEqual(matrix["material_revision"], 1)
        self.assertEqual(inventory.PREVIEWS["packed Principled materials"], "guarded")
        for where in ("cpu","gpu"):
            schema = matrix["native_signatures"][where]["load"]
            self.assertEqual(schema["keys"], ["materials", "path"])
            self.assertEqual(schema["required"], ["path"])
            schema["keys"].remove("materials")
            with self.assertRaisesRegex(ValueError, "material load"):
                inventory.validate(matrix)
            schema["keys"].insert(0,"materials")
        matrix.pop("material_revision")
        with self.assertRaisesRegex(ValueError, "material contract"):
            inventory.validate(matrix)


class SurfaceEvidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = inventory.read(HERE/"surface_evidence.json")
        cls.checks = cls.data["checks"]
        cls.jobs = cls.data["jobs"]

    def test_provenance(self):
        self.assertEqual((self.data["schema"],self.data["status"]),(1,"PASS"))
        self.assertEqual(set(self.data["scripts"]), SOURCES)
        for name, value in self.data["scripts"].items():
            self.assertEqual(sha256((HERE/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest(),value,name)
        matrix = inventory.read(inventory.MATRIX)
        legacy = inventory.read(HERE/"preview_evidence.json")
        self.assertEqual(self.data["profiles"], legacy["profiles"])
        for where in ("cpu","gpu"):
            signatures = {k:v["schema_sha256"] for k,v in matrix["native_signatures"][where].items()}
            self.assertEqual(self.data["profiles"][where]["signatures"], signatures)
        for scene, ref in (("chart","chart_ref"),("meter","meter_ref"),("slope","slope_ref"),
                           ("receiver","cycles"),("receiver","legacy")):
            a,b = self.jobs[scene],self.jobs[ref]
            self.assertTrue(a["settings"]["materials"])
            self.assertNotIn("materials", b["settings"])
            self.assertEqual(a["source"], b["source"])
            self.assertNotEqual(a["report_sha256"], b["report_sha256"])
            self.assertEqual(a["engine"],"rust")
            self.assertEqual(b["engine"],"rust" if ref=="legacy" else "cycles")
            for key in ("width","height","cameras","frames"):
                self.assertEqual(a["settings"][key], b["settings"][key])
            self.assertEqual(tuple(a["settings"][k] for k in ("width","height")),surface_metrics.SIZES[scene])
            self.assertEqual(len(a["frames"]),len(b["frames"]))
            for i,j in zip(a["frames"], b["frames"], strict=True):
                self.assertEqual((i["frame"],i["cameras"]),(j["frame"],j["cameras"]))
                self.assertEqual(i["evaluation"],"RENDER")
                self.assertEqual(j["evaluation"],"RENDER" if ref=="legacy" else "CYCLES")
                self.assertEqual(len(i["images"]),len(i["cameras"])*len(a["settings"]["passes"]))
                self.assertTrue(all(k["backend"]=="cpu" and k["render_ms"]>0 for k in i["images"]))

    def test_map_sampling(self):
        chart = self.checks["chart"]
        self.assertGreater(chart["samples"],80000)
        self.assertGreaterEqual(chart["cells"],90)
        self.assertGreaterEqual(chart["iou"],.98)
        for kind in ("flat","emission","cycles"):
            self.assertGreaterEqual(chart[kind]["match"],.98)
        maps = self.checks["embedded"]
        self.assertEqual((maps["images"],maps["textures"]),(12,12))
        self.assertEqual(len(maps["max_byte_error"]),13)
        self.assertLessEqual(max(maps["max_byte_error"].values()),1)
        alpine = self.checks["alpine"]
        self.assertIn("--materials",alpine["default_error"])
        self.assertEqual(alpine["triangles"],467237)
        self.assertGreater(alpine["changed"],1000)
        self.assertEqual(alpine["source"],inventory.read(HERE/"world_evidence.json")["controls"]["texture"]["sha256"])

    def test_lighting(self):
        lamps = self.checks["meter"]
        self.assertEqual(set(lamps),{"sun","ambient","point","area","spot"})
        self.assertEqual(len({tuple(p["lit"]) for p in lamps.values()}),5)
        for label, row in lamps.items():
            self.assertLess(max(row["expected"]),255)
            for a,b in zip(row["cycles_25x25_median"],row["lit"],strict=True):
                self.assertLessEqual(abs(a-b),8,label)
            for key in ("lit","shadowed"):
                for actual, target in zip(row[key],row["expected"],strict=True):
                    self.assertLessEqual(abs(actual-target),4,label)
        slope = self.checks["slope"]
        for name in ("lit","cycles"):
            self.assertGreaterEqual(slope[name][0]-slope[name][1],35)
        for a,b in zip(slope["lit"],slope["cycles"],strict=True):
            self.assertLessEqual(abs(a-b),12)
        mask = self.checks["cutout"]
        self.assertEqual((mask["opaque"],mask["holes"],mask["unblocked_max"]),(16,20,0))
        self.assertGreater(mask["min_drop"],20)

    def test_scene(self):
        captures = self.jobs["receiver"]["frames"]
        self.assertEqual([f["frame"] for f in captures],[1,24])
        self.assertEqual(len({im["sha256"] for f in captures for im in f["images"]}),12)
        self.assertTrue(self.checks["mesh_check"].startswith("gltfpack "))
        for f in captures:
            self.assertEqual(f["cameras"],["Receiver","Tuner"])
            self.assertEqual([f[k] for k in ("lights","image_count","texture_count")],[3,12,12])
            self.assertGreater(f["triangles"],80000)
            self.assertGreater(f["mesh_nodes"],100)
        rows = self.checks["receiver"]
        self.assertEqual([(r["frame"],r["camera"]) for r in rows],[(1,0),(1,1),(24,0),(24,1)])
        for row in rows:
            self.assertGreaterEqual(row["iou"],.98)
            self.assertTrue(.002 < row["fraction_shadowed"] < .99)
            for mode in ("materials","viewport"):
                self.assertGreater(row[mode]["visible_rgb_mae"],0)
        tests = self.checks["controls"]
        self.assertEqual(tests["identical_replay"],[im["sha256"] for im in captures[0]["images"] if im["camera"]==0])
        self.assertEqual(tests["changed"],["f0-c0-lit.png","f0-c0-shadowed.png"])
        changes = tests["responses"]
        self.assertEqual(set(changes),{"green","blue","metal","roughness","emission","normal","area"})
        self.assertEqual(len({r["digest"] for r in changes.values()}),7)
        self.assertTrue(all(r["pixels"]>50 for r in changes.values()))
        motion = self.checks["motion"]
        self.assertEqual(motion["channels"],2)
        self.assertEqual(len(set(motion["images"])),3)
        self.assertEqual(motion["images"][::2],[next(im["sha256"] for im in f["images"]
                         if im["camera"]==1 and im["pass"]=="shadowed") for f in captures])

    def test_resident_batches(self):
        stats = self.checks["timing"]
        self.assertGreater(stats["import_ms"],0)
        times = sorted(r["wall_ms"] for r in stats["warm"])
        self.assertGreaterEqual(len(times),6)
        self.assertEqual(stats["two_views"]["median_ms"],median(times))
        self.assertEqual(stats["two_views"]["p95_ms"],times[ceil(.95*len(times))-1])
        files = set()
        for row in [stats["first"],*stats["warm"]]:
            self.assertEqual([im["camera"] for im in row["images"]],[0,1])
            for im in row["images"]:
                self.assertNotIn(im["output"],files)
                files.add(im["output"])
                self.assertGreater(min(im["render_ms"],im["encode_ms"]),0)
