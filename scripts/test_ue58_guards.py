from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import engine_qa_pipeline as eqp
from scripts import model_efficiency as me
from scripts import studio_orchestrator as so
from scripts import visual_pipeline as vp


class Ue58GuardsTests(unittest.TestCase):
    def test_frontier_coding_defaults_to_medium_with_high_escalation(self) -> None:
        cat = me.load_catalog(REPO_ROOT)
        res = me.resolve_role_model("game_programmer", cat)
        self.assertEqual(res["capability_tier"], "frontier_coding")
        self.assertEqual(res["advisory_gemini_model"], "gemini-4-neon")
        self.assertEqual(res["thinking_level"], "medium")
        self.assertEqual(res["escalation_thinking_level"], "high")

    def test_free_tripo_only_policy(self) -> None:
        tripo_free = vp.check_visual_model("tripo-free")
        self.assertTrue(tripo_free.allowed)
        self.assertEqual(tripo_free.runtime, "free_web_prototype")
        self.assertFalse(vp.check_visual_model("Tripo 3.0").allowed)
        self.assertFalse(vp.check_visual_model("tripo-paid").allowed)

    def test_orchestrator_ue58_guards_locked_assets_and_rollback(self) -> None:
        brief = so.build_delegation_brief(
            REPO_ROOT,
            "game_programmer",
            "Wire Enhanced Input dodge and lock-on target",
            engine="unreal",
            locked_assets=["BP_ThirdPersonCharacter", "PlayerStart"],
        )
        p1 = brief["part_1_role_and_load"]
        p3 = brief["part_3_write_scope_and_negative_boundaries"]
        p6 = brief["part_6_effort_budget_and_stop_rule"]
        self.assertEqual(p1["thinking_level"], "medium")
        self.assertEqual(p1["escalation_thinking_level"], "high")
        self.assertEqual(p3["locked_assets"], ["BP_ThirdPersonCharacter", "PlayerStart"])
        neg_joined = "\n".join(p3["negative_boundaries"])
        self.assertIn("NO SILENT WORKAROUNDS", neg_joined)
        self.assertIn("BUG-FIX ROOT-CAUSE FIRST", neg_joined)
        self.assertIn("LOCKED ASSETS", neg_joined)
        self.assertIn("UE 5.8 LIVE-MCP GUARD", neg_joined)
        self.assertIn("TWO-STRIKE ROLLBACK + RECOVERY", p6["stop_and_escalate_rule"])
        self.assertEqual(p6["wall_clock_timebox_min"], 20)
        refs = brief["toolkit_on_demand"]["engine_references"]
        self.assertTrue(any(r["name"] == "ue58-live-workflow" for r in refs))
        plugins_by_id = {p["id"]: p for p in brief["toolkit_on_demand"]["workspace_plugins"]}
        self.assertIn("unreal_official", plugins_by_id["unreal-mcp"]["mcp_servers"])
        md = so.format_brief_markdown(brief)
        self.assertIn("ue58-live-workflow.md", md)
        self.assertIn("TWO-STRIKE ROLLBACK + RECOVERY", md)

    def test_verify_unreal_project_ue58_mcp_loopback_and_puget_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ue_dir = Path(tmp) / "unreal_game"
            (ue_dir / "Config").mkdir(parents=True)
            (ue_dir / "Content").mkdir()
            (ue_dir / "Source/CoreGame").mkdir(parents=True)
            (ue_dir / "Config/DefaultGame.ini").write_text("ProjectVersion=1.0.0\n", encoding="utf-8")
            (ue_dir / "Config/DefaultInput.ini").write_text("[/Script/Engine.InputSettings]\n", encoding="utf-8")
            (ue_dir / "Config/DefaultEngine.ini").write_text("[/Script/Engine.Engine]\n", encoding="utf-8")
            (ue_dir / "Source/CoreGame/CoreGame.Build.cs").write_text(
                'PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine" });\n',
                encoding="utf-8",
            )
            (ue_dir / "CoreGame.uproject").write_text(
                json.dumps(
                    {
                        "FileVersion": 3,
                        "EngineAssociation": "5.8",
                        "Modules": [{"Name": "CoreGame", "Type": "Runtime"}],
                        "Plugins": [
                            {"Name": "EnhancedInput", "Enabled": True},
                            {"Name": "ModelContextProtocol", "Enabled": True},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            r_no_toolsets = eqp.verify_unreal_project(ue_dir)
            self.assertFalse(r_no_toolsets["valid"])
            self.assertIn("zero toolset plugins", "\n".join(r_no_toolsets["errors"]))
            self.assertIn("EnhancedInput", "\n".join(r_no_toolsets["warnings"]))

            (ue_dir / "CoreGame.uproject").write_text(
                json.dumps(
                    {
                        "FileVersion": 3,
                        "EngineAssociation": "5.8",
                        "Modules": [{"Name": "CoreGame", "Type": "Runtime"}],
                        "Plugins": [
                            {"Name": "EnhancedInput", "Enabled": True},
                            {"Name": "ModelContextProtocol", "Enabled": True},
                            {"Name": "AllToolsets", "Enabled": True},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (ue_dir / "Config/DefaultEngine.ini").write_text(
                "[HTTPServer.Listeners]\nDefaultBindAddress=0.0.0.0\n",
                encoding="utf-8",
            )
            (ue_dir / ".mcp.json").write_text(
                json.dumps({"mcpServers": {"unreal-mcp": {"url": "http://192.168.1.25:8000/mcp"}}}),
                encoding="utf-8",
            )
            r_net_bad = eqp.verify_unreal_project(ue_dir)
            self.assertFalse(r_net_bad["valid"])
            self.assertIn("DefaultBindAddress=0.0.0.0", "\n".join(r_net_bad["errors"]))
            self.assertIn("must target loopback", "\n".join(r_net_bad["errors"]))
            self.assertIn("AllToolsets enabled without EditorToolset", "\n".join(r_net_bad["warnings"]))

            (ue_dir / "Source/CoreGame/CoreGame.Build.cs").write_text(
                'PublicDependencyModuleNames.AddRange(new string[] { "Core", "EnhancedInput" });\n',
                encoding="utf-8",
            )
            (ue_dir / "CoreGame.uproject").write_text(
                json.dumps(
                    {
                        "FileVersion": 3,
                        "EngineAssociation": "5.8",
                        "Modules": [{"Name": "CoreGame", "Type": "Runtime"}],
                        "Plugins": [
                            {"Name": "EnhancedInput", "Enabled": True},
                            {"Name": "ModelContextProtocol", "Enabled": True},
                            {"Name": "EditorToolset", "Enabled": True},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (ue_dir / "Config/DefaultEngine.ini").write_text("[/Script/Engine.Engine]\n", encoding="utf-8")
            (ue_dir / ".mcp.json").write_text(
                json.dumps({"mcpServers": {"unreal-mcp": {"url": "http://127.0.0.1:8000/mcp"}}}),
                encoding="utf-8",
            )
            r_ue_ok = eqp.verify_unreal_project(ue_dir)
            self.assertTrue(r_ue_ok["valid"], r_ue_ok["errors"])
            self.assertEqual(r_ue_ok["warnings"], [])
            self.assertTrue(r_ue_ok["summary"]["mcp_enabled"])
            self.assertEqual(r_ue_ok["summary"]["mcp_toolsets_enabled"], ["EditorToolset"])


if __name__ == "__main__":
    unittest.main()
