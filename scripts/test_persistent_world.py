#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import game_guard as gg
from scripts import persistent_world_chaos as pwc
from scripts import persistent_world_sim as pws


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = pwc.main(argv)
    return code, buf.getvalue()


class PersistentWorldTests(unittest.TestCase):
    def test_spatial_ownership_and_border_halo(self) -> None:
        self.assertEqual(pws.owner_zone_for_x(0.0), pws.ZONE_A)
        self.assertEqual(pws.owner_zone_for_x(99.99), pws.ZONE_A)
        self.assertEqual(pws.owner_zone_for_x(100.0), pws.ZONE_B)
        self.assertTrue(pws.is_in_border_halo(95.0))
        self.assertTrue(pws.is_in_border_halo(105.0))
        self.assertFalse(pws.is_in_border_halo(20.0))

    def test_stale_zone_zombie_write_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cluster = pws.PersistentWorldCluster(Path(td))
            old_lease = cluster.spawn_player("hero-1", x=40.0)
            self.assertEqual(old_lease.owner_zone, pws.ZONE_A)
            self.assertEqual(old_lease.fencing_token, 1)

            new_lease = cluster.handoff_entity("hero-1", 120.0)
            self.assertEqual(new_lease.owner_zone, pws.ZONE_B)
            self.assertEqual(new_lease.fencing_token, 2)

            with self.assertRaises(pws.StaleFencingTokenError):
                cluster.mutate_entity("hero-1", pws.ZONE_A, old_lease.fencing_token, "zombie-k1", gold_reward=100)

            with self.assertRaises(pws.StaleFencingTokenError):
                cluster.mutate_entity("hero-1", pws.ZONE_B, 1, "zombie-k2", gold_reward=100)

            ok = cluster.mutate_entity("hero-1", pws.ZONE_B, new_lease.fencing_token, "valid-k1", gold_reward=100)
            self.assertTrue(ok["applied"])
            self.assertFalse(ok["deduplicated"])
            self.assertEqual(cluster.state.balances["hero-1"], 100)

    def test_idempotency_deduplication_and_payload_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cluster = pws.PersistentWorldCluster(Path(td))
            lease = cluster.spawn_player("hero-2", x=10.0)
            r1 = cluster.mutate_entity("hero-2", lease.owner_zone, lease.fencing_token, "idem-1", gold_reward=75, add_item="potion")
            r2 = cluster.mutate_entity("hero-2", lease.owner_zone, lease.fencing_token, "idem-1", gold_reward=75, add_item="potion")
            self.assertFalse(r1["deduplicated"])
            self.assertTrue(r2["deduplicated"])
            self.assertEqual(cluster.state.balances["hero-2"], 75)
            self.assertEqual(cluster.state.entities["hero-2"]["inventory"], ["potion"])

            with self.assertRaises(pws.IdempotencyConflictError):
                cluster.mutate_entity("hero-2", lease.owner_zone, lease.fencing_token, "idem-1", gold_reward=999, add_item="potion")

    def test_mid_handoff_crash_wal_recovery_and_chaos_drill(self) -> None:
        rep = pwc.run_drill(seed=42, reconnect_burst=20, players=8)
        self.assertTrue(rep["passed"], rep)
        self.assertEqual(rep["verdict"], "PASS")
        self.assertGreaterEqual(rep["zombie_writes_rejected"], 2)
        self.assertEqual(rep["zombie_writes_accepted"], 0)
        self.assertEqual(rep["duplicated_rewards"], 0)
        self.assertEqual(rep["lost_acknowledged_writes"], 0)
        self.assertEqual(rep["rpo_events"], 0)
        self.assertTrue(rep["ledger_conservation"]["valid"])
        self.assertEqual(rep["ledger_conservation"]["total_debit"], rep["ledger_conservation"]["total_credit"])
        self.assertTrue(rep["population_balance"]["rebalance_triggered"])

    def test_reconcile_detects_duplicate_and_imbalance(self) -> None:
        bad_payload = {
            "initial_supply": 1000,
            "balances": {pws.TREASURY_ACCOUNT: 900, "p1": 200},
            "ledger": [
                {"debit_account": pws.TREASURY_ACCOUNT, "credit_account": "p1", "amount": 100, "idempotency_key": "k1"},
                {"debit_account": pws.TREASURY_ACCOUNT, "credit_account": "p1", "amount": 100, "idempotency_key": "k1"},
            ],
        }
        res = pwc.reconcile_world(bad_payload)
        self.assertFalse(res["passed"])
        self.assertIn("duplicate_idempotency_key:k1", res["errors"])
        self.assertTrue(any(e.startswith("supply_drift:") for e in res["errors"]))

    def test_single_player_inherits_zero_persistent_world_overhead(self) -> None:
        base_brief = {
            "title": "Solo Lantern",
            "slug": "solo-lantern",
            "seed": "Quiet puzzle island.",
            "genre": "Puzzle",
            "engine": "godot",
            "mode": "hybrid_ai",
            "platforms": ["Windows", "Linux"],
            "dimensions": "3d",
            "features": [],
            "scope": "Small",
            "art": "Painted",
            "budget": "$0",
        }
        sp_roles, sp_skills = gg.selection(base_brief)
        self.assertNotIn("persistent-world-engineer", sp_skills)
        self.assertNotIn("netcode_backend_engineer", sp_roles)
        self.assertNotIn("account_engineer", sp_roles)

        mp_roles, mp_skills = gg.selection({**base_brief, "features": ["multiplayer"]})
        self.assertIn("netcode_backend_engineer", mp_roles)
        self.assertNotIn("persistent-world-engineer", mp_skills)

        if "persistent_world" in gg.FEATURES:
            pw_roles, pw_skills = gg.selection({**base_brief, "features": ["persistent_world"]})
            self.assertIn("netcode_backend_engineer", pw_roles)
            self.assertIn("account_engineer", pw_roles)
            self.assertIn("persistent-world-engineer", pw_skills)

    def test_cli_subcommands_json_and_markdown(self) -> None:
        c1, o1 = _run_cli(["run-drill", "--seed", "7", "--reconnect-burst", "10", "--players", "4"])
        self.assertEqual(c1, 0, o1)
        self.assertTrue(json.loads(o1)["passed"])

        c2, o2 = _run_cli(["run-drill", "--seed", "7", "--reconnect-burst", "10", "--players", "4", "--format", "markdown"])
        self.assertEqual(c2, 0)
        self.assertIn("PASS", o2)

        with tempfile.TemporaryDirectory() as td:
            ledger_file = Path(td) / "ledger.json"
            ledger_file.write_text(
                json.dumps({
                    "initial_supply": 500,
                    "balances": {pws.TREASURY_ACCOUNT: 400, "p1": 100},
                    "ledger": [
                        {"debit_account": pws.TREASURY_ACCOUNT, "credit_account": "p1", "amount": 100, "idempotency_key": "k-ok"},
                    ],
                }),
                encoding="utf-8",
            )
            c3, o3 = _run_cli(["reconcile", "--ledger", str(ledger_file)])
            self.assertEqual(c3, 0, o3)
            self.assertTrue(json.loads(o3)["passed"])


if __name__ == "__main__":
    unittest.main()
