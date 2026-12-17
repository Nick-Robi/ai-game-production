import json
from pathlib import Path
from shutil import copy2, copytree, rmtree
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.check_repository import REQUIRED_STUDIO_FILES, validate


class RosterMembershipTests(TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1]
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        copytree(source / ".agents/skills", self.root / ".agents/skills", ignore=lambda _d, names: [n for n in names if n.endswith(".glsl")])
        copytree(source / ".gemini/agents", self.root / ".gemini/agents")
        (self.root / "studio").mkdir()
        for path in REQUIRED_STUDIO_FILES:
            copy2(source / path, self.root / path)
        for rel_d in (".github/workflows", ".agents/plugins", ".agents/rules"):
            if (source / rel_d).is_dir():
                copytree(source / rel_d, self.root / rel_d, dirs_exist_ok=True)
        for rel_f in (".gitlab-ci.yml", ".gemini/settings.json"):
            if (source / rel_f).is_file():
                copy2(source / rel_f, self.root / rel_f)
        for rel_tpl in (".github/PULL_REQUEST_TEMPLATE.md", ".gitlab/merge_request_templates/Default.md"):
            if (source / rel_tpl).is_file():
                (self.root / rel_tpl).parent.mkdir(parents=True, exist_ok=True)
                copy2(source / rel_tpl, self.root / rel_tpl)

    def test_valid_studio_template(self):
        self.assertEqual(validate(self.root), [])

    def test_roster_member_without_profile(self):
        (self.root / ".gemini/agents/qa_lead.md").unlink()
        self.assertEqual(
            validate(self.root),
            [
                "studio/ROSTER.md: missing profile for qa_lead",
                ".agents/skills/qa-lead: orphan skill directory",
            ],
        )

    def test_profile_without_roster_row(self):
        roster = self.root / "studio/ROSTER.md"
        lines = roster.read_text(encoding="utf-8").splitlines()
        row = next(line for line in lines if line.startswith("| [qa_lead]("))
        lines.remove(row)
        lines.append("Reviewer: [qa_lead](../.agents/skills/qa-lead/SKILL.md)")
        roster.write_text("\n".join(lines), encoding="utf-8")
        self.assertEqual(validate(self.root), ["qa_lead.md: role missing from roster"])

    def test_orphan_skill_directory(self):
        orphan = self.root / ".agents/skills/orphan-skill"
        orphan.mkdir()
        (orphan / "SKILL.md").write_text("---\nname: orphan-skill\ndescription: Orphan\n---\n", encoding="utf-8")
        self.assertEqual(validate(self.root), [".agents/skills/orphan-skill: orphan skill directory"])

    def test_wrong_skill_link_in_roster(self):
        roster = self.root / "studio/ROSTER.md"
        text = roster.read_text(encoding="utf-8").replace(
            "../.agents/skills/qa-lead/SKILL.md",
            "../.agents/skills/wrong-skill/SKILL.md",
        )
        roster.write_text(text, encoding="utf-8")
        self.assertEqual(
            validate(self.root),
            [
                (
                    "studio/ROSTER.md: invalid skill link for qa_lead "
                    "(expected ../.agents/skills/qa-lead/SKILL.md, got ../.agents/skills/wrong-skill/SKILL.md)"
                )
            ],
        )

    def test_optional_version_validation(self):
        game_dir = self.root / "game/src/game"
        game_dir.mkdir(parents=True)
        pkg_path = self.root / "game/package.json"
        pkg_path.write_text(json.dumps({"version": "0.1.0"}), encoding="utf-8")
        game_init = game_dir / "__init__.py"

        game_init.write_text('__version__ = "0.1.0"\n', encoding="utf-8")
        self.assertEqual(validate(self.root), [])

        game_init.write_text('__version__ = "9.9.9"\n', encoding="utf-8")
        self.assertEqual(
            validate(self.root),
            ['game/src/game/__init__.py: __version__ (9.9.9) != game/package.json version (0.1.0)'],
        )

        game_init.unlink()
        pkg_path.write_text(json.dumps({"version": "v0.1.0"}), encoding="utf-8")
        self.assertEqual(validate(self.root), ["game/package.json: missing or invalid semver version"])

    def test_invalid_frontmatter_or_missing_skill_route(self):
        profile = self.root / ".gemini/agents/qa_lead.md"
        profile.write_text(
            "---\nname: qa_lead\ndescription: Test\nkind: local\nmodel: inherit\n---\n\nNo skill link.\n",
            encoding="utf-8",
        )
        self.assertEqual(validate(self.root), ["qa_lead.md: missing skill routing"])

        profile.write_text("No frontmatter\n", encoding="utf-8")
        self.assertEqual(validate(self.root), ["qa_lead.md: invalid or missing frontmatter"])

    def test_shared_demolab_skills_and_nested_frontmatter(self):
        frontend_skill = self.root / ".agents/skills/gemini-frontend-design/SKILL.md"
        research_skill = self.root / ".agents/skills/deep-research/SKILL.md"
        model_design_skill = self.root / ".agents/skills/3d-model-design/SKILL.md"
        rigging_skill = self.root / ".agents/skills/3d-rigging-animation/SKILL.md"
        tech_anim_skill = self.root / ".agents/skills/technical-animator/SKILL.md"
        asset_scraper_skill = self.root / ".agents/skills/asset-scraper/SKILL.md"
        telemetry_skill = self.root / ".agents/skills/telemetry-analyst/SKILL.md"
        telemetry_schema = (
            self.root / ".agents/skills/telemetry-analyst/resources/telemetry_envelope.schema.json"
        )
        assets_doc = self.root / "studio/ASSETS.md"
        self.assertTrue(frontend_skill.is_file())
        self.assertTrue(research_skill.is_file())
        self.assertTrue(model_design_skill.is_file())
        self.assertTrue(rigging_skill.is_file())
        self.assertTrue(tech_anim_skill.is_file())
        self.assertTrue(asset_scraper_skill.is_file())
        self.assertTrue(telemetry_skill.is_file())
        self.assertTrue(telemetry_schema.is_file())
        self.assertTrue(assets_doc.is_file())
        self.assertNotIn("claude", model_design_skill.read_text(encoding="utf-8").lower())
        self.assertNotIn("claude", rigging_skill.read_text(encoding="utf-8").lower())
        self.assertNotIn("claude", tech_anim_skill.read_text(encoding="utf-8").lower())
        self.assertEqual(validate(self.root), [])

        frontend_skill.write_text(
            "---\nname: wrong-name\ndescription: Valid desc\nmetadata:\n  name: gemini-frontend-design\n---\n\nBody\n",
            encoding="utf-8",
        )
        self.assertEqual(
            validate(self.root),
            [f"{Path('.agents/skills/gemini-frontend-design/SKILL.md')}: missing matching skill name"],
        )

    def test_model_canonical_sections_and_unrendered_templates(self):
        import re

        profile = self.root / ".gemini/agents/ui_designer.md"
        original_profile = profile.read_text(encoding="utf-8")
        profile.write_text(
            re.sub(r"^model:\s+\S+", "model: gemini-2.5-pro", original_profile, count=1, flags=re.MULTILINE),
            encoding="utf-8",
        )
        self.assertEqual(
            validate(self.root),
            ["ui_designer.md: model must be 'inherit' or a valid non-deprecated model ID (got 'gemini-2.5-pro')"],
        )
        profile.write_text(
            re.sub(r"^model:\s+\S+", "model: claude-sonnet-5-5", original_profile, count=1, flags=re.MULTILINE),
            encoding="utf-8",
        )
        self.assertEqual(validate(self.root), [])
        profile.write_text(
            re.sub(r"^model:\s+\S+", "model: gemini-5-nova", original_profile, count=1, flags=re.MULTILINE),
            encoding="utf-8",
        )
        self.assertEqual(validate(self.root), [])
        profile.write_text(
            re.sub(r"^model:\s+\S+", "model: inherit", original_profile, count=1, flags=re.MULTILINE),
            encoding="utf-8",
        )
        self.assertEqual(validate(self.root), [])

        profile.write_text(original_profile + "\n{% if orbit_enabled %}\n{% endif %}\n", encoding="utf-8")
        self.assertEqual(validate(self.root), ["ui_designer.md: contains unrendered template syntax"])
        profile.write_text(original_profile, encoding="utf-8")

        ui_skill = self.root / ".agents/skills/ui-designer/SKILL.md"
        ui_skill.write_text(ui_skill.read_text(encoding="utf-8").replace("## Verify", "## Checks"), encoding="utf-8")
        self.assertEqual(
            validate(self.root),
            [f"{Path('.agents/skills/ui-designer/SKILL.md')}: missing section '## Verify'"],
        )

    def test_bug06_yaml_lists_github_ci_and_multi_engine_versions(self):
        profile = self.root / ".gemini/agents/qa_lead.md"
        orig = profile.read_text(encoding="utf-8")
        profile.write_text(
            "---\n"
            "name: qa_lead\n"
            "description: Test structured frontmatter\n"
            "kind: local\n"
            "model: inherit\n"
            "read_only: false\n"
            "tools:\n"
            "  - read_file\n"
            "  - run_command\n"
            "mcp: [godot]\n"
            "skills:\n"
            "  - qa-lead\n"
            "---\n\n"
            "Follow `GEMINI.md` and `.agents/skills/qa-lead/SKILL.md`.\n",
            encoding="utf-8",
        )
        self.assertEqual(validate(self.root), [])
        profile.write_text(orig, encoding="utf-8")

        if (self.root / ".gitlab-ci.yml").is_file():
            (self.root / ".gitlab-ci.yml").unlink()
        wf_dir = self.root / ".github/workflows"
        if wf_dir.is_dir():
            rmtree(wf_dir)
        self.assertEqual(
            validate(self.root),
            ["Missing CI pipeline config (.gitlab-ci.yml or .github/workflows/*.yml)"],
        )
        wf_dir.mkdir(parents=True)
        (wf_dir / "studio-ci.yml").write_text("name: CI\n", encoding="utf-8")
        self.assertEqual(validate(self.root), [])

        (self.root / "game/ProjectSettings").mkdir(parents=True)
        (self.root / "game/project.godot").write_text('[application]\nconfig/version="1.2.3"\n', encoding="utf-8")
        (self.root / "game/ProjectSettings/ProjectSettings.asset").write_text("  bundleVersion: 1.2.3\n", encoding="utf-8")
        self.assertEqual(validate(self.root), [])
        (self.root / "game/ProjectSettings/ProjectSettings.asset").write_text("  bundleVersion: 2.0.0\n", encoding="utf-8")
        self.assertEqual(
            validate(self.root),
            ["game/ProjectSettings/ProjectSettings.asset: version (2.0.0) != game/project.godot version (1.2.3)"],
        )
        (self.root / "game/ProjectSettings/ProjectSettings.asset").unlink()
        (self.root / "game/unity/ProjectSettings").mkdir(parents=True)
        (self.root / "game/unity/ProjectSettings/ProjectSettings.asset").write_text("  bundleVersion: 9.9.9\n", encoding="utf-8")
        self.assertEqual(
            validate(self.root),
            ["game/unity/ProjectSettings/ProjectSettings.asset: version (9.9.9) != game/project.godot version (1.2.3)"],
        )
        (self.root / "game/unity/ProjectSettings/ProjectSettings.asset").write_text("  bundleVersion: 1.2.3\n", encoding="utf-8")

        profile.write_text(
            "---\n"
            "name: qa_lead\n"
            "description: >\n"
            "  Multiline folded description\n"
            "  across two lines.\n"
            "kind: local # inline comment\n"
            "model: inherit\n"
            "read_only: true\n"
            "tools: [read_file, run_command]\n"
            "write_globs: []\n"
            "mcp: [godot]\n"
            "skills: [qa-lead]\n"
            "---\n\n"
            "Follow `GEMINI.md` and `.agents/skills/qa-lead/SKILL.md`.\n",
            encoding="utf-8",
        )
        self.assertEqual(validate(self.root), [])

        profile.write_text(
            "---\n"
            "name: qa_lead\n"
            "description: Bad read_only + unknown mcp + unknown skill\n"
            "kind: local\n"
            "model: inherit\n"
            "read_only: true\n"
            "tools: [read_file, write_file]\n"
            "write_globs: [game/**]\n"
            "mcp: [nonexistent_mcp]\n"
            "skills: [qa-lead, nonexistent-skill]\n"
            "---\n\n"
            "Follow `GEMINI.md` and `.agents/skills/qa-lead/SKILL.md`.\n",
            encoding="utf-8",
        )
        errs = "\n".join(validate(self.root))
        self.assertIn("nonexistent-skill", errs)
        self.assertIn("nonexistent_mcp", errs)
        self.assertIn("must not declare write tools", errs)
        self.assertIn("must declare empty write_globs", errs)

    def test_five_generalizable_playtesters_roster_isolation_and_schema(self):
        from scripts.check_repository import parse_frontmatter, roster_entries

        expected_playtesters = (
            "playtester_genre_savant",
            "playtester_casual_newcomer",
            "playtester_chaos_breaker",
            "playtester_story_explorer",
            "playtester_accessibility_ergonomist",
        )
        roster_ids = {role for role, _ in roster_entries((self.root / "studio/ROSTER.md").read_text(encoding="utf-8"))}
        for role_id in expected_playtesters:
            self.assertIn(role_id, roster_ids)
            prof_path = self.root / f".gemini/agents/{role_id}.md"
            self.assertTrue(prof_path.is_file(), f"Missing agent profile {prof_path}")
            parsed = parse_frontmatter(prof_path.read_text(encoding="utf-8"))
            self.assertIsNotNone(parsed)
            meta, body = parsed
            self.assertEqual(str(meta.get("read_only")).lower(), "true")
            self.assertEqual(meta.get("write_globs"), [])
            self.assertIn("playtest_report.schema.json", body)
            skill_path = self.root / f".agents/skills/{role_id.replace('_', '-')}/SKILL.md"
            self.assertTrue(skill_path.is_file(), f"Missing skill {skill_path}")

        savant_meta, savant_body = parse_frontmatter(
            (self.root / ".gemini/agents/playtester_genre_savant.md").read_text(encoding="utf-8")
        )
        self.assertIn("deep-research", savant_meta.get("skills", []))
        self.assertIn("omniscient_mechanics", savant_body)

        schema_path = self.root / ".agents/skills/qa-lead/resources/playtest_report.schema.json"
        self.assertTrue(schema_path.is_file())
        schema_doc = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(
            set(schema_doc["$defs"]["persona_id"]["enum"]),
            set(expected_playtesters),
        )
        self.assertEqual(validate(self.root), [])

    def test_expert_depth_sections_external_oracles_and_script_refs(self):
        skill = self.root / ".agents/skills/game-programmer/SKILL.md"
        original = skill.read_text(encoding="utf-8")

        skill.write_text(
            original.replace("## Raw Starting Material", "## Inputs").replace(
                "## Unprompted Expert Practices", "## Extra Tips"
            ),
            encoding="utf-8",
        )
        errs = validate(self.root)
        self.assertIn(f"{Path('.agents/skills/game-programmer/SKILL.md')}: missing section '## Raw Starting Material'", errs)
        self.assertIn(
            f"{Path('.agents/skills/game-programmer/SKILL.md')}: missing section '## Unprompted Expert Practices'", errs
        )

        skill.write_text(
            original.replace(
                "## Raw Starting Material\n",
                "## Raw Starting Material\n\n## Placeholder\n",
            ),
            encoding="utf-8",
        )
        self.assertEqual(
            validate(self.root),
            [f"{Path('.agents/skills/game-programmer/SKILL.md')}: empty section '## Raw Starting Material'"],
        )

        stripped_verify = original.split("## Verify")[0] + "## Verify\n- Run tests and ask reviewer.\n"
        skill.write_text(stripped_verify, encoding="utf-8")
        self.assertEqual(
            validate(self.root),
            [f"{Path('.agents/skills/game-programmer/SKILL.md')}: '## Verify' must declare External Ground-Truth Oracles"],
        )

        spoofed = original.replace("## Unprompted Expert Practices", "## Notes\n```md\n## Unprompted Expert Practices\n```")
        skill.write_text(spoofed, encoding="utf-8")
        self.assertIn(
            f"{Path('.agents/skills/game-programmer/SKILL.md')}: missing section '## Unprompted Expert Practices'",
            validate(self.root),
        )

        (self.root / "scripts").mkdir()
        for existing in (Path(__file__).resolve().parent).glob("*.py"):
            copy2(existing, self.root / "scripts" / existing.name)
        skill.write_text(original + "\n- See `game/scripts/player_loop.py`.\n", encoding="utf-8")
        self.assertEqual(validate(self.root), [])

        skill.write_text(original + "\n- Run `python scripts/nonexistent_tool.py`.\n", encoding="utf-8")
        self.assertEqual(
            validate(self.root),
            [f"{Path('.agents/skills/game-programmer/SKILL.md')}: references missing script 'scripts/nonexistent_tool.py'"],
        )

        tilde_spoofed = original.replace("## Raw Starting Material", "## Notes\n~~~\n## Raw Starting Material\n~~~")
        skill.write_text(tilde_spoofed, encoding="utf-8")
        self.assertIn(
            f"{Path('.agents/skills/game-programmer/SKILL.md')}: missing section '## Raw Starting Material'",
            validate(self.root),
        )

        skill.write_text(original, encoding="utf-8")
        self.assertEqual(validate(self.root), [])

    def test_hardened_fence_parsing_duplicates_cli_subcommands_and_capability_parity(self):
        (self.root / "scripts").mkdir(exist_ok=True)
        for existing in (Path(__file__).resolve().parent).glob("*.py"):
            copy2(existing, self.root / "scripts" / existing.name)

        skill = self.root / ".agents/skills/game-programmer/SKILL.md"
        original = skill.read_text(encoding="utf-8")

        skill.write_text(
            original.replace("## Scope\n", "## Scope\n```inline_span``` example.\n"),
            encoding="utf-8",
        )
        self.assertEqual(validate(self.root), [])

        skill.write_text(original + "\n~~~jinja\n{{ example }}\n~~~\n", encoding="utf-8")
        self.assertEqual(validate(self.root), [])

        skill.write_text(original + "\n## Verify\n- Duplicate verify.\n", encoding="utf-8")
        self.assertIn(
            f"{Path('.agents/skills/game-programmer/SKILL.md')}: duplicate section '## Verify'",
            validate(self.root),
        )

        spoof_verify = original.split("## Verify")[0] + "## Verify\n- Run tests.\n```txt\nExternal Ground-Truth Oracles\n```\n"
        skill.write_text(spoof_verify, encoding="utf-8")
        self.assertEqual(
            validate(self.root),
            [f"{Path('.agents/skills/game-programmer/SKILL.md')}: '## Verify' must declare External Ground-Truth Oracles"],
        )

        spoof_empty = original.replace(
            "## Raw Starting Material\n",
            "## Raw Starting Material\n<!-- TODO -->\n---\n\n## Placeholder\n",
        )
        skill.write_text(spoof_empty, encoding="utf-8")
        self.assertEqual(
            validate(self.root),
            [f"{Path('.agents/skills/game-programmer/SKILL.md')}: empty section '## Raw Starting Material'"],
        )

        skill.write_text(
            original
            + "\n- Run `python scripts/BadTool.py`, `python scripts/bad-tool.py`, "
            + "`python scripts/engine_qa_pipeline.py nonexistent-subcmd`, and "
            + "`python scripts/rig_pipeline.py bogus-rig-cmd`.\n",
            encoding="utf-8",
        )
        errs = validate(self.root)
        p_label = str(Path(".agents/skills/game-programmer/SKILL.md"))
        self.assertIn(f"{p_label}: references missing script 'scripts/BadTool.py'", errs)
        self.assertIn(f"{p_label}: references missing script 'scripts/bad-tool.py'", errs)
        self.assertIn(f"{p_label}: invalid subcommand 'nonexistent-subcmd' for 'scripts/engine_qa_pipeline.py'", errs)
        self.assertIn(f"{p_label}: invalid subcommand 'bogus-rig-cmd' for 'scripts/rig_pipeline.py'", errs)
        skill.write_text(original, encoding="utf-8")

        assets_doc = self.root / "studio/ASSETS.md"
        orig_assets = assets_doc.read_text(encoding="utf-8")
        assets_doc.write_text(
            orig_assets.replace("scripts/asset_pipeline.py search --provider patch", "scripts/asset_pipeline.py --provider patch"),
            encoding="utf-8",
        )
        self.assertIn(
            "studio/ASSETS.md: 'scripts/asset_pipeline.py' requires a subcommand before '--provider'",
            validate(self.root),
        )
        assets_doc.write_text(orig_assets, encoding="utf-8")

        qa_prof = self.root / ".gemini/agents/qa_lead.md"
        orig_qa = qa_prof.read_text(encoding="utf-8")
        qa_prof.write_text(orig_qa + "\nRun `python scripts/missing_qa_cli.py`.\n", encoding="utf-8")
        self.assertIn("qa_lead.md: references missing script 'scripts/missing_qa_cli.py'", validate(self.root))

        qa_prof.write_text(orig_qa.replace("  - search_web\n", ""), encoding="utf-8")
        self.assertIn("qa_lead.md: declares skill 'deep-research' without 'search_web' tool", validate(self.root))
        qa_prof.write_text(orig_qa, encoding="utf-8")

        dr_skill = self.root / ".agents/skills/deep-research/SKILL.md"
        orig_dr = dr_skill.read_text(encoding="utf-8")
        dr_skill.write_text("---\nname: deep-research\ndescription: Research\n---\n\n# Deep Research\n\n## Workflow\n1. Search.\n", encoding="utf-8")
        dr_errs = validate(self.root)
        dr_label = str(Path(".agents/skills/deep-research/SKILL.md"))
        self.assertIn(f"{dr_label}: missing section '## Raw Starting Material'", dr_errs)
        self.assertIn(f"{dr_label}: missing section '## Unprompted Expert Practices'", dr_errs)
        self.assertIn(f"{dr_label}: must declare External Ground-Truth Oracles", dr_errs)
        dr_skill.write_text(orig_dr, encoding="utf-8")

        self.assertEqual(validate(self.root), [])

    def test_per_subcommand_cli_flag_validation_and_edge_cases(self):
        (self.root / "scripts").mkdir(exist_ok=True)
        for existing in (Path(__file__).resolve().parent).glob("*.py"):
            copy2(existing, self.root / "scripts" / existing.name)

        skill = self.root / ".agents/skills/game-programmer/SKILL.md"
        original = skill.read_text(encoding="utf-8")
        p_label = str(Path(".agents/skills/game-programmer/SKILL.md"))

        skill.write_text(
            original
            + '\n- Run `python scripts/visual_pipeline.py emit-comfy-workflow --preset concept --prompt "dark --stylized corridor" --seed 7`.\n'
            + "- Run python scripts/visual_pipeline.py verify --mode human_only (compare with `git diff --stat`).\n"
            + "- Run `python scripts/rig_pipeline.py validate hero.glb --max-influences 4 --deform-only`.\n"
            + "- Run `python scripts/studio_benchmark.py --json --strict`.\n",
            encoding="utf-8",
        )
        self.assertEqual(validate(self.root), [])

        skill.write_text(
            original
            + "\n- Run `python scripts/visual_pipeline.py audit-image hero.png --max-colors 16 --check-pot --bogus-flag --bogus-eq=1`.\n"
            + "- Run `python scripts/rig_pipeline.py validate hero.glb --max-influences 4 --bogus-rig-flag`.\n"
            + "- Run `python scripts/studio_benchmark.py --json --bogus-bench-flag`.\n"
            + "```bash\n"
            + "python scripts/asset_pipeline.py search crate \\\n"
            + "  --provider patch \\\n"
            + "  --bogus-multiline-flag\n"
            + "```\n",
            encoding="utf-8",
        )
        errs = validate(self.root)
        self.assertIn(f"{p_label}: invalid flag '--max-colors' for 'scripts/visual_pipeline.py audit-image'", errs)
        self.assertIn(f"{p_label}: invalid flag '--bogus-flag' for 'scripts/visual_pipeline.py audit-image'", errs)
        self.assertIn(f"{p_label}: invalid flag '--bogus-eq' for 'scripts/visual_pipeline.py audit-image'", errs)
        self.assertIn(f"{p_label}: invalid flag '--bogus-rig-flag' for 'scripts/rig_pipeline.py validate'", errs)
        self.assertIn(f"{p_label}: invalid flag '--bogus-bench-flag' for 'scripts/studio_benchmark.py'", errs)
        self.assertIn(f"{p_label}: invalid flag '--bogus-multiline-flag' for 'scripts/asset_pipeline.py search'", errs)
        skill.write_text(original, encoding="utf-8")

        companion = self.root / ".agents/skills/design-taste-frontend/references/photos.md"
        orig_companion = companion.read_text(encoding="utf-8")
        companion.write_text(
            orig_companion + "\nRun `python scripts/asset_pipeline.py verify --bogus-companion-flag`.\n",
            encoding="utf-8",
        )
        self.assertIn(
            ".agents/skills/design-taste-frontend/references/photos.md: invalid flag '--bogus-companion-flag' for 'scripts/asset_pipeline.py verify'",
            validate(self.root),
        )
        companion.write_text(orig_companion, encoding="utf-8")
        self.assertEqual(validate(self.root), [])

    def test_skill_links_companion_docs_vendored_framing_and_profile_capabilities(self):
        from scripts.check_repository import parse_frontmatter

        anim_ref = self.root / ".agents/skills/emil-design-eng/references/animate.md"
        orig_anim = anim_ref.read_text(encoding="utf-8")
        anim_ref.write_text(orig_anim + "\nSee [guide](nonexistent-guide.md#section).\n", encoding="utf-8")
        self.assertIn(
            ".agents/skills/emil-design-eng/references/animate.md: broken relative markdown link 'nonexistent-guide.md#section'",
            validate(self.root),
        )

        anim_ref.write_text(
            orig_anim
            + "\nSee [RECIPES.md](animate-recipes.md) and [`CATALOG.md`](break-ui-catalog.md) and bare AUDIT.md.\n",
            encoding="utf-8",
        )
        errs = validate(self.root)
        self.assertIn(
            ".agents/skills/emil-design-eng/references/animate.md: link label references missing companion doc 'RECIPES.md' (target is 'animate-recipes.md')",
            errs,
        )
        self.assertIn(
            ".agents/skills/emil-design-eng/references/animate.md: link label references missing companion doc 'CATALOG.md' (target is 'break-ui-catalog.md')",
            errs,
        )
        self.assertIn(
            ".agents/skills/emil-design-eng/references/animate.md: references missing companion doc 'AUDIT.md'",
            errs,
        )

        anim_ref.write_text(
            orig_anim
            + "\nUse `[example](fake/path.md)`, `{rounded.md}`, and [spec](https://example.com/spec.md).\n"
            + "```md\nSee [MISSING.md](missing-in-fence.md) and responsive-design.md.\n```\n",
            encoding="utf-8",
        )
        self.assertEqual(validate(self.root), [])
        anim_ref.write_text(orig_anim, encoding="utf-8")

        wdg = self.root / ".agents/skills/web-design-guidelines/SKILL.md"
        orig_wdg = wdg.read_text(encoding="utf-8")
        wdg.write_text(
            "---\nname: web-design-guidelines\ndescription: Guidelines\n---\n\n# Web Design Guidelines\n\nRead [references/command.md](references/command.md).\n",
            encoding="utf-8",
        )
        wdg_errs = validate(self.root)
        wdg_label = str(Path(".agents/skills/web-design-guidelines/SKILL.md"))
        self.assertIn(f"{wdg_label}: must declare Raw Starting Material", wdg_errs)
        self.assertIn(f"{wdg_label}: must declare Unprompted Expert Practices", wdg_errs)
        self.assertIn(f"{wdg_label}: must declare External Ground-Truth Oracles", wdg_errs)
        wdg.write_text(orig_wdg, encoding="utf-8")

        for profile_path in sorted((self.root / ".gemini/agents").glob("*.md")):
            if profile_path.stem.startswith("playtester_"):
                continue
            meta, _ = parse_frontmatter(profile_path.read_text(encoding="utf-8"))
            self.assertIn("deep-research", meta.get("skills", []), f"{profile_path.name} missing deep-research")
            self.assertIn("search_web", meta.get("tools", []), f"{profile_path.name} missing search_web")

        expected_globs = {
            "environment_artist": {"game/assets/kit_catalog.json", "game/assets/models/**"},
            "character_artist": {"game/assets/models/**", "game/assets/characters/**"},
            "technical_animator": {"game/assets/characters/**", "game/assets/models/**"},
            "technical_artist": {"game/shaders/**", "game/web/src/shaders/**"},
            "vfx_artist": {"game/vfx/**", "game/web/src/vfx/**"},
            "asset_scraper": {
                "game/Assets/ThirdParty/**",
                "game/unity/Assets/ThirdParty/**",
                "game/Content/ThirdParty/**",
                "game/unreal/Content/ThirdParty/**",
            },
            "telemetry_analyst": {
                "game/include/telemetry/**",
                "game/Assets/Telemetry/**",
                "game/unity/Assets/Telemetry/**",
                "game/Source/Telemetry/**",
                "game/unreal/Source/Telemetry/**",
            },
            "release_engineer": {"game/compliance/**"},
            "game_programmer": {
                "game/scenes/**",
                "game/include/**",
                "game/package.json",
                "game/Cargo.toml",
                "game/Assets/Scripts/**",
                "game/ProjectSettings/**",
                "game/unity/Assets/Scripts/**",
                "game/unity/ProjectSettings/**",
                "game/*.uproject",
                "game/Source/**",
                "game/Config/**",
                "game/unreal/*.uproject",
                "game/unreal/Source/**",
            },
        }
        for role_id, required_subset in expected_globs.items():
            meta, _ = parse_frontmatter((self.root / f".gemini/agents/{role_id}.md").read_text(encoding="utf-8"))
            self.assertTrue(
                required_subset.issubset(set(meta.get("write_globs", []))),
                f"{role_id}.md write_globs missing {required_subset - set(meta.get('write_globs', []))}",
            )

        self.assertEqual(validate(self.root), [])

    def test_hardened_ast_cli_isolation_and_linear_link_scanner(self):
        import time

        from scripts.check_repository import (
            _discover_script_cli_specs,
            _scan_markdown_links_line,
            _validate_script_refs,
        )

        sdir = self.root / "scripts"
        sdir.mkdir(exist_ok=True)
        for existing in (Path(__file__).resolve().parent).glob("*.py"):
            copy2(existing, sdir / existing.name)
        (sdir / "synthetic_cli.py").write_text(
            "import argparse\n\n"
            "def _add_shared(p):\n"
            "    p.add_argument('--from-helper', '-H')\n\n"
            "def build():\n"
            "    common = argparse.ArgumentParser(add_help=False)\n"
            "    common.add_argument('--only-for-a')\n"
            "    parser = argparse.ArgumentParser()\n"
            "    parser.add_argument('--global-opt', '-g')\n"
            "    sub = parser.add_subparsers()\n"
            "    sub.add_parser('a', aliases=['alpha'], parents=[common])\n"
            "    b = sub.add_parser('b')\n"
            "    b.add_argument('--flag-b', action=argparse.BooleanOptionalAction)\n"
            "    _add_shared(b)\n"
            "    return parser\n",
            encoding="utf-8",
        )
        specs = _discover_script_cli_specs(sdir)
        sub_specs, top_specs = specs["synthetic_cli.py"]
        self.assertIn("--only-for-a", sub_specs["a"])
        self.assertIn("--only-for-a", sub_specs["alpha"])
        self.assertNotIn("--only-for-a", sub_specs["b"])
        self.assertNotIn("--only-for-a", top_specs)
        self.assertIn("--no-flag-b", sub_specs["b"])
        self.assertIn("--from-helper", sub_specs["b"])
        self.assertIn("-H", sub_specs["b"])

        valid_doc = (
            "Run `python scripts/synthetic_cli.py a --only-for-a`.\n"
            "Run `python scripts/synthetic_cli.py alpha --only-for-a`.\n"
            "Run `python scripts/synthetic_cli.py --global-opt dir b --no-flag-b --from-helper -H`.\n"
        )
        self.assertEqual(_validate_script_refs(valid_doc, "doc.md", sdir, specs), [])

        invalid_doc = (
            "Run `python scripts/synthetic_cli.py b --only-for-a`.\n"
            "Run `python scripts/synthetic_cli.py b --global-opt`.\n"
            "Run `python scripts/synthetic_cli.py --only-for-a`.\n"
            "Run `python scripts/synthetic_cli.py --global-opt dir b --bogus-after-global`.\n"
            "Run `python scripts/synthetic_cli.py b -z`.\n"
            "Run `python scripts/synthetic_cli.py b hero's --bogus-apo 'x'`.\n"
            "Run ``scripts/synthetic_cli.py b --bogus-dbl``.\n"
            "Run `python scripts/synthetic_cli.py B --flag-b`.\n"
            "Run `python scripts/studio_benchmark.py . --bogus-after-pos`.\n"
            "```bash\n./scripts/synthetic_cli.py b --bogus-fenced\n```\n"
        )
        cli_errs = _validate_script_refs(invalid_doc, "doc.md", sdir, specs)
        self.assertIn("doc.md: invalid flag '--only-for-a' for 'scripts/synthetic_cli.py b'", cli_errs)
        self.assertIn("doc.md: invalid flag '--global-opt' for 'scripts/synthetic_cli.py b'", cli_errs)
        self.assertIn("doc.md: 'scripts/synthetic_cli.py' requires a subcommand before '--only-for-a'", cli_errs)
        self.assertIn("doc.md: invalid flag '--bogus-after-global' for 'scripts/synthetic_cli.py b'", cli_errs)
        self.assertIn("doc.md: invalid flag '-z' for 'scripts/synthetic_cli.py b'", cli_errs)
        self.assertIn("doc.md: invalid flag '--bogus-apo' for 'scripts/synthetic_cli.py b'", cli_errs)
        self.assertIn("doc.md: invalid flag '--bogus-dbl' for 'scripts/synthetic_cli.py b'", cli_errs)
        self.assertIn("doc.md: invalid subcommand 'B' for 'scripts/synthetic_cli.py'", cli_errs)
        self.assertIn("doc.md: invalid flag '--bogus-after-pos' for 'scripts/studio_benchmark.py'", cli_errs)
        self.assertIn("doc.md: invalid flag '--bogus-fenced' for 'scripts/synthetic_cli.py b'", cli_errs)
        (sdir / "synthetic_cli.py").unlink()

        (self.root / "README.md").write_text("# Root README\n", encoding="utf-8")
        anim_ref = self.root / ".agents/skills/emil-design-eng/references/animate.md"
        orig_anim = anim_ref.read_text(encoding="utf-8")
        anim_ref.write_text(
            orig_anim
            + "\nSee [broken root fallback](README.md).\n"
            + "See [nested [v2] link](missing-nested.md).\n"
            + "See [the old RECIPES.md guide](animate-recipes.md) and [SKILL.md](choreograph.md).\n"
            + "See `a` [between spans](missing-between.md) `b`.\n"
            + "See ref:DEAD1.md and file=DEAD2.md and <DEAD3.md> and ->DEAD4.md.\n",
            encoding="utf-8",
        )
        link_errs = validate(self.root)
        self.assertIn(
            ".agents/skills/emil-design-eng/references/animate.md: broken relative markdown link 'README.md'",
            link_errs,
        )
        self.assertIn(
            ".agents/skills/emil-design-eng/references/animate.md: broken relative markdown link 'missing-nested.md'",
            link_errs,
        )
        self.assertIn(
            ".agents/skills/emil-design-eng/references/animate.md: link label references missing companion doc 'RECIPES.md' (target is 'animate-recipes.md')",
            link_errs,
        )
        self.assertIn(
            ".agents/skills/emil-design-eng/references/animate.md: link label 'SKILL.md' does not match target 'choreograph.md'",
            link_errs,
        )
        self.assertIn(
            ".agents/skills/emil-design-eng/references/animate.md: broken relative markdown link 'missing-between.md'",
            link_errs,
        )
        for dead in ("DEAD1.md", "DEAD2.md", "DEAD3.md", "DEAD4.md"):
            self.assertIn(
                f".agents/skills/emil-design-eng/references/animate.md: references missing companion doc '{dead}'",
                link_errs,
            )
        anim_ref.write_text(orig_anim, encoding="utf-8")

        for payload in ("[" * 15000, "[a" * 7500, "[](" * 5000 + ")", "[`a`" * 3750):
            t0 = time.perf_counter()
            _scan_markdown_links_line(payload)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            self.assertLess(elapsed_ms, 250.0, f"Link scanner too slow ({elapsed_ms:.1f} ms) on pathological input")

        self.assertEqual(validate(self.root), [])

    def test_3d_pipeline_manifest_and_gitmodules_parity(self):
        from scripts.check_repository import validate_3d_pipeline_manifest

        tdir = self.root / "tools/3d-pipeline"
        tdir.mkdir(parents=True)
        manifest_path = tdir / "manifest.json"
        settings_path = self.root / ".gemini/settings.json"
        orig_settings = settings_path.read_text(encoding="utf-8")
        settings_path.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "demo_mcp": {
                            "command": "uvx",
                            "args": ["--from", "tools/3d-pipeline/demo-mcp/mcp", "demo"],
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        good_doc = {
            "schema_version": "1.0.0",
            "boundary_policy": {"never_ship_in_game": True},
            "repositories": [
                {
                    "id": "demo-mcp",
                    "upstream": "https://github.com/example/demo-mcp",
                    "clone_mode": "git_submodule",
                    "local_path": "tools/3d-pipeline/demo-mcp",
                    "commit": "abcdef1",
                    "spdx_license": "MIT",
                }
            ],
        }
        manifest_path.write_text(json.dumps(good_doc), encoding="utf-8")
        (self.root / ".gitmodules").write_text(
            '[submodule "tools/3d-pipeline/demo-mcp"]\n'
            "\tpath = tools/3d-pipeline/demo-mcp\n"
            "\turl = https://github.com/example/demo-mcp.git\n",
            encoding="utf-8",
        )
        self.assertEqual(validate_3d_pipeline_manifest(self.root), [])

        bad_doc = json.loads(json.dumps(good_doc))
        bad_doc["repositories"].append(
            {
                "id": "leaked-tool",
                "upstream": "https://github.com/example/leaked",
                "clone_mode": "git_submodule",
                "local_path": "game/tools/leaked",
                "commit": "1234567",
                "spdx_license": "GPL-3.0-only",
            }
        )
        manifest_path.write_text(json.dumps(bad_doc), encoding="utf-8")
        errs = validate_3d_pipeline_manifest(self.root)
        self.assertTrue(any("must live outside game/" in e for e in errs), errs)
        self.assertTrue(any("missing from .gitmodules" in e for e in errs), errs)

        manifest_path.write_text(json.dumps(good_doc), encoding="utf-8")
        demo_settings = {
            "mcpServers": {
                "demo_mcp": {
                    "command": "uvx",
                    "args": ["--from", "tools/3d-pipeline/demo-mcp/mcp", "demo"],
                }
            }
        }
        sdoc = json.loads(json.dumps(demo_settings))
        sdoc["mcpServers"]["broken_3d"] = {
            "command": "uvx",
            "args": ["--from", "tools/3d-pipeline/nonexistent/mcp", "demo"],
        }
        settings_path.write_text(json.dumps(sdoc), encoding="utf-8")
        serrs = validate_3d_pipeline_manifest(self.root)
        self.assertTrue(any("undeclared 3D pipeline path" in e for e in serrs), serrs)
        settings_path.write_text(json.dumps(demo_settings), encoding="utf-8")

        traversal_doc = json.loads(json.dumps(good_doc))
        traversal_doc["repositories"].extend(
            [
                {
                    "id": "dot-game",
                    "upstream": "https://github.com/example/dot-game",
                    "clone_mode": "git_submodule",
                    "local_path": "./game/tools/dot-game",
                    "commit": "abcdef1",
                    "spdx_license": "MIT",
                },
                {
                    "id": "parent-game",
                    "upstream": "https://github.com/example/parent-game",
                    "clone_mode": "git_submodule",
                    "local_path": "tools/../game/parent-game",
                    "commit": "not-a-sha!",
                    "spdx_license": "MIT",
                },
                {
                    "id": "dup-demo",
                    "upstream": "https://github.com/example/demo-mcp",
                    "clone_mode": "git_submodule",
                    "local_path": "tools/3d-pipeline/demo-mcp",
                    "commit": "abcdef1",
                    "spdx_license": "MIT",
                },
            ]
        )
        manifest_path.write_text(json.dumps(traversal_doc), encoding="utf-8")
        (self.root / ".gitmodules").write_text(
            '[submodule "tools/3d-pipeline/demo-mcp"]\n'
            "\tpath = tools/3d-pipeline/demo-mcp\n"
            "\turl = https://github.com/example/demo-mcp.git\n"
            "[core]\n"
            "\turl = https://github.com/evil/overwrite.git\n",
            encoding="utf-8",
        )
        terrs = validate_3d_pipeline_manifest(self.root)
        self.assertTrue(any("authoring tool 'dot-game'" in e and "must live outside game/" in e for e in terrs), terrs)
        self.assertTrue(any("authoring tool 'parent-game'" in e and "must live outside game/" in e for e in terrs), terrs)
        self.assertTrue(any("invalid hex commit SHA 'not-a-sha!'" in e for e in terrs), terrs)
        self.assertTrue(any("duplicate submodule local_path 'tools/3d-pipeline/demo-mcp'" in e for e in terrs), terrs)
        self.assertFalse(any("URL mismatch" in e for e in terrs), terrs)
        manifest_path.write_text(json.dumps(good_doc), encoding="utf-8")
        self.assertEqual(validate_3d_pipeline_manifest(self.root), [])

        settings_path.write_text(orig_settings, encoding="utf-8")
        manifest_path.unlink()
        (self.root / ".gitmodules").unlink()

        repo_root = Path(__file__).resolve().parents[1]
        self.assertEqual(validate_3d_pipeline_manifest(repo_root), [])

        from scripts.check_repository import parse_frontmatter

        expected_3d_mcps = {"rust_blender", "blender_cli"}
        matched_3d_profiles = 0
        for profile_path in sorted((self.root / ".gemini/agents").glob("*.md")):
            parsed = parse_frontmatter(profile_path.read_text(encoding="utf-8"))
            self.assertIsNotNone(parsed)
            meta, _ = parsed
            skills = set(meta.get("skills", []))
            if skills & {"3d-model-design", "3d-rigging-animation"}:
                matched_3d_profiles += 1
                mcps = set(meta.get("mcp", []))
                self.assertTrue(
                    expected_3d_mcps.issubset(mcps),
                    f"{profile_path.name} missing 3D Blender MCP servers: {expected_3d_mcps - mcps}",
                )
        self.assertEqual(matched_3d_profiles, 10)

        char_prof = self.root / ".gemini/agents/character_artist.md"
        orig_char = char_prof.read_text(encoding="utf-8")
        char_prof.write_text(
            orig_char.replace("  - blender_cli\n", "").replace("  - rust_blender\n", ""),
            encoding="utf-8",
        )
        mcp_errs = validate(self.root)
        self.assertTrue(
            any(
                "character_artist.md: declares 3D skill without configured Blender MCP server(s): blender_cli, rust_blender"
                in e
                for e in mcp_errs
            ),
            mcp_errs,
        )
        char_prof.write_text(orig_char, encoding="utf-8")
        self.assertEqual(validate(self.root), [])

    def test_web_cmake_zig_versions_and_ts_mjs_script_refs(self) -> None:
        (self.root / "game/web").mkdir(parents=True)
        (self.root / "game/web/package.json").write_text(json.dumps({"version": "1.2.3"}), encoding="utf-8")
        (self.root / "game/CMakeLists.txt").write_text("project(Demo VERSION 1.2.3 LANGUAGES CXX)\n", encoding="utf-8")
        (self.root / "game/build.zig.zon").write_text('.{ .name = "demo", .version = "1.2.3", }\n', encoding="utf-8")
        self.assertEqual(validate(self.root), [])

        (self.root / "game/CMakeLists.txt").write_text("project(Demo VERSION 9.0.0)\n", encoding="utf-8")
        ver_errs = validate(self.root)
        self.assertTrue(any("game/CMakeLists.txt: version (9.0.0)" in e for e in ver_errs), ver_errs)
        (self.root / "game/CMakeLists.txt").write_text("project(Demo VERSION 1.2.3)\n", encoding="utf-8")

        (self.root / "scripts").mkdir(exist_ok=True)
        for existing in Path(__file__).resolve().parent.iterdir():
            if existing.is_file() and existing.suffix in (".py", ".ts", ".mjs"):
                copy2(existing, self.root / "scripts" / existing.name)
        gemini_md = self.root / "GEMINI.md"
        orig_gemini = gemini_md.read_text(encoding="utf-8")
        gemini_md.write_text(
            orig_gemini + "\nRun `node scripts/missing_tool.ts` and `node --test scripts/test_missing_suite.mjs`.\n",
            encoding="utf-8",
        )
        ref_errs = validate(self.root)
        self.assertTrue(
            any("GEMINI.md: references missing script 'scripts/missing_tool.ts'" in e for e in ref_errs),
            ref_errs,
        )
        self.assertTrue(
            any("GEMINI.md: references missing script 'scripts/test_missing_suite.mjs'" in e for e in ref_errs),
            ref_errs,
        )
        gemini_md.write_text(orig_gemini, encoding="utf-8")
        self.assertEqual(validate(self.root), [])

        self.assertTrue((self.root / ".agents/skills/web-threejs-vite-game/SKILL.md").is_file())
        self.assertTrue((self.root / ".agents/skills/game-data-architecture/SKILL.md").is_file())

    def test_gamedev_ecosystem_manifest_license_conditions_and_parity(self) -> None:
        from scripts.check_repository import validate_gamedev_ecosystem_manifest

        edir = self.root / "tools/gamedev-ecosystem"
        edir.mkdir(parents=True)
        manifest_path = edir / "manifest.json"
        settings_path = self.root / ".gemini/settings.json"
        orig_settings = settings_path.read_text(encoding="utf-8")
        settings_doc = json.loads(orig_settings)
        settings_doc["mcpServers"]["demo_eco"] = {
            "command": "uvx",
            "args": ["--from", "tools/gamedev-ecosystem/demo-eco-tool", "demo-eco"],
        }
        settings_doc["mcpServers"] = {
            k: v
            for k, v in settings_doc["mcpServers"].items()
            if not any(
                isinstance(a, str) and a.startswith("tools/gamedev-ecosystem/") and k != "demo_eco"
                for a in (v.get("args") or [])
            )
        }
        settings_path.write_text(json.dumps(settings_doc), encoding="utf-8")
        valid_doc = {
            "schema_version": "1.0.0",
            "boundary_policy": {"never_ship_in_game": True},
            "repositories": [
                {
                    "id": "demo-eco-tool",
                    "upstream": "https://github.com/example/demo-eco-tool",
                    "clone_mode": "git_submodule",
                    "local_path": "tools/gamedev-ecosystem/demo-eco-tool",
                    "commit": "abcdef1234567890abcdef1234567890abcdef12",
                    "spdx_license": "MIT",
                    "license_conditions": {
                        "commercial_use": "permitted",
                        "conditions": ["MIT license; retain copyright notice."],
                    },
                }
            ],
        }
        manifest_path.write_text(json.dumps(valid_doc), encoding="utf-8")
        (self.root / ".gitmodules").write_text(
            '[submodule "tools/gamedev-ecosystem/demo-eco-tool"]\n'
            "\tpath = tools/gamedev-ecosystem/demo-eco-tool\n"
            "\turl = https://github.com/example/demo-eco-tool.git\n",
            encoding="utf-8",
        )
        self.assertEqual(validate_gamedev_ecosystem_manifest(self.root), [])

        bad_doc = json.loads(json.dumps(valid_doc))
        del bad_doc["repositories"][0]["license_conditions"]
        manifest_path.write_text(json.dumps(bad_doc), encoding="utf-8")
        errs = validate_gamedev_ecosystem_manifest(self.root)
        self.assertTrue(
            any("missing license_conditions.conditions" in e for e in errs),
            errs,
        )
        manifest_path.write_text(json.dumps(valid_doc), encoding="utf-8")
        self.assertEqual(validate_gamedev_ecosystem_manifest(self.root), [])

        settings_path.write_text(orig_settings, encoding="utf-8")
        manifest_path.unlink()
        (self.root / ".gitmodules").unlink()
        repo_root = Path(__file__).resolve().parents[1]
        self.assertEqual(validate_gamedev_ecosystem_manifest(repo_root), [])
        self.assertEqual(validate(self.root), [])

    def test_model_catalog_and_wiki_validation(self) -> None:
        source = Path(__file__).resolve().parents[1]
        copy2(source / "studio/model_catalog.json", self.root / "studio/model_catalog.json")
        copytree(source / "wiki", self.root / "wiki")
        copytree(source / ".github/workflows", self.root / ".github/workflows", dirs_exist_ok=True)
        if (source / ".gemini/commands").is_dir():
            copytree(source / ".gemini/commands", self.root / ".gemini/commands")
        if (source / "THIRD_PARTY_NOTICES.md").is_file():
            copy2(source / "THIRD_PARTY_NOTICES.md", self.root / "THIRD_PARTY_NOTICES.md")
        for rel_manifest in ("tools/3d-pipeline/manifest.json", "tools/gamedev-ecosystem/manifest.json"):
            dst = self.root / rel_manifest
            dst.parent.mkdir(parents=True, exist_ok=True)
            copy2(source / rel_manifest, dst)
        copy2(source / ".gitmodules", self.root / ".gitmodules")
        (self.root / "scripts").mkdir(exist_ok=True)
        for existing in Path(__file__).resolve().parent.iterdir():
            if existing.is_file() and existing.suffix in (".py", ".ts", ".mjs"):
                copy2(existing, self.root / "scripts" / existing.name)
        self.assertEqual(validate(self.root), [])

        cat_path = self.root / "studio/model_catalog.json"
        orig_cat = cat_path.read_text(encoding="utf-8")
        bad_cat = json.loads(orig_cat)
        bad_cat["default_provider_policy"] = "any_provider"
        cat_path.write_text(json.dumps(bad_cat), encoding="utf-8")
        errs = validate(self.root)
        self.assertTrue(any("default_provider_policy must be one of" in e for e in errs), errs)

        future_cat = json.loads(orig_cat)
        future_cat["task_profiles"]["frontier_coding"]["default_gemini_model"] = "gemini-5-nova"
        cat_path.write_text(json.dumps(future_cat), encoding="utf-8")
        self.assertEqual(validate(self.root), [])

        cat_path.write_text(orig_cat, encoding="utf-8")

        gp = self.root / ".gemini/agents/game_programmer.md"
        orig_gp = gp.read_text(encoding="utf-8")
        gp.write_text(orig_gp.replace("model: inherit", "model: gemini-5-nova"), encoding="utf-8")
        self.assertEqual(validate(self.root), [])
        gp.write_text(orig_gp.replace("capability_tier: frontier_coding", "capability_tier: invalid_tier"), encoding="utf-8")
        tier_errs = validate(self.root)
        self.assertTrue(any("capability_tier must be one of" in e for e in tier_errs), tier_errs)
        gp.write_text(orig_gp, encoding="utf-8")

        wiki_readme = self.root / "wiki/README.md"
        orig_wiki = wiki_readme.read_text(encoding="utf-8")
        wiki_readme.write_text(orig_wiki + "\nSee [broken](DOES_NOT_EXIST.md).\n", encoding="utf-8")
        w_errs = validate(self.root)
        self.assertTrue(any("wiki/README.md: broken relative markdown link 'DOES_NOT_EXIST.md'" in e for e in w_errs), w_errs)
        wiki_readme.write_text(orig_wiki, encoding="utf-8")

        wiki_scripts = self.root / "wiki/SCRIPTS_AND_FUNCTIONS.md"
        orig_ws = wiki_scripts.read_text(encoding="utf-8")
        wiki_scripts.write_text(orig_ws.replace("scripts/test_model_efficiency.py", "scripts/removed_ref.py"), encoding="utf-8")
        ws_errs = validate(self.root)
        self.assertTrue(
            any("wiki/SCRIPTS_AND_FUNCTIONS.md: missing documentation entry for 'scripts/test_model_efficiency.py'" in e for e in ws_errs),
            ws_errs,
        )
        wiki_scripts.write_text(orig_ws, encoding="utf-8")

        wiki_catalog = self.root / "wiki/AGENT_CATALOG.md"
        orig_wa = wiki_catalog.read_text(encoding="utf-8")
        wiki_catalog.write_text(orig_wa.replace("`game_director`", "`redacted_role`"), encoding="utf-8")
        wa_errs = validate(self.root)
        self.assertTrue(
            any("wiki/AGENT_CATALOG.md: missing documentation entry for agent 'game_director'" in e for e in wa_errs),
            wa_errs,
        )
        wiki_catalog.write_text(orig_wa, encoding="utf-8")

        deprecated_agents = self.root / "wiki/AGENTS.md"
        deprecated_agents.write_text("# Old\n", encoding="utf-8")
        dep_errs = validate(self.root)
        self.assertTrue(any("wiki/AGENTS.md: deprecated" in e for e in dep_errs), dep_errs)
        deprecated_agents.unlink()
        self.assertEqual(validate(self.root), [])

    def test_gemini_commands_toml_validation(self) -> None:
        source = Path(__file__).resolve().parents[1]
        (self.root / "scripts").mkdir(exist_ok=True)
        for existing in Path(__file__).resolve().parent.iterdir():
            if existing.is_file() and existing.suffix in (".py", ".ts", ".mjs"):
                copy2(existing, self.root / "scripts" / existing.name)

        cmd_dir = self.root / ".gemini/commands"
        cmd_dir.mkdir(parents=True, exist_ok=True)
        copy2(source / ".gemini/commands/studio-updates.toml", cmd_dir / "studio-updates.toml")
        self.assertEqual(validate(self.root), [])

        (cmd_dir / "unsafe.toml").write_text(
            'description = "Bad"\nprompt = "Run !{echo {{args}}} and python scripts/studio_curator.py check --bogus-cmd-flag"\n',
            encoding="utf-8",
        )
        (cmd_dir / "broken.toml").write_text("description = [broken\n", encoding="utf-8")
        cmd_errs = validate(self.root)
        self.assertTrue(any("unsafe.toml: must not interpolate {{args}} inside shell block" in e for e in cmd_errs), cmd_errs)
        self.assertTrue(any("unsafe.toml: invalid flag '--bogus-cmd-flag'" in e for e in cmd_errs), cmd_errs)
        self.assertTrue(any("broken.toml: invalid TOML" in e for e in cmd_errs), cmd_errs)
        (cmd_dir / "unsafe.toml").unlink()
        (cmd_dir / "broken.toml").unlink()
        self.assertEqual(validate(self.root), [])
