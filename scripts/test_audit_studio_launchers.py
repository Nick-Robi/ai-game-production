import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import game_inheritance as app


class Regression(unittest.TestCase):
    def test_pinned_launchers(self):
        pin = "a" * 40
        names = ("game_catalog", "game_guard", "vocab_hook", "vocab_guards", "vocab_retrieval", "vocab_matcher")
        targets = ["studio_orchestrator", *names[1:]]
        snapshot = {f"scripts/{name}.py": f"pinned={name!r}\n".encode() for name in names}
        with TemporaryDirectory() as temp, patch.object(app.game_guard, "selection", return_value=(set(), set())), \
                patch.object(app.game_guard, "is_mobile", return_value=False), \
                patch.object(app.game_catalog, "snapshot", return_value=snapshot) as fetch:
            root = Path(temp)
            app._studio(root, {"engine": "web", "dimensions": "2d"}, pin)
            for name, target in zip(names, targets):
                self.assertEqual((root / f"scripts/{target}.py").read_text(), f"pinned={name!r}\n")
            fetch.assert_called_once()
            self.assertEqual(fetch.call_args.args[1], pin)
            self.assertTrue(snapshot.keys() <= set(fetch.call_args.args[2]))


if __name__ == "__main__":
    unittest.main()
