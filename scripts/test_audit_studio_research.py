import sys
import unittest
from pathlib import Path
import datetime as dt
import json
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import research_tracker as app


class Regression(unittest.TestCase):
    def test_adoption(self):
        entry = dict(id="sample", adoption_status="ADOPTED", published_date="2026-12-25",
                     primary_url="https://example.invalid", commercial_weights_available=True,
                     safe_weight_format_verified=True)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / app.LEDGER_RELPATH
            path.parent.mkdir()
            window = {"start_date": "2026-12-24", "end_date": "2026-12-26"}
            for boundary, terms, allowed in ((" non_commercial ", "MIT", False), ("", "MIT", False),
                                             ("ok", " ", False), ("ok", 1, False), ("ok", "MIT", True)):
                entry.update(license_boundary=boundary, spdx_or_terms=terms)
                path.write_text(json.dumps(dict(entries=[entry], research_window=window)))
                self.assertIs(app.check_adoption(root, "sample")["allowed_for_production"], allowed)
                self.assertIs(app.audit_research_ledger(root, today=dt.date(2026, 12, 26))["valid"], allowed)

    def test_utc(self):
        parse = app._parse_iso_utc_date
        self.assertEqual(parse("2026-12-26T23:30:00-05:00"), dt.date(2026, 12, 27))
        self.assertEqual(parse("2026-12-26T00:30:00+03:00"), dt.date(2026, 12, 25))
        self.assertEqual(parse("2026-12-26T00:30:00Z"), dt.date(2026, 12, 26))
        self.assertIsNone(parse("2026-12-26"))


if __name__ == "__main__":
    unittest.main()
