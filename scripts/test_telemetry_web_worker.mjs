import test from "node:test";
import assert from "node:assert/strict";
import { gzipSync } from "node:zlib";
import worker from "../.agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs";
import { WebTelemetryClient } from "../.agents/skills/telemetry-analyst/resources/web_telemetry_client.ts";

function makeEnv() {
  const stored = new Map();
  return {
    JWT_SECRET: "test-jwt-secret-123456",
    KMS_PEPPER: "test-kms-pepper-123456",
    TICKET_HMAC_SECRET: "test-ticket-secret-123456",
    ALLOWED_ORIGINS: "https://play.example.com",
    TELEMETRY_R2: {
      async put(key, val) {
        stored.set(key, val);
      },
    },
    _stored: stored,
  };
}

test("cloudflare_worker: OPTIONS CORS preflight, origin allowlist, session & 4-char build_sha", async () => {
  const env = makeEnv();
  const optReq = new Request("https://edge.local/v1/telemetry/batch", {
    method: "OPTIONS",
    headers: { Origin: "https://play.example.com" },
  });
  const optRes = await worker.fetch(optReq, env);
  assert.equal(optRes.status, 204);
  assert.equal(optRes.headers.get("Access-Control-Allow-Origin"), "https://play.example.com");

  const sessReq = new Request("https://edge.local/v1/telemetry/session", {
    method: "POST",
    headers: { "Content-Type": "application/json", Origin: "https://play.example.com" },
    body: JSON.stringify({ build_sha: "dev", platform: "web" }),
  });
  const sessRes = await worker.fetch(sessReq, env);
  assert.equal(sessRes.status, 200);
  const sess = await sessRes.json();
  assert.ok(sess.token.includes("."));
  assert.ok(sess.session_id.startsWith("s_"));
});

test("cloudflare_worker: small >10:1 gzip accepted, 200 KiB uncompressed identity accepted, corrupt gzip -> 400", async () => {
  const env = makeEnv();
  const sess = await (
    await worker.fetch(
      new Request("https://edge.local/v1/telemetry/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ build_sha: "a1b2c3d4", platform: "web" }),
      }),
      env
    )
  ).json();

  const ev = {
    schema_version: "1.0.0",
    event_id: "00000000-0000-4000-8000-000000000001",
    event_name: "ftue.step.complete",
    session_id: sess.session_id,
    player_hash: sess.player_hash,
    event_seq: 0,
    session_mono_ms: 100,
    batch_sent_mono_ms: 350,
    client_ts_ms: Date.now(),
    build_sha: "a1b2c3d4",
    platform: "web",
    ruleset_rev: "0.1.0",
    consent_tier: "consented_analytics",
    source_trust: "c2s_unattested",
    priority: 1,
    payload: { step_id: "boot", step_index: 0, duration_ms: 100 },
  };
  const smallText = Array.from({ length: 40 }, () => JSON.stringify(ev)).join("\n") + "\n";
  const smallGz = gzipSync(Buffer.from(smallText, "utf8"));
  assert.ok(smallText.length / smallGz.byteLength > 10);
  const smallRes = await worker.fetch(
    new Request("https://edge.local/v1/telemetry/batch", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${sess.token}`,
        "Content-Type": "application/x-ndjson",
        "Content-Encoding": "gzip",
      },
      body: smallGz,
    }),
    env
  );
  assert.equal(smallRes.status, 202);
  assert.equal((await smallRes.json()).accepted, 40);

  const bigLines = Array.from({ length: 450 }, () => JSON.stringify(ev)).join("\n") + "\n";
  assert.ok(Buffer.byteLength(bigLines) > 131072 && Buffer.byteLength(bigLines) < 524288);
  const bigRes = await worker.fetch(
    new Request("https://edge.local/v1/telemetry/batch", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${sess.token}`,
        "Content-Type": "application/x-ndjson",
      },
      body: bigLines,
    }),
    env
  );
  assert.equal(bigRes.status, 202);
  assert.equal((await bigRes.json()).accepted, 450);

  const badGzRes = await worker.fetch(
    new Request("https://edge.local/v1/telemetry/batch", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${sess.token}`,
        "Content-Type": "application/x-ndjson",
        "Content-Encoding": "gzip",
      },
      body: new Uint8Array([0x01, 0x02, 0x03, 0x04]),
    }),
    env
  );
  assert.equal(badGzRes.status, 400);
});

test("cloudflare_worker: quarantines invalid_json, non-object string payload PII, and C2S economy; respects persisted_session_flag", async () => {
  const env = makeEnv();
  const sess = await (
    await worker.fetch(
      new Request("https://edge.local/v1/telemetry/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ build_sha: "a1b2c3d4", platform: "web" }),
      }),
      env
    )
  ).json();

  const pastMs = Date.now() - 3600_000;
  const rows = [
    "{malformed json",
    JSON.stringify({
      event_name: "ui.click",
      session_mono_ms: 10,
      payload: "leak@example.com",
    }),
    JSON.stringify({
      event_name: "economy.ledger.mutation",
      session_mono_ms: 20,
      payload: { currency_id: "gold", flow_type: "faucet", amount: 100 },
    }),
    JSON.stringify({
      schema_version: "1.0.0",
      event_id: "00000000-0000-4000-8000-000000000002",
      session_id: sess.session_id,
      player_hash: sess.player_hash,
      event_seq: 1,
      build_sha: "a1b2c3d4",
      platform: "web",
      ruleset_rev: "0.1.0",
      consent_tier: "strictly_necessary",
      source_trust: "c2s_unattested",
      priority: 1,
      event_name: "session.resume",
      session_mono_ms: 30,
      client_ts_ms: pastMs,
      persisted_session_flag: true,
      payload: { reason: "spool_replay" },
    }),
  ].join("\n");

  const res = await worker.fetch(
    new Request("https://edge.local/v1/telemetry/batch", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${sess.token}`,
        "Content-Type": "application/x-ndjson",
      },
      body: rows,
    }),
    env
  );
  assert.equal(res.status, 202);
  const body = await res.json();
  assert.equal(body.accepted, 1);
  assert.equal(body.quarantined, 3);

  const qEntry = [...env._stored.entries()].find(([k]) => k.startsWith("quarantine/"));
  assert.ok(qEntry);
  assert.ok(qEntry[1].includes('"invalid_json"'));
  assert.ok(qEntry[1].includes('"invalid_payload_object"'));
  assert.ok(qEntry[1].includes('"c2s_economy_mutation_rejected"'));

  const evEntry = [...env._stored.entries()].find(([k]) => k.startsWith("events/"));
  assert.ok(evEntry);
  const storedEv = JSON.parse(evEntry[1].trim());
  assert.equal(storedEv.corrected_ts_ms, pastMs);
});

test("WebTelemetryClient: 48 KiB keepalive splices only sent prefix, 503 requeues, and opt-out race drops cleanly", async () => {
  const calls = [];
  let batchStatus = 503;
  let holdResolve = null;
  let client;
  const origFetch = globalThis.fetch;

  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), init });
    if (String(url).endsWith("/v1/telemetry/session")) {
      return new Response(
        JSON.stringify({ token: "tok.sig", session_id: "s_12345678", player_hash: "anon_session:s_12345678" }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    if (holdResolve) {
      await new Promise((r) => {
        const fn = holdResolve;
        holdResolve = null;
        fn(r);
      });
    }
    return new Response(JSON.stringify({}), { status: batchStatus });
  };

  try {
    client = new WebTelemetryClient({
      collectorBaseUrl: "https://edge.local/",
      buildSha: "a1b2c3d4",
      rulesetRev: "0.1.0",
      flushIntervalMs: 600_000,
    });
    await client.setConsent("consented_analytics");

    for (let i = 0; i < 160; i++) {
      client.emit("level.spatial.sample", { zone_id: "gym_01", kind: "traverse", pad: "x".repeat(420), i });
    }
    assert.equal(client["queue"].length, 160);

    const queued = structuredClone(client["queue"]);
    await client.flushAsync();
    assert.deepEqual(client["queue"], queued);
    assert.equal(client["queue"].length, 160);

    const before = calls.length;
    client["flushKeepaliveSync"]();
    assert.equal(calls.length, before + 1);
    const { url, init } = calls[before];
    assert.equal(url, "https://edge.local/v1/telemetry/batch");
    assert.equal(init.method, "POST");
    assert.equal(init.keepalive, true);
    assert.ok(Buffer.byteLength(init.body, "utf8") <= 48 * 1024, "Keepalive exceeds 48 KiB");
    assert.ok(init.body.endsWith("\n"));
    const sent = init.body.trimEnd().split("\n").map((line) => JSON.parse(line));
    assert.ok(sent.length > 0 && sent.length < queued.length);
    assert.deepEqual(sent.map((event) => event.event_id), queued.slice(0, sent.length).map((event) => event.event_id));
    assert.deepEqual(client["queue"], queued.slice(sent.length));
    const rem = client["queue"].length;
    assert.ok(rem > 50 && rem < 160, `Expected partial queue remaining, got ${rem}`);

    const heldFetch = new Promise((resolve) => {
      holdResolve = resolve;
    });
    const flushP = client.flushAsync();
    const resumeFetch = await Promise.race([heldFetch, flushP]);
    assert.equal(typeof resumeFetch, "function");
    await client.setConsent("opted_out");
    resumeFetch();
    await flushP;
    assert.equal(client["queue"].length, 0);
    assert.equal(client["bearerToken"], "");
  } finally {
    try {
      await client?.setConsent("opted_out");
    } finally {
      globalThis.fetch = origFetch;
    }
  }
});
