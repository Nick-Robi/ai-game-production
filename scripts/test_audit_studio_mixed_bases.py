import sys
import unittest
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import migrate_garments_to_base as app


class Regression(unittest.TestCase):
    def test_mixed_bases(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {"bpy": Mock()}):
            root = Path(tmp)
            model = root / "base.blend"
            data = root / "base.json"
            data.write_text('{"base_version":"1.0.1", "json":true}')
            for old, new in [(model, data), (data, model)]:
                with patch.object(app, "_extract_blender_base_payload", side_effect=lambda _: {}) as extract, \
                     patch.object(app, "migrate_garment_to_base_version") as migrate:
                    app.migrate_garment_between_blends({}, old, new, out_dir=root)
                    extract.assert_called_once_with(model.resolve())
                    self.assertEqual(migrate.call_args.args[1 if old == data else 2], dict(base_version="1.0.1", json=True))


if __name__ == "__main__":
    unittest.main()
