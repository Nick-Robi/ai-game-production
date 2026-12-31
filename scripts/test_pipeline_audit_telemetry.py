from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import telemetry_pipeline as api


from types import SimpleNamespace
import gzip
import uuid


class TelemetryAudit(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.events = {e["event_name"]: e for e in api.generate_synthetic_fixture(players=6)}

    def post(self, body, route="batch", encoding="identity"):
        state = api.CollectorState(self.root, "fake", "fake")
        handler = object.__new__(api._CollectorHandler)
        handler.server = SimpleNamespace(state=state)
        handler.rfile = io.BytesIO(body)
        handler.headers = {"Content-Length": str(len(body)), "Content-Encoding": encoding}
        handler.path = "/v1/telemetry/" + route
        event = next(iter(self.events.values()))
        claims = dict(sub=event["player_hash"], sid=event["session_id"], trust="c2s_attested", bld="abcd")
        with patch.object(api, "verify_session_token", return_value=claims), patch.object(handler, "_send_json") as send:
            handler.do_POST()
        return send.call_args.args

    def test_quarantine(self):
        ev = dict(next(iter(self.events.values())), platform="private-string")
        body = b"private-string\n" + json.dumps(ev).encode()
        status, result = self.post(body)
        self.assertEqual((status, result["quarantined"]), (202, 2))
        lines = next(self.root.rglob("bad_rows.jsonl")).read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(json.loads(line)["errors"] for line in lines))
        self.assertNotIn("private-string", "".join(lines))

    def test_retention(self):
        target = self.root / "fresh"
        with self.assertRaises(ValueError):
            api.apply_tombstone_and_compact(target, prune_older_than_days=-1)
        self.assertFalse(target.exists())
        api.apply_tombstone_and_compact(target, prune_older_than_days=0)
        self.assertTrue(target.exists())

    def test_utf8(self):
        for data, enc in [(b"\xff", "identity"), (gzip.compress(b"\xff"), "gzip")]:
            self.assertEqual(self.post(data, encoding=enc), (400, {"error": "invalid_utf8"}))
        self.assertEqual(self.post(b"bad", encoding="gzip")[1]["error"], "invalid_gzip")

    def test_envelope(self):
        ev = next(iter(self.events.values()))
        self.assertFalse(api.validate_event(ev))
        for key in ("platform", "engine", "consent_tier", "source_trust"):
            self.assertTrue(api.validate_event(dict(ev, **{key: []})))
        self.assertEqual(self.post(b"[]", "session")[0], 400)

    def test_measurements(self):
        for name, fields in [
            ("experiment.arm.outcome", ("pre_covariate_x", "post_metric_y", "expected_split")),
            ("level.spatial.sample", ("dwell_s", "tortuosity")),
        ]:
            ev = self.events[name]
            self.assertFalse(api.validate_event(ev))
            for key in fields:
                for value in (None, True, float("nan"), "5"):
                    self.assertTrue(api.validate_event(dict(ev, payload=dict(ev["payload"], **{key: value}))))
        ev = self.events["experiment.arm.outcome"]
        for value in (0, 1):
            self.assertTrue(api.validate_event(dict(ev, payload=dict(ev["payload"], expected_split=value))))

    def test_currency(self):
        ev = self.events["economy.ledger.mutation"]

        def ledger(currency, kind, ts, balance):
            data = dict(ev["payload"], currency_id=currency, flow_type=kind, amount=4, balance_after=balance)
            return dict(ev, payload=data, corrected_ts_ms=ts)

        rows = [ledger("a", "faucet", 3, 3), ledger("b", "sink", 2, 4)]
        self.assertEqual(len(api.analyze_events(rows)["canary_guardrails"]["breaches"]), 2)
        rows += [ledger("a", "sink", 1, 12), ledger("b", "faucet", 1, 11)]
        for events in (rows, rows[::-1]):
            report = api.analyze_events(events)
            self.assertEqual(report["economy_s2s"]["active_money_supply_m"], 7)
            self.assertFalse(report["canary_guardrails"]["breaches"])

    def test_ledger_uuid(self):
        ev = self.events["economy.ledger.mutation"]
        self.assertFalse(api.validate_event(ev))
        bad = dict(ev["payload"], txn_uuid_v7=str(uuid.uuid4()))
        self.assertTrue(api.validate_event(dict(ev, payload=bad)))
        for row in api.generate_synthetic_fixture(players=2):
            if row["event_name"] == "economy.ledger.mutation":
                self.assertEqual(uuid.UUID(row["payload"]["txn_uuid_v7"]).version, 7)

    def test_precision(self):
        self.assertFalse(api.benjamini_hochberg([0.050000004])[0]["reject_h0"])
        self.assertTrue(api.benjamini_hochberg([0.05])[0]["reject_h0"])
        self.assertEqual(len(api.kaplan_meier([(2, True), (2, False)])), 1)

    def test_guardrails(self):
        target = self.root / "rows.jsonl"
        with contextlib.redirect_stdout(io.StringIO()):
            for text in (None, "", "bad", "{}", "[]"):
                if text is not None:
                    target.write_text(text)
                self.assertEqual(api.main(["analyze", str(target), "--enforce-guardrails"]), 2)
            target.write_text(json.dumps(self.events["ftue.step.complete"]))
            self.assertEqual(api.main(["analyze", str(target), "--enforce-guardrails"]), 0)
            self.assertEqual(api.main(["analyze", str(target), "--emit-duckdb-sql"]), 0)
            generated = api.generate_synthetic_fixture()
            self.assertTrue(all(not api.validate_event(row) for row in generated))
            self.assertEqual(api.analyze_events(generated)["canary_guardrails"]["verdict"], "PROMOTE")
