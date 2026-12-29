import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import worker from "../.agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs";
import { WebTelemetryClient } from "../.agents/skills/telemetry-analyst/resources/web_telemetry_client.ts";

const schema = JSON.parse(readFileSync(new URL("../.agents/skills/telemetry-analyst/resources/telemetry_envelope.schema.json", import.meta.url)));
const options = { collectorBaseUrl: "https://example.invalid", buildSha: "a123", rulesetRev: "1" };
const full = "consented_analytics";
const essential = "strictly_necessary";
const optOut = "opted_out";
const event = {
  schema_version: "1.0.0", event_id: "00000000-0000-4000-8000-000000000001",
  event_name: "session.resume", session_id: "s_12345678", player_hash: "anon_session:s_12345678",
  event_seq: 0, session_mono_ms: 1, client_ts_ms: Date.now(), build_sha: "a123", platform: "web",
  ruleset_rev: "1", consent_tier: essential, source_trust: "c2s_unattested", priority: 1, payload: {},
};

function collector() {
  const accepted = [];
  const rejected = [];
  const env = {
    JWT_SECRET: "synthetic-test-key",
    TELEMETRY_R2: {
      async put(path, data) {
        const rows = path.startsWith("events/") ? accepted : rejected;
        rows.push(...data.trim().split("\n").map(JSON.parse));
      },
    },
  };
  const send = (url, init) => worker.fetch(new Request(url, init), env);
  async function batch(rows) {
    const session = await send(options.collectorBaseUrl + "/v1/telemetry/session", { method: "POST", body: "{}" });
    const { token } = await session.json();
    return send(options.collectorBaseUrl + "/v1/telemetry/batch", {
      method: "POST", headers: { Authorization: "Bearer " + token },
      body: rows.map(row => typeof row === "string" ? row : JSON.stringify(row)).join("\n"),
    });
  }
  return { env, send, batch, accepted, rejected };
}

function browser(t) {
  const edge = collector();
  const sent = [];
  const timers = new Set();
  let now = 100;
  t.mock.method(performance, "now", () => now);
  t.mock.method(globalThis, "setInterval", fn => { timers.add(fn); return fn; });
  t.mock.method(globalThis, "clearInterval", fn => timers.delete(fn));
  t.mock.method(globalThis, "fetch", async (url, init) => {
    if (url.endsWith("/batch")) {
      const text = init.headers["Content-Encoding"] ? gunzipSync(Buffer.from(init.body)).toString() : init.body;
      sent.push({ init, rows: text.trim().split("\n").map(JSON.parse) });
    }
    return edge.send(url, init);
  });
  return { edge, sent, timers, client: new WebTelemetryClient(options), advance(ms) { now += ms; } };
}

test("revocation during gzip invalidates a batch even after re-entry", async t => {
  const { client, sent } = browser(t);
  await client.setConsent(full);
  client.emit("session.resume", {});
  const pending = client.flushAsync();
  await client.setConsent(optOut);
  await client.setConsent(full);
  await pending;
  assert.equal(sent.length, 0);
  client.emit("session.resume", {});
  await client.flushAsync();
  assert.equal(sent.length, 1);
});

test("late session cannot register timers or replace new credentials", async t => {
  const { client, timers, edge } = browser(t);
  const held = Promise.withResolvers();
  const send = edge.send;
  edge.send = () => held.promise;
  const pending = client.setConsent(full);
  await client.setConsent(optOut);
  held.resolve(Response.json({ token: "obsolete" }));
  await pending;
  assert.equal(timers.size, 0);
  assert.equal(client.bearerToken, "");
  const old = Promise.withResolvers();
  edge.send = () => old.promise;
  const stale = client.setConsent(full);
  await client.setConsent(optOut);
  edge.send = send;
  const active = client.setConsent(full);
  old.resolve(Response.json({ token: "obsolete" }));
  await Promise.all([stale, active]);
  assert.ok(client.bearerToken && client.bearerToken !== "obsolete");
  assert.equal(timers.size, 1);
});

test("only necessary events survive a downgrade on regular and keepalive drains", async t => {
  const { client, sent } = browser(t);
  for (const keepalive of [false, true]) {
    await client.setConsent(full);
    client.emit("ui.click", {});
    client.emit("session.resume", {}, 1, true);
    await client.setConsent(essential);
    if (keepalive) client.flushKeepaliveSync();
    else await client.flushAsync();
    assert.deepEqual(sent.at(-1).rows.map(row => row.consent_tier), [essential]);
  }
});

test("delayed retry cannot restore revoked analytics or stale sessions", async t => {
  const { client, edge } = browser(t);
  await client.setConsent(full);
  for (const mode of [essential, optOut]) {
    const started = Promise.withResolvers();
    const response = Promise.withResolvers();
    const send = edge.send;
    edge.send = () => { started.resolve(); return response.promise; };
    client.emit("ui.click", {});
    client.emit("session.resume", {}, 1, true);
    const pending = client.flushAsync();
    await started.promise;
    await client.setConsent(mode);
    edge.send = send;
    await client.setConsent(full);
    response.resolve(new Response(null, { status: 503 }));
    await pending;
    assert.deepEqual(client.queue.map(row => row.consent_tier), mode === optOut ? [] : [essential]);
    await client.flushAsync();
  }
});

test("keepalive updates dwell and splices the precise UTF-8 prefix", async t => {
  const { client, sent, advance } = browser(t);
  await client.setConsent(full);
  for (let i = 0; i < 160; i++) client.emit("ui.click", { name: "\u03b1".repeat(200), i });
  const ids = client.queue.map(row => row.event_id);
  advance(5300);
  client.flushKeepaliveSync();
  const [{ init, rows }] = sent;
  assert.equal(init.keepalive, true);
  assert.ok(Buffer.byteLength(init.body) <= 49152 && rows.length > 0 && rows.length < ids.length);
  assert.deepEqual(rows.map(row => row.event_id), ids.slice(0, rows.length));
  assert.deepEqual(client.queue.map(row => row.event_id), ids.slice(rows.length));
  assert.ok(rows.every(row => row.batch_sent_mono_ms - row.session_mono_ms === 5300));
});

test("repetitive and large batches reach the Worker without 413", async t => {
  const { edge, client, sent } = browser(t);
  await client.setConsent(full);
  for (let i = 0; i < 200; i++) {
    client.emit("perf.hitch.spike", { frame_dt_ms: 45, zone_id: "zone", breadcrumbs: Array(16).fill("x".repeat(96)) });
  }
  await client.flushAsync();
  assert.equal(edge.accepted.length + client.queue.length, 200);
  client.emit("ui.click", { sample: "a".repeat(524288) });
  for (let i = 0; i < 200; i++) client.emit("ui.click", { sample: "\u03b1".repeat(1700) });
  for (let i = 0; i < 30 && client.queue.length; i++) await client.flushAsync();
  assert.equal(edge.accepted.length, 400);
  assert.equal(client.droppedTotal, 1);
  assert.ok(sent.every(({ init }) => Buffer.byteLength(init.body) <= (init.headers["Content-Encoding"] ? 131072 : 524288)));
  edge.send = async () => new Response(null, { status: 413 });
  client.emit("ui.click", {});
  await client.flushAsync();
  assert.equal(client.queue.length, 0);
});

test("quarantine retains only fixed diagnostics for each rejection path", async () => {
  const { batch, rejected, accepted } = collector();
  const ip = "192.0.2.42";
  await batch(["{" + ip, [ip], { ...event, event_name: "economy.ledger.mutation", payload: { ip } },
    { ...event, payload: ip }, { ...event, payload: { ip_address: ip } },
    { ...event, payload: { [ip]: ip } }, event]);
  assert.equal(accepted.length, 1);
  assert.equal(rejected.length, 6);
  assert.deepEqual(rejected.map(row => row.reason), [
    "invalid_json", "non_object_event", "c2s_economy_mutation_rejected",
    "invalid_payload_object", "forbidden_pii_key", "pii_value_pattern",
  ]);
  for (const row of rejected) {
    assert.deepEqual(Object.keys(row).sort(), ["reason", "server_received_at_ms"]);
    assert.ok(!JSON.stringify(row).includes(ip));
  }
});

test("Worker validates required fields, types and top-level allowlist before storage", async () => {
  const { batch, accepted, rejected } = collector();
  const invalid = [
    ...schema.required.map(key => ({ ...event, [key]: undefined })),
    ...Object.keys(schema.properties).map(key => ({ ...event, [key]: null })),
    { ...event, ip_address: "192.0.2.42" }, { ...event, priority: 3 }, { ...event, client_ts_ms: -1 },
    { ...event, event_id: "bad" }, { ...event, platform: "unknown" }, { ...event, consent_tier: optOut },
    { ...event, event_seq: 0.1 }, { ...event, payload: Object.fromEntries(Array.from({length: 33}, (_, i) => [i, i])) },
  ];
  const replay = { ...event, persisted_session_flag: true, client_ts_ms: Date.now() - 3600000 };
  const res = await batch([...invalid, replay]);
  assert.equal(res.status, 202);
  assert.equal(accepted.length, 1);
  assert.equal(accepted[0].corrected_ts_ms, replay.client_ts_ms);
  assert.equal(rejected.length, invalid.length);
});

test("clean rows require a configured sink while tombstones short-circuit", async () => {
  const { env, batch, accepted } = collector();
  delete env.TELEMETRY_R2;
  assert.equal((await batch([event])).status, 503);
  env.TOMBSTONES_KV = { get: async () => true };
  assert.equal((await (await batch([event])).json()).accepted, 0);
  delete env.TOMBSTONES_KV;
  env.TELEMETRY_PIPELINE = { send: async rows => accepted.push(...rows) };
  assert.equal((await batch([event])).status, 202);
  assert.equal(accepted.length, 1);
});
