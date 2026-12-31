from __future__ import annotations

import gzip
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import threading
from unittest import TestCase
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from scripts.telemetry_pipeline import (
    TelemetryCollectorServer, analyze_events, apply_tombstone_and_compact, benjamini_hochberg,
    check_srm, cuped_adjust, filter_queued_events, generate_duckdb_sql, generate_synthetic_fixture,
    gini_coefficient, kaplan_meier, main, mint_platform_ticket, msprt_test, pseudonymize_player,
    purge_spool_on_transition, reconstruct_server_timestamp, scaffold_workspace,
    skill_resources_dir, slice_batch_prefix, validate_event, verify_platform_ticket,
    verify_privacy_manifest,
)


class TelemetryPipelineTests(TestCase):
    def test_synthetic_fixture_passes_strict_schema_and_zero_pii_validation(self):
        events = generate_synthetic_fixture(players=40, seed=7)
        self.assertGreater(len(events), 150)
        for ev in events:
            self.assertEqual(validate_event(ev), [], msg=f"Failed event: {ev['event_name']}")

    def test_pii_and_s2s_economy_firewall_rejections(self):
        base = generate_synthetic_fixture(players=2, seed=1)[0]
        self.assertTrue(any("forbidden PII field" in e for e in validate_event({**base, "payload": {**base["payload"], "email": "dev@studio.test"}})))
        self.assertTrue(any("OS user home path" in e for e in validate_event({**base, "payload": {**base["payload"], "step_id": "crash_at_C:\\Users\\AliceSmith\\SavedGames\\slot1"}})))
        self.assertTrue(any("IPv4 PII pattern" in e for e in validate_event({**base, "payload": {**base["payload"], "step_id": "peer_192.168.10.42"}})))
        econ_ev = next(e for e in generate_synthetic_fixture(players=3, seed=2) if e["event_name"] == "economy.ledger.mutation")
        self.assertIn("economy.ledger.mutation requires source_trust == 's2s_ledger'", validate_event({**econ_ev, "source_trust": "c2s_attested"}))

    def test_key_envelope_pii_conditionals_batch_prefix_spool_purge_and_503(self):
        base = generate_synthetic_fixture(players=2, seed=3)[0]
        self.assertTrue(any("key matches email PII" in e for e in validate_event({**base, "payload": {**base["payload"], "alice@leak.test": 1}})))
        self.assertTrue(any("key matches IPv4 PII" in e for e in validate_event({**base, "payload": {**base["payload"], "10.0.0.42": 1}})))
        env_pii = validate_event({**base, "build_sha": "C:\\Users\\Secret\\bin", "user_email": "bob@leak.test"})
        self.assertTrue(any("envelope.build_sha" in e and "home path" in e for e in env_pii))
        self.assertTrue(any("envelope.user_email" in e and "forbidden PII field" in e for e in env_pii))

        hitch_ok = {**base, "event_name": "perf.hitch.spike", "payload": {"frame_dt_ms": 48.5, "zone_id": "hub_01", "breadcrumbs": ["load_zone"], "pso_compiled_in_frame": 2}}
        self.assertEqual(validate_event(hitch_ok), [])
        hitch_bad = {**hitch_ok, "payload": {"frame_dt_ms": 12.0, "zone_id": "hub_01", "breadcrumbs": ["x"] * 17}}
        h_errs = "\n".join(validate_event(hitch_bad))
        self.assertIn("frame_dt_ms", h_errs)
        self.assertIn("breadcrumbs", h_errs)
        pf_bad = {**base, "event_name": "perf.frame.window", "payload": {"window_s": 0, "frame_count": 0, "p50_ms": 8, "p95_ms": 10, "p99_ms": 12, "hitch_gt_33ms": 0}}
        self.assertTrue(any("frame_count" in e for e in validate_event(pf_bad)))

        big_ev = {**base, "payload": {**base["payload"], "step_id": "s" * 50}}
        oversized = {**base, "payload": {"blob": "z" * 4000}}
        sel, raw_b, dropped = slice_batch_prefix([oversized] + [big_ev] * 20, max_events=50, max_bytes=2048)
        self.assertEqual(dropped, 1)
        self.assertLessEqual(len(raw_b), 2048)
        self.assertGreater(len(sel), 0)
        self.assertLess(len(sel), 20)

        with TemporaryDirectory() as tmp:
            spool = Path(tmp) / "spool"
            spool.mkdir()
            ev_a_ana = {**base, "player_hash": "p_" + "a" * 32, "consent_tier": "consented_analytics"}
            ev_a_nec = {**base, "player_hash": "p_" + "a" * 32, "consent_tier": "strictly_necessary"}
            ev_b_nec = {**base, "player_hash": "p_" + "b" * 32, "consent_tier": "strictly_necessary"}
            (spool / "seg0.jsonl").write_text("\n".join(json.dumps(e) for e in (ev_a_ana, ev_a_nec, ev_b_nec)) + "\n", encoding="utf-8")

            kept_q, drop_q = filter_queued_events([ev_a_ana, ev_a_nec, ev_b_nec], consent="strictly_necessary", active_player_hash="p_" + "a" * 32)
            self.assertEqual((len(kept_q), drop_q), (1, 2))
            p_res = purge_spool_on_transition(spool, consent="strictly_necessary", active_player_hash="p_" + "a" * 32)
            self.assertEqual((p_res["purged_rows"], p_res["retained_rows"]), (2, 1))
            self.assertEqual(main(["purge-spool", "--spool-dir", str(spool), "--consent", "opted_out"]), 0)
            self.assertEqual(list(spool.glob("*.jsonl")), [])

            srv0 = TelemetryCollectorServer(("127.0.0.1", 0), data_dir=None, sinks_bound=0)
            t0 = threading.Thread(target=srv0.serve_forever, daemon=True)
            t0.start()
            try:
                with self.assertRaises(HTTPError) as ctx503:
                    urlopen(Request(f"http://127.0.0.1:{srv0.server_address[1]}/v1/telemetry/batch", data=b"{}\n", method="POST"), timeout=5)
                self.assertEqual(ctx503.exception.code, 503)
            finally:
                srv0.shutdown()
                srv0.server_close()

    def test_dual_clock_skew_reconstruction_and_clamping(self):
        server_now = 1_760_000_500_000
        corrected, clamped = reconstruct_server_timestamp(
            server_received_at_ms=server_now,
            session_mono_ms=16_000,
            batch_sent_mono_ms=20_000,
            client_ts_ms=4_099_000_000_000,
        )
        self.assertFalse(clamped)
        self.assertEqual(corrected, server_now - 4_000)

        eight_days_ms = 8 * 24 * 60 * 60 * 1000
        corrected_old, clamped_old = reconstruct_server_timestamp(
            server_received_at_ms=server_now,
            session_mono_ms=1_000,
            batch_sent_mono_ms=1_000 + eight_days_ms,
        )
        self.assertTrue(clamped_old)
        self.assertEqual(corrected_old, server_now - 7 * 24 * 60 * 60 * 1000)

    def test_kaplan_meier_srm_cuped_msprt_and_gini_math(self):
        km = kaplan_meier([(2.0, True), (3.0, False), (5.0, True), (8.0, False)])
        self.assertEqual(len(km), 2)
        self.assertAlmostEqual(km[0]["survival"], 0.75, places=6)
        self.assertAlmostEqual(km[1]["survival"], 0.375, places=6)

        self.assertFalse(check_srm([502, 498], [0.5, 0.5])["srm_detected"])
        self.assertTrue(check_srm([630, 370], [0.5, 0.5])["srm_detected"])

        events = generate_synthetic_fixture(players=160, seed=99)
        exp_events = [e for e in events if e["event_name"] == "experiment.arm.outcome"]
        ctrl = [(e["payload"]["pre_covariate_x"], e["payload"]["post_metric_y"]) for e in exp_events if e["payload"]["variant"] == "control"]
        trt = [(e["payload"]["pre_covariate_x"], e["payload"]["post_metric_y"]) for e in exp_events if e["payload"]["variant"] == "treatment"]
        cuped = cuped_adjust(ctrl, trt)
        self.assertGreater(cuped["variance_reduction_pct"], 50.0)
        self.assertLess(cuped["cuped_se"], cuped["raw_se"])
        seq = msprt_test(cuped["control_adjusted"], cuped["treatment_adjusted"], tau=1.5, alpha=0.05)
        self.assertTrue(seq["significant"])
        self.assertGreater(seq["ci_low"], 0.0)
        bh = benjamini_hochberg([0.004, 0.021, 0.40], fdr_q=0.05)
        self.assertEqual([r["reject_h0"] for r in bh], [True, True, False])
        self.assertEqual(gini_coefficient([50.0, 50.0, 50.0, 50.0]), 0.0)
        self.assertGreater(gini_coefficient([1.0, 1.0, 1.0, 1000.0]), 0.70)

    def test_live_http_collector_gzip_quarantine_zipbomb_and_tombstone_erasure(self):
        with TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "telemetry_lake"
            srv = TelemetryCollectorServer(
                ("127.0.0.1", 0),
                data_dir=data_dir,
                jwt_secret="unit-test-jwt-secret",
                kms_pepper="unit-test-pepper",
            )
            port = srv.server_address[1]
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            base_url = f"http://127.0.0.1:{port}"

            try:
                req_unauth = Request(f"{base_url}/v1/telemetry/batch", data=b"{}\n", headers={"Content-Type": "application/x-ndjson"}, method="POST")
                with self.assertRaises(HTTPError) as ctx401:
                    urlopen(req_unauth, timeout=5)
                self.assertEqual(ctx401.exception.code, 401)
                sess_req = Request(
                    f"{base_url}/v1/telemetry/session",
                    data=json.dumps({"build_sha": "rc_001", "provider_uid": "steam:76561198000000001", "platform_ticket": "ticket_ok"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"}, method="POST",
                )
                with urlopen(sess_req, timeout=5) as resp:
                    sess = json.loads(resp.read().decode("utf-8"))
                token = sess["token"]
                expected_hash = pseudonymize_player("unit-test-pepper", "steam:76561198000000001")
                self.assertEqual(sess["player_hash"], expected_hash)

                fixture = generate_synthetic_fixture(players=2, seed=11)
                valid_a, valid_b = fixture[0], fixture[1]
                poisoned = {**fixture[2], "payload": {"email": "leak@bad.example"}}
                ndjson = "\n".join(json.dumps(x) for x in (valid_a, valid_b, poisoned)) + "\n"
                gz_body = gzip.compress(ndjson.encode("utf-8"))

                headers = {
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/x-ndjson",
                    "Content-Encoding": "gzip",
                }

                def batch_request(body: bytes) -> Request:
                    return Request(f"{base_url}/v1/telemetry/batch", data=body, headers=headers, method="POST")

                with urlopen(batch_request(gz_body), timeout=5) as b_resp:
                    self.assertEqual(b_resp.status, 202)
                    b_json = json.loads(b_resp.read().decode("utf-8"))
                self.assertEqual(b_json["accepted"], 2)
                self.assertEqual(b_json["quarantined"], 1)

                event_files = list((data_dir / "events").rglob("*.jsonl"))
                self.assertEqual(len(event_files), 1)
                self.assertNotIn("127.0.0.1", event_files[0].read_text(encoding="utf-8"))
                q_files = list((data_dir / "quarantine").rglob("*.jsonl"))
                q_text = q_files[0].read_text(encoding="utf-8")
                self.assertNotIn("leak@bad.example", q_text)
                self.assertIn("pii_detected", q_text)

                bomb_gz = gzip.compress(b"0" * (2 * 1024 * 1024))
                self.assertLess(len(bomb_gz), 32768)
                with self.assertRaises(HTTPError) as ctx413:
                    urlopen(batch_request(bomb_gz), timeout=5)
                self.assertEqual(ctx413.exception.code, 413)

                compact_res = apply_tombstone_and_compact(
                    data_dir, player_hash=expected_hash, reason="gdpr_art17"
                )
                self.assertEqual(compact_res["purged_rows"], 2)
                self.assertEqual(list((data_dir / "events").rglob("*.jsonl")), [])

                with urlopen(batch_request(gz_body), timeout=5) as r_resp:
                    r_json = json.loads(r_resp.read().decode("utf-8"))
                self.assertTrue(r_json["tombstoned"])
                self.assertEqual(r_json["accepted"], 0)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_cli_scaffolding_privacy_manifest_and_guardrail_verdict(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            resources = skill_resources_dir()
            common = {
                "game/telemetry/schemas/telemetry_envelope.schema.json": "telemetry_envelope.schema.json",
                "game/telemetry/privacy_manifest.json": "privacy_manifest.template.json",
                "game/telemetry/collector/cloudflare_worker.mjs": "cloudflare_worker.mjs",
            }
            clients = {
                "godot": ("game/telemetry/TelemetryClient.gd", "godot_telemetry_client.gd"),
                "unity": ("game/unity/Assets/Telemetry/TelemetryClient.cs", "unity_telemetry_client.cs"),
                "unreal": ("game/unreal/Source/Telemetry/StudioTelemetrySubsystem.h", "unreal_telemetry_subsystem.h"),
                "web": ("game/src/telemetry/telemetryClient.ts", "web_telemetry_client.ts"),
            }
            for engine, (client, template) in clients.items():
                with self.subTest(engine=engine):
                    destination = root / engine
                    written = scaffold_workspace(destination, engine=engine)
                    expected = {**common, client: template}
                    self.assertCountEqual(written, [destination / path for path in expected])
                    for path, name in expected.items():
                        output = destination / path
                        self.assertTrue(output.is_file(), path)
                        self.assertEqual(output.read_bytes(), (resources / name).read_bytes(), path)
                    self.assertEqual(verify_privacy_manifest(destination / "game/telemetry/privacy_manifest.json"), [])

            manifest_path = root / "web/game/telemetry/privacy_manifest.json"

            tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
            tampered["privacy_governance"]["ai_model_training_on_telemetry"] = True
            tampered["storefront_declarations"]["apple_privacy_manifest"]["NSPrivacyTracking"] = True
            tampered_path = root / "tampered_privacy.json"
            tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
            errs = verify_privacy_manifest(tampered_path)
            self.assertEqual(len(errs), 2)

            sim_path = root / "sim_events.jsonl"
            self.assertEqual(main(["simulate", "--output", str(sim_path), "--players", "80"]), 0)
            self.assertEqual(main(["validate", str(sim_path)]), 0)
            self.assertEqual(main(["analyze", str(sim_path), "--enforce-guardrails"]), 0)

            parsed_events = [
                json.loads(ln) for ln in sim_path.read_text(encoding="utf-8").splitlines() if ln.strip()
            ]
            report = analyze_events(parsed_events)
            self.assertEqual(report["canary_guardrails"]["verdict"], "PROMOTE")
            self.assertEqual(report["spatial_hotspots_top10"][0]["voxel"], [6, 2, -5])
            self.assertIn("CREATE OR REPLACE VIEW telemetry_events", generate_duckdb_sql())

    def test_bug01_02_04_regressions_duckdb_tickets_and_client_resources(self):
        parquet_sql = generate_duckdb_sql("events/dt=*/events_*.parquet")
        self.assertIn("read_parquet('events/dt=*/events_*.parquet'", parquet_sql)
        self.assertNotIn("read_json_auto('events/dt=*/events_*.parquet'", parquet_sql)
        jsonl_sql = generate_duckdb_sql("events/dt=*/events_*.jsonl")
        self.assertIn("read_json_auto('events/dt=*/events_*.jsonl'", jsonl_sql)

        self.assertFalse(verify_platform_ticket("steam:1", True))
        self.assertFalse(verify_platform_ticket("steam:1", "1"))
        self.assertFalse(verify_platform_ticket("steam:1", "forged_ticket", ticket_secret="s3cr3t"))
        self.assertFalse(verify_platform_ticket("steam:1", "valid_looking_dev", require_signed=True))
        signed = mint_platform_ticket("s3cr3t", "steam:1")
        self.assertTrue(verify_platform_ticket("steam:1", signed, ticket_secret="s3cr3t"))

        res_dir = skill_resources_dir()
        unity_cs = (res_dir / "unity_telemetry_client.cs").read_text(encoding="utf-8")
        self.assertIn("/v1/telemetry/session", unity_cs)
        self.assertIn("BackgroundThreadAsync", unity_cs)
        self.assertIn("DrainOneSpoolSegmentAsync", unity_cs)
        self.assertIn("DetectPlatformName", unity_cs)

        unreal_h = (res_dir / "unreal_telemetry_subsystem.h").read_text(encoding="utf-8")
        self.assertIn("UCLASS()", unreal_h)
        self.assertIn("GENERATED_BODY()", unreal_h)
        self.assertNotIn("pso_pending_hint", unreal_h)
        self.assertIn("RequestSessionAsync", unreal_h)
        self.assertIn("DrainNextSpoolAsync", unreal_h)
        self.assertIn("DetectPlatformName", unreal_h)

        worker_js = (res_dir / "cloudflare_worker.mjs").read_text(encoding="utf-8")
        self.assertIn('request.method === "OPTIONS"', worker_js)
        self.assertIn("Access-Control-Allow-Origin", worker_js)
        self.assertIn("ZIP_RATIO_MIN_BYTES", worker_js)
        self.assertIn('"invalid_json"', worker_js)

        godot_gd = (res_dir / "godot_telemetry_client.gd").read_text(encoding="utf-8")
        self.assertIn("WorkerThreadPool.add_task", godot_gd)
        self.assertIn("_drain_next_spool_segment", godot_gd)
        self.assertIn("_in_flight_raw_utf8", godot_gd)

        web_ts = (res_dir / "web_telemetry_client.ts").read_text(encoding="utf-8")
        self.assertIn("this.queue.splice(0, sentCount)", web_ts)
        self.assertNotIn("this.queue = [];\n    void fetch", web_ts)

        self.assertNotIn('buildSha = "dev";', unity_cs)
        self.assertNotIn('BuildSha = TEXT("dev");', unreal_h)
        self.assertNotIn('build_sha: String = "dev"', godot_gd)
        self.assertIn("_reap_compress_task", godot_gd)

        from scripts.telemetry_pipeline import build_parser
        parsed_serve = build_parser().parse_args(["serve", "--ticket-secret", "sec123", "--require-signed-tickets"])
        self.assertEqual(parsed_serve.ticket_secret, "sec123")
        self.assertTrue(parsed_serve.require_signed_tickets)

    def test_concurrent_http_burst_large_identity_and_corrupt_gzip(self):
        with TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "lake"
            srv = TelemetryCollectorServer(
                ("127.0.0.1", 0),
                data_dir=data_dir,
                jwt_secret="burst-jwt-secret",
                kms_pepper="burst-pepper",
                ticket_secret="burst-ticket-secret",
                require_signed_tickets=True,
            )
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{port}"
                ticket = mint_platform_ticket("burst-ticket-secret", "steam:burst")
                sreq = Request(
                    f"{base}/v1/telemetry/session",
                    data=json.dumps({"build_sha": "a1b2c3d4", "provider_uid": "steam:burst", "platform_ticket": ticket}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(sreq, timeout=5) as resp:
                    sess = json.loads(resp.read().decode("utf-8"))
                token = sess["token"]
                sid = sess["session_id"]
                phash = sess["player_hash"]

                bad_gz_req = Request(
                    f"{base}/v1/telemetry/batch",
                    data=b"\x01\x02\x03\x04not-gzip",
                    headers={"Authorization": f"Bearer {token}", "Content-Encoding": "gzip"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(bad_gz_req, timeout=5)
                self.assertEqual(ctx.exception.code, 400)

                base_ev = generate_synthetic_fixture(players=1, seed=9)[0]
                sample_ev = {**base_ev, "player_hash": phash, "session_id": sid}
                big_ndjson = "\n".join(json.dumps(sample_ev) for _ in range(420)) + "\n"
                big_bytes = big_ndjson.encode("utf-8")
                self.assertGreater(len(big_bytes), 131072)
                big_req = Request(
                    f"{base}/v1/telemetry/batch",
                    data=big_bytes,
                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/x-ndjson"},
                    method="POST",
                )
                with urlopen(big_req, timeout=5) as resp:
                    self.assertEqual(resp.status, 202)
                    self.assertEqual(json.loads(resp.read().decode("utf-8"))["accepted"], 420)

                errs: list[Exception] = []
                def worker_fn(tid: int) -> None:
                    try:
                        for b in range(5):
                            ev = {**sample_ev, "event_seq": tid * 10 + b}
                            body = gzip.compress((json.dumps(ev) + "\n").encode("utf-8"))
                            req = Request(
                                f"{base}/v1/telemetry/batch",
                                data=body,
                                headers={"Authorization": f"Bearer {token}", "Content-Encoding": "gzip"},
                                method="POST",
                            )
                            with urlopen(req, timeout=5) as r:
                                if r.status != 202:
                                    raise RuntimeError(f"status={r.status}")
                    except Exception as exc:
                        errs.append(exc)

                workers = [threading.Thread(target=worker_fn, args=(i,)) for i in range(8)]
                for w in workers:
                    w.start()
                for w in workers:
                    w.join()
                self.assertEqual(errs, [])

                event_files = list((data_dir / "events").rglob("*.jsonl"))
                self.assertEqual(len(event_files), 1)
                written_lines = [ln for ln in event_files[0].read_text(encoding="utf-8").splitlines() if ln.strip()]
                self.assertEqual(len(written_lines), 420 + 40)
                for ln in written_lines:
                    parsed = json.loads(ln)
                    self.assertEqual(parsed["source_trust"], "c2s_attested")
            finally:
                srv.shutdown()
                srv.server_close()

    def test_custom_engine_init_and_loopback_cors_guard(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            written = scaffold_workspace(root, engine="custom", include_cloudflare_collector=False)
            client_path = root / "game/telemetry/studio_telemetry_client.h"
            self.assertTrue(client_path.is_file())
            self.assertIn(client_path, written)
            header_src = client_path.read_text(encoding="utf-8")
            self.assertIn('\\"event_id\\"', header_src)
            self.assertIn("format_uuid_v4", header_src)
            self.assertIn("write_json_escaped", header_src)
            self.assertIn("is_safe_inline_json_object", header_src)
            self.assertIn("parse_json_object", header_src)
            self.assertIn("kMaxJsonDepth", header_src)

            sample_custom_event = {
                "schema_version": "1.0.0", "engine": "custom", "event_id": "12345678-1234-4123-8123-123456789abc",
                "event_name": "ftue.step.complete", "session_id": "sess_custom_0001", "player_hash": "anon_session:sess_custom_0001",
                "event_seq": 0, "session_mono_ms": 120, "batch_sent_mono_ms": 240, "client_ts_ms": 1700000000000,
                "build_sha": "abc1234", "platform": "windows", "ruleset_rev": "1.0.0", "consent_tier": "consented_analytics",
                "source_trust": "c2s_unattested", "priority": 1, "client_dropped_events_total": 0,
                "payload": {"step_id": "intro", "step_index": 0, "duration_ms": 500},
            }
            self.assertEqual(validate_event(sample_custom_event), [])

            cpp_harness = r"""
#include <cstdlib>
#include <string>
#include "studio_telemetry_client.h"

static void require(bool cond, int code) {
  if (!cond) {
    std::exit(code);
  }
}

int main(int argc, char** argv) {
  require(argc == 2, 1);
  using studio::telemetry::ConsentTier;
  using studio::telemetry::CustomEngineTelemetryClient;
  require(CustomEngineTelemetryClient::is_safe_inline_json_object("{}", 511), 2);
  require(
      CustomEngineTelemetryClient::is_safe_inline_json_object(
          "{\"a\":1,\"b\":\"x}\\\"y\\\\z\\u0020\",\"c\":[true,false,null,-0.5e+2]}", 511),
      3);
  require(
      !CustomEngineTelemetryClient::is_safe_inline_json_object(
          R"json({"a":1},"source_trust":"s2s_verified","x":{}})json", 511),
      4);
  require(
      !CustomEngineTelemetryClient::is_safe_inline_json_object(
          R"json({"a":1},"source_trust":"s2s_verified","x":{})json", 511),
      5);
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object(R"json({"a":1} {})json", 511), 6);
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object(R"json({"a":1,})json", 511), 7);
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object(R"json({"a":"unterminated})json", 511), 8);
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object(R"json({"a":01})json", 511), 9);
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object("{\"a\":\"\\u123g\"}", 511), 10);
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object("{\"a\":\"\\u12\"}", 511), 24);
  require(CustomEngineTelemetryClient::is_safe_inline_json_object("{\"a\":\"x\\ny\"}", 511), 11);
  require(CustomEngineTelemetryClient::is_safe_inline_json_object("{\"k\":\"caf\xc3\xa9\"}", 511), 25);
  const std::string bad_utf8 = "{\"k\":\"\xff\"}";
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object(bad_utf8, 511), 26);
  const std::string max_ok = "{\"k\":\"" + std::string(511 - 8, 'a') + "\"}";
  const std::string max_over = "{\"k\":\"" + std::string(512 - 8, 'a') + "\"}";
  require(max_ok.size() == 511 && CustomEngineTelemetryClient::is_safe_inline_json_object(max_ok, 511), 27);
  require(max_over.size() == 512 && !CustomEngineTelemetryClient::is_safe_inline_json_object(max_over, 511), 28);
  const std::string with_raw_newline = "{\"a\":\"x\ny\"}";
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object(with_raw_newline, 511), 12);
  std::string deep(35, '{');
  deep.append(35, '}');
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object(deep, 511), 13);
  std::string deep_arr = "{\"a\":";
  deep_arr.append(33, '[');
  deep_arr.append(33, ']');
  deep_arr.push_back('}');
  require(!CustomEngineTelemetryClient::is_safe_inline_json_object(deep_arr, 511), 29);

  CustomEngineTelemetryClient client(
      "sess_cpp_test_0001",
      "anon_session:sess_cpp_test_0001",
      "abc1234",
      "1.0.0",
      "windows");
  require(!client.enqueue("ftue.step.complete", R"json({"step_id":"blocked"})json", 10, 1700000000000ULL), 14);
  require(client.enqueue("session.boot", "{}", 20, 1700000000020ULL, 0, ConsentTier::StrictlyNecessary), 15);
  client.set_analytics_consent(true);
  require(
      client.enqueue(
          "ftue.step.complete",
          R"json({"step_id":"intro","step_index":0,"duration_ms":500,"meta":{"tags":["a","b"],"ok":true,"n":null,"ratio":-1.5e2}})json",
          120,
          1700000000120ULL),
      16);
  require(client.enqueue("session.heartbeat", "", 240, 1700000000240ULL), 17);
  require(
      !client.enqueue(
          "evil.inject", R"json({"a":1},"source_trust":"s2s_verified","x":{})json", 300, 1700000000300ULL),
      18);
  require(!client.enqueue("evil.trailing", R"json({"a":1} trailing)json", 310, 1700000000310ULL), 19);
  require(!client.enqueue("evil.unclosed", R"json({"a":"unterminated})json", 320, 1700000000320ULL), 20);
  require(!client.enqueue("evil.bad_json", R"json({"a":1,})json", 330, 1700000000330ULL), 21);
  require(!client.enqueue("evil.ctrl", with_raw_newline, 340, 1700000000340ULL), 22);
  require(!client.enqueue(std::string_view("evil\0nul", 8), "{}", 350, 1700000000350ULL), 30);
  const std::size_t flushed = client.flush_to_jsonl_file(argv[1], 400);
  require(flushed == 3, 23);
  return 0;
}
"""
            cxx = shutil.which("g++") or shutil.which("clang++")
            vcvars_candidates = [
                Path(r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat"),
                Path(r"C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat"),
                Path(r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"),
                Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"),
            ]
            vcvars = next((p for p in vcvars_candidates if p.is_file()), None)
            if cxx or vcvars:
                cpp_src = root / "test_custom_client.cpp"
                cpp_exe = root / ("test_custom_client.exe" if vcvars and not cxx else "test_custom_client")
                spool = root / "cpp_events.jsonl"
                cpp_src.write_text(cpp_harness, encoding="utf-8")
                inc_dir = str(client_path.parent)
                if cxx:
                    proc = subprocess.run(
                        [cxx, "-std=c++17", "-Wall", "-Wextra", "-Werror", f"-I{inc_dir}", str(cpp_src), "-o", str(cpp_exe)],
                        capture_output=True,
                        text=True,
                    )
                else:
                    build_bat = root / "build_custom_client.bat"
                    build_bat.write_text(
                        f'@echo off\r\n'
                        f'call "{vcvars}" >nul 2>&1\r\n'
                        f'cl /nologo /std:c++17 /W4 /WX /EHsc /I"{inc_dir}" "{cpp_src}" /Fo:"{root / "test_custom_client.obj"}" /Fe:"{cpp_exe}"\r\n',
                        encoding="utf-8",
                    )
                    proc = subprocess.run(["cmd", "/c", str(build_bat)], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, msg=f"{proc.stdout}\n{proc.stderr}")
                run_proc = subprocess.run([str(cpp_exe), str(spool)], capture_output=True, text=True)
                self.assertEqual(run_proc.returncode, 0, msg=f"{run_proc.stdout}\n{run_proc.stderr}")
                emitted_lines = [ln for ln in spool.read_text(encoding="utf-8").splitlines() if ln.strip()]
                self.assertEqual(len(emitted_lines), 3)
                for ln in emitted_lines:
                    ev = json.loads(ln)
                    self.assertEqual(ev["source_trust"], "c2s_unattested")
                    self.assertEqual(ev["client_dropped_events_total"], 6)
                    self.assertEqual(validate_event(ev), [])
                self.assertEqual(main(["validate", str(spool)]), 0)

            data_dir = root / "collector_data"
            srv = TelemetryCollectorServer(("127.0.0.1", 0), data_dir=data_dir)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                req_ok = Request(
                    f"http://127.0.0.1:{port}/v1/telemetry/health",
                    headers={"Origin": "http://localhost:5173"},
                    method="GET",
                )
                with urlopen(req_ok, timeout=5) as r_ok:
                    self.assertEqual(r_ok.headers.get("Access-Control-Allow-Origin"), "http://localhost:5173")

                req_evil = Request(
                    f"http://127.0.0.1:{port}/v1/telemetry/health",
                    headers={"Origin": "https://evil.example"},
                    method="GET",
                )
                with urlopen(req_evil, timeout=5) as r_evil:
                    self.assertIsNone(r_evil.headers.get("Access-Control-Allow-Origin"))
            finally:
                srv.shutdown()
                srv.server_close()
