import copy, json, shutil, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import game_guard, game_inheritance, new_game
from scripts.persistent_world_sim import (
    PersistentWorldSim, canonical_json, reconcile_snapshot_payload, sha256_canonical,
)

STUDIO = Path(__file__).resolve().parents[1]
BASE_BRIEF = {
    "title": "Harbor Watch", "slug": "harbor-watch", "seed": "Sail across a calm sea.", "genre": "Adventure",
    "engine": "godot", "mode": "hybrid_ai", "platforms": ["Windows"], "dimensions": "2d",
    "features": [], "scope": "One harbor", "art": "Hand-painted", "budget": "Zero",
}


def _run_chaos_cli(*args: str) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "-B", str(STUDIO / "scripts/persistent_world_chaos.py"), *args]
    return subprocess.run(cmd, cwd=STUDIO, capture_output=True, text=True, timeout=30, check=False)


class PersistentWorldTests(TestCase):
    def test_spatial_zone_resolution_and_non_finite_rejection(self) -> None:
        sim = PersistentWorldSim(border_x=100.0, halo_width=10.0)
        for x, zone in ((0.0, "zone-a"), (99.999, "zone-a"), (100.0, "zone-b"), (185.5, "zone-b")):
            self.assertEqual(sim.resolve_zone(x), zone)
        for x, ghosts in ((50.0, []), (89.9, []), (90.0, ["zone-b"]), (95.0, ["zone-b"]),
                          (100.0, ["zone-a"]), (110.0, ["zone-a"]), (110.1, [])):
            self.assertEqual(sim.border_ghost_zones(x), ghosts)
        for bad in (True, False, float("nan"), float("inf"), float("-inf"), "95.0", None):
            with self.subTest(bad=bad):
                for fn in (lambda b=bad: sim.resolve_zone(b), lambda b=bad: sim.border_ghost_zones(b),
                           lambda b=bad: sim.spawn_player("bad-p", x=b), lambda b=bad: PersistentWorldSim(border_x=b),
                           lambda b=bad: PersistentWorldSim(halo_width=b)):
                    with self.assertRaises(ValueError):
                        fn()
        with self.assertRaises(ValueError):
            PersistentWorldSim(halo_width=-0.5)

    def test_two_zone_cross_border_migration_and_preparing_lock(self) -> None:
        sim = PersistentWorldSim()
        spawn = sim.spawn_player("hero-1", x=96.0, initial_balance=120)
        self.assertEqual((spawn["ok"], spawn["owner_zone"], spawn["fencing_token"]), (True, "zone-a", 1))
        for tz, tx in (("zone-a", 97.0), ("zone-b", 95.0)):
            with self.assertRaises(ValueError):
                sim.begin_handoff("hero-1", from_zone="zone-a", to_zone=tz, fencing_token=1, target_x=tx)
        wrong_zone = sim.begin_handoff("hero-1", from_zone="zone-b", to_zone="zone-a", fencing_token=1, target_x=40.0)
        self.assertEqual((wrong_zone["ok"], wrong_zone["error"]), (False, "zone_not_owner"))
        prep = sim.begin_handoff("hero-1", from_zone="zone-a", to_zone="zone-b", fencing_token=1, target_x=106.0)
        self.assertEqual((prep["ok"], prep["old_token"], prep["pending_token"]), (True, 1, 2))
        self.assertEqual(sim.get_lease("hero-1")["state"], "PREPARING")
        blocked = sim.mutate_entity("hero-1", writer_zone="zone-a", fencing_token=1, op_id="op-prep", reward_amount=50)
        self.assertEqual((blocked["ok"], blocked["error"]), (False, "handoff_in_progress"))
        self.assertEqual(sim.export_state()["ledger_balances"]["player:hero-1"], 120)
        bad_target = sim.commit_handoff("hero-1", to_zone="zone-a", pending_token=2)
        self.assertEqual((bad_target["ok"], bad_target["error"]), (False, "handoff_target_mismatch"))
        bad_tok = sim.commit_handoff("hero-1", to_zone="zone-b", pending_token=1)
        self.assertEqual((bad_tok["ok"], bad_tok["error"]), (False, "stale_fencing_token"))
        commit = sim.commit_handoff("hero-1", to_zone="zone-b", pending_token=2)
        self.assertEqual((commit["ok"], commit["owner_zone"], commit["fencing_token"]), (True, "zone-b", 2))
        lease = sim.get_lease("hero-1")
        self.assertEqual((lease["owner_zone"], lease["fencing_token"], lease["state"]), ("zone-b", 2, "ACTIVE"))
        self.assertEqual(sim.export_state()["entities"]["hero-1"]["x"], 106.0)
        post = sim.mutate_entity("hero-1", writer_zone="zone-b", fencing_token=2, op_id="op-b1", reward_amount=30)
        self.assertEqual((post["ok"], post["balance"]), (True, 150))
        prep_back = sim.begin_handoff("hero-1", from_zone="zone-b", to_zone="zone-a", fencing_token=2, target_x=88.0)
        commit_back = sim.commit_handoff("hero-1", to_zone="zone-a", pending_token=prep_back["pending_token"])
        self.assertEqual((commit_back["ok"], commit_back["fencing_token"]), (True, 3))

    def test_stale_zone_zombie_write_rejected(self) -> None:
        with TemporaryDirectory(prefix="pw-zombie-") as tmp:
            sim = PersistentWorldSim(state_dir=Path(tmp))
            sim.spawn_player("player-1", x=95.0, initial_balance=100)
            sim.mutate_entity("player-1", writer_zone="zone-a", fencing_token=1, op_id="op-init",
                              reward_amount=50, world_object_updates={"shrine:dawn": "blessed"})
            sim.begin_handoff("player-1", from_zone="zone-a", to_zone="zone-b", fencing_token=1, target_x=108.0)
            sim.simulate_crash("zone-a")
            self.assertTrue(sim.recover_from_durable_store()["ok"])
            lease = sim.get_lease("player-1")
            self.assertEqual((lease["owner_zone"], lease["fencing_token"], lease["state"]), ("zone-b", 2, "ACTIVE"))
            wal_len = len(sim.export_state()["wal"])
            zombie = sim.mutate_entity("player-1", writer_zone="zone-a", fencing_token=1, op_id="op-zombie-1",
                                       new_x=12.0, reward_amount=999, world_object_updates={"shrine:dawn": "corrupted"})
            self.assertEqual((zombie["ok"], zombie["error"]), (False, "stale_fencing_token"))
            self.assertEqual((zombie["expected_token"], zombie["received_token"]), (2, 1))
            z_ho = sim.begin_handoff("player-1", from_zone="zone-a", to_zone="zone-b", fencing_token=1, target_x=112.0)
            self.assertEqual((z_ho["ok"], z_ho["error"]), (False, "stale_fencing_token"))
            state = sim.export_state()
            self.assertEqual((state["ledger_balances"]["player:player-1"], state["entities"]["player-1"]["x"]),
                             (150, 108.0))
            self.assertEqual((state["persistent_objects"], len(state["wal"])), ({"shrine:dawn": "blessed"}, wal_len))
            self.assertTrue(sim.reconcile_ledger()["ok"])

    def test_mid_handoff_crash_cold_wal_recovery_and_tamper_detection(self) -> None:
        with TemporaryDirectory(prefix="pw-wal-") as tmp:
            base_dir, live_dir = Path(tmp), Path(tmp) / "live"
            sim = PersistentWorldSim(state_dir=live_dir)
            sim.spawn_player("p1", x=94.0, initial_balance=100)
            sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-pre",
                              reward_amount=40, world_object_updates={"gate:harbor": "open", "npc:smith": "allied"})
            snap = sim.take_snapshot()
            self.assertEqual(((live_dir / "snapshot.json").is_file(), snap["last_seq"]), (True, 2))
            sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-tail-1",
                              reward_amount=35, world_object_updates={"chest:vault": "looted"})
            sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-tail-2",
                              spend_amount=15, world_object_updates={"boss:kraken": "slain"})
            sim.begin_handoff("p1", from_zone="zone-a", to_zone="zone-b", fencing_token=1, target_x=107.0)
            self.assertTrue(sim.simulate_crash("zone-a")["ok"])
            down = sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-down", reward_amount=10)
            self.assertEqual((down["ok"], down["error"]), (False, "node_crashed"))

            bad_snap_dir = base_dir / "bad_snap"
            shutil.copytree(live_dir, bad_snap_dir)
            snap_doc = json.loads((bad_snap_dir / "snapshot.json").read_text(encoding="utf-8"))
            snap_doc["ledger_balances"]["player:p1"] = 999999
            (bad_snap_dir / "snapshot.json").write_text(json.dumps(snap_doc), encoding="utf-8")
            snap_rec = PersistentWorldSim(state_dir=bad_snap_dir).recover_from_durable_store()
            self.assertEqual((snap_rec["ok"], snap_rec["error"]), (False, "snapshot_sha256_mismatch"))

            for name, idx, patch_fn, expected_err in (
                ("bad_wal", 2, lambda e: e["payload"].update({"new_x": 1.0}), "wal_entry_sha256_mismatch"),
                ("bad_chain", 1, lambda e: e.update({"prev_hash": "f" * 64}), "wal_prev_hash_mismatch"),
            ):
                target = base_dir / name
                shutil.copytree(live_dir, target)
                lines = (target / "wal.jsonl").read_text(encoding="utf-8").splitlines()
                entry = json.loads(lines[idx])
                patch_fn(entry)
                lines[idx] = json.dumps(entry)
                (target / "wal.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
                res = PersistentWorldSim(state_dir=target).recover_from_durable_store()
                self.assertFalse(res["ok"])
                self.assertIn(expected_err, res["error"])

            cold = PersistentWorldSim(state_dir=live_dir)
            rec = cold.recover_from_durable_store()
            self.assertEqual((rec["ok"], rec["replayed_entries"], rec["auto_committed_handoffs"]), (True, 3, ["p1"]))
            state, lease = cold.export_state(), cold.get_lease("p1")
            self.assertEqual((state["ledger_balances"]["player:p1"], state["entities"]["p1"]["x"]), (160, 107.0))
            self.assertEqual((lease["owner_zone"], lease["fencing_token"], lease["state"]), ("zone-b", 2, "ACTIVE"))
            self.assertEqual(state["persistent_objects"], {"gate:harbor": "open", "npc:smith": "allied",
                                                           "chest:vault": "looted", "boss:kraken": "slain"})
            dedup = cold.mutate_entity("p1", writer_zone="zone-b", fencing_token=2, op_id="op-tail-1",
                                       reward_amount=35, world_object_updates={"chest:vault": "looted"})
            self.assertEqual((dedup["ok"], dedup["deduplicated"], cold.export_state()["ledger_balances"]["player:p1"]),
                             (True, True, 160))
            self.assertTrue(cold.reconcile_ledger()["ok"])

    def test_reconnect_storm_idempotency_and_409_conflict(self) -> None:
        sim = PersistentWorldSim()
        sim.spawn_player("p1", x=40.0, initial_balance=100)
        sim.spawn_player("p2", x=45.0, initial_balance=100)
        first = sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-storm-1",
                                  reward_amount=40, world_object_updates={"quest:harbor": "complete"})
        self.assertEqual((first["ok"], first["deduplicated"], first["balance"]), (True, False, 140))
        entries_after_first = len(sim.export_state()["ledger_entries"])
        for _ in range(20):
            retry = sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-storm-1",
                                      reward_amount=40, world_object_updates={"quest:harbor": "complete"})
            self.assertEqual((retry["ok"], retry["deduplicated"], retry["balance"]), (True, True, 140))
        self.assertEqual(len(sim.export_state()["ledger_entries"]), entries_after_first)
        other = sim.mutate_entity("p2", writer_zone="zone-a", fencing_token=1, op_id="op-storm-1", reward_amount=40)
        self.assertEqual((other["ok"], other["deduplicated"], other["balance"]), (True, False, 140))
        conflict = sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-storm-1",
                                     reward_amount=999, world_object_updates={"quest:harbor": "complete"})
        self.assertEqual((conflict["ok"], conflict["error"], conflict["status_code"]),
                         (False, "idempotency_payload_conflict", 409))
        self.assertEqual((sim.export_state()["ledger_balances"]["player:p1"], sim.reconcile_ledger()["ok"]),
                         (140, True))

    def test_login_storm_throttling_and_party_intact_population_balance(self) -> None:
        sim = PersistentWorldSim(max_ccu_per_zone=100, login_bucket_capacity=20)
        thr = sim.throttle_reconnect_storm(100, burst_capacity=20)
        self.assertEqual((thr["ok"], thr["db_overload_prevented"], thr["admitted_immediately"],
                          thr["queued_with_backoff"]), (True, True, 20, 80))
        self.assertTrue(0 < thr["max_backoff_ms"] <= 30000)
        calm = sim.throttle_reconnect_storm(12, burst_capacity=20)
        self.assertEqual((calm["admitted_immediately"], calm["queued_with_backoff"], calm["max_backoff_ms"]),
                         (12, 0, 0))
        pop = sim.evaluate_population_balance(
            {"zone-a": 165, "zone-b": 35},
            party_groups=[{"party_id": "raid-alpha", "zone": "zone-a", "size": 30},
                          {"party_id": "party-beta", "zone": "zone-a", "size": 25}],
        )
        self.assertEqual((pop["ok"], pop["split_parties"], pop["overloaded_zones"]), (True, 0, ["zone-a"]))
        self.assertGreaterEqual(len(pop["overflow_shards"]), 1)
        self.assertEqual(sum(pop["balanced_loads"].values()), 200)
        self.assertTrue(all(load <= 100 for load in pop["balanced_loads"].values()))
        with self.assertRaises(ValueError):
            sim.evaluate_population_balance({"zone-a": 10},
                                            party_groups=[{"party_id": "oversized", "zone": "zone-a", "size": 20}])

    def test_double_entry_ledger_and_snapshot_reconciliation_fail_closed(self) -> None:
        sim = PersistentWorldSim()
        sim.spawn_player("p1", x=30.0, initial_balance=100)
        sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-1", reward_amount=50, spend_amount=20)
        rec = sim.reconcile_ledger()
        self.assertEqual((rec["ok"], rec["balanced"], rec["errors"], rec["total_debit"] == rec["total_credit"]),
                         (True, True, [], True))
        base = sim.export_state()
        self.assertTrue(reconcile_snapshot_payload(base)["ok"])

        def check_bad(mutator, *, keep_sha: bool = False, keep_wal: bool = False) -> dict:
            doc = copy.deepcopy(base)
            if not keep_sha:
                doc.pop("snapshot_sha256", None)
            if not keep_wal:
                doc.pop("wal", None)
            mutator(doc)
            out = reconcile_snapshot_payload(doc)
            self.assertEqual((out["ok"], out["balanced"]), (False, False))
            return out

        self.assertIn("snapshot_sha256_mismatch", check_bad(
            lambda d: d["persistent_objects"].update({"tamper": "x"}), keep_sha=True, keep_wal=True)["errors"])
        self.assertIn("debit_credit_total_mismatch", check_bad(
            lambda d: d["ledger_entries"][0].update({"credit": d["ledger_entries"][0]["debit"] + 5}))["errors"])
        for bad_val in (-1, True):
            res_bal = check_bad(lambda d, v=bad_val: d["ledger_balances"].update({"player:p1": v}))
            self.assertIn("bad_bal:player:p1", res_bal["errors"])
        self.assertIn("bad_dc:0", check_bad(
            lambda d: d["ledger_entries"][0].update({"debit": True, "credit": True}))["errors"])
        nan_err = check_bad(lambda d: d["entities"]["p1"].update({"x": float("nan")}))["error"]
        self.assertIn("invalid_json_payload", nan_err)
        deep: dict = {"leaf": 1}
        for _ in range(66):
            deep = {"nest": deep}
        self.assertIn("64", check_bad(lambda d: d["persistent_objects"].update({"deep": deep}))["error"])
        dup_tx = check_bad(lambda d: d["ledger_entries"].append(copy.deepcopy(d["ledger_entries"][0])))
        self.assertTrue(any("dup_tx:" in err for err in dup_tx["errors"]))
        bad_wal = check_bad(lambda d: d["wal"][0].update({"entry_sha256": "a" * 64}), keep_wal=True)
        self.assertIn("wal_entry_sha256_mismatch:1", bad_wal["errors"])

    def test_persistent_world_chaos_cli_json_and_fail_closed_reconcile(self) -> None:
        drill = _run_chaos_cli("run-drill", "--format", "json")
        self.assertEqual((drill.returncode, drill.stderr), (0, ""))
        drill_doc = json.loads(drill.stdout)
        self.assertEqual((drill_doc["verdict"], drill_doc["ok"]), ("PASS", True))
        self.assertEqual((drill_doc["rpo_acked_loss"], drill_doc["duplicated_rewards"]), (0, 0))
        self.assertEqual((drill_doc["zombie_writes_rejected"], drill_doc["conflict_409_rejected"]), (1, 1))
        self.assertTrue(all(drill_doc["assertions"].values()))

        self_test = _run_chaos_cli("reconcile", "--self-test", "--format", "json")
        self.assertEqual((self_test.returncode, self_test.stderr), (0, ""))
        st_doc = json.loads(self_test.stdout)
        self.assertEqual((st_doc["verdict"], st_doc["ok"], st_doc["mode"]), ("PASS", True, "self-test"))
        self.assertTrue(st_doc["reconciliation"]["balanced"])

        with TemporaryDirectory(prefix="pw-cli-bad-") as tmp:
            bad_path = Path(tmp) / "bad_ledger.json"
            bad_doc = copy.deepcopy(drill_doc["state_export"])
            bad_doc["ledger_balances"]["player:player-1"] = -25
            bad_doc["ledger_entries"][0]["credit"] += 50
            bad_path.write_text(json.dumps(bad_doc), encoding="utf-8")
            bad = _run_chaos_cli("reconcile", "--ledger-json", str(bad_path), "--format", "json")
            self.assertEqual((bad.returncode, bad.stderr), (1, ""))
            bad_out = json.loads(bad.stdout)
            self.assertEqual((bad_out["verdict"], bad_out["ok"], bool(bad_out["errors"])), ("FAIL", False, True))

    def test_p5_qa_defect_regressions(self) -> None:
        with TemporaryDirectory(prefix="pw-p5-qa-") as tmp:
            base, live = Path(tmp), Path(tmp) / "live"
            sim = PersistentWorldSim(state_dir=live)
            sim.spawn_player("p1", x=40.0, initial_balance=100, currency="gold")
            bad_cur = sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-gems",
                                        reward_amount=10, currency="gems")
            self.assertEqual((bad_cur["ok"], bad_cur["error"]), (False, "currency_mismatch"))
            res_op = sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="spawn:p1", reward_amount=25)
            self.assertEqual((res_op["ok"], res_op["error"]), (False, "reserved_op_id"))
            self.assertTrue(PersistentWorldSim(state_dir=live).recover_from_durable_store()["ok"])

            sim.mutate_entity("p1", writer_zone="zone-a", fencing_token=1, op_id="op-ok",
                              reward_amount=20, world_object_updates={"gate:1": "open"})
            self.assertGreater(sim.take_snapshot()["last_seq"], 0)
            exported = sim.export_state()

            cross = copy.deepcopy(exported)
            cross.pop("snapshot_sha256", None)
            cross.pop("wal", None)
            cross["ledger_entries"].append({
                "tx_id": "tx-000099", "op_id": "op-gems-spend", "kind": "spend", "account_id": "player:p1",
                "debit_account": "player:p1", "credit_account": "sink:gems", "currency": "gems",
                "debit": 10, "credit": 10, "amount": 10,
            })
            cross["ledger_balances"].update({"sink:gems": 10, "player:p1": 110})
            cross_rec = reconcile_snapshot_payload(cross)
            self.assertFalse(cross_rec["ok"])
            self.assertIn("negative_currency_balance:player:p1:gems", cross_rec["errors"])

            for patch_fn in (
                lambda d: d.update({"persistent_objects": {}}),
                lambda d: d.update({"entities": {}, "leases": {}, "ledger_entries": [], "ledger_balances": {}}),
            ):
                wiped = copy.deepcopy(exported)
                wiped.pop("snapshot_sha256", None)
                patch_fn(wiped)
                wiped_rec = reconcile_snapshot_payload(wiped)
                self.assertFalse(wiped_rec["ok"])
                self.assertTrue(any("wal_state_mismatch" in e for e in wiped_rec["errors"]), wiped_rec["errors"])

            mal = copy.deepcopy(exported)
            mal.pop("snapshot_sha256", None)
            mal["persistent_objects"] = ["not_a_dict"]
            mal_rec = reconcile_snapshot_payload(mal)
            self.assertFalse(mal_rec["ok"])
            self.assertTrue(any("invalid_state_schema" in e for e in mal_rec["errors"]), mal_rec["errors"])

            bad_sd = base / "bad_schema"
            shutil.copytree(live, bad_sd)
            bad_snap = json.loads((bad_sd / "snapshot.json").read_text(encoding="utf-8"))
            bad_snap.pop("snapshot_sha256", None)
            bad_snap["persistent_objects"] = ["not_a_dict"]
            bad_snap["snapshot_sha256"] = sha256_canonical(bad_snap)
            (bad_sd / "snapshot.json").write_text(canonical_json(bad_snap) + "\n", encoding="utf-8")
            sd_cli = _run_chaos_cli("reconcile", "--state-dir", str(bad_sd), "--format", "json")
            self.assertEqual((sd_cli.returncode, sd_cli.stderr), (1, ""))
            self.assertEqual(json.loads(sd_cli.stdout)["verdict"], "FAIL")

            trunc_sd = base / "trunc_wal"
            shutil.copytree(live, trunc_sd)
            (trunc_sd / "wal.jsonl").write_text("", encoding="utf-8")
            trunc_rec = PersistentWorldSim(state_dir=trunc_sd).recover_from_durable_store()
            self.assertEqual((trunc_rec["ok"], trunc_rec["error"]), (False, "wal_truncated_or_missing"))
            (trunc_sd / "wal.jsonl").unlink()
            miss_rec = PersistentWorldSim(state_dir=trunc_sd).recover_from_durable_store()
            self.assertEqual((miss_rec["ok"], miss_rec["error"]), (False, "wal_truncated_or_missing"))

            snap_bytes = (live / "snapshot.json").read_bytes()
            sim.simulate_crash("zone-a")
            crash_snap = sim.take_snapshot()
            self.assertEqual((crash_snap["ok"], crash_snap["error"]), (False, "zone_crashed"))
            self.assertEqual((live / "snapshot.json").read_bytes(), snap_bytes)

    def test_single_player_inherits_zero_persistent_world_overhead(self) -> None:
        sp_brief = dict(BASE_BRIEF, features=[])
        mp_brief = dict(BASE_BRIEF, features=["multiplayer"])
        pw_brief = dict(BASE_BRIEF, features=["persistent_world"])
        roles_sp, skills_sp = game_guard.selection(sp_brief)
        self.assertNotIn("persistent-world-engineer", skills_sp)
        self.assertTrue(roles_sp.isdisjoint({"netcode_backend_engineer", "account_engineer"}))
        roles_mp, skills_mp = game_guard.selection(mp_brief)
        self.assertNotIn("persistent-world-engineer", skills_mp)
        self.assertEqual(("netcode_backend_engineer" in roles_mp, "account_engineer" in roles_mp), (True, False))
        self.assertIn("persistent_world", new_game.CHOICES["features"])
        new_game.validate({**pw_brief, "owner": "Studio"})
        roles_pw, skills_pw = game_guard.selection(pw_brief)
        self.assertTrue({"netcode_backend_engineer", "account_engineer"} <= roles_pw)
        self.assertTrue({"persistent-world-engineer", "netcode-backend-engineer", "account-engineer"} <= skills_pw)
        pin = game_inheritance._revision()
        with TemporaryDirectory(prefix="pw-inherit-") as tmp:
            for label, brief in (("sp", sp_brief), ("mp", mp_brief)):
                root = Path(tmp) / label
                paths = game_inheritance._studio(root, brief, pin)
                self.assertFalse(any("persistent-world" in p or "persistent_world" in p for p in paths))
                self.assertFalse((root / ".agents/skills/persistent-world-engineer").exists())
