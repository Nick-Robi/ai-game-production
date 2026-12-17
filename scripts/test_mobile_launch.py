import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts import game_guard as guard
from scripts import game_inheritance as inheritance
from scripts import new_game
from scripts.mobile_audit_helpers import MOBILE_SETUP_PREREQUISITES
from scripts.test_game_inheritance import BRIEF, git


RULE = ".agents/rules/mobile-game.md"
SHIM = "scripts/mobile_release_pipeline.py"
SKILL = ".agents/skills/mobile-game-production"
STORE = "game/compliance/mobile_storefront.json"
LEDGER = "game/feature_ledger.json"
MOBILE = dict(BRIEF, platforms=["iOS", "Android"], features=[])


class MobileLaunchTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="mobile launch ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "new game"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "setup")

    def test_interview(self):
        prompt = new_game.interview(self.root).casefold()
        for signal in ("mobile", "30", "60", "fps", "touch", "controller", "orientation", "monetiz", "account"):
            self.assertIn(signal, prompt)

    def test_platform_choice(self):
        for platform in ("iOS", "AnDrOiD", "Mobile", "iPhone", "iPad", "PC / Android 16"):
            with self.subTest(platform=platform):
                brief = dict(BRIEF, platforms=["PC", platform])
                self.assertTrue(guard.is_mobile(brief))
                roles, skills = guard.selection(brief)
                self.assertIn("mobile-game-production", skills)
                self.assertTrue({"ci_expert", "technical_artist", "account_engineer", "release_engineer",
                                 "policy_analyst", "publishing_strategist", "security_engineer",
                                 "playtester_accessibility_ergonomist"} <= roles)
        for platform in ("Windows", "macOS", "SteamOS", "Studios", "Automobile"):
            self.assertFalse(guard.is_mobile(dict(BRIEF, platforms=[platform])))

    def test_desktop_stays_lean(self):
        brief = dict(BRIEF, title="Mobile Studios", engine="web")
        paths = inheritance._studio(self.root, brief, inheritance._revision()) | inheritance._initialize(self.root, brief)
        self.assertFalse(paths.intersection({RULE, SHIM, STORE}))
        self.assertFalse(any(name.startswith(SKILL + "/") for name in paths))
        self.assertNotIn("targets", guard.read(self.root, LEDGER))
        self.assertNotIn("viewport-fit=cover", (self.root / "game/web/index.html").read_text())

    def test_mobile_review_and_completion(self):
        command = [sys.executable, "-B", str(new_game.SCRIPT)]
        env = dict(os.environ, GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test", GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid",
                   GIT_ALLOW_PROTOCOL="file", PYTHONUTF8="1")
        def invoke(*args):
            return subprocess.check_output([*command, *args], cwd=self.base, text=True, encoding="utf-8", env=env)
        invoke("start", self.base, "--local")
        root = next(self.base.glob("studio-*/game"))
        state = root.parent / "launch.json"
        brief = dict(MOBILE, owner="Studio", platforms=["Android"])
        path = root.parent / "brief.json"
        path.write_text(json.dumps(dict(brief, platforms=["PC"])), encoding="utf-8")
        self.assertNotIn(MOBILE_SETUP_PREREQUISITES[0], invoke("review", root))
        path.write_text(json.dumps(brief), encoding="utf-8")
        review = invoke("review", root)
        for item in MOBILE_SETUP_PREREQUISITES:
            self.assertIn(item, review)
        self.assertEqual(json.loads(path.read_text()), brief)
        self.assertFalse(list(root.iterdir()))
        if os.environ.get("REHAB_KIT_DIR"):
            result = invoke("finish", root, "--approve", json.loads(state.read_text())["reviewed"])
            for item in MOBILE_SETUP_PREREQUISITES:
                self.assertIn(item, result)
            manifest = guard.read(root, guard.MANIFEST)
            self.assertEqual(manifest["brief"], brief)
            self.assertTrue({RULE, SHIM, STORE} <= manifest["files"].keys())
            self.assertEqual(git(root, "status", "--porcelain"), "")

    def test_mobile_scaffolding(self):
        brief = dict(MOBILE, engine="web", dimensions="3d")
        paths = inheritance._studio(self.root, brief, inheritance._revision()) | inheritance._initialize(self.root, brief)
        self.assertTrue({SHIM, RULE, STORE, "scripts/character_art.py"} <= paths)
        inheritance._json(self.root, guard.MANIFEST, {"studio": {"sha": inheritance._revision()}})
        packet = subprocess.check_output([sys.executable, "-IB", "scripts/character_art.py", "--template"],
                                         cwd=self.root, env=dict(os.environ, STUDIO_SOURCE=str(inheritance.SOURCE)))
        self.assertEqual(len(json.loads(packet)["stages"]), 12)
        self.assertIn("viewport-fit=cover", (self.root / "game/web/index.html").read_text())
        guard.check_brief(self.root, brief)
        for key, value in (("features", []), ("targets", ["android"])):
            original = guard.read(self.root, LEDGER)
            inheritance._json(self.root, LEDGER, {**original, key: value})
            with self.assertRaises(ValueError):
                guard.check_brief(self.root, brief)
            inheritance._json(self.root, LEDGER, original)
        storefront = guard.read(self.root, STORE)
        inheritance._json(self.root, STORE, {**storefront, "setup_prerequisites": []})
        with self.assertRaises(ValueError):
            guard.check_brief(self.root, brief)
        (self.root / STORE).unlink()
        with self.assertRaises((ValueError, FileNotFoundError)):
            guard.check_brief(self.root, brief)

    def test_clean_clone(self):
        pin = inheritance._revision()
        use_kit = bool(os.environ.get("REHAB_KIT_DIR"))
        if use_kit:
            paths = set(inheritance.install(self.root, MOBILE))
        else:
            paths = inheritance._studio(self.root, MOBILE, pin) | inheritance._initialize(self.root, MOBILE)
            inheritance._json(self.root, guard.MANIFEST, {"studio": {"sha": pin}})
            paths.add(guard.MANIFEST)
        self.assertTrue({RULE, SHIM, STORE, SKILL + "/SKILL.md"} <= paths)
        self.assertEqual(len(list((self.root / SKILL / "references").glob("*.md"))), 6)
        self.assertIn("import_etc2_astc=true", (self.root / "game/project.godot").read_text())
        self.assertEqual(guard.read(self.root, STORE)["setup_prerequisites"], list(MOBILE_SETUP_PREREQUISITES))
        git(self.root, "-c", "core.autocrlf=false", "add", "-f", "--", *sorted(paths))
        git(self.root, "commit", "-q", "-m", "Mobile routing fixture")
        clone = self.base / "relocated"
        git(self.base, "clone", "-q", "--local", str(self.root), str(clone))
        self.root.rename(self.base / "offline")
        env = dict(os.environ, PYTHONPATH="", STUDIO_SOURCE=str(inheritance.SOURCE))
        def run(*args):
            output = subprocess.check_output([sys.executable, "-IB", *args], cwd=clone, env=env, timeout=60)
            return json.loads(output)
        doctor = run(SHIM, "doctor", "--timeout", "0.5")
        self.assertEqual(doctor["command"], "doctor")
        self.assertTrue({"adb", "xcodebuild"} <= doctor["tools"].keys())
        self.assertEqual(set(doctor["missing_tools"]), {k for k, v in doctor["tools"].items() if not v["available"]})
        plan = run("scripts/studio_orchestrator.py", "route-pipeline", "--pipeline", "mobile-game")
        self.assertEqual(len(plan["stages"]), 4)
        for stage in plan["stages"]:
            for role in ("owner_role", "independent_reviewer", "done_contract_grader"):
                self.assertTrue((clone / ".gemini/agents" / (stage[role] + ".md")).is_file(), stage[role])
            for name in stage["primary_skills"]:
                self.assertTrue((clone / ".agents/skills" / name / "SKILL.md").is_file(), name)
        self.assertEqual(git(clone, "status", "--porcelain"), "")
        if use_kit:
            inheritance.verify(clone)
            self.check_guard(clone)

    def check_guard(self, clone):
        command = [sys.executable, "-IB", "scripts/game_guard.py"]
        subprocess.run(command, cwd=clone, check=True)
        manifest = guard.read(clone, guard.MANIFEST)
        for name in (RULE, SHIM):
            original = (clone / name).read_bytes()
            (clone / name).unlink()
            missing = subprocess.run(command, cwd=clone, capture_output=True)
            self.assertNotEqual(missing.returncode, 0, name)
            (clone / name).write_bytes(original)
            altered = dict(manifest, files={key: digest for key, digest in manifest["files"].items() if key != name})
            inheritance._json(clone, guard.MANIFEST, altered)
            with self.assertRaises(ValueError):
                guard.check_install(clone, setup=True)
            inheritance._json(clone, guard.MANIFEST, manifest)
        store = guard.read(clone, STORE)
        store["app_store"]["subtitle"] = "An island adventure"
        inheritance._json(clone, STORE, store)
        subprocess.run(command, cwd=clone, check=True)
