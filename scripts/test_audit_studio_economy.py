import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import economy_systems_harness as app


class Economy(unittest.TestCase):
    def test_spendability(self):
        def valid(amount, prices):
            return app.audit_economy_ruleset({"currency_bundles": [amount], "store_item_prices": prices})["valid"]
        self.assertFalse(valid(100001, [100002, 100003]))
        self.assertFalse(valid(100001, [60000, 60001]))
        self.assertTrue(valid(100002, [100002, 100003]))
        self.assertTrue(valid(120001, [60000, 60001]))
        self.assertTrue(valid(10**12 + 1, [3, 5]))
        self.assertFalse(valid(7, [4, 6]))
        for prices in ([3, 5], [4, 6, 9], [6, 10, 15]):
            possible = {0}
            for amount in range(1, 60):
                if any(amount - price in possible for price in prices):
                    possible.add(amount)
                self.assertEqual(valid(amount, prices), amount in possible)

    def test_pity_trials(self):
        spec = dict(base_rate=0.5, soft_pity_start=20, hard_pity=20)
        result = app.solve_markov_pity(**spec, monte_carlo_trials=10000, seed=30)
        self.assertGreater(result["monte_carlo"]["relative_error_pct"], 1.5)
        self.assertFalse(result["valid"])
        for count in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                app.solve_markov_pity(**spec, monte_carlo_trials=count)
            self.assertFalse(app.audit_economy_ruleset({"pity": dict(spec, monte_carlo_trials=count)})["valid"])
        self.assertTrue(app.audit_economy_ruleset({"pity": dict(spec, base_rate=1, monte_carlo_trials=1)})["valid"])

    def test_jump_inputs(self):
        timings = {"coyote_ms": 100, "jump_buffer_ms": 120}
        for key, value in (("gravity", 44), ("jump_velocity", -1)):
            self.assertFalse(app.audit_3cs_spec({key: value})["valid"])
            self.assertFalse(app.audit_3cs_spec({key: value, **timings})["valid"])
        self.assertTrue(app.audit_3cs_spec(timings)["valid"])
        self.assertTrue(app.audit_3cs_spec({"gravity": -20, "jump_velocity": 8})["valid"])

    def test_finite_actions(self):
        action = dict(active_ms=17, windup_ms=0, recovery_ms=0, cancel_open_ms=17)
        for key in action:
            for value in ("NaN", "Infinity", -1, None):
                result = app.audit_3cs_spec(dict(coyote_ms=100, jump_buffer_ms=120, actions=[{**action, key: value}]))
                self.assertFalse(result["valid"], key)
        self.assertTrue(app.audit_3cs_spec(dict(coyote_ms=100, jump_buffer_ms=120, actions=[action]))["valid"])

    def test_guaranteed_hit(self):
        self.assertEqual(app.compute_prd_constant(1)["max_dry_streak_n"], 1)
        self.assertGreater(app.compute_prd_constant(0.5)["max_dry_streak_n"], 1)


if __name__ == "__main__":
    unittest.main()
