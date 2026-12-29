import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import ai_asset_benchmark as app


class Regression(unittest.TestCase):
    def test_receipt_anchor(self):
        stage = app.CHARACTER_ART_STAGE_ORDER[0]
        doc = {"stages": [{"stage": stage, "digest": "a" * 64}], "receipt": "b" * 64}
        def verify():
            return app.verify_receipt(doc, [stage])
        self.assertFalse(verify()["valid"])
        doc["receipt_digest"] = app.compute_receipt_digest(doc)
        self.assertTrue(verify()["valid"])
        doc.pop("receipt_digest")
        doc["character"] = "sample"
        row = doc["stages"][0]
        row["hashes"] = {}
        row["digest"] = app.compute_receipt_digest([app.compute_receipt_digest("sample"), {"stage": stage}, {}])
        row["review"] = {"decision": "PASS", "digest": row["digest"]}
        self.assertFalse(verify()["valid"])
        doc["receipt"] = app.compute_receipt_digest([row["digest"], row["review"]])
        self.assertTrue(verify()["valid"])


if __name__ == "__main__":
    unittest.main()
