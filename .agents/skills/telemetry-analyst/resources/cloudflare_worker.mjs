const MAX_COMPRESSED_BYTES = 131072;
const MAX_UNCOMPRESSED_BYTES = 524288;
const ZIP_RATIO_MIN_BYTES = 65536;
const MAX_ZIP_RATIO_OVER_64K = 20;
const MAX_SKEW_PAST_MS = 7 * 24 * 60 * 60 * 1000;
const SESSION_TTL_SEC = 900;

const FORBIDDEN_PII_KEYS = new Set([
  "email", "user_email", "ip", "ip_address", "client_ip", "ipv4", "ipv6", "mac_address",
  "idfa", "idfv", "gaid", "advertising_id", "ad_id", "hwid", "device_serial", "imei",
  "steam_id_raw", "persona_name", "username", "real_name", "full_name", "phone", "phone_number",
  "gps_lat", "gps_lon", "latitude", "longitude", "chat_text", "raw_chat",
  "voice_print", "face_geometry", "auth_token", "access_token", "refresh_token", "password", "secret_key"
]);

const EMAIL_RE = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/;
const IPV4_RE = /(?<!\d)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d)/;
const JWT_RE = /eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/;
const HOME_PATH_RE = /(?:[A-Za-z]:\\Users\\[^\\]+|\/Users\/[^/]+|\/home\/[^/]+)/i;

const enc = new TextEncoder();

function buildCorsHeaders(request, env) {
  const origin = request.headers.get("origin");
  const headers = {
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Authorization, Content-Type, Content-Encoding",
    "Access-Control-Max-Age": "86400",
    "Vary": "Origin",
  };
  if (origin) {
    const allowedRaw = (env && typeof env.ALLOWED_ORIGINS === "string") ? env.ALLOWED_ORIGINS.trim() : "*";
    if (allowedRaw === "*") {
      headers["Access-Control-Allow-Origin"] = origin;
    } else {
      const allowedList = allowedRaw.split(",").map((s) => s.trim()).filter(Boolean);
      if (allowedList.includes(origin)) {
        headers["Access-Control-Allow-Origin"] = origin;
      }
    }
  }
  return headers;
}

function jsonWithCors(request, env, body, status = 200) {
  return Response.json(body, { status, headers: buildCorsHeaders(request, env) });
}

async function hmacHex(secret, message) {
  const key = await crypto.subtle.importKey(
    "raw",
    enc.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const sig = await crypto.subtle.sign("HMAC", key, enc.encode(message));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function timingSafeEqualStr(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

async function verifyPlatformTicket(env, providerUid, ticket) {
  if (typeof ticket !== "string" || ticket.length < 8 || ticket.length > 1024) return false;
  if (env && typeof env.TICKET_HMAC_SECRET === "string" && env.TICKET_HMAC_SECRET.length > 0) {
    const expected = await hmacHex(env.TICKET_HMAC_SECRET, String(providerUid));
    return timingSafeEqualStr(ticket.trim(), expected);
  }
  return false;
}

function toBase64UrlUtf8(str) {
  const bytes = enc.encode(str);
  let binary = "";
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64UrlUtf8(b64url) {
  const std = b64url.replace(/-/g, "+").replace(/_/g, "/");
  const padded = std.padEnd(Math.ceil(std.length / 4) * 4, "=");
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return new TextDecoder().decode(bytes);
}

async function signToken(secret, claims) {
  const payloadB64 = toBase64UrlUtf8(JSON.stringify(claims));
  const sig = await hmacHex(secret, payloadB64);
  return `${payloadB64}.${sig}`;
}

async function verifyToken(secret, bearer) {
  if (!secret || !bearer || !bearer.startsWith("Bearer ")) return null;
  const raw = bearer.slice(7).trim();
  const dot = raw.indexOf(".");
  if (dot <= 0) return null;
  const payloadB64 = raw.slice(0, dot);
  const sig = raw.slice(dot + 1);
  const expected = await hmacHex(secret, payloadB64);
  if (!timingSafeEqualStr(sig, expected)) return null;
  let claims;
  try {
    claims = JSON.parse(fromBase64UrlUtf8(payloadB64));
  } catch {
    return null;
  }
  if (!claims || !claims.exp || Date.now() > claims.exp * 1000) return null;
  return claims;
}

async function readBoundedBody(request) {
  const encoding = (request.headers.get("content-encoding") || "").trim().toLowerCase();
  const isIdentity = !encoding || encoding === "identity";
  if (!isIdentity && encoding !== "gzip") {
    throw Object.assign(new Error("Unsupported Content-Encoding"), { status: 415 });
  }
  const wireLimit = isIdentity ? MAX_UNCOMPRESSED_BYTES : MAX_COMPRESSED_BYTES;
  const contentLength = Number(request.headers.get("content-length") || "0");
  if (!Number.isFinite(contentLength) || contentLength < 0) {
    throw Object.assign(new Error("Invalid Content-Length"), { status: 400 });
  }
  if (contentLength > wireLimit) {
    throw Object.assign(
      new Error(isIdentity ? "Uncompressed payload exceeds 512 KiB" : "Compressed payload exceeds 128 KiB"),
      { status: 413 }
    );
  }
  const rawBuf = new Uint8Array(await request.arrayBuffer());
  if (rawBuf.byteLength > wireLimit) {
    throw Object.assign(
      new Error(isIdentity ? "Uncompressed payload exceeds 512 KiB" : "Compressed payload exceeds 128 KiB"),
      { status: 413 }
    );
  }
  if (isIdentity) {
    return new TextDecoder().decode(rawBuf);
  }
  const ds = new DecompressionStream("gzip");
  const stream = new Blob([rawBuf]).stream().pipeThrough(ds);
  const reader = stream.getReader();
  const chunks = [];
  let total = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      total += value.byteLength;
      const ratioExceeded =
        total > ZIP_RATIO_MIN_BYTES &&
        rawBuf.byteLength > 0 &&
        (total / rawBuf.byteLength) > MAX_ZIP_RATIO_OVER_64K;
      if (total > MAX_UNCOMPRESSED_BYTES || ratioExceeded) {
        await reader.cancel();
        throw Object.assign(new Error("Decompressed payload exceeds cap or zip-bomb ratio"), { status: 413 });
      }
      chunks.push(value);
    }
  } catch (err) {
    if (err && err.status) throw err;
    throw Object.assign(new Error("Malformed gzip payload"), { status: 400 });
  }
  const merged = new Uint8Array(total);
  let offset = 0;
  for (const c of chunks) {
    merged.set(c, offset);
    offset += c.byteLength;
  }
  return new TextDecoder().decode(merged);
}

const counter = value => Number.isInteger(value) && value >= 0;
const matches = pattern => value => typeof value === "string" && pattern.test(value);
const requiredFields = {
  schema_version: matches(/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/),
  event_id: matches(/^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i),
  event_name: value => typeof value === "string" && value.length <= 96 && /^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,4}$/.test(value),
  session_id: matches(/^[A-Za-z0-9_-]{8,64}$/),
  player_hash: matches(/^(anon_session:[A-Za-z0-9_-]{8,64}|p_[0-9a-f]{32,64})$/),
  event_seq: counter,
  session_mono_ms: counter,
  client_ts_ms: counter,
  build_sha: matches(/^[A-Za-z0-9._-]{4,40}$/),
  platform: value => ["windows", "linux", "steamos_deck", "macos", "ios", "android", "ps5", "xbox_gdk", "switch", "web", "headless_bot"].includes(value),
  ruleset_rev: matches(/^[A-Za-z0-9._-]{1,48}$/),
  consent_tier: value => ["strictly_necessary", "consented_analytics"].includes(value),
  source_trust: value => ["c2s_attested", "c2s_unattested", "s2s_ledger"].includes(value),
  priority: value => [0, 1, 2].includes(value),
  payload: value => Object.keys(value).length <= 32,
};
const fields = {
  ...requiredFields,
  batch_sent_mono_ms: counter,
  server_received_at_ms: counter,
  corrected_ts_ms: counter,
  clock_skew_clamped: value => typeof value === "boolean",
  persisted_session_flag: value => typeof value === "boolean",
  engine: value => ["godot4", "unity6", "unreal5", "web_ts", "custom", "s2s_backend"].includes(value),
  client_dropped_events_total: counter,
  country_code: matches(/^[A-Z]{2}$/),
};

function validEnvelope(event) {
  return Object.keys(requiredFields).every(key => Object.hasOwn(event, key)) &&
    Object.keys(event).every(key => Object.hasOwn(fields, key) && fields[key](event[key]));
}

function scanNoPii(obj, depth = 0) {
  if (depth > 6) return "nesting_depth_exceeded";
  if (!obj || typeof obj !== "object") return null;
  for (const [k, v] of Object.entries(obj)) {
    if (FORBIDDEN_PII_KEYS.has(k.toLowerCase())) return "forbidden_pii_key";
    if (typeof v === "string") {
      if (EMAIL_RE.test(v) || IPV4_RE.test(v) || JWT_RE.test(v) || HOME_PATH_RE.test(v)) {
        return "pii_value_pattern";
      }
    } else if (v && typeof v === "object") {
      const nested = scanNoPii(v, depth + 1);
      if (nested) return nested;
    }
  }
  return null;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const nowMs = Date.now();

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: buildCorsHeaders(request, env) });
    }

    // WHY(spec): ISO 3166-1 country is resolved in RAM; CF-Connecting-IP and User-Agent are never persisted.
    const countryCode = (request.cf && typeof request.cf.country === "string" && /^[A-Z]{2}$/.test(request.cf.country))
      ? request.cf.country
      : undefined;

    if (request.method === "POST" && url.pathname === "/v1/telemetry/session") {
      if (!env || !env.JWT_SECRET) {
        return jsonWithCors(request, env, { error: "server_misconfigured" }, 500);
      }
      const body = await request.json().catch(() => ({}));
      const rawSha = String(body.build_sha || "").replace(/[^A-Za-z0-9._-]/g, "").slice(0, 40);
      const buildSha = rawSha.length >= 4 ? rawSha : "dev-local";
      const sessionId = "s_" + crypto.randomUUID().replace(/-/g, "").slice(0, 24);
      let playerHash = `anon_session:${sessionId}`;
      let trust = "c2s_unattested";

      if (body.provider_uid && env.KMS_PEPPER) {
        const digest = await hmacHex(env.KMS_PEPPER, String(body.provider_uid));
        playerHash = `p_${digest}`;
        const attested = await verifyPlatformTicket(env, body.provider_uid, body.platform_ticket);
        trust = attested ? "c2s_attested" : "c2s_unattested";
      }

      const exp = Math.floor(nowMs / 1000) + SESSION_TTL_SEC;
      const token = await signToken(env.JWT_SECRET, {
        sub: playerHash,
        sid: sessionId,
        bld: buildSha,
        trust,
        exp
      });
      return jsonWithCors(request, env, {
        token,
        session_id: sessionId,
        player_hash: playerHash,
        server_ts_ms: nowMs,
        expires_in_sec: SESSION_TTL_SEC
      });
    }

    if (request.method === "POST" && url.pathname === "/v1/telemetry/batch") {
      const claims = await verifyToken(env.JWT_SECRET, request.headers.get("authorization"));
      if (!claims) return jsonWithCors(request, env, { error: "unauthorized" }, 401);

      if (env.TOMBSTONES_KV && (await env.TOMBSTONES_KV.get(claims.sub))) {
        return jsonWithCors(request, env, { accepted: 0, quarantined: 0, tombstoned: true }, 202);
      }

      let text;
      try {
        text = await readBoundedBody(request);
      } catch (err) {
        return jsonWithCors(request, env, { error: err.message }, err.status || 400);
      }

      const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
      const clean = [];
      const quarantined = [];

      const reject = reason => quarantined.push({ server_received_at_ms: nowMs, reason });
      for (const line of lines) {
        let ev;
        try {
          ev = JSON.parse(line);
        } catch {
          reject("invalid_json");
          continue;
        }
        if (!ev || typeof ev !== "object" || Array.isArray(ev)) {
          reject("non_object_event");
          continue;
        }
        if (ev.event_name === "economy.ledger.mutation" && claims.trust !== "s2s_ledger") {
          reject("c2s_economy_mutation_rejected");
          continue;
        }
        if (!ev.payload || typeof ev.payload !== "object" || Array.isArray(ev.payload)) {
          reject("invalid_payload_object");
          continue;
        }
        const piiErr = scanNoPii(ev.payload);
        if (piiErr || !validEnvelope(ev)) {
          reject(piiErr || "schema_error");
          continue;
        }
        let corrected;
        let clamped = false;
        if (ev.persisted_session_flag === true && typeof ev.client_ts_ms === "number" && Number.isFinite(ev.client_ts_ms)) {
          corrected = ev.client_ts_ms;
        } else {
          const batchSentMono = typeof ev.batch_sent_mono_ms === "number" ? ev.batch_sent_mono_ms : ev.session_mono_ms;
          const dwellMs = Math.max(0, batchSentMono - ev.session_mono_ms);
          corrected = nowMs - dwellMs;
        }
        if (corrected < nowMs - MAX_SKEW_PAST_MS) {
          corrected = nowMs - MAX_SKEW_PAST_MS;
          clamped = true;
        } else if (corrected > nowMs + 5000) {
          corrected = nowMs;
          clamped = true;
        } else if (corrected > nowMs) {
          corrected = nowMs;
        }
        ev.player_hash = claims.sub;
        ev.session_id = claims.sid;
        ev.source_trust = claims.trust;
        ev.server_received_at_ms = nowMs;
        ev.corrected_ts_ms = corrected;
        ev.clock_skew_clamped = clamped;
        if (countryCode) ev.country_code = countryCode;
        clean.push(ev);
      }

      if (clean.length && !env.TELEMETRY_PIPELINE && !env.TELEMETRY_R2) {
        return jsonWithCors(request, env, { error: "storage_unavailable" }, 503);
      }
      const dt = new Date(nowMs).toISOString().slice(0, 10);
      if (clean.length > 0 && env.TELEMETRY_PIPELINE) {
        await env.TELEMETRY_PIPELINE.send(clean);
      } else if (clean.length > 0 && env.TELEMETRY_R2) {
        const key = `events/dt=${dt}/${nowMs}_${crypto.randomUUID()}.jsonl`;
        await env.TELEMETRY_R2.put(key, clean.map((r) => JSON.stringify(r)).join("\n") + "\n");
      }

      if (quarantined.length > 0 && env.TELEMETRY_R2) {
        const qKey = `quarantine/dt=${dt}/${nowMs}_${crypto.randomUUID()}.jsonl`;
        await env.TELEMETRY_R2.put(qKey, quarantined.map((r) => JSON.stringify(r)).join("\n") + "\n");
      }

      return jsonWithCors(request, env, {
        accepted: clean.length,
        quarantined: quarantined.length,
        server_ts_ms: nowMs
      }, 202);
    }

    return jsonWithCors(request, env, { error: "not_found" }, 404);
  }
};
