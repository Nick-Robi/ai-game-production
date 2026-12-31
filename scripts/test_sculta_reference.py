import json
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import engine_smoke_runner as smoke
from scripts import visual_pipeline as visual
from scripts.tool_references import audit_mcp_launches


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ".agents/plugins/forma-mcp"
PACKAGE = "sculta-3d@0.4.7"
ARGS = ["/c", "npx", "-y", "-p", PACKAGE, "sculta-mcp", "--root", "."]


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class ScultaReference(TestCase):
    def test_scoped_launch(self):
        plugin = read_json(f"{PLUGIN}/plugin.json")
        self.assertEqual(plugin["name"], "forma-mcp")
        self.assertIs(plugin["disabled"], True)
        config = read_json(f"{PLUGIN}/mcp_config.json")["mcpServers"]
        self.assertEqual(list(config), ["forma"])
        self.assertEqual(config["forma"]["command"], "cmd")
        self.assertEqual(config["forma"]["args"], ARGS)
        self.assertEqual(config["forma"]["env"], {"SCULTA_MCP_ROOT": ".", "SCULTA_MCP_LOG": ""})
        servers, findings = audit_mcp_launches(ROOT)
        self.assertEqual(findings, [])
        bridge, = [row for row in servers if row["server"] == "forma" or row["package"] == "sculta-3d"]
        launch, = bridge["launches"]
        self.assertEqual(launch["config_source"], f"{PLUGIN}/mcp_config.json")
        self.assertEqual(launch["source"], "npm")
        self.assertIs(launch["floating"], False)

    def test_registry(self):
        rows = read_json("studio/mcp_registry.json")["servers"]
        server, = [row for row in rows if row["id"] == "forma"]
        self.assertEqual(server["upstream"], "https://github.com/wrong-nebula/sculta")
        self.assertEqual(f"{server['package']}@{server['pinned_version']}", PACKAGE)
        self.assertEqual(server["release_url"], "https://www.npmjs.com/package/sculta-3d/v/0.4.7")
        self.assertEqual(server["spdx_license"], "GPL-3.0-or-later")
        self.assertEqual(server["status"], "OPT_IN")
        self.assertIs(server["production_enabled"], False)
        self.assertIs(server["loopback_only"], True)
        self.assertEqual(server["transport"], "stdio")
        self.assertIsNone(server["endpoint"])
        self.assertIsNone(server["last_verified_scorecard"])
        expected = {"eval": ["code"], "inspect": [], "tx": ["action"], "export": []}
        self.assertCountEqual(server["required_tools"], expected.keys())
        self.assertEqual(server["expected_params"], expected)
        self.assertEqual(server["optional_params"], {
            "eval": ["strict", "out", "part", "scene", "size", "view"],
            "inspect": ["topic", "part", "lint"],
            "tx": ["tag"],
            "export": ["path", "paths", "part", "scene", "size", "view"],
        })

    def test_authoring_references(self):
        catalog = read_json(".agents/skills/gamedev-toolkit-router/references/toolkit_catalog.json")
        entry, = [row for row in catalog["workspace_plugins"] if row["id"] == "forma-mcp"]
        self.assertEqual(entry["mcp_servers"], ["forma"])
        self.assertEqual(entry["relative_path"], PLUGIN)
        self.assertIs(entry["enabled_by_default"], False)
        self.assertIs(entry["never_ship_in_game"], True)
        wiki = (ROOT / "wiki/TOOLS_AND_MCP.md").read_text(encoding="utf-8")
        row, = [line for line in wiki.splitlines() if line.startswith(f"| `{PLUGIN}` |")]
        for text in (row, entry["why_useful"]):
            self.assertIn("cmd " + " ".join(ARGS), text)
            self.assertIn("GPL-3.0-or-later", text)

    def test_doctor_checks_server_presence_without_starting_stdio(self):
        for name in ("sculta", "forma"):
            with self.subTest(name=name):
                tools = {name: name, f"{name}-mcp": f"{name}-mcp"}
                result = CompletedProcess([name, "--version"], 0, "0.4.7", "")
                with (
                    patch.object(smoke.shutil, "which", tools.get),
                    patch.object(smoke.subprocess, "run", return_value=result) as run,
                ):
                    report = smoke.probe_doctor()
                self.assertCountEqual(report["available_tools"], tools)
                self.assertEqual(report["tools"][name]["version"], "0.4.7")
                self.assertIsNone(report["tools"][f"{name}-mcp"]["version"])
                self.assertEqual([call.args[0] for call in run.call_args_list], [[name, "--version"]])

    def test_provenance_aliases(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            asset = root / "block.obj"
            asset.write_text("v 0 0 0\n", encoding="utf-8")
            for name in ("sculta", "forma"):
                with self.subTest(name=name):
                    check = visual.check_visual_model(name)
                    self.assertTrue(check.allowed)
                    self.assertEqual((check.runtime, check.min_vram_gb), ("local_cpu", 0))
                    self.assertFalse(visual.check_visual_model(name, weight_file="weights.pkl").allowed)
                    record = visual.record_visual_provenance(
                        root, asset_id=name, asset_path=asset, generator_model=name,
                    )
                    self.assertEqual(record["generator_model"], name)
                    self.assertEqual(record["model_license"], "GPL-tool-unrestricted-output")
            self.assertEqual(visual.verify_visual_provenance(root), [])
            for options, reason in (({"require_c2pa": True}, "C2PA"), ({"studio_mode": "human_only"}, "human_only")):
                errors = visual.verify_visual_provenance(root, **options)
                self.assertEqual(len(errors), 2)
                self.assertTrue(all(reason in error for error in errors))
