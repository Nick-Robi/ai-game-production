#!/usr/bin/env python3
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import grading_rubric as gr


def _base_report(**overrides: object) -> dict:
    rep: dict = {
        "schema_version": "1.0.0",
        "grading_id": "grade-hero-001",
        "domain": "realistic_3d_humanoid",
        "artifact_paths": ["assets/characters/hero/hero.glb"],
        "author_role": "character_artist",
        "reviewer_role": "art_director",
        "author_model": "gemini-4-neon",
        "reviewer_model": "claude-opus-5-5",
        "raw_score": 8.0,
        "previous_score": None,
        "evidence": [
            {
                "type": "oracle",
                "ref": "qa_check.py --json -> pass=true, 0 errors",
                "verified": True,
                "summary": "Headless mesh and UV QA passed with zero defects",
            },
            {
                "type": "render",
                "ref": "renders/hero_review_sheet.png",
                "verified": True,
                "summary": "6-angle studio lookdev sheet verified",
            },
        ],
        "defect_flags": [],
        "defects": [],
        "gaps_to_10": [
            "Micro-skin pore roughness map lacks oblique specular breakup compared to GTA VI hero faces"
        ],
        "market_benchmark_parity_proof": "",
        "rationale": (
            "Strong silhouette and clean UV layout with verified PBR response, though pore detail and "
            "eyelash layering still trail flagship AAA hero parity."
        ),
    }
    rep.update(overrides)
    return rep


def _base_qa_object(**overrides: object) -> dict:
    obj: dict = {
        "verts": 8,
        "faces": 6,
        "tris": 12,
        "ngons": 0,
        "boundary_edges": 0,
        "nonmanifold_edges": 0,
        "wire_edges": 0,
        "loose_verts": 0,
        "degenerate_faces": 0,
        "zero_length_edges": 0,
        "inconsistent_normals_edges": 0,
        "duplicate_verts": 0,
        "islands": 1,
        "inside_out_islands": 0,
        "scale": [1.0, 1.0, 1.0],
        "materials": 1,
        "uv_maps": 1,
        "uv_uses_udim": False,
        "uv_oob_pct": 0.0,
        "uv_far_oob_pct": 0.0,
        "uv_zero_area_faces": 0,
        "uv_overlap_pct": 0.0,
        "uv_coverage_pct": 37.5,
        "uv_islands": 1,
        "uv_stretched_area_pct": 0.0,
        "uv_stretch_p95": 1.0,
        "uv_island_area_distortion_p95": 1.0,
    }
    obj.update(overrides)
    return obj


def _base_qa_payload(obj_overrides: dict | None = None, **overrides: object) -> dict:
    payload: dict = {
        "ok": True,
        "pass": True,
        "full_qa_verified": True,
        "skipped_checks": [],
        "hard_cap_defects": [],
        "max_market_score_cap": 10.0,
        "errors": [],
        "warnings": [],
        "ground_z": 0.0,
        "zfighting": [],
        "floating": [],
        "back_to_back": [],
        "enclosed": [],
        "objects": {"Asset": _base_qa_object(**(obj_overrides or {}))},
    }
    payload.update(overrides)
    return payload


GOLDEN_QA_SCENARIOS: dict[str, dict] = {
    "S1_clean": _base_qa_payload(),
    "S2_far_oob": _base_qa_payload(
        {"uv_oob_pct": 100.0, "uv_far_oob_pct": 100.0, "uv_coverage_pct": 0.0},
        **{
            "pass": False,
            "hard_cap_defects": ["improper_texture_mapping", "uv_stretch_or_overlap"],
            "max_market_score_cap": 2.9,
            "errors": [
                "Asset: 100.0% non-UDIM UVs far outside [0,1] (uv_stretch_or_overlap)"
            ],
        },
    ),
    "S3_no_uv_flag": {
        "ok": True,
        "pass": False,
        "full_qa_verified": False,
        "skipped_checks": ["uv"],
        "hard_cap_defects": ["unverified_evidence"],
        "max_market_score_cap": 2.9,
        "errors": [],
        "warnings": [
            "skipped_checks=['uv']: --no-uv passed on profile='game'; full_qa_verified=False"
        ],
        "ground_z": 0.0,
        "zfighting": [],
        "floating": [],
        "back_to_back": [],
        "enclosed": [],
        "objects": {
            "Asset": {
                "verts": 8,
                "faces": 6,
                "tris": 12,
                "ngons": 0,
                "boundary_edges": 0,
                "nonmanifold_edges": 0,
                "wire_edges": 0,
                "loose_verts": 0,
                "degenerate_faces": 0,
                "zero_length_edges": 0,
                "inconsistent_normals_edges": 0,
                "duplicate_verts": 0,
                "islands": 1,
                "inside_out_islands": 0,
                "scale": [1.0, 1.0, 1.0],
                "materials": 1,
            }
        },
    },
    "S4_max_tris_skipped": _base_qa_payload(
        **{
            "pass": False,
            "full_qa_verified": False,
            "skipped_checks": ["zfighting", "floating"],
            "hard_cap_defects": ["unverified_evidence"],
            "max_market_score_cap": 2.9,
            "warnings": [
                "skipped_checks=['zfighting', 'floating']: 12 tris > max_tris 4; full_qa_verified=False"
            ],
        }
    ),
    "S5_stretch": _base_qa_payload(
        {
            "uv_coverage_pct": 25.2,
            "uv_islands": 3,
            "uv_stretched_area_pct": 33.33,
            "uv_stretch_p95": 50.0,
        },
        **{
            "pass": False,
            "hard_cap_defects": ["improper_texture_mapping", "uv_stretch_or_overlap"],
            "max_market_score_cap": 2.9,
            "errors": [
                "Asset: severe UV stretch/smear on 33.33% of 3D surface "
                "(p95 stretch=50.0x, island area distortion p95=1.0x; improper_texture_mapping / uv_stretch_or_overlap)"
            ],
        },
    ),
    "S6_slight_oob": _base_qa_payload(
        {"uv_oob_pct": 8.33, "uv_far_oob_pct": 0.0, "uv_coverage_pct": 36.9},
        **{"warnings": ["Asset: 8.33% UVs slightly outside [0,1]"]},
    ),
    "S7_overlap7_warning": _base_qa_payload(
        {"uv_overlap_pct": 7.0},
        **{
            "warnings": [
                "Asset: ~7.0% UV overlap (ok only if mirrored/stacked on purpose; bakes break)"
            ]
        },
    ),
    "S8_moderate_stretch_warning": _base_qa_payload(
        {"uv_stretched_area_pct": 4.0},
        **{
            "warnings": [
                "Asset: moderate UV stretch on 4.0% of 3D surface (p95 stretch=2.1x)"
            ]
        },
    ),
    "S9_overlap1pct_silent": _base_qa_payload({"uv_overlap_pct": 1.2}),
    "S10_no_faces": _base_qa_payload(
        **{
            "pass": False,
            "hard_cap_defects": ["placeholder_or_stub_artifact"],
            "max_market_score_cap": 2.9,
            "errors": ["Asset: mesh has no faces"],
        }
    ),
}


class GradingRubricCoreTests(unittest.TestCase):
    def test_domain_anchors_contain_all_five_domains(self) -> None:
        self.assertEqual(
            set(gr.DOMAIN_ANCHORS.keys()),
            {
                "realistic_3d_humanoid",
                "stylized_3d_character", "3d_prop_environment",
                "web_app_ui",
                "engineering_code",
                "writing_narrative_spec",
            },
        )
        self.assertIn("Grand Theft Auto VI", gr.DOMAIN_ANCHORS["realistic_3d_humanoid"]["benchmark_10"])
        self.assertIn("Super Mario 64", gr.DOMAIN_ANCHORS["realistic_3d_humanoid"]["discard_below_4"])

    def test_improper_texture_mapping_clamps_to_2_9_and_triggers_discard(self) -> None:
        rep = _base_report(
            raw_score=10.0,
            defect_flags=["improper_texture_mapping"],
            gaps_to_10=["Fix stretched chest UVs and improper albedo mapping."],
        )
        res = gr.evaluate_grading_report(rep)
        self.assertTrue(res["valid"])
        self.assertEqual(res["final_score"], 2.9)
        self.assertTrue(res["was_clamped"])
        self.assertEqual(res["verdict"], "FAIL")
        self.assertEqual(res["action"], "DISCARD")
        self.assertTrue(res["trigger_deep_research"])
        self.assertIn("improper_texture_mapping", res["effective_defect_flags"])

    def test_sm64_tier_clamps_to_3_9_and_triggers_discard(self) -> None:
        rep = _base_report(
            raw_score=9.0,
            defect_flags=["retro_low_poly_sm64_tier"],
            gaps_to_10=["Rebuild humanoid proportions and silhouette from scratch."],
        )
        res = gr.evaluate_grading_report(rep)
        self.assertTrue(res["valid"])
        self.assertEqual(res["final_score"], 3.9)
        self.assertEqual(res["action"], "DISCARD")
        self.assertTrue(res["trigger_deep_research"])

    def test_zero_verified_evidence_clamps_to_2_9(self) -> None:
        rep = _base_report(
            raw_score=9.2,
            evidence=[
                {"type": "render", "ref": "renders/unverified_preview.png", "verified": False}
            ],
        )
        res = gr.evaluate_grading_report(rep)
        self.assertTrue(res["valid"])
        self.assertEqual(res["final_score"], 2.9)
        self.assertEqual(res["action"], "DISCARD")
        self.assertIn("unverified_evidence", res["effective_defect_flags"])

    def test_objective_progress_computes_delta_without_inflation_error(self) -> None:
        rep = _base_report(
            raw_score=8.5,
            previous_score=6.0,
            rationale=(
                "Anatomical proportions, edge flow, and PBR roughness response now reach strong commercial "
                "quality; remaining gaps are micro-pore normal detail and eyelash cards."
            ),
        )
        res_default = gr.evaluate_grading_report(rep)
        self.assertTrue(res_default["valid"], res_default["errors"])
        self.assertEqual(res_default["final_score"], 8.5)
        self.assertEqual(res_default["delta_vs_previous"], 2.5)
        self.assertEqual(res_default["action"], "ITERATE")

        res_85 = gr.evaluate_grading_report(rep, pass_threshold=8.5)
        self.assertTrue(res_85["valid"], res_85["errors"])
        self.assertEqual(res_85["verdict"], "PASS")
        self.assertEqual(res_85["action"], "ACCEPT")

    def test_ten_out_of_ten_valid_with_oracle_plus_inspection_and_parity_proof(self) -> None:
        rep = _base_report(
            raw_score=10.0,
            gaps_to_10=[],
            market_benchmark_parity_proof=(
                "Side-by-side lookdev turntables under studio HDRI match Grand Theft Auto VI hero "
                "anatomical fidelity, pore specular breakup, and zero-defect Blender QA output."
            ),
        )
        res = gr.evaluate_grading_report(rep)
        self.assertTrue(res["valid"], res["errors"])
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["action"], "ACCEPT")
        self.assertEqual(res["final_score"], 10.0)
        self.assertTrue(res["cross_family_verified"])

    def test_ten_out_of_ten_requires_two_evidence_and_parity_proof(self) -> None:
        rep_one_ev = _base_report(
            raw_score=10.0,
            gaps_to_10=[],
            evidence=[{"type": "oracle", "ref": "qa_check.py pass=true", "verified": True}],
            market_benchmark_parity_proof=(
                "Concrete side-by-side benchmark proof matching flagship commercial quality across all checks."
            ),
        )
        res_one = gr.evaluate_grading_report(rep_one_ev)
        self.assertFalse(res_one["valid"])
        self.assertEqual(res_one["verdict"], "REJECT")

        rep_no_proof = _base_report(raw_score=10.0, gaps_to_10=[], market_benchmark_parity_proof="")
        res_no_proof = gr.evaluate_grading_report(rep_no_proof)
        self.assertFalse(res_no_proof["valid"])
        self.assertEqual(res_no_proof["verdict"], "REJECT")

    def test_sub_ten_requires_non_empty_gaps_to_10(self) -> None:
        rep = _base_report(raw_score=8.0, gaps_to_10=[])
        res = gr.evaluate_grading_report(rep)
        self.assertFalse(res["valid"])
        self.assertEqual(res["verdict"], "REJECT")


class GradingRubricLoopholeRegressionTests(unittest.TestCase):
    def test_l1_payload_cannot_supply_or_lower_pass_threshold(self) -> None:
        rep = _base_report(
            raw_score=5.0,
            pass_threshold=5.0,
            evidence=[{"type": "oracle", "ref": "qa_check.py pass=true", "verified": True}],
        )
        res = gr.evaluate_grading_report(rep)
        self.assertFalse(res["valid"])
        self.assertEqual(res["verdict"], "REJECT")
        self.assertTrue(any("pass_threshold" in e for e in res["errors"]))

        res_low_caller = gr.evaluate_grading_report(_base_report(raw_score=8.0), pass_threshold=5.0)
        self.assertFalse(res_low_caller["valid"])
        self.assertEqual(res_low_caller["verdict"], "REJECT")

    def test_l2_ten_out_of_ten_rejects_non_empty_gaps_to_10(self) -> None:
        rep = _base_report(
            raw_score=10.0,
            gaps_to_10=["Minor pore detail missing on ear lobe"],
            market_benchmark_parity_proof=(
                "Concrete side-by-side benchmark parity verification across all camera angles and shaders."
            ),
        )
        res = gr.evaluate_grading_report(rep)
        self.assertFalse(res["valid"])
        self.assertEqual(res["verdict"], "REJECT")
        self.assertTrue(any("gaps_to_10" in e for e in res["errors"]))

    def test_l3_same_family_accept_and_ten_rejected_unless_caller_allows(self) -> None:
        rep_10 = _base_report(
            raw_score=10.0,
            author_model="gemini-4-neon",
            reviewer_model="gemini-4-carbon",
            gaps_to_10=[],
            market_benchmark_parity_proof=(
                "Side-by-side lookdev turntables match Grand Theft Auto VI flagship commercial hero quality."
            ),
        )
        res_block = gr.evaluate_grading_report(rep_10)
        self.assertFalse(res_block["valid"])
        self.assertEqual(res_block["verdict"], "REJECT")

        rep_85 = _base_report(
            raw_score=8.5,
            author_model="gemini-4-neon",
            reviewer_model="gemini-4-carbon",
        )
        res_85_block = gr.evaluate_grading_report(rep_85, pass_threshold=8.5)
        self.assertFalse(res_85_block["valid"])
        self.assertEqual(res_85_block["verdict"], "REJECT")

        res_85_attested = gr.evaluate_grading_report(
            rep_85, pass_threshold=8.5, allow_single_family=True
        )
        self.assertTrue(res_85_attested["valid"], res_85_attested["errors"])
        self.assertEqual(res_85_attested["action"], "ACCEPT")

    def test_l4_omitted_or_unknown_model_families_rejected_for_accept_and_ten(self) -> None:
        rep_missing = _base_report(
            raw_score=10.0,
            author_model=None,
            reviewer_model=None,
            gaps_to_10=[],
            market_benchmark_parity_proof=(
                "Side-by-side lookdev turntables match Grand Theft Auto VI flagship commercial hero quality."
            ),
        )
        res = gr.evaluate_grading_report(rep_missing)
        self.assertFalse(res["valid"])
        self.assertEqual(res["verdict"], "REJECT")

        rep_unknown = _base_report(
            raw_score=8.5,
            author_model="mystery-local-llm",
            reviewer_model="claude-opus-5-5",
        )
        res_unk = gr.evaluate_grading_report(rep_unknown, pass_threshold=8.5)
        self.assertFalse(res_unk["valid"])
        self.assertEqual(res_unk["verdict"], "REJECT")

    def test_l5_scaffold_placeholders_and_trivial_proof_rejected(self) -> None:
        scaf = gr.build_scaffold("realistic_3d_humanoid")
        scaf["raw_score"] = 10.0
        scaf["author_role"] = "character_artist"
        scaf["reviewer_role"] = "art_director"
        scaf["author_model"] = "gemini-4-neon"
        scaf["reviewer_model"] = "claude-opus-5-5"
        scaf["evidence"][0]["verified"] = True
        scaf["evidence"].append(
            {"type": "render", "ref": "<replace-with-render-path>", "verified": True}
        )
        scaf["gaps_to_10"] = []
        scaf["market_benchmark_parity_proof"] = "n/a"
        res = gr.evaluate_grading_report(scaf)
        self.assertFalse(res["valid"])
        self.assertEqual(res["verdict"], "REJECT")
        self.assertGreaterEqual(len(res["errors"]), 4)

        rep_short_proof = _base_report(
            raw_score=10.0,
            gaps_to_10=[],
            market_benchmark_parity_proof="Matches AAA.",
        )
        res_short = gr.evaluate_grading_report(rep_short_proof)
        self.assertFalse(res_short["valid"])
        self.assertEqual(res_short["verdict"], "REJECT")

    def test_l6_and_n12_relative_inflation_paraphrases_and_structural_guards(self) -> None:
        paraphrases = [
            (6.0, "Much better than the previous iteration, so an 8.5 is fair for this hero asset."),
            (6.0, "Massive improvement from last round across silhouette and lighting fidelity."),
            (6.0, "Way better than v1 overall and this score should reflect the progress achieved."),
            (6.0, "Compared to the previous 6.0 this is a big step up in overall mesh presentation."),
            (6.0, "Considerably more polished than iteration one across all facial details."),
            (6.0, "Up from 2.0 after the UV and retopo fixes landed cleanly."),
            (6.0, "Versus the prior attempt this is far stronger across silhouette and shading."),
            (6.0, "The fixes since round one make this an 8.5 on our commercial rubric."),
            (6.0, "Relative to round one this character silhouette and lighting look strong."),
            (6.0, "Now miles ahead of the earlier draft across materials and topology."),
            (6.0, "A clear leap beyond v1 in skin shader calibration and lighting response."),
        ]
        for prev_score, rationale in paraphrases:
            with self.subTest(prev_score=prev_score, rationale=rationale):
                rep = _base_report(raw_score=8.5, previous_score=prev_score, rationale=rationale)
                res = gr.evaluate_grading_report(rep, pass_threshold=8.5)
                self.assertFalse(res["valid"])
                self.assertEqual(res["verdict"], "REJECT")
                self.assertTrue(res["relative_inflation_detected"])

        discard_carry = _base_report(
            raw_score=8.5,
            previous_score=2.0,
            rationale=(
                "Clean anatomical silhouette and verified UV layout with minor eyelash card density gaps."
            ),
        )
        res_dc = gr.evaluate_grading_report(discard_carry)
        self.assertFalse(res_dc["valid"])
        self.assertEqual(res_dc["verdict"], "REJECT")
        self.assertTrue(res_dc["relative_inflation_detected"])

        jump_two_ev = _base_report(
            raw_score=8.6,
            previous_score=5.2,
            rationale=(
                "Clean anatomical silhouette and verified UV layout with minor eyelash card density gaps."
            ),
        )
        res_j2 = gr.evaluate_grading_report(jump_two_ev, pass_threshold=8.5)
        self.assertFalse(res_j2["valid"])
        self.assertEqual(res_j2["verdict"], "REJECT")
        self.assertTrue(any("Score jump >= +3.0" in e for e in res_j2["errors"]))

        jump_three_ev = copy.deepcopy(jump_two_ev)
        jump_three_ev["evidence"].append(
            {
                "type": "cli_output",
                "ref": "rig_pipeline.py validate -> 0 errors",
                "verified": True,
            }
        )
        res_j3 = gr.evaluate_grading_report(jump_three_ev, pass_threshold=8.5)
        self.assertTrue(res_j3["valid"], res_j3["errors"])
        self.assertEqual(res_j3["action"], "ACCEPT")

    def test_l7_self_review_blocked_across_role_formatting_variants(self) -> None:
        variants = [
            ("character_artist", "character_artist"),
            ("character_artist", "character-artist"),
            ("character_artist", "Character Artist"),
            ("  Character-Artist ", "character_artist"),
        ]
        for author, reviewer in variants:
            with self.subTest(author=author, reviewer=reviewer):
                rep = _base_report(author_role=author, reviewer_role=reviewer)
                res = gr.evaluate_grading_report(rep)
                self.assertFalse(res["valid"])
                self.assertEqual(res["verdict"], "REJECT")
                self.assertTrue(any("Self-review forbidden" in e for e in res["errors"]))

    def test_n1_critical_and_high_defects_without_flag_and_defects_at_ten_rejected(self) -> None:
        rep_10_crit = _base_report(
            raw_score=10.0,
            gaps_to_10=[],
            defects=[{"severity": "critical", "description": "Fingers melt at 140-degree elbow pose"}],
            market_benchmark_parity_proof=(
                "Side-by-side lookdev turntables match Grand Theft Auto VI flagship commercial hero quality."
            ),
        )
        res_10 = gr.evaluate_grading_report(rep_10_crit)
        self.assertFalse(res_10["valid"])
        self.assertEqual(res_10["verdict"], "REJECT")
        self.assertEqual(res_10["final_score"], 2.9)
        self.assertIn("critical_contract_violation", res_10["effective_defect_flags"])

        rep_9_crit = _base_report(
            raw_score=9.0,
            defects=[{"severity": "critical", "description": "Fingers melt at 140-degree elbow pose"}],
        )
        res_9 = gr.evaluate_grading_report(rep_9_crit, pass_threshold=9.0)
        self.assertFalse(res_9["valid"])
        self.assertEqual(res_9["verdict"], "REJECT")
        self.assertEqual(res_9["final_score"], 2.9)

        rep_high_unflagged = _base_report(
            raw_score=8.5,
            defects=[{"severity": "high", "description": "Severe shoulder seam crack during raise"}],
        )
        res_hi = gr.evaluate_grading_report(rep_high_unflagged, pass_threshold=8.5)
        self.assertFalse(res_hi["valid"])
        self.assertEqual(res_hi["verdict"], "REJECT")

        rep_10_low = _base_report(
            raw_score=10.0,
            gaps_to_10=[],
            defects=[{"severity": "low", "description": "Minor specular highlight inconsistency"}],
            market_benchmark_parity_proof=(
                "Side-by-side lookdev turntables match Grand Theft Auto VI flagship commercial hero quality."
            ),
        )
        res_10_low = gr.evaluate_grading_report(rep_10_low)
        self.assertFalse(res_10_low["valid"])
        self.assertEqual(res_10_low["verdict"], "REJECT")

    def test_n2_validate_grading_binding_enforces_author_artifacts_sha_domain_and_model(self) -> None:
        rep = _base_report(commit_sha="abcdef123456")
        self.assertEqual(
            gr.validate_grading_binding(
                rep,
                expected_author_role="character-artist",
                expected_artifacts=["./assets/characters/hero/hero.glb"],
                expected_commit_sha="abcdef1234567890",
                allowed_domains={"realistic_3d_humanoid", "stylized_3d_character"},
                expected_reviewer_model="claude-opus-5-5",
            ),
            [],
        )

        mismatched = gr.validate_grading_binding(
            rep,
            expected_author_role="audio_director",
            expected_artifacts=["assets/characters/hero/other.glb"],
            expected_commit_sha="9999999",
            allowed_domains={"web_app_ui"},
            expected_reviewer_model="gpt-6.2-astra",
        )
        self.assertEqual(len(mismatched), 5)

    def test_n3_duplicate_evidence_and_inspection_only_ten_rejected(self) -> None:
        dup_ev = {"type": "oracle", "ref": "qa_check.py --json -> pass=true", "verified": True}
        rep_dup = _base_report(
            raw_score=10.0,
            gaps_to_10=[],
            evidence=[dup_ev, copy.deepcopy(dup_ev)],
            market_benchmark_parity_proof=(
                "Side-by-side lookdev turntables match Grand Theft Auto VI flagship commercial hero quality."
            ),
        )
        res_dup = gr.evaluate_grading_report(rep_dup)
        self.assertFalse(res_dup["valid"])
        self.assertEqual(res_dup["verified_evidence_count"], 1)
        self.assertEqual(res_dup["verdict"], "REJECT")

        rep_insp_only = _base_report(
            raw_score=10.0,
            gaps_to_10=[],
            evidence=[
                {"type": "direct_inspection", "ref": "renders/front.png", "verified": True},
                {"type": "direct_inspection", "ref": "renders/back.png", "verified": True},
            ],
            market_benchmark_parity_proof=(
                "Side-by-side lookdev turntables match Grand Theft Auto VI flagship commercial hero quality."
            ),
        )
        res_io = gr.evaluate_grading_report(rep_insp_only)
        self.assertFalse(res_io["valid"])
        self.assertEqual(res_io["verdict"], "REJECT")
        self.assertTrue(any("oracle-type" in e for e in res_io["errors"]))

    def test_n6_html_tags_in_web_ui_critique_are_not_false_placeholders(self) -> None:
        rep = _base_report(
            domain="web_app_ui",
            artifact_paths=["product/src/components/ActionBar.tsx"],
            author_role="ui_designer",
            reviewer_role="qa_lead",
            raw_score=8.5,
            gaps_to_10=["Add <dialog> focus trap and restore focus on Escape key press"],
            rationale=(
                "The <button> press state lacks scale(0.96) tactile feedback and <dialog> focus restoration "
                "trails Linear flagship keyboard polish."
            ),
        )
        res = gr.evaluate_grading_report(rep, pass_threshold=8.5)
        self.assertTrue(res["valid"], res["errors"])
        self.assertEqual(res["action"], "ACCEPT")

    def test_n13_nan_scores_and_cyrillic_homoglyph_roles_rejected(self) -> None:
        rep_nan = _base_report(previous_score=math.nan)
        res_nan = gr.evaluate_grading_report(rep_nan)
        self.assertFalse(res_nan["valid"])
        self.assertEqual(res_nan["verdict"], "REJECT")

        rep_inf = _base_report(raw_score=math.inf)
        res_inf = gr.evaluate_grading_report(rep_inf)
        self.assertFalse(res_inf["valid"])
        self.assertEqual(res_inf["verdict"], "REJECT")

        rep_homoglyph = _base_report(
            author_role="character_artist",
            reviewer_role="character_art\u0456st",
        )
        res_hg = gr.evaluate_grading_report(rep_homoglyph)
        self.assertFalse(res_hg["valid"])
        self.assertEqual(res_hg["verdict"], "REJECT")
        self.assertTrue(any("ASCII" in e for e in res_hg["errors"]))

    def test_r2_visual_artifact_paths_and_extensions_coverage(self) -> None:
        self.assertTrue(gr.has_visual_asset_artifacts(["game/viewer/public/models/hero.glb"]))
        self.assertTrue(gr.has_visual_asset_artifacts(["game/assets/textures/hero_albedo.jpg"]))
        self.assertTrue(gr.has_visual_asset_artifacts(["public/og/hero.png"]))
        self.assertTrue(gr.has_visual_asset_artifacts(["product/assets/hero.jpg"]))
        self.assertTrue(gr.has_visual_asset_artifacts(["ui/icons/logo.svg"]))
        self.assertTrue(gr.has_visual_asset_artifacts(["renders/turntable.mp4"]))
        self.assertTrue(gr.has_visual_asset_artifacts(["textures/normal.ktx2"]))
        self.assertTrue(gr.has_visual_asset_artifacts(["characters/hero.glb"]))
        self.assertTrue(gr.has_visual_asset_artifacts(["exports/weapon.fbx"]))
        self.assertFalse(gr.has_visual_asset_artifacts(["scripts/grading_rubric.py"]))
        self.assertFalse(gr.has_visual_asset_artifacts(["docs/architecture.md"]))

    def test_gap1_trivial_short_ref_and_reused_ref_across_oracle_and_inspection_rejected(self) -> None:
        rep_short = _base_report(
            raw_score=8.5,
            evidence=[
                {"type": "qa_check_json", "ref": "x", "verified": True},
                {"type": "render_inspection", "ref": "renders/hero_sheet.png", "verified": True},
            ],
        )
        res_short = gr.evaluate_grading_report(rep_short, pass_threshold=8.5)
        self.assertFalse(res_short["valid"])
        self.assertEqual(res_short["verdict"], "REJECT")

        rep_same_ref = _base_report(
            raw_score=10.0,
            gaps_to_10=[],
            evidence=[
                {"type": "qa_check_json", "ref": "same-evidence-ref-string", "verified": True},
                {"type": "render_inspection", "ref": "same-evidence-ref-string", "verified": True},
            ],
            market_benchmark_parity_proof=(
                "Side-by-side lookdev turntables match Grand Theft Auto VI flagship commercial hero quality."
            ),
        )
        res_same = gr.evaluate_grading_report(rep_same_ref)
        self.assertFalse(res_same["valid"])
        self.assertEqual(res_same["verdict"], "REJECT")
        self.assertTrue(any("distinct" in e for e in res_same["errors"]))

    def test_gap2_binding_requires_commit_sha_when_handoff_specifies_commit_sha(self) -> None:
        rep_no_sha = _base_report()
        rep_no_sha.pop("commit_sha", None)
        errs = gr.validate_grading_binding(
            rep_no_sha,
            expected_author_role="character_artist",
            expected_artifacts=["assets/characters/hero/hero.glb"],
            expected_commit_sha="abcdef123456",
        )
        self.assertTrue(any("commit_sha is required" in e for e in errs))

    def test_r3_disjoint_evidence_vocabulary_blocks_substring_spoofs(self) -> None:
        self.assertTrue(gr.ORACLE_EVIDENCE_TYPES.isdisjoint(gr.INSPECTION_EVIDENCE_TYPES))

        for spoof_type in ("manual_check", "latest_screenshot"):
            with self.subTest(spoof_type=spoof_type):
                rep = _base_report(
                    raw_score=10.0,
                    gaps_to_10=[],
                    evidence=[
                        {"type": spoof_type, "ref": "renders/front.png", "verified": True},
                        {"type": spoof_type, "ref": "renders/back.png", "verified": True},
                    ],
                    market_benchmark_parity_proof=(
                        "Side-by-side lookdev turntables match Grand Theft Auto VI flagship commercial hero quality."
                    ),
                )
                res = gr.evaluate_grading_report(rep)
                self.assertFalse(res["valid"])
                self.assertEqual(res["verdict"], "REJECT")
                self.assertTrue(any("oracle-type" in e for e in res["errors"]))

    def test_r4_severity_hard_ceilings_override_low_cap_flags(self) -> None:
        rep_crit = _base_report(
            domain="engineering_code",
            raw_score=9.0,
            defects=[
                {
                    "severity": "critical",
                    "flag": "dead_or_redundant_code",
                    "description": "Critical unreachable error handler leaves corrupt save state",
                }
            ],
        )
        res_crit = gr.evaluate_grading_report(rep_crit)
        self.assertTrue(res_crit["valid"], res_crit["errors"])
        self.assertEqual(res_crit["final_score"], 2.9)
        self.assertEqual(res_crit["action"], "DISCARD")
        self.assertTrue(res_crit["trigger_deep_research"])

        rep_high = _base_report(
            domain="engineering_code",
            raw_score=9.0,
            defects=[
                {
                    "severity": "high",
                    "flag": "dead_or_redundant_code",
                    "description": "High-severity duplicated state machine diverges on reconnect",
                }
            ],
        )
        res_high = gr.evaluate_grading_report(rep_high)
        self.assertTrue(res_high["valid"], res_high["errors"])
        self.assertEqual(res_high["final_score"], 4.9)
        self.assertEqual(res_high["action"], "DISCARD")
        self.assertTrue(res_high["trigger_deep_research"])

    def test_r5_expected_reviewer_model_enforced_in_api_and_cli(self) -> None:
        rep = _base_report(raw_score=8.5, reviewer_model="claude-opus-5-5")
        res_ok = gr.evaluate_grading_report(
            rep, pass_threshold=8.5, expected_reviewer_model="claude-opus-5-5"
        )
        self.assertTrue(res_ok["valid"], res_ok["errors"])
        self.assertEqual(res_ok["action"], "ACCEPT")

        res_bad = gr.evaluate_grading_report(
            rep, pass_threshold=8.5, expected_reviewer_model="gpt-6.2-astra"
        )
        self.assertFalse(res_bad["valid"])
        self.assertEqual(res_bad["verdict"], "REJECT")
        self.assertTrue(any("expected runtime reviewer model" in e for e in res_bad["errors"]))

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "rep.json"
            p.write_text(json.dumps(rep), encoding="utf-8")
            proc_bad = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts/grading_rubric.py"),
                    "evaluate",
                    str(p),
                    "--pass-threshold",
                    "8.5",
                    "--expected-reviewer-model",
                    "gpt-6.2-astra",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_bad.returncode, 1)
            self.assertEqual(json.loads(proc_bad.stdout)["verdict"], "REJECT")


class BlenderQaBridgeGoldenTests(unittest.TestCase):
    def test_golden_s1_through_s10_matrix(self) -> None:
        expectations = {
            "S1_clean": ("PASS", "ACCEPT", 10.0, True, [], False),
            "S2_far_oob": (
                "FAIL",
                "DISCARD",
                2.9,
                True,
                ["improper_texture_mapping", "uv_stretch_or_overlap"],
                True,
            ),
            "S3_no_uv_flag": ("FAIL", "DISCARD", 2.9, False, ["unverified_evidence"], True),
            "S4_max_tris_skipped": ("FAIL", "DISCARD", 2.9, False, ["unverified_evidence"], True),
            "S5_stretch": (
                "FAIL",
                "DISCARD",
                2.9,
                True,
                ["improper_texture_mapping", "uv_stretch_or_overlap"],
                True,
            ),
            "S6_slight_oob": ("PASS", "ACCEPT", 10.0, True, [], False),
            "S7_overlap7_warning": ("PASS", "ACCEPT", 10.0, True, [], False),
            "S8_moderate_stretch_warning": ("PASS", "ACCEPT", 10.0, True, [], False),
            "S9_overlap1pct_silent": ("PASS", "ACCEPT", 10.0, True, [], False),
            "S10_no_faces": ("FAIL", "DISCARD", 2.9, True, ["placeholder_or_stub_artifact"], True),
        }
        for name, expected in expectations.items():
            verdict, action, max_score, full_verified, flags, trigger_dr = expected
            with self.subTest(scenario=name):
                res = gr.audit_blender_qa_payload(
                    copy.deepcopy(GOLDEN_QA_SCENARIOS[name]),
                    "stylized_3d_character",
                )
                self.assertEqual(res["schema_version"], "2.0.0")
                self.assertTrue(res["valid"])
                self.assertEqual(res["verdict"], verdict)
                self.assertEqual(res["action"], action)
                self.assertEqual(res["max_allowed_score"], max_score)
                self.assertEqual(res["full_qa_verified"], full_verified)
                self.assertEqual(res["mapped_defect_flags"], flags)
                self.assertEqual(res["trigger_deep_research"], trigger_dr)

    def test_ok_false_and_missing_hard_cap_defects_rejected(self) -> None:
        res_not_ok = gr.audit_blender_qa_payload({"ok": False, "pass": False}, "realistic_3d_humanoid")
        self.assertFalse(res_not_ok["valid"])
        self.assertEqual(res_not_ok["verdict"], "REJECT")
        self.assertEqual(res_not_ok["max_allowed_score"], 0.0)

        legacy_payload = copy.deepcopy(GOLDEN_QA_SCENARIOS["S1_clean"])
        legacy_payload.pop("hard_cap_defects")
        res_no_hcd = gr.audit_blender_qa_payload(legacy_payload, "realistic_3d_humanoid")
        self.assertFalse(res_no_hcd["valid"])
        self.assertEqual(res_no_hcd["verdict"], "REJECT")

        res_legacy_ok = gr.audit_blender_qa_payload(
            legacy_payload, "realistic_3d_humanoid", legacy=True
        )
        self.assertTrue(res_legacy_ok["valid"])
        self.assertEqual(res_legacy_ok["verdict"], "PASS")
        self.assertEqual(res_legacy_ok["action"], "ACCEPT")

        legacy_bad = copy.deepcopy(GOLDEN_QA_SCENARIOS["S2_far_oob"])
        legacy_bad.pop("hard_cap_defects")
        legacy_bad.pop("max_market_score_cap")
        res_legacy_bad = gr.audit_blender_qa_payload(
            legacy_bad, "realistic_3d_humanoid", legacy=True
        )
        self.assertTrue(res_legacy_bad["valid"])
        self.assertEqual(res_legacy_bad["action"], "DISCARD")
        self.assertEqual(res_legacy_bad["max_allowed_score"], 2.9)

    def test_unknown_hard_cap_flag_rejected(self) -> None:
        bad = _base_qa_payload(hard_cap_defects=["made_up_defect_flag"], max_market_score_cap=2.9)
        res = gr.audit_blender_qa_payload(bad, "realistic_3d_humanoid")
        self.assertFalse(res["valid"])
        self.assertEqual(res["verdict"], "REJECT")


class GradingRubricCliTests(unittest.TestCase):
    def test_cli_anchors_scaffold_evaluate_and_audit_qa_json(self) -> None:
        proc_anchors = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts/grading_rubric.py"), "anchors", "--format", "json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc_anchors.returncode, 0, proc_anchors.stderr)
        data = json.loads(proc_anchors.stdout)
        self.assertEqual(data["min_pass_threshold"], 8.5)
        self.assertIn("realistic_3d_humanoid", data["domains"])

        with tempfile.TemporaryDirectory() as tmp:
            scaf_path = Path(tmp) / "scaffold.json"
            proc_scaf = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts/grading_rubric.py"),
                    "scaffold",
                    "--domain",
                    "web_app_ui",
                    "--out",
                    str(scaf_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_scaf.returncode, 0, proc_scaf.stderr)
            scaf_data = json.loads(scaf_path.read_text(encoding="utf-8"))
            self.assertNotIn("pass_threshold", scaf_data)

            proc_eval_scaf = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts/grading_rubric.py"), "evaluate", str(scaf_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_eval_scaf.returncode, 1)
            self.assertEqual(json.loads(proc_eval_scaf.stdout)["verdict"], "REJECT")

            valid_path = Path(tmp) / "valid_85.json"
            valid_path.write_text(json.dumps(_base_report(raw_score=8.5)), encoding="utf-8")
            proc_eval_pass = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts/grading_rubric.py"),
                    "evaluate",
                    str(valid_path),
                    "--pass-threshold",
                    "8.5",
                    "--require-cross-family",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_eval_pass.returncode, 0, proc_eval_pass.stdout)
            self.assertEqual(json.loads(proc_eval_pass.stdout)["action"], "ACCEPT")

            s1_path = Path(tmp) / "s1.json"
            s1_path.write_text(json.dumps(GOLDEN_QA_SCENARIOS["S1_clean"]), encoding="utf-8")
            proc_s1 = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts/grading_rubric.py"),
                    "audit-qa-json",
                    str(s1_path),
                    "--domain",
                    "stylized_3d_character",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_s1.returncode, 0, proc_s1.stdout)
            self.assertEqual(json.loads(proc_s1.stdout)["action"], "ACCEPT")

            s3_path = Path(tmp) / "s3.json"
            s3_path.write_text(json.dumps(GOLDEN_QA_SCENARIOS["S3_no_uv_flag"]), encoding="utf-8")
            proc_s3 = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts/grading_rubric.py"),
                    "audit-qa-json",
                    str(s3_path),
                    "--domain",
                    "stylized_3d_character",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_s3.returncode, 1)
            s3_out = json.loads(proc_s3.stdout)
            self.assertEqual(s3_out["action"], "DISCARD")
            self.assertEqual(s3_out["mapped_defect_flags"], ["unverified_evidence"])


if __name__ == "__main__":
    unittest.main()
