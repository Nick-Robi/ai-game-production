import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import studio_curator as sc


ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ".gemini/settings.json"
PLUGIN = ".agents/plugins/demo/mcp_config.json"
REGISTRY = "studio/mcp_registry.json"


class ToolReferences(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, path, value):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value), encoding="utf-8")
        return target

    def launch(self, path, command, *args):
        return self.write(path, {"mcpServers": {"demo": {"command": command, "args": list(args)}}})

    def audit(self, **opts):
        return sc.run_curator_audit(self.root, scope="mcp", **opts)

    def test_live_launches(self):
        audit = sc.audit_mcp_and_ci(ROOT, include_ci=False)
        self.assertFalse([f for f in audit["findings"] if f["severity"] == "P0"])
        servers = {s["server"]: s for s in audit["mcp_servers"]}
        registry = {r["id"]: r for r in json.loads((ROOT / REGISTRY).read_text(encoding="utf-8"))["servers"]}
        for name in ("playwright", "godot", "unreal", "meshy", "unity"):
            with self.subTest(server=name):
                server = servers[name]
                self.assertEqual(server["source"], "pypi" if name == "unity" else "npm")
                self.assertEqual(server["package"], registry[name]["package"])
                if server["floating"]:
                    self.assertIsNone(server["pinned_version"])
                    self.assertNotEqual(name, "playwright")
                else:
                    self.assertEqual(server["pinned_version"], registry[name]["pinned_version"])
        for name in ("playwright", "rust_blender"):
            sources = [launch["config_source"] for launch in servers[name]["launches"]]
            self.assertIn(SETTINGS, sources)
            self.assertEqual(len(sources), 2)
        for name in ("unity", "godot", "unreal", "meshy", "hi3d"):
            self.assertTrue(servers[name]["opt_in_disabled"])
            self.assertEqual(servers[name]["registry_status"], "HOLD_M0_OWNER_APPROVAL" if name in ("meshy", "hi3d") else "OPT_IN")
        for launch in servers["rust_blender"]["launches"]:
            self.assertEqual(launch["command"], "rust-blender-mcp")
            config = json.loads((ROOT / launch["config_source"]).read_text(encoding="utf-8"))
            self.assertEqual(config["mcpServers"]["rust_blender"]["args"], ["--exec", "guarded"])
        self.assertEqual(servers["godot_ai"]["source"], "local_submodule")

    def test_wrapped_mcp(self):
        for cmd, prefix in (
            ("cmd", ["/c", "npx"]),
            (r"C:\Windows\System32\cmd.exe", ["/D", "/S", "/C", r"C:\Node\npx.cmd"]),
        ):
            args = [*prefix, "-y", "@org/pkg@1.2.3", "--headless"]
            self.assertEqual(sc._parse_mcp_server_package(cmd, args), {
                "source": "npm", "package": "@org/pkg", "pinned_version": "1.2.3", "floating": False,
            })
            self.assertTrue(sc._parse_mcp_server_package(cmd, [*prefix, "@org/pkg@latest"])["floating"])
        self.assertEqual(sc._parse_mcp_server_package("echo", ["npx", "abc@1.0.0"])["source"], "custom")

    def test_exact_specs(self):
        for command, specs in (
            ("npx", ("demo@latest", "demo@branch-v1.2.3", "demo@1.2", "demo@^1.2.3", "demo@01.2.3", "demo@1.2.3-.")),
            ("uvx", ("demo==latest", "demo==1.*", "demo==1.0.0,!=1.0.0", "demo>=1.0.0", "demo===1.0.0")),
        ):
            for spec in specs:
                with self.subTest(spec=spec):
                    self.assertTrue(sc._parse_mcp_server_package(command, [spec])["floating"])
        for command, args in (
            ("npx", ["--package=@org/demo@1.2.3-beta.2+build.1", "cli"]),
            ("uvx", ["--from", "demo[extra]==1.0.0rc1", "demo"]),
        ):
            self.assertFalse(sc._parse_mcp_server_package(command, args)["floating"])

    def test_legacy_float_is_advisory_with_correct_source(self):
        self.launch(PLUGIN, "cmd", "/c", "npx", "-y", "demo")
        for online in (False, True):
            with patch.object(sc, "query_npm_latest", return_value={"ok": True, "latest_version": "2.0.0"}) as query:
                report = self.audit(online=online)
            self.assertEqual(query.call_count, int(online))
            self.assertEqual(report["verdict"], "PASS", report["findings"])
            self.assertEqual([(f["status"], f["target"]) for f in report["findings"]], [("floating_version", f"{PLUGIN}:demo")])

    def test_parallel_launches(self):
        self.launch(SETTINGS, "npx", "-y", "demo@1.2.3", "--headless")
        self.launch(PLUGIN, "cmd", "/c", "npx", "-y", "demo@1.2.3", "--headless")
        self.write(".agents/plugins/demo/plugin.json", {"disabled": True})
        with patch.object(sc, "query_npm_latest", return_value={"ok": True, "latest_version": "2.0.0"}) as query:
            report = self.audit(online=True)
        query.assert_called_once()
        self.assertEqual(report["summary"]["updates_available"], 1)
        mcp = report["sections"]["mcp_and_ci"]
        self.assertEqual(mcp["mcp_servers_audited"], 1)
        self.assertEqual(mcp["mcp_launches_audited"], 2)
        self.assertEqual([s["opt_in_disabled"] for s in mcp["mcp_servers"][0]["launches"]], [False, True])
        for package, flag in (
            ("demo@latest", "--headless"), ("demo@2.0.0", "--headless"),
            ("other@1.2.3", "--headless"), ("demo@1.2.3", "--headed"),
        ):
            with self.subTest(package=package, flag=flag):
                self.launch(PLUGIN, "cmd", "/c", "npx", "-y", package, flag)
                report = self.audit()
                self.assertEqual(report["verdict"], "FAIL")
                self.assertTrue(any(f["status"] == "launch_drift" and PLUGIN in f["target"] for f in report["findings"]))

    def test_custom_parallel_launches(self):
        self.launch(SETTINGS, "bridge", "--exec", "guarded")
        self.launch(PLUGIN, "bridge", "--exec", "guarded")
        self.assertEqual(self.audit()["verdict"], "PASS")
        self.launch(PLUGIN, "bridge", "--exec", "open")
        self.assertEqual(self.audit()["verdict"], "FAIL")

    def test_registry_pin(self):
        record = {"id": "demo", "package": "demo", "status": "OPT_IN", "pinned_version": "1.2.3"}
        self.write(REGISTRY, {"servers": [record]})
        self.write(".agents/plugins/demo/plugin.json", {"disabled": True})
        for command, prefix, sep in (("cmd", ["/c", "npx", "-y"], "@"), ("uvx", ["--from"], "==")):
            for name, version, expected in (
                ("demo", "1.2.3", "PASS"), ("demo", "latest", "FAIL"),
                ("demo", "1.2.2", "FAIL"), ("other", "1.2.3", "FAIL"),
            ):
                with self.subTest(command=command, name=name, version=version):
                    self.launch(PLUGIN, command, *prefix, name + sep + version, "demo")
                    self.assertEqual(self.audit()["verdict"], expected)
        self.launch(PLUGIN, "uvx", "--from", "demo==1.2.3", "demo")
        self.write(REGISTRY, {"servers": [record, record]})
        self.assertEqual(self.audit()["verdict"], "FAIL")

    def test_registry_runner(self):
        record = {"id": "demo", "package": "demo", "status": "OPT_IN", "transport": "stdio", "pinned_version": "1.2.3"}
        self.write(REGISTRY, {"servers": [record]})
        self.write(".agents/plugins/demo/plugin.json", {"disabled": True})
        for cmd, args in (
            ("other", ["demo@1.2.3"]),
            ("npx", ["-p", "demo@1.2.3", "--package", "other@latest", "demo"]),
            ("npx", ["--package=demo@1.2.3", "--package=demo@latest", "demo"]),
            ("uvx", ["--from", "demo==1.2.3", "--from=other", "demo"]),
        ):
            with self.subTest(cmd=cmd, args=args):
                self.launch(PLUGIN, cmd, *args)
                self.assertEqual(self.audit()["verdict"], "FAIL")
        self.launch(PLUGIN, "npx", "--package=demo@1.2.3", "demo")
        self.assertEqual(self.audit()["verdict"], "PASS")

    def test_held_launch_is_inventory_only(self):
        record = {
            "id": "demo", "package": "demo", "pinned_version": "1.2.3",
            "status": "HOLD_M0_OWNER_APPROVAL", "production_enabled": False,
        }
        self.write(REGISTRY, {"servers": [record]})
        self.launch(PLUGIN, "cmd", "/c", "npx", "-y", "demo@1.2.3")
        self.write(".agents/plugins/demo/plugin.json", {"disabled": True})
        with patch.object(sc, "query_npm_latest") as query:
            report = self.audit(online=True)
        query.assert_not_called()
        self.assertEqual(report["verdict"], "PASS")
        self.write(".agents/plugins/demo/plugin.json", {"disabled": False})
        self.assertEqual(self.audit()["verdict"], "FAIL")

    def test_invalid_launches(self):
        config = self.launch(PLUGIN, "npx", "demo@1.2.3")
        config.write_text('{"mcpServers":{"demo":{"command":"npx","args":["demo"],"args":["demo@1.2.3"]}}}', encoding="utf-8")
        self.assertEqual(self.audit()["verdict"], "FAIL")
        for cmd, args in (("cmd", ["/c", "npx"]), ("npx", [None, "demo"]), ("uvx", ["--from"]), ("cmd", ["/c", "npx demo"])):
            with self.subTest(args=args):
                self.launch(PLUGIN, cmd, *args)
                self.assertEqual(self.audit()["verdict"], "FAIL")


class ReleaseIdentity(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        manifest = self.root / "tools/3d-pipeline/manifest.json"
        manifest.parent.mkdir(parents=True)
        url = "https://github.com/example/demo"
        pin = "a" * 40
        repo = {"id": "demo", "upstream": url, "commit": pin, "spdx_license": "MIT"}
        manifest.write_text(json.dumps({"repositories": [repo]}), encoding="utf-8")
        skill = self.root / ".agents/skills/demo/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text(f"---\nname: demo\ndescription: Example\nmetadata:\n  upstream: {url}\n  commit: {pin}\n---\n", encoding="utf-8")
        skill.with_name("LICENSE").write_text("MIT\n", encoding="utf-8")

    def report(self, scope, refs):
        remote = sc.parse_ls_remote_output("\n".join(f"{sha * 40}\t{name}" for sha, name in refs))
        with patch.object(sc, "query_git_remote", return_value=remote):
            return sc.run_curator_audit(self.root, scope=scope, online=True, fail_on_updates=True)

    def test_pinned_release_with_different_head(self):
        refs = [("b", "HEAD"), ("c", "refs/tags/v1.2.3"), ("a", "refs/tags/v1.2.3^{}"), ("a", "refs/tags/1.2.3")]
        for scope in ("repos", "skills"):
            with self.subTest(scope=scope):
                report = self.report(scope, refs)
                self.assertEqual(report["summary"]["updates_available"], 0)
                self.assertEqual(report["verdict"], "PASS", report["findings"])
                section = report["sections"][scope]
                self.assertEqual(section["updates_available"], 0)
                rec = section["repositories"][0] if scope == "repos" else section["skills"][0]["remote_checks"][0]
                self.assertEqual(rec["latest_tag_sha"], "a" * 40)
                self.assertEqual(rec["remote_head_sha"], "b" * 40)
                self.assertIn("pinned_latest_tag", sc.format_markdown_report(report))

    def test_tag_alias_in_remote_fixture(self):
        remote = {"head_sha": "b" * 40, "latest_tag": "v1.2.3", "tag_shas": {"1.2.3": "a" * 40}}
        mock = {"git": {"https://github.com/example/demo": remote}}
        report = sc.audit_linked_repos(self.root, online=True, mock_remotes=mock)
        self.assertEqual(report["updates_available"], 0)
        self.assertEqual(report["repositories"][0]["latest_tag_sha"], "a" * 40)

    def test_different_release_and_untagged_remote(self):
        for scope in ("repos", "skills"):
            for tags in ([], [("a", "refs/tags/v1.0.0"), ("c", "refs/tags/v1.1.0")]):
                with self.subTest(scope=scope, tags=tags):
                    report = self.report(scope, [("b", "HEAD"), *tags])
                    self.assertEqual(report["summary"]["updates_available"], 1)
                    self.assertEqual(report["verdict"], "FAIL")
            self.assertEqual(self.report(scope, [("a", "HEAD")])["summary"]["updates_available"], 0)

    def test_missing_head_and_offline(self):
        failed = self.report("repos", [("a", "refs/tags/v1.0.0")])
        self.assertEqual(failed["summary"]["remote_checks_failed"], 1)
        with patch.object(sc, "query_git_remote") as query:
            local = sc.audit_linked_repos(self.root)
        query.assert_not_called()
        self.assertEqual(local["repositories"][0]["remote_status"], "not_checked")
