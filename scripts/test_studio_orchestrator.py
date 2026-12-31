#!/usr/bin/env python3
from __future__ import annotations

import io, json, os, subprocess, tempfile, unittest
from pathlib import Path
from shutil import copy2, copytree
from unittest.mock import patch
from contextlib import redirect_stderr, redirect_stdout
from scripts import game_catalog as gc
from scripts import studio_orchestrator as so

REPO_ROOT = Path(__file__).resolve().parents[1]


class StudioOrchestratorTests(unittest.TestCase):
    def test_audit_roster_passes_on_live_repo(self) -> None:
        report = so.audit_studio_roster(REPO_ROOT)
        self.assertTrue(report["valid"], msg=f"Unexpected errors: {report['errors']}")
        self.assertGreaterEqual(report["total_agents"], 42)
        self.assertEqual(report["unassigned_roles"], [])
        self.assertEqual(report["missing_reviewers"], [])
        self.assertIn("game/assets/visual_provenance.json", report["shared_exact_write_globs"])

    def test_globs_overlap_detection(self) -> None:
        self.assertTrue(so.globs_overlap("game/assets/visual_provenance.json", "game/assets/visual_provenance.json"))
        self.assertTrue(so.globs_overlap("game/assets/original/**", "game/assets/original/characters/**"))
        self.assertTrue(so.globs_overlap("game/assets/models/**", "game/assets/models/hero.glb"))
        self.assertFalse(so.globs_overlap("game/l10n/**", "game/shaders/**"))
        self.assertFalse(so.globs_overlap("game/audio/voice/**", "game/data/economy/**"))

    def test_schedule_wave_serializes_conflicting_writers_and_groups_readers(self) -> None:
        plan = so.schedule_wave(REPO_ROOT, ["art_director", "ai_pipeline_artist", "localization_lead", "qa_lead", "security_engineer"])
        self.assertTrue(plan["valid"])
        self.assertTrue(plan["has_writer_conflicts"])
        writer_waves = [w for w in plan["scheduled_waves"] if w["phase"] == "execution_writers"]
        self.assertGreaterEqual(len(writer_waves), 2)
        for wave in writer_waves:
            self.assertFalse("art_director" in wave["roles"] and "ai_pipeline_artist" in wave["roles"])
        reader_waves = [w for w in plan["scheduled_waves"] if w["phase"] == "read_only_review_and_playtest"]
        self.assertEqual(len(reader_waves), 1)
        self.assertEqual(set(reader_waves[0]["roles"]), {"qa_lead", "security_engineer"})

        parallel = so.schedule_wave(REPO_ROOT, ["2d_art_animation_specialist", "ui_designer", "vork_specialist", "character_artist"])
        self.assertFalse(parallel["has_writer_conflicts"])
        self.assertEqual(len(parallel["scheduled_waves"]), 1)
        self.assertEqual(len(parallel["scheduled_waves"][0]["roles"]), 4)

    def test_route_prompt_studio_maintenance_and_tripwires(self) -> None:
        meta = so.route_prompt(REPO_ROOT, "Run /studio-updates to check stale submodules and refresh skills")
        top_roles = [a["role_id"] for a in meta["assignments"]]
        self.assertEqual(top_roles[0], "studio_curator")
        self.assertEqual(meta["provider_policy"], "gemini_first_adaptive")

        anime = so.route_prompt(REPO_ROOT, "Generate an anime 3D character using Hunyuan3D hy-3d-3.6 TokenHub API and check commercial license", engine="godot")
        anime_roles = [a["role_id"] for a in anime["assignments"]]
        self.assertIn("hunyuan3d_specialist", anime_roles)
        tw_triggers = {t["trigger"] for t in anime["tripwires"]}
        self.assertIn("external_or_ai_asset_legal_gate", tw_triggers)
        self.assertIn("owner_authority_escalation", tw_triggers)

        vork = so.route_prompt(REPO_ROOT, "Build a headless Vork Slang shader and turntable render using std/final and vork session")
        vork_roles = [a["role_id"] for a in vork["assignments"]]
        self.assertIn("vork_specialist", vork_roles)

    def test_route_prompt_full_playtester_panel_and_model_opt_in(self) -> None:
        panel = so.route_prompt(REPO_ROOT, "Run the full playtest panel across all 5 playtesters and use any model available")
        roles = {a["role_id"] for a in panel["assignments"]}
        for pt in so.PLAYTESTER_ROLES:
            self.assertIn(pt, roles)
        self.assertIn("qa_lead", roles)
        self.assertEqual(panel["effort_tier"], "Tier 3")
        self.assertEqual(panel["provider_policy"], "gemini_first_adaptive")
        self.assertTrue(panel["cross_family_review_recommended"])
        self.assertEqual(panel["orchestration_gear"], "production_centralized")

        m0 = so.route_prompt(REPO_ROOT, "Let's build a 3D action roguelite in Godot 4.7 from 0 to 100%", engine="godot", milestone="M0")
        m0_roles = {a["role_id"] for a in m0["assignments"]}
        for owner in ("game_director", "systems_designer", "art_director", "economy_designer", "policy_analyst"):
            self.assertIn(owner, m0_roles)
        self.assertNotIn("hunyuan3d_specialist", m0_roles)
        self.assertEqual(m0["orchestration_gear"], "prototype_lean")
        for asgn in m0["assignments"]:
            for sk in asgn["toolkit_on_demand"]["submodule_skills"]:
                self.assertNotEqual(sk["api_gate"], "paid_scenario_api_m0_required")
                self.assertNotIn("2d", (sk["id"] + " " + sk["name"]).lower())

    def test_build_delegation_brief_and_self_certification_block(self) -> None:
        brief = so.build_delegation_brief(REPO_ROOT, "game_programmer", "Implement deterministic fixed-tick dash cancel window in Godot 4.7", effort_tier="Tier 1")
        self.assertEqual(brief["part_1_role_and_load"]["role_id"], "game_programmer")
        self.assertEqual(brief["part_1_role_and_load"]["provider_policy"], "gemini_first_adaptive")
        self.assertEqual(brief["part_1_role_and_load"]["capability_tier"], "frontier_coding")
        self.assertIn("grading_contract", brief["part_4_acceptance_and_oracles"])
        self.assertIn("deep_research_validation_trigger", brief["part_4_acceptance_and_oracles"])
        self.assertNotEqual(brief["part_7_review_and_escalation"]["independent_reviewer"], "game_programmer")
        self.assertEqual(brief["part_5_context_quarantine_and_output"]["default_fail_handoff_template"]["verdict"], "FAIL")

        md = so.format_brief_markdown(brief)
        self.assertIn("Delegation Brief", md)
        self.assertIn("Context Quarantine", md)

        with self.assertRaises(ValueError):
            so.build_delegation_brief(REPO_ROOT, "game_programmer", "Self check", reviewer="game_programmer")

    def test_validate_handoff_payload_default_fail_enforcement(self) -> None:
        valid_pass = {"handoff_id": "gp-to-qa-001", "from_role": "game_programmer", "to_role": "qa_lead", "commit_sha": "abcdef123456", "artifacts": ["game/src/sim.gd"], "checks_run": [{"command": "python scripts/check_repository.py", "exit_code": 0}], "verdict": "PASS"}
        res_ok = so.validate_handoff_payload(REPO_ROOT, valid_pass, require_pass=True)
        self.assertTrue(res_ok["valid"], msg=str(res_ok["errors"]))
        bad_pass = {**valid_pass, "checks_run": [{"command": "pytest", "exit_code": 1}]}
        self.assertFalse(so.validate_handoff_payload(REPO_ROOT, bad_pass)["valid"])
        self.assertFalse(so.validate_handoff_payload(REPO_ROOT, {**valid_pass, "to_role": "game_programmer"})["valid"])
        valid_hold = {"handoff_id": "po-to-owner-001", "from_role": "production_orchestrator", "to_role": "owner", "commit_sha": "abcdef123456", "artifacts": [], "checks_run": [{"command": "python scripts/studio_orchestrator.py audit-roster", "exit_code": 0}], "verdict": "HOLD"}
        self.assertTrue(so.validate_handoff_payload(REPO_ROOT, valid_hold)["valid"])
        self.assertFalse(so.validate_handoff_payload(REPO_ROOT, valid_hold, require_pass=True)["valid"])

    def test_cli_entrypoints(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            rc = so.main(["audit-roster", "--project-root", str(REPO_ROOT), "--format", "json"])
        self.assertEqual(rc, 0)
        parsed = json.loads(out.getvalue())
        self.assertTrue(parsed["valid"])

        out_wave = io.StringIO()
        with redirect_stdout(out_wave):
            rc_conflict = so.main(["check-wave", "--project-root", str(REPO_ROOT), "--roles", "art_director,ai_pipeline_artist", "--fail-on-conflict"])
        self.assertEqual(rc_conflict, 1)

        with tempfile.TemporaryDirectory() as tmp:
            hf = Path(tmp) / "handoff.json"
            hf.write_text(
                json.dumps({
                    "handoff_id": "test-001", "from_role": "systems_designer", "to_role": "qa_lead", "commit_sha": "1234abc",
                    "artifacts": ["game/data/3cs/player.json"],
                    "checks_run": [{"command": "python scripts/economy_systems_harness.py audit-3cs", "exit_code": 0}], "verdict": "PASS",
                }),
                encoding="utf-8",
            )
            out_h = io.StringIO()
            with redirect_stdout(out_h):
                rc_h = so.main(["validate-handoff", str(hf), "--project-root", str(REPO_ROOT), "--require-pass"])
            self.assertEqual(rc_h, 0)

        err_buf = io.StringIO()
        with redirect_stderr(err_buf):
            rc_err = so.main(["build-brief", "--project-root", str(REPO_ROOT), "--role", "nonexistent_role", "--objective", "x"])
        self.assertEqual(rc_err, 1)

        brief_out = io.StringIO()
        with redirect_stdout(brief_out):
            rc_brief = so.main(["build-brief", "--project-root", str(REPO_ROOT), "--role", "technical_artist", "--engine", "web", "--objective", "Optimize glTF meshes with gltfpack and shaders", "--format", "json"])
        self.assertEqual(rc_brief, 0)
        parsed_brief = json.loads(brief_out.getvalue())
        self.assertTrue(parsed_brief["toolkit_on_demand"]["catalog_loaded"])
        self.assertEqual(parsed_brief["toolkit_on_demand"]["engine_filter"], "web")

    def test_toolkit_on_demand_route_brief_engine_filtering_and_missing_catalog_fallback(self) -> None:
        routed = so.route_prompt(REPO_ROOT, "Build Godot 4.7 movement controller and headless tests", engine="godot")
        self.assertIn("toolkit_on_demand", routed)
        self.assertTrue(routed["toolkit_on_demand"]["catalog_loaded"])
        for assignment in routed["assignments"]:
            tk = assignment["toolkit_on_demand"]
            self.assertTrue(tk["catalog_loaded"])
            self.assertEqual(tk["engine_filter"], "godot")
            for sk in tk["submodule_skills"]:
                self.assertIn("relative_path", sk)
                self.assertIn("when_to_use", sk)
                self.assertIn("api_gate", sk)
                self.assertNotIn(sk["engine"], ("unity", "unreal", "roblox", "web"))
        route_md = so.format_route_markdown(routed)
        self.assertIn("## Toolkit On-Demand", route_md)

        ta_brief = so.build_delegation_brief(REPO_ROOT, "technical_artist", "Optimize PBR glTF meshes with gltfpack and Blender lookdev for Three.js", engine="web")
        ta_tk = ta_brief["toolkit_on_demand"]
        self.assertTrue(ta_tk["catalog_loaded"])
        self.assertGreater(len(ta_tk["submodule_skills"]), 0)
        global_names = {g["name"] for g in ta_tk["global_skills_and_clis"]}
        self.assertIn("meshoptimizer", global_names)
        plugin_ids = {p["id"] for p in ta_tk["workspace_plugins"]}
        self.assertIn("blender-studio", plugin_ids)
        self.assertNotIn("unity-mcp", plugin_ids)
        self.assertNotIn("godot-mcp", plugin_ids)
        ta_md = so.format_brief_markdown(ta_brief)
        self.assertIn("## Toolkit On-Demand", ta_md)
        self.assertIn("gltfpack", ta_md)

        unity_brief = so.build_delegation_brief(REPO_ROOT, "game_programmer", "Implement Unity 6 C# combat controller", engine="unity")
        unity_plugins = {p["id"] for p in unity_brief["toolkit_on_demand"]["workspace_plugins"]}
        self.assertIn("unity-mcp", unity_plugins)
        self.assertNotIn("godot-mcp", unity_plugins)
        self.assertNotIn("unreal-mcp", unity_plugins)

        cat = so.load_toolkit_catalog(REPO_ROOT)
        tk_2d = so.select_toolkit_on_demand(cat, "game_programmer", engine="godot", context_text="2D pixel platformer")
        self.assertTrue(all("3d" not in (s["id"] + " " + s["name"]).lower() for s in tk_2d["submodule_skills"]))
        tk_paid = so.select_toolkit_on_demand(cat, "art_director", context_text="Generate textures via scenario api")
        self.assertTrue(any(s["api_gate"] == "paid_scenario_api_m0_required" for s in tk_paid["submodule_skills"]))

        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp) / "g"
            (gdir / "blender-bad").mkdir(parents=True)
            (gdir / "blender-bad/SKILL.md").write_text("---\nname: blender-bad\n---\n", encoding="utf-8")
            with patch.object(Path, "read_text", side_effect=OSError("ACL denied")):
                self.assertEqual(so._scan_global_toolkits(gdir)["source"], "advisory_fallback")
            isolated = Path(tmp)
            copytree(REPO_ROOT / ".gemini/agents", isolated / ".gemini/agents")
            (isolated / "studio").mkdir()
            copy2(REPO_ROOT / "studio/ROSTER.md", isolated / "studio/ROSTER.md")
            copy2(REPO_ROOT / "studio/model_catalog.json", isolated / "studio/model_catalog.json")
            self.assertIsNone(so.load_toolkit_catalog(isolated))
            fallback_route = so.route_prompt(isolated, "Build Godot movement controller", engine="godot")
            self.assertFalse(fallback_route["toolkit_on_demand"]["catalog_loaded"])
            fallback_brief = so.build_delegation_brief(isolated, "game_programmer", "Build movement controller", engine="godot")
            self.assertFalse(fallback_brief["toolkit_on_demand"]["catalog_loaded"])
            self.assertEqual(fallback_brief["toolkit_on_demand"]["submodule_skills"], [])
            self.assertEqual(fallback_brief["toolkit_on_demand"]["global_skills_and_clis"], [])
            self.assertEqual(fallback_brief["toolkit_on_demand"]["workspace_plugins"], [])

    def test_capability_map_audit_pipelines_route_pipeline_and_grading_handoff(self) -> None:
        cap = so.build_capability_map(REPO_ROOT, include_global=True)
        self.assertEqual(cap["schema_version"], "2.0.0")
        self.assertEqual(cap["studio_kind"], "game_studio")
        self.assertIn(cap["global_toolkits_source"], ("live_scan", "advisory_fallback"))
        self.assertGreaterEqual(cap["summary"]["roles_count"], 43)
        self.assertGreaterEqual(cap["summary"]["skills_count"], 70)
        self.assertGreaterEqual(cap["summary"]["global_toolkits_count"], 5)
        self.assertLessEqual(cap["summary"]["global_toolkits_count"], 35)
        local_names = {s["name"] for s in cap["skills"]}
        for gt in cap["global_toolkits"]:
            self.assertEqual(set(gt.keys()), {"name", "category", "domains"})
            self.assertNotIn(gt["name"], so.EXCLUDED_HARNESS_GLOBAL_SKILLS)
            self.assertNotIn(gt["name"], local_names)
        cap_md = so.format_capability_map_markdown(cap)
        self.assertLess(len(cap_md.encode("utf-8")), 12288)
        cap_verbose = so.build_capability_map(REPO_ROOT, include_global=True, verbose=True)
        for gt in cap_verbose["global_toolkits"]:
            self.assertEqual(set(gt.keys()), {"name", "category", "description", "domains"})
        self.assertIn("3d_character_and_assets", cap["specialist_affinity"])
        self.assertIn("godot_ai", cap["specialist_affinity"]["gameplay_and_engine"]["mcps"])
        self.assertIn("vork_specialist", cap["specialist_affinity"]["3d_character_and_assets"]["writers"])
        self.assertIn("planner", cap["specialist_affinity"]["studio_maintenance"]["skills"])

        ap = so.audit_pipelines(REPO_ROOT, strict=True)
        self.assertEqual(ap["schema_version"], "2.0.0")
        self.assertEqual(ap["studio_kind"], "game_studio")
        self.assertTrue(ap["valid"], msg=f"errors={ap['errors']}, warnings={ap['warnings']}")
        self.assertEqual(ap["unmapped_skills"], [])
        self.assertEqual(ap["head_agents_missing_deep_research"], [])
        self.assertGreaterEqual(len(ap["overlap_clusters"]), 4)
        for cl in ap["overlap_clusters"]:
            self.assertEqual(set(cl.keys()), {"cluster_id", "present_skills", "canonical_precedence"})

        for pname in so.VALID_PIPELINES:
            plan = so.route_pipeline(REPO_ROOT, pname)
            self.assertEqual(plan["schema_version"], "2.0.0")
            self.assertEqual(plan["studio_kind"], "game_studio")
            self.assertEqual(plan["pipeline"], pname)
            self.assertIn("description", plan)
            self.assertIn("policy_warnings", plan)
            self.assertGreaterEqual(plan["stage_count"], 2)
            for st in plan["stages"]:
                self.assertIn("thinking_level", st)
                self.assertIn("done_contract_grader", st)
                self.assertIn("benchmark_10_anchor", st)
                self.assertIn("grading_domain", st)
                self.assertIn("hard_cap_defects", st)
                self.assertIn("deep_research_gate_triggers", st)

        for restrict_prompt in (
            "Gemini only. Audit the character UV unwrap.",
            "Do NOT use any model available. Audit the character UV unwrap.",
        ):
            r_gem = so.route_prompt(REPO_ROOT, restrict_prompt)
            self.assertEqual(r_gem["provider_policy"], "gemini_only", restrict_prompt)
            self.assertFalse(r_gem["cross_family_review_recommended"], restrict_prompt)
            for asgn in r_gem["assignments"]:
                self.assertEqual(asgn["provider_policy"], "gemini_only")
                self.assertEqual(asgn["swarm_alternatives_unlocked"], {})
                self.assertFalse(asgn["cross_family_review_recommended"])

        r_not_gem_only = so.route_prompt(REPO_ROOT, "Do not restrict to gemini-only. Audit the character UV unwrap.")
        self.assertEqual(r_not_gem_only["provider_policy"], "gemini_first_adaptive")

        no_grade_visual = {"handoff_id": "ca-to-ad-000", "from_role": "character_artist", "to_role": "art_director", "commit_sha": "abcdef123456", "artifacts": ["game/assets/characters/hero.glb"], "checks_run": [{"command": "python scripts/check_repository.py", "exit_code": 0}], "verdict": "PASS"}
        res_missing = so.validate_handoff_payload(REPO_ROOT, no_grade_visual)
        self.assertFalse(res_missing["valid"])
        self.assertTrue(any("grading_report" in e for e in res_missing["errors"]))
        for vis_path in ("game/assets/characters/hero.glb", "game/viewer/public/models/hero.glb", "game/assets/textures/hero_albedo.jpg", "public/og/hero.png", "characters/hero.glb"):
            gp_glb_no_grade = {"handoff_id": "gp-to-qa-000", "from_role": "game_programmer", "to_role": "qa_lead", "commit_sha": "abcdef123456", "artifacts": [vis_path], "checks_run": [{"command": "python scripts/check_repository.py", "exit_code": 0}], "verdict": "PASS"}
            res_gp_glb = so.validate_handoff_payload(REPO_ROOT, gp_glb_no_grade)
            self.assertFalse(res_gp_glb["valid"], vis_path)
            self.assertTrue(any("grading_report" in e for e in res_gp_glb["errors"]), vis_path)

        discard_handoff = {
            "handoff_id": "ca-to-ad-001",
            "from_role": "character_artist",
            "to_role": "art_director",
            "commit_sha": "abcdef123456",
            "artifacts": ["game/assets/characters/hero.glb"],
            "checks_run": [{"command": "python scripts/check_repository.py", "exit_code": 0}],
            "verdict": "PASS",
            "grading_report": {
                "schema_version": "1.0.0",
                "grading_id": "g-001",
                "domain": "realistic_3d_humanoid",
                "commit_sha": "abcdef123456",
                "artifact_paths": ["game/assets/characters/hero.glb"],
                "author_role": "character_artist",
                "reviewer_role": "art_director",
                "author_model": "gemini-4-neon",
                "reviewer_model": "claude-opus-5-5",
                "raw_score": 8.0,
                "evidence": [{"type": "oracle", "ref": "qa_check_hero.json", "verified": True}],
                "defect_flags": ["improper_texture_mapping"],
                "gaps_to_10": ["UV stretch across face and torso shells."],
                "rationale": "Severe improper texture mapping detected across facial UV islands.",
            },
        }
        res_disc = so.validate_handoff_payload(REPO_ROOT, discard_handoff)
        self.assertFalse(res_disc["valid"])
        self.assertEqual(res_disc["grading_evaluation"]["action"], "DISCARD")
        self.assertTrue(any("rejected by grading_report" in e for e in res_disc["errors"]))

        passing_visual_handoff = json.loads(json.dumps(discard_handoff))
        passing_visual_handoff["grading_report"]["raw_score"] = 10.0
        passing_visual_handoff["grading_report"]["defect_flags"] = []
        passing_visual_handoff["grading_report"]["gaps_to_10"] = []
        passing_visual_handoff["grading_report"]["evidence"].append(
            {"type": "render", "ref": "renders/hero_sheet.png", "verified": True}
        )
        passing_visual_handoff["grading_report"]["market_benchmark_parity_proof"] = (
            "Side-by-side 6-angle lookdev turntable matches Grand Theft Auto VI hero quality with zero QA errors."
        )
        passing_visual_handoff["grading_report"]["rationale"] = (
            "Verified commercial flagship parity across anatomy, UV layout, PBR response, and deformation."
        )
        res_pass = so.validate_handoff_payload(REPO_ROOT, passing_visual_handoff)
        self.assertTrue(res_pass["valid"], res_pass["errors"])

        same_family_handoff = json.loads(json.dumps(passing_visual_handoff))
        same_family_handoff["grading_report"]["reviewer_model"] = "gemini-4-carbon"
        res_sf = so.validate_handoff_payload(REPO_ROOT, same_family_handoff)
        self.assertFalse(res_sf["valid"])
        self.assertTrue(any("Cross-family review required" in e for e in res_sf["errors"]))

        unrelated_report_handoff = json.loads(json.dumps(passing_visual_handoff))
        unrelated_report_handoff["grading_report"]["author_role"] = "audio_director"
        unrelated_report_handoff["grading_report"]["artifact_paths"] = ["docs/unrelated.md"]
        unrelated_report_handoff["grading_report"]["domain"] = "writing_narrative_spec"
        res_unrel = so.validate_handoff_payload(REPO_ROOT, unrelated_report_handoff)
        self.assertFalse(res_unrel["valid"])
        self.assertTrue(any("grading_report binding" in e for e in res_unrel["errors"]))

        missing_sha_handoff = json.loads(json.dumps(passing_visual_handoff))
        missing_sha_handoff["grading_report"].pop("commit_sha", None)
        res_no_sha = so.validate_handoff_payload(REPO_ROOT, missing_sha_handoff)
        self.assertFalse(res_no_sha["valid"])
        self.assertTrue(any("commit_sha is required" in e for e in res_no_sha["errors"]))

        gp_brief = so.build_delegation_brief(REPO_ROOT, "game_programmer", "Implement movement fixed tick")
        self.assertIn("code_comment_policy", gp_brief["part_4_acceptance_and_oracles"])
        self.assertIn("comment_rules.ts", so.format_brief_markdown(gp_brief))
        for non_coding_role in ("qa_lead", "playtester_casual_newcomer"):
            ro_brief = so.build_delegation_brief(REPO_ROOT, non_coding_role, "Audit onboarding clarity")
            self.assertNotIn("code_comment_policy", ro_brief["part_4_acceptance_and_oracles"])
            self.assertNotIn("comment_rules.ts", so.format_brief_markdown(ro_brief))

    def test_colab_blackwell_compute_capability_pipeline_and_brief_injection(self) -> None:
        cap = so.build_capability_map(REPO_ROOT, include_global=True)
        cb = cap["colab_blackwell_compute"]
        self.assertIn("colab-safe-run", cb["one_off_command"])
        self.assertEqual(cb["skill"], "colab-operator")
        self.assertEqual(cb["shared_workspace"], "../_colab-shared/{inbox,outbox/<project>,scripts,logs}")
        cap_md = so.format_capability_map_markdown(cap)
        self.assertIn("colab-safe-run", cap_md)
        self.assertLess(len(cap_md.encode("utf-8")), 12288)
        for pname in ("3d-character", "3d-prop", "audio-voice"):
            p = so.route_pipeline(REPO_ROOT, pname)
            self.assertIn("colab_blackwell_compute", p, pname)
            self.assertIn("colab-safe-run", so.format_route_pipeline_markdown(p), pname)
        self.assertNotIn("colab_blackwell_compute", so.route_pipeline(REPO_ROOT, "narrative-l10n"))
        for role in ("ai_pipeline_artist", "art_director", "character_artist", "technical_animator", "technical_artist", "vfx_artist", "audio_director", "voice_director"):
            b = so.build_delegation_brief(REPO_ROOT, role, "Run heavy asset compute")
            cb_dir = b["part_4_acceptance_and_oracles"].get("colab_blackwell_compute", "")
            self.assertIn("colab-safe-run", cb_dir, role)
            self.assertIn("G4", cb_dir, role)
            self.assertIn("colab-safe-run", so.format_brief_markdown(b), role)
        for non_cb in ("qa_lead", "narrative_designer", "game_programmer"):
            self.assertNotIn("colab_blackwell_compute", so.build_delegation_brief(REPO_ROOT, non_cb, "Audit deliverables")["part_4_acceptance_and_oracles"], non_cb)

    def test_resilience_timeout_global_scan_cache_and_game_catalog_pin(self) -> None:
        with patch.object(so.subprocess, "run", side_effect=subprocess.TimeoutExpired(["git"], 5)):
            self.assertEqual(so._detect_git_head_sha(REPO_ROOT), "HEAD")
        sample = "---\nname: demo\ndescription: sample\nskills:\n  - a\n---\nbody\n"
        first = so._parse_frontmatter_cached(sample)
        assert first is not None
        first[0]["skills"].append("mutated")
        second = so._parse_frontmatter_cached(sample)
        assert second is not None
        self.assertEqual(second[0]["skills"], ["a"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, desc in (("blender-good", "Uses C:\\Users\\alice\\secret and /home/alice/x"), ("blender-bad", "bad"), ("swarm", "skip"), ("conversations", "skip"), ("compact-window", "skip")):
                d = root / name; d.mkdir(); (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n", encoding="utf-8")
            real_read = Path.read_text
            def _flaky(self_p: Path, *a: object, **kw: object) -> str:
                if self_p.parent.name == "blender-bad":
                    raise OSError("ACL denied")
                return real_read(self_p, *a, **kw)
            with patch.object(Path, "read_text", _flaky):
                scanned = so._scan_global_toolkits(root, verbose=True)
            names = [t["name"] for t in scanned["toolkits"]]
            self.assertEqual(names, ["blender-good"])
            self.assertNotIn("alice", scanned["toolkits"][0]["description"])
            self.assertIn("<local-path>", scanned["toolkits"][0]["description"])
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("STUDIO_SOURCE", None)
                self.assertIsNone(gc.load_studio_snapshot(root, ["scripts/studio_orchestrator.py"]))
            (root / "studio").mkdir(); (root / "studio/inheritance.json").write_text(json.dumps({"studio": {"sha": "bad"}}), encoding="utf-8")
            with patch.dict(os.environ, {"STUDIO_SOURCE": str(root)}):
                with self.assertRaisesRegex(ValueError, "missing or invalid commit pin"):
                    gc.load_studio_snapshot(root, ["scripts/studio_orchestrator.py"])


if __name__ == "__main__":
    unittest.main()
