import json
from pathlib import Path
from unittest import TestCase

from scripts.mcp_reliability import audit_registry
from scripts.tool_references import audit_mcp_launches


ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {
    "playwright": ("web-playwright", "@playwright/mcp", "0.0.88"),
    "godot": ("godot-mcp", "@coding-solo/godot-mcp", "0.1.1"),
    "unity": ("unity-mcp", "mcpforunityserver", "10.3.0"),
    "unreal": ("unreal-mcp", "unreal-engine-mcp-server", "0.6.0"),
    "meshy": ("meshy-mcp", "@meshy-ai/meshy-mcp-server", "0.7.0"),
    "rust_blender": ("blender-studio", "@el4cteo/rust-blender-mcp", "0.6.0"),
}


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class McpPins(TestCase):
    def setUp(self):
        self.registry = {row["id"]: row for row in read_json("studio/mcp_registry.json")["servers"]}
        self.settings = read_json(".gemini/settings.json")["mcpServers"]

    def test_reviewed_packages(self):
        for name, (plugin, package, version) in PACKAGES.items():
            with self.subTest(server=name):
                record = self.registry[name]
                self.assertEqual((record["package"], record["pinned_version"]), (package, version))
                if name == "unity":
                    url = f"https://pypi.org/project/{package}/{version}/"
                else:
                    url = f"https://www.npmjs.com/package/{package}/v/{version}"
                self.assertEqual(record["release_url"], url)
                path = f".agents/plugins/{plugin}/mcp_config.json"
                config = read_json(path)["mcpServers"][name]
                if name == "rust_blender":
                    self.assertEqual(config["command"], "rust-blender-mcp")
                    self.assertEqual(config["args"], ["--exec", "guarded"])
                elif name == "unity":
                    self.assertEqual(config["command"], "uvx")
                    self.assertEqual(config["args"], ["--from", f"{package}=={version}", "mcp-for-unity", "--transport", "stdio"])
                    self.assertEqual(config["env"]["DISABLE_TELEMETRY"], "true")
                else:
                    args = ["/c", "npx", "-y", f"{package}@{version}"]
                    if name == "playwright":
                        args.append("--headless")
                    self.assertEqual(config["command"], "cmd")
                    self.assertEqual(config["args"], args)

    def test_meshy_key_is_inherited(self):
        config = read_json(".agents/plugins/meshy-mcp/mcp_config.json")["mcpServers"]["meshy"]
        self.assertNotIn("MESHY_API_KEY", tuple(config.get("env", {})))
        self.assertTrue(read_json(".agents/plugins/meshy-mcp/plugin.json")["disabled"])

    def test_settings_and_plugins(self):
        self.assertEqual(set(self.settings), {"rust_blender", "playwright"})
        launches, findings = audit_mcp_launches(ROOT)
        self.assertEqual(findings, [])
        for server in launches:
            name = server["server"]
            for launch in server["launches"]:
                with self.subTest(server=name, source=launch["config_source"]):
                    self.assertFalse(launch["floating"])
                    active = launch["config_source"] == ".gemini/settings.json" or name == "playwright"
                    self.assertIs(launch["opt_in_disabled"], not active)
        for name, record in self.registry.items():
            with self.subTest(server=name):
                self.assertIsNone(record["last_verified_scorecard"])
                if name in ("meshy", "hi3d"):
                    self.assertEqual(record["status"], "HOLD_M0_OWNER_APPROVAL")
                    self.assertIs(record["production_enabled"], False)
                elif name == "gamefactory_3a":
                    self.assertEqual(record["status"], "HOLD_PRE_REDESIGN")
                    self.assertIs(record["production_enabled"], False)
                else:
                    self.assertEqual(record["status"], "ACTIVE" if name in self.settings else "OPT_IN")
        self.assertIs(self.registry["forma"]["production_enabled"], False)

    def test_release_window_survives_promotion(self):
        registry = read_json("studio/mcp_registry.json")
        server = next(row for row in registry["servers"] if row["id"] == "godot")
        server.update(target_version="4.0.0", target_published_at="2026-08-10T12:00:00Z",
                      cooldown_until="2026-08-17T12:00:00Z")
        for pin in ("3.0.0", "4.0.0"):
            server["pinned_version"] = pin
            for day, active in (("2026-08-09", False), ("2026-08-11", True), ("2026-08-18", False)):
                with self.subTest(pin=pin, day=day):
                    audit = audit_registry(registry, today=day)
                    self.assertTrue(audit["valid"], audit["errors"])
                    self.assertIs("cooldown_active:godot" in audit["warnings"], active)

    def test_release_references(self):
        for name, tool, directory, commit in (
            ("rust_blender", "rust-blender-mcp", "3d-pipeline", "5eea21104a68ec7e6d10d7f17fa48698a03ed24a"),
            ("playwright", "playwright-mcp", "gamedev-ecosystem", "8725bb0ab6791d126c60561ba9c78b2782fe7779"),
        ):
            with self.subTest(server=name):
                rows = read_json(f"tools/{directory}/manifest.json")["repositories"]
                entry = next(row for row in rows if row["id"] == tool)
                self.assertEqual(entry["commit"], commit)
                self.assertEqual(self.registry[name]["pinned_commit"], commit)
                _, package, version = PACKAGES[name]
                self.assertIn(f"{package}@{version}", entry["security_notes"])

    def test_usage_examples(self):
        wiki = (ROOT / "wiki/TOOLS_AND_MCP.md").read_text(encoding="utf-8")
        catalog = read_json(".agents/skills/gamedev-toolkit-router/references/toolkit_catalog.json")
        plugins = {item["id"]: item for item in catalog["workspace_plugins"]}
        for name, (plugin, package, version) in PACKAGES.items():
            with self.subTest(server=name):
                spec = package + ("==" if name == "unity" else "@") + version
                self.assertTrue(spec in wiki, f"Missing {spec} in the MCP reference")
                entry = plugins[plugin]
                self.assertIn(spec, entry["when_to_use"] + entry["why_useful"])
                self.assertIs(entry["enabled_by_default"], name == "playwright")
