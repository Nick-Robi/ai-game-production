import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import mcp_reliability as app


class CapabilityClaimTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.server = dict(id="demo", status="ACTIVE", production_enabled=True, pinned_version="2.0")
        self.registry = dict(servers=[self.server])
        self.stages = {name: dict(passed=True, status="PASS") for name in app.SCORECARD_STAGES}
        self.card = dict(server_id="demo", stages=self.stages, timestamp="2026-12-01", verdict="PASS",
                         evidence_kind="live", server_version="2.0", verified_capabilities=["inspect"])

    def verify(self, **overrides):
        (self.folder / "card.json").write_text(json.dumps(dict(self.card, **overrides)), encoding="utf-8")
        return app.verify_claim("demo", "inspect", history_dir=self.folder, registry=self.registry, today="2026-12-02")

    def test_claim_binding(self):
        self.assertTrue(self.verify()["allowed"])
        cases = [
            ("production_evidence_required", dict(mock_mode="healthy")),
            ("production_evidence_required", dict(evidence_kind="mock")),
            ("production_evidence_required", dict(evidence_kind=None)),
            ("unverified_server_version", dict(server_version="2.01")),
            ("unverified_server_version", dict(server_version=None, registry_pin="2.0")),
            ("unverified_server_version", dict(registry_pin="1.0")),
            ("capability_not_verified", dict(verified_capabilities=["write"])),
            ("capability_not_verified", dict(verified_capabilities="inspect")),
        ]
        for reason, overrides in cases:
            with self.subTest(overrides=overrides):
                result = self.verify(**overrides)
                self.assertFalse(result["allowed"])
                self.assertIn(reason, result["reasons"])
        self.server["pinned_version"] = "unpinned"
        self.assertIn("unverified_server_version", self.verify(server_version="unpinned")["reasons"])

    def test_evidence_requires_all_stages_and_freshness(self):
        for name in self.stages:
            with self.subTest(name=name):
                altered = dict(self.stages)
                altered.pop(name)
                self.assertIn("stage_failed:" + name, self.verify(stages=altered)["reasons"])
                altered[name] = dict(passed=True, status="FAIL")
                self.assertFalse(self.verify(stages=altered)["allowed"])
        for stamp in ("2026-01-01", "2026-12-03", "invalid"):
            self.assertFalse(self.verify(timestamp=stamp)["allowed"])
        self.assertTrue(self.verify()["allowed"])

    def test_mock_archive_separates_pin_from_observed_version(self):
        with patch.object(app, "start_mock_server_process", side_effect=TimeoutError()):
            app.run_scorecard("demo", self.registry, history_dir=self.folder, today="2026-12-02")
        card, = app.list_history("demo", history_dir=self.folder)["scorecards"]
        self.assertEqual(card["verdict"], "HOLD")
        self.assertEqual(card["evidence_kind"], "mock")
        self.assertEqual(card["registry_pin"], "2.0")
        self.assertIsNone(card["server_version"])

    def test_cli_claim_is_specific(self):
        self.verify()
        reg = self.folder / "registry.json"
        reg.write_text(json.dumps(self.registry), encoding="utf-8")
        for claim, expected in (("inspect", 0), ("write", 1), ("", 1)):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = app.main(["verify-claim", "--registry", str(reg), "--server", "demo", "--claim", claim,
                                 "--history-dir", str(self.folder), "--today", "2026-12-02"])
            self.assertEqual(code, expected)
            self.assertEqual(json.loads(output.getvalue())["allowed"], expected == 0)


if __name__ == "__main__":
    unittest.main()
