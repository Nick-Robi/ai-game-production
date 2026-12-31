import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts import agent_scope

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ".gemini/agents/game_programmer.md"
CONFIG = ".rehab-lint.json"
PRE_COMMIT = ".pre-commit-config.yaml"
SCOPE = "scripts/agent_scope.py"
ROLE = ("--role", "game_programmer")
TASK = 'python -IB "${CLAUDE_PROJECT_DIR}/scripts/agent_scope.py" --base HEAD --if-assigned'
STAGED = "python -IB scripts/agent_scope.py --staged --if-assigned"
WRITER = """---
name: game_programmer
read_only: false
tools: [edit_file]
write_globs:
  - game/src/**
  - game/*.gd
  - game/evidence/**/*.grade.json
  - .github/workflows/ci-?.yml
  - .gemini/agents/*.md
  - .rehab-lint.json
---
"""


def claude_hooks(event):
    settings = json.loads((ROOT / ".claude/settings.json").read_bytes())
    return settings["hooks"][event]


def local_hooks():
    text = (ROOT / PRE_COMMIT).read_text(encoding="utf-8")
    header, *blocks = re.split(r"^      - id: ", text, flags=re.MULTILINE)
    if header.strip() != "repos:\n  - repo: local\n    hooks:":
        raise ValueError("Expected local pre-commit hooks")
    result = {}
    for block in blocks:
        name, *lines = block.splitlines()
        if name in result:
            raise ValueError(f"Duplicate pre-commit hook {name}")
        result[name] = dict(line.strip().split(": ", 1) for line in lines if line.strip())
    return result


def command(text, root):
    args = [arg.replace("${CLAUDE_PROJECT_DIR}", root.as_posix()) for arg in shlex.split(text)]
    if args[0] == "python" and not shutil.which("python"):
        args[0] = sys.executable
    return args


class HookContracts(unittest.TestCase):
    def test_claude_hooks(self):
        self.assertIn({
            "matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash",
            "hooks": [{"type": "command", "command": 'python -IB "${CLAUDE_PROJECT_DIR}/tools/rehab/guard_protected_paths.py"'}],
        }, claude_hooks("PreToolUse"))
        lint = ('python -IB "${CLAUDE_PROJECT_DIR}/tools/rehab/anti_slop_lint.py" --repo "${CLAUDE_PROJECT_DIR}" '
                '--changed-only --baseline "${CLAUDE_PROJECT_DIR}/.rehab-baseline.json" --hook-exit-2')
        commands = [hook for group in claude_hooks("TaskCompleted") if not group.get("matcher") for hook in group["hooks"]]
        for entry in (TASK, lint):
            self.assertIn({"type": "command", "command": entry}, commands)
        prompt = 'python -IB "${CLAUDE_PROJECT_DIR}/scripts/vocab_hook.py"'
        self.assertIn({"hooks": [{"type": "command", "command": prompt, "timeout": 5}]}, claude_hooks("UserPromptSubmit"))
        proc = subprocess.run(command(prompt, ROOT), cwd=ROOT / "scripts", check=True, capture_output=True,
                              input=b'{"prompt":"Deterministic input tape replay"}', timeout=15)
        output = json.loads(proc.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "UserPromptSubmit")
        self.assertIn("Deterministic Input Tape Replay", output["additionalContext"])

    def test_local_guards(self):
        hooks = local_hooks()
        for name, entry, filenames in (
            ("agent-write-scope", STAGED, "false"),
            ("anti-slop-lint", "python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json", "true"),
            ("comment-rules", "node scripts/comment_rules.ts --strict --staged", "false"),
        ):
            with self.subTest(hook=name):
                hook = hooks[name]
                self.assertEqual(hook["entry"], entry)
                self.assertEqual(hook["language"], "system")
                self.assertEqual(hook["pass_filenames"], filenames)
                self.assertFalse({"files", "exclude", "stages", "types", "args"} & hook.keys())
        self.assertEqual(hooks["agent-write-scope"]["always_run"], "true")

    def test_scoped_checks(self):
        hooks = local_hooks()
        for name, entry, matches in (
            ("studio-metadata", "scripts/check_repository.py",
             (PROFILE, ".agents/skills/game-programmer/SKILL.md", "scripts/repository_frontmatter.py")),
            ("studio-vocabulary", "scripts/sync_terminology.py --check",
             ("studio/vocabulary/vocab_index.json", "scripts/vocab_hook.py", "studio/game_knowledge.tsv")),
            ("studio-ci-contract", "-m unittest scripts.test_studio_ci_contract",
             (".github/workflows/studio-ci.yml", "scripts/test_studio_ci_contract.py")),
            ("studio-tool-references", "-m unittest scripts.test_tool_references",
             (".agents/plugins/godot-mcp/mcp_config.json", ".gemini/settings.json", "studio/mcp_registry.json")),
        ):
            with self.subTest(hook=name):
                hook = hooks[name]
                self.assertEqual(hook["entry"], f"python -B {entry}")
                self.assertEqual(hook["language"], "system")
                self.assertEqual(hook["pass_filenames"], "false")
                self.assertEqual(hook.get("always_run", "false"), "false")
                pattern = hook["files"].strip("'")
                for path in matches:
                    self.assertRegex(path, pattern)
                self.assertNotRegex("game/src/input.gd", pattern)


class AgentScope(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory(prefix="agent scope "))
        self.root = Path(temp) / "studio checkout"
        self.root.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "STUDIO_ROLE"}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "-q")
        self.write(PROFILE, WRITER)
        self.write(".gemini/agents/reviewer.md", "---\nname: reviewer\nread_only: true\ntools: [read_file]\n---\n")
        self.write(CONFIG, json.dumps({"protected_paths": ["game/src/locked", "game/src/guard.txt", "game/src/**/private"]}))
        self.write(".gitignore", "*.ignored\n")
        self.write("game/src/player.gd")
        self.write("studio/out of scope.txt")
        self.git("add", "--", ".gemini", CONFIG, ".gitignore", "game", "studio")
        self.commit()

    def write(self, path, text="original\n"):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def git(self, *args, data=None):
        return subprocess.run(["git", *args], cwd=self.root, env=self.env, input=data, check=True,
                              capture_output=True, timeout=15).stdout.decode().strip()

    def commit(self):
        self.git("-c", "user.name=Scope", "-c", "user.email=scope@example.invalid", "commit", "-qm", "Scope fixture")

    def check(self, code, *args, assigned=None, cmd=None, cwd=None):
        env = self.env.copy()
        if assigned is not None:
            env["STUDIO_ROLE"] = assigned
        proc = subprocess.run(cmd or [sys.executable, "-IB", str(ROOT / SCOPE), *args],
                              cwd=cwd or self.root, env=env, input=b'{"role":"game_programmer"}',
                              capture_output=True, timeout=30)
        error = proc.stderr.decode(errors="replace")
        self.assertEqual(proc.returncode, code, (proc.args, proc.stdout, error))
        self.assertEqual(proc.stdout, b"")
        if code == 0:
            self.assertEqual(error, "")
        else:
            self.assertTrue(error)
            self.assertNotIn("Traceback", error)
        return error

    def test_untracked_write(self):
        index = self.root / ".git/index"
        before = index.read_bytes()
        self.write("outside scope.ignored")
        self.write("game/src/nested/player two.gd")
        self.check(0, *ROLE, "--base", "HEAD")
        name = "studio/unassigned change.txt"
        self.write(name)
        self.assertIn(name, self.check(2, *ROLE, "--base", "HEAD"))
        self.check(0, *ROLE, "--staged")
        self.assertEqual(index.read_bytes(), before)

    def test_assignment_required(self):
        for args in ((), ("--role", ""), ("--role", "../game_programmer"), ("--role", "missing"),
                     (*ROLE, "--if-assigned"), (*ROLE, "--staged", "--base", "HEAD"), (*ROLE, "--base=--help")):
            with self.subTest(args=args):
                self.check(2, *args, assigned="game_programmer")
        self.assertIn("Unknown role", self.check(2, "--if-assigned", assigned="missing"))
        self.check(0, *ROLE, assigned="missing")

    def test_read_only(self):
        self.check(0, "--role", "reviewer")
        self.write("game/src/player.gd", "changed\n")
        self.assertIn("read-only", self.check(2, "--role", "reviewer"))

    def test_segment_boundaries_and_hidden_paths(self):
        for name in ("game/player.gd", "game/evidence/a.grade.json", "game/evidence/foo/bar/a.grade.json",
                     ".github/workflows/ci-a.yml", "game/src/.hidden/sub directory/file"):
            self.write(name)
        if os.name != "nt":
            self.write("game/src/line\nbreak.gd")
        self.check(0, *ROLE)
        self.assertFalse(agent_scope.matches(["game", "src"], "game/src/**"))
        blocked = ["game/a/player.gd", "github/workflows/ci-a.yml", ".github/workflows/ci-ab.yml", "other/game/player.gd"]
        for name in blocked:
            self.write(name)
        error = self.check(2, *ROLE)
        for name in blocked:
            self.assertIn(name, error)

    def test_protected_descendants(self):
        self.write("game/src/locked-neighbor/ok.gd")
        self.check(0, *ROLE)
        self.write("game/src/Locked/sub folder/data")
        self.write("game/src/guard.txt")
        self.write("game/src/actors/private/file")
        self.write(CONFIG, '{"protected_paths":[]}')
        self.git("add", "--", CONFIG, "game")
        for args in (("--staged",), ("--base", "HEAD")):
            error = self.check(2, *ROLE, *args)
            self.assertIn("sub folder/data", error)
            self.assertIn("guard.txt", error)
            self.assertIn("actors/private/file", error)
            self.assertIn("protected path", error)

    def test_committed_authority(self):
        original = self.git("rev-parse", "HEAD")
        self.write(PROFILE, WRITER.replace("game/src/**", "studio/**"))
        name = "studio/out of scope.txt"
        self.write(name, "unauthorized\n")
        self.git("add", "--", name, PROFILE)
        self.assertIn(name, self.check(2, *ROLE, "--staged"))
        self.commit()
        self.git("replace", original, "HEAD")
        self.assertIn(name, self.check(2, *ROLE, "--base", original))

    def test_symlinked_authority(self):
        oid = self.git("rev-parse", f"HEAD:{PROFILE}")
        self.git("update-index", "--cacheinfo", f"120000,{oid},{PROFILE}")
        self.commit()
        self.assertIn("regular file", self.check(2, *ROLE, "--staged"))

    def test_invalid_trusted_inputs(self):
        for name, text in ((PROFILE, WRITER.replace("game/src/**", "game/../outside")),
                           (PROFILE, WRITER.replace("read_only: false", "read_only: true")),
                           (CONFIG, '{"protected_paths":"game/src"}'), (CONFIG, '{"protected_paths":[],"protected_paths":[]}')):
            with self.subTest(text=text):
                self.write(PROFILE, WRITER)
                self.write(name, text)
                self.git("add", "--", name, PROFILE)
                self.commit()
                error = self.check(2, *ROLE)
                self.assertIn("protect" if name == CONFIG else PROFILE, error)

    def test_rename_and_delete(self):
        old = "studio/out of scope.txt"
        new = "studio/moved player.gd"
        self.git("mv", old, "game/src/moved document.txt")
        self.git("mv", "game/src/player.gd", new)
        for args in (("--staged",), ("--base", "HEAD")):
            error = self.check(2, *ROLE, *args)
            self.assertIn(old, error)
            self.assertIn(new, error)
        self.git("rm", "-qf", "--", "game/src/moved document.txt", new)
        self.assertIn(old, self.check(2, *ROLE, "--staged"))

    def test_staged_change_hidden_in_worktree(self):
        name = "studio/out of scope.txt"
        self.write(name, "staged edit\n")
        self.git("add", "--", name)
        self.write(name)
        self.assertIn(name, self.check(2, *ROLE))
        self.assertIn(name, self.check(2, *ROLE, "--staged"))

    def test_symlink_and_gitlink_modes(self):
        name = "game/src/link"
        blob = self.git("hash-object", "-w", "--stdin", data=b"../../outside")
        commit = self.git("rev-parse", "HEAD")
        for mode, oid, reason in (("120000", blob, "Symlink"), ("160000", commit, "Submodule")):
            self.git("update-index", "--add", "--cacheinfo", f"{mode},{oid},{name}")
            self.write(name, "ordinary file\n")
            for args in (("--staged",), ("--base", "HEAD")):
                error = self.check(2, *ROLE, *args)
                self.assertIn(name, error)
                self.assertIn(reason, error)

    def test_unsafe_paths_and_linked_parents(self):
        for path in ("../escape", "/absolute", "game/src/../file", "game/src/C:/evil", "game/src/.git/config",
                     "game/src/./file", r"game/src/..\escape", "game/src//file"):
            with self.subTest(path=path):
                self.assertTrue(agent_scope.violation(self.root, path, ["game/**", "**"], []))
        outside = self.root.parent / "other checkout"
        outside.mkdir()
        link = self.root / "game/src/link"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(outside), str(link))
        else:
            link.symlink_to(outside, target_is_directory=True)
        (outside / "external.gd").write_text("data", encoding="utf-8")
        self.assertIn("link", self.check(2, *ROLE))

    def test_assigned_hooks(self):
        for name in (SCOPE, "scripts/repository_frontmatter.py", PRE_COMMIT):
            self.write(name, (ROOT / name).read_text(encoding="utf-8"))
        self.git("add", "--", "scripts", PRE_COMMIT)
        self.commit()
        staged = local_hooks()["agent-write-scope"]["entry"]
        self.assertEqual(staged, STAGED)
        tasks = [hook["command"] for group in claude_hooks("TaskCompleted") for hook in group["hooks"]]
        self.assertIn(TASK, tasks)
        task = command(TASK, self.root)
        commit = command(staged, self.root)
        nested = self.root / "game/src"
        name = "studio/out of scope.txt"
        self.write(name, "edited\n")
        self.check(0, cmd=task, cwd=nested)
        self.check(0, cmd=commit, assigned="game_programmer")
        self.assertIn(name, self.check(2, cmd=task, cwd=nested, assigned="game_programmer"))
        self.git("add", "--", name)
        self.check(0, cmd=commit)
        self.assertIn(name, self.check(2, cmd=commit, assigned="game_programmer"))


if __name__ == "__main__":
    unittest.main()
