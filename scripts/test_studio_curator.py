import datetime as dt
import http.client
import io
import json
import subprocess
import tomllib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch

from scripts import studio_curator as sc


class StudioCuratorUnitTests(TestCase):
    def setUp(self) -> None:
        self.repo_root = Path(__file__).resolve().parents[1]

    def _make_mini_fixture(self) -> Path:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)

        (root / ".gemini/agents").mkdir(parents=True)
        (root / ".gemini/commands").mkdir(parents=True)
        (root / ".agents/skills/studio-curator").mkdir(parents=True)
        (root / ".agents/skills/unslop-anything").mkdir(parents=True)
        (root / ".agents/skills/impeccable").mkdir(parents=True)
        (root / ".agents/skills/emil-design-eng").mkdir(parents=True)
        (root / ".agents/skills/godot-export").mkdir(parents=True)
        (root / ".agents/skills/design-taste-frontend").mkdir(parents=True)
        (root / ".github/workflows").mkdir(parents=True)
        (root / "studio").mkdir(parents=True)
        (root / "tools/3d-pipeline").mkdir(parents=True)
        (root / "tools/gamedev-ecosystem").mkdir(parents=True)

        (root / "GEMINI.md").write_text("# Studio\n", encoding="utf-8")
        for f in (
            "PRODUCTION.md",
            "handoff.md",
            "studio/WORKBOARD.md",
            "studio/ASSETS.md",
            "studio/DEVOPS.md",
            "studio/SECURITY.md",
            "studio/VOICE.md",
        ):
            (root / f).write_text("# Doc\n", encoding="utf-8")
        (root / "studio/ROSTER.md").write_text(
            "| Role ID | Owns |\n|---|---|\n| [studio_curator](../.agents/skills/studio-curator/SKILL.md) | Curates |\n",
            encoding="utf-8",
        )
        (root / ".gemini/agents/studio_curator.md").write_text(
            "---\n"
            "name: studio_curator\n"
            "description: Curator\n"
            "kind: local\n"
            "model: inherit\n"
            "capability_tier: frontier_reasoning\n"
            "thinking_level: high\n"
            "read_only: false\n"
            "skills:\n"
            "  - studio-curator\n"
            "  - unslop-anything\n"
            "  - impeccable\n"
            "  - emil-design-eng\n"
            "  - godot-export\n"
            "  - design-taste-frontend\n"
            "tools:\n"
            "  - read_file\n"
            "write_globs:\n"
            "  - .gemini/agents/*.md\n"
            "mcp: []\n"
            "---\n\n"
            "Route to `.agents/skills/studio-curator/SKILL.md`.\n",
            encoding="utf-8",
        )
        (root / ".gemini/commands/studio-updates.toml").write_text(
            'description = "Check updates"\nprompt = "Run studio_curator with {{args}} safely."\n',
            encoding="utf-8",
        )

        (root / ".agents/skills/studio-curator/SKILL.md").write_text(
            "---\nname: studio-curator\ndescription: Curate studio\n---\n\n"
            "## Scope\nAudit.\n"
            "## Raw Starting Material\nRaw telemetry.\n"
            "## Core Frameworks & Mental Models\nTriage.\n"
            "## Unprompted Expert Practices\nGuardrails.\n"
            "## Workflow & Processes\nSteps.\n"
            "## Industry Tools & Standards\nSPDX.\n"
            "## Studio Standards\nNever use deprecated gemini-2.5-pro models.\n"
            "## Verify\nExternal Ground-Truth Oracles: tests.\n",
            encoding="utf-8",
        )
        (root / ".agents/skills/unslop-anything/LICENSE").write_text("MIT\n", encoding="utf-8")
        (root / ".agents/skills/unslop-anything/SKILL.md").write_text(
            "---\nname: unslop-anything\ndescription: Unslop\nlicense: MIT\nmetadata:\n"
            "  upstream: https://github.com/erkamyaman/unslop-anything\n  version: \"3.3.1\"\n---\n\n"
            "Raw Starting Material. Unprompted Expert Practices. External Ground-Truth Oracles.\n",
            encoding="utf-8",
        )
        (root / ".agents/skills/impeccable/LICENSE").write_text("Apache-2.0\n", encoding="utf-8")
        (root / ".agents/skills/impeccable/SKILL.md").write_text(
            "---\nname: impeccable\ndescription: Impeccable\nlicense: Apache-2.0\nmetadata:\n"
            "  upstream: https://github.com/pbakaus/impeccable\n  version: \"4.12.0\"\n---\n\n"
            "Raw Starting Material. Unprompted Expert Practices. External Ground-Truth Oracles.\n",
            encoding="utf-8",
        )
        (root / ".agents/skills/emil-design-eng/LICENSE").write_text("MIT\n", encoding="utf-8")
        (root / ".agents/skills/emil-design-eng/SKILL.md").write_text(
            "---\nname: emil-design-eng\ndescription: Emil\nlicense: MIT\nmetadata:\n"
            "  upstream: https://github.com/emilkowalski/skills\n---\n\n"
            "Raw Starting Material. Unprompted Expert Practices. External Ground-Truth Oracles.\n",
            encoding="utf-8",
        )
        (root / ".agents/skills/design-taste-frontend/LICENSE").write_text("MIT\n", encoding="utf-8")
        (root / ".agents/skills/design-taste-frontend/SKILL.md").write_text(
            "---\nname: design-taste-frontend\ndescription: Taste\nlicense: MIT\nmetadata:\n"
            "  upstream: https://github.com/Leonxlnx/taste-skill\n  version: \"2.5.1\"\n---\n\n"
            "Raw Starting Material. Unprompted Expert Practices. External Ground-Truth Oracles.\n",
            encoding="utf-8",
        )
        (root / ".agents/skills/godot-export/LICENSE.txt").write_text("Apache-2.0\n", encoding="utf-8")
        (root / ".agents/skills/godot-export/NOTICE.md").write_text(
            "- **Upstream Repository:** https://github.com/gamedev-skills/awesome-gamedev-agent-skills\n"
            "- **Upstream Subpath:** `skills/godot/godot-export`\n"
            "- **Pinned Commit:** `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`\n"
            "- **License:** Apache-2.0\n",
            encoding="utf-8",
        )
        (root / ".agents/skills/godot-export/SKILL.md").write_text(
            "---\nname: godot-export\ndescription: Export\n---\n\n"
            "Raw Starting Material. Unprompted Expert Practices. External Ground-Truth Oracles.\n",
            encoding="utf-8",
        )

        catalog = {
            "schema_version": "2.0.0",
            "catalog_updated": "2026-12-02",
            "advisory_refresh_days": 90,
            "max_staleness_days": 90,
            "default_provider_policy": "gemini_first_adaptive",
            "autonomous_cross_family_routing": True,
            "override_trigger_phrase": "",
            "gemini_fallback_order": ["gemini-4-neon", "gemini-4-carbon"],
            "gemini_models": {
                "gemini-4-neon": {"status": "active", "thinking_levels": ["low", "medium", "high", "xhigh"]},
                "gemini-4-carbon": {"status": "active", "thinking_levels": ["low", "medium", "high", "xhigh"]},
            },
            "swarm_alternative_providers": {
                "claude": {"models": {"claude-opus-5-5": {"status": "active"}}},
                "openai": {"models": {"gpt-6.2-astra": {"status": "active"}}},
                "xai": {"models": {"grok-4.7": {"status": "active"}}},
            },
            "task_profiles": {
                "ecosystem_curation": {
                    "capability_tier": "frontier_reasoning",
                    "default_gemini_model": "gemini-4-neon",
                    "fallback_gemini_model": "gemini-4-carbon",
                    "thinking_level": "high",
                    "swarm_alternatives": {
                        "claude": "claude-opus-5-5",
                        "openai": "gpt-6.2-astra",
                        "xai": "grok-4.7",
                    },
                    "roles": ["studio_curator"],
                }
            },
        }
        (root / "studio/model_catalog.json").write_text(json.dumps(catalog, indent=2), encoding="utf-8")

        (root / ".gemini/settings.json").write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "blender_typed": {
                            "command": "uvx",
                            "args": ["--from", "tools/3d-pipeline/blender-mcp-server", "blender-mcp-server", "--profile", "compact"],
                        },
                        "godot": {
                            "command": "npx",
                            "args": ["-y", "@coding-solo/godot-mcp@1.0.0"],
                        },
                        "deprecated_srv": {
                            "command": "npx",
                            "args": ["-y", "old-mcp-pkg"],
                        },
                        "blender": {
                            "command": "uvx",
                            "args": ["mcp-for-blender"],
                        },
                    }
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        (root / "tools/3d-pipeline/manifest.json").write_text(
            json.dumps(
                {
                    "boundary_policy": {"never_ship_in_game": True},
                    "repositories": [
                        {
                            "id": "blender-mcp-server",
                            "category": "mcp_and_dev",
                            "upstream": "https://github.com/djeada/blender-mcp-server",
                            "clone_mode": "git_submodule",
                            "local_path": "tools/3d-pipeline/blender-mcp-server",
                            "commit": "1111111111111111111111111111111111111111",
                            "spdx_license": "MIT",
                        },
                        {
                            "id": "blender-mcp",
                            "category": "mcp_and_dev",
                            "upstream": "https://github.com/bpy-dev/blender-mcp",
                            "clone_mode": "git_submodule",
                            "local_path": "tools/3d-pipeline/blender-mcp",
                            "commit": "2222222222222222222222222222222222222222",
                            "spdx_license": "GPL-3.0-or-later",
                        },
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (root / "tools/gamedev-ecosystem/manifest.json").write_text(
            json.dumps(
                {
                    "boundary_policy": {"never_ship_in_game": True},
                    "engine_builtin_plugins": [
                        {
                            "id": "unreal-5.8-official-mcp",
                            "engine": "Unreal Engine 5.8+",
                            "status": "confirmed_official_experimental",
                            "spdx_license": "LicenseRef-Unreal-Engine-EULA",
                        }
                    ],
                    "repositories": [
                        {
                            "id": "awesome-gamedev-agent-skills",
                            "category": "agent_skills",
                            "upstream": "https://github.com/gamedev-skills/awesome-gamedev-agent-skills",
                            "clone_mode": "git_submodule",
                            "local_path": "tools/gamedev-ecosystem/awesome-gamedev-agent-skills",
                            "commit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                            "spdx_license": "Apache-2.0",
                            "license_conditions": {"conditions": ["Preserve Apache-2.0 notice"]},
                        },
                        {
                            "id": "anthropics-skills",
                            "category": "agent_skills",
                            "upstream": "https://github.com/anthropics/skills",
                            "clone_mode": "selective_apache2_vendored_skills",
                            "local_path": None,
                            "commit": "3333333333333333333333333333333333333333",
                            "spdx_license": "Apache-2.0",
                            "license_conditions": {"conditions": ["Apache-2.0 folders only"]},
                        },
                        {
                            "id": "unreachable-tool",
                            "category": "reference",
                            "upstream": "https://github.com/example/unreachable-tool",
                            "clone_mode": "git_submodule",
                            "local_path": "tools/gamedev-ecosystem/unreachable-tool",
                            "commit": "4444444444444444444444444444444444444444",
                            "spdx_license": "MIT",
                            "license_conditions": {"conditions": ["MIT"]},
                        },
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (root / ".gitmodules").write_text(
            '[submodule "tools/3d-pipeline/blender-mcp-server"]\n'
            "\tpath = tools/3d-pipeline/blender-mcp-server\n"
            "\turl = https://github.com/djeada/blender-mcp-server.git\n"
            '[submodule "tools/3d-pipeline/blender-mcp"]\n'
            "\tpath = tools/3d-pipeline/blender-mcp\n"
            "\turl = https://github.com/bpy-dev/blender-mcp.git\n"
            '[submodule "tools/gamedev-ecosystem/awesome-gamedev-agent-skills"]\n'
            "\tpath = tools/gamedev-ecosystem/awesome-gamedev-agent-skills\n"
            "\turl = https://github.com/gamedev-skills/awesome-gamedev-agent-skills.git\n"
            '[submodule "tools/gamedev-ecosystem/unreachable-tool"]\n'
            "\tpath = tools/gamedev-ecosystem/unreachable-tool\n"
            "\turl = https://github.com/example/unreachable-tool.git\n",
            encoding="utf-8",
        )
        (root / ".github/workflows/ci.yml").write_text(
            "name: CI\non: push\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2\n"
            "      - uses: actions/setup-node@v4\n",
            encoding="utf-8",
        )
        return root

    def test_live_repository_offline_check_passes_zero_p0(self) -> None:
        report = sc.run_curator_audit(
            self.repo_root,
            scope="all",
            online=False,
            today=dt.date(2026, 11, 30),
        )
        expected_agents = len(list((self.repo_root / ".gemini/agents").glob("*.md")))
        self.assertGreaterEqual(expected_agents, 40)
        self.assertEqual(report["summary"]["p0_blocking"], 0, report["findings"])
        self.assertGreaterEqual(report["summary"]["agents_audited"], 40)
        self.assertEqual(report["summary"]["agents_audited"], expected_agents)
        self.assertIn("studio_curator", report["sections"]["agents"]["audited_roles"])
        self.assertGreaterEqual(report["summary"]["skills_audited"], 66)
        self.assertIn("studio-curator", {s["name"] for s in report["sections"]["skills"]["skills"]})
        self.assertGreaterEqual(report["summary"]["vendored_skills_audited"], 20)
        self.assertGreaterEqual(report["summary"]["linked_repos_audited"], 58)
        self.assertGreaterEqual(report["summary"]["mcp_servers_audited"], 7)
        self.assertGreaterEqual(report["summary"]["ci_actions_audited"], 3)
        gitlab_ci = report["sections"]["mcp_and_ci"]["gitlab_ci"]
        self.assertFalse(gitlab_ci["present"])
        self.assertEqual(gitlab_ci["missing_in_gitlab"], [])
        self.assertEqual(gitlab_ci["missing_in_github"], [])
        self.assertIn(report["verdict"], ("PASS", "HOLD"))

    def test_url_validation_blocks_unsafe_schemes_and_option_injection(self) -> None:
        self.assertEqual(
            sc.validate_https_repo_url("https://github.com/org/repo.git"),
            "https://github.com/org/repo.git",
        )
        for bad in (
            "file:///etc/passwd",
            "http://github.com/org/repo",
            "--upload-pack=evil",
            "ssh://git@github.com/org/repo",
            "https://user@github.com/org/repo",
            "https://github.com/org/repo\ninjected",
            "https://github.com/org/repo\tinjected",
            "",
        ):
            with self.assertRaises(ValueError, msg=bad):
                sc.validate_https_repo_url(bad)
        res = sc.query_git_remote("--upload-pack=id")
        self.assertFalse(res["ok"])
        self.assertIn("Unsafe", res["error"])

    def test_parse_ls_remote_semver_precedence_prefixed_calver_and_rev_tags(self) -> None:
        sample = (
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\tHEAD\n"
            "1111111111111111111111111111111111111111\trefs/tags/v2.5.1\n"
            "2222222222222222222222222222222222222222\trefs/tags/v2.10.0\n"
            "3333333333333333333333333333333333333333\trefs/tags/v2.10.0^{}\n"
            "4444444444444444444444444444444444444444\trefs/tags/v2.10.1-alpha.1\n"
            "5555555555555555555555555555555555555555\trefs/tags/v2.10.1-rc.2\n"
            "6666666666666666666666666666666666666666\trefs/tags/v2.10.1-rc.10\n"
        )
        parsed = sc.parse_ls_remote_output(sample)
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["head_sha"], "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
        self.assertEqual(parsed["latest_tag"], "v2.10.0")
        self.assertEqual(parsed["latest_tag_sha"], "3333333333333333333333333333333333333333")
        self.assertEqual(parsed["latest_prerelease_tag"], "v2.10.1-rc.10")
        self.assertEqual(parsed["latest_prerelease_sha"], "6666666666666666666666666666666666666666")

        prerelease_only = (
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\tHEAD\n"
            "4444444444444444444444444444444444444444\trefs/tags/v2.0.0-alpha.1\n"
            "5555555555555555555555555555555555555555\trefs/tags/v2.0.0-rc.2\n"
            "6666666666666666666666666666666666666666\trefs/tags/v2.0.0-rc.10\n"
        )
        parsed_pre = sc.parse_ls_remote_output(prerelease_only)
        self.assertEqual(parsed_pre["latest_tag"], "v2.0.0-rc.10")

        self.assertEqual(sc.compare_semver_strings("2.5.1", "v2.10.0"), -1)
        self.assertEqual(sc.compare_semver_strings("4.12.0", "skill-v4.12.1"), -1)
        self.assertEqual(sc.compare_semver_strings("4.12.0", "v4.12.0"), 0)
        self.assertEqual(sc.compare_semver_strings("1.2.3+build.1", "1.2.3+build.2"), 0)
        self.assertEqual(sc.compare_semver_strings("2.10.0", "v2.10.0-rc.1"), 1)
        self.assertEqual(sc.compare_semver_strings("2.0.0-rc.2", "2.0.0-rc.10"), -1)
        self.assertEqual(sc.compare_semver_strings("1.0.0-alpha", "1.0.0-alpha.1"), -1)
        self.assertEqual(sc.compare_semver_strings("1.0.0-1", "1.0.0-alpha"), -1)

        prefixed_sample = (
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\tHEAD\n"
            "1111111111111111111111111111111111111111\trefs/tags/archive/old-v9.9.9\n"
            "2222222222222222222222222222222222222222\trefs/tags/skill-v4.12.0\n"
            "3333333333333333333333333333333333333333\trefs/tags/skill-v4.12.1\n"
            "4444444444444444444444444444444444444444\trefs/tags/cli-v5.0.0\n"
        )
        parsed_pref = sc.parse_ls_remote_output(prefixed_sample)
        self.assertEqual(parsed_pref["tag_scheme"], "prefixed_semver")
        self.assertEqual(parsed_pref["prefixed_latest_tags"]["skill"]["tag"], "skill-v4.12.1")
        self.assertEqual(parsed_pref["prefixed_latest_tags"]["cli"]["tag"], "cli-v5.0.0")
        self.assertNotIn("archive", parsed_pref["prefixed_latest_tags"])

        at_prefixed = (
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\tHEAD\n"
            "1111111111111111111111111111111111111111\trefs/tags/recast-navigation@0.9.2\n"
        )
        self.assertEqual(sc.parse_ls_remote_output(at_prefixed)["latest_tag"], "recast-navigation@0.9.2")

        calver = (
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\tHEAD\n"
            "1111111111111111111111111111111111111111\trefs/tags/20250130\n"
            "2222222222222222222222222222222222222222\trefs/tags/20260730\n"
        )
        self.assertEqual(sc.parse_ls_remote_output(calver)["latest_tag"], "20260730")

        rev = (
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\tHEAD\n"
            "1111111111111111111111111111111111111111\trefs/tags/r186\n"
            "2222222222222222222222222222222222222222\trefs/tags/r187\n"
        )
        self.assertEqual(sc.parse_ls_remote_output(rev)["latest_tag"], "r187")

    def test_online_mock_detects_all_update_surfaces_and_fail_on_updates(self) -> None:
        root = self._make_mini_fixture()
        mock_remotes = {
            "git": {
                "https://github.com/djeada/blender-mcp-server": {
                    "ok": True,
                    "head_sha": "1111111111111111111111111111111111111111",
                    "latest_tag": "v1.0.0",
                },
                "https://github.com/bpy-dev/blender-mcp": {
                    "ok": True,
                    "head_sha": "9999999999999999999999999999999999999999",
                    "latest_tag": "v2.0.0",
                },
                "https://github.com/gamedev-skills/awesome-gamedev-agent-skills": {
                    "ok": True,
                    "head_sha": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                    "latest_tag": "v1.2.0",
                },
                "https://github.com/anthropics/skills": {
                    "ok": True,
                    "head_sha": "cccccccccccccccccccccccccccccccccccccccc",
                },
                "https://github.com/example/unreachable-tool": {
                    "ok": False,
                    "error": "remote unreachable",
                },
                "https://github.com/erkamyaman/unslop-anything": {
                    "ok": True,
                    "head_sha": "dddddddddddddddddddddddddddddddddddddddd",
                    "latest_tag": "v3.4.0",
                    "latest_tag_sha": "dddddddddddddddddddddddddddddddddddddddd",
                },
                "https://github.com/pbakaus/impeccable": {
                    "ok": True,
                    "head_sha": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
                    "latest_tag": "v4.12.0",
                    "latest_tag_sha": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
                },
                "https://github.com/emilkowalski/skills": {
                    "ok": True,
                    "head_sha": "ffffffffffffffffffffffffffffffffffffffff",
                },
                "https://github.com/Leonxlnx/taste-skill": {
                    "ok": True,
                    "head_sha": "1234567890abcdef1234567890abcdef12345678",
                },
                "https://github.com/actions/checkout": {
                    "ok": True,
                    "head_sha": "abcdefabcdefabcdefabcdefabcdefabcdefabcd",
                    "latest_tag": "v4.3.0",
                    "latest_tag_sha": "abcdefabcdefabcdefabcdefabcdefabcdefabcd",
                    "tag_shas": {"v4.2.2": "11bd71901bbe5b1630ceea73d27597364c9af683"},
                },
                "https://github.com/actions/setup-node": {
                    "ok": True,
                    "head_sha": "fedcbafedcbafedcbafedcbafedcbafedcbafedc",
                    "latest_tag": "v5.0.0",
                    "latest_tag_sha": "fedcbafedcbafedcbafedcbafedcbafedcbafedc",
                },
            },
            "npm": {
                "@coding-solo/godot-mcp": {"ok": True, "latest_version": "1.2.0"},
                "old-mcp-pkg": {"ok": True, "latest_version": "0.9.0", "deprecated": "Use new-mcp-pkg"},
            },
            "pypi": {
                "mcp-for-blender": {"ok": True, "latest_version": "0.5.0", "yanked": True},
            },
            "gemini_api": {
                "models": [
                    {"name": "models/gemini-4-carbon", "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-4.5-ultra", "supportedGenerationMethods": ["generateContent"]},
                ]
            },
        }

        report = sc.run_curator_audit(
            root,
            scope="all",
            online=True,
            today=dt.date(2026, 11, 30),
            mock_remotes=mock_remotes,
        )
        findings = report["findings"]
        by_status: dict[str, list[dict]] = {}
        for f in findings:
            by_status.setdefault(f["status"], []).append(f)

        self.assertIn("update_available", by_status)
        self.assertIn("deprecated_package", by_status)
        self.assertIn("yanked_package", by_status)
        self.assertIn("unpinned_action_ref", by_status)
        self.assertIn("advisory_new_models_available", by_status)
        self.assertEqual(by_status["advisory_new_models_available"][0]["severity"], "P2")
        self.assertIn("remote_head_only", by_status)
        self.assertIn("unpinned_upstream", by_status)
        self.assertIn("check_failed", by_status)

        repo_updates = [f for f in by_status["update_available"] if f["surface"] == "repos"]
        self.assertTrue(any("[COPYLEFT" in f["summary"] for f in repo_updates))
        self.assertTrue(any("[MIXED-LICENSE" in f["summary"] for f in repo_updates))

        skill_updates = [f["target"] for f in by_status["update_available"] if f["surface"] == "skills"]
        self.assertIn(".agents/skills/godot-export", skill_updates)
        self.assertIn(".agents/skills/unslop-anything", skill_updates)
        self.assertNotIn(".agents/skills/impeccable", skill_updates)

        ci_updates = [f for f in by_status["update_available"] if f["surface"] == "ci"]
        self.assertTrue(any("setup-node" in f["summary"] and "fedcbafedcba" in f["summary"] for f in ci_updates))

        self.assertEqual(report["verdict"], "FAIL")

        mock_file = root / "mock_remotes.json"
        mock_clean = dict(mock_remotes)
        mock_clean["npm"] = {
            "@coding-solo/godot-mcp": {"ok": True, "latest_version": "1.2.0"},
            "old-mcp-pkg": {"ok": True, "latest_version": "0.9.0"},
        }
        mock_clean["pypi"] = {"mcp-for-blender": {"ok": True, "latest_version": "0.5.0", "yanked": False}}
        mock_file.write_text(json.dumps(mock_clean), encoding="utf-8")

        buf_hold = io.StringIO()
        with redirect_stdout(buf_hold):
            rc_hold = sc.main(["check", "--root", str(root), "--mock-remotes", str(mock_file), "--today", "2026-11-30"])
        self.assertEqual(rc_hold, 0, buf_hold.getvalue())
        self.assertEqual(json.loads(buf_hold.getvalue())["verdict"], "HOLD")

        buf_fail = io.StringIO()
        with redirect_stdout(buf_fail):
            rc_fail = sc.main(
                ["check", "--root", str(root), "--mock-remotes", str(mock_file), "--today", "2026-11-30", "--fail-on-updates"]
            )
        self.assertEqual(rc_fail, 1)
        self.assertEqual(json.loads(buf_fail.getvalue())["verdict"], "FAIL")

    def test_spoofed_ci_action_sha_quoted_deep_subpath_and_unpinned_updates(self) -> None:
        root = self._make_mini_fixture()
        (root / ".github/workflows/ci.yml").write_text(
            "name: CI\non: push\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@deadbeefdeadbeefdeadbeefdeadbeefdeadbeef # v7.0.1\n"
            "      - uses: actions/setup-python@badc0ffebadc0ffebadc0ffebadc0ffebadc0ffe # v5.6.0\n"
            '      - uses: "actions/setup-node@v4"\n'
            "      - uses: github/codeql-action/upload-sarif/v2@1111111111111111111111111111111111111111 # v3.0.0\n",
            encoding="utf-8",
        )
        mock_remotes = {
            "git": {
                "https://github.com/actions/checkout": {
                    "ok": True,
                    "head_sha": "3d3c42e5aac5ba805825da76410c181273ba90b1",
                    "latest_tag": "v7.0.1",
                    "latest_tag_sha": "3d3c42e5aac5ba805825da76410c181273ba90b1",
                },
                "https://github.com/actions/setup-python": {
                    "ok": True,
                    "head_sha": "6d4fd22b20460000000000000000000000000000",
                    "latest_tag": "v7.1.0",
                    "latest_tag_sha": "6d4fd22b20460000000000000000000000000000",
                    "tag_shas": {"v5.6.0": "a26af69be951a213d495a4c3e4e4022e16d87065"},
                },
                "https://github.com/actions/setup-node": {
                    "ok": True,
                    "head_sha": "949feb2413d60000000000000000000000000000",
                    "latest_tag": "v7.1.0",
                    "latest_tag_sha": "949feb2413d60000000000000000000000000000",
                },
                "https://github.com/github/codeql-action": {
                    "ok": True,
                    "head_sha": "2222222222222222222222222222222222222222",
                    "latest_tag": "v3.1.0",
                    "latest_tag_sha": "2222222222222222222222222222222222222222",
                    "tag_shas": {"v3.0.0": "1111111111111111111111111111111111111111"},
                },
            }
        }
        res = sc.audit_mcp_and_ci(root, online=True, include_mcp=False, include_ci=True, mock_remotes=mock_remotes)
        self.assertEqual(res["ci_actions_audited"], 4)
        p0_mismatches = [f for f in res["findings"] if f["severity"] == "P0" and f["status"] == "action_sha_tag_mismatch"]
        self.assertEqual(len(p0_mismatches), 2, res["findings"])
        self.assertTrue(any("actions/checkout" in f["summary"] for f in p0_mismatches))
        self.assertTrue(any("actions/setup-python" in f["summary"] for f in p0_mismatches))
        self.assertTrue(
            any(f["status"] == "update_available" and "actions/setup-node@v4" in f["summary"] for f in res["findings"])
        )
        self.assertTrue(
            any(f["status"] == "update_available" and "github/codeql-action" in f["summary"] for f in res["findings"])
        )

    def test_mcp_parser_uvx_from_npx_package_ranges_extras_and_http_exception(self) -> None:
        self.assertEqual(
            sc._parse_mcp_server_package("uvx", ["--from", "mcp-server-git==1.0.0", "mcp-cli"]),
            {"source": "pypi", "package": "mcp-server-git", "pinned_version": "1.0.0", "floating": False},
        )
        self.assertEqual(
            sc._parse_mcp_server_package("uvx.exe", ["--from=tools/3d-pipeline/blender-mcp-server", "blender-mcp-server"]),
            {
                "source": "local_submodule",
                "package": "tools/3d-pipeline/blender-mcp-server",
                "pinned_version": "submodule_sha",
                "floating": False,
            },
        )
        self.assertEqual(
            sc._parse_mcp_server_package("npx.cmd", ["-y", "--package=@org/pkg@1.0.0", "cli"]),
            {"source": "npm", "package": "@org/pkg", "pinned_version": "1.0.0", "floating": False},
        )
        self.assertEqual(
            sc._parse_mcp_server_package("npx", ["-y", "@org/pkg@^1.0.0"]),
            {"source": "npm", "package": "@org/pkg", "pinned_version": "^1.0.0", "floating": True},
        )
        self.assertEqual(
            sc._parse_mcp_server_package("uvx", ["mcp-pkg[extra]==1.2.3"]),
            {"source": "pypi", "package": "mcp-pkg", "pinned_version": "1.2.3", "floating": False},
        )
        self.assertEqual(
            sc._parse_mcp_server_package("uvx", ["mcp-pkg>=1.0.0"]),
            {"source": "pypi", "package": "mcp-pkg", "pinned_version": ">=1.0.0", "floating": True},
        )

        with patch("urllib.request.urlopen", side_effect=http.client.IncompleteRead(b"part")):
            npm_err = sc.query_npm_latest("@org/pkg")
            pypi_err = sc.query_pypi_latest("mcp-pkg")
        self.assertFalse(npm_err["ok"])
        self.assertFalse(pypi_err["ok"])

        oversized_resp = MagicMock()
        oversized_resp.__enter__.return_value = oversized_resp
        oversized_resp.read.return_value = b"x" * (sc.MAX_REGISTRY_BYTES + 1)
        with patch("urllib.request.urlopen", return_value=oversized_resp):
            capped = sc.query_npm_latest("@org/pkg")
        self.assertFalse(capped["ok"])
        self.assertIn("safety cap", capped["error"])

    def test_scope_isolation_zero_leaked_network_calls_and_cross_surface_dedup(self) -> None:
        root = self._make_mini_fixture()
        git_calls: list[str] = []
        version = {"ok": True, "latest_version": "1.0.0", "error": None}

        def fake_git(url: str, **kw: object) -> dict:
            git_calls.append(sc.normalize_repo_url(url))
            return {
                "ok": True,
                "head_sha": "a" * 40,
                "latest_tag": "v4.2.2",
                "latest_tag_sha": "11bd71901bbe5b1630ceea73d27597364c9af683",
                "latest_prerelease_tag": None,
                "latest_prerelease_sha": None,
                "tag_scheme": "semver",
                "prefixed_latest_tags": {},
                "tag_shas": {"v4.2.2": "11bd71901bbe5b1630ceea73d27597364c9af683"},
                "tag_count": 1,
                "error": None,
            }

        with (
            patch.dict("os.environ", GEMINI_API_KEY="test-gemini", GOOGLE_API_KEY="test-google"),
            patch.object(sc, "fetch_gemini_models_live", return_value={"models": []}) as fetch_models,
            patch.object(sc, "query_git_remote", side_effect=fake_git),
            patch.object(sc, "query_npm_latest", return_value={**version, "deprecated": None}) as npm,
            patch.object(sc, "query_pypi_latest", return_value={**version, "yanked": False}) as pypi,
        ):
            sc.run_curator_audit(root, scope="mcp", online=True, today=dt.date(2026, 11, 30))
            fetch_models.assert_not_called()
            self.assertEqual(git_calls, [])
            self.assertGreater(npm.call_count + pypi.call_count, 0)

            git_calls.clear()
            npm.reset_mock()
            pypi.reset_mock()
            sc.run_curator_audit(root, scope="ci", online=True, today=dt.date(2026, 11, 30))
            fetch_models.assert_not_called()
            npm.assert_not_called()
            pypi.assert_not_called()
            self.assertGreater(len(git_calls), 0)

            git_calls.clear()
            sc.run_curator_audit(root, scope="all", online=True, today=dt.date(2026, 11, 30))
            fetch_models.assert_called_once()
            self.assertEqual(fetch_models.call_args.args[1], "test-gemini")
            awesome_count = sum(1 for u in git_calls if "awesome-gamedev-agent-skills" in u)
            self.assertEqual(awesome_count, 1)

    def test_detects_manifest_skill_sha_skew_missing_license_and_deprecated_model_ref(self) -> None:
        root = self._make_mini_fixture()
        mf_path = root / "tools/gamedev-ecosystem/manifest.json"
        mf = json.loads(mf_path.read_text(encoding="utf-8"))
        mf["repositories"][0]["commit"] = "9999999999999999999999999999999999999999"
        mf_path.write_text(json.dumps(mf, indent=2), encoding="utf-8")

        (root / ".agents/skills/unslop-anything/LICENSE").unlink()
        (root / ".agents/skills/emil-design-eng/LICENSE").unlink()
        (root / ".agents/skills/emil-design-eng/LICENSE.md").write_text("MIT\n", encoding="utf-8")

        cat_path = root / "studio/model_catalog.json"
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        cat["gemini_models"]["gemini-3.1-custom-old"] = {"status": "deprecated", "replacement": "gemini-4-neon"}
        cat_path.write_text(json.dumps(cat, indent=2), encoding="utf-8")

        (root / ".agents/skills/studio-curator/SKILL.md").write_text(
            (root / ".agents/skills/studio-curator/SKILL.md").read_text(encoding="utf-8")
            + "\nUse gemini-3.1-custom-old for summaries.\n",
            encoding="utf-8",
        )

        (root / ".agents/skills/deep-research").mkdir()
        (root / ".agents/skills/deep-research/SKILL.md").write_text(
            "---\nname: deep-research\ndescription: Research\nmetadata:\n"
            "  upstream: https://github.com/example/deep-research\n  commit: invalid-non-hex\n---\n\nBody.\n",
            encoding="utf-8",
        )

        mock_remotes = {
            "git": {
                "https://github.com/gamedev-skills/awesome-gamedev-agent-skills": {
                    "ok": True,
                    "head_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                },
                "https://github.com/pbakaus/impeccable": {
                    "ok": True,
                    "head_sha": "e133001fee028d577d3640aecc107f4d6805cf34",
                    "latest_tag": "cli-v5.0.0",
                    "latest_tag_sha": "4444444444444444444444444444444444444444",
                    "tag_scheme": "prefixed_semver",
                    "prefixed_latest_tags": {
                        "cli": {"tag": "cli-v5.0.0", "sha": "4444444444444444444444444444444444444444"},
                        "skill": {"tag": "skill-v4.12.1", "sha": "4192acd317acc338a5e2a931eec6ba483af81698"},
                    },
                },
                "https://github.com/example/deep-research": {
                    "ok": True,
                    "head_sha": "1234567890abcdef1234567890abcdef12345678",
                },
            }
        }
        res = sc.audit_skills(root, online=True, mock_remotes=mock_remotes)
        statuses = {f["status"] for f in res["findings"]}
        self.assertIn("manifest_skill_sha_mismatch", statuses)
        self.assertIn("missing_license_file", statuses)
        self.assertIn("possible_deprecated_model_ref", statuses)
        self.assertIn("invalid_commit_pin", statuses)

        missing_lic_targets = [f["target"] for f in res["findings"] if f["status"] == "missing_license_file"]
        self.assertIn(".agents/skills/unslop-anything", missing_lic_targets)
        self.assertNotIn(".agents/skills/emil-design-eng", missing_lic_targets)

        godot_entry = next(s for s in res["skills"] if s["name"] == "godot-export")
        self.assertEqual(godot_entry["status"], "manifest_skill_sha_mismatch")

        imp_updates = [
            f for f in res["findings"] if f["target"] == ".agents/skills/impeccable" and f["status"] == "update_available"
        ]
        self.assertEqual(len(imp_updates), 1)
        self.assertIn("skill-v4.12.1", imp_updates[0]["summary"])
        self.assertNotIn("cli-v5.0.0", imp_updates[0]["summary"])

        dr_entry = next(s for s in res["skills"] if s["name"] == "deep-research")
        self.assertEqual(len(dr_entry["remote_checks"]), 1)

        self.assertEqual(sc.classify_license_risk("Limited-NonCommercial"), "regional_or_custom")
        self.assertEqual(sc.classify_license_risk("BSL-1.1"), "regional_or_custom")
        self.assertEqual(sc.classify_license_risk("MIT"), "permissive")
        self.assertEqual(sc.classify_license_risk("GPL-3.0-only"), "copyleft_authoring_only")

    def test_linked_repo_real_dirty_detached_submodule_empty_commit_and_no_head(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)

        sub_dir = root / "tools/gamedev-ecosystem/demo-sub"
        sub_dir.mkdir(parents=True)

        def git(cwd: Path, *args: str) -> str:
            proc = subprocess.run(
                ["git", *args],
                cwd=cwd,
                capture_output=True,
                text=True,
                check=True,
                stdin=subprocess.DEVNULL,
            )
            return proc.stdout.strip()

        git(sub_dir, "init")
        git(sub_dir, "config", "user.email", "test@example.com")
        git(sub_dir, "config", "user.name", "Test")
        (sub_dir / "a.txt").write_text("v1\n", encoding="utf-8")
        git(sub_dir, "add", "a.txt")
        git(sub_dir, "commit", "-m", "c1")
        sha1 = git(sub_dir, "rev-parse", "HEAD")
        (sub_dir / "a.txt").write_text("v2\n", encoding="utf-8")
        git(sub_dir, "add", "a.txt")
        git(sub_dir, "commit", "-m", "c2")
        (sub_dir / "a.txt").write_text("dirty\n", encoding="utf-8")

        (root / "tools/gamedev-ecosystem/manifest.json").write_text(
            json.dumps(
                {
                    "boundary_policy": {"never_ship_in_game": True},
                    "repositories": [
                        {
                            "id": "demo-sub",
                            "category": "reference",
                            "upstream": "https://github.com/example/demo-sub",
                            "clone_mode": "git_submodule",
                            "local_path": "tools/gamedev-ecosystem/demo-sub",
                            "commit": sha1,
                            "spdx_license": "MIT",
                        },
                        {
                            "id": "empty-commit",
                            "category": "reference",
                            "upstream": "https://github.com/example/empty",
                            "clone_mode": "selective",
                            "local_path": None,
                            "commit": "",
                            "spdx_license": "MIT",
                        },
                        {
                            "id": "no-head",
                            "category": "reference",
                            "upstream": "https://github.com/example/nohead",
                            "clone_mode": "selective",
                            "local_path": None,
                            "commit": "1" * 40,
                            "spdx_license": "MIT",
                        },
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (root / ".gitmodules").write_text(
            '[submodule "tools/gamedev-ecosystem/demo-sub"]\n'
            "\tpath = tools/gamedev-ecosystem/demo-sub\n"
            "\turl = https://github.com/example/demo-sub.git\n",
            encoding="utf-8",
        )
        mock = {
            "git": {
                "https://github.com/example/demo-sub": {"ok": True, "head_sha": sha1},
                "https://github.com/example/empty": {"ok": True, "head_sha": "a" * 40},
                "https://github.com/example/nohead": {"ok": True, "head_sha": None, "latest_tag": "v1.0.0", "error": None},
            }
        }
        rep = sc.audit_linked_repos(root, online=True, mock_remotes=mock)
        statuses = {f["status"] for f in rep["findings"]}
        self.assertIn("dirty_submodule_worktree", statuses)
        self.assertIn("uncommitted_submodule_checkout", statuses)
        self.assertIn("invalid_or_missing_commit", statuses)
        self.assertFalse(any(f["target"] == "empty-commit" and f["status"] == "update_available" for f in rep["findings"]))
        no_head_finding = next(f for f in rep["findings"] if f["target"] == "no-head")
        self.assertNotIn(": None", no_head_finding["summary"])
        self.assertIn("no HEAD ref", no_head_finding["summary"])

    def test_cli_subcommands_scoping_briefing_output_and_error_paths(self) -> None:
        root = self._make_mini_fixture()
        out_md = root / "out/briefing.md"

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = sc.main(["briefing", "--root", str(root), "--today", "2026-11-30", "--output", str(out_md)])
        self.assertEqual(rc, 0)
        self.assertTrue(out_md.is_file())
        md_text = out_md.read_text(encoding="utf-8")
        self.assertIn("# Studio Curator Dispatch Briefing", md_text)
        self.assertIn("/studio-updates", md_text)
        self.assertIn("@studio_curator", md_text)

        buf_json = io.StringIO()
        with redirect_stdout(buf_json):
            rc_j = sc.main(["briefing", "--root", str(root), "--today", "2026-11-30", "--format", "json"])
        self.assertEqual(rc_j, 0)
        brief_doc = json.loads(buf_json.getvalue())
        self.assertEqual(brief_doc["target_agent"], "studio_curator")
        self.assertEqual(brief_doc["slash_command"], "/studio-updates")

        for subcmd in ("check-agents", "check-skills", "check-repos"):
            sbuf = io.StringIO()
            with redirect_stdout(sbuf):
                src = sc.main([subcmd, "--root", str(root), "--today", "2026-11-30"])
            self.assertEqual(src, 0, sbuf.getvalue())

        mcp_only = sc.run_curator_audit(root, scope="mcp", online=False, today=dt.date(2026, 11, 30))
        self.assertTrue(all(f["surface"] == "mcp" for f in mcp_only["findings"]))
        ci_only = sc.run_curator_audit(root, scope="ci", online=False, today=dt.date(2026, 11, 30))
        self.assertTrue(all(f["surface"] == "ci" for f in ci_only["findings"]))

        buf_stale = io.StringIO()
        with redirect_stdout(buf_stale):
            rc_stale = sc.main(["check-agents", "--root", str(root), "--today", "2028-06-01", "--fail-on-stale"])
        self.assertEqual(rc_stale, 0)
        stale_doc = json.loads(buf_stale.getvalue())
        self.assertEqual(stale_doc["verdict"], "PASS")
        self.assertTrue(
            any(f["severity"] == "P2" and f["status"] == "model_catalog_advisory" for f in stale_doc["findings"])
        )

        for bad_argv in (
            ["check", "--root", str(root), "--mock-remotes", str(root / "nope.json")],
            ["check", "--root", str(root), "--today", "not-a-date"],
            ["check", "--root", str(root), "--timeout", "0"],
            ["check", "--root", str(root), "--workers", "0"],
            ["check", "--root", str(root), "--max-age-days", "-1"],
            ["check", "--root", str(root / "nonexistent-dir")],
        ):
            err_buf = io.StringIO()
            with redirect_stderr(err_buf):
                rc_bad = sc.main(bad_argv)
            self.assertEqual(rc_bad, 2, bad_argv)
            self.assertFalse(json.loads(err_buf.getvalue())["valid"])

    def test_studio_updates_toml_valid_and_shell_injection_safe(self) -> None:
        toml_path = self.repo_root / ".gemini/commands/studio-updates.toml"
        self.assertTrue(toml_path.is_file())
        parsed = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        self.assertIsInstance(parsed.get("description"), str)
        self.assertTrue(parsed["description"].strip())
        prompt = parsed.get("prompt")
        self.assertIsInstance(prompt, str)
        self.assertIn("studio_curator", prompt)
        self.assertIn("scripts/studio_curator.py", prompt)
        self.assertIn("{{args}}", prompt)
        self.assertNotRegex(prompt, r"!\{[^}]*\{\{args\}\}[^}]*\}")

    def test_clean_fixture_passes_and_corrupt_configs_fail_closed(self) -> None:
        root = self._make_mini_fixture()
        (root / ".github/workflows/ci.yml").write_text(
            "name: CI\non: push\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2\n",
            encoding="utf-8",
        )
        clean_report = sc.run_curator_audit(root, scope="all", online=False, today=dt.date(2026, 11, 30))
        self.assertEqual(clean_report["verdict"], "PASS", clean_report["findings"])
        self.assertEqual(clean_report["summary"]["p0_blocking"], 0)
        self.assertEqual(clean_report["summary"]["p1_high"], 0)

        mock_remotes = {
            "git": {
                "https://github.com/Leonxlnx/taste-skill": {
                    "ok": True,
                    "head_sha": "1234567890abcdef1234567890abcdef12345678",
                }
            },
            "npm": {
                "@coding-solo/godot-mcp": {"ok": True, "latest_version": "1.0.0"},
                "old-mcp-pkg": {"ok": True, "latest_version": "1.2.3"},
            },
            "pypi": {
                "mcp-for-blender": {"ok": True, "latest_version": "2.4.0"},
            },
        }
        skills_res = sc.audit_skills(root, online=True, mock_remotes=mock_remotes)
        taste = next(s for s in skills_res["skills"] if s["name"] == "design-taste-frontend")
        self.assertEqual(taste["status"], "remote_head_only")

        mcp_res = sc.audit_mcp_and_ci(root, online=True, mock_remotes=mock_remotes)
        self.assertTrue(
            any("registry latest: 2.4.0" in f["summary"] for f in mcp_res["findings"] if f["status"] == "floating_version")
        )

        (root / ".gemini/available_models.json").write_text("{corrupt", encoding="utf-8")
        (root / ".gemini/commands/unsafe.toml").write_text(
            'description = "Bad"\nprompt = "Run !{echo {{args}}}"\n',
            encoding="utf-8",
        )
        (root / ".gemini/commands/broken.toml").write_text("not valid = [toml\n", encoding="utf-8")
        (root / ".gemini/settings.json").write_text("{corrupt json", encoding="utf-8")
        (root / "tools/3d-pipeline/manifest.json").write_text("{corrupt json", encoding="utf-8")
        corrupt_report = sc.run_curator_audit(root, scope="all", online=False, today=dt.date(2026, 11, 30))
        self.assertEqual(corrupt_report["verdict"], "FAIL")
        corrupt_statuses = {f["status"] for f in corrupt_report["findings"] if f["severity"] == "P0"}
        self.assertIn("invalid_json", corrupt_statuses)
        self.assertIn("invalid_manifest", corrupt_statuses)
        self.assertIn("invalid_available_models", corrupt_statuses)
        self.assertIn("unsafe_command_interpolation", corrupt_statuses)
        self.assertIn("invalid_command_toml", corrupt_statuses)

        (root / "studio/model_catalog.json").write_text("{corrupt catalog", encoding="utf-8")
        cat_corrupt = sc.run_curator_audit(root, scope="all", online=False, today=dt.date(2026, 11, 30))
        self.assertEqual(cat_corrupt["verdict"], "FAIL")
        self.assertTrue(any(f["status"] == "invalid_catalog" for f in cat_corrupt["findings"]))
        self.assertGreater(cat_corrupt["summary"]["skills_audited"], 0)

        cat_corrupt["findings"].append(
            {
                "severity": "P2",
                "surface": "repos",
                "target": "repo`name",
                "status": "check_failed",
                "summary": "line1\nline2 | pipe",
                "recommended_action": "fix\nnow",
            }
        )
        md = sc.format_markdown_report(cat_corrupt)
        self.assertIn("line1 line2 \\| pipe", md)
        self.assertIn("`repo'name`", md)

    def test_git_remote_uses_non_interactive_flags_and_handles_timeout_tree_cleanup(self) -> None:
        fake_proc = MagicMock()
        fake_proc.pid = 99999
        fake_proc.communicate.side_effect = subprocess.TimeoutExpired(cmd=["git"], timeout=3)
        with (
            patch("subprocess.Popen", return_value=fake_proc) as mock_popen,
            patch.object(sc, "_terminate_process_tree") as mock_term,
        ):
            res = sc.query_git_remote("https://github.com/example/slow-repo", timeout_s=3)
        self.assertFalse(res["ok"])
        self.assertIn("timed out after 3s", res["error"])
        mock_term.assert_called_once_with(fake_proc)
        cmd_arg = mock_popen.call_args.args[0]
        kwargs = mock_popen.call_args.kwargs
        self.assertIn("credential.helper=", cmd_arg)
        self.assertIn("core.askPass=", cmd_arg)
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")
        self.assertEqual(kwargs["env"]["GCM_INTERACTIVE"], "never")
        self.assertEqual(kwargs["env"]["GIT_ASKPASS"], "")

    def test_skill_tags_only_invalid_commit_v_prefix_calver_rev_and_unpinned_formatting(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / ".gemini/agents").mkdir(parents=True)
        (root / ".agents/skills").mkdir(parents=True)

        def add_skill(name: str, meta_lines: list[str]) -> None:
            sdir = root / ".agents/skills" / name
            sdir.mkdir(parents=True)
            (sdir / "LICENSE").write_text("MIT\n", encoding="utf-8")
            meta_block = "\n".join(f"  {ln}" for ln in meta_lines)
            (sdir / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: Test skill\nlicense: MIT\nmetadata:\n{meta_block}\n---\n\nBody.\n",
                encoding="utf-8",
            )

        sha_old = "1" * 40
        sha_new = "2" * 40
        add_skill("tags-only-current", ["upstream: https://github.com/example/tags-only-current", f"commit: {sha_old}"])
        add_skill("tags-only-behind", ["upstream: https://github.com/example/tags-only-behind", f"commit: {sha_old}"])
        add_skill("no-head-no-tag-sha", ["upstream: https://github.com/example/no-head-no-tag-sha", f"commit: {sha_old}"])
        add_skill("bad-pin-online", ["upstream: https://github.com/example/bad-pin-online", "commit: invalid-non-hex"])
        add_skill("v-prefix-lower", ["upstream: https://github.com/example/v-prefix-lower", 'version: "v4.12.0"'])
        add_skill("v-prefix-upper", ["upstream: https://github.com/example/v-prefix-upper", 'version: "V1.0.0"'])
        add_skill("unpinned-tags-only", ["upstream: https://github.com/example/unpinned-tags-only"])
        add_skill("calver-behind", ["upstream: https://github.com/example/calver-behind", 'version: "20250130"'])
        add_skill("calver-current", ["upstream: https://github.com/example/calver-current", 'version: "2026-07-30"'])
        add_skill("rev-behind", ["upstream: https://github.com/example/rev-behind", 'version: "r186"'])
        add_skill("rev-current", ["upstream: https://github.com/example/rev-current", 'version: "r187"'])
        add_skill("ver-no-head-no-match", ["upstream: https://github.com/example/ver-no-head-no-match", 'version: "r186"'])

        mock_remotes = {
            "git": {
                "https://github.com/example/tags-only-current": {
                    "ok": True,
                    "head_sha": None,
                    "latest_tag": "v1.0.0",
                    "latest_tag_sha": sha_old,
                },
                "https://github.com/example/tags-only-behind": {
                    "ok": True,
                    "head_sha": None,
                    "latest_tag": "v1.1.0",
                    "latest_tag_sha": sha_new,
                },
                "https://github.com/example/no-head-no-tag-sha": {
                    "ok": True,
                    "head_sha": None,
                    "latest_tag": None,
                    "latest_tag_sha": None,
                    "error": None,
                },
                "https://github.com/example/bad-pin-online": {
                    "ok": True,
                    "head_sha": "a" * 40,
                    "latest_tag": "v1.0.0",
                    "latest_tag_sha": "a" * 40,
                },
                "https://github.com/example/v-prefix-lower": {
                    "ok": True,
                    "head_sha": "b" * 40,
                    "latest_tag": "v4.13.0",
                    "latest_tag_sha": "b" * 40,
                },
                "https://github.com/example/v-prefix-upper": {
                    "ok": True,
                    "head_sha": "c" * 40,
                    "latest_tag": "v1.1.0",
                    "latest_tag_sha": "c" * 40,
                },
                "https://github.com/example/unpinned-tags-only": {
                    "ok": True,
                    "head_sha": None,
                    "latest_tag": "v2.0.0",
                    "latest_tag_sha": "d" * 40,
                },
                "https://github.com/example/calver-behind": {
                    "ok": True,
                    "head_sha": "e" * 40,
                    "latest_tag": "20260730",
                    "latest_tag_sha": "e" * 40,
                    "tag_scheme": "calver",
                },
                "https://github.com/example/calver-current": {
                    "ok": True,
                    "head_sha": "f" * 40,
                    "latest_tag": "2026-07-30",
                    "latest_tag_sha": "f" * 40,
                    "tag_scheme": "calver",
                },
                "https://github.com/example/rev-behind": {
                    "ok": True,
                    "head_sha": "3" * 40,
                    "latest_tag": "r187",
                    "latest_tag_sha": "3" * 40,
                    "tag_scheme": "revision",
                },
                "https://github.com/example/rev-current": {
                    "ok": True,
                    "head_sha": "4" * 40,
                    "latest_tag": "r187",
                    "latest_tag_sha": "4" * 40,
                    "tag_scheme": "revision",
                },
                "https://github.com/example/ver-no-head-no-match": {
                    "ok": True,
                    "head_sha": None,
                    "latest_tag": "v1.0.0",
                    "latest_tag_sha": "5" * 40,
                },
            }
        }

        res = sc.audit_skills(root, online=True, mock_remotes=mock_remotes)
        by_name = {s["name"]: s for s in res["skills"]}
        findings_by_target: dict[str, list[dict]] = {}
        for f in res["findings"]:
            findings_by_target.setdefault(f["target"], []).append(f)

        self.assertEqual(by_name["tags-only-current"]["status"], "up_to_date")
        self.assertEqual(by_name["tags-only-current"]["remote_checks"][0]["comparison"], "up_to_date")
        self.assertEqual(findings_by_target.get(".agents/skills/tags-only-current", []), [])

        self.assertEqual(by_name["tags-only-behind"]["status"], "update_available")
        behind_fs = findings_by_target[".agents/skills/tags-only-behind"]
        self.assertEqual([f["status"] for f in behind_fs], ["update_available"])
        self.assertIn("v1.1.0", behind_fs[0]["summary"])
        self.assertIn(sha_new[:12], behind_fs[0]["summary"])

        self.assertEqual(by_name["no-head-no-tag-sha"]["status"], "check_failed")
        no_head_fs = findings_by_target[".agents/skills/no-head-no-tag-sha"]
        self.assertEqual([f["status"] for f in no_head_fs], ["check_failed"])
        self.assertIn("Remote returned no HEAD ref", no_head_fs[0]["summary"])

        self.assertEqual(by_name["bad-pin-online"]["status"], "invalid_commit_pin")
        self.assertEqual(by_name["bad-pin-online"]["remote_checks"][0]["comparison"], "invalid_commit_pin")
        bad_pin_fs = findings_by_target[".agents/skills/bad-pin-online"]
        self.assertEqual([f["status"] for f in bad_pin_fs], ["invalid_commit_pin"])

        v_low_fs = findings_by_target[".agents/skills/v-prefix-lower"]
        self.assertEqual([f["status"] for f in v_low_fs], ["update_available"])
        self.assertIn("pinned at v4.12.0", v_low_fs[0]["summary"])
        self.assertNotIn("vv4.12.0", v_low_fs[0]["summary"])

        v_up_fs = findings_by_target[".agents/skills/v-prefix-upper"]
        self.assertEqual([f["status"] for f in v_up_fs], ["update_available"])
        self.assertIn("pinned at V1.0.0", v_up_fs[0]["summary"])
        self.assertNotIn("vV1.0.0", v_up_fs[0]["summary"])

        unpinned_fs = findings_by_target[".agents/skills/unpinned-tags-only"]
        self.assertEqual([f["status"] for f in unpinned_fs], ["unpinned_upstream"])
        self.assertTrue(unpinned_fs[0]["summary"].endswith("(latest tag v2.0.0)"), unpinned_fs[0]["summary"])
        self.assertNotIn(", latest tag", unpinned_fs[0]["summary"])

        self.assertEqual(by_name["calver-behind"]["status"], "update_available")
        cal_fs = findings_by_target[".agents/skills/calver-behind"]
        self.assertEqual([f["status"] for f in cal_fs], ["update_available"])
        self.assertIn("pinned at 20250130", cal_fs[0]["summary"])
        self.assertNotIn("v20250130", cal_fs[0]["summary"])
        self.assertEqual(by_name["calver-current"]["status"], "up_to_date")
        self.assertEqual(findings_by_target.get(".agents/skills/calver-current", []), [])

        self.assertEqual(by_name["rev-behind"]["status"], "update_available")
        rev_fs = findings_by_target[".agents/skills/rev-behind"]
        self.assertEqual([f["status"] for f in rev_fs], ["update_available"])
        self.assertIn("pinned at r186", rev_fs[0]["summary"])
        self.assertNotIn("vr186", rev_fs[0]["summary"])
        self.assertEqual(by_name["rev-current"]["status"], "up_to_date")
        self.assertEqual(findings_by_target.get(".agents/skills/rev-current", []), [])

        self.assertEqual(by_name["ver-no-head-no-match"]["status"], "check_failed")
        self.assertEqual(
            [f["status"] for f in findings_by_target[".agents/skills/ver-no-head-no-match"]],
            ["check_failed"],
        )

    def test_gitlab_ci_parity_drift_and_unpinned_images(self) -> None:
        root = self._make_mini_fixture()
        (root / ".github/workflows/ci.yml").unlink()
        (root / ".github/workflows/studio-ci.yml").write_text(
            "name: Studio CI\non: push\njobs:\n  validate:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2\n"
            "      - run: |\n"
            "          python scripts/check_repository.py\n"
            "          python scripts/model_efficiency.py audit\n"
            "          python scripts/studio_curator.py check\n"
            "          python scripts/shader_vfx_pipeline.py toolkit-audit\n"
            "          python scripts/studio_benchmark.py --strict\n"
            "          node scripts/comment_rules.ts --strict scripts/studio_curator.py\n",
            encoding="utf-8",
        )
        digest = "a" * 64
        (root / ".gitlab-ci.yml").write_text(
            "stages:\n  - validate\n"
            "validate_py:\n"
            "  image: python:3.12-slim\n"
            "  script:\n"
            "    - python scripts/check_repository.py\n"
            "    - python scripts/model_efficiency.py audit\n"
            "    - python scripts/studio_curator.py check\n"
            "    - python scripts/shader_vfx_pipeline.py toolkit-audit\n"
            "    - python scripts/studio_benchmark.py --strict\n"
            "validate_node:\n"
            "  image: node:24-slim\n"
            "  script:\n"
            "    - node scripts/comment_rules.ts --strict scripts/studio_curator.py\n"
            "validate_digest:\n"
            f"  image: registry.example.com:5000/org/tool@sha256:{digest}\n"
            "  script:\n"
            "    - true\n",
            encoding="utf-8",
        )
        clean_ci = sc.audit_mcp_and_ci(root, online=False, include_mcp=False, include_ci=True)
        self.assertEqual(clean_ci["findings"], [])
        self.assertTrue(clean_ci["gitlab_ci"]["present"])
        self.assertEqual(clean_ci["gitlab_ci"]["missing_in_gitlab"], [])
        self.assertEqual(clean_ci["gitlab_ci"]["missing_in_github"], [])

        (root / ".gitlab-ci.yml").write_text(
            "stages:\n  - validate\n"
            "validate_py:\n"
            "  image: python:latest\n"
            "  script:\n"
            "    - python scripts/check_repository.py\n"
            "    - python scripts/model_efficiency.py audit\n"
            "    - python scripts/shader_vfx_pipeline.py toolkit-audit\n"
            "    # - python scripts/studio_benchmark.py --strict\n"
            "validate_untagged:\n"
            "  image: node\n"
            "  script:\n"
            "    - node scripts/comment_rules.ts --strict scripts/studio_curator.py\n"
            "validate_port_no_tag:\n"
            "  image: registry.gitlab.com:5000/team/runner\n"
            "  script:\n"
            "    - true\n"
            "validate_mapping_latest:\n"
            "  image:\n"
            "    entrypoint: ['']\n"
            "    name: alpine:LATEST\n"
            "  script:\n"
            "    - true\n"
            "validate_ok_and_var:\n"
            "  image: python:3.12-slim\n"
            "  script:\n"
            "    - true\n"
            "validate_var:\n"
            "  image: $CUSTOM_CI_IMAGE\n"
            "  script:\n"
            "    - true\n",
            encoding="utf-8",
        )
        drifted_ci = sc.audit_mcp_and_ci(root, online=False, include_mcp=False, include_ci=True)
        parity_findings = [f for f in drifted_ci["findings"] if f["status"] == "ci_workflow_parity_drift"]
        self.assertEqual(len(parity_findings), 1, drifted_ci["findings"])
        self.assertEqual(parity_findings[0]["severity"], "P1")
        self.assertEqual(parity_findings[0]["surface"], "ci")
        self.assertEqual(parity_findings[0]["target"], ".gitlab-ci.yml")
        self.assertIn("scripts/studio_curator.py", parity_findings[0]["summary"])
        self.assertIn("scripts/studio_benchmark.py", parity_findings[0]["summary"])

        image_findings = [f for f in drifted_ci["findings"] if f["status"] == "unpinned_ci_image"]
        self.assertEqual(len(image_findings), 4, image_findings)
        self.assertTrue(all(f["severity"] == "P2" and f["surface"] == "ci" for f in image_findings))
        flagged_summaries = "\n".join(f["summary"] for f in image_findings)
        for expected_img in ("python:latest", "'node'", "registry.gitlab.com:5000/team/runner", "alpine:LATEST"):
            self.assertIn(expected_img, flagged_summaries)
        self.assertNotIn("python:3.12-slim", flagged_summaries)
        self.assertNotIn("CUSTOM_CI_IMAGE", flagged_summaries)

        mcp_only = sc.run_curator_audit(root, scope="mcp", online=False, today=dt.date(2026, 11, 30))
        self.assertTrue(all(f["surface"] == "mcp" for f in mcp_only["findings"]))

        (root / ".github/workflows/studio-ci.yml").write_text(
            "name: Studio CI\non: push\njobs:\n  validate:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2\n"
            "      - run: python scripts/check_repository.py\n",
            encoding="utf-8",
        )
        (root / ".gitlab-ci.yml").write_text(
            "validate_py:\n  image: python:3.12-slim\n  script:\n"
            "    - python scripts/check_repository.py\n"
            "    - node scripts/comment_rules.ts --strict scripts/studio_curator.py\n",
            encoding="utf-8",
        )
        rev_drift = sc.audit_mcp_and_ci(root, online=False, include_mcp=False, include_ci=True)
        rev_parity = [f for f in rev_drift["findings"] if f["status"] == "ci_workflow_parity_drift"]
        self.assertEqual(len(rev_parity), 1)
        self.assertEqual(rev_parity[0]["target"], ".github/workflows/studio-ci.yml")
        self.assertIn("scripts/comment_rules.ts", rev_parity[0]["summary"])

    def test_fabricated_older_github_action_tag_comment_triggers_action_tag_unverified(self) -> None:
        root = self._make_mini_fixture()
        (root / ".github/workflows/ci.yml").write_text(
            "name: CI\non: push\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.999\n"
            "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5.6.0\n"
            "      - uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020 # pin for step 2\n",
            encoding="utf-8",
        )
        mock_remotes = {
            "git": {
                "https://github.com/actions/checkout": {
                    "ok": True,
                    "head_sha": "abcdefabcdefabcdefabcdefabcdefabcdefabcd",
                    "latest_tag": "v4.3.0",
                    "latest_tag_sha": "abcdefabcdefabcdefabcdefabcdefabcdefabcd",
                    "tag_shas": {
                        "v4.2.2": "11bd71901bbe5b1630ceea73d27597364c9af683",
                        "v4.3.0": "abcdefabcdefabcdefabcdefabcdefabcdefabcd",
                    },
                },
                "https://github.com/actions/setup-python": {
                    "ok": True,
                    "head_sha": "6d4fd22b20460000000000000000000000000000",
                    "latest_tag": "v5.7.0",
                    "latest_tag_sha": "6d4fd22b20460000000000000000000000000000",
                    "tag_shas": {
                        "v5.6.0": "a26af69be951a213d495a4c3e4e4022e16d87065",
                        "v5.7.0": "6d4fd22b20460000000000000000000000000000",
                    },
                },
                "https://github.com/actions/setup-node": {
                    "ok": True,
                    "head_sha": "949feb2413d60000000000000000000000000000",
                    "latest_tag": "v4.5.0",
                    "latest_tag_sha": "949feb2413d60000000000000000000000000000",
                    "tag_shas": {
                        "v4.4.0": "49933ea5288caeca8642d1e84afbd3f7d6820020",
                        "v4.5.0": "949feb2413d60000000000000000000000000000",
                    },
                },
            }
        }
        report = sc.run_curator_audit(
            root,
            scope="ci",
            online=True,
            today=dt.date(2026, 11, 30),
            mock_remotes=mock_remotes,
        )
        actions_by_name = {a["action"]: a for a in report["sections"]["mcp_and_ci"]["ci_actions"]}
        self.assertEqual(actions_by_name["actions/checkout"]["status"], "action_tag_unverified")
        self.assertEqual(actions_by_name["actions/setup-python"]["status"], "update_available")
        self.assertIsNone(actions_by_name["actions/setup-node"]["comment_tag"])
        self.assertEqual(actions_by_name["actions/setup-node"]["status"], "update_available")

        checkout_findings = [f for f in report["findings"] if "actions/checkout" in f["summary"]]
        self.assertEqual(len(checkout_findings), 1, checkout_findings)
        self.assertEqual(checkout_findings[0]["severity"], "P1")
        self.assertEqual(checkout_findings[0]["status"], "action_tag_unverified")
        self.assertIn("v4.2.999", checkout_findings[0]["summary"])

        setup_py_findings = [f for f in report["findings"] if "actions/setup-python" in f["summary"]]
        self.assertEqual([f["status"] for f in setup_py_findings], ["update_available"])
        self.assertEqual(setup_py_findings[0]["severity"], "P2")

        setup_node_findings = [f for f in report["findings"] if "actions/setup-node" in f["summary"]]
        self.assertEqual([f["status"] for f in setup_node_findings], ["update_available"])
        self.assertEqual(report["verdict"], "HOLD")

    def test_yaml_block_scalars_anchors_aliases_flow_json_and_command_isolation(self) -> None:
        root = self._make_mini_fixture()
        (root / ".github/workflows/ci.yml").unlink()
        (root / ".github/workflows/studio-ci.yml").write_text(
            "name: Studio CI\non: push\njobs:\n  validate:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - name: Run python scripts/studio_benchmark.py --strict\n"
            "        run: echo \"python scripts/studio_benchmark.py --strict\"\n"
            "      - run: |\n"
            "          cat <<EOF > fixture.yml\n"
            "          - uses: actions/fake-heredoc@v1\n"
            "          EOF\n"
            "          python -X utf8 scripts/check_repository.py\n"
            "          python \\\n"
            "            scripts/studio_curator.py check\n"
            "      - run: >\n"
            "          node --conditions development\n"
            "          scripts/comment_rules.ts --strict scripts/studio_curator.py\n"
            "      - uses: actions/setup-node@v4 #\n",
            encoding="utf-8",
        )
        (root / ".gitlab-ci.yml").write_text(
            ".base:\n"
            "  image: &py_img python:3.12-slim\n"
            ".bad_base:\n"
            "  image: &bad_img\n"
            "    name: python:latest\n"
            "job_ok:\n"
            "  image: *py_img\n"
            "  script:\n"
            "    - |\n"
            "      cat <<EOF > compose.yml\n"
            "      image: should-not-be-parsed\n"
            "      EOF\n"
            "    - PYTHONPATH=. python3 -W error scripts/check_repository.py\n"
            "    - python -X utf8\n"
            "      scripts/studio_curator.py check\n"
            "    - node --conditions development scripts/comment_rules.ts --strict scripts/studio_curator.py\n"
            "job_bad_alias:\n"
            "  image: *bad_img\n"
            "  script:\n"
            "    - echo \"python scripts/studio_benchmark.py --strict\"\n"
            "job_json_flow:\n"
            '  image: {"name": "alpine:latest"}\n'
            "  script:\n"
            "    - true\n"
            "job_empty_img:\n"
            '  image: ""\n'
            "  script:\n"
            "    - true\n",
            encoding="utf-8",
        )
        res = sc.audit_mcp_and_ci(root, online=False, include_mcp=False, include_ci=True)

        self.assertEqual(res["ci_actions_audited"], 1, res["ci_actions"])
        self.assertEqual(res["ci_actions"][0]["action"], "actions/setup-node")
        self.assertEqual(res["ci_actions"][0]["status"], "unpinned_action_ref")
        self.assertFalse(any(a["action"] == "actions/fake-heredoc" for a in res["ci_actions"]))

        self.assertEqual(res["gitlab_ci"]["missing_in_gitlab"], [])
        self.assertEqual(res["gitlab_ci"]["missing_in_github"], [])
        self.assertFalse(any(f["status"] == "ci_workflow_parity_drift" for f in res["findings"]))

        image_findings = [f for f in res["findings"] if f["status"] == "unpinned_ci_image"]
        flagged_imgs = [f["summary"] for f in image_findings]
        self.assertEqual(len(image_findings), 3, image_findings)
        self.assertFalse(any("should-not-be-parsed" in s for s in flagged_imgs))
        self.assertFalse(any("*py_img" in s or "&bad_img" in s or "*bad_img" in s for s in flagged_imgs))
        self.assertEqual(sum(1 for s in flagged_imgs if "'python:latest'" in s), 2)
        self.assertEqual(sum(1 for s in flagged_imgs if "'alpine:latest'" in s), 1)

    def test_action_comment_tag_formats_prefixed_bypass_calver_precedence_and_dual_upstream_status(self) -> None:
        self.assertEqual(sc._extract_comment_tag_token("ratchet:actions/checkout@v4.2.2"), "v4.2.2")
        self.assertEqual(
            sc._extract_comment_tag_token("https://github.com/actions/checkout/releases/tag/v4.2.2"),
            "v4.2.2",
        )
        self.assertEqual(sc._extract_comment_tag_token("pinned to v4.2.2."), "v4.2.2")
        self.assertEqual(sc._extract_comment_tag_token("v4 (Node 24.1.0)"), "v4")
        self.assertEqual(sc._extract_comment_tag_token("20260730"), "20260730")
        self.assertEqual(sc._extract_comment_tag_token("r186"), "r186")
        self.assertIsNone(sc._extract_comment_tag_token("setup Python v3.12"))
        self.assertIsNone(sc._extract_comment_tag_token("see https://example.com/v1.2.3/notes"))
        self.assertIsNone(sc._extract_comment_tag_token("99999999"))

        cal_hijack = (
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\tHEAD\n"
            "1111111111111111111111111111111111111111\trefs/tags/v2.3.4\n"
            "2222222222222222222222222222222222222222\trefs/tags/2024.01.15\n"
        )
        parsed_hijack = sc.parse_ls_remote_output(cal_hijack)
        self.assertEqual(parsed_hijack["latest_tag"], "v2.3.4")
        self.assertEqual(parsed_hijack["tag_scheme"], "semver")

        cal_mixed = (
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\tHEAD\n"
            "1111111111111111111111111111111111111111\trefs/tags/2025.01.30\n"
            "2222222222222222222222222222222222222222\trefs/tags/20260730\n"
        )
        parsed_mixed = sc.parse_ls_remote_output(cal_mixed)
        self.assertEqual(parsed_mixed["latest_tag"], "20260730")
        self.assertEqual(parsed_mixed["tag_scheme"], "calver")
        self.assertIsNone(sc._parse_calver_tag("2025-01-00"))
        self.assertIsNone(sc._parse_calver_tag("202501.30"))
        self.assertEqual(sc._parse_rev_tag("R187"), 187)

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / ".gemini/agents").mkdir(parents=True)
        (root / ".github/workflows").mkdir(parents=True)
        (root / ".github/workflows/ci.yml").write_text(
            "jobs:\n  t:\n    steps:\n"
            "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # fake-v7.0.1\n"
            "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # ratchet:actions/setup-python@v5.6.0\n"
            "      - uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020 # v4 (Node 24.1.0)\n",
            encoding="utf-8",
        )
        sdir = root / ".agents/skills/dual-up"
        sdir.mkdir(parents=True)
        (sdir / "LICENSE").write_text("MIT\n", encoding="utf-8")
        (sdir / "SKILL.md").write_text(
            "---\nname: dual-up\ndescription: Dual\nlicense: MIT\nmetadata:\n"
            "  upstream: https://github.com/example/up1\n"
            "  guidelines_upstream: https://github.com/example/up2\n"
            '  version: "1.0.0"\n---\n\nBody.\n',
            encoding="utf-8",
        )

        mock_remotes = {
            "git": {
                "https://github.com/actions/checkout": {
                    "ok": True,
                    "head_sha": "3d3c42e5aac5ba805825da76410c181273ba90b1",
                    "latest_tag": "v7.0.1",
                    "latest_tag_sha": "3d3c42e5aac5ba805825da76410c181273ba90b1",
                    "tag_shas": {"v7.0.1": "3d3c42e5aac5ba805825da76410c181273ba90b1"},
                },
                "https://github.com/actions/setup-python": {
                    "ok": True,
                    "head_sha": "6d4fd22b20460000000000000000000000000000",
                    "latest_tag": "v5.7.0",
                    "latest_tag_sha": "6d4fd22b20460000000000000000000000000000",
                    "tag_shas": {
                        "v5.6.0": "a26af69be951a213d495a4c3e4e4022e16d87065",
                        "v5.7.0": "6d4fd22b20460000000000000000000000000000",
                    },
                },
                "https://github.com/actions/setup-node": {
                    "ok": True,
                    "head_sha": "949feb2413d60000000000000000000000000000",
                    "latest_tag": "v4.5.0",
                    "latest_tag_sha": "949feb2413d60000000000000000000000000000",
                    "tag_shas": {
                        "v4": "49933ea5288caeca8642d1e84afbd3f7d6820020",
                        "v4.5.0": "949feb2413d60000000000000000000000000000",
                    },
                },
                "https://github.com/example/up1": {
                    "ok": True,
                    "head_sha": "1" * 40,
                    "latest_tag": "v1.0.0",
                    "latest_tag_sha": "1" * 40,
                },
                "https://github.com/example/up2": {
                    "ok": True,
                    "head_sha": "2" * 40,
                    "latest_tag": None,
                },
            }
        }
        ci_res = sc.audit_mcp_and_ci(root, online=True, include_mcp=False, include_ci=True, mock_remotes=mock_remotes)
        by_act = {a["action"]: a for a in ci_res["ci_actions"]}
        self.assertEqual(by_act["actions/checkout"]["status"], "action_tag_unverified")
        self.assertEqual(by_act["actions/setup-python"]["status"], "update_available")
        self.assertEqual(by_act["actions/setup-node"]["status"], "update_available")

        sk_res = sc.audit_skills(root, online=True, mock_remotes=mock_remotes)
        self.assertEqual(sk_res["skills"][0]["status"], "remote_head_only")
        self.assertEqual([f["status"] for f in sk_res["findings"]], ["remote_head_only"])
