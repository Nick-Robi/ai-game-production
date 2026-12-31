from __future__ import annotations

import ast
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import engine_qa_pipeline as eqp, research_tracker as rt, studio_curator as sc, ue_version_guards as uvg

REQUIRED_RESEARCH_IDS = {
    "kiln", "3agamefactory-gamebench", "lumine-2", "manybody", "nostos",
    "action-history-overrides-vision", "atlasfield", "quadloom-retopobench",
    "unigamebench", "unreal-engine-5-9", "rsigames-play", "gamefactory-3a-v0-1-0",
    "any-hair-v1-4-3", "natupy", "symplect3d-v0-4-0", "gait-motion-lab",
    "ict-facekit-light", "carter-2024-sloped-gait", "van-criekinge-2023-lifespan-gait",
    "google-gnm-v4", "regularized-kelvinlets-us10586401b2", "hunyuan3d-2-1-paint-ckpt",
    "hy3d-3-6-cloud-option-b", "playwright-mcp-0-0-88", "nvdiffrast-nvdiffrec-nc-blocker",
    "toyxyz-anime-character-ai-guide", "character-rigging-sculpt-qa-synthesis",
    "jackmudr-opencv-blender-loop", "windows-computer-use-mcp-sshh12",
    "cursortouch-windows-mcp", "microsoft-omniparser-v2", "aidispatchlab-fem-rom-pattern",
    "econ-mpi-nc", "gaussian-haircut-nc", "deca-flame-nc", "unirig-ckpt-gate",
    "skintokens-ckpt-gate", "hamer-mano-nc", "wham-smpl-nc", "keemap-retarget-audit",
    "contact-zone-root-velocity-gait-pole-math", "effekseer-offline-baker",
    "effekseer-for-unity-urp17", "mesh2motion-cc0-creatures",
    "ahujasid-mcp-for-blender-gpl", "trellis-v1-nvdiffrast-blocker",
    "godot-4-8-limboai-terrain3d-stack", "ut-codex-living-motion-and-ui-craft",
    "baitouwuya-blender-gpu-xpbd", "nedo-rom-two-way-coupling",
    "serge-pleated-skirt-stiffness-ref", "opensim-gait2392",
    "holzbaur-2005-upper-extremity", "mobl-arms-upexdyn-nc-blocker",
    "sharealike-anatomy-quarantine", "manifold3d", "solidcraft-cad-mcp",
    "material-maker-pbr", "materialx-aswf", "noisemaker-shaders",
    "human-muscle-rig", "deckard-ffmpeg", "fframes", "angelo-blender-fork",
    "vhs-productions", "yskim-living-eye-blink-mechanics",
    "wavespeed-3angle-pose-sheets", "lidamidorin-6view-knee-correctives",
    "cubic-bezier-thin-crescent-hair", "dual-normal-optical-leveling-cleanroom-rea",
}


def _make_uproject(root: Path, *, assoc: str, plugins: list[str], de_ini: str) -> Path:
    (root / "Config").mkdir(parents=True, exist_ok=True)
    (root / "Content").mkdir(parents=True, exist_ok=True)
    (root / "Source/Demo").mkdir(parents=True, exist_ok=True)
    uproj = {
        "FileVersion": 3,
        "EngineAssociation": assoc,
        "Modules": [{"Name": "Demo", "Type": "Runtime", "LoadingPhase": "Default"}],
        "Plugins": [{"Name": p, "Enabled": True} for p in plugins],
    }
    (root / "Demo.uproject").write_text(json.dumps(uproj, indent=2), encoding="utf-8")
    (root / "Config/DefaultEngine.ini").write_text(de_ini, encoding="utf-8")
    (root / "Config/DefaultGame.ini").write_text("[/Script/EngineSettings.GeneralProjectSettings]\nProjectName=Demo\n", encoding="utf-8")
    (root / "Config/DefaultInput.ini").write_text("[/Script/Engine.InputSettings]\nDefaultPlayerInputClass=/Script/EnhancedInput.EnhancedPlayerInput\n", encoding="utf-8")
    (root / "Source/Demo/Demo.Build.cs").write_text(
        'PublicDependencyModuleNames.AddRange(new string[] { "Core", "EnhancedInput" });',
        encoding="utf-8",
    )
    return root


class Ue59AndResearchIntelligenceTests(unittest.TestCase):
    def test_detect_unreal_version_and_select_profile(self) -> None:
        v58 = uvg.detect_unreal_version("5.8")
        self.assertEqual(v58["status"], "SUPPORTED")
        p58 = uvg.select_unreal_profile("5.8")
        self.assertFalse(p58["acp_external_agents"])

        v59 = uvg.detect_unreal_version("5.9")
        self.assertEqual(v59["status"], "SUPPORTED")
        p59 = uvg.select_unreal_profile("5.9.1")
        self.assertEqual(p59["status"], "SUPPORTED")
        self.assertEqual(p59["profile_id"], "ue59_acp_mcp")
        self.assertTrue(p59["acp_external_agents"])
        self.assertTrue(p59["unreal_insights_mcp"])
        self.assertTrue(p59["world_partition_mcp"])
        self.assertTrue(p59["mcp_resources"])

    def test_unsupported_ue_version_holds(self) -> None:
        for bad in ("5.4", "5.7", "", "{12345678-ABCD-EF01-2345-6789ABCDEF01}", "6.0"):
            res = uvg.detect_unreal_version(bad)
            self.assertEqual(res["status"], "HOLD", f"expected HOLD for {bad!r}")
            self.assertTrue(res["reason"])

    def test_verify_unreal_project_ue59_valid_remote_acp_blocked_and_version_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            p59 = _make_uproject(
                base / "p59",
                assoc="5.9",
                plugins=["ModelContextProtocol", "EditorToolset", "AgentClientProtocol", "UnrealInsightsMCP", "EnhancedInput"],
                de_ini="[ModelContextProtocol]\nDefaultBindAddress=127.0.0.1\n[AgentClientProtocol]\nbAllowRemoteExternalAgents=False\n",
            )
            res = eqp.verify_unreal_project(p59)
            self.assertTrue(res["valid"], res)
            self.assertEqual(res["summary"]["ue_version_status"], "SUPPORTED")
            self.assertEqual(res["summary"]["ue_profile_id"], "ue59_acp_mcp")
            self.assertTrue(res["summary"]["acp_supported"])

            p59_bad = _make_uproject(
                base / "p59_bad",
                assoc="5.9",
                plugins=["ModelContextProtocol", "EditorToolset", "AgentClientProtocol", "EnhancedInput"],
                de_ini="[ModelContextProtocol]\nDefaultBindAddress=127.0.0.1\n[AgentClientProtocol]\nbAllowRemoteExternalAgents=True\n",
            )
            res_bad = eqp.verify_unreal_project(p59_bad)
            self.assertFalse(res_bad["valid"])
            self.assertTrue(any("bAllowRemoteExternalAgents" in e for e in res_bad["errors"]))

            p58_acp = _make_uproject(
                base / "p58_acp",
                assoc="5.8",
                plugins=["ModelContextProtocol", "EditorToolset", "AgentClientProtocol", "EnhancedInput"],
                de_ini="[ModelContextProtocol]\nDefaultBindAddress=127.0.0.1\n",
            )
            res_58 = eqp.verify_unreal_project(p58_acp)
            self.assertFalse(res_58["valid"])
            self.assertTrue(any("UE 5.9+" in e for e in res_58["errors"]))

            p54 = _make_uproject(
                base / "p54",
                assoc="5.4",
                plugins=["EnhancedInput"],
                de_ini="[/Script/EngineSettings.GameMapsSettings]\nGameDefaultMap=/Game/Main\n",
            )
            res_54 = eqp.verify_unreal_project(p54)
            self.assertEqual(res_54["summary"]["ue_version_status"], "HOLD")
            self.assertTrue(any("HOLD" in w for w in res_54["warnings"]))

            p59_lan = _make_uproject(
                base / "p59_lan",
                assoc="5.9",
                plugins=["ModelContextProtocol", "EditorToolset", "AgentClientProtocol", "EnhancedInput"],
                de_ini="[ModelContextProtocol]\nDefaultBindAddress=192.168.1.50\n[AgentClientProtocol]\nbAllowRemoteExternalAgents=1\n",
            )
            res_lan = eqp.verify_unreal_project(p59_lan)
            self.assertFalse(res_lan["valid"])
            self.assertTrue(any("192.168.1.50" in e for e in res_lan["errors"]))
            self.assertTrue(any("bAllowRemoteExternalAgents" in e for e in res_lan["errors"]))

            p_empty_mcp = _make_uproject(
                base / "p_empty_mcp",
                assoc="",
                plugins=["ModelContextProtocol", "EditorToolset", "EnhancedInput"],
                de_ini="[ModelContextProtocol]\nDefaultBindAddress=127.0.0.1\n",
            )
            res_empty = eqp.verify_unreal_project(p_empty_mcp)
            self.assertFalse(res_empty["valid"])
            self.assertEqual(res_empty["summary"]["ue_version_status"], "HOLD")
            self.assertTrue(any("HOLD" in e for e in res_empty["errors"]))

            p54_mcp = _make_uproject(
                base / "p54_mcp",
                assoc="5.4",
                plugins=["ModelContextProtocol", "EditorToolset", "EnhancedInput"],
                de_ini="[ModelContextProtocol]\nDefaultBindAddress=127.0.0.1\n",
            )
            res_54_mcp = eqp.verify_unreal_project(p54_mcp)
            self.assertFalse(res_54_mcp["valid"])
            self.assertEqual(res_54_mcp["summary"]["ue_version_status"], "HOLD")
            self.assertTrue(any("HOLD" in e for e in res_54_mcp["errors"]))

    def test_research_ledger_valid_complete_and_blocks_nc_adoption(self) -> None:
        audit = rt.audit_research_ledger(ROOT)
        self.assertTrue(audit["valid"], audit["errors"])
        ledger = rt.load_ledger(ROOT)
        ids = {e["id"] for e in ledger["entries"]}
        urls = [e["primary_url"] for e in ledger["entries"]]
        self.assertGreaterEqual(len(ledger["entries"]), 70)
        self.assertEqual(len(ids), len(ledger["entries"]))
        self.assertEqual(len(set(urls)), len(urls))
        self.assertTrue(REQUIRED_RESEARCH_IDS.issubset(ids), REQUIRED_RESEARCH_IDS - ids)

        for adopted_id in ("toyxyz-anime-character-ai-guide", "windows-computer-use-mcp-sshh12", "material-maker-pbr"):
            chk = rt.check_adoption(ROOT, adopted_id)
            self.assertEqual(chk["adoption_status"], "ADOPTED", adopted_id)
            self.assertTrue(chk["allowed_for_production"], adopted_id)

        for blocked_id in (
            "nvdiffrast-nvdiffrec-nc-blocker",
            "trellis-v1-nvdiffrast-blocker",
            "cursortouch-windows-mcp",
            "microsoft-omniparser-v2",
            "mobl-arms-upexdyn-nc-blocker",
        ):
            chk = rt.check_adoption(ROOT, blocked_id)
            self.assertEqual(chk["adoption_status"], "REJECTED", blocked_id)
            self.assertFalse(chk["allowed_for_production"], blocked_id)

        gf = rt.check_adoption(ROOT, "gamefactory-3a-v0-1-0")
        self.assertFalse(gf["allowed_for_production"])
        self.assertEqual(gf["adoption_status"], "HOLD_PRE_REDESIGN")

        rsi = rt.check_adoption(ROOT, "rsigames-play")
        self.assertEqual(rsi["adoption_status"], "EVALUATE_LOCALLY")
        self.assertFalse(rsi["allowed_for_production"])
        ue59 = rt.check_adoption(ROOT, "unreal-engine-5-9")
        self.assertTrue(ue59["allowed_for_production"])

        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td)
            (fake_root / "studio").mkdir(parents=True)
            mutated = json.loads((ROOT / "studio/research_ledger.json").read_text(encoding="utf-8"))
            for item in mutated["entries"]:
                if item["id"] == "kiln":
                    item["adoption_status"] = "ADOPTED"
            (fake_root / "studio/research_ledger.json").write_text(json.dumps(mutated, indent=2), encoding="utf-8")

            bad_audit = rt.audit_research_ledger(fake_root)
            self.assertFalse(bad_audit["valid"])
            self.assertTrue(any("kiln" in err for err in bad_audit["errors"]))

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = rt.main(["audit", "--project-root", str(fake_root), "--format", "json"])
            self.assertEqual(rc, 1)

            curator_rep = sc.run_curator_audit(fake_root, scope="all", online=False)
            p0_research = [f for f in curator_rep["findings"] if f["surface"] == "research" and f["severity"] == "P0"]
            self.assertGreaterEqual(len(p0_research), 1)

            bad_bool_and_nc = json.loads((ROOT / "studio/research_ledger.json").read_text(encoding="utf-8"))
            bad_bool_and_nc["entries"].append({
                "id": "fake-nc-pickle",
                "title": "Fake DINOv3 BRIA Pickle Model",
                "published_date": "2026-12-10",
                "category": "3d_generation",
                "primary_url": "https://example.org/model",
                "spdx_or_terms": "Apache-2.0 with BRIA RMBG and model.pkl weights",
                "license_boundary": "permissive",
                "commercial_weights_available": "false",
                "safe_weight_format_verified": "false",
                "adoption_status": "ADOPTED",
            })
            (fake_root / "studio/research_ledger.json").write_text(json.dumps(bad_bool_and_nc, indent=2), encoding="utf-8")
            bad2 = rt.audit_research_ledger(fake_root)
            self.assertFalse(bad2["valid"])
            self.assertTrue(any("fake-nc-pickle" in e for e in bad2["errors"]))
            self.assertFalse(rt.check_adoption(fake_root, "fake-nc-pickle")["allowed_for_production"])

    def test_ue_acp_plugin_token_matching_quoted_loopback_and_top_level_import(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            p58_mac = _make_uproject(
                base / "p58_mac",
                assoc="5.8",
                plugins=["ModelContextProtocol", "EditorToolset", "MacPlatform", "MacPlatformEditor", "EnhancedInput"],
                de_ini='[ModelContextProtocol]\nDefaultBindAddress="127.0.0.1"\n',
            )
            res_mac = eqp.verify_unreal_project(p58_mac)
            self.assertTrue(res_mac["valid"], res_mac)

            for quoted_loopback in ('"127.0.0.1"', "'localhost'", '"[::1]"'):
                p_ok = _make_uproject(
                    base / f"ok_{abs(hash(quoted_loopback))}",
                    assoc="5.9",
                    plugins=["ModelContextProtocol", "EditorToolset", "AgentClientProtocol", "EnhancedInput"],
                    de_ini=f"[ModelContextProtocol]\nDefaultBindAddress={quoted_loopback}\n",
                )
                r_ok = eqp.verify_unreal_project(p_ok)
                self.assertTrue(r_ok["valid"], f"failed for {quoted_loopback}: {r_ok}")

            for quoted_lan in ('"0.0.0.0"', "'192.168.1.50'"):
                p_bad = _make_uproject(
                    base / f"bad_{abs(hash(quoted_lan))}",
                    assoc="5.9",
                    plugins=["ModelContextProtocol", "EditorToolset", "EnhancedInput"],
                    de_ini=f"[ModelContextProtocol]\nDefaultBindAddress={quoted_lan}\n",
                )
                r_bad = eqp.verify_unreal_project(p_bad)
                self.assertFalse(r_bad["valid"], f"should fail for {quoted_lan}")
                self.assertTrue(any("DefaultBindAddress" in e for e in r_bad["errors"]))

            for real_acp in ("ACPBridge", "UnrealACP", "ACP"):
                p58_real_acp = _make_uproject(
                    base / f"p58_{real_acp}",
                    assoc="5.8",
                    plugins=["ModelContextProtocol", "EditorToolset", real_acp, "EnhancedInput"],
                    de_ini="[ModelContextProtocol]\nDefaultBindAddress=127.0.0.1\n",
                )
                r_acp = eqp.verify_unreal_project(p58_real_acp)
                self.assertFalse(r_acp["valid"], f"should block {real_acp} on 5.8")
                self.assertTrue(any("UE 5.9+" in e for e in r_acp["errors"]))

        tree = ast.parse((ROOT / "scripts/ue58_guards.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "audit_unreal_ue58_extensions":
                local_imports = [n for n in ast.walk(node) if isinstance(n, (ast.Import, ast.ImportFrom))]
                self.assertEqual(local_imports, [])

    def test_research_tracker_cli_list_and_check_adoption(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = rt.main(["list", "--project-root", str(ROOT), "--format", "markdown"])
        self.assertEqual(rc, 0)
        self.assertIn("`kiln`", buf.getvalue())
        self.assertIn("`unreal-engine-5-9`", buf.getvalue())

        jbuf = io.StringIO()
        with redirect_stdout(jbuf):
            rc_j = rt.main(["list", "--project-root", str(ROOT), "--format", "json"])
        self.assertEqual(rc_j, 0)
        self.assertIn("—", jbuf.getvalue())
        self.assertNotIn("\\u2014", jbuf.getvalue())

    def test_research_tracker_blocks_nc_or_unsafe_weights_for_evaluate_locally_roles_and_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td)
            (fake_root / "studio").mkdir(parents=True)
            (fake_root / ".gemini/agents").mkdir(parents=True)
            (fake_root / ".gemini/agents/qa_lead.md").write_text("# QA Lead\n", encoding="utf-8")
            base_doc = {
                "schema_version": "1.0.0",
                "research_window": {"start_date": "2026-12-01", "end_date": "2026-12-30", "last_audited_utc": "2026-12-30T00:00:00Z"},
                "entries": [
                    {
                        "id": "bad-eval-nc", "title": "Blocked NC Eval", "published_date": "2026-12-20",
                        "expires_at": "2026-12-10", "category": "3d_generation", "primary_url": "https://example.invalid/nc",
                        "spdx_or_terms": "MIT", "license_boundary": "nc_blocked",
                        "commercial_weights_available": False, "safe_weight_format_verified": False,
                        "adoption_status": "EVALUATE_LOCALLY",
                        "owning_roles": ["nonexistent_role"], "review_roles": ["qa_lead"],
                    },
                    {
                        "id": "bad-eval-pickle", "title": "Unverified Pickle Weights", "published_date": "2026-12-20",
                        "expires_at": "2027-01-20", "category": "3d_generation", "primary_url": "https://example.invalid/pkl",
                        "spdx_or_terms": "MIT", "license_boundary": "permissive_mit",
                        "commercial_weights_available": True, "safe_weight_format_verified": False,
                        "adoption_status": "EVALUATE_LOCALLY",
                        "owning_roles": ["qa_lead"], "review_roles": ["qa_lead"],
                    },
                ],
            }
            (fake_root / "studio/research_ledger.json").write_text(json.dumps(base_doc, indent=2), encoding="utf-8")
            rep = rt.audit_research_ledger(fake_root)
            self.assertFalse(rep["valid"])
            joined = "\n".join(rep["errors"])
            self.assertIn("bad-eval-nc: cannot mark EVALUATE_LOCALLY", joined)
            self.assertIn("expires_at 2026-12-10 must be >= published_date 2026-12-20", joined)
            self.assertIn("unknown role 'nonexistent_role'", joined)
            self.assertIn("bad-eval-pickle: EVALUATE_LOCALLY on model weights requires safe_weight_format_verified=true", joined)


if __name__ == "__main__":
    unittest.main()
