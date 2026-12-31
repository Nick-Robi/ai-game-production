import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import character_retopo_guards as app


class Regression(unittest.TestCase):
    def test_formats(self):
        for path in ("data", "data.h5", "data.pkl", "data.gguf.exe"):
            self.assertTrue(app.check_weight_path_safety([path]))
        self.assertFalse(app.check_weight_path_safety(["a.ONNX", "b.gguf", "c.safetensors"]))


if __name__ == "__main__":
    unittest.main()
