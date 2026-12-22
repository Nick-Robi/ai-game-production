#!/usr/bin/env python3
from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from shutil import copy2, copytree
from tempfile import TemporaryDirectory
import unittest

from scripts import game_guard as guard
from scripts import skill_routing as sr
from scripts import studio_orchestrator as so
from scripts.test_game_inheritance import BRIEF

REPO_ROOT = Path(__file__).resolve().parents[1]

CUSTOM_SKILL_MD = """---
name: custom-raymarch-shader
description: Raymarch signed distance field volumetric cloud shader authoring for HLSL and WGSL pipelines. Not for Niagara particles (`unreal-niagara`).
---

# Custom Raymarch Shader

## Raw Starting Material
Use real signed distance field volume textures.

## Unprompted Expert Practices
Bound raymarch step counts explicitly.

## Verify
- External Ground-Truth Oracles: run `python scripts/check_repository.py`.
"""

CUSTOM_AGENT_MD = """---
name: shader_toy_specialist
description: Custom signed distance field raymarch shader specialist.
kind: local
model: inherit
capability_tier: frontier_coding
thinking_level: medium
read_only: false
skills:
  - custom-raymarch-shader
tools:
  - read_file
  - write_file
write_globs:
  - game/shaders/raymarch/**
mcp: []
---

Load `.agents/skills/custom-raymarch-shader/SKILL.md` on demand.
"""


class SkillRoutingTests(unittest.TestCase):
    def test_exact_skill_routing_promotes_owning_agents(self) -> None:
        cases = (
            ("godot-export", {"release_engineer", "ci_expert"}),
            ("hd2d-world-builder", {"level_designer", "environment_artist", "2d_art_animation_specialist", "art_director", "technical_artist"}),
            ("nedo-unity-cloth", {"game_programmer"}),
            ("unslop-anything", {"ui_designer", "art_director", "qa_lead"}),
            ("threejs-gltf-loading", {"game_programmer", "technical_artist"}),
            ("unreal-packaging", {"release_engineer", "ci_expert", "engine_harness_engineer"}),
        )
        for skill_name, expected_owners in cases:
            with self.subTest(skill=skill_name):
                res = so.route_prompt(REPO_ROOT, f"Handle task requiring {skill_name} right now")
                self.assertIn(skill_name, [m["skill"] for m in res["matched_skills"]])
                assigned = {a["role_id"]: a for a in res["assignments"]}
                overlap = set(assigned) & expected_owners
                self.assertTrue(overlap, msg=f"{skill_name}: got {sorted(assigned)}")
                self.assertTrue(any(skill_name in assigned[r]["activated_skills"] for r in overlap))

    def test_natural_language_trigger_and_negative_disclaimer_exclusion(self) -> None:
        godot_res = so.route_prompt(REPO_ROOT, "Fix blank Web build SharedArrayBuffer error and COOP/COEP headers after export", engine="godot")
        matched_names = [m["skill"] for m in godot_res["matched_skills"]]
        self.assertIn("godot-export", matched_names)
        self.assertNotIn("steam-publish", matched_names)
        self.assertIn("release_engineer", [a["role_id"] for a in godot_res["assignments"]])

        steam_res = so.route_prompt(REPO_ROOT, "Debug itch.io ContentBuilder steamcmd upload and Failed to get application info")
        steam_matched = [m["skill"] for m in steam_res["matched_skills"]]
        self.assertIn("steam-publish", steam_matched)
        self.assertNotIn("godot-export", steam_matched)

        cloth_res = so.route_prompt(REPO_ROOT, "Prototype Dressmaker garment solver and NedoWeightsV1 validation", engine="unity")
        self.assertIn("nedo-unity-cloth", [m["skill"] for m in cloth_res["matched_skills"]])
        self.assertIn("game_programmer", [a["role_id"] for a in cloth_res["assignments"]])

        hd2d_res = so.route_prompt(REPO_ROOT, "Build an HD-2D Octopath town blockout with bridges, clearance checks, and tilt-shift lighting")
        hd2d_matched = [m["skill"] for m in hd2d_res["matched_skills"]]
        self.assertIn("hd2d-world-builder", hd2d_matched)
        self.assertNotIn("3d-rigging-animation", hd2d_matched)
        self.assertNotIn("glsl-shader-toolkit", hd2d_matched)
        self.assertTrue(
            set(a["role_id"] for a in hd2d_res["assignments"])
            & {"level_designer", "environment_artist", "2d_art_animation_specialist", "art_director", "technical_artist"}
        )

    def test_route_skill_cli_json_and_markdown(self) -> None:
        out_json = io.StringIO()
        with redirect_stdout(out_json):
            rc = so.main(["route-skill", "--project-root", str(REPO_ROOT), "--skill", "nedo-unity-cloth", "--format", "json"])
        self.assertEqual(rc, 0)
        payload = json.loads(out_json.getvalue())
        self.assertEqual(payload["owning_roles"][0], "game_programmer")
        plan = payload["dispatch_plans"][0]
        for ch in ("gemini", "claude", "openai_codex", "cross_provider_t3", "swarm", "boost_and_workflow"):
            self.assertIn(ch, plan["channels"])
        self.assertIn("--skills nedo-unity-cloth", plan["brief_command"])

        out_md = io.StringIO()
        with redirect_stdout(out_md):
            rc_md = so.main(["route-skill", "--project-root", str(REPO_ROOT), "--query", "SharedArrayBuffer COOP/COEP export", "--engine", "godot", "--format", "markdown"])
        self.assertEqual(rc_md, 0)
        self.assertIn("Multi-Provider Dispatch Plans", out_md.getvalue())

        err_buf = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err_buf):
            rc_bad = so.main(["route-skill", "--project-root", str(REPO_ROOT), "--skill", "nonexistent-skill-xyz"])
        self.assertEqual(rc_bad, 1)

    def test_build_brief_enforces_skill_ownership_and_cross_harness_tools(self) -> None:
        ok = so.build_delegation_brief(REPO_ROOT, "game_programmer", "Validate garment cloth solver", skills=["nedo-unity-cloth"])
        p1 = ok["part_1_role_and_load"]
        self.assertEqual([a["skill"] for a in p1["activated_skills"]], ["nedo-unity-cloth"])
        self.assertIn("read_file", p1["cross_harness_tools"])
        self.assertIn("claude", p1["cross_harness_tools"]["read_file"])
        self.assertIn("openai_codex", p1["cross_harness_tools"]["read_file"])
        self.assertIn(".agents/skills/nedo-unity-cloth/SKILL.md", so.format_brief_markdown(ok))

        with self.assertRaisesRegex(ValueError, "game_programmer"):
            so.build_delegation_brief(REPO_ROOT, "audio_director", "Validate garment cloth solver", skills=["nedo-unity-cloth"])

    def test_dynamic_discovery_of_created_agent_and_skill(self) -> None:
        with TemporaryDirectory() as tmp:
            clone = Path(tmp) / "repo"
            copytree(REPO_ROOT / ".gemini", clone / ".gemini")
            copytree(REPO_ROOT / ".agents/skills/production-orchestrator", clone / ".agents/skills/production-orchestrator")
            (clone / "studio").mkdir(exist_ok=True)
            copy2(REPO_ROOT / "studio/ROSTER.md", clone / "studio/ROSTER.md")
            copy2(REPO_ROOT / "studio/model_catalog.json", clone / "studio/model_catalog.json")
            (clone / ".agents/skills/custom-raymarch-shader").mkdir(parents=True)
            (clone / ".agents/skills/custom-raymarch-shader/SKILL.md").write_text(CUSTOM_SKILL_MD, encoding="utf-8")
            (clone / ".gemini/agents/shader_toy_specialist.md").write_text(CUSTOM_AGENT_MD, encoding="utf-8")

            routed = so.route_prompt(clone, "Raymarch signed distance field volumetric cloud shader in WGSL")
            self.assertEqual(routed["assignments"][0]["role_id"], "shader_toy_specialist")
            self.assertIn("custom-raymarch-shader", routed["assignments"][0]["activated_skills"])

            resolved = sr.resolve_skill_owners(clone, so.load_studio_agents(clone), so.schedule_wave, skills=["custom-raymarch-shader"])
            self.assertEqual(resolved["owning_roles"], ["shader_toy_specialist"])
            brief = so.build_delegation_brief(clone, "shader_toy_specialist", "Implement volumetric cloud pass", skills=["custom-raymarch-shader"])
            self.assertEqual(brief["part_1_role_and_load"]["activated_skills"][0]["skill"], "custom-raymarch-shader")

    def test_game_guard_allows_custom_skill_and_agent_post_setup(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "game"
            root.mkdir()
            roles, skills = guard.selection(BRIEF)
            for sname in skills:
                (root / ".agents/skills" / sname).mkdir(parents=True)
                (root / ".agents/skills" / sname / "SKILL.md").write_text(f"---\nname: {sname}\ndescription: ok\n---\n", encoding="utf-8")
            (root / ".gemini/agents").mkdir(parents=True)
            for rname in roles:
                (root / ".gemini/agents" / f"{rname}.md").write_text(f"---\nname: {rname}\n---\nskills:\n  - {rname.replace('_', '-')}\ntools:\n  - read_file\n", encoding="utf-8")
            (root / ".claude").mkdir()
            for gfile in ("tools/rehab/guard_protected_paths.py", "tools/rehab/verify_changes.py", ".gemini/settings.json", ".claude/settings.json"):
                fp = root / gfile
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text("ok\n", encoding="utf-8")
            (root / "studio").mkdir()
            manifest = {
                "version": 1,
                "brief": BRIEF,
                "preset": guard.ENGINES[BRIEF["engine"]][0],
                "rehab": {"kit_sha": "a" * 40},
                "studio": {"sha": "b" * 40},
                "files": {gfile: guard.digest(root / gfile) for gfile in ("tools/rehab/guard_protected_paths.py", "tools/rehab/verify_changes.py", ".gemini/settings.json", ".claude/settings.json")},
            }
            (root / guard.MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
            (root / ".rehab-kit-version").write_text(json.dumps({"kit_sha": "a" * 40}), encoding="utf-8")
            (root / ".rehab-lint.json").write_text(json.dumps({
                "engine": "godot", "game_prod": True, "canonical_context_file": "GEMINI.md",
                "disabled_rules": [], "allow_paid_scenario_api": False,
                "protected_paths": ["GEMINI.md", ".rehab-lint.json", ".rehab-baseline.json", "tools/rehab", ".gemini/settings.json", ".claude/settings.json", ".pre-commit-config.yaml", "studio/done_contract.json", guard.MANIFEST],
            }), encoding="utf-8")

            (root / ".agents/skills/custom-raymarch-shader").mkdir(parents=True)
            (root / ".agents/skills/custom-raymarch-shader/SKILL.md").write_text(CUSTOM_SKILL_MD, encoding="utf-8")
            (root / ".gemini/agents/shader_toy_specialist.md").write_text(
                "---\nname: shader_toy_specialist\n---\nskills:\n  - custom-raymarch-shader\ntools:\n  - read_file\n", encoding="utf-8"
            )
            guard.check_install(root, setup=False)

            (root / ".agents/skills/custom-raymarch-shader/SKILL.md").unlink()
            with self.assertRaisesRegex(ValueError, "Unresolved skills"):
                guard.check_install(root, setup=False)


if __name__ == "__main__":
    unittest.main()
