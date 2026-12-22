import ast
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import game_catalog as catalog
from scripts import game_guard as guard
from scripts import game_inheritance as inheritance


BRIEF = {
    "title": "Paper Sky", "slug": "paper-sky", "seed": "Fly over an archipelago.", "genre": "Puzzle",
    "engine": "godot", "mode": "human_only", "platforms": ["Windows", "Linux"], "dimensions": "2d",
    "features": ["multiplayer", "narrative"], "scope": "One island", "art": "Papier mâché", "budget": "No spend",
}
KIT = os.environ.get("REHAB_KIT_DIR")


def git(root: Path, *args: str) -> str:
    command = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", *args]
    return subprocess.check_output(command, cwd=root, text=True).strip()


class GameInheritanceTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="games with spaces ")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "game source"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "setup")

    def test_modes_and_fresh_destination(self):
        with self.assertRaisesRegex(ValueError, "brief fields"):
            inheritance.install(self.root, dict(BRIEF, token="unapproved"))
        with self.assertRaisesRegex(ValueError, "mode"):
            inheritance.install(self.root, dict(BRIEF, mode="unknown"))
        (self.root / ".env").write_text("private", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "empty"):
            inheritance.install(self.root, BRIEF)
        self.assertEqual((self.root / ".env").read_text(), "private")

    def test_portable_selection_and_production(self):
        expected = {
            "godot": ("godot", "godot-gdscript-headless-testing", "game/project.godot"),
            "unity": ("unity", "unity-csharp-scripting", "game/Assets/Scripts/MetricGymController.cs"),
            "web": ("threejs", "web-threejs-vite-game", "game/web/main.js"),
            "unreal": ("unreal", "unreal-cpp-gameplay", "game/src/sim_tick.py"),
            "custom": ("general", "game-data-architecture", "game/src/sim_tick.py"),
        }
        for engine, (preset, skill, entry) in expected.items():
            with self.subTest(engine=engine):
                root = self.base / engine
                brief = dict(BRIEF, engine=engine)
                self.assertEqual(guard.ENGINES[engine][0], preset)
                paths = inheritance._studio(root, brief, inheritance._revision())
                self.assertIn(f".agents/skills/{skill}/SKILL.md", paths)
                self.assertIn(".agents/skills/2d-art-animation-specialist/SKILL.md", paths)
                self.assertNotIn(".agents/skills/3d-model-design/SKILL.md", paths)
                self.assertFalse(any(name.startswith("scripts/character_studio/") for name in paths))
                self.assertIn(".gemini/agents/narrative_designer.md", paths)
                self.assertIn(".gemini/agents/netcode_backend_engineer.md", paths)
                self.assertNotIn(".gemini/agents/gameplay_ai_pcg_engineer.md", paths)
                self.assertIn(entry, inheritance._initialize(root, brief))
                guard.check_brief(root, brief)
                for key in BRIEF:
                    with self.assertRaises(ValueError):
                        guard.check_brief(root, {**brief, key: "changed"})

    def test_player_language_and_art_reviews_survive_install(self):
        pin = inheritance._revision()
        paths = inheritance._studio(self.root, dict(BRIEF, dimensions="3d"), pin)
        inheritance._json(self.root, guard.MANIFEST, {"studio": {"sha": pin}})
        for name in ("3d-model-design", "3d-rigging-animation"):
            folder = f".agents/skills/{name}"
            self.assertIn(f"{folder}/references/character-review.md", paths)
            self.assertLessEqual((self.root / folder / "SKILL.md").stat().st_size, 24000)
        self.assertIn(".agents/skills/3d-model-design/references/export-presets-and-prompt.md", paths)
        for role in ("character_artist", "technical_artist", "technical_animator", "gameplay_animator"):
            self.assertIn(f".gemini/agents/{role}.md", paths)
        git(self.root, "config", "--local", "studio.source", str(inheritance.SOURCE))
        env = dict(os.environ, PYTHONPATH="", PYTHONUTF8="1")
        env.pop("STUDIO_SOURCE", None)
        def call(*args):
            return json.loads(subprocess.check_output([sys.executable, "-B", *args], cwd=self.root, env=env))
        self.assertTrue(inheritance.REVIEW_FILES <= paths)
        self.assertFalse(any(path.endswith("_probe.py") for path in paths))
        help_text = subprocess.check_output([sys.executable, "-IB", "scripts/character_studio/review.py", "--help"],
                                            cwd=self.root, env=env)
        self.assertIn(b"watch,compare,guide,rig", help_text)
        packet = call("scripts/character_art.py", "--template")
        self.assertEqual(len(packet["stages"]), 12)
        plan = call("scripts/studio_orchestrator.py", "route", "--prompt", "My boots keep sliding down steps")
        self.assertIn("technical_animator", {r["role_id"] for r in plan["assignments"]})
        self.assertIn("foot planting", plan["game_knowledge"][0]["term"])

    def test_portable_route_from_local_studio_mirror(self):
        pin = inheritance._revision()
        inheritance._studio(self.root, BRIEF, pin)
        inheritance._initialize(self.root, BRIEF)
        mirror = self.base / "studio copy"
        git(self.base, "clone", "-q", "--bare", "--local", "--no-hardlinks", str(inheritance.SOURCE), str(mirror))
        env = dict(os.environ, STUDIO_SOURCE=str(mirror), PYTHONUTF8="1")
        env.pop("PYTHONPATH", None)
        command = [sys.executable, "-IB", "scripts/studio_orchestrator.py", "route", "--prompt", "Plan discovery", "--milestone", "M0"]
        for revision in (pin, "0" * 40):
            inheritance._json(self.root, guard.MANIFEST, {"studio": {"sha": revision}})
            result = subprocess.run(command, cwd=self.root, env=env, capture_output=True)
            if revision == pin:
                self.assertEqual(result.returncode, 0, result.stderr)
                route = json.loads(result.stdout)
                self.assertTrue(route["toolkit_on_demand"]["catalog_loaded"])
                self.assertTrue(route["assignments"])
            else:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"Studio pin unavailable", result.stderr)

    @skipUnless(KIT, "Real kit integration requires REHAB_KIT_DIR")
    def test_real_kit_inheritance(self):
        for engine, mode, dimensions in (("web", "hybrid_ai", "3d"), ("custom", "ai_first_autonomous", "3d"),
                                         ("godot", "human_only", "2d"), ("unity", "hybrid_ai", "2d"), ("unreal", "human_only", "3d")):
            with self.subTest(engine=engine):
                root = self.base / engine
                root.mkdir()
                git(root, "init", "-q", "-b", "setup")
                brief = dict(BRIEF, engine=engine, mode=mode, dimensions=dimensions,
                             features=["procedural"] if dimensions == "3d" else BRIEF["features"])
                paths = inheritance.install(root, brief)
                self.assertEqual(set(paths), {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and ".git" not in p.parts})
                self.assertIn(".github/workflows/verify-changes.yml", paths)
                self.assertIn(".claude/settings.json", paths)
                self.assertFalse(any(p.startswith("tools/") and not p.startswith("tools/rehab/") for p in paths))
                self.assertNotIn(str(self.base), (root / guard.MANIFEST).read_text())
                self.assertIn("guard_protected_paths", (root / ".gemini/settings.json").read_text())
                self.assertTrue(guard.read(root, ".rehab-lint.json")["game_prod"])
                self.assertEqual(guard.read(root, ".rehab-baseline.json")["fingerprints"], [])
                if dimensions == "3d":
                    self.assertIn(".agents/skills/3d-model-design/SKILL.md", paths)
                    self.assertIn(".gemini/agents/gameplay_ai_pcg_engineer.md", paths)
                    self.assertNotIn(".agents/skills/2d-art-animation-specialist/SKILL.md", paths)
                if engine == "custom":
                    self._prove_mutations(root)
                inheritance.verify(root)
                if engine == "web":
                    self._relocate(root, paths)

    def _prove_mutations(self, root: Path):
        guard_path = root / "tools/rehab/guard_protected_paths.py"
        backup = guard_path.rename(root / "saved")
        with self.assertRaisesRegex(ValueError, "guard_protected_paths"):
            inheritance.verify(root)
        backup.rename(guard_path)
        model = root / ".agents/skills/3d-model-design"
        swapped = model.rename(model.with_name("2d-art-animation-specialist"))
        with self.assertRaisesRegex(ValueError, "skill selection"):
            inheritance.verify(root)
        swapped.rename(model)
        fault = root / "game/src/defect.py"
        fault.write_text("from tools.rehab import anti_slop_lint\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "ARCH-002"):
            guard.lint(root)
        fault.unlink()

    def _relocate(self, root: Path, paths: list[str]):
        git(root, "-c", "core.autocrlf=false", "add", "--", *paths)
        git(root, "commit", "-q", "-m", "Game scaffold")
        clone = self.base / "relocated game"
        git(self.base, "clone", "--local", "-q", str(root), str(clone))
        root.rename(self.base / "offline")
        self.assertEqual(git(clone, "status", "--porcelain"), "")
        mirror = self.base / "moved studio"
        git(self.base, "clone", "--bare", "-q", "--local", "--no-hardlinks", str(inheritance.SOURCE), str(mirror))
        with patch.dict(os.environ, STUDIO_SOURCE=str(mirror), PYTHONPATH=""):
            inheritance.verify(clone)
        subprocess.run([sys.executable, "-IB", "scripts/game_guard.py"], cwd=clone, check=True)
        self.assertEqual(git(clone, "status", "--porcelain"), "")

    def test_game_catalog_modules_cover_internal_imports(self):
        listed = set(catalog.MODULES)
        scripts_dir = inheritance.SOURCE / "scripts"
        missing: list[str] = []
        for mod in catalog.MODULES:
            tree = ast.parse((scripts_dir / f"{mod}.py").read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    if node.module == "scripts":
                        for alias in node.names:
                            if (scripts_dir / f"{alias.name}.py").is_file() and alias.name not in listed:
                                missing.append(f"{mod} -> {alias.name}")
                    elif node.module.startswith("scripts."):
                        target = node.module.split(".", 2)[1]
                        if (scripts_dir / f"{target}.py").is_file() and target not in listed:
                            missing.append(f"{mod} -> {target}")
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.startswith("scripts."):
                            target = alias.name.split(".", 2)[1]
                            if (scripts_dir / f"{target}.py").is_file() and target not in listed:
                                missing.append(f"{mod} -> {target}")
        self.assertEqual(missing, [], f"game_catalog.MODULES missing transitive imports: {missing}")
