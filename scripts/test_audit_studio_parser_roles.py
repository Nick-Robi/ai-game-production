import sys
import unittest
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import repository_discovery as app


class Regression(unittest.TestCase):
    def test_help_free_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "cli.py").write_text(
                'import argparse\nroot = argparse.ArgumentParser(add_help=False)\nroot.add_argument("--real")\n'
                'common = argparse.ArgumentParser(add_help=False)\ncommon.add_argument("--child")\n'
                'subs = root.add_subparsers()\nsub = subs.add_parser("go", parents=[common])\n'
                'root.parse_args()\n'
            )
            commands, flags = app._discover_script_cli_specs(root)["cli.py"]
            self.assertEqual(flags, {"--real"})
            self.assertIn("--child", commands["go"])


if __name__ == "__main__":
    unittest.main()
