from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.mcp_fixtures import (
    DEFAULT_COLD_START_TIMEOUT,
    SCORECARD_STAGES,
    SUPPORTED_ENGINES,
    SYNTHETIC_HANG_TIMEOUT,
    create_disposable_fixture,
    probe_stdio_server,
    verify_fixture_disk_state,
)
from scripts.mcp_reliability import (
    audit_registry,
    evaluate_scorecard,
    list_history,
    load_registry,
    main,
    run_scorecard,
    verify_claim,
)

REGISTRY_PATH = ROOT / "studio" / "mcp_registry.json"


def _find(registry: dict[str, Any], server_id: str) -> dict[str, Any]:
    return next(s for s in registry["servers"] if s["id"] == server_id)


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(argv)
    return code, buf.getvalue()


class McpReliabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = load_registry(REGISTRY_PATH)

    def _clone(self) -> dict[str, Any]:
        return copy.deepcopy(self.registry)

    def _write_card(self, history_dir: Path, name: str, card: dict[str, Any]) -> Path:
        history_dir.mkdir(parents=True, exist_ok=True)
        path = history_dir / name
        path.write_text(json.dumps(card, indent=2) + "\n", encoding="utf-8")
        return path

    def test_audit_registry_live_valid_and_cooldown_warning(self) -> None:
        current = audit_registry(self.registry, repo_root=ROOT, today="2026-12-22")
        self.assertTrue(current["valid"], current["errors"])
        self.assertEqual(current["server_count"], 16)
        self.assertEqual(current["errors"], [])
        self.assertIn("cooldown_active:playwright", current["warnings"])
        for opt_in_id in ("desktop_computer_use", "open-capture"):
            srv = _find(self.registry, opt_in_id)
            self.assertEqual(srv["status"], "OPT_IN")
            self.assertFalse(srv["production_enabled"])
            self.assertTrue(srv["loopback_only"])

        after = audit_registry(self.registry, repo_root=ROOT, today="2026-12-25")
        self.assertTrue(after["valid"], after["errors"])
        self.assertEqual(after["errors"], [])
        self.assertNotIn("cooldown_active:playwright", after["warnings"])

    def test_audit_registry_rejects_unity_collapse_or_swap(self) -> None:
        collapsed = self._clone()
        _find(collapsed, "unity_rql")["vendor"] = "Coplay"
        res_collapsed = audit_registry(collapsed, today="2026-12-22")
        self.assertFalse(res_collapsed["valid"])
        self.assertIn("unity_identity_invalid:unity_rql", res_collapsed["errors"])
        self.assertIn("unity_split_collapsed", res_collapsed["errors"])

        swapped = self._clone()
        u, r = _find(swapped, "unity"), _find(swapped, "unity_rql")
        u["package"], r["package"] = r["package"], u["package"]
        res_swapped = audit_registry(swapped, today="2026-12-22")
        self.assertFalse(res_swapped["valid"])
        self.assertIn("unity_identity_invalid:unity", res_swapped["errors"])

        missing = self._clone()
        missing["servers"] = [s for s in missing["servers"] if s["id"] != "unity_rql"]
        res_missing = audit_registry(missing, today="2026-12-22")
        self.assertFalse(res_missing["valid"])
        self.assertIn("unity_split_missing_server", res_missing["errors"])

    def test_audit_registry_rejects_unreal_precedence_and_hold_violations(self) -> None:
        demoted = self._clone()
        ue = _find(demoted, "unreal_official")
        ue["tier"], ue["precedence"] = "fallback", 2
        res_demoted = audit_registry(demoted, today="2026-12-22")
        self.assertFalse(res_demoted["valid"])
        self.assertIn("unreal_official_precedence_invalid", res_demoted["errors"])

        gf_active = self._clone()
        gf = _find(gf_active, "gamefactory_3a")
        gf["status"], gf["production_enabled"] = "ACTIVE", True
        res_gf = audit_registry(gf_active, today="2026-12-22")
        self.assertFalse(res_gf["valid"])
        self.assertIn("gamefactory_hold_violation:gamefactory_3a", res_gf["errors"])

        for paid_id in ("meshy", "hi3d"):
            paid = self._clone()
            srv = _find(paid, paid_id)
            srv["status"], srv["production_enabled"] = "ACTIVE", True
            res_paid = audit_registry(paid, today="2026-12-22")
            self.assertFalse(res_paid["valid"])
            self.assertIn(f"paid_hold_violation:{paid_id}", res_paid["errors"])

        wildcard = self._clone()
        _find(wildcard, "unity_rql")["endpoint"] = "http://0.0.0.0:8080"
        res_wild = audit_registry(wildcard, today="2026-12-22")
        self.assertFalse(res_wild["valid"])
        self.assertIn("wildcard_bind_registry:unity_rql", res_wild["errors"])

    def test_audit_registry_checks_live_plugin_config_parity_and_wildcard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td)
            settings = fake_root / ".gemini" / "settings.json"
            settings.parent.mkdir(parents=True)
            settings.write_text(json.dumps({"mcpServers": {"rogue_srv": {"command": "echo"}}}), encoding="utf-8")
            plugin_cfg = fake_root / ".agents" / "plugins" / "bad" / "mcp_config.json"
            plugin_cfg.parent.mkdir(parents=True)
            plugin_cfg.write_text(json.dumps({"mcpServers": {"unity": {"url": "http://0.0.0.0:8080"}}}), encoding="utf-8")

            res = audit_registry(self.registry, repo_root=fake_root, today="2026-12-22")
            self.assertFalse(res["valid"])
            self.assertIn("unregistered_live_server:.gemini/settings.json:rogue_srv", res["errors"])
            self.assertIn("wildcard_bind_live_config:.agents/plugins/bad/mcp_config.json:unity", res["errors"])

    def test_disposable_fixtures_all_5_engines_and_verify_guards(self) -> None:
        self.assertEqual(len(SUPPORTED_ENGINES), 5)
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            for engine in SUPPORTED_ENGINES:
                fx = create_disposable_fixture(engine, base / engine)
                self.assertEqual(fx["engine"], engine)
                self.assertTrue(Path(fx["target_path"]).is_file())
                self.assertTrue(fx["initial_sha256"])

            with self.assertRaises(ValueError):
                create_disposable_fixture("cryengine", base / "cryengine")

            unity_fx = create_disposable_fixture("unity", base / "guard_unity")
            escape_file = base / "outside.json"
            escape_file.write_text('{"marker": "tok"}\n', encoding="utf-8")

            traversal = {**unity_fx, "target_path": str(Path(unity_fx["root"]) / ".." / "outside.json")}
            self.assertFalse(verify_fixture_disk_state(traversal, "tok")["verified"])

            outside = {**unity_fx, "target_path": str(escape_file)}
            self.assertFalse(verify_fixture_disk_state(outside, "tok")["verified"])

            target = Path(unity_fx["target_path"])
            target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            empty_tok = verify_fixture_disk_state(unity_fx, "")
            self.assertFalse(empty_tok["verified"])
            self.assertEqual(empty_tok["reason"], "empty expected token")

    def test_scorecard_healthy_all_8_stages_pass_and_archive(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            hist = Path(td)
            card = run_scorecard("unity", self.registry, mock_mode="healthy", history_dir=hist, today="2026-12-22")
            self.assertEqual(card["verdict"], "PASS")
            self.assertEqual(len(SCORECARD_STAGES), 8)
            self.assertEqual(set(card["stages"].keys()), set(SCORECARD_STAGES))
            self.assertTrue(card["stages"]["independent_verify"]["passed"])
            self.assertTrue(card["stages"]["crash_reconnect"]["passed"])
            self.assertTrue(card["stages"]["concurrent_isolation"]["passed"])
            self.assertGreater(card["metrics"]["approx_schema_tokens"], 0)
            self.assertIsNotNone(card["archive_path"])
            self.assertTrue(Path(card["archive_path"]).is_file())
            self.assertEqual(list_history("unity", history_dir=hist)["count"], 1)

    def test_scorecard_fake_ok_http_200_fails_independent_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            card = run_scorecard("unity", self.registry, mock_mode="fake_ok", history_dir=Path(td), today="2026-12-22")
            self.assertTrue(card["stages"]["fixture_write"]["passed"])
            self.assertFalse(card["stages"]["independent_verify"]["passed"])
            self.assertEqual(card["verdict"], "FAIL")

    def test_scorecard_negative_modes_schema_isolation_protocol_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            stale = run_scorecard("unity", self.registry, mock_mode="stale_schema", history_dir=base / "stale", today="2026-12-22")
            self.assertFalse(stale["stages"]["tool_discovery"]["passed"])
            self.assertEqual(stale["verdict"], "FAIL")

            leak = run_scorecard("unity", self.registry, mock_mode="cross_leak", history_dir=base / "leak", today="2026-12-22")
            self.assertFalse(leak["stages"]["concurrent_isolation"]["passed"])
            self.assertEqual(leak["verdict"], "FAIL")

            bad_proto = run_scorecard("unity", self.registry, mock_mode="bad_protocol", history_dir=base / "proto", today="2026-12-22")
            self.assertFalse(bad_proto["stages"]["cold_handshake"]["passed"])
            self.assertEqual(bad_proto["verdict"], "FAIL")

            timed_out = run_scorecard("unity", self.registry, mock_mode="timeout", timeout=0.5, history_dir=base / "timeout", today="2026-12-22")
            self.assertEqual(timed_out["stages"]["cold_handshake"]["status"], "HOLD")
            self.assertEqual(timed_out["verdict"], "HOLD")

    def _live_fixture(self, history: Path) -> dict[str, Any]:
        registry = self._clone()
        _find(registry, "unity")["pinned_version"] = "2.0"
        stages = {name: {"passed": True, "status": "PASS"} for name in SCORECARD_STAGES}
        stages["independent_verify"].update({"verified": True, "independent_readback_verified": True, "state_changed_as_expected": True})
        stages["metrics_cost"].update({"p50_ms": 1.2, "p95_ms": 3.4, "error_count": 0, "approx_schema_tokens": 120, "recovery_ms": 12.0})
        self._write_card(history, "live.json", {
            "server_id": "unity", "timestamp": "2026-12-20T00:00:00Z", "verdict": "PASS",
            "evidence_kind": "live", "server_version": "2.0", "verified_capabilities": ["unity_ready", "scene_rw"],
            "stages": stages,
        })
        return registry

    def test_verify_claim_gates_missing_stale_unapproved_and_passing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            empty_res = verify_claim("unity", "unity_ready", history_dir=base / "empty", registry=self.registry, today="2026-12-22")
            self.assertFalse(empty_res["allowed"])
            self.assertIn("no_archived_scorecard", empty_res["reasons"])

            fresh_dir = base / "fresh"
            fresh_card = run_scorecard("unity", self.registry, mock_mode="healthy", history_dir=fresh_dir, today="2026-12-20")
            for server_id, expected_reason in (
                ("gamefactory_3a", "registry_status:HOLD_PRE_REDESIGN"),
                ("meshy", "registry_status:HOLD_M0_OWNER_APPROVAL"),
                ("forma", "production_disabled"),
            ):
                gated_dir = base / f"gate_{server_id}"
                self._write_card(gated_dir, f"{server_id}.json", {**fresh_card, "server_id": server_id})
                res = verify_claim(server_id, "ready", history_dir=gated_dir, registry=self.registry, today="2026-12-22")
                self.assertFalse(res["allowed"])
                self.assertIn(expected_reason, res["reasons"])

            fail_dir = base / "fail"
            run_scorecard("unity", self.registry, mock_mode="fake_ok", history_dir=fail_dir, today="2026-12-22")
            fail_res = verify_claim("unity", "unity_ready", history_dir=fail_dir, registry=self.registry, today="2026-12-22")
            self.assertFalse(fail_res["allowed"])
            self.assertIn("scorecard_verdict:FAIL", fail_res["reasons"])

            stale_dir = base / "stale"
            self._write_card(stale_dir, "unity-stale.json", {**fresh_card, "timestamp": "2026-11-01T00:00:00Z"})
            stale_res = verify_claim("unity", "unity_ready", history_dir=stale_dir, registry=self.registry, today="2026-12-22")
            self.assertFalse(stale_res["allowed"])
            self.assertTrue(any(r.startswith("scorecard_stale:") for r in stale_res["reasons"]))

            self.assertEqual(fresh_card["verdict"], "PASS")
            self.assertEqual(fresh_card["evidence_kind"], "mock")
            self.assertEqual(fresh_card["server_version"], "1.0.0")
            mock_res = verify_claim("unity", "unity_ready", history_dir=fresh_dir, registry=self.registry, today="2026-12-22")
            self.assertFalse(mock_res["allowed"])
            self.assertIn("production_evidence_required", mock_res["reasons"])

            live_dir = base / "live"
            registry = self._live_fixture(live_dir)
            ok_res = verify_claim("unity", "unity_ready", history_dir=live_dir, registry=registry, today="2026-12-22")
            self.assertTrue(ok_res["allowed"])
            self.assertEqual(ok_res["verdict"], "PASS")
            self.assertEqual(ok_res["reasons"], [])

    def test_cli_subcommands_json_and_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            hist, reg = str(Path(td) / "history"), str(REGISTRY_PATH)
            live = Path(td) / "live"
            live_registry = Path(td) / "pinned.json"
            live_registry.write_text(json.dumps(self._live_fixture(live)), encoding="utf-8")
            cases = (
                (["audit-registry", "--registry", reg, "--repo-root", str(ROOT), "--today", "2026-12-22"], 0, lambda d: d["valid"] is True, "# MCP Registry Audit: PASS"),
                (["run-scorecard", "--registry", reg, "--server", "unity", "--mode", "healthy", "--history-dir", hist, "--today", "2026-12-22"], 0, lambda d: d["verdict"] == "PASS", "# MCP Scorecard `unity`: PASS"),
                (["verify-claim", "--registry", reg, "--server", "unity", "--claim", "scene_rw", "--history-dir", hist, "--today", "2026-12-22"], 1, lambda d: d["allowed"] is False, "# Claim Verification `unity`: FAIL"),
                (["verify-claim", "--registry", str(live_registry), "--server", "unity", "--claim", "scene_rw", "--history-dir", str(live), "--today", "2026-12-22"], 0, lambda d: d["allowed"] is True, "# Claim Verification `unity`: PASS"),
                (["verify-claim", "--registry", reg, "--server", "meshy", "--claim", "paid_ok", "--history-dir", hist, "--today", "2026-12-22"], 1, lambda d: d["allowed"] is False, "# Claim Verification `meshy`: FAIL"),
                (["history", "--server", "unity", "--history-dir", hist], 0, lambda d: d["count"] == 2, "# MCP Scorecard History (2)"),
            )
            for base_args, exp_code, check_json, exp_md in cases:
                code_j, out_j = _run_cli([*base_args, "--format", "json"])
                self.assertEqual(code_j, exp_code)
                self.assertTrue(check_json(json.loads(out_j)))
                code_m, out_m = _run_cli([*base_args, "--format", "markdown"])
                self.assertEqual(code_m, exp_code)
                self.assertIn(exp_md, out_m)

    def test_fail_closed_readback_metrics_latest_tag_and_binary_stdio_probe(self) -> None:
        self.assertEqual(DEFAULT_COLD_START_TIMEOUT, 60.0)
        self.assertEqual(SYNTHETIC_HANG_TIMEOUT, 0.5)
        reg_latest = self._clone()
        _find(reg_latest, "playwright")["package"] = "@playwright/mcp@latest"
        res_latest = audit_registry(reg_latest, today="2026-12-22")
        self.assertFalse(res_latest["valid"])
        self.assertIn("unpinned_latest_tag:registry:playwright", res_latest["errors"])

        base_stages = {name: {"passed": True, "status": "PASS"} for name in SCORECARD_STAGES}
        base_stages["independent_verify"].update({"independent_readback_verified": True, "state_changed_as_expected": True})
        base_stages["metrics_cost"].update({"p50_ms": 1.0, "p95_ms": 2.0, "error_count": 0, "approx_schema_tokens": 64, "recovery_ms": 5.0})
        base_card = {"server_id": "unity", "stages": base_stages}
        self.assertTrue(evaluate_scorecard(base_card, self.registry)["valid"])

        for bad_readback in ({"independent_readback_verified": "true", "state_changed_as_expected": True}, {"independent_readback_verified": True, "state_changed_as_expected": 1}, {"independent_readback_verified": True, "state_changed_as_expected": False}):
            card = copy.deepcopy(base_card)
            card["stages"]["independent_verify"].update(bad_readback)
            ev = evaluate_scorecard(card, self.registry)
            self.assertFalse(ev["valid"])
            self.assertIn("fail_closed_readback_unverified", ev["errors"])

        for key, bad_val in (("p95_ms", float("nan")), ("p50_ms", float("inf")), ("error_count", True), ("approx_schema_tokens", "64"), ("recovery_ms", -1.0)):
            card = copy.deepcopy(base_card)
            card["stages"]["metrics_cost"][key] = bad_val
            ev = evaluate_scorecard(card, self.registry)
            self.assertFalse(ev["valid"])
            self.assertIn(f"metrics_cost_invalid:{key}", ev["errors"])
        missing_metric = copy.deepcopy(base_card)
        del missing_metric["stages"]["metrics_cost"]["p95_ms"]
        self.assertIn("metrics_cost_invalid:p95_ms", evaluate_scorecard(missing_metric, self.registry)["errors"])

        with tempfile.TemporaryDirectory() as td:
            srv = Path(td) / "stdio_srv.py"
            srv.write_text(
                "import json, sys\nmode = sys.argv[1]\n"
                "def emit(obj):\n"
                "  raw = json.dumps(obj).encode('utf-8')\n"
                "  sys.stdout.buffer.write((f'Content-Length: {len(raw)}\\r\\n\\r\\n'.encode('ascii') + raw) if mode == 'content-length' else (raw + b'\\n'))\n"
                "  sys.stdout.buffer.flush()\n"
                "if mode == 'hang':\n  import time; time.sleep(5)\n"
                "while True:\n"
                "  line = sys.stdin.buffer.readline()\n  if not line: break\n"
                "  if line.lower().startswith(b'content-length:'):\n"
                "    n = int(line.split(b':', 1)[1].strip())\n"
                "    while sys.stdin.buffer.readline() not in (b'\\r\\n', b'\\n', b''): pass\n"
                "    msg = json.loads(sys.stdin.buffer.read(n))\n"
                "  else:\n    msg = json.loads(line)\n"
                "  if msg.get('method') == 'initialize': emit({'jsonrpc': '2.0', 'id': msg['id'], 'result': {'protocolVersion': '2025-11-25'}})\n"
                "  elif msg.get('method') == 'tools/list': emit({'jsonrpc': '2.0', 'id': msg['id'], 'result': {'tools': [{'name': 'inspect_scene'}]}})\n",
                encoding="utf-8",
            )
            for framing in ("ndjson", "content-length"):
                pr = probe_stdio_server([sys.executable, "-u", str(srv), framing], timeout_s=DEFAULT_COLD_START_TIMEOUT, framing=framing)
                self.assertEqual(pr["status"], "PASS", pr)
                self.assertEqual(pr["tools"], ["inspect_scene"])
            hung = probe_stdio_server([sys.executable, "-u", str(srv), "hang"], timeout_s=SYNTHETIC_HANG_TIMEOUT, framing="ndjson")
            self.assertEqual(hung["status"], "FAIL")
            self.assertTrue(any("Timeout" in e for e in hung["errors"]))


if __name__ == "__main__":
    unittest.main()
