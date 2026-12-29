import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import modular_cloth_motion as app


class Regression(unittest.TestCase):
    def test_dependency_keys(self):
        base = dict(float32_matmul_precision="highest", cuda_graph_names=app.REQUIRED_CUDA_GRAPHS,
                    weights_license="MIT")
        for deps, ok in (({"nedo_sim": "1.0"}, False), (["GPL-free base + GPL-3.0 plugin"], False),
                         (["GPL-free base"], True), ({"safe": ["AGPL-3.0"]}, False)):
            self.assertIs(app.validate_cleanroom_cuda_graph_config(dict(base, dependencies=deps))["valid"], ok)


if __name__ == "__main__":
    unittest.main()
