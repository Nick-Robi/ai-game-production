import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import asset_kit_retarget as akr
from scripts import asset_pipeline as ap
from scripts.test_visual_pipeline import _write_png


def _pack_glb(doc: dict, bin_bytes: bytes = b"") -> bytes:
    json_raw = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    while len(json_raw) % 4 != 0:
        json_raw += b" "
    bin_raw = bytes(bin_bytes)
    while len(bin_raw) % 4 != 0:
        bin_raw += b"\x00"
    chunks = struct.pack("<II", len(json_raw), 0x4E4F534A) + json_raw
    if bin_raw:
        chunks += struct.pack("<II", len(bin_raw), 0x004E4942) + bin_raw
    total_len = 12 + len(chunks)
    return struct.pack("<III", 0x46546C67, 2, total_len) + chunks


def _build_rigged_glb(
    bone_names: list[str],
    *,
    clip_name: str | None = "Walk-loop",
    root_displacement_z: float = 0.8,
    foot_slide_x: float = 0.0,
    vrm_extension: dict | None = None,
    arkit52: bool = False,
) -> bytes:
    buf = bytearray()

    def add_view(data: bytes) -> tuple[int, int]:
        while len(buf) % 4 != 0:
            buf.append(0)
        off = len(buf)
        buf.extend(data)
        return off, len(data)

    pos_off, pos_len = add_view(struct.pack("<9f", -0.5, 0.0, -0.5, 0.5, 0.0, -0.5, 0.0, 1.8, 0.5))
    jnt_off, jnt_len = add_view(struct.pack("<12B", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
    wgt_off, wgt_len = add_view(struct.pack("<12f", 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0))
    idx_off, idx_len = add_view(struct.pack("<3H", 0, 1, 2))
    ident_mat = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    ibm_off, ibm_len = add_view(struct.pack(f"<{16 * len(bone_names)}f", *(ident_mat * len(bone_names))))

    buffer_views = [
        {"buffer": 0, "byteOffset": pos_off, "byteLength": pos_len},
        {"buffer": 0, "byteOffset": jnt_off, "byteLength": jnt_len},
        {"buffer": 0, "byteOffset": wgt_off, "byteLength": wgt_len},
        {"buffer": 0, "byteOffset": idx_off, "byteLength": idx_len},
        {"buffer": 0, "byteOffset": ibm_off, "byteLength": ibm_len},
    ]
    accessors = [
        {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [-0.5, 0.0, -0.5], "max": [0.5, 1.8, 0.5]},
        {"bufferView": 1, "componentType": 5121, "count": 3, "type": "VEC4"},
        {"bufferView": 2, "componentType": 5126, "count": 3, "type": "VEC4"},
        {"bufferView": 3, "componentType": 5123, "count": 3, "type": "SCALAR"},
        {"bufferView": 4, "componentType": 5126, "count": len(bone_names), "type": "MAT4"},
    ]

    nodes: list[dict] = [{"name": "CharacterMesh", "mesh": 0, "skin": 0}]
    for i, bname in enumerate(bone_names):
        nd: dict = {"name": bname}
        if i + 1 < len(bone_names):
            nd["children"] = [1 + i + 1]
        nodes.append(nd)
    joint_indices = list(range(1, 1 + len(bone_names)))

    mesh_obj: dict = {
        "name": "CharMesh",
        "primitives": [{"attributes": {"POSITION": 0, "JOINTS_0": 1, "WEIGHTS_0": 2}, "indices": 3}],
    }
    if arkit52:
        from scripts.test_rig_pipeline import _ARKIT_SHAPES
        mesh_obj["extras"] = {"targetNames": list(_ARKIT_SHAPES)}

    animations: list[dict] = []
    if clip_name:
        t_off, t_len = add_view(struct.pack("<3f", 0.0, 0.5, 1.0))
        tr_off, tr_len = add_view(struct.pack("<9f", 0.0, 0.0, 0.0, 0.0, 0.0, root_displacement_z * 0.5, 0.0, 0.0, root_displacement_z))
        buffer_views.extend([
            {"buffer": 0, "byteOffset": t_off, "byteLength": t_len},
            {"buffer": 0, "byteOffset": tr_off, "byteLength": tr_len},
        ])
        t_acc = len(accessors)
        tr_acc = t_acc + 1
        accessors.extend([
            {"bufferView": len(buffer_views) - 2, "componentType": 5126, "count": 3, "type": "SCALAR", "min": [0.0], "max": [1.0]},
            {"bufferView": len(buffer_views) - 1, "componentType": 5126, "count": 3, "type": "VEC3"},
        ])
        channels = [{"sampler": 0, "target": {"node": 1, "path": "translation"}}]
        samplers = [{"input": t_acc, "output": tr_acc, "interpolation": "LINEAR"}]
        if foot_slide_x > 0.0:
            foot_idx = next((1 + idx for idx, bn in enumerate(bone_names) if "foot" in bn.lower()), None)
            if foot_idx is not None:
                f_off, f_len = add_view(struct.pack("<9f", 0.0, 0.01, 0.0, foot_slide_x, 0.01, 0.0, foot_slide_x * 2, 0.01, 0.0))
                buffer_views.append({"buffer": 0, "byteOffset": f_off, "byteLength": f_len})
                f_acc = len(accessors)
                accessors.append({"bufferView": len(buffer_views) - 1, "componentType": 5126, "count": 3, "type": "VEC3"})
                samplers.append({"input": t_acc, "output": f_acc, "interpolation": "LINEAR"})
                channels.append({"sampler": 1, "target": {"node": foot_idx, "path": "translation"}})
        animations.append({"name": clip_name, "samplers": samplers, "channels": channels})

    doc: dict = {
        "asset": {"version": "2.0"},
        "scenes": [{"nodes": [0, 1]}],
        "nodes": nodes,
        "meshes": [mesh_obj],
        "skins": [{"joints": joint_indices, "inverseBindMatrices": 4}],
        "animations": animations,
        "bufferViews": buffer_views,
        "accessors": accessors,
        "buffers": [{"byteLength": len(buf)}],
    }
    if vrm_extension:
        doc["extensions"] = vrm_extension
        doc["extensionsUsed"] = list(vrm_extension.keys())
    return _pack_glb(doc, bytes(buf))


def _build_box_glb(width: float, height: float, depth: float, *, y_offset: float = 0.0) -> bytes:
    verts = struct.pack(
        "<9f",
        -width / 2.0, y_offset, -depth / 2.0,
        width / 2.0, y_offset, depth / 2.0,
        0.0, y_offset + height, 0.0,
    )
    doc = {
        "asset": {"version": "2.0"},
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "Piece", "mesh": 0}],
        "meshes": [{"name": "Piece", "primitives": [{"attributes": {"POSITION": 0}}]}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(verts)}],
        "accessors": [{
            "bufferView": 0,
            "componentType": 5126,
            "count": 3,
            "type": "VEC3",
            "min": [-width / 2.0, y_offset, -depth / 2.0],
            "max": [width / 2.0, y_offset + height, depth / 2.0],
        }],
        "buffers": [{"byteLength": len(verts)}],
    }
    return _pack_glb(doc, verts)


class AssetPipelineTests(unittest.TestCase):
    def test_five_tier_spdx_gate(self) -> None:
        self.assertEqual(ap.classify_license("CC0-1.0").tier, 1)
        self.assertTrue(ap.classify_license("CC0-1.0").allowed)
        self.assertFalse(ap.classify_license("CC0-1.0").requires_attribution)

        self.assertEqual(ap.classify_license("MIT").tier, 2)
        self.assertTrue(ap.classify_license("MIT").allowed)
        self.assertTrue(ap.classify_license("MIT").requires_attribution)

        sonniss = ap.classify_license("LicenseRef-Sonniss-GDC-RoyaltyFree")
        self.assertEqual(sonniss.tier, 3)
        self.assertTrue(sonniss.allowed)
        self.assertEqual(sonniss.redistribution_scope, "compiled_game_only")

        ccby_open = ap.classify_license("CC-BY-4.0", console_safe=False)
        self.assertEqual(ccby_open.tier, 4)
        self.assertTrue(ccby_open.allowed)

        ccby_console = ap.classify_license("CC-BY-4.0", console_safe=True)
        self.assertEqual(ccby_console.tier, 4)
        self.assertFalse(ccby_console.allowed)

        for blocked in (
            "CC-BY-NC-4.0",
            "CC-BY-ND-4.0",
            "CC-BY-SA-4.0",
            "GPL-3.0-only",
            "AGPL-3.0",
            "CC-Sampling-Plus-1.0",
            "LicenseRef-BBC-RemArc",
            "Patch-License",
            "",
            "Proprietary-Unknown",
        ):
            decision = ap.classify_license(blocked)
            self.assertFalse(decision.allowed, f"Expected {blocked!r} to be blocked")
            self.assertEqual(decision.tier, 5)

    def test_engine_naming_and_stage_paths(self) -> None:
        self.assertEqual(ap.format_asset_name("crate-wood-01", "godot", "model"), "crate_wood_01")
        self.assertEqual(ap.format_asset_name("crate-wood-01", "unity", "model"), "CrateWood01")
        self.assertEqual(ap.format_asset_name("crate-wood-01", "unreal", "model"), "SM_CrateWood01")
        self.assertEqual(ap.format_asset_name("SM_CrateWood01", "unreal", "model"), "SM_CrateWood01")

    def test_ingest_local_copy_cross_engine_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_glb = root / "downloads" / "crate.glb"
            src_glb.parent.mkdir(parents=True)
            src_glb.write_bytes(b"glTF-binary-sample-bytes")

            entry = ap.ingest_local_asset(
                src_glb,
                project_root=root,
                engine="godot",
                asset_id="kenney:crate_01",
                asset_type="model",
                spdx_license="CC0-1.0",
                author="Kenney",
                source_url="https://kenney.nl",
            )
            self.assertEqual(entry["spdx_license"], "CC0-1.0")
            godot_file = root / "game/assets/models/crate_01/crate.glb"
            self.assertTrue(godot_file.is_file())
            self.assertTrue((godot_file.parent / ".asset_import.json").is_file())

            unity_copy = ap.copy_asset(
                "kenney:crate_01",
                project_root=root,
                engine="unity",
                target_name="CrateRuined01",
            )
            self.assertTrue((root / unity_copy["files"][0]["path"]).is_file())
            self.assertEqual(
                unity_copy["files"][0]["path"],
                "game/unity/Assets/ThirdParty/Local/Models/CrateRuined01/CrateRuined01.glb",
            )
            self.assertFalse((root / "Assets").exists())

            ue_copy = ap.copy_asset(
                "kenney:crate_01",
                project_root=root,
                engine="unreal",
                target_name="CrateRuined01",
            )
            self.assertTrue((root / ue_copy["files"][0]["path"]).is_file())
            self.assertEqual(
                ue_copy["files"][0]["path"],
                "game/unreal/Content/ThirdParty/Local/Models/SM_CrateRuined01/SM_CrateRuined01.glb",
            )
            self.assertFalse((root / "Content").exists())

            self.assertEqual(ap.verify_manifest(root), [])

            leak = root / "game/assets/models/untracked.glb"
            leak.write_bytes(b"rogue")
            errors = ap.verify_manifest(root)
            self.assertTrue(any("Untracked file" in e for e in errors))
            leak.unlink()

            godot_file.write_bytes(b"tampered-bytes")
            errors = ap.verify_manifest(root)
            self.assertTrue(any("SHA-256 drift" in e for e in errors))

    def test_zip_normal_map_engine_filtering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mat_zip = root / "Brick01_1K-PNG.zip"
            with zipfile.ZipFile(mat_zip, "w") as zf:
                zf.writestr("Brick01_1K-PNG_Color.png", b"color")
                zf.writestr("Brick01_1K-PNG_NormalGL.png", b"opengl-normal")
                zf.writestr("Brick01_1K-PNG_NormalDX.png", b"directx-normal")

            ap.ingest_local_asset(
                mat_zip,
                project_root=root,
                engine="godot",
                asset_id="ambientcg:Brick01",
                asset_type="material",
                spdx_license="CC0-1.0",
                author="ambientCG",
                source_url="https://ambientcg.com",
            )
            godot_dir = root / "game/assets/materials/brick01"
            self.assertTrue((godot_dir / "Brick01_1K-PNG_NormalGL.png").is_file())
            self.assertFalse((godot_dir / "Brick01_1K-PNG_NormalDX.png").is_file())

            ap.copy_asset("ambientcg:Brick01", project_root=root, engine="unreal")
            ue_dir = root / "game/unreal/Content/ThirdParty/Local/Materials/M_Brick01"
            self.assertTrue((ue_dir / "Brick01_1K-PNG_NormalDX.png").is_file())
            self.assertFalse((ue_dir / "Brick01_1K-PNG_NormalGL.png").is_file())

    def test_mocked_patch_fetch_enforces_hash_ai_and_console_gates(self) -> None:
        payload = b"sample-glb-payload"
        good_sha = hashlib.sha256(payload).hexdigest()
        mock_detail = {
            "id": "kenney:barrel",
            "type": "model",
            "title": "Wooden Barrel",
            "source": {"id": "kenney", "name": "Kenney", "url": "https://kenney.nl"},
            "creators": ["Kenney"],
            "license": {"spdx": "CC-BY-4.0"},
            "credit": "Wooden Barrel by Kenney (CC-BY-4.0)",
            "ai": True,
            "ai_model": "TRELLIS.2",
            "variants": [
                {
                    "name": "web",
                    "files": [
                        {
                            "name": "barrel.glb",
                            "url": "https://assets.patchusercontent.com/sha256/mock/barrel.glb",
                            "sha256": good_sha,
                        }
                    ],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(ap, "http_get_json", return_value=mock_detail), patch.object(
                ap, "http_request_bytes", return_value=payload
            ):
                with self.assertRaisesRegex(ValueError, "--console-safe"):
                    ap.fetch_patch_asset("kenney:barrel", project_root=root, engine="unreal", console_safe=True, allow_ai=True)
                with self.assertRaisesRegex(ValueError, "flagged ai=true"):
                    ap.fetch_patch_asset("kenney:barrel", project_root=root, engine="unreal", allow_ai=False)
                entry = ap.fetch_patch_asset("kenney:barrel", project_root=root, engine="unreal", allow_ai=True)
                self.assertEqual(entry["raw_sha256"], good_sha)
                notices = (root / "game/THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
                self.assertIn("kenney:barrel", notices)
                self.assertEqual(ap.verify_manifest(root, allow_ai=True), [])
                self.assertTrue(ap.verify_manifest(root, allow_ai=False))

    def test_bug03_sidecars_first_party_and_local_ai_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "gen" / "hero_prop.glb"
            src.parent.mkdir(parents=True)
            src.write_bytes(b"trellis2-glb-bytes")
            with self.assertRaises(ValueError):
                ap.ingest_local_asset(src, project_root=root, engine="godot", asset_id="studio:bad_gen", asset_type="model", spdx_license="LicenseRef-Studio-AI-Generated", author="Studio AI Pipeline", source_url="local://comfyui", ai_generated=True, generator_model="FLUX.1 Kontext [dev]")
            entry = ap.ingest_local_asset(src, project_root=root, engine="godot", asset_id="studio:hero_prop_01", asset_type="model", spdx_license="LicenseRef-Studio-AI-Generated", author="Studio AI Pipeline", source_url="local://trellis2", ai_generated=True, generator_model="TRELLIS.2", trademark_or_rfn_notes="Original silhouette, zero third-party marks.")
            self.assertTrue(entry["ai_generated"])
            self.assertEqual(entry["generator_model"], "TRELLIS.2")
            self.assertEqual(len(entry["license_snapshot_sha256"]), 64)
            self.assertIn("zero third-party marks", entry["trademark_or_rfn_notes"])
            (root / "game/assets/models/hero_prop_01/hero_prop.glb.import").write_text("[remap]\n", encoding="utf-8")
            (root / "game/assets/models/hero_prop_01/hero_prop.glb.uid").write_text("uid://abc\n", encoding="utf-8")
            orig_dir = root / "game/assets/original/characters"
            orig_dir.mkdir(parents=True)
            (orig_dir / "hero_rig.glb").write_bytes(b"first-party-original")
            self.assertEqual(ap.verify_manifest(root, studio_mode="ai_first_autonomous"), [])
            self.assertEqual(ap.verify_manifest(root, allow_ai=True), [])
            self.assertTrue(any("ai_generated=true" in e for e in ap.verify_manifest(root, studio_mode="human_only", allow_ai=True)))
            with self.assertRaises(ValueError):
                ap.ingest_local_asset(src, project_root=root, engine="godot", asset_id="studio:bad_voice", asset_type="audio", spdx_license="LicenseRef-Studio-AI-Generated", author="Studio", source_url="local://voice", ai_generated=False, generator_model="Hume Octave")
            gltf_pack = root / "gltf_pack"
            (gltf_pack / "textures").mkdir(parents=True)
            (gltf_pack / "prop.gltf").write_text('{"asset":{"version":"2.0"}}', encoding="utf-8")
            (gltf_pack / "textures/albedo.png").write_bytes(b"png")
            ap.ingest_local_asset(gltf_pack, project_root=root, engine="godot", asset_id="studio:prop_gltf", asset_type="model", spdx_license="CC0-1.0", author="Studio", source_url="local://gltf")
            self.assertTrue((root / "game/assets/models/prop_gltf/textures/albedo.png").is_file())

    def test_ticket10_seed_c2pa_pickle_reject_and_empty_generator_model(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "gen.glb"
            src.write_bytes(_build_box_glb(1.0, 1.0, 1.0))

            for bad_ext in (".pkl", ".pickle", ".ckpt", ".pt", ".pth"):
                bad_f = root / f"weights{bad_ext}"
                bad_f.write_bytes(b"pickle-bytes")
                with self.assertRaises(ValueError):
                    ap.ingest_local_asset(
                        bad_f, project_root=root, engine="godot", asset_id="studio:bad_pkl",
                        asset_type="model", spdx_license="CC0-1.0", author="a", source_url="local://p",
                    )

            bad_zip = root / "sneaky.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("model.glb", b"ok")
                zf.writestr("exploit.ckpt", b"pickle")
            with self.assertRaises(ValueError):
                ap.ingest_local_asset(
                    bad_zip, project_root=root, engine="godot", asset_id="studio:bad_zip",
                    asset_type="model", spdx_license="CC0-1.0", author="a", source_url="local://z",
                )

            entry = ap.ingest_local_asset(
                src,
                project_root=root,
                engine="godot",
                asset_id="studio:seeded_prop",
                asset_type="model",
                spdx_license="LicenseRef-Studio-AI-Generated",
                author="Studio AI",
                source_url="local://trellis",
                ai_generated=True,
                generator_model="TRELLIS.2",
                seed=1337,
                c2pa="urn:c2pa:sha256:abcdef123456",
            )
            self.assertEqual(entry["seed"], 1337)
            self.assertEqual(entry["c2pa"], "urn:c2pa:sha256:abcdef123456")
            sidecar = json.loads((root / "game/assets/models/seeded_prop/.asset_import.json").read_text(encoding="utf-8"))
            self.assertEqual(sidecar["notes"]["seed"], 1337)
            self.assertEqual(sidecar["notes"]["c2pa"], "urn:c2pa:sha256:abcdef123456")
            self.assertEqual(ap.verify_manifest(root, studio_mode="ai_first_autonomous"), [])

            ap.ingest_local_asset(
                src,
                project_root=root,
                engine="godot",
                asset_id="studio:missing_model",
                asset_type="model",
                spdx_license="LicenseRef-Studio-AI-Generated",
                author="Studio AI",
                source_url="local://unknown",
                ai_generated=True,
                generator_model="",
            )
            errs = ap.verify_manifest(root, studio_mode="ai_first_autonomous")
            self.assertTrue(any("requires non-empty generator_model" in e for e in errs), errs)

    def test_addon1_capability_search_providers_rig_ingest_retarget_kit_style_and_catalog(self) -> None:
        rigged_humanoids = ap.filter_candidates(
            ap.search_curated_packs(""), rigged=True, animated=True, humanoid=True, category="character"
        )
        self.assertGreaterEqual(len(rigged_humanoids), 3)
        self.assertTrue(all(c.bone_count and c.clips for c in rigged_humanoids))

        mod_kits = ap.filter_candidates(ap.search_curated_packs(""), modular_kit=True, category="building")
        self.assertGreaterEqual(len(mod_kits), 3)
        self.assertTrue(all(c.kit_grid_m in (1.0, 2.0, 4.0) for c in mod_kits))

        si_mock = {
            "response": {
                "rows": [
                    {"id": "si_cc0", "title": "Ancient Statue", "content": {"descriptiveNonRepeating": {"metadata_usage": {"access": "CC0"}}}},
                    {"id": "si_nc", "title": "Restricted Scan", "content": {"descriptiveNonRepeating": {"metadata_usage": {"access": "Not determined"}}}},
                ]
            }
        }
        with patch.object(ap, "http_get_json", return_value=si_mock):
            si_hits = ap.search_smithsonian("statue")
            self.assertEqual([h.asset_id for h in si_hits], ["smithsonian:si_cc0"])

        sf_mock = {
            "results": [
                {"uid": "u1", "name": "Genshin Impact Ripped Character", "user": {"username": "ripper"}, "license": {"slug": "cc0"}, "animationCount": 1},
                {"uid": "u2", "name": "Original Medieval Guard", "user": {"username": "artist"}, "license": {"slug": "cc0"}, "animationCount": 3, "faceCount": 4200},
            ]
        }
        with patch.object(ap, "http_get_json", return_value=sf_mock):
            sf_hits = ap.search_sketchfab("guard", api_key="mock_token")
            self.assertEqual([h.asset_id for h in sf_hits], ["sketchfab:u2"])
            self.assertTrue(sf_hits[0].animated)
            self.assertTrue(sf_hits[0].extra["requires_human_ripped_ip_review"])

        humanoid_bones = [
            "Hips", "Spine", "Chest", "Head",
            "LeftUpperArm", "LeftLowerArm", "LeftHand",
            "RightUpperArm", "RightLowerArm", "RightHand",
            "LeftUpperLeg", "LeftLowerLeg", "LeftFoot",
            "RightUpperLeg", "RightLowerLeg", "RightFoot",
        ]
        mixamo_bones = [f"mixamorig:{b}" for b in humanoid_bones]
        creature_bones = ["Root", "Spine", "HindLeg_L", "HindLeg_R", "Wing_L", "Wing_R", "Tail_03"]

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            npc_glb = root / "npc_hero.glb"
            npc_glb.write_bytes(_build_rigged_glb(humanoid_bones, clip_name="Idle-loop", root_displacement_z=0.0, arkit52=True))
            anim_lib_glb = root / "quaternius_ual.glb"
            anim_lib_glb.write_bytes(_build_rigged_glb(mixamo_bones, clip_name="Walk-loop", root_displacement_z=1.2))
            slide_glb = root / "bad_slide.glb"
            slide_glb.write_bytes(_build_rigged_glb(humanoid_bones, clip_name="SlideWalk", foot_slide_x=0.08))
            creature_glb = root / "dragon.glb"
            creature_glb.write_bytes(_build_rigged_glb(creature_bones, clip_name="Fly-loop"))

            npc_entry = ap.ingest_local_asset(
                npc_glb,
                project_root=root,
                engine="godot",
                asset_id="kaykit:knight_npc",
                asset_type="model",
                spdx_license="CC0-1.0",
                author="KayKit",
                source_url="https://kaylousberg.itch.io",
                tags=["knight", "humanoid"],
                strict_rig=True,
            )
            self.assertTrue(npc_entry["rigged"])
            self.assertTrue(npc_entry["animated"])
            self.assertTrue(npc_entry["humanoid"])
            self.assertTrue(npc_entry["rig_animation"]["arkit52_present"])
            self.assertTrue(npc_entry["rig_animation"]["rig_validation"]["valid"])
            self.assertEqual(npc_entry["rig_animation"]["clips"][0]["name"], "Idle-loop")
            self.assertTrue(npc_entry["rig_animation"]["clips"][0]["loop_hint"])

            script_out = root / "retarget.py"
            rt_ok = akr.retarget_animation_library(
                npc_glb, anim_lib_glb, root / "npc_retargeted.glb",
                engine="godot", execute=False, emit_script_path=script_out,
            )
            self.assertTrue(rt_ok["valid"], rt_ok.get("errors"))
            self.assertGreaterEqual(len(rt_ok["paired_bone_map"]), 12)
            self.assertTrue(script_out.is_file())
            script_txt = script_out.read_text(encoding="utf-8")
            self.assertIn("pose.bones", script_txt)
            self.assertIn("delta_world_q", script_txt)
            self.assertIn("hips_scale", script_txt)
            self.assertIn("action_slot", script_txt)

            fs_bad = akr.validate_foot_slide_and_root_motion(slide_glb)
            self.assertFalse(fs_bad["valid"])
            self.assertIn("foot-slide", "\n".join(fs_bad["errors"]))

            rt_creature = akr.retarget_animation_library(creature_glb, anim_lib_glb, root / "bad_out.glb", engine="godot")
            self.assertFalse(rt_creature["valid"])
            self.assertEqual(rt_creature["target_profile"], "non_humanoid_creature")
            self.assertIn("non-humanoid", "\n".join(rt_creature["errors"]))

            kit_dir = root / "medieval_kit"
            kit_dir.mkdir()
            (kit_dir / "wall_2m.glb").write_bytes(_build_box_glb(2.0, 3.0, 0.5, y_offset=0.0))
            (kit_dir / "floor_2m.glb").write_bytes(_build_box_glb(2.0, 0.25, 2.0, y_offset=0.25))
            kit_script = root / "kit_norm.py"
            kit_res = akr.normalize_modular_kit(
                kit_dir, kit_name="medieval_village", project_root=root, engine="godot",
                grid_m=2.0, emit_script_path=kit_script,
            )
            self.assertTrue(kit_res["valid"], kit_res["errors"])
            self.assertEqual(kit_res["grid_m"], 2.0)
            self.assertEqual(kit_res["piece_count"], 2)
            self.assertTrue((root / "game/assets/kit_catalog.json").is_file())
            self.assertIn("-colonly", kit_script.read_text(encoding="utf-8"))

            raw_tex = root / "raw_albedo.png"
            norm_tex = root / "norm_albedo.png"
            _write_png(raw_tex, 64, 64, [[(5, 5, 5, 255) if x < 32 else (255, 255, 255, 255) for x in range(64)] for _ in range(64)])
            style_res = akr.normalize_style_to_m0(
                raw_tex, norm_tex,
                m0_reference={"palette_hex": ["#4A5D4E", "#C8B89A"], "target_texel_density_px_per_m": 64},
                strength=0.9,
                surface_extent_m=1.0,
            )
            self.assertTrue(style_res["valid"], style_res["errors"])
            self.assertEqual(style_res["metrics"]["pbr_out_of_bounds_pixels_fixed"], 64 * 64)
            from scripts.visual_pipeline import audit_image
            self.assertTrue(audit_image(norm_tex, check_pbr_albedo=True)["valid"])

            cat = akr.build_local_asset_catalog(root)
            self.assertEqual(cat["asset_count"], 1)
            self.assertEqual(cat["kit_count"], 1)
            q_hits = akr.query_local_asset_catalog(root, category="character", rigged=True, animated=True, humanoid=True, engine="godot")
            self.assertEqual([h["asset_id"] for h in q_hits], ["kaykit:knight_npc"])
            self.assertEqual(ap.verify_manifest(root), [])

    def test_addon2_hoyoverse_rip_redlist_vrm0_vrm1_and_vn3_ucl_vroid_sidecars(self) -> None:
        humanoid_bones = [
            "Hips", "Spine", "Head",
            "LeftUpperArm", "RightUpperArm",
            "LeftUpperLeg", "RightUpperLeg",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dummy_glb = root / "char.glb"
            dummy_glb.write_bytes(_build_box_glb(0.6, 1.7, 0.4))

            for bad_id, bad_author, bad_url, bad_lora in (
                ("genshin:raiden_shogun", "miHoYo", "https://aplaybox.com/model/1", ""),
                ("hsr:kafka_pmx", "HoYoverse", "https://example.com", ""),
                ("rip:boss_mesh", "anon", "https://example.com/ripped-model", ""),
                ("studio:anime_lora", "Studio", "local://comfy", "trained_on_genshin_impact_rips.safetensors"),
            ):
                with self.assertRaises(ValueError, msg=f"Expected red-list block for {bad_id}"):
                    ap.ingest_local_asset(
                        dummy_glb, project_root=root, engine="godot",
                        asset_id=bad_id, asset_type="model", spdx_license="CC0-1.0",
                        author=bad_author, source_url=bad_url, lora_provenance=bad_lora,
                    )

            pmx_dir = root / "fan_pmx"
            pmx_dir.mkdir()
            (pmx_dir / "hero.pmx").write_bytes(b"PMX ")
            (pmx_dir / "README.txt").write_text("Official fan use only. Non-commercial. No redistribution.", encoding="utf-8")
            with self.assertRaises(ValueError):
                ap.ingest_local_asset(
                    pmx_dir, project_root=root, engine="godot",
                    asset_id="anime:mmd_pack", asset_type="model", spdx_license="CC0-1.0",
                    author="Fan", source_url="local://pmx",
                )

            vrm0_ok_path = root / "anime_vrm0_ok.vrm"
            vrm0_ok_path.write_bytes(_build_rigged_glb(
                humanoid_bones,
                clip_name=None,
                vrm_extension={
                    "VRM": {
                        "specVersion": "0.0",
                        "meta": {
                            "title": "Original Shrine Maiden",
                            "author": "Studio Artist",
                            "commercialUssageName": "Allow",
                            "violentUssageName": "Allow",
                            "sexualUssageName": "Disallow",
                            "licenseName": "CC0",
                        },
                        "humanoid": {"humanBones": [{"bone": "hips", "node": 1}, {"bone": "head", "node": 3}]},
                        "blendShapeMaster": {"blendShapeGroups": [{"presetName": "a"}, {"presetName": "i"}, {"presetName": "joy"}]},
                        "secondaryAnimation": {"boneGroups": [{"comment": "hair_ribbon"}]},
                    }
                },
            ))
            vrm0_entry = ap.ingest_local_asset(
                vrm0_ok_path, project_root=root, engine="godot",
                asset_id="vrm:shrine_maiden", asset_type="model", spdx_license="auto",
                author="", source_url="local://vroid",
            )
            self.assertEqual(vrm0_entry["spdx_license"], "CC0-1.0")
            self.assertEqual(vrm0_entry["vrm"]["spring_bone_groups"], 1)
            self.assertIn("a", vrm0_entry["vrm"]["viseme_expressions"])

            vrm0_bad_path = root / "anime_vrm0_nc.vrm"
            vrm0_bad_path.write_bytes(_build_rigged_glb(
                humanoid_bones,
                clip_name=None,
                vrm_extension={
                    "VRM": {
                        "specVersion": "0.0",
                        "meta": {
                            "title": "Personal Avatar",
                            "author": "Creator",
                            "commercialUssageName": "Disallow",
                            "licenseName": "CC0",
                        },
                    }
                },
            ))
            with self.assertRaises(ValueError):
                ap.ingest_local_asset(
                    vrm0_bad_path, project_root=root, engine="godot",
                    asset_id="vrm:bad_nc", asset_type="model", spdx_license="auto",
                    author="Creator", source_url="local://vrm0",
                )

            vrm1_ok_path = root / "anime_vrm1_ok.vrm"
            vrm1_ok_path.write_bytes(_build_rigged_glb(
                humanoid_bones,
                clip_name=None,
                vrm_extension={
                    "VRMC_vrm": {
                        "specVersion": "1.0",
                        "meta": {
                            "name": "Original Cyber Mage",
                            "authors": ["Studio Anime Artist"],
                            "licenseUrl": "https://vrm.dev/licenses/1.0/",
                            "commercialUsage": "corporation",
                            "modification": "allowModification",
                            "allowRedistribution": False,
                            "allowExcessivelyViolentUsage": False,
                            "creditNotation": "required",
                        },
                        "humanoid": {"humanBones": {"hips": {"node": 1}, "head": {"node": 3}}},
                        "expressions": {"preset": {"aa": {}, "ih": {}, "happy": {}}},
                    },
                    "VRMC_springBone": {"springs": [{"name": "coat_tail"}]},
                },
            ))
            with self.assertRaises(ValueError):
                ap.ingest_local_asset(
                    vrm1_ok_path, project_root=root, engine="godot",
                    asset_id="vrm:cyber_mage_violent", asset_type="model", spdx_license="auto",
                    author="", source_url="local://vrm1", project_has_violence=True,
                )
            vrm1_entry = ap.ingest_local_asset(
                vrm1_ok_path, project_root=root, engine="godot",
                asset_id="vrm:cyber_mage", asset_type="model", spdx_license="auto",
                author="", source_url="local://vrm1",
            )
            self.assertEqual(vrm1_entry["spdx_license"], "LicenseRef-VRM-1.0-Commercial")
            self.assertEqual(vrm1_entry["vrm"]["spring_bone_groups"], 1)
            self.assertIn("aa", vrm1_entry["vrm"]["viseme_expressions"])

            vrm1_nonprofit = root / "anime_vrm1_np.vrm"
            vrm1_nonprofit.write_bytes(_build_rigged_glb(
                humanoid_bones,
                clip_name=None,
                vrm_extension={
                    "VRMC_vrm": {
                        "specVersion": "1.0",
                        "meta": {"name": "Hobby Avatar", "authors": ["A"], "commercialUsage": "personalNonProfit"},
                    }
                },
            ))
            with self.assertRaises(ValueError):
                ap.ingest_local_asset(
                    vrm1_nonprofit, project_root=root, engine="godot",
                    asset_id="vrm:hobby", asset_type="model", spdx_license="auto",
                    author="A", source_url="local://vrm1",
                )

            with self.assertRaises(ValueError):
                ap.ingest_local_asset(
                    dummy_glb, project_root=root, engine="godot",
                    asset_id="booth:anime_outfit", asset_type="model",
                    spdx_license="LicenseRef-VN3-Commercial",
                    author="Booth Creator", source_url="https://booth.pm/items/123",
                    license_terms=None,
                )

            vn3_entry = ap.ingest_local_asset(
                dummy_glb, project_root=root, engine="godot",
                asset_id="booth:anime_outfit", asset_type="model",
                spdx_license="LicenseRef-VN3-Commercial",
                author="", source_url="https://booth.pm/items/123",
                license_terms={
                    "commercial_use": True,
                    "corporate_commercial_use": True,
                    "credit_text": "Anime Outfit by Booth Creator (VN3 Commercial)",
                    "extraction_protected": True,
                },
            )
            self.assertEqual(vn3_entry["license_tier"], 3)
            self.assertIn("booth:anime_outfit", (root / "game/THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8"))

            with self.assertRaises(ValueError):
                ap.ingest_local_asset(
                    dummy_glb, project_root=root, engine="godot",
                    asset_id="vroid:bad_preset", asset_type="model",
                    spdx_license="LicenseRef-VRoid-Studio-Preset",
                    author="Studio", source_url="https://vroid.com",
                    license_terms={"commercial_use": True, "corporate_commercial_use": True, "character_creator_service_prohibited": False},
                )
            self.assertEqual(ap.verify_manifest(root), [])

    def test_hardening_zip_vrm_bypass_vrm_licenses_world_aabb_fk_foot_slide_and_fetch_providers(self) -> None:
        humanoid_bones = [
            "Hips", "Spine", "Head",
            "LeftUpperArm", "RightUpperArm",
            "LeftUpperLeg", "RightUpperLeg", "LeftFoot", "RightFoot",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vrm1_nc = root / "nc_vrm1.vrm"
            vrm1_nc.write_bytes(_build_rigged_glb(
                humanoid_bones, clip_name=None,
                vrm_extension={
                    "VRMC_vrm": {
                        "specVersion": "1.0",
                        "meta": {
                            "name": "Original Avatar",
                            "authors": ["Creator"],
                            "commercialUsage": "corporation",
                            "licenseUrl": "https://creativecommons.org/licenses/by-nc/4.0/",
                        },
                    }
                },
            ))
            self.assertFalse(akr.inspect_3d_asset(vrm1_nc)["vrm"]["allowed"])

            vrm0_usage = root / "vrm0_usage.vrm"
            vrm0_usage.write_bytes(_build_rigged_glb(
                humanoid_bones, clip_name=None,
                vrm_extension={
                    "VRM": {
                        "specVersion": "0.0",
                        "meta": {
                            "title": "Original Shrine",
                            "author": "Artist",
                            "commercialUssageName": "Allow",
                            "licenseName": "Commercial_Usage_License",
                            "otherLicenseUrl": "https://example.com/license",
                        },
                    }
                },
            ))
            self.assertTrue(akr.inspect_3d_asset(vrm0_usage)["vrm"]["allowed"])

            zip_vrm = root / "sneaky_avatar_pack.zip"
            with zipfile.ZipFile(zip_vrm, "w") as zf:
                zf.writestr("avatar.vrm", _build_rigged_glb(
                    humanoid_bones, clip_name=None,
                    vrm_extension={
                        "VRMC_vrm": {
                            "specVersion": "1.0",
                            "meta": {
                                "name": "Genshin Impact Model",
                                "authors": ["miHoYo"],
                                "commercialUsage": "personalNonProfit",
                            },
                        }
                    },
                ))
            with self.assertRaises(ValueError):
                ap.ingest_local_asset(
                    zip_vrm, project_root=root, engine="godot",
                    asset_id="pack:neutral_name", asset_type="model",
                    spdx_license="CC0-1.0", author="Anon", source_url="local://zip",
                )

            rip_doc = {
                "asset": {"version": "2.0", "copyright": "HoYoverse / Cognosphere"},
                "scenes": [{"nodes": [0]}],
                "nodes": [{"name": "MeshNode"}],
            }
            rip_glb = root / "neutral.glb"
            rip_glb.write_bytes(_pack_glb(rip_doc))
            with self.assertRaises(ValueError):
                ap.ingest_local_asset(
                    rip_glb, project_root=root, engine="godot",
                    asset_id="pack:innocent", asset_type="model",
                    spdx_license="CC0-1.0", author="Anon", source_url="local://glb",
                )

            verts = struct.pack("<6f", -0.5, -0.5, -0.5, 0.5, 0.5, 0.5)
            scaled_doc = {
                "asset": {"version": "2.0"},
                "scenes": [{"nodes": [0]}],
                "nodes": [{"name": "ScaledWall", "mesh": 0, "translation": [0.0, 1.5, 0.0], "scale": [2.0, 3.0, 2.0]}],
                "meshes": [{"name": "UnitCube", "primitives": [{"attributes": {"POSITION": 0}}]}],
                "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(verts)}],
                "accessors": [{"bufferView": 0, "componentType": 5126, "count": 2, "type": "VEC3", "min": [-0.5, -0.5, -0.5], "max": [0.5, 0.5, 0.5]}],
                "buffers": [{"byteLength": len(verts)}],
            }
            scaled_glb = root / "scaled_wall.glb"
            scaled_glb.write_bytes(_pack_glb(scaled_doc, verts))
            s_info = akr.inspect_3d_asset(scaled_glb)
            self.assertEqual(s_info["dims_m"], [2.0, 3.0, 2.0])
            self.assertTrue(s_info["pivot_grounded"])
            self.assertEqual(s_info["detected_kit_grid_m"], 2.0)

            fk_slide_glb = root / "fk_only_slide.glb"
            fk_slide_glb.write_bytes(_build_rigged_glb(humanoid_bones, clip_name="RootSlideWalk", root_displacement_z=0.6, foot_slide_x=0.0))
            fk_res = akr.validate_foot_slide_and_root_motion(fk_slide_glb)
            self.assertFalse(fk_res["valid"])
            self.assertGreater(fk_res["metrics"]["max_stance_foot_slide_cm"], 1.0)
            self.assertGreater(fk_res["metrics"]["fk_samples_evaluated"], 0)

            si_mixed = {
                "response": {
                    "rows": [
                        {
                            "id": "si_media_nc",
                            "title": "Restricted Media Scan",
                            "content": {
                                "descriptiveNonRepeating": {
                                    "metadata_usage": {"access": "CC0"},
                                    "online_media": {"media": [{"usage": {"access": "Usage conditions apply"}}]},
                                }
                            },
                        },
                        {
                            "id": "si_media_cc0",
                            "title": "Open CC0 Bust",
                            "content": {
                                "descriptiveNonRepeating": {
                                    "metadata_usage": {"access": "CC0"},
                                    "online_media": {"media": [{"usage": {"access": "CC0"}}]},
                                }
                            },
                        },
                    ]
                }
            }
            with patch.object(ap, "http_get_json", return_value=si_mixed):
                hits = ap.search_smithsonian("bust")
                self.assertEqual([h.asset_id for h in hits], ["smithsonian:si_media_cc0"])

            glb_bytes = _build_box_glb(2.0, 2.0, 2.0)
            pp_detail = {
                "ID": "pp_crate",
                "Title": "Wooden Crate",
                "Licence": "CC0 1.0",
                "Creator": "Quaternius",
                "Download": "https://static.poly.pizza/pp_crate.glb",
            }
            with patch.object(ap, "http_get_json", return_value=pp_detail), patch.object(
                ap, "http_request_bytes", return_value=glb_bytes
            ):
                pp_entry = ap.fetch_polypizza_asset("pp_crate", project_root=root, engine="godot", api_key="test_key")
                self.assertEqual(pp_entry["spdx_license"], "CC0-1.0")
                self.assertEqual(pp_entry["kit_grid_m"], 2.0)
            self.assertEqual(ap.verify_manifest(root), [])

    def test_web_custom_profiles_url_scheme_and_zip_guards(self) -> None:
        self.assertIn("web", ap.ENGINE_PROFILES)
        self.assertIn("custom", ap.ENGINE_PROFILES)
        self.assertEqual(ap.ENGINE_PROFILES["web"]["assets_root"], "game/public/assets")
        self.assertEqual(ap.ENGINE_PROFILES["custom"]["assets_root"], "game/assets")

        self.assertEqual(ap._validate_http_url("https://api.polyhaven.com/types"), "https://api.polyhaven.com/types")
        for bad_url in ("file:///etc/passwd", "ftp://example.com/a.glb", "data:text/plain,abc", "https:///nohost"):
            with self.assertRaises(ValueError):
                ap._validate_http_url(bad_url)

        sym_info = zipfile.ZipInfo("link.glb")
        sym_info.external_attr = (0o120777 << 16)
        with self.assertRaises(ValueError):
            ap._validate_zip_member(sym_info)

        huge_info = zipfile.ZipInfo("bomb.bin")
        huge_info.file_size = ap.MAX_ZIP_MEMBER_BYTES + 1
        with self.assertRaises(ValueError):
            ap._validate_zip_member(huge_info)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            glb = root / "crate.glb"
            glb.write_bytes(_build_box_glb(1.0, 1.0, 1.0))
            web_entry = ap.ingest_local_asset(
                glb,
                project_root=root,
                engine="web",
                asset_id="studio:web_crate",
                asset_type="model",
                spdx_license="CC0-1.0",
                author="Studio",
                source_url="https://example.invalid/crate.glb",
            )
            self.assertTrue(web_entry["derived_outputs"][0]["path"].startswith("game/public/assets/"))
            custom_entry = ap.ingest_local_asset(
                glb,
                project_root=root,
                engine="custom",
                asset_id="studio:custom_crate",
                asset_type="model",
                spdx_license="CC0-1.0",
                author="Studio",
                source_url="https://example.invalid/crate.glb",
            )
            self.assertTrue(custom_entry["derived_outputs"][0]["path"].startswith("game/assets/"))
            self.assertEqual(ap.verify_manifest(root), [])

            rogue = root / "game/public/assets/rogue.glb"
            rogue.write_bytes(b"untracked")
            rogue_errs = ap.verify_manifest(root)
            self.assertTrue(any("game/public/assets/rogue.glb" in e for e in rogue_errs), rogue_errs)
            rogue.unlink()

            fp_hero_dir = root / "game/public/assets/hero"
            fp_hero_dir.mkdir(parents=True, exist_ok=True)
            (fp_hero_dir / ".first_party_assets").write_text("", encoding="utf-8")
            (fp_hero_dir / "hero.glb").write_bytes(b"first-party")
            self.assertEqual(ap.verify_manifest(root), [])

            web_rogue = root / "game/web/public/assets/models/rogue_web.glb"
            web_rogue.parent.mkdir(parents=True, exist_ok=True)
            web_rogue.write_bytes(b"untracked-web")
            web_rogue_errs = ap.verify_manifest(root)
            self.assertTrue(
                any("game/web/public/assets/models/rogue_web.glb" in e for e in web_rogue_errs),
                web_rogue_errs,
            )
            web_rogue.unlink()
            self.assertEqual(ap.verify_manifest(root), [])

            handler = ap._SafeHttpRedirectHandler()
            with self.assertRaises(ValueError):
                handler.redirect_request(None, None, 302, "Found", {}, "ftp://example.invalid/secret")

            bomb_zip = root / "bounded.zip"
            with zipfile.ZipFile(bomb_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("big.bin", b"A" * 4096)
            with zipfile.ZipFile(bomb_zip, "r") as zf:
                with self.assertRaises(ValueError):
                    ap._read_zip_member_bounded(zf, zf.infolist()[0], remaining_budget=1024)

            draco_gltf = root / "web_skinned.gltf"
            draco_gltf.write_text(
                json.dumps(
                    {
                        "asset": {"version": "2.0"},
                        "extensionsUsed": ["KHR_draco_mesh_compression"],
                        "nodes": [{"name": "Hips"}, {"name": "Mesh", "mesh": 0, "skin": 0}],
                        "skins": [{"joints": [0]}],
                        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
                    }
                ),
                encoding="utf-8",
            )
            inspected = akr.inspect_3d_asset(draco_gltf, engine="web")
            rig_warns = "\n".join((inspected.get("rig_validation") or {}).get("warnings", []))
            self.assertIn("DRACOLoader", rig_warns)

    def test_director_legal_flag_and_legal_brief_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            glb = root / "prop.glb"
            glb.write_bytes(_build_box_glb(1.0, 1.0, 1.0))

            cc0_entry = ap.ingest_local_asset(
                glb,
                project_root=root,
                engine="godot",
                asset_id="kenney:crate_cc0",
                asset_type="model",
                spdx_license="CC0-1.0",
                author="Kenney",
                source_url="https://github.com/KenneyNL/crate",
            )
            cc0_flag = cc0_entry["director_legal_flag"]
            self.assertEqual(cc0_flag["legal_status"], "CC0_PUBLIC_DOMAIN_FREE_TO_REDESIGN")
            self.assertTrue(cc0_flag["can_legally_redesign"])
            self.assertFalse(cc0_flag["requires_policy_analyst_review"])

            ugc_entry = ap.ingest_local_asset(
                glb,
                project_root=root,
                engine="godot",
                asset_id="sketchfab:sword_ccby",
                asset_type="model",
                spdx_license="CC-BY-4.0",
                author="IndieArtist",
                source_url="https://sketchfab.com/3d-models/sword",
            )
            ugc_flag = ugc_entry["director_legal_flag"]
            self.assertEqual(ugc_flag["legal_status"], "CONDITIONAL_LICENSE_CURE_REQUIRED")
            self.assertTrue(ugc_flag["requires_policy_analyst_review"])
            self.assertTrue(any("UGC" in r for r in ugc_flag["policy_analyst_review_reasons"]))

            ai_entry = ap.ingest_local_asset(
                glb,
                project_root=root,
                engine="godot",
                asset_id="studio:anime_hero_hy36",
                asset_type="model",
                spdx_license="LicenseRef-Studio-AI-Generated",
                author="Tencent Hy3D 3.6",
                source_url="https://www.tencentcloud.com/",
                ai_generated=True,
                generator_model="hy-3d-3.6",
                seed=12,
                c2pa="c2pa://studio/hero",
            )
            self.assertEqual(ai_entry["director_legal_flag"]["legal_status"], "AI_GENERATED_DISCLOSURE_AND_VENDOR_TOS_REQUIRED")
            self.assertTrue(ai_entry["director_legal_flag"]["requires_policy_analyst_review"])

            brief = ap.generate_director_legal_brief(root)
            self.assertEqual(brief["total_assets"], 3)
            self.assertEqual(brief["review_required_count"], 2)
            self.assertEqual(brief["blocked_count"], 0)
            self.assertIn("Project Director Asset & Legal Disclosure", brief["markdown"])
            self.assertIn("sketchfab:sword_ccby", brief["markdown"])
            self.assertIn("hy-3d-3.6", brief["markdown"])

            md_out = root / "director_brief.md"
            self.assertEqual(
                ap.main(["legal-brief", "--project-root", str(root), "--format", "markdown", "--output", str(md_out)]),
                0,
            )
            self.assertTrue(md_out.is_file())
            self.assertEqual(
                ap.main(["legal-brief", "--project-root", str(root), "--fail-on-review-required"]),
                1,
            )

            blocked_flag = ap.build_director_legal_flag(
                {
                    "asset_id": "bad:nc_mesh",
                    "spdx_license": "CC-BY-NC-4.0",
                    "source_portal": "Unknown",
                }
            )
            self.assertFalse(blocked_flag["can_legally_redesign"])
            self.assertEqual(blocked_flag["legal_status"], "BLOCKED_ILLEGAL_OR_NONCOMMERCIAL")
            self.assertTrue(blocked_flag["requires_policy_analyst_review"])

    def test_gltfpack_quantization_weld_and_shell_winding_consistency(self) -> None:
        ok_sep = akr.check_gltfpack_quantization_weld([{"name": "wall", "min": (0.0, 0.0, 0.0), "max": (1.0, 1.0, 1.0)}, {"name": "trim", "min": (1.005, 0.0, 0.0), "max": (1.2, 1.0, 1.0)}])
        self.assertTrue(ok_sep["valid"], ok_sep["errors"])
        ok_sink = akr.check_gltfpack_quantization_weld([{"name": "floor", "min": (0.0, 0.0, 0.0), "max": (2.0, 0.2, 2.0)}, {"name": "prop", "min": (0.5, 0.197, 0.5), "max": (0.8, 0.8, 0.8)}])
        self.assertTrue(ok_sink["valid"], ok_sink["errors"])
        bad_weld = akr.check_gltfpack_quantization_weld([{"name": "a", "min": (0.0, 0.0, 0.0), "max": (1.0, 1.0, 1.0)}, {"name": "b", "min": (1.001, 0.0, 0.0), "max": (2.0, 1.0, 1.0)}])
        self.assertFalse(bad_weld["valid"])
        self.assertEqual(bad_weld["metrics"]["weld_risk_pairs"], 1)
        bad_touch = akr.check_gltfpack_quantization_weld([{"name": "a", "min": (0.0, 0.0, 0.0), "max": (1.0, 1.0, 1.0)}, {"name": "b", "min": (1.0, 0.0, 0.0), "max": (2.0, 1.0, 1.0)}])
        self.assertFalse(bad_touch["valid"])
        self.assertEqual(bad_touch["metrics"]["touch_only_pairs"], 1)
        near_warn = akr.check_gltfpack_quantization_weld([{"name": "a", "min": (0.0, 0.0, 0.0), "max": (1.0, 1.0, 1.0)}, {"name": "b", "min": (1.0025, 0.0, 0.0), "max": (2.0, 1.0, 1.0)}])
        self.assertTrue(near_warn["valid"])
        self.assertEqual(near_warn["metrics"]["near_pairs"], 1)
        tet_v = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]
        tet_out = [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)]
        res_out = akr.check_shell_winding_consistency(tet_v, tet_out)
        self.assertTrue(res_out["valid"], res_out["errors"])
        self.assertEqual(res_out["metrics"]["closed_shells"], 1)
        self.assertGreater(res_out["shells"][0]["signed_volume"], 0.0)
        res_in = akr.check_shell_winding_consistency(tet_v, [(a, c, b) for a, b, c in tet_out])
        self.assertFalse(res_in["valid"])
        self.assertEqual(res_in["metrics"]["inverted_closed_shells"], 1)
        res_mix = akr.check_shell_winding_consistency(tet_v, [(0, 1, 2), *tet_out[1:]])
        self.assertFalse(res_mix["valid"])
        self.assertEqual(res_mix["metrics"]["mixed_winding_shells"], 1)
        open_ok = akr.check_shell_winding_consistency([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0)], [(0, 1, 2), (0, 2, 3)])
        self.assertTrue(open_ok["valid"])
        self.assertEqual(open_ok["metrics"]["open_shells"], 1)
        with tempfile.TemporaryDirectory() as tmp:
            vbytes = struct.pack("<12f", *(c for pt in tet_v for c in pt))
            ibytes = struct.pack("<12H", *(i for tri in tet_out for i in tri))
            doc = {
                "asset": {"version": "2.0"}, "scenes": [{"nodes": [0, 1]}],
                "nodes": [{"name": "S1", "mesh": 0}, {"name": "S2", "mesh": 0, "translation": [1.001, 0.0, 0.0]}],
                "meshes": [{"name": "Tet", "primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
                "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(vbytes)}, {"buffer": 0, "byteOffset": len(vbytes), "byteLength": len(ibytes)}],
                "accessors": [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 1]}, {"bufferView": 1, "componentType": 5123, "count": 12, "type": "SCALAR"}],
                "buffers": [{"byteLength": len(vbytes) + len(ibytes)}],
            }
            glb = Path(tmp) / "twin_tets.glb"
            glb.write_bytes(_pack_glb(doc, vbytes + ibytes))
            insp = akr.inspect_3d_asset(glb, check_quantization_weld=True, check_winding=True)
            self.assertFalse(insp["quantization_weld"]["valid"])
            self.assertTrue(insp["shell_winding"]["valid"])


if __name__ == "__main__":
    unittest.main()
