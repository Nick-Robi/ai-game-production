import sys
import unittest
from pathlib import Path
import json
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import game_bootstrap as app


class Regression(unittest.TestCase):
    def test_authorship(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            sub = root / "game/assets/provenance"
            sub.mkdir(parents=True)
            item = root / "sample"
            item.write_text("synthetic")
            record = dict(asset_id="example", path="sample", sha256=app.vp.sha256_file(item),
                          generator_model="material-maker-cli", c2pa_signed="false")
            shard = sub / "part.provenance.json"
            shard.write_text(json.dumps(record))
            self.assertFalse(app.merge_provenance(root, require_c2pa=True, dry_run=True)["valid"])
            ledger = root / "game/compliance/human_authorship_ledger.json"
            self.assertTrue(app.merge_provenance(root)["valid"])
            saved = json.loads((root / "game/assets/visual_provenance.json").read_text())
            self.assertIs(saved["records"][0]["c2pa_signed"], False)
            record["c2pa_signed"] = True
            for revision, actions, ok in (("stale", ["edit"], False), (record["sha256"], [" ", None], False),
                                          (record["sha256"], ["edit"], True)):
                entry = dict(record, sha256=revision, human_authorship_actions=actions)
                shard.write_text(json.dumps({"records": [record], "entries": [entry]}))
                self.assertTrue(app.merge_provenance(root, require_c2pa=True)["valid"])
                result = json.loads(ledger.read_text())["entries"][0]
                self.assertIs(result["copyrightable_human_selection_or_edit"], ok)
            shard.write_text(json.dumps({"records": [record, record]}))
            self.assertFalse(app.merge_provenance(root, dry_run=True)["valid"])


if __name__ == "__main__":
    unittest.main()
