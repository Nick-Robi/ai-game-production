import ast
import gc
import os
import weakref
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import repository_discovery as discovery


SCRIPT = (
    "from helpers import configure as options\n"
    "parser = ArgumentParser()\n"
    "parser.add_argument('--base')\n"
    "commands = parser.add_subparsers()\n"
    "run = commands.add_parser('run')\n"
    "options(run)\n"
)
HELPER = "def configure(run):\n    run.add_argument('--old')\n"


class DiscoveryPerformanceTests(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.base / "scripts"
        self.root.mkdir()
        self.script = self.root / "cli.py"
        self.helper = self.root / "helpers.py"
        self.script.write_text(SCRIPT, encoding="utf-8")
        self.helper.write_text(HELPER, encoding="utf-8")

    def specs(self):
        return discovery._discover_script_cli_specs(self.root)

    def test_equivalent_copies_parse_once(self):
        self.script.write_text(SCRIPT.replace("--base", "--unique"), encoding="utf-8")
        other = copytree(self.root, self.base / "copy")
        for name in ("test_skipped.py", "__init__.py"):
            (other / name).write_text(SCRIPT, encoding="utf-8")
        with patch.object(ast, "parse", wraps=ast.parse) as parse, patch.object(ast, "walk", wraps=ast.walk) as walk:
            original = self.specs()
            self.assertEqual(self.specs(), original)
            self.assertEqual(discovery._discover_script_cli_specs(other), original)
            self.assertEqual(parse.call_count, 2)
            self.assertEqual(walk.call_count, 0)

    def test_cache_releases_parsed_trees(self):
        self.script.write_text(SCRIPT.replace("--base", "--lifetime"), encoding="utf-8")
        parse = ast.parse
        references = []

        def track(*args, **kwargs):
            tree = parse(*args, **kwargs)
            references.extend(weakref.ref(node) for node in ast.walk(tree) if isinstance(node, (ast.Module, ast.stmt)))
            return tree

        with patch.object(ast, "parse", track):
            self.specs()
        gc.collect()
        self.assertTrue(references)
        self.assertFalse(any(ref() is not None for ref in references))

    def test_results_are_independent_at_every_level(self):
        result = self.specs()
        commands, top = result["cli.py"]
        commands["run"].clear()
        commands.clear()
        top.clear()
        result.clear()
        self.assertEqual(self.specs(), {"cli.py": ({"run": {"--old", "-h", "--help"}}, {"--base", "-h", "--help"})})

    def test_same_size_edits_with_restored_timestamps(self):
        other = copytree(self.root, self.base / "copy")
        original = self.specs()
        self.assertEqual(original["cli.py"][0]["run"], {"--old", "-h", "--help"})
        for path, source, old, new in (
            (self.helper, HELPER, "--old", "--new"),
            (self.script, SCRIPT, "--base", "--next"),
        ):
            before = path.stat()
            path.write_text(source.replace(old, new), encoding="utf-8")
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
            self.assertEqual(path.stat().st_size, before.st_size)
            self.assertEqual(path.stat().st_mtime_ns, before.st_mtime_ns)
            commands, top = self.specs()["cli.py"]
            self.assertEqual(commands["run"], {"--new", "-h", "--help"})
            self.assertEqual(top, {"--next" if path == self.script else "--base", "-h", "--help"})
            self.assertEqual(discovery._discover_script_cli_specs(other), original)

    def test_added_renamed_and_deleted_files(self):
        original = self.specs()
        moved = self.helper.rename(self.root / "moved.py")
        self.assertEqual(self.specs()["cli.py"][0]["run"], {"-h", "--help"})
        moved.rename(self.helper)
        self.assertEqual(self.specs(), original)
        self.helper.unlink()
        self.assertEqual(self.specs()["cli.py"][0]["run"], {"-h", "--help"})
        self.script.unlink()
        self.assertEqual(self.specs(), {})
        (self.root / "added.py").write_text(SCRIPT, encoding="utf-8")
        self.assertEqual(set(self.specs()), {"added.py"})

    def test_read_failure_does_not_return_last_good_specs(self):
        original = self.specs()
        with patch.object(Path, "open", side_effect=PermissionError):
            self.assertEqual(self.specs(), {})
        self.assertEqual(self.specs(), original)

    def test_syntax_errors_do_not_preserve_or_poison_results(self):
        original = self.specs()
        self.helper.write_text("def configure(", encoding="utf-8")
        self.assertEqual(self.specs()["cli.py"][0]["run"], {"-h", "--help"})
        self.script.write_text("parser = (", encoding="utf-8")
        self.assertEqual(self.specs(), {})
        self.script.write_text(SCRIPT, encoding="utf-8")
        self.helper.write_text(HELPER, encoding="utf-8")
        self.assertEqual(self.specs(), original)

    def test_nested_imports_preserve_breadth_first_alias_resolution(self):
        (self.root / "fallback.py").write_text(HELPER.replace("--old", "--fallback"), encoding="utf-8")
        self.script.write_text(
            "match mode:\n"
            "    case 'run':\n"
            "        from helpers import configure as options\n"
            "try:\n"
            "    from fallback import configure as options\n"
            "except ImportError:\n"
            "    pass\n"
            + SCRIPT.split("\n", 1)[1],
            encoding="utf-8",
        )
        self.assertEqual(self.specs()["cli.py"][0]["run"], {"--old", "-h", "--help"})

    def test_old_snapshots_are_evicted(self):
        original = self.specs()
        for index in range(8):
            self.helper.write_text(HELPER.replace("--old", f"--flag-{index}"), encoding="utf-8")
            self.assertIn(f"--flag-{index}", self.specs()["cli.py"][0]["run"])
        self.helper.write_text(HELPER, encoding="utf-8")
        with patch.object(ast, "parse", wraps=ast.parse) as parse:
            self.assertEqual(self.specs(), original)
            self.assertGreater(parse.call_count, 0)
