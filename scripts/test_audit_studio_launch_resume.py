import sys
import unittest
from pathlib import Path
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import new_game as app


class Regression(unittest.TestCase):
    def test_safe_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            launch = app.Launch(Path(tmp) / "project", {})
            brief = dict(owner="Studio", slug="demo")
            with patch.object(app.shutil, "which", return_value=None):
                with self.assertRaisesRegex(ValueError, "Missing gh"):
                    launch.publish(brief)
            marker = launch.state["marker"]
            with patch.object(app, "run", side_effect=RuntimeError("unknown response")) as remote:
                with self.assertRaisesRegex(RuntimeError, "unknown response"):
                    launch.publish(brief)
                self.assertEqual(remote.call_args.args[3], "create")
                self.assertEqual(remote.call_args.args[-1], marker)
                with self.assertRaisesRegex(RuntimeError, "unknown response"):
                    launch.publish(brief)
                self.assertEqual(remote.call_args.args[3], "view")
            with patch.object(app, "run", return_value='{"visibility":"PUBLIC"}'), patch.object(app, "git") as git:
                with self.assertRaisesRegex(ValueError, "exact private"):
                    launch.publish(brief)
                git.assert_not_called()


if __name__ == "__main__":
    unittest.main()
