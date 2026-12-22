from __future__ import annotations

import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.character_studio.canonical_base_fixture import (
    ARCHETYPES,
    ARKIT_FIXTURE_KEYS,
    BODY_SHAPE_KEYS,
    CULL_REGIONS_24,
    HUMANOIT_GAUGES_VERTEX_OFFSET,
    TWIST_BONE_NAMES,
    build_bone_specs,
    build_canonical_base,
    build_collision_capsules,
    build_cull_atlas_metadata,
    resolve_blender_binary,
)
from scripts.pipeline_dag_cache import (
    CACHE_STAGES,
    MANIFEST_NAME,
    cache_lookup,
    cache_store,
    canonicalize_mesh_order,
    compute_stage_key,
    extract_glb_geometry,
    hash_canonical_mesh,
    main as cache_cli_main,
    quantize_coords,
)
from scripts.rig_pipeline import inspect_rig


class PipelineDagCacheTests(unittest.TestCase):
    def test_five_boundaries_hit_miss_and_invalidation(self) -> None:
        self.assertEqual(
            CACHE_STAGES,
            ("calibrated_views", "draped_raw", "retopo_solidified", "rigged_masked_morphed", "oracle_renders"),
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache_dir = root / "cache"
            inp = root / "input.bin"
            inp.write_bytes(b"initial-mesh-bytes")

            base_params = {"seed": 42, "steps": 16, "nested": {"b": 2, "a": 1.0}}
            reordered_params = {"nested": {"a": 1.0, "b": 2}, "steps": 16, "seed": 42}
            k1 = compute_stage_key("draped_raw", "1.2.0", "1.0.0", [inp], base_params)
            k2 = compute_stage_key("draped_raw", "1.2.0", "1.0.0", [inp], reordered_params)
            self.assertEqual(k1, k2)
            self.assertEqual(len(k1), 64)

            self.assertIsNone(cache_lookup(cache_dir, "draped_raw", k1))
            stored = cache_store(cache_dir, "draped_raw", k1, {"mesh.glb": b"GLB_PAYLOAD", "meta/info.json": b"{}"})
            self.assertEqual(cache_lookup(cache_dir, "draped_raw", k1), stored)
            manifest = json.loads((stored / MANIFEST_NAME).read_text(encoding="utf-8"))
            self.assertIn("mesh.glb", manifest["artifacts"])
            self.assertIn("meta/info.json", manifest["artifacts"])

            k_param = compute_stage_key("draped_raw", "1.2.0", "1.0.0", [inp], {**base_params, "seed": 43})
            self.assertNotEqual(k1, k_param)
            self.assertIsNone(cache_lookup(cache_dir, "draped_raw", k_param))

            k_tool = compute_stage_key("draped_raw", "1.3.0", "1.0.0", [inp], base_params)
            k_schema = compute_stage_key("draped_raw", "1.2.0", "2.0.0", [inp], base_params)
            k_stage = compute_stage_key("retopo_solidified", "1.2.0", "1.0.0", [inp], base_params)
            self.assertEqual(len({k1, k_tool, k_schema, k_stage}), 4)

            inp.write_bytes(b"mutated-mesh-bytes")
            k_mut = compute_stage_key("draped_raw", "1.2.0", "1.0.0", [inp], base_params)
            self.assertNotEqual(k1, k_mut)

            (stored / "mesh.glb").write_bytes(b"CORRUPTED")
            self.assertIsNone(cache_lookup(cache_dir, "draped_raw", k1))
            restored = cache_store(cache_dir, "draped_raw", k1, {"mesh.glb": b"GLB_PAYLOAD"})
            self.assertEqual(cache_lookup(cache_dir, "draped_raw", k1), restored)

    def test_rejects_invalid_stage_and_traversal_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td)
            with self.assertRaises(ValueError):
                compute_stage_key("invalid_stage", "1.0.0", "1.0.0", [], {})
            valid_key = "0" * 64
            with self.assertRaises(ValueError):
                cache_store(cache_dir, "oracle_renders", valid_key, {"../escape.bin": b"x"})
            with self.assertRaises(ValueError):
                cache_store(cache_dir, "oracle_renders", valid_key, {MANIFEST_NAME: b"x"})

    def test_quantize_and_morton_canonicalization_bit_exact(self) -> None:
        q = quantize_coords([(-0.0, 0.123456, 1.000004), (0.0, 0.123454, 0.999996)], step=1e-5)
        self.assertEqual(q[0][0], 0.0)
        self.assertNotEqual(str(q[0][0]), "-0.0")
        self.assertEqual(q[0][1], 0.12346)
        self.assertEqual(q[1][1], 0.12345)

        verts = [
            (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0),
            (0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (1.0, 1.0, 1.0), (0.0, 1.0, 1.0),
        ]
        faces = [
            (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
            (2, 3, 7, 6), (1, 2, 6, 5), (0, 4, 7, 3),
        ]
        mats = [0, 1, 0, 1, 2, 2]
        ref = canonicalize_mesh_order(verts, faces, mats)
        ref_hash = hash_canonical_mesh(verts, faces, mats)

        rng = random.Random(1337)
        for _ in range(8):
            perm = list(range(len(verts)))
            rng.shuffle(perm)
            inv = {old: new for new, old in enumerate(perm)}
            p_verts = [(verts[i][0] + rng.uniform(-1e-7, 1e-7), verts[i][1] + rng.uniform(-1e-7, 1e-7), verts[i][2] + rng.uniform(-1e-7, 1e-7)) for i in perm]
            f_order = list(range(len(faces)))
            rng.shuffle(f_order)
            p_faces = []
            p_mats = []
            for fi in f_order:
                rot = rng.randrange(4)
                remapped = [inv[v] for v in faces[fi]]
                p_faces.append(tuple(remapped[rot:] + remapped[:rot]))
                p_mats.append(mats[fi])
            cand = canonicalize_mesh_order(p_verts, p_faces, p_mats)
            self.assertEqual(cand, ref)
            self.assertEqual(hash_canonical_mesh(p_verts, p_faces, p_mats), ref_hash)

        flipped_faces = [tuple(reversed(f)) for f in faces]
        self.assertNotEqual(hash_canonical_mesh(verts, flipped_faces, mats), ref_hash)

    def test_cli_verify_determinism(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a, b = root / "a.json", root / "b.json"
            a.write_text(json.dumps({"vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]], "faces": [[0, 1, 2]]}), encoding="utf-8")
            b.write_text(json.dumps({"vertices": [[0, 1, 0], [0, 0, 0], [1, 0, 0]], "faces": [[2, 0, 1]]}), encoding="utf-8")
            self.assertEqual(cache_cli_main(["verify-determinism", "--mesh-a", str(a), "--mesh-b", str(b)]), 0)


class CanonicalBaseMetadataTests(unittest.TestCase):
    def test_module_imports_without_bpy_and_specs_complete(self) -> None:
        self.assertNotIn("bpy", sys.modules)
        self.assertEqual(len(CULL_REGIONS_24), 24)
        atlas = build_cull_atlas_metadata()
        self.assertEqual(len(atlas), 24)
        for archetype in ("stylized_anime_vrm", "realistic_mhr"):
            bones = build_bone_specs(ARCHETYPES[archetype])
            self.assertEqual(len(bones), 64)
            by_name = {b["name"]: b for b in bones}
            for tname in TWIST_BONE_NAMES:
                self.assertIn(tname, by_name)
                self.assertFalse(by_name[tname]["use_connect"])
            for unconn in ("jaw", "leftEye", "rightEye", "leftShoulder", "rightShoulder", "leftUpperArm", "rightUpperArm", "leftUpperLeg", "rightUpperLeg"):
                self.assertFalse(by_name[unconn]["use_connect"])
            capsules = build_collision_capsules(bones, ARCHETYPES[archetype])
            self.assertEqual(len(capsules), 10)


@unittest.skipUnless(resolve_blender_binary(), "Blender not found")
class CanonicalBaseLiveBlenderTests(unittest.TestCase):
    def _inspect_blend_armature(self, blend_path: Path) -> dict[str, object]:
        blender_bin = resolve_blender_binary()
        assert blender_bin is not None
        code = "\n".join([
            "import bpy, bmesh, json, sys",
            "bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])",
            "arm = bpy.data.objects['CanonicalArmature_v1']",
            "deform = [b for b in arm.data.bones if b.use_deform]",
            "twists = {b.name: b.use_connect for b in deform if 'Twist' in b.name}",
            "unconn = {n: arm.data.bones[n].use_connect for n in ('jaw','leftEye','rightEye','leftUpperArm','rightUpperArm','leftUpperLeg','rightUpperLeg')}",
            "meshes = {}",
            "for o in bpy.data.objects:",
            "    if o.type == 'MESH':",
            "        bm = bmesh.new()",
            "        bm.from_mesh(o.data)",
            "        meshes[o.name] = {'non_manifold': sum(1 for e in bm.edges if not e.is_manifold), 'non_quad': sum(1 for f in bm.faces if len(f.verts) != 4)}",
            "        bm.free()",
            "print('PROBE_JSON:' + json.dumps({'deform_count': len(deform), 'twists': twists, 'unconn': unconn, 'meshes': meshes}))",
        ])
        proc = subprocess.run([str(blender_bin), "--background", "--factory-startup", "--python-exit-code", "1", "--python-expr", code, "--", str(blend_path)], capture_output=True, text=True, check=True)
        line = next(ln for ln in proc.stdout.splitlines() if ln.startswith("PROBE_JSON:"))
        return json.loads(line.split("PROBE_JSON:", 1)[1])

    def test_both_archetypes_determinism_and_shoulder_loop_bump(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            results: dict[str, dict[str, object]] = {}
            for archetype, expected_neck in (("stylized_anime_vrm", 24), ("realistic_mhr", 32)):
                dir_a = root / f"{archetype}_run1"
                dir_b = root / f"{archetype}_run2"
                res_a = build_canonical_base(dir_a, archetype=archetype, base_version="1.0.0")
                res_b = build_canonical_base(dir_b, archetype=archetype, base_version="1.0.0")
                results[archetype] = res_a

                blend_a = dir_a / res_a["artifacts"]["blend"]
                glb_a = dir_a / res_a["artifacts"]["glb"]
                glb_b = dir_b / res_b["artifacts"]["glb"]
                self.assertTrue(blend_a.is_file())
                self.assertTrue(glb_a.is_file())
                self.assertTrue((dir_a / "canonical_domain_v1.json").is_file())

                self.assertEqual(res_a["mesh_metrics"]["non_manifold_edges"], 0)
                self.assertEqual(res_a["mesh_metrics"]["non_quad_faces"], 0)
                self.assertEqual(res_a["canonical_cage_v1"]["non_manifold_edges"], 0)
                self.assertEqual(res_a["armature"]["deform_bone_count"], 64)
                self.assertEqual(res_a["neck_seam_v1"]["ring_vertex_count"], expected_neck)
                self.assertEqual(len(res_a["neck_seam_v1"]["welded_normals"]), expected_neck)
                self.assertEqual(res_a["humanoit_adapter"]["gauges_vertex_offset"], HUMANOIT_GAUGES_VERTEX_OFFSET)
                self.assertEqual(len(res_a["humanoit_adapter"]["body"]["waist_loop_indices"]), expected_neck)
                self.assertEqual(len(res_a["collision_capsules"]), 10)
                self.assertEqual(res_a["uv_atlas_4k"]["resolution"], [4096, 4096])
                self.assertEqual(len(res_a["body_cull_regions_24"]), 24)
                self.assertTrue(all(r["face_count"] > 0 for r in res_a["body_cull_regions_24"]))
                self.assertEqual(res_a["shape_keys"]["body_customization"], list(BODY_SHAPE_KEYS))
                self.assertEqual(res_a["shape_keys"]["arkit_fixtures"], list(ARKIT_FIXTURE_KEYS))

                self.assertEqual(res_a["mesh_metrics"]["geometry_sha256"], res_b["mesh_metrics"]["geometry_sha256"])
                self.assertEqual(res_a["canonical_cage_v1"]["geometry_sha256"], res_b["canonical_cage_v1"]["geometry_sha256"])
                va, fa, ma = extract_glb_geometry(glb_a)
                vb, fb, mb = extract_glb_geometry(glb_b)
                self.assertEqual(hash_canonical_mesh(va, fa, ma), hash_canonical_mesh(vb, fb, mb))

                rig_report = inspect_rig(glb_a, engine="godot")
                self.assertTrue(rig_report["valid"], msg=str(rig_report))
                self.assertEqual(rig_report["errors"], [])
                self.assertEqual(rig_report["summary"]["skins"][0]["bones"], 64)
                self.assertEqual(rig_report["summary"]["morph_targets_named"], 9)

                probe = self._inspect_blend_armature(blend_a)
                self.assertEqual(probe["deform_count"], 64)
                self.assertEqual(len(probe["twists"]), 8)
                self.assertTrue(all(v is False for v in probe["twists"].values()))
                self.assertTrue(all(v is False for v in probe["unconn"].values()))
                for mstats in probe["meshes"].values():
                    self.assertEqual(mstats["non_manifold"], 0)
                    self.assertEqual(mstats["non_quad"], 0)

            self.assertLess(results["stylized_anime_vrm"]["mesh_metrics"]["tri_count"], 12000)
            self.assertGreater(
                results["realistic_mhr"]["mesh_metrics"]["face_count"],
                results["stylized_anime_vrm"]["mesh_metrics"]["face_count"],
            )

            bump_dir = root / "anime_v110"
            res_v11 = build_canonical_base(bump_dir, archetype="stylized_anime_vrm", base_version="1.1.0", bump_shoulder_loops=True)
            self.assertEqual(res_v11["mesh_metrics"]["non_manifold_edges"], 0)
            self.assertEqual(res_v11["mesh_metrics"]["face_count"], results["stylized_anime_vrm"]["mesh_metrics"]["face_count"] + 32)
            self.assertEqual(res_v11["neck_seam_v1"]["ring_vertex_count"], 24)
            self.assertEqual(
                res_v11["canonical_cage_v1"]["geometry_sha256"],
                results["stylized_anime_vrm"]["canonical_cage_v1"]["geometry_sha256"],
            )


if __name__ == "__main__":
    unittest.main()
