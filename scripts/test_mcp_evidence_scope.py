from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts import mcp_reliability as mcp

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "studio/mcp_registry.json"


class McpEvidenceScope(TestCase):
    def setUp(self):
        self.history = Path(self.enterContext(TemporaryDirectory()))
        self.claim = ("verify-claim", "--claim", "scene_rw")

    def assert_scope(self, report, scope):
        self.assertIs(report.get("live_verified"), False)
        self.assertEqual(report.get("evidence_scope"), scope)

    def report(self, command, *args, scope, code=0):
        argv = [command, *args]
        if command != "history":
            argv.extend(["--registry", str(REGISTRY), "--today", "2026-12-26"])
        if command != "audit-registry":
            argv.extend(["--history-dir", str(self.history), "--server", "unity"])
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(mcp.main([*argv, "--format", "json"]), code)
        data = json.loads(output.getvalue())
        self.assert_scope(data, scope)
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(mcp.main([*argv, "--format", "markdown"]), code)
        self.assertIn(scope, output.getvalue())
        self.assertIn("live_verified=false", output.getvalue())
        return data

    def test_fixture_status_survives_archive_and_claim(self):
        card = self.report("run-scorecard", scope="mock_fixture")
        self.assertEqual(card["verdict"], "PASS")
        archived = json.loads(Path(card["archive_path"]).read_text(encoding="utf-8"))
        self.assert_scope(archived, "mock_fixture")
        history = self.report("history", scope="mock_fixture")
        self.assertEqual(history["count"], 2)
        for entry in history["scorecards"]:
            self.assert_scope(entry, "mock_fixture")
        claim = self.report(*self.claim, scope="mock_fixture", code=1)
        self.assertFalse(claim["allowed"])
        self.assertEqual(claim["verdict"], "FAIL")
        self.assertIn("production_evidence_required", claim["reasons"])

    def test_registry_and_missing_archive(self):
        self.assertTrue(self.report("audit-registry", scope="configuration_only")["valid"])
        self.assertEqual(self.report("history", scope="unverified_archive")["count"], 0)
        missing = self.report(*self.claim, scope="unverified_archive", code=1)
        self.assertIn("no_archived_scorecard", missing["reasons"])
        self.assertFalse(missing["allowed"])

    def test_legacy_and_untrusted_archives(self):
        base = {
            "server_id": "unity", "timestamp": "2026-12-25", "verdict": "PASS",
            "stages": {stage: {"passed": True} for stage in mcp.SCORECARD_STAGES},
        }
        legacy = dict(base, mock_mode="healthy")
        (self.history / "legacy.json").write_text(json.dumps(legacy), encoding="utf-8")
        legacy_claim = self.report(*self.claim, scope="mock_fixture", code=1)
        self.assertFalse(legacy_claim["allowed"])
        self.assertIn("production_evidence_required", legacy_claim["reasons"])
        for fields in (
            {}, {"mock_mode": "unknown"}, {"mock_mode": []},
            {"mock_mode": "healthy", "live_verified": True},
            {"mock_mode": "healthy", "evidence_scope": "live"},
        ):
            with self.subTest(fields=fields):
                forged = dict(base, timestamp="2026-12-26", **fields)
                path = self.history / "new.json"
                path.write_text(json.dumps(forged), encoding="utf-8")
                history = self.report("history", scope="unverified_archive")
                older, latest = history["scorecards"]
                self.assert_scope(older, "mock_fixture")
                self.assert_scope(latest, "unverified_archive")
                claim = self.report(*self.claim, scope="unverified_archive", code=1)
                self.assertFalse(claim["allowed"])
                self.assertEqual(claim["scorecard_path"], str(path))
                self.assertEqual(json.loads(path.read_text(encoding="utf-8")), forged)
        live = dict(
            base, timestamp="2026-12-26", evidence_kind="live", server_version="10.3.0",
            verified_capabilities=["scene_rw"],
        )
        (self.history / "new.json").write_text(json.dumps(live), encoding="utf-8")
        live_claim = self.report(*self.claim, scope="unverified_archive", code=0)
        self.assertTrue(live_claim["allowed"])
        self.assertEqual(live_claim["verdict"], "PASS")
