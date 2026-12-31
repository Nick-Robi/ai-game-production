import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import engine_smoke_runner as smoke


class SmokeEvidence(unittest.TestCase):
    def test_colliding_outputs(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(smoke, "_exec_subprocess") as run:
            root = Path(temp)
            evidence = root / "state"
            evidence.write_bytes(b"original")
            run.return_value = (0, "", "", [], 0)
            for first, second in (("state_out", "out_report"), ("screenshot_out", "out_report"),
                                  ("state_out", "screenshot_out")):
                outputs = {first: evidence, second: root / "nested/../state"}
                result = smoke.run_smoke("custom", root, cmd="dummy", **outputs)
                self.assertFalse(result["passed"])
                run.assert_not_called()
                self.assertEqual(evidence.read_bytes(), b"original")
            self.assertTrue(smoke.run_smoke("custom", root, cmd="dummy", out_report=root / "report")["passed"])
            run.assert_called_once()

    def test_normalized_output(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(smoke, "_exec_subprocess") as run:
            src, dst = Path(temp) / "source.glb", Path(temp) / "target.glb"
            src.write_bytes(b"input")
            dst.write_bytes(b"previous")
            run.return_value = (0, "", "", [], 0)
            self.assertFalse(smoke.normalize_glb(src, dst, "web")["passed"])
            for content in (b"", b"fresh"):
                def produce(*args):
                    dst.write_bytes(content)
                    return 0, "", "", [], 0
                run.side_effect = produce
                self.assertEqual(smoke.normalize_glb(src, dst, "web")["passed"], bool(content))


if __name__ == "__main__":
    unittest.main()
