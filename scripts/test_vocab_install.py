import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import game_guard, game_inheritance, vocab_install
from scripts.test_game_inheritance import BRIEF, KIT, git


CLAUDE = ".claude/settings.json"
GEMINI = ".gemini/settings.json"
PI = ".pi/extensions/studio-vocabulary.ts"
OPENCODE = ".opencode/plugins/studio-vocabulary.ts"
KIRO = ".kiro/hooks/studio-vocabulary.json"
CODEX = ".codex/hooks.json"
AGENTS = ".agents/hooks.json"
LINT = ".rehab-lint.json"
MANIFEST = "studio/inheritance.json"
HOOK = "scripts/vocab_hook.py"
OTHER = {"type": "command", "command": "custom"}
LEGACY = {"type": "command", "command": "python -B scripts/vocab_hook.py", "timeout": 5}


class VocabularyInstallation(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "game with spaces"
        self.write(LINT, {"protected_paths": ["keep"]})
        self.write(CLAUDE, {"hooks": {"UserPromptSubmit": [{"hooks": [OTHER, LEGACY]}]}})
        self.write(GEMINI, {"tools": {"custom": True}, "hooks": {"BeforeAgent": [{"hooks": [OTHER]}]}})
        self.write(".agents/skills/mm-terminology/references/vocab_index.json", {})
        for script in ("hook", "guards", "retrieval", "matcher"):
            self.write(f"scripts/vocab_{script}.py", {})
        files = {name: game_guard.digest(self.root / name) for name in self.snapshot()}
        self.write(MANIFEST, {"version": 1, "files": {**files, "unrelated": "keep"}, "studio": {"sha": "keep"}})

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def read(self, name):
        return json.loads((self.root / name).read_bytes())

    def snapshot(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file()}

    def test_install_preserves_neighbors_and_is_repeatable(self):
        self.write(AGENTS, {"custom": {"PreInvocation": [OTHER]}})
        self.write(CODEX, {"hooks": {"Stop": [{"hooks": [OTHER]}]}})
        paths = vocab_install.install(self.root)
        self.assertEqual(paths, {CLAUDE, CODEX, GEMINI, KIRO, PI, OPENCODE, AGENTS})
        self.assertTrue((paths | {HOOK, "keep"}).issubset(self.read(LINT)["protected_paths"]))
        claude = self.read(CLAUDE)["hooks"]
        self.assertEqual(set(claude), {"UserPromptSubmit"})
        self.assertEqual(claude["UserPromptSubmit"][0]["hooks"][0], OTHER)
        self.assertNotIn(LEGACY, claude["UserPromptSubmit"][0]["hooks"])
        self.assertEqual(self.read(CODEX)["hooks"]["Stop"], [{"hooks": [OTHER]}])
        self.assertEqual(self.read(AGENTS)["custom"]["PreInvocation"], [OTHER])
        self.assertEqual(self.read(GEMINI)["tools"], {"custom": True})
        self.assertNotIn("mcpServers", self.read(GEMINI))
        self.assertEqual(self.read(GEMINI)["hooks"]["BeforeAgent"][0], {"hooks": [OTHER]})
        for path in paths:
            self.assertEqual((self.root / path).read_bytes().count(b"vocab_hook.py"), 1)
        before = self.snapshot()
        vocab_install.install(self.root)
        self.assertEqual(before, self.snapshot())

    @unittest.skipUnless(KIT, "Requires local rehab-kit")
    def test_generated_project_has_all_providers(self):
        root = self.root.parent / "generated game"
        root.mkdir()
        git(root, "init", "-q", "-b", "setup")
        paths = game_inheritance.install(root, BRIEF)
        self.assertTrue({CLAUDE, CODEX, GEMINI, AGENTS, KIRO, PI, OPENCODE} <= set(paths))
        for name in vocab_install.PROVIDERS:
            self.assertEqual((root / name).read_bytes().count(b"vocab_hook.py"), 1)
        game_guard.check_install(root, setup=True)
        nested = root / "nested folder"
        nested.mkdir()
        handler = game_guard.read(root, CODEX)["hooks"]["UserPromptSubmit"][0]["hooks"][0]
        payload = {"hook_event_name": "UserPromptSubmit", "prompt": "My fast bullets pass through thin walls"}
        output = subprocess.check_output(shlex.split(handler["command"]), cwd=nested, input=json.dumps(payload).encode())
        self.assertEqual(output.count(b"Decoded game-dev concepts"), 1)
        self.assertIn(b"Continuous Collision Detection", output)

    def test_preview_then_apply_preserves_pin(self):
        command = [sys.executable, "-IB", str(ROOT / "scripts/vocab_install.py"), str(self.root)]
        before = self.snapshot()
        preview = json.loads(subprocess.check_output(command))
        self.assertEqual(before, self.snapshot())
        self.assertEqual(set(preview["changes"]), {CLAUDE, CODEX, GEMINI, KIRO, PI, OPENCODE, AGENTS, LINT, HOOK, MANIFEST})
        result = json.loads(subprocess.check_output([*command, "--apply"]))
        self.assertEqual(result["changes"], preview["changes"])
        manifest = self.read(MANIFEST)
        self.assertEqual(manifest["studio"], {"sha": "keep"})
        self.assertEqual(manifest["files"]["unrelated"], "keep")
        self.assertEqual(game_guard.digest(self.root / HOOK), game_guard.digest(ROOT / HOOK))
        for path in set(result["changes"]) - {MANIFEST}:
            self.assertEqual(manifest["files"][path], game_guard.digest(self.root / path))
        self.assertEqual(vocab_install.upgrade(self.root, apply=True), set())

    def assert_rejected(self):
        before = self.snapshot()
        with self.assertRaises(ValueError):
            vocab_install.upgrade(self.root, apply=True)
        self.assertEqual(before, self.snapshot())

    def test_managed_drift_blocks_all_writes(self):
        for name in self.read(MANIFEST)["files"].keys() - {"unrelated"}:
            with self.subTest(name=name):
                path = self.root / name
                before = path.read_bytes()
                path.write_bytes(before + b" ")
                self.assert_rejected()
                path.write_bytes(before)
        self.write(".agents/skills/mm-terminology/references/vocab_hook.json", {})
        self.assert_rejected()

    def test_failed_manifest_write_rolls_back_settings(self):
        original = vocab_install._replace
        before = self.snapshot()

        def fail_manifest(path, content):
            if path == self.root / MANIFEST:
                raise OSError("fixture failure")
            original(path, content)

        with patch.object(vocab_install, "_replace", fail_manifest):
            with self.assertRaisesRegex(OSError, "fixture failure"):
                vocab_install.upgrade(self.root, apply=True)
        self.assertEqual(before, self.snapshot())

    def test_conflicts_block_all_writes(self):
        self.write(CODEX, {"hooks": {"UserPromptSubmit": [{"hooks": [LEGACY, LEGACY]}]}})
        self.assert_rejected()
        self.write(CODEX, {"hooks": {"UserPromptSubmit": [{"hooks": [LEGACY]}]}})
        self.assert_rejected()
        self.write(CODEX, {})
        inline = self.root / ".codex/config.toml"
        inline.write_text('[[hooks.UserPromptSubmit.hooks]]\ncommand="python scripts/vocab_hook.py"\n', encoding="utf-8")
        self.assert_rejected()
        custom = '[[hooks.UserPromptSubmit.hooks]]\ncommand="other"\n'
        inline.write_text(custom, encoding="utf-8")
        vocab_install.upgrade(self.root, apply=True)
        self.assertEqual(inline.read_text(encoding="utf-8"), custom)

    def test_configured_commands_ignore_nested_decoy(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        subprocess.run(["git", "init", "-q"], cwd=self.root, env=env, check=True)
        vocab_install.install(self.root)
        nested = self.root / "nested folder"
        (nested / "scripts").mkdir(parents=True)
        (nested / HOOK).write_text("raise SystemExit(42)", encoding="utf-8")
        (self.root / HOOK).write_text('print("trusted root")', encoding="utf-8")
        commands = {
            CLAUDE: self.read(CLAUDE)["hooks"]["UserPromptSubmit"][0]["hooks"][1],
            CODEX: self.read(CODEX)["hooks"]["UserPromptSubmit"][0]["hooks"][0],
            GEMINI: self.read(GEMINI)["hooks"]["BeforeAgent"][1]["hooks"][0],
            AGENTS: self.read(AGENTS)["studio-vocabulary"]["PreInvocation"][0],
        }
        for path, handler in commands.items():
            with self.subTest(path=path):
                cwd = self.root / ".agents" if path == AGENTS else nested
                args = shlex.split(handler["command"])
                args = [arg.replace("${CLAUDE_PROJECT_DIR}", str(self.root)) for arg in args]
                result = subprocess.check_output(args, cwd=cwd, env=env, text=True, timeout=10)
                self.assertEqual(result.strip(), "trusted root")

    def test_pi_per_turn_context(self):
        probe = """
import extension from "./.pi/extensions/studio-vocabulary.ts";
import assert from "node:assert/strict";
let run;
extension({on(name, fn) {
  assert.equal(name, "before_agent_start");
  assert.equal(run, undefined);
  run = fn;
}});
const turn = {prompt: "My fast bullets pass through thin walls", systemPrompt: "base"};
const result = run(turn);
assert.deepEqual(Object.keys(result), ["systemPrompt"]);
assert.ok(result.systemPrompt.startsWith("base"));
assert.ok(result.systemPrompt.includes("Continuous Collision Detection"));
assert.equal(run({...turn, ...result}), undefined);
assert.equal(run({...turn, messageType: "custom"}), undefined);
assert.equal(run({...turn, prompt: "Reconcile monthly bank statements"}), undefined);
"""
        subprocess.run(["node", "--input-type=module", "-e", probe], cwd=ROOT, check=True, timeout=15)
        self.write(PI, {})
        self.assert_rejected()

    def test_opencode_preserves_system_and_skips_synthetic_text(self):
        probe = """
import { vocabulary } from "./.opencode/plugins/studio-vocabulary.ts";
import assert from "node:assert/strict";
const run = (await vocabulary())["chat.message"];
const part = {type: "text", text: "My fast bullets pass through thin walls"};
const message = {system: "existing instructions"};
for (const extra of [{synthetic: true}, {ignored: true}]) {
  await run({}, {message, parts: [{...part, ...extra}]});
  assert.equal(message.system, "existing instructions");
}
for (let i = 0; i < 2; i++) await run({}, {message, parts: [part]});
assert.ok(message.system.startsWith("existing instructions"));
assert.equal(message.system.split("Decoded game-dev concepts").length, 2);
assert.ok(message.system.includes("Continuous Collision Detection"));
"""
        subprocess.run(["node", "--input-type=module", "-e", probe], cwd=ROOT, check=True, timeout=15)
        self.write(OPENCODE, {})
        self.assert_rejected()

    def test_kiro_plain_context(self):
        config = json.loads((ROOT / KIRO).read_bytes())
        self.assertEqual(config["version"], "v1")
        handler, = config["hooks"]
        self.assertEqual(handler["trigger"], "UserPromptSubmit")
        args = shlex.split(handler["action"]["command"])
        for prompt in ("My fast bullets pass through thin walls", "Reconcile monthly bank statements"):
            payload = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": prompt})
            result = subprocess.run(args, cwd=ROOT, input=payload.encode(), capture_output=True, check=True)
            self.assertEqual(result.stderr, b"")
            if "bullets" in prompt:
                self.assertTrue(result.stdout.startswith(b"Decoded game-dev concepts"))
                self.assertIn(b"Continuous Collision Detection", result.stdout)
            else:
                self.assertEqual(result.stdout, b"")
        self.write(".kiro/hooks/other.json", config)
        self.assert_rejected()

    def test_link_blocks_all_writes(self):
        self.write("other", {})
        (self.root / ".agents").mkdir(exist_ok=True)
        (self.root / AGENTS).hardlink_to(self.root / "other")
        self.assert_rejected()


if __name__ == "__main__":
    unittest.main()
