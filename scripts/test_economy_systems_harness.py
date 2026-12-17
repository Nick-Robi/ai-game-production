import unittest

from scripts import economy_systems_harness as esh


class EconomySystemsHarnessTests(unittest.TestCase):
    def test_markov_pity_analytical_vs_monte_carlo_parity(self) -> None:
        res = esh.solve_markov_pity(base_rate=0.006, soft_pity_start=74, hard_pity=90, monte_carlo_trials=40000, seed=7)
        self.assertTrue(res["valid"], res)
        self.assertLessEqual(res["monte_carlo"]["max_observed_pull"], 90)
        self.assertLess(res["monte_carlo"]["relative_error_pct"], 1.5)
        self.assertGreater(res["consolidated_rate"], 0.014)
        self.assertLessEqual(res["quantiles"]["p99"], 90)

    def test_prd_constant_precision(self) -> None:
        res = esh.compute_prd_constant(0.25)
        self.assertAlmostEqual(res["achieved_probability"], 0.25, places=6)
        self.assertAlmostEqual(res["prd_constant_c"], 0.084744, places=4)
        self.assertEqual(res["max_dry_streak_n"], 12)

    def test_economy_audit_catches_arbitrage_walls_and_cpc_traps(self) -> None:
        good = {
            "drop_tables": [{"id": "chest_01", "entries": [{"item": "a", "probability": 0.7}, {"item": "b", "probability": 0.3}]}],
            "conversions": [
                {"from": "gold", "to": "ore", "rate": 0.5},
                {"from": "ore", "to": "gold", "rate": 1.8},
            ],
            "progression_tiers": [
                {"level": 1, "cost": 100, "income_per_session": 50},
                {"level": 2, "cost": 220, "income_per_session": 80},
            ],
            "projected_faucets": 1000,
            "projected_sinks": 990,
            "currency_bundles": [500, 1000],
            "store_item_prices": [500, 1000],
        }
        self.assertTrue(esh.audit_economy_ruleset(good)["valid"])

        bad = {
            "drop_tables": [{"id": "broken", "entries": [{"item": "a", "probability": 0.6}, {"item": "b", "probability": 0.6}]}],
            "conversions": [
                {"from": "gold", "to": "ore", "rate": 0.5},
                {"from": "ore", "to": "gold", "rate": 2.5},
            ],
            "progression_tiers": [
                {"level": 1, "cost": 100, "income_per_session": 50},
                {"level": 2, "cost": 1000, "income_per_session": 50},
            ],
            "projected_faucets": 1000,
            "projected_sinks": 400,
            "currency_bundles": [1150],
            "store_item_prices": [500, 1000],
        }
        res = esh.audit_economy_ruleset(bad)
        self.assertFalse(res["valid"])
        joined = "\n".join(res["errors"])
        self.assertIn("probability mass", joined)
        self.assertIn("arbitrage loop", joined)
        self.assertIn("vertical progression wall", joined)
        self.assertIn("Sink/Faucet ratio", joined)
        self.assertIn("leftover-currency trap", joined)

    def test_3cs_fixed_tick_audit(self) -> None:
        good_3cs = {
            "fixed_tick_hz": 60,
            "coyote_ms": 100,
            "jump_buffer_ms": 120,
            "actions": [{"name": "light_slash", "windup_ms": 83.3, "active_ms": 50.0, "recovery_ms": 150.0, "cancel_open_ms": 200.0}],
            "aggression_tokens": {"pool_cap": 3, "enemy_token_costs": [1, 1, 2, 1]},
        }
        self.assertTrue(esh.audit_3cs_spec(good_3cs)["valid"])

        bad_3cs = {
            "fixed_tick_hz": 60,
            "coyote_ms": 20,
            "jump_buffer_ms": 250,
            "actions": [{"name": "one_frame_bug", "windup_ms": 50, "active_ms": 5.0, "recovery_ms": 50, "cancel_open_ms": 500}],
        }
        res = esh.audit_3cs_spec(bad_3cs)
        self.assertFalse(res["valid"])
        self.assertEqual(len(res["errors"]), 4)

    def test_cpc_multi_item_bundle_and_real_aggression_token_failures(self) -> None:
        ok_multi = {
            "currency_bundles": [350, 500],
            "store_item_prices": [100, 250],
        }
        self.assertTrue(esh.audit_economy_ruleset(ok_multi)["valid"])

        bad_multi = {
            "currency_bundles": [550],
            "store_item_prices": [200, 400],
        }
        self.assertFalse(esh.audit_economy_ruleset(bad_multi)["valid"])

        bad_tokens = {
            "fixed_tick_hz": 60,
            "coyote_ms": 100,
            "jump_buffer_ms": 120,
            "actions": [],
            "aggression_tokens": {
                "pool_cap": 3,
                "enemy_token_costs": [1, 4],
                "concurrent_grants": [2, 2],
            },
        }
        tok_res = esh.audit_3cs_spec(bad_tokens)
        self.assertFalse(tok_res["valid"])
        joined = "\n".join(tok_res["errors"])
        self.assertIn("permanently starved", joined)
        self.assertIn("sum(concurrent_grants)=4 > pool_cap=3", joined)

    def test_3cs_fixed_hz_alias_hitstop_ceiling_and_jump_apex_invariance(self) -> None:
        good_phys = {
            "fixed_hz": 60,
            "coyote_ms": 100,
            "jump_buffer_ms": 120,
            "hitstop_ms": 80,
            "jump_velocity": 8.0,
            "gravity": -20.0,
            "fixed_timestep": True,
            "render_rates_hz": [30, 60, 120],
        }
        res_ok = esh.audit_3cs_spec(good_phys)
        self.assertTrue(res_ok["valid"], res_ok["errors"])
        self.assertEqual(res_ok["schema_version"], "1.0.0")
        self.assertAlmostEqual(res_ok["jump_apex_m"], 1.6, delta=0.05)
        self.assertLessEqual(res_ok["max_apex_drift_pct"], 2.0)
        self.assertEqual(set(res_ok["apex_by_hz"].keys()), {"30", "60", "120"})

        bad_phys = dict(good_phys)
        bad_phys["fixed_timestep"] = False
        bad_phys["hitstop_ms"] = 260
        res_bad = esh.audit_3cs_spec(bad_phys)
        self.assertFalse(res_bad["valid"])
        self.assertGreater(res_bad["max_apex_drift_pct"], 2.0)
        joined = "\n".join(res_bad["errors"])
        self.assertIn("fixed_timestep=False", joined)
        self.assertIn("drift", joined)
        self.assertIn("hitstop_ms", joined)

    def test_soft_pity_step_drop_weights_items_arbitrage_and_inline_pity(self) -> None:
        sp_res = esh.solve_markov_pity(
            base_rate=0.006,
            soft_pity_start=74,
            hard_pity=90,
            soft_pity_step=0.06,
            monte_carlo_trials=30000,
            seed=9,
        )
        self.assertTrue(sp_res["valid"], sp_res)
        self.assertAlmostEqual(sp_res["expected_pulls"], 62.3, delta=0.5)
        self.assertEqual(sp_res["schema_version"], "1.0.0")

        good_doc = {
            "drop_weights": {"common": 0.70, "rare": 0.25, "epic": 0.05},
            "items": [{"name": "iron_sword", "buy_cost": 100, "salvage_value": 40}],
            "base_rate": 0.02,
            "soft_pity_start": 40,
            "hard_pity": 50,
            "soft_pity_step": 0.08,
        }
        g_res = esh.audit_economy_ruleset(good_doc)
        self.assertTrue(g_res["valid"], g_res["errors"])
        self.assertEqual(g_res["schema_version"], "1.0.0")
        self.assertIn("expected_pulls", g_res)
        self.assertIn("analytical_expected_pulls", g_res)
        self.assertIn("mc_mean", g_res)

        bad_doc = {
            "drop_weights": {"common": 0.70, "rare": 0.50},
            "items": [{"name": "infinite_gold_dagger", "buy_cost": 100, "salvage_value": 120}],
        }
        b_res = esh.audit_economy_ruleset(bad_doc)
        self.assertFalse(b_res["valid"])
        b_join = "\n".join(b_res["errors"])
        self.assertIn("drop_weights", b_join)
        self.assertIn("salvage arbitrage", b_join)

        nan_eco = esh.audit_economy_ruleset({
            "drop_tables": [{"id": "nan_tbl", "entries": [{"item": "a", "probability": float("nan")}]}],
            "items": [{"name": "nan_item", "buy_cost": float("nan"), "salvage_value": 100}],
        })
        self.assertFalse(nan_eco["valid"])
        self.assertEqual(len(nan_eco["errors"]), 2)

        str_false_3cs = esh.audit_3cs_spec({
            "fixed_hz": 60,
            "coyote_ms": 100,
            "jump_buffer_ms": 120,
            "hitstop_ms": float("nan"),
            "jump_velocity": 8.0,
            "gravity": -20.0,
            "fixed_timestep": "false",
        })
        self.assertFalse(str_false_3cs["valid"])
        self.assertIs(str_false_3cs["fixed_timestep"], False)
        self.assertIn("hitstop_ms", "\n".join(str_false_3cs["errors"]))


if __name__ == "__main__":
    unittest.main()
