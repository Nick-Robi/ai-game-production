import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import model_efficiency as models
from scripts import studio_curator as curator

ROOT = Path(__file__).resolve().parents[1]
ARGON = "gemini-4-argon"
CODEX = "gpt-5.3-codex"
HELIUM = "gemini-helium"
HYDROGEN = "gemini-4-hydrogen"
PAYLOAD = {
    "models": [
        {"name": f"models/{name}", "supportedGenerationMethods": ["generateContent"]}
        for name in (HELIUM, HYDROGEN, "gemini-incorrect", "gemini-helium-extra")
    ]
}


class CurrentModels(TestCase):
    def setUp(self):
        self.catalog = models.load_catalog(ROOT)

    def test_multimodal_routes(self):
        self.assertNotIn(ARGON, self.catalog["gemini_fallback_order"])
        retired = self.catalog["gemini_models"][ARGON]
        self.assertEqual(retired["status"], "deprecated")
        self.assertEqual(retired["replacement"], "gemini-4-carbon")
        for offered, expected in (
            ({ARGON, "gemini-4-carbon", "gemini-4-neon"}, "gemini-4-carbon"),
            ({ARGON, "gemini-4-neon"}, "gemini-4-neon"),
            ({ARGON, f"{ARGON}-001"}, "inherit"),
        ):
            with self.subTest(offered=offered):
                result = models.resolve_role_model("art_director", self.catalog, available_gemini=offered)
                self.assertEqual(result["advisory_gemini_model"], "gemini-4-carbon")
                self.assertEqual(result["selected_model"], expected)

    def test_deprecated_task_defaults_fail_audit(self):
        for key, retired in (("default_gemini_model", ARGON), ("fallback_gemini_model", ARGON), ("openai", CODEX)):
            with self.subTest(key=key):
                catalog = models.load_catalog(ROOT)
                profile = catalog["task_profiles"]["multimodal_visual_audio"]
                target = profile["swarm_alternatives"] if key == "openai" else profile
                target[key] = retired
                report = models.audit_model_efficiency(ROOT, catalog)
                self.assertFalse(report["valid"])
                self.assertTrue(any(retired in e and key in e for e in report["errors"]))
                sync = models.sync_agents_from_catalog(ROOT, catalog, pin_models=True)
                self.assertTrue(any("deprecated" in e for e in sync["errors"]))

    def test_deprecated_overrides_fail_closed(self):
        for provider in ("openai", "gemini", "claude"):
            for retired in (ARGON, CODEX, "models/" + ARGON):
                with self.subTest(provider=provider, model=retired), redirect_stderr(io.StringIO()) as error:
                    with redirect_stdout(io.StringIO()):
                        rc = models.main(["resolve", "--role", "ci_expert", "--provider", provider, "--model", retired])
                    self.assertEqual(rc, 2)
                    self.assertIn("deprecated", json.loads(error.getvalue())["error"])

    def test_cross_family_routes(self):
        for role in ("ci_expert", "level_designer"):
            rule = models.build_role_routing_map(self.catalog)[role]
            self.assertEqual(rule["swarm_alternatives"]["openai"], "gpt-6.2-sol")
            result = models.resolve_role_model(role, self.catalog, preferred_provider="openai")
            self.assertEqual(result["selected_model"], "gpt-6.2-sol")
        override = {"preferred_provider": "openai", "explicit_model": "gpt-5.4"}
        self.assertEqual(models.resolve_role_model("ci_expert", self.catalog, **override)["selected_model"], "gpt-5.4")
        restricted = models.resolve_role_model("ci_expert", self.catalog, prompt="Gemini only", **override)
        self.assertEqual(restricted["provider"], "gemini")
        bad_profile = {"swarm_alternatives": {"openai": CODEX}}
        with self.assertRaisesRegex(ValueError, "deprecated"):
            models.resolve_role_model("ci_expert", self.catalog, preferred_provider="openai", profile_meta=bad_profile)

    def test_available_role_defaults(self):
        available = {name for name, data in self.catalog["gemini_models"].items() if data["status"] == "active"}
        for task in self.catalog["task_profiles"].values():
            for role in task["roles"]:
                with self.subTest(role=role):
                    default = models.resolve_role_model(role, self.catalog)
                    self.assertEqual(default["selected_model"], "inherit")
                    result = models.resolve_role_model(role, self.catalog, available_gemini=available)
                    self.assertEqual(result["selected_model"], task["default_gemini_model"])

    def test_requested_tier_and_model_take_priority(self):
        available = {HELIUM, HYDROGEN, "gemini-4-neon", "gemini-3.8-flash"}
        for request, expected in (
            ({"capability_tier": "frontier_coding"}, "gemini-4-neon"),
            ({"explicit_model": HYDROGEN}, HYDROGEN),
            ({"profile_meta": {"model": HELIUM}}, HELIUM),
        ):
            result = models.resolve_role_model("ci_expert", self.catalog, available_gemini=available, **request)
            self.assertEqual(result["selected_model"], expected)

    def test_helium_discovery_and_pinning(self):
        self.assertEqual(models.extract_generate_content_gemini_models(PAYLOAD), [HYDROGEN, HELIUM])
        sync = models.sync_agents_from_catalog(ROOT, self.catalog, available_gemini={HELIUM, HYDROGEN}, pin_models=True)
        workhorse = next(d for d in sync["drifted"] if d["role_id"] == "level_designer")
        self.assertEqual(workhorse["expected_model"], HELIUM)
        self.assertEqual(workhorse["expected_fallback"], HYDROGEN)

    def test_standard_rates_per_million(self):
        rates = self.catalog["gemini_models"]
        for model, expected in (
            ("gemini-4-carbon", (4, 0.2, 20)),
            (HYDROGEN, (1.5, 0.075, 7.5)),
            (HELIUM, (1.5, 0.075, 7.5)),
        ):
            with self.subTest(model=model):
                amounts = tuple(rates[model][f"{kind}_usd_per_1m"] for kind in ("input", "cached_input", "output"))
                self.assertEqual(amounts, expected)

    def test_workhorse_availability(self):
        flash = "gemini-3.8-flash"
        for role, offered, expected in (
            ("level_designer", None, "inherit"),
            ("level_designer", {HELIUM, HYDROGEN, flash}, HELIUM),
            ("level_designer", {HYDROGEN, flash}, HYDROGEN),
            ("level_designer", {flash}, flash),
            ("ci_expert", {HELIUM, HYDROGEN, flash}, flash),
            ("localization_lead", {HELIUM, "gemini-3.5-flash-lite"}, "gemini-3.5-flash-lite"),
        ):
            with self.subTest(role=role, offered=offered):
                result = models.resolve_role_model(role, self.catalog, available_gemini=offered)
                self.assertEqual(result["selected_model"], expected)


class DiscoveryKeys(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name) / "available.json"
        self.args = ["sync-gemini", "--output", str(self.cache)]
        self.environment = {"GOOGLE_API_KEY": "synthetic-generic"}
        self.enterContext(patch.object(os, "environ", self.environment))
        self.enterContext(patch("urllib.request.urlopen", side_effect=AssertionError("Network access in offline test")))
        self.sync_fetch = self.enterContext(patch.object(models, "fetch_gemini_models_live", return_value=PAYLOAD))
        self.scan_fetch = self.enterContext(patch.object(curator, "fetch_gemini_models_live", return_value=PAYLOAD))
        self.enterContext(patch.object(curator, "validate_repository", return_value=[]))

    def test_missing_key_stops_explicit_sync(self):
        for key in (None, "   "):
            if key is not None:
                self.environment["GEMINI_API_KEY"] = key
            with redirect_stderr(io.StringIO()) as error, redirect_stdout(io.StringIO()):
                rc = models.main(self.args)
            self.sync_fetch.assert_not_called()
            self.assertEqual(rc, 2)
            message = json.loads(error.getvalue())["error"]
            self.assertIn("GEMINI_API_KEY", message)
            self.assertNotIn("GOOGLE_API_KEY", message)
            self.assertFalse(self.cache.exists())

    def test_missing_key_skips_optional_check(self):
        self.assertIsNone(curator.audit_agents(ROOT)["live_gemini_sync"])
        result = curator.audit_agents(ROOT, online=True)["live_gemini_sync"]
        self.scan_fetch.assert_not_called()
        self.assertFalse(result["checked"])
        self.assertNotIn("GOOGLE_API_KEY", result["reason"])

    def test_explicit_fixtures_are_offline(self):
        fixture = self.cache.with_name("fixture.json")
        fixture.write_text(json.dumps(PAYLOAD), encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(models.main([*self.args, "--mock-response", str(fixture)]), 0)
        self.assertEqual(json.loads(self.cache.read_text(encoding="utf-8"))["source"], "mock")
        report = curator.audit_agents(ROOT, online=True, mock_remotes={"gemini_api": PAYLOAD})
        self.assertTrue(report["live_gemini_sync"]["ok"])
        self.sync_fetch.assert_not_called()
        self.scan_fetch.assert_not_called()

    def test_only_assigned_key_is_used(self):
        self.environment["GEMINI_API_KEY"] = " synthetic-studio "
        with redirect_stdout(io.StringIO()):
            self.assertEqual(models.main(self.args), 0)
        self.assertTrue(curator.audit_agents(ROOT, online=True)["live_gemini_sync"]["ok"])
        for fetch in (self.sync_fetch, self.scan_fetch):
            fetch.assert_called_once()
            self.assertEqual(fetch.call_args.args[1], "synthetic-studio")
