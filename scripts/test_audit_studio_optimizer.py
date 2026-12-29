import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import closed_loop_3d_driver as app


class Regression(unittest.TestCase):
    def test_cache_inputs(self):
        def build(params):
            return {}
        with TemporaryDirectory() as folder:
            view = dict(width=2, height=1, mm_per_px=1, mask=[1, 0], landmarks_2d=[])
            def key(**overrides):
                opts = dict(cache_dir=folder, target_views={"a": view})
                opts.update(overrides)
                with patch.object(app, "cache_lookup", side_effect=LookupError) as lookup:
                    with self.assertRaises(LookupError):
                        app.optimize_component("probe", build, [0], [(0, 1)], **opts)
                    return lookup.call_args.args[-1]
            initial = key()
            self.assertNotEqual(initial, key(target_views={"a": dict(view, mask=[0, 1])}))
            self.assertEqual(initial, key())
            for update in (dict(eval_views={"a": view}), dict(run_oracle_audit=False), dict(stagnation_window=8),
                           dict(stagnation_tol=0.03), dict(early_stop_chamfer_mm=0.1), dict(builder_version="v2")):
                self.assertNotEqual(initial, key(**update))

    def test_best_candidate(self):
        view = dict(width=1, height=1, mm_per_px=1, mask=[True], landmarks_2d=[])
        count = iter(range(200))
        def score(*args):
            generation, candidate = divmod(next(count), 16)
            loss = 1 / (generation + 1) + candidate * 0.001
            return dict(loss=loss, chamfer_mm=5 if candidate == 0 else 0, cos_normal_deg=0)
        with patch.object(app, "_score_view_pair", side_effect=score), patch.object(app, "_view_spec_list"), \
                patch.object(app, "render_mesh_ortho_and_oblique", return_value={"a": view}), \
                patch.object(app, "verify_manifold_mesh", return_value={}), patch.object(app, "hash_canonical_mesh"):
            result = app.optimize_component("probe", lambda v: dict(vertices=[], faces=[]), [0], [(0, 1)],
                                            {"a": view}, max_gens=7, pop_size=16, run_oracle_audit=False)
        self.assertEqual(result["generations_run"], 7)


if __name__ == "__main__":
    unittest.main()
