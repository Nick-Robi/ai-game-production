import json
from pathlib import Path
import struct
import tempfile
import unittest

from scripts import release_compliance_pipeline as rcp


def _build_minimal_elf64(p_align: int, p_offset: int = 0x4000, p_vaddr: int = 0x4000) -> bytes:
    e_ident = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\x00" * 8
    header = e_ident + struct.pack("<HHIQQQIHHHHHH", 3, 183, 1, 0, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    phdr = struct.pack("<IIQQQQQQ", 1, 5, p_offset, p_vaddr, p_vaddr, 4096, 4096, p_align)
    return header + phdr


class ReleaseCompliancePipelineTests(unittest.TestCase):
    def test_sbom_console_static_lgpl_and_gpl_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sbom = Path(tmp) / "sbom.spdx.json"
            sbom.write_text(json.dumps({
                "packages": [
                    {"SPDXID": "SPDXRef-SDL3", "name": "SDL3", "licenseConcluded": "Zlib"},
                    {"SPDXID": "SPDXRef-AudioLib", "name": "AudioLib", "licenseConcluded": "LGPL-2.1-only"},
                ],
                "relationships": [
                    {"spdxElementId": "SPDXRef-Game", "relationshipType": "STATIC_LINK", "relatedSpdxElement": "SPDXRef-AudioLib"}
                ],
            }), encoding="utf-8")
            self.assertTrue(rcp.audit_sbom(sbom, target="pc")["valid"])
            console_res = rcp.audit_sbom(sbom, target="console")
            self.assertFalse(console_res["valid"])
            self.assertIn("STATIC_LINK hard-blocked", "\n".join(console_res["errors"]))

            cdx = Path(tmp) / "bom.cdx.json"
            cdx.write_text(json.dumps({"components": [{"name": "CopyleftPkg", "licenses": [{"license": {"id": "GPL-3.0-only"}}]}]}), encoding="utf-8")
            self.assertFalse(rcp.audit_sbom(cdx, target="pc")["valid"])

            nested_cdx = Path(tmp) / "nested.cdx.json"
            nested_cdx.write_text(json.dumps({
                "components": [{
                    "name": "OuterPermissive", "licenses": [{"license": {"id": "MIT"}}],
                    "components": [{"name": "HiddenChild", "licenses": [{"license": {"id": "MIT"}}, {"expression": "GPL-3.0-only"}]}],
                }]
            }), encoding="utf-8")
            n_res = rcp.audit_sbom(nested_cdx, target="pc")
            self.assertFalse(n_res["valid"])
            self.assertEqual(n_res["summary"]["components_audited"], 2)
            self.assertIn("HiddenChild", "\n".join(n_res["errors"]))

            unk_spdx = Path(tmp) / "unk.spdx.json"
            unk_spdx.write_text(json.dumps({"packages": [{"SPDXID": "SPDXRef-U", "name": "UnkPkg", "licenseConcluded": "MIT AND UNKNOWN"}]}), encoding="utf-8")
            self.assertFalse(rcp.audit_sbom(unk_spdx, target="pc")["valid"])

    def test_ai_compliance_steam_eu_art50_usco_and_redlist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "game/assets").mkdir(parents=True)
            (root / "game/audio").mkdir(parents=True)
            (root / "game/compliance").mkdir(parents=True)

            (root / "game/assets/visual_provenance.json").write_text(json.dumps({
                "records": [{"asset_id": "prop_01", "generator_model": "TRELLIS.2", "c2pa_signed": True, "weight_file": "trellis2.safetensors"}]
            }), encoding="utf-8")
            (root / "game/audio/voice_manifest.json").write_text(json.dumps({
                "lines": [{"line_id": "dlg.01", "status": "approved_synthetic", "generator_model": "ElevenLabs-v4", "c2pa_signed": True, "unauthorized_likeness": False}]
            }), encoding="utf-8")
            (root / "game/compliance/human_authorship_ledger.json").write_text(json.dumps({
                "entries": [{"asset_id": "prop_01", "human_authorship_actions": ["retopo", "uv_paint"]}]
            }), encoding="utf-8")

            ok = rcp.audit_ai_compliance(root, studio_mode="ai_first_autonomous")
            self.assertTrue(ok["valid"], ok["errors"])
            self.assertTrue(ok["steam_disclosure_summary"]["requires_pre_generated_disclosure"])
            self.assertEqual(ok["steam_disclosure_summary"]["usco_human_authored_assets"], 1)

            (root / "game/audio/voice_manifest.json").write_text(json.dumps({
                "lines": [{"line_id": "dlg.01", "status": "approved_synthetic", "generator_model": "Suno", "c2pa_signed": False, "unauthorized_likeness": True}]
            }), encoding="utf-8")
            bad = rcp.audit_ai_compliance(root, studio_mode="ai_first_autonomous")
            self.assertFalse(bad["valid"])
            joined = "\n".join(bad["errors"])
            self.assertIn("Suno", joined)
            self.assertIn("TN ELVIS", joined)
            self.assertIn("EU AI Act Art. 50", joined)

            (root / "game/assets/visual_provenance.json").write_text(json.dumps({
                "records": [{"asset_id": "prop_01", "generator_model": "", "c2pa_signed": True}]
            }), encoding="utf-8")
            (root / "game/audio/voice_manifest.json").write_text(json.dumps({
                "lines": [{"line_id": "dlg.01", "status": "approved_synthetic", "ai_provenance": {"generator_model": "Suno", "c2pa_signed": True}}]
            }), encoding="utf-8")
            nested_bad = rcp.audit_ai_compliance(root, studio_mode="ai_first_autonomous")
            self.assertFalse(nested_bad["valid"])
            n_join = "\n".join(nested_bad["errors"])
            self.assertIn("empty generator_model", n_join)
            self.assertIn("Suno", n_join)
            self.assertNotIn("EU AI Act Art. 50", n_join)

    def test_android_16kb_elf_alignment_and_storefront_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ok_so = root / "libgame_16k.so"
            bad_so = root / "libgame_4k.so"
            ok_so.write_bytes(_build_minimal_elf64(16384))
            bad_so.write_bytes(_build_minimal_elf64(4096))

            self.assertTrue(rcp.audit_elf_16kb_alignment(ok_so)["valid"])
            self.assertFalse(rcp.audit_elf_16kb_alignment(bad_so)["valid"])

            sf = root / "storefront.json"
            sf.write_text(json.dumps({
                "short_description_by_locale": {"en-US": "Crisp tactical roguelite deckbuilder."},
                "steam_tags": ["Deckbuilding", "Roguelite", "Turn-Based Tactics", "Isometric", "Procedural Generation", "Replay Value"],
                "trailer_gameplay_onset_s": 2.5,
                "base_capsule_contains_marketing_text": False,
                "uses_paid_virtual_currency": True,
                "eu_cpc_real_money_equivalent_displayed": True,
                "creator_sponsored_campaign": True,
                "ftc_ad_disclosure_template": True,
            }), encoding="utf-8")
            self.assertTrue(rcp.audit_storefront_manifest(sf)["valid"])

            sf_bad = root / "storefront_bad.json"
            sf_bad.write_text(json.dumps({
                "short_description_by_locale": {"en-US": "x" * 320},
                "steam_tags": ["Indie", "Action", "Tactics"],
                "trailer_gameplay_onset_s": 9.0,
                "base_capsule_contains_marketing_text": True,
                "uses_paid_virtual_currency": True,
                "eu_cpc_real_money_equivalent_displayed": False,
            }), encoding="utf-8")
            bad_sf = rcp.audit_storefront_manifest(sf_bad)
            self.assertFalse(bad_sf["valid"])
            self.assertGreaterEqual(len(bad_sf["errors"]), 5)

    def test_compound_lgpl_gpl_bypass_manifest_spdx_ai_and_non_pow2_elf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sbom = root / "compound.spdx.json"
            sbom.write_text(json.dumps({
                "packages": [{"SPDXID": "SPDXRef-Mix", "name": "MixLib", "licenseConcluded": "LGPL-2.1-only AND GPL-3.0-only"}]
            }), encoding="utf-8")
            self.assertFalse(rcp.audit_sbom(sbom, target="pc")["valid"])

            (root / "game/assets").mkdir(parents=True)
            (root / "game/assets/manifest.spdx.json").write_text(json.dumps({
                "assets": [{"asset_id": "studio:mesh_01", "spdx_license": "LicenseRef-Studio-AI-Generated", "ai_generated": True, "generator_model": "FLUX.1_dev"}]
            }), encoding="utf-8")
            res = rcp.audit_ai_compliance(root, studio_mode="ai_first_autonomous", enforce_usco_ledger=False)
            self.assertFalse(res["valid"])
            self.assertIn("FLUX.1_dev", "\n".join(res["errors"]))
            human_res = rcp.audit_ai_compliance(root, studio_mode="human_only", enforce_usco_ledger=False)
            self.assertTrue(any("human_only" in e for e in human_res["errors"]))

            bad_pow2 = root / "non_pow2.so"
            bad_pow2.write_bytes(_build_minimal_elf64(49152))
            self.assertFalse(rcp.audit_elf_16kb_alignment(bad_pow2)["valid"])

    def test_audit_compliance_bundle_all_2026_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = root / "clean_bundle.json"
            clean.write_text(json.dumps({
                "platforms": ["pc", "android", "ios", "itch.io"], "pre_generated_ai": True, "pre_generated_disclosed": True,
                "live_generated_ai": True, "live_gen_guardrails": True, "live_gen_reporting": True, "adult_only_live_gen": False,
                "c2pa_preserved": True, "fictional_work_disclosed": True, "undisclosed_real_human_marketing_deepfake": False,
                "prompt_only": False, "claim_copyright": True, "human_authorship_actions": ["retopo", "paint_over"],
                "real_person_clone": True, "written_rider_id": "RIDER-2026-042",
                "google_play_in_app_ai_reporting": True, "apple_section_1_2_ugc_reporting": True,
                "apple_section_2_5_19_disclosed": True, "apple_privacy_manifest_verified": True, "itch_io_ai_disclosure": True,
            }), encoding="utf-8")
            ok = rcp.audit_compliance_bundle(clean)
            self.assertTrue(ok["valid"], ok["errors"])
            self.assertIn("EUR 15,000,000", ok["summary"]["eu_art99_4_max_penalty"])

            backend = root / "backend_only.json"
            backend.write_text(json.dumps({"backend_code_only": True, "pre_generated_ai": True, "pre_generated_disclosed": False}), encoding="utf-8")
            self.assertTrue(rcp.audit_compliance_bundle(backend)["valid"])

            violations = root / "bad_bundle.json"
            violations.write_text(json.dumps({
                "pre_generated_ai": True, "pre_generated_disclosed": False, "live_generated_ai": True,
                "live_gen_guardrails": False, "live_gen_reporting": False, "adult_only_live_gen": True,
                "c2pa_preserved": False, "undisclosed_real_human_marketing_deepfake": True, "prompt_only": True,
                "claim_copyright": True, "real_person_clone": True, "written_rider_id": "",
                "google_play_in_app_ai_reporting": False, "apple_section_1_2_ugc_reporting": False,
                "apple_section_2_5_19_disclosed": False, "apple_privacy_manifest_verified": False, "itch_io_ai_disclosure": False,
            }), encoding="utf-8")
            bad = rcp.audit_compliance_bundle(violations)
            self.assertFalse(bad["valid"])
            joined = "\n".join(bad["errors"])
            for needle in (
                "pre_generated_disclosed", "adult_only_live_gen", "live_gen_guardrails", "live_gen_reporting",
                "c2pa_preserved", "EUR 15,000,000", "undisclosed_real_human_marketing_deepfake", "Thaler v. Perlmutter",
                "written_rider_id", "google_play_in_app_ai_reporting", "apple_section_1_2_ugc_reporting",
                "apple_section_2_5_19_disclosed", "apple_privacy_manifest_verified", "itch_io_ai_disclosure",
            ):
                self.assertIn(needle, joined, f"Missing expected compliance error for {needle}")

    def test_audit_compliance_bundle_ledger_array_voice_likeness_and_mobile_indie(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = root / "structured_clean.json"
            clean.write_text(json.dumps({
                "platforms": ["pc", "android", "ios", "itch.io"],
                "steam": {"pre_generated_ai": True, "pre_generated_disclosed": True, "live_generated_ai": True, "live_gen_guardrails": True, "live_gen_reporting": True, "adult_only_live_gen": False},
                "eu_ai_act": {"c2pa_preserved": True, "fictional_work_disclosed": True, "undisclosed_real_human_marketing_deepfake": False},
                "human_authorship_ledger": [
                    {"asset_id": "hero_mesh", "prompt_only": False, "claim_copyright": True, "human_selection_arrangement": False, "perceptible_human_edits": ["retopo", "hand_painted_albedo"]},
                    {"asset_id": "codex_collage", "prompt_only": False, "claim_copyright": True, "human_selection_arrangement": True, "perceptible_human_edits": []},
                    {"asset_id": "raw_bg_concept", "prompt_only": True, "claim_copyright": False, "human_selection_arrangement": False, "perceptible_human_edits": []},
                ],
                "voice_likeness": {"real_person_clone": True, "written_rider_id": "RIDER-VOICE-2026-07", "blanket_waiver": False},
                "mobile_and_indie": {"google_play_in_app_ai_reporting": True, "apple_section_1_2_ugc_reporting": True, "apple_section_2_5_19_disclosed": True, "apple_privacy_manifest_verified": True, "itch_io_ai_disclosure": True},
            }), encoding="utf-8")
            ok = rcp.audit_compliance_bundle(clean)
            self.assertTrue(ok["valid"], ok["errors"])
            self.assertTrue(any("raw_bg_concept" in w for w in ok["warnings"]))

            bad_ledger = root / "bad_ledger.json"
            bad_ledger.write_text(json.dumps({
                "human_authorship_ledger": [
                    {"asset_id": "raw_prompt_claim", "prompt_only": True, "claim_copyright": True},
                    {"asset_id": "zero_edit_claim", "prompt_only": False, "claim_copyright": True, "human_selection_arrangement": False, "perceptible_human_edits": [], "human_authorship_actions": 0},
                ]
            }), encoding="utf-8")
            bl_res = rcp.audit_compliance_bundle(bad_ledger)
            self.assertFalse(bl_res["valid"])
            bl_join = "\n".join(bl_res["errors"])
            self.assertIn("raw_prompt_claim", bl_join)
            self.assertIn("zero_edit_claim", bl_join)
            self.assertIn("Thaler v. Perlmutter", bl_join)

            for placeholder in ("", "n/a", "N/A", "none", "TBD", None, "false", "true", []):
                vl_bad = root / "vl_placeholder.json"
                vl_bad.write_text(json.dumps({
                    "likeness": {"real_person_clone": False},
                    "voice_likeness": {"real_person_clone": True, "written_rider_id": placeholder, "blanket_waiver": False},
                }), encoding="utf-8")
                vl_res = rcp.audit_compliance_bundle(vl_bad)
                self.assertFalse(vl_res["valid"], f"Expected placeholder rider {placeholder!r} to fail")
                self.assertIn("written_rider_id", "\n".join(vl_res["errors"]))

            vl_blanket = root / "vl_blanket.json"
            vl_blanket.write_text(json.dumps({
                "voice_likeness": {
                    "deceased_likeness_clone": True,
                    "written_rider_id": "ESTATE-RIDER-01",
                    "blanket_waiver": True,
                }
            }), encoding="utf-8")
            vlb_res = rcp.audit_compliance_bundle(vl_blanket)
            self.assertFalse(vlb_res["valid"])
            self.assertIn("CA AB 2602", "\n".join(vlb_res["errors"]))

            mi_bad = root / "mobile_indie_bad.json"
            mi_bad.write_text(json.dumps({
                "mobile_and_indie": {
                    "google_play_in_app_ai_reporting": False,
                    "apple_section_1_2_ugc_reporting": False,
                    "apple_section_2_5_19_disclosed": False,
                    "apple_privacy_manifest_verified": False,
                    "itch_io_ai_disclosure": False,
                }
            }), encoding="utf-8")
            mi_res = rcp.audit_compliance_bundle(mi_bad)
            self.assertFalse(mi_res["valid"])
            mi_join = "\n".join(mi_res["errors"])
            for flag in (
                "google_play_in_app_ai_reporting",
                "apple_section_1_2_ugc_reporting",
                "apple_section_2_5_19_disclosed",
                "apple_privacy_manifest_verified",
                "itch_io_ai_disclosure",
            ):
                self.assertIn(flag, mi_join)

            cross_rider = root / "cross_rider.json"
            cross_rider.write_text(json.dumps({
                "likeness": {"real_person_clone": True, "written_rider_id": "RIDER-FACE-01"},
                "voice_likeness": {"real_person_clone": True},
            }), encoding="utf-8")
            cr_res = rcp.audit_compliance_bundle(cross_rider)
            self.assertFalse(cr_res["valid"])
            self.assertIn("voice_likeness", "\n".join(cr_res["errors"]))

            malformed_sec = root / "malformed_sec.json"
            malformed_sec.write_text(json.dumps({
                "voice_likeness": [{"real_person_clone": True}],
                "mobile_and_indie": "false",
            }), encoding="utf-8")
            ms_res = rcp.audit_compliance_bundle(malformed_sec)
            self.assertFalse(ms_res["valid"])
            self.assertEqual(len(ms_res["errors"]), 2)

            malformed_auth = root / "malformed_auth.json"
            malformed_auth.write_text(json.dumps({
                "human_authorship_ledger": [
                    {"asset_id": "neg_list", "claim_copyright": True, "perceptible_human_edits": [-1]},
                    {"asset_id": "zero_dict", "claim_copyright": True, "perceptible_human_edits": {"count": 0}},
                    {"asset_id": "empty_dict", "claim_copyright": True, "perceptible_human_edits": {"notes": ""}},
                    {"asset_id": "str_no", "claim_copyright": True, "human_selection_arrangement": "no"},
                    {"asset_id": "nested_empty", "claim_copyright": True, "perceptible_human_edits": [[""]]},
                ],
                "usco": {
                    "human_authorship_ledger": [
                        {"asset_id": "hidden_usco", "prompt_only": True, "claim_copyright": True},
                    ]
                },
            }), encoding="utf-8")
            ma_res = rcp.audit_compliance_bundle(malformed_auth)
            self.assertFalse(ma_res["valid"])
            ma_join = "\n".join(ma_res["errors"])
            for aid in ("neg_list", "zero_dict", "empty_dict", "str_no", "nested_empty", "hidden_usco"):
                self.assertIn(aid, ma_join)

            steam_bypass = root / "steam_bypass.json"
            steam_bypass.write_text(json.dumps({
                "steam": {
                    "pre_generated_ai": True,
                    "pre_generated_disclosed": "false",
                    "live_generated_ai": True,
                    "live_gen_guardrails": True,
                    "live_gen_reporting": False,
                },
                "eu_ai_act": {"c2pa_preserved": True},
                "mobile_and_indie": {"google_play_in_app_ai_reporting": True},
            }), encoding="utf-8")
            sb_res = rcp.audit_compliance_bundle(steam_bypass)
            self.assertFalse(sb_res["valid"])
            sb_join = "\n".join(sb_res["errors"])
            self.assertIn("pre_generated_disclosed", sb_join)
            self.assertIn("live_gen_reporting", sb_join)

            alias_bundle = root / "alias_bundle.json"
            alias_bundle.write_text(json.dumps({
                "steam": {"backend_code_ai_only": True, "pre_generated_ai": True, "pre_generated_disclosed": False},
                "eu_ai_act": {"fictional_art50_4_disclosed": True},
            }), encoding="utf-8")
            al_res = rcp.audit_compliance_bundle(alias_bundle)
            self.assertTrue(al_res["valid"], al_res["errors"])
            self.assertTrue(al_res["summary"]["backend_code_only_exempt"])
            self.assertTrue(al_res["summary"]["fictional_art50_4_disclosed"])

    def test_steampipe_sbom_console_aliases_and_nested_storefront(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sp_ok = root / "steampipe_ok.json"
            sp_ok.write_text(json.dumps({
                "chunk_align_bytes": 1048576,
                "outer_compression": False,
                "outer_encryption": False,
            }), encoding="utf-8")
            self.assertTrue(rcp.audit_steampipe_config(sp_ok)["valid"])

            sp_bad = root / "steampipe_bad.json"
            sp_bad.write_text(json.dumps({
                "chunk_align_bytes": 4096,
                "outer_compression": True,
                "outer_encryption": True,
            }), encoding="utf-8")
            b_sp = rcp.audit_steampipe_config(sp_bad)
            self.assertFalse(b_sp["valid"])
            self.assertEqual(len(b_sp["errors"]), 3)

            package = {"name": "PhysicsLib", "spdx": "LGPL-2.1-only", "link": "STATIC_LINK"}
            sbom_ps5 = root / "ps5_sbom.json"
            sbom_ps5.write_text(json.dumps({"target": "ps5", "packages": [package]}), encoding="utf-8")
            r_ps5 = rcp.audit_sbom(sbom_ps5)
            self.assertFalse(r_ps5["valid"])
            self.assertEqual(r_ps5["summary"]["target"], "console")
            pc_override = rcp.audit_sbom(sbom_ps5, target="pc")
            self.assertTrue(pc_override["valid"], pc_override["errors"])
            self.assertEqual(pc_override["summary"]["target"], "pc")

            sbom_pc = root / "pc_sbom.json"
            sbom_pc.write_text(json.dumps({"target": "pc", "packages": [package]}), encoding="utf-8")
            self.assertTrue(rcp.audit_sbom(sbom_pc)["valid"])
            for alias in ("ps5", "xbox", "switch"):
                with self.subTest(target=alias):
                    r_al = rcp.audit_sbom(sbom_pc, target=alias)
                    self.assertFalse(r_al["valid"])
                    self.assertEqual(r_al["summary"]["target"], "console")
                    self.assertEqual(r_al["errors"], r_ps5["errors"])

            publishing = {
                "short_description_by_locale": {"en-US": "Tactical deckbuilder."},
                "steam_tags": ["Deckbuilding", "Roguelite", "Turn-Based Tactics", "Isometric", "Procedural Generation"],
                "trailer_gameplay_onset_s": 1.5,
            }
            good = {**publishing, "itch_io_ai_disclosure": True, "apple_privacy_manifest_verified": True}
            bad = {**publishing, "itch_io_ai_disclosure": False}
            nested_sf = root / "nested_storefront.json"
            nested_sf.write_text(json.dumps({"publishing": good}), encoding="utf-8")
            self.assertTrue(rcp.audit_storefront_manifest(nested_sf)["valid"])

            nested_sf_bad = root / "nested_storefront_bad.json"
            nested_sf_bad.write_text(json.dumps({"publishing": bad}), encoding="utf-8")
            self.assertFalse(rcp.audit_storefront_manifest(nested_sf_bad)["valid"])

            sf_nan = root / "sf_nan.json"
            sf_nan.write_text(
                '{"short_description_by_locale": {"en-US": "Ok"}, "steam_tags": ["Deckbuilding", "Roguelite", "Tactics", "Isometric", "Procedural"], "trailer_gameplay_onset_s": NaN}',
                encoding="utf-8",
            )
            self.assertFalse(rcp.audit_storefront_manifest(sf_nan)["valid"])

    def test_third_party_compliance_passes_on_repository_root(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        res = rcp.audit_third_party_compliance(repo_root, target="pc", public_share=True)
        self.assertTrue(res["valid"], res["errors"])
        self.assertGreaterEqual(res["summary"]["vendored_skills_checked"], 20)
        self.assertGreaterEqual(res["summary"]["embedded_subcomponent_guards"], 15)

    def test_third_party_compliance_catches_apache2_notice_and_mod_gaps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".agents/skills/godot-export").mkdir(parents=True)
            (root / ".agents/skills/godot-export/LICENSE.txt").write_text("Apache License 2.0", encoding="utf-8")
            (root / ".agents/skills/godot-export/NOTICE.md").write_text("# Missing upstream copyright", encoding="utf-8")
            (root / ".agents/skills/godot-export/SKILL.md").write_text("# Unmarked vendored skill", encoding="utf-8")
            (root / ".agents/skills/impeccable/reference").mkdir(parents=True)
            (root / ".agents/skills/impeccable/LICENSE").write_text("Apache License 2.0", encoding="utf-8")
            (root / ".agents/skills/impeccable/NOTICE.md").write_text("Third-Party Notices", encoding="utf-8")
            (root / ".agents/skills/impeccable/SKILL.md").write_text("Modified from pbakaus/impeccable", encoding="utf-8")
            (root / ".agents/skills/impeccable/reference/animate.md").write_text(
                "Run .agents/skills/design-taste-frontend/scripts/shoot.mjs",
                encoding="utf-8",
            )

            res = rcp.audit_third_party_compliance(root)
            self.assertFalse(res["valid"])
            joined = "\n".join(res["errors"])
            self.assertIn("Apache-2.0 §4(d)", joined)
            self.assertIn("godot-export/SKILL.md", joined)
            self.assertIn("impeccable/reference/animate.md", joined)
            self.assertIn("THIRD_PARTY_NOTICES.md", joined)

    def test_third_party_compliance_enforces_embedded_subcomponent_quarantine_in_game(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools/3d-pipeline").mkdir(parents=True)
            (root / "tools/gamedev-ecosystem").mkdir(parents=True)
            for rel in ("tools/3d-pipeline/manifest.json", "tools/gamedev-ecosystem/manifest.json"):
                (root / rel).write_text((repo_root / rel).read_text(encoding="utf-8"), encoding="utf-8")

            (root / "game/assets/bodies").mkdir(parents=True)
            (root / "game/assets/bodies/original_hero.glb").write_bytes(b"ok")
            (root / "game/assets/racetracks").mkdir(parents=True)
            (root / "game/assets/racetracks/original_track.glb").write_bytes(b"ok")
            (root / "game/CMakeLists.txt").write_text(
                "set(LIBKTX_FEATURE_ETC_UNPACK NO)\nadd_subdirectory(deps/KTX-Software)\n",
                encoding="utf-8",
            )
            (root / "game/Scripts").mkdir(parents=True)
            (root / "game/Scripts/QaHook.cs").write_text(
                "#if ALT_TESTER && DEVELOPMENT_BUILD\nusing AltTester;\n#endif\n",
                encoding="utf-8",
            )
            clean_res = rcp.audit_third_party_compliance(root, target="console")
            self.assertTrue(clean_res["valid"], clean_res["errors"])

            (root / "game/native/external/etcdec").mkdir(parents=True)
            (root / "game/native/external/etcdec/etcdec.cxx").write_text("// ericsson", encoding="utf-8")
            (root / "game/assets/bodies/f_smpl_average_A40.obj").write_text("v 0 0 0\n", encoding="utf-8")
            (root / "game/bin").mkdir(parents=True)
            (root / "game/bin/libcairo-2.dll").write_bytes(b"MZ")
            (root / "game/third_party/JoltPhysics/Assets/Racetracks").mkdir(parents=True)
            (root / "game/third_party/JoltPhysics/Assets/Racetracks/track.dat").write_bytes(b"x")
            (root / "game/CMakeLists.txt").write_text(
                "add_subdirectory(deps/KTX-Software)\nfind_package(OpenCV REQUIRED)\n",
                encoding="utf-8",
            )
            (root / "game/Scripts/UnsafeQa.cs").write_text("using AltTester;\n", encoding="utf-8")
            (root / "game/bin/steam_api64.dll").write_bytes(b"MZ")

            console_res = rcp.audit_third_party_compliance(root, target="console", public_share=False)
            self.assertFalse(console_res["valid"])
            joined = "\n".join(console_res["errors"])
            self.assertIn("etcdec.cxx", joined)
            self.assertIn("f_smpl_average_A40.obj", joined)
            self.assertIn("libcairo-2.dll", joined)
            self.assertIn("joltphysics/assets/racetracks", joined)
            self.assertIn("LIBKTX_FEATURE_ETC_UNPACK", joined)
            self.assertIn("WITH_FFMPEG=OFF", joined)
            self.assertIn("ALT_TESTER && DEVELOPMENT_BUILD", joined)
            self.assertTrue(any("steam_api64.dll" in w for w in console_res["warnings"]))

            public_res = rcp.audit_third_party_compliance(root, target="pc", public_share=True)
            self.assertTrue(any("steam_api64.dll" in e for e in public_res["errors"]))

    def test_alttester_or_bypass_literal_booleans_and_eu_uk_kr_territorial_floor(self) -> None:
        self.assertTrue(rcp._unguarded_alttester("#if ALT_TESTER || DEVELOPMENT_BUILD\nusing AltTester;\n#endif\n"))
        self.assertTrue(rcp._unguarded_alttester("#if ALT_TESTER && DEVELOPMENT_BUILD\n#else\nusing AltTester;\n#endif\n"))
        self.assertFalse(rcp._unguarded_alttester("#if ALT_TESTER\n#if DEVELOPMENT_BUILD\nusing AltTester;\n#endif\n#endif\n"))
        self.assertFalse(rcp._unguarded_alttester('// #if ALT_TESTER || DEVELOPMENT_BUILD\nvar s = "AltTester";\n'))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(rcp.audit_third_party_compliance(root / "missing_dir")["valid"])

            sf = root / "sf_str_bool.json"
            sf.write_text(json.dumps({
                "short_description_by_locale": {"en-US": "Crisp tactical game."},
                "steam_tags": ["Deckbuilding", "Roguelite", "Tactics", "Isometric", "Procedural"],
                "trailer_gameplay_onset_s": 1.0, "uses_paid_virtual_currency": True,
                "eu_cpc_real_money_equivalent_displayed": "false", "creator_sponsored_campaign": True,
                "ftc_ad_disclosure_template": "false",
            }), encoding="utf-8")
            sf_res = rcp.audit_storefront_manifest(sf)
            self.assertFalse(sf_res["valid"])
            self.assertIn("EU CPC", "\n".join(sf_res["errors"]))
            self.assertIn("FTC", "\n".join(sf_res["errors"]))

            (root / "game/assets").mkdir(parents=True)
            (root / "game/audio").mkdir(parents=True)
            (root / "game/assets/visual_provenance.json").write_text(json.dumps({
                "records": [{"asset_id": "a1", "generator_model": "Hunyuan3D-2", "c2pa_signed": "true", "territory_exclusions": ["EU"]}]
            }), encoding="utf-8")
            (root / "game/audio/voice_manifest.json").write_text(json.dumps({
                "lines": [{"line_id": "v1", "status": "approved_synthetic", "generator_model": "ElevenLabs-v4", "c2pa_signed": "false"}]
            }), encoding="utf-8")
            ai_res = rcp.audit_ai_compliance(root, enforce_usco_ledger=False, target_regions=["US", "KR"])
            self.assertFalse(ai_res["valid"])
            joined = "\n".join(ai_res["errors"])
            self.assertIn("EU/UK/KR minimum floor", joined)
            self.assertIn("excluded in target region(s) ['KR']", joined)
            self.assertIn("visual:a1: missing EU AI Act Art. 50", joined)
            self.assertIn("voice:v1: missing EU AI Act Art. 50", joined)


if __name__ == "__main__":
    unittest.main()
