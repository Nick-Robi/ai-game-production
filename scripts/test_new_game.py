import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest import TestCase, mock, skipUnless
from zipfile import ZipFile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import new_game as ng


BRIEF = dict(owner="Studio", title="Blue Sky", slug="blue-sky", seed="Explore", genre="Adventure",
             scope="One island", art="Paint", budget="Zero", platforms=["Windows"], engine="godot",
             mode="hybrid_ai", dimensions="2d", features=["narrative"])
REAL = ng.run


def install(root, brief):
    paths = [".github/workflows/check.yml", ".rehab-lint.json", "game/a file"]
    for path in paths:
        (root / path).parent.mkdir(exist_ok=True, parents=True)
        (root / path).write_text(brief["title"], encoding="utf-8")
    return paths


class Adapters:
    def __init__(self):
        self.calls = []
        self.responses = {}
        self.refs = ""
        self.fail = ""
        self.prompt = ""

    def __call__(self, root, *args, data=None):
        if args[0] == "git":
            if args[2] == "ls-remote":
                return self.refs
            if args[2] == "push":
                self.refs = "\n".join(f"{ng.git(root, 'rev-parse', ref)}\t{ref}" for ref in ng.BRANCHES)
            elif args[2] != "commit":
                return REAL(root, *args, data=data)
        kind = args[2] if len(args) > 2 and args[0] != "ci-runner-setup" else args[0]
        self.calls.append(args)
        output = ""
        if kind == "commit":
            return REAL(root, *args, data=data)
        if kind == "start":
            self.prompt = data
            output = "thread-1"
        if kind == "list":
            output = '[{"id":"thread-1"}]'
        if kind == "create" and not self.responses:
            self.responses = dict(nameWithOwner=args[3], description=args[-1], id="node-1",
                                  visibility="PRIVATE", url="https://github.com/" + args[3])
        if kind == "view":
            output = json.dumps(self.responses)
        if self.fail == kind:
            self.fail = ""
            raise RuntimeError(f"Lost {kind}")
        return output

    def count(self, name):
        return sum(name in args for args in self.calls)


class LaunchWorkspace(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory(prefix="games with spaces "))).resolve()
        self.enterContext(mock.patch.dict(os.environ, {
            "GIT_AUTHOR_NAME": "Tests", "GIT_COMMITTER_NAME": "Tests",
            "GIT_AUTHOR_EMAIL": "test@example.invalid", "GIT_COMMITTER_EMAIL": "test@example.invalid",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "file",
        }))
        self.fake = Adapters()
        self.enterContext(mock.patch.object(ng, "run", self.fake))

    def cli(self, action, *flags, code=0):
        root = self.base if action == "start" else self.root
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            result = ng.main([action, str(root), *flags])
        self.assertEqual(result, code, buf.getvalue())
        if action == "start":
            self.root = next(self.base.glob("studio-*/game"))
            self.path = self.root.parent / "brief.json"
        return buf.getvalue()

    def state(self):
        return json.loads((self.root.parent / "launch.json").read_text(encoding="utf-8"))

    def review(self, **changes):
        self.path.write_text(json.dumps(dict(BRIEF, **changes)), encoding="utf-8")
        self.cli("review")
        return self.state()["reviewed"]


class RealLaunchTests(LaunchWorkspace):
    @skipUnless(os.environ.get("REHAB_KIT_DIR"), "Requires local rehab-kit")
    def test_upgrade_preview_retains_local_changes(self):
        self.cli("start", "--local")
        self.cli("finish", "--approve", self.review())
        guard = self.root / "GEMINI.md"
        guard.write_text("custom rules", encoding="utf-8")
        pin = self.root / "studio/inheritance.json"
        old = json.loads(pin.read_text(encoding="utf-8"))
        old["files"]["GEMINI.md"] = "1" * 64
        previous = b"Read the old studio rules"
        (self.root / "AGENTS.md").write_bytes(previous)
        old["files"]["AGENTS.md"] = hashlib.sha256(previous).hexdigest()
        pin.write_text(json.dumps(old), encoding="utf-8")
        preview = self.cli("upgrade-plan")
        self.assertIn("conflict GEMINI.md", preview)
        self.assertIn("update AGENTS.md", preview)
        self.assertEqual(guard.read_text(encoding="utf-8"), "custom rules")
        self.assertEqual(json.loads(pin.read_text(encoding="utf-8")), old)
        self.assertEqual(len(list(self.root.parent.glob("studio-upgrade-*"))), 1)

    @skipUnless(os.environ.get("REHAB_KIT_DIR"), "Requires local rehab-kit")
    def test_committed_inheritance(self):
        self.cli("start")
        approval = self.review()
        self.cli("finish", "--approve", approval)
        commit = ng.git(self.root, "rev-parse", "HEAD")
        self.cli("finish", "--approve", approval)
        self.cli("resume")
        self.assertTrue(self.state()["done"])
        for name in ("add", "start", "rename", "commit", "create", "push", "ci-runner-setup"):
            self.assertEqual(self.fake.count(name), 1, name)
        for ref in ("HEAD", "main", "staging"):
            self.assertEqual(ng.git(self.root, "rev-parse", ref), commit)
        self.assertEqual(ng.git(self.root, "rev-list", "--count", "HEAD"), "1")
        self.assertEqual(ng.git(self.root, "status", "--porcelain", "--untracked-files=all"), "")
        lock = json.loads((self.root / ".rehab/continuity.json").read_text())
        self.assertEqual(set(lock["skills"]), {p.parent.name for p in self.root.glob(".agents/skills/*/SKILL.md")})
        self.assertIn("--activate", (self.root / "t3.json").read_text())
        archive = subprocess.check_output(["git", "archive", "--format=zip", commit], cwd=self.root)
        with ZipFile(io.BytesIO(archive)) as tree:
            path = "studio/inheritance.json"
            manifest = json.loads(tree.read(path))
            self.assertEqual(manifest["brief"], BRIEF)
            files = manifest["files"]
            hidden = {".rehab-kit-version", ".rehab-baseline.json", ".rehab-lint.json", ".claude/settings.json",
                      ".github/workflows/ci.yml", ".github/workflows/verify-changes.yml", ".pre-commit-config.yaml"}
            self.assertFalse(hidden - files.keys())
            self.assertEqual(set(ng.git(self.root, "ls-tree", "-r", "--name-only", commit).splitlines()),
                             set(files) | {path})
            for name, digest in files.items():
                self.assertEqual(hashlib.sha256(tree.read(name).replace(b"\r\n", b"\n")).hexdigest(), digest, name)


class LaunchTests(LaunchWorkspace):
    def setUp(self):
        super().setUp()
        module = ModuleType("scripts.game_inheritance")
        module.install = install
        module.verify = mock.Mock()
        self.enterContext(mock.patch.dict(sys.modules, {"scripts.game_inheritance": module}))
        self.enterContext(mock.patch("scripts.game_inheritance", module, create=True))

    def finish(self, **changes):
        return self.cli("finish", "--approve", self.review(**changes), code=1)

    def test_optional_turnaround_readiness(self):
        self.cli("start", "--local")
        with mock.patch.object(shutil, "which", return_value=None) as lookup:
            self.review()
            lookup.assert_not_called()
            self.path.write_text(json.dumps(dict(BRIEF, dimensions="3d")), encoding="utf-8")
            message = self.cli("review")
            self.assertIn("orthos", message)
            self.assertIn("restart T3", message)
            self.assertIn("ffprobe -version", message)
        approval = self.state()["reviewed"]
        with mock.patch.object(ng, "video_ready", return_value=False):
            self.assertIn("orthos", self.cli("finish", "--approve", approval))
        self.assertTrue(self.state()["done"])

    def test_turnaround_probe(self):
        self.cli("start", "--local")
        self.path.write_text(json.dumps(dict(BRIEF, dimensions="3d")), encoding="utf-8")
        binary = str(self.base / "ffprobe.exe")
        with mock.patch.object(shutil, "which", return_value=binary), mock.patch.object(subprocess, "run") as child:
            child.return_value = subprocess.CompletedProcess([], 0, "ffprobe version 9.0.2")
            self.assertIn("video ready", self.cli("review"))
            child.assert_called_once()
            self.assertEqual(child.call_args.args[0], [binary, "-version"])
            self.assertLessEqual(child.call_args.kwargs["timeout"], 5)
            for code, text in ((1, "ffprobe version"), (0, "unknown")):
                child.return_value = subprocess.CompletedProcess([], code, text)
                self.assertIn("orthos", self.cli("review"))
            for failure in (OSError(), subprocess.TimeoutExpired("ffprobe", 5)):
                child.side_effect = failure
                self.assertIn("orthos", self.cli("review"))

    def test_cancel_and_interview_recovery(self):
        self.fake.fail = "start"
        self.assertIn("resume", self.cli("start", code=1))
        self.cli("resume")
        self.cli("resume")
        self.assertEqual(self.fake.count("start"), 1)
        self.assertEqual(self.fake.calls[0], ("t3", "project", "add", str(self.root)))
        self.assertEqual(self.fake.calls[1], ("t3", "thread", "start", str(self.root), "-"))
        for phrase in ("one question", "skip answered", "cancellation", "confirmation", str(ng.SCRIPT), str(self.path)):
            self.assertIn(phrase, self.fake.prompt)
        self.assertEqual(self.state()["thread"], "thread-1")
        self.assertFalse(any(self.root.iterdir()))
        self.assertEqual(self.fake.count("create"), 0)

    def test_lost_add_and_occupied_workspace(self):
        self.fake.fail = "add"
        self.cli("start", code=1)
        self.cli("resume")
        self.assertEqual(self.fake.count("add"), 1)
        self.assertEqual(self.fake.count("start"), 1)
        existing = self.root / "owner.txt"
        existing.write_text("owner", encoding="utf-8")
        self.assertIn("occupied", self.finish())
        self.assertEqual(existing.read_text(encoding="utf-8"), "owner")
        self.assertEqual(self.fake.count("commit"), 0)

    def test_changed_answers_and_distinct_approved_game(self):
        self.cli("start")
        stale = self.review()
        changes = dict(engine="unity", dimensions="3d", features=["multiplayer", "procedural"], platforms=["Linux"])
        digest = self.review(**changes)
        self.cli("finish", "--approve", stale, code=1)
        self.assertFalse(any(self.root.iterdir()))
        self.cli("finish", "--approve", digest)
        self.assertIn(("t3", "project", "rename", str(self.root), BRIEF["title"]), self.fake.calls)
        self.assertEqual(self.fake.calls[-1], ("ci-runner-setup", "-Repo", "Studio/blue-sky"))

    def test_lost_responses_runner_and_second_finish(self):
        self.cli("start")
        self.fake.fail = "create"
        self.assertIn("Lost create", self.finish())
        self.fake.fail = "push"
        self.assertIn("Lost push", self.cli("resume", code=1))
        self.fake.fail = "ci-runner-setup"
        self.assertIn("Lost ci-runner-setup", self.cli("resume", code=1))
        self.cli("resume")
        self.cli("finish", "--approve", self.state()["approved"])
        for name in ("start", "create", "push", "commit"):
            self.assertEqual(self.fake.count(name), 1)
        self.assertIn("--private", next(a for a in self.fake.calls if "create" in a))
        self.assertEqual(self.fake.calls[-1][-1], "-IncludeWindows")
        self.assertEqual(self.fake.count("ci-runner-setup"), 2)
        self.assertEqual(ng.git(self.root, "rev-list", "--count", "HEAD"), "1")
        self.assertEqual(ng.git(self.root, "ls-tree", "-r", "--name-only", "HEAD").splitlines(),
                         [".github/workflows/check.yml", ".rehab-lint.json", "game/a file"])

    def test_existing_private_repo_and_public_visibility(self):
        self.cli("start")
        self.fake.fail = "create"
        self.finish()
        for key, value in [("description", "unrelated"), ("visibility", "PUBLIC"), ("nameWithOwner", "other/game")]:
            with mock.patch.dict(self.fake.responses, {key: value}):
                self.cli("resume", code=1)
        self.assertEqual(self.fake.count("push"), 0)

    def test_mismatched_destination_identity_and_edits(self):
        self.cli("start")
        self.fake.fail = "create"
        self.finish()
        ng.git(self.root, "remote", "add", "origin", "https://github.com/Studio/blue-sky.git")
        ng.git(self.root, "remote", "set-url", "--push", "origin", "https://example.invalid/wrong")
        self.assertIn("destination", self.cli("resume", code=1))
        self.fake.responses["id"] = "other"
        self.assertIn("identity", self.cli("resume", code=1))
        edited = self.root / "game/a file"
        edited.write_text("mine", encoding="utf-8")
        self.cli("resume", code=1)
        self.assertEqual(edited.read_text(encoding="utf-8"), "mine")
        self.assertEqual(self.fake.count("push"), 0)

    def test_relative_tool_before_directory_change(self):
        with mock.patch.object(shutil, "which", return_value="./t3.cmd"), mock.patch.object(subprocess, "run") as child:
            child.return_value.returncode = 0
            REAL(self.base, "t3", "project", "add")
            self.assertEqual(child.call_args.args[0][0], str(Path.cwd() / "t3.cmd"))
            self.assertEqual(child.call_args.kwargs["cwd"], self.base)

    def test_invalid_data_and_shims(self):
        for key, value in [("owner", "x/y"), ("slug", "../game"), ("mode", "ai"), ("title", "A & B"),
                           ("features", ["bad"]), ("platforms", []), ("seed", "  ")]:
            with self.assertRaises(ValueError):
                ng.validate(dict(BRIEF, **{key: value}))
        with mock.patch.object(shutil, "which", return_value="t3.cmd"), mock.patch.object(subprocess, "run") as child:
            for value in ["a&b", "a|b", "%PATH%", "a\nb", 'a"b']:
                with self.assertRaises(ValueError):
                    REAL(self.base, "t3", value)
            child.assert_not_called()

    def test_local_lock_and_allowlist(self):
        self.cli("start", "--local")
        digest = self.review()
        with ng.locked(self.root.parent):
            self.cli("finish", "--approve", digest, code=1)
        self.cli("finish", "--approve", digest)
        self.assertEqual(self.fake.count("commit"), 1)
        self.assertEqual(len(self.fake.calls), 1)
        for name in [".env", "credentials.json", "brief.json", "launch.json", "key.pem"]:
            (self.root / name).touch()
            with self.assertRaises(ValueError):
                ng.check_paths(self.root, [name])
        with self.assertRaises(ValueError):
            ng.check_paths(self.root, ["../brief.json"])
        (self.root / "linked").hardlink_to(self.path)
        with self.assertRaisesRegex(ValueError, "hard link"):
            ng.check_paths(self.root, ["linked"])
        with self.assertRaisesRegex(ValueError, "Index"):
            ng.stage(self.root, ["game/a file"])

    def copy_launcher(self, folder):
        for name in ("__init__.py", "new_game.py", "game_guard.py", "mobile_audit_helpers.py"):
            shutil.copyfile(ng.SCRIPT.with_name(name), folder / name)

    @skipUnless(os.name == "nt", "Windows entry point")
    def test_double_click_with_cmd_shim(self):
        projects = self.base / "T3Projects"
        studio = projects / "studio copy"
        (studio / "scripts").mkdir(parents=True)
        self.copy_launcher(studio / "scripts")
        shutil.copyfile(ng.STUDIO / "New-Game.cmd", studio / "New-Game.cmd")
        (self.base / "t3.cmd").write_text(
            '@echo off\nif "%2"=="start" echo thread-1\nexit /b 0\n', encoding="ascii")
        env = dict(os.environ, USERPROFILE=str(self.base), PATH=os.pathsep.join([str(self.base), str(Path(sys.executable).parent)]))
        result = subprocess.run([os.environ["COMSPEC"], "/d", "/c", str(studio / "New-Game.cmd")], cwd=self.base,
                                env=env, capture_output=True, text=True, input="", timeout=30)
        self.assertIn("Interview thread thread-1", result.stdout, result.stderr)
        launches = list(projects.glob("studio-*/launch.json"))
        self.assertEqual(len(launches), 1, result.stdout)
        root = launches[0].parent / "game"
        self.assertTrue(root.is_dir())
        self.assertEqual(json.loads(launches[0].read_text())["root"], str(root))
        self.assertFalse((self.base / "Games").exists())

    def test_real_script_from_empty_directory(self):
        studio = self.base / "studio copy" / "scripts"
        studio.mkdir(parents=True)
        script = studio / "new_game.py"
        self.copy_launcher(studio)
        (studio / "game_inheritance.py").write_text(
            "def install(root, brief):\n    (root / 'ok').touch()\n    return ['ok']\n"
            "def verify(root):\n    assert (root / 'ok').exists()\n", encoding="utf-8")
        args = [sys.executable, "-B", str(script)]
        git = Path(shutil.which("git"))
        if os.name != "nt":
            (self.base / "git").symlink_to(git)
        self.enterContext(mock.patch.dict(os.environ, PATH=str(git.parent if os.name == "nt" else self.base)))
        subprocess.run([*args, "start", str(self.base), "--local"], cwd=self.base, check=True, capture_output=True)
        self.root = next(self.base.glob("studio-*/game"))
        (self.root.parent / "brief.json").write_text(json.dumps(BRIEF), encoding="utf-8")
        subprocess.run([*args, "review", str(self.root)], cwd=self.root, check=True, capture_output=True)
        subprocess.run([*args, "finish", str(self.root), "--approve", self.state()["reviewed"]],
                       cwd=self.root, check=True, capture_output=True)
        self.assertTrue(self.state()["done"])
