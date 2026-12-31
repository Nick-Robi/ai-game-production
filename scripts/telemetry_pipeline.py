#!/usr/bin/env python3

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass, field
from datetime import datetime, timezone
import gzip
import hashlib
import hmac
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import statistics
import sys
import threading
from typing import Any
import uuid
import zlib

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.pipeline_experiment_stats import _chi2_sf, check_srm, cuped_adjust, msprt_test

SCHEMA_VERSION = "1.0.0"
MAX_COMPRESSED_BYTES = 131072
MAX_UNCOMPRESSED_BYTES = 524288
MAX_ZIP_RATIO_OVER_64K = 20.0
MAX_SKEW_PAST_MS = 7 * 24 * 60 * 60 * 1000
MAX_FUTURE_TOLERANCE_MS = 5000
SESSION_TTL_SEC = 900

SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
EVENT_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,4}$")
SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
PLAYER_HASH_RE = re.compile(r"^(anon_session:[A-Za-z0-9_-]{8,64}|p_[0-9a-f]{32,64})$")
BUILD_SHA_RE = re.compile(r"^[A-Za-z0-9._-]{4,40}$")
RULESET_RE = re.compile(r"^[A-Za-z0-9._-]{1,48}$")

ALLOWED_PLATFORMS = frozenset({
    "windows", "linux", "steamos_deck", "macos", "ios", "android",
    "ps5", "xbox_gdk", "switch", "web", "headless_bot",
})
ALLOWED_ENGINES = frozenset({"godot4", "unity6", "unreal5", "web_ts", "custom", "s2s_backend"})
ALLOWED_CONSENT_TIERS = frozenset({"strictly_necessary", "consented_analytics"})
ALLOWED_SOURCE_TRUST = frozenset({"c2s_attested", "c2s_unattested", "s2s_ledger"})
ALLOWED_ENVELOPE_KEYS = frozenset({
    "schema_version", "event_id", "event_name", "session_id", "player_hash",
    "event_seq", "session_mono_ms", "batch_sent_mono_ms", "client_ts_ms",
    "server_received_at_ms", "corrected_ts_ms", "clock_skew_clamped",
    "persisted_session_flag", "build_sha", "platform", "engine", "ruleset_rev",
    "consent_tier", "source_trust", "priority", "client_dropped_events_total",
    "country_code", "payload",
})
FORBIDDEN_PII_KEYS = frozenset({
    "email", "user_email", "ip", "ip_address", "client_ip", "ipv4", "ipv6",
    "mac_address", "idfa", "idfv", "gaid", "advertising_id", "ad_id", "hwid",
    "device_serial", "imei", "steam_id_raw", "persona_name", "username",
    "real_name", "full_name", "phone", "phone_number", "gps_lat", "gps_lon",
    "latitude", "longitude", "chat_text", "raw_chat", "voice_print",
    "face_geometry", "auth_token", "access_token", "refresh_token",
    "password", "secret_key",
})
QUARANTINE_REASON_CODES = frozenset({
    "invalid_json", "invalid_envelope", "pii_detected", "c2s_economy_mutation_rejected",
    "invalid_payload_object", "schema_conditional_failed", "invalid_event",
})

EMAIL_VALUE_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IPV4_VALUE_RE = re.compile(
    r"(?<!\d)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d)"
)
JWT_VALUE_RE = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
HOME_PATH_VALUE_RE = re.compile(r"(?:[A-Za-z]:\\Users\\[^\\\s]+|/Users/[^/\s]+|/home/[^/\s]+)")

ENGINE_CLIENT_TARGETS: dict[str, tuple[str, str]] = {
    "custom": ("custom_telemetry_client.h", "game/telemetry/studio_telemetry_client.h"),
    "godot": ("godot_telemetry_client.gd", "game/telemetry/TelemetryClient.gd"),
    "unity": ("unity_telemetry_client.cs", "game/unity/Assets/Telemetry/TelemetryClient.cs"),
    "unreal": ("unreal_telemetry_subsystem.h", "game/unreal/Source/Telemetry/StudioTelemetrySubsystem.h"),
    "web": ("web_telemetry_client.ts", "game/src/telemetry/telemetryClient.ts"),
}


def skill_resources_dir() -> Path:
    return (
        Path(__file__).resolve().parents[1]
        / ".agents"
        / "skills"
        / "telemetry-analyst"
        / "resources"
    )


def hmac_sha256_hex(secret: str, message: str) -> str:
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def pseudonymize_player(pepper: str, provider_uid: str) -> str:
    return "p_" + hmac_sha256_hex(pepper, provider_uid)


def mint_platform_ticket(ticket_secret: str, provider_uid: str) -> str:
    return hmac_sha256_hex(ticket_secret, provider_uid.strip())


def verify_platform_ticket(
    provider_uid: str,
    ticket: Any,
    *,
    ticket_secret: str | None = None,
    require_signed: bool = False,
) -> bool:
    if not isinstance(ticket, str):
        return False
    cleaned = ticket.strip()
    if len(cleaned) < 8 or len(cleaned) > 1024:
        return False
    if ticket_secret:
        expected = mint_platform_ticket(ticket_secret, provider_uid)
        return hmac.compare_digest(cleaned, expected)
    if require_signed:
        return False
    return bool(re.match(r"^[A-Za-z0-9._:-]{8,1024}$", cleaned))


def mint_session_token(
    secret: str,
    *,
    player_hash: str,
    session_id: str,
    build_sha: str,
    trust: str,
    now_ms: int | None = None,
    ttl_sec: int = SESSION_TTL_SEC,
) -> str:
    now = now_ms if now_ms is not None else int(datetime.now(timezone.utc).timestamp() * 1000)
    claims = {
        "sub": player_hash,
        "sid": session_id,
        "bld": build_sha,
        "trust": trust,
        "exp": (now // 1000) + ttl_sec,
    }
    raw = json.dumps(claims, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac_sha256_hex(secret, b64)
    return f"{b64}.{sig}"


def verify_session_token(
    secret: str, bearer_header: str | None, *, now_ms: int | None = None
) -> dict[str, Any] | None:
    if not bearer_header or not bearer_header.startswith("Bearer "):
        return None
    token = bearer_header[7:].strip()
    if "." not in token:
        return None
    b64, sig = token.split(".", 1)
    expected = hmac_sha256_hex(secret, b64)
    if not hmac.compare_digest(sig, expected):
        return None
    padding = "=" * ((4 - len(b64) % 4) % 4)
    try:
        claims = json.loads(base64.urlsafe_b64decode(b64 + padding).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(claims, dict):
        return None
    now_sec = (
        (now_ms // 1000)
        if now_ms is not None
        else int(datetime.now(timezone.utc).timestamp())
    )
    exp = claims.get("exp")
    if not isinstance(exp, int) or now_sec > exp:
        return None
    return claims


def reconstruct_server_timestamp(
    *,
    server_received_at_ms: int,
    session_mono_ms: int,
    batch_sent_mono_ms: int | None,
    client_ts_ms: int | None = None,
    persisted_session_flag: bool = False,
) -> tuple[int, bool]:
    clamped = False
    if persisted_session_flag and isinstance(client_ts_ms, int):
        candidate = client_ts_ms
    else:
        sent_mono = batch_sent_mono_ms if isinstance(batch_sent_mono_ms, int) else session_mono_ms
        if session_mono_ms > sent_mono + MAX_FUTURE_TOLERANCE_MS:
            return server_received_at_ms, True
        dwell_ms = max(0, sent_mono - session_mono_ms)
        candidate = server_received_at_ms - dwell_ms

    min_allowed = server_received_at_ms - MAX_SKEW_PAST_MS
    max_allowed = server_received_at_ms + MAX_FUTURE_TOLERANCE_MS
    if candidate < min_allowed:
        candidate = min_allowed
        clamped = True
    elif candidate > max_allowed:
        candidate = server_received_at_ms
        clamped = True
    elif candidate > server_received_at_ms:
        candidate = server_received_at_ms
    return candidate, clamped


def _scan_string_pii(text: str, path: str, label: str) -> list[str]:
    errs: list[str] = []
    if EMAIL_VALUE_RE.search(text):
        errs.append(f"{path}: {label} matches email PII pattern")
    if IPV4_VALUE_RE.search(text):
        errs.append(f"{path}: {label} matches IPv4 PII pattern")
    if JWT_VALUE_RE.search(text):
        errs.append(f"{path}: {label} matches bearer/JWT token pattern")
    if HOME_PATH_VALUE_RE.search(text):
        errs.append(f"{path}: {label} leaks OS user home path")
    return errs


def _scan_no_pii(node: Any, path: str = "payload", depth: int = 0) -> list[str]:
    errors: list[str] = []
    if depth > 6:
        return [f"{path}: nesting depth exceeds 6"]
    if isinstance(node, dict):
        for raw_k, val in node.items():
            key_str = str(raw_k)
            norm_k = key_str.strip().lower()
            key_path = f"{path}.{key_str[:24]}" if len(key_str) > 64 else f"{path}.{key_str}"
            if norm_k in FORBIDDEN_PII_KEYS:
                errors.append(f"{key_path}: forbidden PII field")
            errors.extend(_scan_string_pii(key_str, key_path, "key"))
            if len(key_str) > 64:
                errors.append(f"{key_path}...: key exceeds 64 chars")
            errors.extend(_scan_no_pii(val, key_path, depth + 1))
    elif isinstance(node, list):
        if len(node) > 64:
            errors.append(f"{path}: array exceeds 64 items")
        for idx, item in enumerate(node[:64]):
            errors.extend(_scan_no_pii(item, f"{path}[{idx}]", depth + 1))
    elif isinstance(node, str):
        if len(node) > 512:
            errors.append(f"{path}: string value exceeds 512 chars")
        errors.extend(_scan_string_pii(node, path, "value"))
    elif isinstance(node, float) and (math.isnan(node) or math.isinf(node)):
        errors.append(f"{path}: non-finite float (NaN/Inf)")
    return errors


def _classify_quarantine_reasons(errs: list[str]) -> list[str]:
    codes: list[str] = []
    joined = "\n".join(errs).lower()
    if "pii" in joined or "home path" in joined or "jwt" in joined:
        codes.append("pii_detected")
    if "s2s_ledger" in joined:
        codes.append("c2s_economy_mutation_rejected")
    if "payload: must be a json object" in joined:
        codes.append("invalid_payload_object")
    if any(p in joined for p in ("ftue.step.complete", "level.spatial.sample", "economy.ledger.mutation", "perf.frame.window", "perf.hitch.spike", "experiment.arm.outcome")):
        codes.append("schema_conditional_failed")
    if any(p in joined for p in ("missing required field", "unexpected envelope", "event must be a json object")):
        codes.append("invalid_envelope")
    return [c for c in codes if c in QUARANTINE_REASON_CODES] or ["invalid_event"]


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and -sys.float_info.max <= v <= sys.float_info.max


def validate_event(
    event: Any, *, require_s2s_economy: bool = True
) -> list[str]:
    if not isinstance(event, dict):
        return ["event must be a JSON object"]

    errors: list[str] = []
    for raw_k, val in event.items():
        if raw_k == "payload":
            continue
        k_str = str(raw_k)
        k_path = f"envelope.{k_str[:24]}" if len(k_str) > 64 else f"envelope.{k_str}"
        if k_str.strip().lower() in FORBIDDEN_PII_KEYS:
            errors.append(f"{k_path}: forbidden PII field")
        errors.extend(_scan_string_pii(k_str, k_path, "key"))
        if isinstance(val, str):
            errors.extend(_scan_string_pii(val, k_path, "value"))
        elif isinstance(val, (dict, list)):
            errors.extend(_scan_no_pii(val, k_path, depth=1))

    unknown = set(event.keys()) - ALLOWED_ENVELOPE_KEYS
    if unknown:
        errors.append(f"unexpected envelope properties: {sorted(unknown)}")

    required = (
        "schema_version", "event_id", "event_name", "session_id", "player_hash",
        "event_seq", "session_mono_ms", "client_ts_ms", "build_sha", "platform",
        "ruleset_rev", "consent_tier", "source_trust", "priority", "payload",
    )
    missing_req = [req for req in required if req not in event]
    for req in missing_req:
        errors.append(f"missing required field '{req}'")
    if missing_req or unknown:
        if isinstance(event.get("payload"), dict):
            errors.extend(_scan_no_pii(event["payload"]))
        return errors

    if not isinstance(event["schema_version"], str) or not SEMVER_RE.match(event["schema_version"]):
        errors.append("schema_version: invalid semver")
    if not isinstance(event["event_id"], str) or not UUID_RE.match(event["event_id"]):
        errors.append("event_id: invalid UUID")
    if not isinstance(event["event_name"], str) or not EVENT_NAME_RE.match(event["event_name"]):
        errors.append("event_name: must match hierarchical domain.noun[.verb] pattern")
    if not isinstance(event["session_id"], str) or not SESSION_ID_RE.match(event["session_id"]):
        errors.append("session_id: invalid format")
    if not isinstance(event["player_hash"], str) or not PLAYER_HASH_RE.match(event["player_hash"]):
        errors.append("player_hash: must be 'p_<hex>' or 'anon_session:<id>' (zero raw account IDs)")
    if not _is_int(event["event_seq"]) or event["event_seq"] < 0:
        errors.append("event_seq: must be integer >= 0")
    if not _is_int(event["session_mono_ms"]) or event["session_mono_ms"] < 0:
        errors.append("session_mono_ms: must be integer >= 0")
    if "batch_sent_mono_ms" in event and (
        not _is_int(event["batch_sent_mono_ms"]) or event["batch_sent_mono_ms"] < 0
    ):
        errors.append("batch_sent_mono_ms: must be integer >= 0")
    if not _is_int(event["client_ts_ms"]) or event["client_ts_ms"] < 0:
        errors.append("client_ts_ms: must be integer >= 0")
    if not isinstance(event["build_sha"], str) or not BUILD_SHA_RE.match(event["build_sha"]):
        errors.append("build_sha: invalid format")
    if not isinstance(event["platform"], str) or event["platform"] not in ALLOWED_PLATFORMS:
        errors.append(f"platform: unsupported '{event['platform']}'")
    if "engine" in event and (not isinstance(event["engine"], str) or event["engine"] not in ALLOWED_ENGINES):
        errors.append(f"engine: unsupported '{event['engine']}'")
    if not isinstance(event["ruleset_rev"], str) or not RULESET_RE.match(event["ruleset_rev"]):
        errors.append("ruleset_rev: invalid format")
    if not isinstance(event["consent_tier"], str) or event["consent_tier"] not in ALLOWED_CONSENT_TIERS:
        errors.append(f"consent_tier: invalid '{event['consent_tier']}'")
    if not isinstance(event["source_trust"], str) or event["source_trust"] not in ALLOWED_SOURCE_TRUST:
        errors.append(f"source_trust: invalid '{event['source_trust']}'")
    if not _is_int(event["priority"]) or event["priority"] not in (0, 1, 2):
        errors.append("priority: must be 0, 1, or 2")
    if "persisted_session_flag" in event and not isinstance(event["persisted_session_flag"], bool):
        errors.append("persisted_session_flag: must be boolean")
    if "client_dropped_events_total" in event and (
        not _is_int(event["client_dropped_events_total"]) or event["client_dropped_events_total"] < 0
    ):
        errors.append("client_dropped_events_total: must be integer >= 0")
    if "country_code" in event and (
        not isinstance(event["country_code"], str)
        or not re.match(r"^[A-Z]{2}$", event["country_code"])
    ):
        errors.append("country_code: must be ISO-3166 alpha-2")

    payload = event["payload"]
    if not isinstance(payload, dict):
        errors.append("payload: must be a JSON object")
        return errors
    if len(payload) > 32:
        errors.append("payload: exceeds 32 keys")

    errors.extend(_scan_no_pii(payload))

    ev_name = event["event_name"]
    if ev_name == "ftue.step.complete":
        for k in ("step_id", "step_index", "duration_ms"):
            if k not in payload:
                errors.append(f"ftue.step.complete missing payload.{k}")
        if "step_id" in payload and (not isinstance(payload["step_id"], str) or not (1 <= len(payload["step_id"]) <= 64)):
            errors.append("ftue.step.complete payload.step_id must be 1..64 char string")
        if "step_index" in payload and (not _is_int(payload["step_index"]) or not (0 <= payload["step_index"] <= 500)):
            errors.append("ftue.step.complete payload.step_index must be integer in [0, 500]")
        if "duration_ms" in payload and (not _is_int(payload["duration_ms"]) or payload["duration_ms"] < 0):
            errors.append("ftue.step.complete payload.duration_ms must be integer >= 0")
        if "input_device" in payload and payload["input_device"] not in ("gamepad", "kb_mouse", "touch", "bot"):
            errors.append("ftue.step.complete payload.input_device invalid enum")
        if "assist_active" in payload and not isinstance(payload["assist_active"], bool):
            errors.append("ftue.step.complete payload.assist_active must be boolean")
    elif ev_name == "level.spatial.sample":
        for k in ("zone_id", "kind", "x", "y", "z", "dwell_s"):
            if k not in payload:
                errors.append(f"level.spatial.sample missing payload.{k}")
        if "zone_id" in payload and (not isinstance(payload["zone_id"], str) or not (1 <= len(payload["zone_id"]) <= 64)):
            errors.append("level.spatial.sample payload.zone_id must be 1..64 char string")
        if payload.get("kind") not in ("traverse", "death", "stall", "oob"):
            errors.append("level.spatial.sample invalid payload.kind")
        for coord in ("x", "y", "z"):
            if coord in payload and (not _is_num(payload[coord]) or not (-100000 <= float(payload[coord]) <= 100000)):
                errors.append(f"level.spatial.sample payload.{coord} must be finite number in [-100000, 100000]")
        if "dwell_s" in payload and (not _is_num(payload["dwell_s"]) or not (0.0 <= float(payload["dwell_s"]) <= 3600.0)):
            errors.append("level.spatial.sample payload.dwell_s must be in [0, 3600]")
        if "tortuosity" in payload and (not _is_num(payload["tortuosity"]) or not (1.0 <= float(payload["tortuosity"]) <= 1000.0)):
            errors.append("level.spatial.sample payload.tortuosity must be in [1, 1000]")
        if "cause_id" in payload and (not isinstance(payload["cause_id"], str) or len(payload["cause_id"]) > 64):
            errors.append("level.spatial.sample payload.cause_id must be <= 64 char string")
    elif ev_name == "economy.ledger.mutation":
        if require_s2s_economy and event["source_trust"] != "s2s_ledger":
            errors.append("economy.ledger.mutation requires source_trust == 's2s_ledger'")
        for k in ("currency_id", "flow_type", "amount", "balance_after", "reason_code", "txn_uuid_v7"):
            if k not in payload:
                errors.append(f"economy.ledger.mutation missing payload.{k}")
        if "currency_id" in payload and (not isinstance(payload["currency_id"], str) or not (1 <= len(payload["currency_id"]) <= 48)):
            errors.append("economy.ledger.mutation payload.currency_id must be 1..48 char string")
        if "reason_code" in payload and (not isinstance(payload["reason_code"], str) or not (1 <= len(payload["reason_code"]) <= 64)):
            errors.append("economy.ledger.mutation payload.reason_code must be 1..64 char string")
        if "progression_band" in payload and (not isinstance(payload["progression_band"], str) or len(payload["progression_band"]) > 32):
            errors.append("economy.ledger.mutation payload.progression_band must be <= 32 char string")
        txn = payload.get("txn_uuid_v7")
        if not isinstance(txn, str) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", txn, re.I):
            errors.append("economy.ledger.mutation payload.txn_uuid_v7 must be UUIDv7")
        if payload.get("flow_type") not in ("faucet", "sink"):
            errors.append("economy.ledger.mutation payload.flow_type must be faucet or sink")
        if "amount" in payload and (not _is_num(payload["amount"]) or float(payload["amount"]) <= 0):
            errors.append("economy.ledger.mutation payload.amount must be > 0")
        if "balance_after" in payload and (not _is_num(payload["balance_after"]) or float(payload["balance_after"]) < 0):
            errors.append("economy.ledger.mutation payload.balance_after must be >= 0")
    elif ev_name == "perf.frame.window":
        for k in ("window_s", "frame_count", "p50_ms", "p95_ms", "p99_ms", "hitch_gt_33ms"):
            if k not in payload:
                errors.append(f"perf.frame.window missing payload.{k}")
        if "window_s" in payload and (not _is_num(payload["window_s"]) or not (0.0 < float(payload["window_s"]) <= 300.0)):
            errors.append("perf.frame.window payload.window_s must be in (0, 300]")
        for num_k in ("p50_ms", "p95_ms", "p99_ms"):
            if num_k in payload and (not _is_num(payload[num_k]) or not (0.0 <= float(payload[num_k]) <= 10000.0)):
                errors.append(f"perf.frame.window payload.{num_k} must be finite number in [0, 10000]")
        if "frame_count" in payload and (not _is_int(payload["frame_count"]) or payload["frame_count"] < 1):
            errors.append("perf.frame.window payload.frame_count must be integer >= 1")
        for int_k in ("hitch_gt_33ms", "pso_pending"):
            if int_k in payload and (not _is_int(payload[int_k]) or payload[int_k] < 0):
                errors.append(f"perf.frame.window payload.{int_k} must be integer >= 0")
        if "ram_mb" in payload and (not _is_num(payload["ram_mb"]) or float(payload["ram_mb"]) < 0):
            errors.append("perf.frame.window payload.ram_mb must be finite number >= 0")
    elif ev_name == "perf.hitch.spike":
        for k in ("frame_dt_ms", "zone_id", "breadcrumbs"):
            if k not in payload:
                errors.append(f"perf.hitch.spike missing payload.{k}")
        if "frame_dt_ms" in payload and (not _is_num(payload["frame_dt_ms"]) or not (33.3 <= float(payload["frame_dt_ms"]) <= 60000.0)):
            errors.append("perf.hitch.spike payload.frame_dt_ms must be in [33.3, 60000]")
        if "zone_id" in payload and (not isinstance(payload["zone_id"], str) or not (1 <= len(payload["zone_id"]) <= 64)):
            errors.append("perf.hitch.spike payload.zone_id must be 1..64 char string")
        if "pso_compiled_in_frame" in payload and (not _is_int(payload["pso_compiled_in_frame"]) or payload["pso_compiled_in_frame"] < 0):
            errors.append("perf.hitch.spike payload.pso_compiled_in_frame must be integer >= 0")
        bcs = payload.get("breadcrumbs")
        if "breadcrumbs" in payload and (not isinstance(bcs, list) or len(bcs) > 16 or not all(isinstance(b, str) and len(b) <= 96 for b in bcs)):
            errors.append("perf.hitch.spike payload.breadcrumbs must be <= 16 strings of <= 96 chars")
    elif ev_name == "experiment.arm.outcome":
        for k in ("experiment_id", "variant", "pre_covariate_x", "post_metric_y"):
            if k not in payload:
                errors.append(f"experiment.arm.outcome missing payload.{k}")
        if "experiment_id" in payload and (not isinstance(payload["experiment_id"], str) or not (1 <= len(payload["experiment_id"]) <= 64)):
            errors.append("experiment.arm.outcome payload.experiment_id must be 1..64 char string")
        for key in ("pre_covariate_x", "post_metric_y"):
            if key in payload and not _is_num(payload[key]):
                errors.append(f"experiment.arm.outcome payload.{key} must be finite number")
        split = payload.get("expected_split", 0.5)
        if not _is_num(split) or not 0 < split < 1:
            errors.append("experiment.arm.outcome payload.expected_split must be between 0 and 1")
        if payload.get("variant") not in ("control", "treatment"):
            errors.append("experiment.arm.outcome payload.variant must be control or treatment")

    return errors


def slice_batch_prefix(events: list[dict[str, Any]], *, max_events: int = 250, max_bytes: int = MAX_UNCOMPRESSED_BYTES) -> tuple[list[dict[str, Any]], bytes, int]:
    if max_events <= 0 or max_bytes <= 0:
        raise ValueError("max_events and max_bytes must be > 0")
    selected: list[dict[str, Any]] = []
    chunks = bytearray()
    oversized_dropped = 0
    for ev in events:
        if len(selected) >= max_events:
            break
        encoded = (json.dumps(ev, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
        if len(encoded) > max_bytes:
            oversized_dropped += 1
            continue
        if len(chunks) + len(encoded) > max_bytes:
            break
        selected.append(ev)
        chunks.extend(encoded)
    return selected, bytes(chunks), oversized_dropped


def filter_queued_events(events: list[dict[str, Any]], *, consent: str, active_player_hash: str | None = None) -> tuple[list[dict[str, Any]], int]:
    if consent not in ("opted_out", "strictly_necessary", "consented_analytics"):
        raise ValueError(f"Unsupported consent state '{consent}'")
    kept: list[dict[str, Any]] = []
    for ev in events:
        if consent == "opted_out":
            continue
        if consent == "strictly_necessary" and ev.get("consent_tier") != "strictly_necessary":
            continue
        if active_player_hash is not None and ev.get("player_hash") != active_player_hash:
            continue
        kept.append(ev)
    return kept, len(events) - len(kept)


def purge_spool_on_transition(spool_dir: Path, *, consent: str, active_player_hash: str | None = None) -> dict[str, int]:
    if consent not in ("opted_out", "strictly_necessary", "consented_analytics"):
        raise ValueError(f"Unsupported consent state '{consent}'")
    purged_rows = retained_rows = files_touched = files_removed = 0
    if not spool_dir.is_dir():
        return {"purged_rows": 0, "retained_rows": 0, "files_touched": 0, "files_removed": 0}
    for spool_file in sorted(spool_dir.rglob("*.jsonl")):
        if spool_file.name == "tombstones.jsonl":
            continue
        kept_lines: list[str] = []
        changed = False
        for raw_line in spool_file.read_text(encoding="utf-8").splitlines():
            if not raw_line.strip():
                continue
            try:
                rec = json.loads(raw_line)
            except json.JSONDecodeError:
                purged_rows, changed = purged_rows + 1, True
                continue
            kept_list, dropped = filter_queued_events([rec] if isinstance(rec, dict) else [], consent=consent, active_player_hash=active_player_hash)
            if dropped or not kept_list:
                purged_rows, changed = purged_rows + 1, True
            else:
                kept_lines.append(raw_line)
                retained_rows += 1
        if changed:
            files_touched += 1
            if kept_lines:
                tmp_path = spool_file.with_suffix(".jsonl.tmp")
                tmp_path.write_text("\n".join(kept_lines) + "\n", encoding="utf-8")
                os.replace(tmp_path, spool_file)
            else:
                spool_file.unlink()
                files_removed += 1
    return {"purged_rows": purged_rows, "retained_rows": retained_rows, "files_touched": files_touched, "files_removed": files_removed}


def decompress_bounded_gzip(compressed_bytes: bytes) -> bytes:
    if len(compressed_bytes) > MAX_COMPRESSED_BYTES:
        raise ValueError("Compressed body exceeds 128 KiB ceiling")
    out = bytearray()
    with gzip.GzipFile(fileobj=io.BytesIO(compressed_bytes), mode="rb") as gz:
        while True:
            chunk = gz.read(8192)
            if not chunk:
                break
            out.extend(chunk)
            if len(out) > MAX_UNCOMPRESSED_BYTES:
                raise ValueError("Decompressed body exceeds 512 KiB ceiling")
            if (
                len(out) > 65536
                and len(compressed_bytes) > 0
                and (len(out) / len(compressed_bytes)) > MAX_ZIP_RATIO_OVER_64K
            ):
                raise ValueError("Gzip amplification ratio exceeds zip-bomb guard")
    return bytes(out)


def benjamini_hochberg(p_values: list[float], *, fdr_q: float = 0.05) -> list[dict[str, Any]]:
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda item: item[1])
    q_vals = [1.0] * m
    running_min = 1.0
    for rank_rev in range(m - 1, -1, -1):
        orig_idx, p = indexed[rank_rev]
        rank = rank_rev + 1
        adj = min(1.0, (m / rank) * p)
        running_min = min(running_min, adj)
        q_vals[orig_idx] = running_min
    return [
        {"index": i, "p_value": round(p_values[i], 8), "q_value": round(q_vals[i], 8), "reject_h0": q_vals[i] <= fdr_q}
        for i in range(m)
    ]


def kaplan_meier(observations: list[tuple[float, bool]]) -> list[dict[str, Any]]:
    if not observations:
        return []
    cleaned = [(max(0.0, float(t)), bool(ev)) for t, ev in observations]
    event_times = sorted({t for t, ev in cleaned if ev})
    survival = 1.0
    greenwood_sum = 0.0
    curve: list[dict[str, Any]] = []
    for t_i in event_times:
        n_i = sum(1 for t, _ in cleaned if t >= t_i)
        d_i = sum(1 for t, ev in cleaned if t == t_i and ev)
        survival *= 1.0 - (d_i / n_i)
        if n_i > d_i:
            greenwood_sum += d_i / (n_i * (n_i - d_i))
        se = survival * math.sqrt(greenwood_sum)
        curve.append(
            {
                "time": round(t_i, 4),
                "at_risk": n_i,
                "events": d_i,
                "survival": round(survival, 6),
                "greenwood_se": round(se, 6),
            }
        )
    return curve


def gini_coefficient(balances: list[float]) -> float:
    non_neg = sorted(max(0.0, float(b)) for b in balances)
    n = len(non_neg)
    total = sum(non_neg)
    if n == 0 or total <= 0.0:
        return 0.0
    weighted = sum((2 * (i + 1) - n - 1) * w for i, w in enumerate(non_neg))
    return round(max(0.0, min(1.0, weighted / (n * total))), 6)


def iter_jsonl_events(target: Path) -> list[tuple[Path, int, dict[str, Any] | None, str | None]]:
    files: list[Path] = []
    if target.is_file():
        files = [target]
    elif target.is_dir():
        files = sorted(
            p
            for p in target.rglob("*.jsonl")
            if "quarantine" not in p.parts and p.name != "tombstones.jsonl"
        )
    rows: list[tuple[Path, int, dict[str, Any] | None, str | None]] = []
    for path in files:
        for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
                rows.append((path, line_no, parsed, None))
            except json.JSONDecodeError as exc:
                rows.append((path, line_no, None, f"JSON syntax error: {exc.msg}"))
    return rows


def analyze_events(
    events: list[dict[str, Any]],
    *,
    cell_size_m: float = 2.0,
    prior_exposure_s: float = 10.0,
    quarantine_count: int = 0,
) -> dict[str, Any]:
    step_players: dict[tuple[int, str], set[str]] = {}
    step_durations: dict[tuple[int, str], list[int]] = {}
    all_sessions: set[str] = set()
    crash_sessions: set[str] = set()
    player_days_span: dict[str, list[float]] = {}
    player_churned_hint: dict[str, bool] = {}

    voxel_stats: dict[tuple[str, int, int, int], dict[str, float]] = {}

    total_faucets = 0.0
    total_sinks = 0.0
    flows: dict[str, list[float]] = {}
    latest_balance: dict[tuple[str, str], tuple[int, int, str, float]] = {}
    rejected_c2s_economy = 0

    p99_samples: list[float] = []
    total_hitches_gt_33 = 0

    experiments: dict[str, dict[str, Any]] = {}

    for ev in events:
        sid = str(ev.get("session_id", ""))
        phash = str(ev.get("player_hash", ""))
        name = str(ev.get("event_name", ""))
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        if sid:
            all_sessions.add(sid)

        ts_ms = ev.get("corrected_ts_ms")
        if not _is_int(ts_ms):
            ts_ms = ev.get("client_ts_ms") or 0
        if phash and isinstance(ts_ms, (int, float)):
            player_days_span.setdefault(phash, []).append(float(ts_ms) / 86_400_000.0)

        if name == "session.end" and isinstance(payload.get("churned"), bool):
            player_churned_hint[phash] = bool(payload["churned"])
        elif name.startswith("crash."):
            if sid:
                crash_sessions.add(sid)
        elif name == "ftue.step.complete":
            idx = int(payload.get("step_index", 0))
            step_id = str(payload.get("step_id", f"step_{idx}"))
            key = (idx, step_id)
            step_players.setdefault(key, set()).add(phash)
            if _is_num(payload.get("duration_ms")):
                step_durations.setdefault(key, []).append(int(payload["duration_ms"]))
        elif name == "level.spatial.sample":
            zone = str(payload.get("zone_id", "unknown"))
            vx = int(math.floor(float(payload.get("x", 0.0)) / cell_size_m))
            vy = int(math.floor(float(payload.get("y", 0.0)) / cell_size_m))
            vz = int(math.floor(float(payload.get("z", 0.0)) / cell_size_m))
            vkey = (zone, vx, vy, vz)
            bucket = voxel_stats.setdefault(
                vkey, {"dwell_s": 0.0, "deaths": 0.0, "stalls": 0.0, "oob": 0.0}
            )
            dwell = max(0.0, float(payload.get("dwell_s", 0.0)))
            bucket["dwell_s"] += dwell
            kind = payload.get("kind")
            tortuosity = float(payload.get("tortuosity", 1.0))
            if kind == "death":
                bucket["deaths"] += 1.0
            elif kind == "stall" or (dwell >= 10.0 and tortuosity >= 2.5):
                bucket["stalls"] += 1.0
            elif kind == "oob":
                bucket["oob"] += 1.0
        elif name == "economy.ledger.mutation":
            if ev.get("source_trust") != "s2s_ledger":
                rejected_c2s_economy += 1
            else:
                amt = float(payload.get("amount", 0.0))
                currency = str(payload.get("currency_id", ""))
                flow = flows.setdefault(currency, [0.0, 0.0])
                if payload.get("flow_type") == "faucet":
                    total_faucets += amt
                    flow[0] += amt
                elif payload.get("flow_type") == "sink":
                    total_sinks += amt
                    flow[1] += amt
                if _is_num(payload.get("balance_after")):
                    wallet = (phash, currency)
                    entry = (ts_ms, ev.get("event_seq", 0), str(ev.get("event_id", "")), float(payload["balance_after"]))
                    latest_balance[wallet] = max(latest_balance.get(wallet, entry), entry)
        elif name == "perf.frame.window":
            if _is_num(payload.get("p99_ms")):
                p99_samples.append(float(payload["p99_ms"]))
            total_hitches_gt_33 += int(payload.get("hitch_gt_33ms", 0))
        elif name == "experiment.arm.outcome":
            exp_id = str(payload.get("experiment_id", "default_exp"))
            variant = str(payload.get("variant", "control"))
            exp_rec = experiments.setdefault(
                exp_id,
                {
                    "control": [],
                    "treatment": [],
                    "expected_split": float(payload.get("expected_split", 0.5)),
                },
            )
            if variant in ("control", "treatment"):
                exp_rec[variant].append(
                    (float(payload.get("pre_covariate_x", 0.0)), float(payload.get("post_metric_y", 0.0)))
                )

    funnel_steps: list[dict[str, Any]] = []
    sorted_keys = sorted(step_players.keys())
    top_count = len(step_players[sorted_keys[0]]) if sorted_keys else 0
    prev_count = top_count
    for idx, step_id in sorted_keys:
        cnt = len(step_players[(idx, step_id)])
        durs = step_durations.get((idx, step_id), [0])
        step_conv = (cnt / prev_count) if prev_count > 0 else 0.0
        cum_conv = (cnt / top_count) if top_count > 0 else 0.0
        funnel_steps.append(
            {
                "step_index": idx,
                "step_id": step_id,
                "players": cnt,
                "step_conversion": round(step_conv, 4),
                "dropoff_pct": round((1.0 - step_conv) * 100.0, 2),
                "cumulative_conversion": round(cum_conv, 4),
                "median_duration_ms": int(statistics.median(durs)),
            }
        )
        prev_count = cnt

    total_deaths = sum(v["deaths"] for v in voxel_stats.values())
    total_dwell = sum(v["dwell_s"] for v in voxel_stats.values())
    baseline_hazard = total_deaths / max(1.0, total_dwell)
    hotspots: list[dict[str, Any]] = []
    for (zone, vx, vy, vz), stats in voxel_stats.items():
        eb_hazard = (stats["deaths"] + prior_exposure_s * baseline_hazard) / (
            stats["dwell_s"] + prior_exposure_s
        )
        hotspots.append(
            {
                "zone_id": zone,
                "voxel": [vx, vy, vz],
                "dwell_s": round(stats["dwell_s"], 2),
                "deaths": int(stats["deaths"]),
                "stalls": int(stats["stalls"]),
                "oob": int(stats["oob"]),
                "eb_death_hazard_per_s": round(eb_hazard, 6),
            }
        )
    hotspots.sort(key=lambda r: (r["eb_death_hazard_per_s"], r["stalls"]), reverse=True)

    max_global_day = max((max(ts_list) for ts_list in player_days_span.values()), default=0.0)
    km_inputs: list[tuple[float, bool]] = []
    d1_elig = d1_ret = d7_elig = d7_ret = d30_elig = d30_ret = 0
    for phash, days in player_days_span.items():
        d_min = min(days)
        d_max = max(days)
        span = max(0.0, d_max - d_min)
        horizon = max_global_day - d_min
        churned = player_churned_hint.get(phash, (max_global_day - d_max) >= 14.0)
        km_inputs.append((round(span, 2), churned))
        if horizon >= 1.0:
            d1_elig += 1
            if span >= 1.0:
                d1_ret += 1
        if horizon >= 7.0:
            d7_elig += 1
            if span >= 7.0:
                d7_ret += 1
        if horizon >= 30.0:
            d30_elig += 1
            if span >= 30.0:
                d30_ret += 1

    balances = [row[-1] for row in latest_balance.values()]
    m_active = sum(balances)
    sink_faucet_ratio = (total_sinks / total_faucets) if total_faucets > 0 else 1.0
    velocity = total_sinks / max(1.0, m_active)
    gini = gini_coefficient(balances)
    if sink_faucet_ratio < 0.85:
        econ_state = "inflation_risk"
    elif sink_faucet_ratio > 1.05:
        econ_state = "starvation_risk"
    else:
        econ_state = "healthy_band"

    exp_reports: dict[str, Any] = {}
    any_srm = False
    for exp_id, data in sorted(experiments.items()):
        ctrl = data["control"]
        trt = data["treatment"]
        split = float(data["expected_split"])
        srm = check_srm([len(ctrl), len(trt)], [1.0 - split, split])
        if srm["srm_detected"]:
            any_srm = True
        entry: dict[str, Any] = {
            "n_control": len(ctrl),
            "n_treatment": len(trt),
            "srm": srm,
            "status": "INVALIDATED_SRM" if srm["srm_detected"] else "VALID",
        }
        if len(ctrl) >= 2 and len(trt) >= 2:
            cuped = cuped_adjust(ctrl, trt)
            msprt = msprt_test(cuped["control_adjusted"], cuped["treatment_adjusted"])
            entry["cuped"] = {
                k: v
                for k, v in cuped.items()
                if k not in ("control_adjusted", "treatment_adjusted")
            }
            entry["msprt"] = msprt
        exp_reports[exp_id] = entry

    total_sess = len(all_sessions)
    crash_free_rate = (
        ((total_sess - len(crash_sessions)) / total_sess) if total_sess > 0 else 1.0
    )
    max_p99_ms = max(p99_samples) if p99_samples else 0.0
    median_p99_ms = statistics.median(p99_samples) if p99_samples else 0.0
    total_ingested = len(events) + quarantine_count
    quarantine_rate = (quarantine_count / total_ingested) if total_ingested > 0 else 0.0

    breaches: list[str] = []
    if not events:
        breaches.append("no_valid_events")
    if crash_free_rate < 0.995:
        breaches.append(f"crash_free_sessions={crash_free_rate:.4f} < 0.995")
    if median_p99_ms > 33.33:
        breaches.append(f"median_p99_frame_ms={median_p99_ms:.2f} > 33.33")
    if quarantine_rate > 0.005:
        breaches.append(f"quarantine_rate={quarantine_rate:.4f} > 0.005")
    if any_srm:
        breaches.append("experiment_srm_detected")
    currencies = {}
    for currency, (earned, spent) in sorted(flows.items()):
        ratio = spent / earned if earned else None
        currencies[currency] = {"faucets": earned, "sinks": spent, "sink_to_faucet_ratio": ratio}
        if ratio is None or not 0.85 <= ratio <= 1.10:
            value = "no_faucets" if ratio is None else f"{ratio:.3f}"
            breaches.append(f"sink_faucet_ratio={value} outside [0.85, 1.10] ({currency})")

    return {
        "total_events": len(events),
        "total_sessions": total_sess,
        "ftue_funnel": funnel_steps,
        "spatial_hotspots_top10": hotspots[:10],
        "retention_and_survival": {
            "d1": round(d1_ret / d1_elig, 4) if d1_elig else None,
            "d7": round(d7_ret / d7_elig, 4) if d7_elig else None,
            "d30": round(d30_ret / d30_elig, 4) if d30_elig else None,
            "kaplan_meier": kaplan_meier(km_inputs)[:15],
        },
        "economy_s2s": {
            "by_currency": currencies,
            "total_faucets": round(total_faucets, 2),
            "total_sinks": round(total_sinks, 2),
            "sink_to_faucet_ratio": round(sink_faucet_ratio, 4),
            "active_money_supply_m": round(m_active, 2),
            "velocity_v": round(velocity, 6),
            "active_wallet_gini": gini,
            "rejected_untrusted_c2s_economy_events": rejected_c2s_economy,
            "diagnosis": econ_state,
        },
        "performance": {
            "median_p99_ms": round(median_p99_ms, 2),
            "max_p99_ms": round(max_p99_ms, 2),
            "total_hitches_gt_33ms": total_hitches_gt_33,
        },
        "experiments": exp_reports,
        "canary_guardrails": {
            "crash_free_session_rate": round(crash_free_rate, 5),
            "quarantine_rate": round(quarantine_rate, 5),
            "breaches": breaches,
            "verdict": "HALT_ROLLBACK" if breaches else "PROMOTE",
        },
    }


def generate_duckdb_sql(parquet_glob: str = "events/dt=*/events_*.parquet") -> str:
    escaped_glob = parquet_glob.replace("'", "''")
    lower = parquet_glob.lower()
    if lower.endswith((".parquet", ".pq")) or "*.parquet" in lower or "*.pq" in lower:
        reader_expr = f"read_parquet('{escaped_glob}', hive_partitioning = true)"
    else:
        reader_expr = f"read_json_auto('{escaped_glob}', hive_partitioning = true)"
    return f"""-- DuckDB Local / R2 Lakehouse Analytics Queries (Zero-PII Envelope v1.0.0)
CREATE OR REPLACE VIEW telemetry_events AS
SELECT * FROM {reader_expr};

-- 1. Deduplicated FTUE Conversion Funnel
SELECT
    CAST(payload.step_index AS INTEGER) AS step_index,
    payload.step_id AS step_id,
    COUNT(DISTINCT player_hash) AS players,
    MEDIAN(CAST(payload.duration_ms AS BIGINT)) AS median_duration_ms
FROM telemetry_events
WHERE event_name = 'ftue.step.complete'
GROUP BY 1, 2
ORDER BY 1;

-- 2. Exposure-Normalized 3D Spatial Voxel Hazard Map (2m cells, Empirical Bayes alpha=10s)
WITH voxels AS (
    SELECT
        payload.zone_id AS zone_id,
        CAST(FLOOR(CAST(payload.x AS DOUBLE) / 2.0) AS BIGINT) AS vx,
        CAST(FLOOR(CAST(payload.y AS DOUBLE) / 2.0) AS BIGINT) AS vy,
        CAST(FLOOR(CAST(payload.z AS DOUBLE) / 2.0) AS BIGINT) AS vz,
        SUM(CAST(payload.dwell_s AS DOUBLE)) AS dwell_s,
        SUM(CASE WHEN payload.kind = 'death' THEN 1 ELSE 0 END) AS deaths,
        SUM(CASE WHEN payload.kind = 'stall' THEN 1 ELSE 0 END) AS stalls
    FROM telemetry_events
    WHERE event_name = 'level.spatial.sample'
    GROUP BY 1, 2, 3, 4
),
baseline AS (
    SELECT SUM(deaths) / GREATEST(1.0, SUM(dwell_s)) AS h0 FROM voxels
)
SELECT
    v.*,
    (v.deaths + 10.0 * b.h0) / (v.dwell_s + 10.0) AS eb_death_hazard_per_s
FROM voxels v CROSS JOIN baseline b
ORDER BY eb_death_hazard_per_s DESC
LIMIT 25;

-- 3. Authoritative S2S Economy Faucet/Sink Ratio (C2S events strictly excluded)
SELECT
    payload.currency_id AS currency_id,
    SUM(CASE WHEN payload.flow_type = 'faucet' THEN CAST(payload.amount AS DOUBLE) ELSE 0 END) AS faucets,
    SUM(CASE WHEN payload.flow_type = 'sink' THEN CAST(payload.amount AS DOUBLE) ELSE 0 END) AS sinks,
    SUM(CASE WHEN payload.flow_type = 'sink' THEN CAST(payload.amount AS DOUBLE) ELSE 0 END)
      / NULLIF(SUM(CASE WHEN payload.flow_type = 'faucet' THEN CAST(payload.amount AS DOUBLE) ELSE 0 END), 0) AS sink_faucet_ratio
FROM telemetry_events
WHERE event_name = 'economy.ledger.mutation' AND source_trust = 's2s_ledger'
GROUP BY 1;
"""


def load_tombstones(data_dir: Path) -> set[str]:
    tomb_path = data_dir / "tombstones.jsonl"
    if not tomb_path.is_file():
        return set()
    erased: set[str] = set()
    for line in tomb_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        ph = rec.get("player_hash")
        if isinstance(ph, str):
            erased.add(ph)
    return erased


def apply_tombstone_and_compact(
    data_dir: Path,
    *,
    player_hash: str | None = None,
    reason: str = "gdpr_art17",
    prune_older_than_days: int | None = None,
    now_ms: int | None = None,
) -> dict[str, int]:
    if prune_older_than_days is not None and (not _is_int(prune_older_than_days) or prune_older_than_days < 0):
        raise ValueError("prune_older_than_days must be a nonnegative integer")
    data_dir.mkdir(parents=True, exist_ok=True)
    now = now_ms if now_ms is not None else int(datetime.now(timezone.utc).timestamp() * 1000)
    erased = load_tombstones(data_dir)

    if player_hash:
        if not PLAYER_HASH_RE.match(player_hash):
            raise ValueError("player_hash must match 'p_<hex>' or 'anon_session:<id>'")
        if player_hash not in erased:
            tomb_path = data_dir / "tombstones.jsonl"
            entry = {
                "player_hash": player_hash,
                "reason": reason,
                "erased_at_utc": datetime.fromtimestamp(now / 1000.0, tz=timezone.utc).isoformat(),
            }
            with tomb_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
            erased.add(player_hash)

    cutoff_ms = (
        (now - prune_older_than_days * 86_400_000)
        if prune_older_than_days is not None
        else None
    )

    purged_rows = 0
    retained_rows = 0
    files_compacted = 0

    for jsonl_file in sorted(data_dir.rglob("*.jsonl")):
        if jsonl_file.name == "tombstones.jsonl":
            continue
        kept_lines: list[str] = []
        changed = False
        for raw_line in jsonl_file.read_text(encoding="utf-8").splitlines():
            if not raw_line.strip():
                continue
            try:
                rec = json.loads(raw_line)
            except json.JSONDecodeError:
                kept_lines.append(raw_line)
                continue
            rec_hash = rec.get("player_hash")
            rec_ts = rec.get("corrected_ts_ms") or rec.get("server_received_at_ms") or rec.get("client_ts_ms")
            drop_erased = isinstance(rec_hash, str) and rec_hash in erased
            drop_ttl = (
                cutoff_ms is not None
                and isinstance(rec_ts, (int, float))
                and int(rec_ts) < cutoff_ms
            )
            if drop_erased or drop_ttl:
                purged_rows += 1
                changed = True
            else:
                kept_lines.append(raw_line)
                retained_rows += 1
        if changed:
            files_compacted += 1
            if kept_lines:
                tmp_path = jsonl_file.with_suffix(".jsonl.tmp")
                tmp_path.write_text("\n".join(kept_lines) + "\n", encoding="utf-8")
                os.replace(tmp_path, jsonl_file)
            else:
                jsonl_file.unlink()

    return {
        "tombstone_count": len(erased),
        "purged_rows": purged_rows,
        "retained_rows": retained_rows,
        "files_compacted": files_compacted,
    }


def verify_privacy_manifest(manifest_path: Path) -> list[str]:
    if not manifest_path.is_file():
        return [f"{manifest_path}: file does not exist"]
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{manifest_path}: invalid JSON ({exc})"]

    errors: list[str] = []
    gov = doc.get("privacy_governance", {})
    if gov.get("eea_uk_eprivacy_art5_3_opt_in_required") is not True:
        errors.append("privacy_governance.eea_uk_eprivacy_art5_3_opt_in_required must be true")
    if gov.get("under_18_uk_aadc_high_privacy_default") is not True:
        errors.append("privacy_governance.under_18_uk_aadc_high_privacy_default must be true")
    if gov.get("edge_drop_raw_ip_and_user_agent") is not True:
        errors.append("privacy_governance.edge_drop_raw_ip_and_user_agent must be true")
    if gov.get("ai_model_training_on_telemetry") is not False:
        errors.append(
            "privacy_governance.ai_model_training_on_telemetry must be false without separate VPC/owner sign-off"
        )
    sla = gov.get("tombstone_compaction_sla_days")
    if not _is_int(sla) or not (1 <= sla <= 28):
        errors.append("privacy_governance.tombstone_compaction_sla_days must be in [1, 28] (<30d GDPR Art. 12(3))")

    coppa = gov.get("coppa_2026_retention_notice", {})
    if coppa.get("indefinite_retention_prohibited") is not True:
        errors.append("coppa_2026_retention_notice.indefinite_retention_prohibited must be true (16 CFR 312.10)")

    stores = doc.get("storefront_declarations", {})
    apple = stores.get("apple_privacy_manifest", {})
    if apple.get("NSPrivacyTracking") is not False:
        errors.append("apple_privacy_manifest.NSPrivacyTracking must be false for first-party game telemetry")
    if not isinstance(apple.get("NSPrivacyCollectedDataTypes"), list) or not apple["NSPrivacyCollectedDataTypes"]:
        errors.append("apple_privacy_manifest.NSPrivacyCollectedDataTypes must be non-empty")

    gplay = stores.get("google_play_data_safety", {})
    if gplay.get("ephemeral_only") is not False:
        errors.append("google_play_data_safety.ephemeral_only must be false when persisting telemetry")
    if gplay.get("web_and_in_app_deletion_supported") is not True:
        errors.append("google_play_data_safety.web_and_in_app_deletion_supported must be true")

    steam = stores.get("steamworks", {})
    if steam.get("export_steam_id_or_friends_to_third_party_brokers") is not False:
        errors.append("steamworks.export_steam_id_or_friends_to_third_party_brokers must be false")

    classes = doc.get("event_classes", {})
    if not isinstance(classes, dict) or not classes:
        errors.append("event_classes must declare retention schedules per event domain")
    else:
        for domain, cfg in classes.items():
            if not isinstance(cfg, dict):
                errors.append(f"event_classes.{domain}: must be object")
                continue
            if cfg.get("consent_tier") not in ALLOWED_CONSENT_TIERS:
                errors.append(f"event_classes.{domain}: invalid consent_tier")
            ttl = cfg.get("retention_days")
            if not _is_int(ttl) or not (1 <= ttl <= 365):
                errors.append(
                    f"event_classes.{domain}: retention_days must be finite integer in [1, 365] (16 CFR 312.10)"
                )
    return errors


LOOPBACK_ORIGIN_RE = re.compile(
    r"^https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?$",
    re.IGNORECASE,
)


@dataclass
class CollectorState:
    data_dir: Path | None
    jwt_secret: str
    kms_pepper: str
    ticket_secret: str | None = None
    require_signed_tickets: bool = False
    allowed_origins: frozenset[str] = frozenset()
    sinks_bound: int = 1
    write_lock: threading.Lock = field(default_factory=threading.Lock)
    accepted_events: int = 0
    quarantined_events: int = 0
    tombstoned_drops: int = 0


class TelemetryCollectorServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        *,
        data_dir: Path | None = None,
        jwt_secret: str = "dev-local-jwt-secret-change-in-prod",
        kms_pepper: str = "dev-local-pepper-change-in-prod",
        ticket_secret: str | None = None,
        require_signed_tickets: bool = False,
        allowed_origins: tuple[str, ...] | list[str] | set[str] | None = None,
        sinks_bound: int | None = None,
    ) -> None:
        resolved_sinks = (0 if data_dir is None else 1) if sinks_bound is None else sinks_bound
        self.state = CollectorState(
            data_dir=data_dir, jwt_secret=jwt_secret, kms_pepper=kms_pepper,
            ticket_secret=ticket_secret, require_signed_tickets=require_signed_tickets,
            allowed_origins=frozenset(allowed_origins or ()), sinks_bound=resolved_sinks,
        )
        if data_dir is not None and resolved_sinks > 0:
            data_dir.mkdir(parents=True, exist_ok=True)
        super().__init__(server_address, _CollectorHandler)


class _CollectorHandler(BaseHTTPRequestHandler):
    server: TelemetryCollectorServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _write_cors_headers(self) -> None:
        origin = (self.headers.get("Origin") or "").strip()
        if origin and (
            LOOPBACK_ORIGIN_RE.match(origin) or origin in self.server.state.allowed_origins
        ):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, Content-Encoding")

    def _send_json(self, status: int, obj: dict[str, Any]) -> None:
        raw = json.dumps(obj, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self._write_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._write_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/v1/telemetry/health":
            st = self.server.state
            with st.write_lock:
                snapshot = {
                    "status": "ok",
                    "accepted_events": st.accepted_events,
                    "quarantined_events": st.quarantined_events,
                    "tombstoned_drops": st.tombstoned_drops,
                }
            self._send_json(HTTPStatus.OK, snapshot)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

    def do_POST(self) -> None:
        st = self.server.state
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

        try:
            content_len = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_content_length"})
            return
        if content_len < 0:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_content_length"})
            return

        enc = (self.headers.get("Content-Encoding") or "identity").strip().lower()
        is_identity = enc in ("", "identity")
        wire_limit = MAX_UNCOMPRESSED_BYTES if (self.path == "/v1/telemetry/batch" and is_identity) else MAX_COMPRESSED_BYTES
        if content_len > wire_limit:
            err_code = "payload_exceeds_512kib" if wire_limit == MAX_UNCOMPRESSED_BYTES else "payload_exceeds_128kib"
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": err_code})
            return

        raw_body = self.rfile.read(content_len) if content_len > 0 else b""

        if self.path == "/v1/telemetry/session":
            try:
                req_obj = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                req_obj = None
            if not isinstance(req_obj, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_session"})
                return
            raw_sha = re.sub(r"[^A-Za-z0-9._-]", "", str(req_obj.get("build_sha", "")))[:40]
            build_sha = raw_sha if len(raw_sha) >= 4 else "dev-local"
            sid = "s_" + uuid.uuid4().hex[:24]
            provider_uid = req_obj.get("provider_uid")
            if isinstance(provider_uid, str) and provider_uid.strip():
                uid_clean = provider_uid.strip()
                phash = pseudonymize_player(st.kms_pepper, uid_clean)
                attested = verify_platform_ticket(
                    uid_clean,
                    req_obj.get("platform_ticket"),
                    ticket_secret=st.ticket_secret,
                    require_signed=st.require_signed_tickets,
                )
                trust = "c2s_attested" if attested else "c2s_unattested"
            else:
                phash = f"anon_session:{sid}"
                trust = "c2s_unattested"

            token = mint_session_token(
                st.jwt_secret,
                player_hash=phash,
                session_id=sid,
                build_sha=build_sha,
                trust=trust,
                now_ms=now_ms,
            )
            self._send_json(
                HTTPStatus.OK,
                {
                    "token": token,
                    "session_id": sid,
                    "player_hash": phash,
                    "server_ts_ms": now_ms,
                    "expires_in_sec": SESSION_TTL_SEC,
                },
            )
            return

        if self.path == "/v1/telemetry/batch":
            if st.sinks_bound <= 0 or st.data_dir is None:
                self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "no_sink_bound"})
                return
            claims = verify_session_token(
                st.jwt_secret, self.headers.get("Authorization"), now_ms=now_ms
            )
            if claims is None:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
                return

            with st.write_lock:
                erased = load_tombstones(st.data_dir)
                if claims["sub"] in erased:
                    st.tombstoned_drops += 1
                    is_tombstoned = True
                else:
                    is_tombstoned = False
            if is_tombstoned:
                self._send_json(
                    HTTPStatus.ACCEPTED, {"accepted": 0, "quarantined": 0, "tombstoned": True}
                )
                return

            try:
                if is_identity:
                    if len(raw_body) > MAX_UNCOMPRESSED_BYTES:
                        raise ValueError("Uncompressed body exceeds 512 KiB")
                    decoded_text = raw_body.decode("utf-8")
                elif enc == "gzip":
                    decoded_text = decompress_bounded_gzip(raw_body).decode("utf-8")
                else:
                    self._send_json(
                        HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": f"unsupported_encoding:{enc}"}
                    )
                    return
            except UnicodeDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_utf8"})
                return
            except ValueError as exc:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
                return
            except (gzip.BadGzipFile, EOFError, zlib.error, OSError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_gzip"})
                return

            dt_str = datetime.fromtimestamp(now_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
            clean_rows: list[str] = []
            bad_rows: list[str] = []

            for line in decoded_text.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    ev = json.loads(stripped)
                except json.JSONDecodeError:
                    bad_rows.append(json.dumps({"server_received_at_ms": now_ms, "errors": ["invalid_json"]}))
                    continue
                if isinstance(ev, dict):
                    ev["player_hash"] = claims["sub"]
                    ev["session_id"] = claims["sid"]
                    ev["source_trust"] = claims["trust"]
                    ev["server_received_at_ms"] = now_ms
                    if _is_int(ev.get("session_mono_ms")):
                        corr, clamped = reconstruct_server_timestamp(
                            server_received_at_ms=now_ms,
                            session_mono_ms=ev["session_mono_ms"],
                            batch_sent_mono_ms=ev.get("batch_sent_mono_ms"),
                            client_ts_ms=ev.get("client_ts_ms"),
                            persisted_session_flag=bool(ev.get("persisted_session_flag", False)),
                        )
                        ev["corrected_ts_ms"] = corr
                        ev["clock_skew_clamped"] = clamped

                errs = validate_event(ev, require_s2s_economy=True)
                if errs:
                    bad_rows.append(json.dumps({"server_received_at_ms": now_ms, "errors": _classify_quarantine_reasons(errs)}))
                else:
                    clean_rows.append(json.dumps(ev, sort_keys=True))

            with st.write_lock:
                if clean_rows:
                    part_dir = st.data_dir / "events" / f"dt={dt_str}"
                    part_dir.mkdir(parents=True, exist_ok=True)
                    with (part_dir / "events_c2s.jsonl").open("a", encoding="utf-8") as fh:
                        fh.write("\n".join(clean_rows) + "\n")
                    st.accepted_events += len(clean_rows)

                if bad_rows:
                    q_dir = st.data_dir / "quarantine" / f"dt={dt_str}"
                    q_dir.mkdir(parents=True, exist_ok=True)
                    with (q_dir / "bad_rows.jsonl").open("a", encoding="utf-8") as fh:
                        fh.write("\n".join(bad_rows) + "\n")
                    st.quarantined_events += len(bad_rows)

            self._send_json(
                HTTPStatus.ACCEPTED,
                {
                    "accepted": len(clean_rows),
                    "quarantined": len(bad_rows),
                    "server_ts_ms": now_ms,
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})


def scaffold_workspace(project_root: Path, *, engine: str, include_cloudflare_collector: bool = True) -> list[Path]:
    if engine not in ENGINE_CLIENT_TARGETS:
        raise ValueError(f"Unsupported engine '{engine}'. Choose from {sorted(ENGINE_CLIENT_TARGETS)}")
    res_dir = skill_resources_dir()
    src_name, rel_dst = ENGINE_CLIENT_TARGETS[engine]
    copies = [
        ("telemetry_envelope.schema.json", "game/telemetry/schemas/telemetry_envelope.schema.json"),
        ("privacy_manifest.template.json", "game/telemetry/privacy_manifest.json"),
        (src_name, rel_dst),
    ]
    if include_cloudflare_collector:
        copies.append(("cloudflare_worker.mjs", "game/telemetry/collector/cloudflare_worker.mjs"))
    written: list[Path] = []
    for src, rel in copies:
        dst = project_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(res_dir / src, dst)
        written.append(dst)
    return written


def generate_synthetic_fixture(*, players: int = 120, seed: int = 42, build_sha: str = "a1b2c3d4") -> list[dict[str, Any]]:
    rng = random.Random(seed)
    def transaction_id(timestamp_ms: int) -> str:
        entropy = rng.getrandbits(128)
        return str(uuid.UUID(int=(timestamp_ms << 80) | (7 << 76) | (((entropy >> 64) & 0xFFF) << 64) | (2 << 62) | (entropy & ((1 << 62) - 1))))

    base_ts_ms, pepper, events = 1_760_000_000_000, "synthetic-ci-pepper", []
    ftue_steps = [(0, "boot_title"), (1, "calibrate_controls"), (2, "metric_gym_move"), (3, "first_encounter_clear"), (4, "hub_save_complete")]
    step_keep_probs = [1.0, 0.94, 0.89, 0.82, 0.91]

    for p_idx in range(players):
        phash, sid, seq, mono_ms = pseudonymize_player(pepper, f"acct:bot-{p_idx:05d}"), f"s_bot_{seed}_{p_idx:05d}", 0, 0
        install_ts = base_ts_ms + p_idx * 60_000

        def make_ev(ev_name: str, payload: dict[str, Any], *, ts_ms: int, mono: int, trust: str = "c2s_attested", consent: str = "consented_analytics", prio: int = 1) -> dict[str, Any]:
            nonlocal seq
            rec = {
                "schema_version": SCHEMA_VERSION, "event_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                "event_name": ev_name, "session_id": sid, "player_hash": phash, "event_seq": seq,
                "session_mono_ms": mono, "batch_sent_mono_ms": mono + 250, "client_ts_ms": ts_ms, "corrected_ts_ms": ts_ms,
                "build_sha": build_sha, "platform": "steamos_deck" if p_idx % 4 == 0 else "windows", "engine": "godot4",
                "ruleset_rev": "0.1.0", "consent_tier": consent, "source_trust": trust, "priority": prio, "payload": payload,
            }
            seq += 1
            return rec

        completed_ftue = True
        for step_idx, step_id in ftue_steps:
            if rng.random() > step_keep_probs[step_idx]:
                completed_ftue = False
                break
            dur = rng.randint(4000, 28000)
            mono_ms += dur
            events.append(make_ev("ftue.step.complete", {"step_id": step_id, "step_index": step_idx, "duration_ms": dur, "input_device": "gamepad" if p_idx % 2 == 0 else "kb_mouse", "assist_active": p_idx % 7 == 0}, ts_ms=install_ts + mono_ms, mono=mono_ms))

        events.append(make_ev("level.spatial.sample", {"zone_id": "gym_01", "kind": "traverse", "x": 2.1, "y": 0.0, "z": 1.4, "dwell_s": 14.0, "tortuosity": 1.2}, ts_ms=install_ts + mono_ms + 1000, mono=mono_ms + 1000, prio=2))
        at_chokepoint = rng.random() < 0.45
        events.append(make_ev("level.spatial.sample", {"zone_id": "gym_01", "kind": "death" if at_chokepoint else "traverse", "x": 12.6, "y": 4.2, "z": -8.3, "dwell_s": 4.5, "tortuosity": 1.5}, ts_ms=install_ts + mono_ms + 5000, mono=mono_ms + 5000, prio=2))

        earned = float(rng.randint(180, 260))
        spent = min(earned, round(earned * rng.uniform(0.94, 1.02), 2))
        bal = round(earned - spent + rng.uniform(20.0, 90.0), 2)
        events.append(make_ev("economy.ledger.mutation", {"currency_id": "shards", "flow_type": "faucet", "amount": earned, "balance_after": round(bal + spent, 2), "reason_code": "encounter_reward", "txn_uuid_v7": transaction_id(install_ts + mono_ms + 8000)}, ts_ms=install_ts + mono_ms + 8000, mono=mono_ms + 8000, trust="s2s_ledger", consent="strictly_necessary", prio=0))
        events.append(make_ev("economy.ledger.mutation", {"currency_id": "shards", "flow_type": "sink", "amount": spent, "balance_after": bal, "reason_code": "bench_upgrade", "txn_uuid_v7": transaction_id(install_ts + mono_ms + 9000)}, ts_ms=install_ts + mono_ms + 9000, mono=mono_ms + 9000, trust="s2s_ledger", consent="strictly_necessary", prio=0))

        p50 = round(rng.uniform(7.5, 11.2), 2)
        p95 = round(p50 + rng.uniform(2.0, 3.8), 2)
        p99 = round(p95 + rng.uniform(0.8, 2.2), 2)
        events.append(make_ev("perf.frame.window", {"window_s": 20.0, "frame_count": 1200, "p50_ms": p50, "p95_ms": p95, "p99_ms": p99, "hitch_gt_33ms": 0}, ts_ms=install_ts + mono_ms + 20000, mono=mono_ms + 20000, prio=2))

        variant = "treatment" if (p_idx % 2 == 1) else "control"
        pre_x = rng.gauss(25.0, 6.0)
        post_y = 0.85 * pre_x + (2.5 if variant == "treatment" else 0.0) + rng.gauss(0.0, 2.2)
        events.append(make_ev("experiment.arm.outcome", {"experiment_id": "onboarding_pacing_v1", "variant": variant, "expected_split": 0.5, "pre_covariate_x": round(pre_x, 4), "post_metric_y": round(post_y, 4)}, ts_ms=install_ts + mono_ms + 25000, mono=mono_ms + 25000))

        active_days = rng.choice([0, 1, 3, 7, 14, 21, 32]) if completed_ftue else rng.choice([0, 1])
        churned = active_days < 14 and (p_idx % 3 == 0)
        events.append(make_ev("session.end", {"churned": churned, "days_since_install": active_days}, ts_ms=install_ts + active_days * 86_400_000 + 3_600_000, mono=mono_ms + 30000, prio=0))

    return events


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="telemetry_pipeline.py",
        description="Studio zero-PII game telemetry collection, validation, erasure, and analytics CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Scaffold schemas, privacy manifest, client emitter, and collector")
    p_init.add_argument("--engine", choices=sorted(ENGINE_CLIENT_TARGETS), required=True)
    p_init.add_argument("--project-root", type=Path, default=Path("."))
    p_init.add_argument("--no-cloudflare-worker", action="store_true")

    p_serve = sub.add_parser("serve", help="Run local/playtest zero-PII HTTP telemetry collector")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8787)
    p_serve.add_argument("--data-dir", type=Path, default=Path("local-data/telemetry"))
    p_serve.add_argument("--jwt-secret", default=os.environ.get("TELEMETRY_JWT_SECRET", "dev-local-jwt-secret"))
    p_serve.add_argument("--kms-pepper", default=os.environ.get("TELEMETRY_KMS_PEPPER", "dev-local-pepper"))
    p_serve.add_argument("--ticket-secret", default=os.environ.get("TELEMETRY_TICKET_SECRET"))
    p_serve.add_argument("--require-signed-tickets", action="store_true")
    p_serve.add_argument("--sinks-bound", type=int, default=1)

    p_val = sub.add_parser("validate", help="Validate JSONL event file or directory against schema & zero-PII rules")
    p_val.add_argument("target", type=Path)
    p_val.add_argument("--allow-c2s-economy", action="store_true")

    p_tomb = sub.add_parser("tombstone", help="Record GDPR/COPPA erasure tombstone and compact partitions")
    p_tomb.add_argument("--data-dir", type=Path, required=True)
    p_tomb.add_argument("--player-hash")
    p_tomb.add_argument("--reason", default="gdpr_art17")
    p_tomb.add_argument("--prune-older-than-days", type=int)

    p_sim = sub.add_parser("simulate", help="Generate deterministic synthetic PII-free telemetry JSONL")
    p_sim.add_argument("--output", type=Path, required=True)
    p_sim.add_argument("--players", type=int, default=120)
    p_sim.add_argument("--seed", type=int, default=42)

    p_ana = sub.add_parser("analyze", help="Run funnels, 3D heatmaps, survival, MV=PQ, CUPED/mSPRT, and guardrails")
    p_ana.add_argument("target", type=Path)
    p_ana.add_argument("--cell-size-m", type=float, default=2.0)
    p_ana.add_argument("--emit-duckdb-sql", action="store_true")
    p_ana.add_argument("--enforce-guardrails", action="store_true")

    p_priv = sub.add_parser("verify-privacy", help="Verify privacy_manifest.json compliance gates")
    p_priv.add_argument("--manifest", type=Path, default=Path("game/telemetry/privacy_manifest.json"))

    p_purge = sub.add_parser("purge-spool", help="Purge spooled telemetry JSONL on consent downgrade or UID switch")
    p_purge.add_argument("--spool-dir", type=Path, required=True)
    p_purge.add_argument("--consent", choices=("opted_out", "strictly_necessary", "consented_analytics"), required=True)
    p_purge.add_argument("--active-player-hash", default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "init":
        written = scaffold_workspace(
            args.project_root.resolve(),
            engine=args.engine,
            include_cloudflare_collector=not args.no_cloudflare_worker,
        )
        print(json.dumps({"scaffolded": [str(p) for p in written]}, indent=2))
        return 0

    if args.command == "serve":
        srv = TelemetryCollectorServer(
            (args.host, args.port),
            data_dir=args.data_dir.resolve(),
            jwt_secret=args.jwt_secret,
            kms_pepper=args.kms_pepper,
            ticket_secret=args.ticket_secret,
            require_signed_tickets=args.require_signed_tickets,
            sinks_bound=args.sinks_bound,
        )
        host, port = srv.server_address[:2]
        print(f"Telemetry collector listening on http://{host}:{port} -> {args.data_dir.resolve()}")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
        return 0

    if args.command == "validate":
        rows = iter_jsonl_events(args.target)
        if not rows:
            print(f"{args.target}: no JSONL events found", file=sys.stderr)
            return 1
        failures: list[str] = []
        for path, line_no, parsed, parse_err in rows:
            if parse_err:
                failures.append(f"{path}:{line_no}: {parse_err}")
                continue
            errs = validate_event(parsed, require_s2s_economy=not args.allow_c2s_economy)
            for err in errs:
                failures.append(f"{path}:{line_no}: {err}")
        if failures:
            for item in failures[:50]:
                print(item, file=sys.stderr)
            return 1
        print(f"Validated {len(rows)} telemetry events with 0 schema or PII errors")
        return 0

    if args.command == "tombstone":
        if args.prune_older_than_days is not None and args.prune_older_than_days < 0:
            print("prune_older_than_days must be nonnegative", file=sys.stderr)
            return 1
        summary = apply_tombstone_and_compact(
            args.data_dir.resolve(),
            player_hash=args.player_hash,
            reason=args.reason,
            prune_older_than_days=args.prune_older_than_days,
        )
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0

    if args.command == "simulate":
        events = generate_synthetic_fixture(players=args.players, seed=args.seed)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            "\n".join(json.dumps(ev, sort_keys=True) for ev in events) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {len(events)} synthetic events to {args.output}")
        return 0

    if args.command == "analyze":
        if args.emit_duckdb_sql:
            print(generate_duckdb_sql(str(args.target)))
            return 0
        rows = iter_jsonl_events(args.target)
        valid_events = [parsed for _, _, parsed, err in rows if err is None and not validate_event(parsed)]
        q_count = len(rows) - len(valid_events)
        if args.target.is_dir() and (args.target / "quarantine").is_dir():
            for qf in (args.target / "quarantine").rglob("*.jsonl"):
                q_count += sum(1 for ln in qf.read_text(encoding="utf-8").splitlines() if ln.strip())
        report = analyze_events(valid_events, cell_size_m=args.cell_size_m, quarantine_count=q_count)
        print(json.dumps(report, indent=2, sort_keys=True))
        if args.enforce_guardrails and report["canary_guardrails"]["verdict"] != "PROMOTE":
            return 2
        return 0

    if args.command == "verify-privacy":
        errs = verify_privacy_manifest(args.manifest)
        if errs:
            for e in errs:
                print(e, file=sys.stderr)
            return 1
        print(f"Privacy manifest verified: {args.manifest}")
        return 0

    if args.command == "purge-spool":
        res = purge_spool_on_transition(args.spool_dir.resolve(), consent=args.consent, active_player_hash=args.active_player_hash)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
