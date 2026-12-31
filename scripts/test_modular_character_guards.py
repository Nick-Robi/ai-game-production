#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import asset_pipeline as ap
from scripts import check_repository as cr
from scripts import extract_humanoit_cleanroom as ehc
from scripts.modular_character_guards import (
    HUMANOIT_QUARANTINE_PATTERNS,
    MODULAR_GRADING_HARD_CAPS,
    SAFE_HARBOR_USAGE_RULES,
    check_quarantine,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCRATCH_HUMANOIT = Path(
    r"C:\Users\nicho\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\c764d3ef-d0e6-48f9-b924-87c6b4292348\scratch\humanoit"
)
DEFAULT_STUDY_HUMANOIT = Path(
    r"G:\T3Projects\_sgmaka_model_studies\20261215-reference-first\face-identity-20261219\humanoit\upstream"
)


def _locate_humanoit_source() -> Path | None:
    env_dir = os.environ.get("HUMANOIT_SOURCE_DIR")
    if env_dir:
        cand = Path(env_dir)
        if cand.is_dir():
            return cand
    for cand in (DEFAULT_SCRATCH_HUMANOIT, DEFAULT_STUDY_HUMANOIT):
        if cand.is_dir():
            return cand
    return None


class ModularCharacterGuardsTests(unittest.TestCase):
    def test_negative_quarantine_blocks_all_restricted_inputs(self) -> None:
        samples = (
            ("assets/body_model.dna", "QUARANTINE_EPIC_METAHUMAN"),
            ("rig/SKM_Face.dna", "QUARANTINE_EPIC_METAHUMAN"),
            ("head/face.bin", "QUARANTINE_EPIC_METAHUMAN"),
            ("vendor/MetaHumanSpeech2Face/model.onnx", "QUARANTINE_EPIC_METAHUMAN"),
            ("include/riglogic/DataDefs.h", "QUARANTINE_EPIC_METAHUMAN"),
            ("src/posing/solver-data.js", "QUARANTINE_EPIC_METAHUMAN"),
            ("ue/PA_MetaHuman_ARKit_Mapping.uasset", "QUARANTINE_EPIC_METAHUMAN"),
            ("Runtime/epic/character/hero.bin", "QUARANTINE_EPIC_METAHUMAN"),
            ("metadata engine:epic", "QUARANTINE_EPIC_METAHUMAN"),
            ("vendor/Oodle/oo2core_9.dll", "QUARANTINE_EPIC_METAHUMAN"),
            ("packs/epic/grooms/bob.bin", "QUARANTINE_EPIC_METAHUMAN"),
            ("models/SAFE-Hair/weights.safetensors", "QUARANTINE_TRIPLE_NC_HAIR"),
            ("datasets/USC-HairSalon/strands.data", "QUARANTINE_TRIPLE_NC_HAIR"),
            ("https://huggingface.co/jonathandinu/face-parsing", "QUARANTINE_TRIPLE_NC_HAIR"),
            ("library/Sora 05/face.json", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT"),
            ("library/Shadow Blonde/locks.json", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT"),
            ("library/Footsie 2/foot.json", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT"),
            ("library/Lexi v1/face.json", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT"),
            ("library/Starter v5/thumb.webp", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT"),
            ("public/thumbs/features/nose.webp", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT"),
            ("public/thumbs/faces/hero.webp", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT"),
            ("public/thumbs/bodies/tall.webp", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT"),
            ("public/thumbs/garments/hoodie.webp", "QUARANTINE_HUMANOIT_LIBRARY_NON_MIT"),
            ("refs/qinglong-CPP3Dmodeling-skills/export.cpp", "QUARANTINE_AGPL_REFERENCE_ONLY"),
            ("Addons/stockings/tear_mask.png", "QUARANTINE_PENDING_REVIEW"),
            ("textures/Wazi_Normal_Tension.psd", "QUARANTINE_PENDING_REVIEW"),
            ("Addons/textiles/silk_nano.png", "QUARANTINE_PRIVATE_TEXTILES"),
            ("addons/nedo-blender/bake.py", "QUARANTINE_GPL3_NEDO_BLENDER"),
            ("workers/nedo_sim/cloth_solver.py", "QUARANTINE_GPL3_NEDO_SIM"),
            ("vendor/GarmentCode/cairo_dlls/libcairo-2.dll", "QUARANTINE_LGPL3_CAIRO_DLLS"),
            ("GarmentCode/assets/bodies/mean_all_smpl.obj", "QUARANTINE_GARMENTCODE_SMPL"),
            ("addons/keemap/retarget.py", "QUARANTINE_GPL_KEEMAP"),
            ("datasets/human-in-motion/walk.bvh", "QUARANTINE_ARR_MOTION"),
            ("anatomy/z-anatomy/muscles.glb", "QUARANTINE_CCBY_SA_ANATOMY"),
            ("anatomy/ecorche_torso.glb", "QUARANTINE_CCBY_SA_ANATOMY"),
            ("biomech/mobl-arms/arm.osim", "QUARANTINE_NC_MOBL_ARMS"),
            ("runtime/symplect3d-cloth/solver.rs", "QUARANTINE_PATENT_XPBD_RUNTIME"),
            ("runtime/any-hair-webgpu-xpbd/sim.wgsl", "QUARANTINE_PATENT_XPBD_RUNTIME"),
            ("Assets/Plugins/effekseer-unity/EffekseerPass.cs", "QUARANTINE_RUNTIME_EFFEKSEER"),
            ("weights/paintpbr-v2-1/model.bin", "QUARANTINE_UNSAFE_PICKLE_3D"),
            ("weights/unirig-ckpt/rig.ckpt", "QUARANTINE_UNSAFE_PICKLE_3D"),
            ("weights/skintokens-ckpt/skin.ckpt", "QUARANTINE_UNSAFE_PICKLE_3D"),
        )
        for sample, expected_code in samples:
            hits = check_quarantine(sample, target_engine="godot", console_safe=False)
            self.assertTrue(
                any(h.startswith(expected_code) for h in hits),
                f"Expected {expected_code} for {sample!r}, got {hits}",
            )
        self.assertGreaterEqual(len(HUMANOIT_QUARANTINE_PATTERNS), 25)

    def test_safe_harbor_unreal_vs_other_engines_and_console(self) -> None:
        mh_meta = {
            "asset_id": "hero_mh",
            "files": [
                "Runtime/epic/body_model.dna", "SKM_Face.dna", "face.bin",
                "MetaHumanSpeech2Face", "DataDefs.h", "solver-data.js",
                "PA_MetaHuman_ARKit_Mapping.uasset", "Oodle",
            ],
        }
        self.assertEqual(check_quarantine(mh_meta, target_engine="unreal"), [])
        self.assertEqual(check_quarantine(mh_meta, target_engine="ue5"), [])
        for blocked_engine in ("auto", "godot", "unity", "web"):
            hits = check_quarantine(mh_meta, target_engine=blocked_engine)
            self.assertTrue(hits, f"MetaHuman must be blocked on {blocked_engine}")

        for always_blocked in (
            "SAFE-Hair", "USC-HairSalon", "nedo-blender", "nedo_sim",
            "Addons/stockings/a.png", "Sora 05", "Starter v5", "public/thumbs/faces/a.png",
        ):
            self.assertTrue(
                check_quarantine(always_blocked, target_engine="unreal"),
                f"{always_blocked} must stay blocked even on unreal",
            )

        self.assertEqual(check_quarantine("anatomy/BodyParts3D_skull.glb", target_engine="godot", console_safe=False), [])
        self.assertTrue(check_quarantine("anatomy/BodyParts3D_skull.glb", target_engine="godot", console_safe=True))
        self.assertTrue(check_quarantine("anatomy/LipScan_normal.png", target_engine="console", console_safe=False))

        for key in (
            "ue_metahuman", "gpl3_nedo_blender", "ccby_anatomy", "triple_nc_safe_hair",
            "humanoit_v11_cuda_graph_cloth", "humanoit_v11_mcp_51_tools",
        ):
            self.assertIn(key, SAFE_HARBOR_USAGE_RULES)

    def test_modular_grading_hard_caps_contract(self) -> None:
        expected = {
            "garment_poke_through_in_rom": 2.9,
            "modular_seam_crack": 2.9,
            "rigid_hardware_warp": 2.9,
            "outline_normal_crack": 3.9,
            "marshmallow_fit_violation": 3.9,
            "unmerged_modular_drawcall_budget": 4.9,
            "license_quarantine_violation": 0.0,
        }
        self.assertEqual(MODULAR_GRADING_HARD_CAPS, expected)

    def test_asset_pipeline_verify_manifest_enforces_quarantine(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            asset_dir = root / "game/assets/chars"
            asset_dir.mkdir(parents=True, exist_ok=True)
            staged = asset_dir / "body_model.dna"
            staged.write_bytes(b"dna-bytes")
            digest = hashlib.sha256(b"dna-bytes").hexdigest()
            manifest_doc = {
                "schema_version": "1.2.0",
                "assets": [
                    {
                        "asset_id": "bad_mh_dna",
                        "spdx_license": "MIT",
                        "raw_sha256": digest,
                        "license_snapshot_sha256": digest,
                        "trademark_or_rfn_notes": "none",
                        "target_engine": "godot",
                        "derived_outputs": [{"path": "game/assets/chars/body_model.dna", "sha256": digest}],
                    }
                ],
            }
            (root / "game/assets/manifest.spdx.json").write_text(json.dumps(manifest_doc), encoding="utf-8")
            (root / "game/THIRD_PARTY_NOTICES.txt").write_text("bad_mh_dna\n", encoding="utf-8")
            errs = ap.verify_manifest(root)
            self.assertTrue(
                any("QUARANTINE_EPIC_METAHUMAN" in e for e in errs),
                f"Expected quarantine violation from asset_pipeline.verify_manifest, got {errs}",
            )

    def test_3d_pipeline_manifest_registers_humanoit_cleanroom(self) -> None:
        self.assertEqual(cr.validate_3d_pipeline_manifest(REPO_ROOT), [])
        doc = json.loads((REPO_ROOT / "tools/3d-pipeline/manifest.json").read_text(encoding="utf-8"))
        matches = [r for r in doc["repositories"] if r.get("id") == "humanoit-cleanroom"]
        self.assertEqual(len(matches), 1)
        entry = matches[0]
        self.assertEqual(entry["index"], 17)
        self.assertEqual(entry["clone_mode"], "external_repo")
        self.assertEqual(entry["commit"], ehc.PINNED_COMMIT)
        guard_risks = {g["risk_class"] for g in entry["embedded_subcomponent_guards"]}
        self.assertTrue({"proprietary_sdk", "non_commercial", "attribution_or_tpm", "copyleft_gpl"} <= guard_risks)
        mh_guard = next(g for g in entry["embedded_subcomponent_guards"] if g["id"] == "humanoit-ue-metahuman-proprietary")
        for blocked in ("face.bin", "solver-data.js", "MetaHumanSpeech2Face*"):
            self.assertIn(blocked, mh_guard["blocked_filenames"])

    def test_live_humanoit_cleanroom_extract_verify_and_spdx3_sbom(self) -> None:
        source = _locate_humanoit_source()
        if source is None:
            self.skipTest("Cloned azakhary/humanoit checkout not present in local scratch")

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "humanoit-cleanroom"
            manifest = ehc.extract_cleanroom(source, dest)
            self.assertEqual(manifest["upstream_commit"], ehc.PINNED_COMMIT)
            self.assertGreaterEqual(manifest["file_count"], 110)

            for rel in (
                "src/rig/sparse.js",
                "src/rig/game.js",
                "src/rig/influences.js",
                "src/posing/ik.js",
                "src/posing/legs.js",
                "src/dynamics/pressure.js",
                "src/dynamics/plantar.js",
                "src/dynamics/toe-spring.js",
                "src/hair-studio/lock-curl.js",
                "src/hair-studio/balance-pins.js",
                "src/hair-studio/locks/game-rig.js",
                "src/portrait/eye-motion.js",
                "scripts/cloth-bake/garment_cuda.py",
            ):
                self.assertTrue((dest / rel).is_file(), f"Missing extracted v1.1.0 file: {rel}")

            for forbidden_rel in ("src/dynamics/bake.js", "src/posing/solver-data.js", "src/head/archive.js"):
                self.assertFalse((dest / forbidden_rel).exists(), f"Tainted file must not be extracted: {forbidden_rel}")

            export_txt = (dest / "src/clothing/export.js").read_text(encoding="utf-8")
            self.assertNotIn("./shader.js", export_txt)
            self.assertNotIn("./knit-export.js", export_txt)
            self.assertIn("export function garmentBinder", export_txt)
            self.assertIn("export function importBinder", export_txt)

            terms_txt = (dest / "src/hair-studio/export-terms.js").read_text(encoding="utf-8")
            self.assertNotIn("epic", terms_txt.lower())
            self.assertNotIn("dialog", terms_txt.lower())

            bridge_pkg = json.loads((dest / "humanoit-bridge/package.json").read_text(encoding="utf-8"))
            for dep in ("three", "three-mesh-bvh", "fflate", "meshoptimizer"):
                self.assertIn(dep, bridge_pkg["dependencies"])

            verdict = ehc.verify_cleanroom(dest)
            self.assertTrue(verdict["valid"], f"Clean-room verify failed: {verdict['errors']}")
            self.assertEqual(verdict["summary"]["forbidden_bytes"], 0)

            sbom_a = (dest / ehc.SBOM_FILENAME).read_text(encoding="utf-8")
            sbom_out = Path(tmp) / "reemitted.spdx3.json"
            ehc.emit_sbom(dest, sbom_out)
            sbom_b = sbom_out.read_text(encoding="utf-8")
            self.assertEqual(sbom_a, sbom_b)
            sbom_doc = json.loads(sbom_a)
            self.assertEqual(sbom_doc["@context"], ehc.SPDX3_CONTEXT)
            groomlab_pkgs = [
                n for n in sbom_doc["@graph"]
                if n.get("type") == "software_Package" and n.get("name") == "groomlab-curl-math"
            ]
            self.assertEqual(len(groomlab_pkgs), 1)
            self.assertEqual(groomlab_pkgs[0].get("concludedLicense"), "Apache-2.0")

            poison = dest / "src/epic/face.bin"
            poison.parent.mkdir(parents=True, exist_ok=True)
            poison.write_bytes(b"forbidden-face-bin")
            poison_verdict = ehc.verify_cleanroom(dest)
            self.assertFalse(poison_verdict["valid"])
            self.assertGreater(poison_verdict["summary"]["forbidden_bytes"], 0)


if __name__ == "__main__":
    unittest.main()
